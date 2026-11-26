"""Stage 3: Generate character sheet & per-shot keyframes (Cloudflare FLUX -> Gemini -> local film-still fallback)."""

from __future__ import annotations

import base64
import io
import time
from pathlib import Path
from typing import Any

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter

from pipeline.common import (
    OUTPUTS_DIR,
    compute_input_hash,
    get_env,
    is_cache_valid,
    log_run,
    retry_call,
    write_cache_meta,
)


def _generate_cf_flux(prompt: str, seed: int, account_id: str, api_token: str, model: str) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    headers = {"Authorization": f"Bearer {api_token}"}
    payload = {"prompt": prompt, "steps": 4}
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        data = resp.json()
        b64 = data.get("result", {}).get("image")
        if not b64:
            raise RuntimeError(f"Cloudflare AI JSON missing image: {data}")
        return base64.b64decode(b64)
    return resp.content


def _generate_gemini_image(prompt: str, api_key: str) -> bytes:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_images(
        model="imagen-3.0-generate-002",
        prompt=prompt,
        config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio="16:9"),
    )
    return resp.generated_images[0].image.image_bytes


def _generate_stylized_fallback(path: Path, title: str, shot_type: str, seed: int) -> None:
    """Create a warm 90s Ethiopian cinema-toned textured storyboard still as offline fallback."""
    rng = np.random.default_rng(seed)
    w, h = 1280, 720
    # Warm ochre/terracotta gradient
    y_grad = np.linspace(0.25, 0.75, h)[:, None]
    r = np.clip((185 * (1 - y_grad * 0.4) + rng.normal(0, 8, (h, w))), 0, 255).astype(np.uint8)
    g = np.clip((125 * (1 - y_grad * 0.5) + rng.normal(0, 7, (h, w))), 0, 255).astype(np.uint8)
    b = np.clip((75 * (1 - y_grad * 0.5) + rng.normal(0, 6, (h, w))), 0, 255).astype(np.uint8)
    arr = np.stack([r, g, b], axis=-1)
    img = Image.fromarray(arr, mode="RGB").filter(ImageFilter.GaussianBlur(radius=1.2))
    draw = ImageDraw.Draw(img)
    # Subtle warm sun halo
    cx = int(w * (0.3 + 0.4 * ((seed % 10) / 10.0)))
    cy = int(h * 0.35)
    for rad in range(180, 20, -20):
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(235, 190, 120), width=2)
    draw.rectangle([40, h - 110, w - 40, h - 40], fill=(35, 22, 14))
    draw.text((60, h - 90), f"{title} [{shot_type}] (seed {seed})", fill=(245, 225, 190))
    img.save(path, format="PNG")


def _generate_one(
    *,
    out_path: Path,
    item_id: str,
    prompt: str,
    seed: int,
    title: str,
    shot_type: str,
    force: bool,
) -> None:
    cf_account = get_env("CLOUDFLARE_ACCOUNT_ID")
    cf_token = get_env("CLOUDFLARE_API_TOKEN")
    cf_model = get_env("CF_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell")
    gemini_key = get_env("GEMINI_API_KEY") or get_env("GOOGLE_API_KEY")

    active_model = cf_model if (cf_account and cf_token) else ("imagen-3.0-generate-002" if gemini_key else "local-90s-still-fallback")
    in_hash = compute_input_hash({"id": item_id, "prompt": prompt, "seed": seed, "model": active_model})

    if is_cache_valid(out_path, in_hash, force=force):
        log_run(
            stage="keyframes",
            shot_id=item_id,
            model=active_model,
            params={"cached": True},
            seed=seed,
            latency_ms=0.0,
            cost_usd=0.0,
            cache_hit=True,
            status="cached",
        )
        print(f"[keyframes] {item_id}: cache hit")
        return

    t0 = time.perf_counter()
    if cf_account and cf_token:
        try:
            img_bytes = retry_call(lambda: _generate_cf_flux(prompt, seed, cf_account, cf_token, cf_model))
            Image.open(io.BytesIO(img_bytes)).convert("RGB").save(out_path, format="PNG")
            latency_ms = (time.perf_counter() - t0) * 1000
            write_cache_meta(out_path, in_hash, {"model": cf_model, "seed": seed})
            log_run(
                stage="keyframes",
                shot_id=item_id,
                model=cf_model,
                params={"steps": 4},
                seed=seed,
                latency_ms=latency_ms,
                cost_usd=0.0,
                cache_hit=False,
                status="ok",
            )
            print(f"[keyframes] {item_id}: generated via {cf_model} ({latency_ms:.0f}ms)")
            return
        except Exception as exc:
            print(f"[keyframes] {item_id}: Cloudflare FLUX failed ({exc}), trying fallback.")

    if gemini_key:
        try:
            img_bytes = retry_call(lambda: _generate_gemini_image(prompt, gemini_key))
            Image.open(io.BytesIO(img_bytes)).convert("RGB").save(out_path, format="PNG")
            latency_ms = (time.perf_counter() - t0) * 1000
            write_cache_meta(out_path, in_hash, {"model": "imagen-3.0-generate-002", "seed": seed})
            log_run(
                stage="keyframes",
                shot_id=item_id,
                model="imagen-3.0-generate-002",
                params={"aspect_ratio": "16:9"},
                seed=seed,
                latency_ms=latency_ms,
                cost_usd=0.0,
                cache_hit=False,
                status="ok",
            )
            print(f"[keyframes] {item_id}: generated via Imagen ({latency_ms:.0f}ms)")
            return
        except Exception as exc:
            print(f"[keyframes] {item_id}: Imagen failed ({exc}), using local stylized still.")

    _generate_stylized_fallback(out_path, title, shot_type, seed)
    latency_ms = (time.perf_counter() - t0) * 1000
    write_cache_meta(out_path, in_hash, {"model": "local-90s-still-fallback", "seed": seed})
    log_run(
        stage="keyframes",
        shot_id=item_id,
        model="local-90s-still-fallback",
        params={"resolution": "1280x720"},
        seed=seed,
        latency_ms=latency_ms,
        cost_usd=0.0,
        cache_hit=False,
        status="fallback",
    )
    print(f"[keyframes] {item_id}: local stylized still ({latency_ms:.0f}ms)")


def run(storyboard: dict[str, Any], only_shot: str | None = None, force: bool = False) -> None:
    out_dir = OUTPUTS_DIR / "keyframes"
    out_dir.mkdir(parents=True, exist_ok=True)
    style = storyboard["style_block"]

    if not only_shot:
        char = storyboard["character_sheet"]
        _generate_one(
            out_path=out_dir / "character_sheet.png",
            item_id="character_sheet",
            prompt=f"{char['prompt']}, {style}",
            seed=char["seed"],
            title=char["name"],
            shot_type="character_sheet",
            force=force,
        )

    char_desc = storyboard["character_sheet"]["description"]
    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        if only_shot and shot_id != only_shot:
            continue
        full_prompt = f"{shot['image_prompt']}. Character consistency: {char_desc}. Style: {style}"
        _generate_one(
            out_path=out_dir / f"{shot_id}.png",
            item_id=shot_id,
            prompt=full_prompt,
            seed=shot["seed"],
            title=shot["title"],
            shot_type=shot["shot_type"],
            force=force,
        )

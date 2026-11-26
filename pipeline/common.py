"""Shared utilities: config, schema validation, input-hash caching, retries, and runs.jsonl logging."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

from dotenv import load_dotenv
from jsonschema import Draft202012Validator

ROOT_DIR = Path(__file__).resolve().parent.parent
STORYBOARD_PATH = ROOT_DIR / "storyboard.json"
SCHEMA_PATH = ROOT_DIR / "schema" / "storyboard.schema.json"
OUTPUTS_DIR = ROOT_DIR / "outputs"
RUNS_LOG_PATH = ROOT_DIR / "runs.jsonl"

load_dotenv(ROOT_DIR / ".env")

T = TypeVar("T")


def get_ffmpeg_exe() -> str:
    """Return path to ffmpeg binary, checking PATH first, then imageio-ffmpeg."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "ffmpeg not found on PATH and imageio-ffmpeg is not installed. "
            "Install ffmpeg or run `pip install imageio-ffmpeg`."
        ) from exc


def load_storyboard(path: Path = STORYBOARD_PATH) -> dict[str, Any]:
    """Load and validate storyboard.json against schema/storyboard.schema.json."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = json.load(f)

    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errors:
        formatted = "; ".join(
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
            for err in errors
        )
        raise ValueError(f"Storyboard schema validation failed: {formatted}")
    return data


def compute_input_hash(payload: Any) -> str:
    """Return deterministic SHA-256 hex digest of a JSON-serializable payload."""
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_cache_valid(output_path: Path, input_hash: str, force: bool = False) -> bool:
    """Check whether output_path exists and its .meta.json matches input_hash."""
    if force or not output_path.exists() or output_path.stat().st_size == 0:
        return False
    meta_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    if not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return meta.get("input_hash") == input_hash
    except Exception:
        return False


def write_cache_meta(output_path: Path, input_hash: str, extra: dict[str, Any] | None = None) -> None:
    """Write .meta.json sidecar recording input_hash and metadata."""
    meta = {
        "input_hash": input_hash,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        meta.update(extra)
    meta_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def log_run(
    *,
    stage: str,
    model: str,
    params: dict[str, Any],
    seed: int | None,
    latency_ms: float,
    cost_usd: float,
    status: str,
    shot_id: str | None = None,
    cache_hit: bool = False,
    error: str | None = None,
) -> None:
    """Append one JSON line per model/tool call to runs.jsonl."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "shot_id": shot_id,
        "model": model,
        "params": params,
        "seed": seed,
        "latency_ms": round(latency_ms, 2),
        "cost_usd": round(cost_usd, 6),
        "cache_hit": cache_hit,
        "status": status,
        "error": error,
    }
    with open(RUNS_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def retry_call(fn: Callable[[], T], max_attempts: int = 3, base_delay: float = 2.0) -> T:
    """Execute fn with exponential backoff on transient failures."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt == max_attempts:
                break
            sleep_s = base_delay * (2 ** (attempt - 1))
            print(f"[retry] Attempt {attempt}/{max_attempts} failed: {exc}. Retrying in {sleep_s:.1f}s...")
            time.sleep(sleep_s)
    assert last_exc is not None
    raise last_exc


def ensure_dirs() -> None:
    """Create standard output subdirectories."""
    for sub in ["narration", "keyframes", "shots", "music", "final", "tmp"]:
        (OUTPUTS_DIR / sub).mkdir(parents=True, exist_ok=True)


def get_env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()

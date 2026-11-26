.PHONY: setup validate radio film clean-cache

setup:
	pip install -r requirements.txt

validate:
	python -m pipeline.run_all --validate-only

radio:
	python -m pipeline.run_all --radio-cut

film:
	python -m pipeline.run_all

clean-cache:
	python -c "import pathlib; [p.unlink() for p in pathlib.Path('outputs').rglob('*.meta.json')]"

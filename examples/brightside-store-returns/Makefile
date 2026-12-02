RASA := uv run --locked rasa

.PHONY: install test validate train inspect run

install:
	uv sync --prerelease=allow --locked --python 3.12

test:
	uv run --locked python -B -m unittest discover -s tests -v

validate:
	uv run --locked python -c "from pathlib import Path; from rasa.mantle.validation import validate_project; validate_project(Path('.')); print('validate_project: ok')"

train:
	$(RASA) train

inspect:
	$(RASA) inspect

run:
	$(RASA) run --enable-api

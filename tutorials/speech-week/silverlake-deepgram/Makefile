.DEFAULT_GOAL := help
.PHONY: help run text test config-test config-fixture confirmation-test reply-variants-test release-rules-test speech-key-test preflight-test language-map-test tuning-settings-test download doctor
help:
	@echo "Select this project with the workspace helper. Download the pinned public Jack Henry archive in examples/jack-henry-silverlake first. run uses Deepgram Nova 3 and Aura 2; text is a developer check, not voice acceptance."
run: download
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python doctor_profile.py
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python run_demo.py --port 5005
text: download
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python doctor_profile.py
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python run_demo.py --port 5005 --text-api
test:
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B -m unittest discover -s tests -v

config-test:
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/settings_and_reconnect.py
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/credential_reference.py
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/group_structure.py

config-fixture:
	@cd config-validation && shasum -a 256 -c quickstart-2ef42c9f.sha256

confirmation-test: config-fixture
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/confirmation_gate.py config-validation/quickstart-2ef42c9f.tgz

reply-variants-test: config-fixture
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/reply_variants.py config-validation/quickstart-2ef42c9f.tgz

release-rules-test:
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python -B config-validation/release_rules.py

speech-key-test: config-fixture
	uv run --locked sh -c 'exec env -i PATH="$$PATH" HOME="$$HOME" LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false python -B config-validation/probe17.py config-validation/quickstart-2ef42c9f.tgz'

language-map-test: config-fixture
	uv run --locked sh -c 'exec env -i PATH="$$PATH" HOME="$$HOME" LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false python -B config-validation/probe13.py config-validation/quickstart-2ef42c9f.tgz'

tuning-settings-test: config-fixture
	uv run --locked sh -c 'exec env -i PATH="$$PATH" HOME="$$HOME" LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false python -B config-validation/probe12.py config-validation/quickstart-2ef42c9f.tgz'

preflight-test:
	python3 -B config-validation/test_preflight.py

# Reuse only the existing bank's public-download task; do not install its env.
download:
	$(MAKE) -C ../../../examples/jack-henry-silverlake download

doctor:
	LITELLM_LOCAL_MODEL_COST_MAP=True RASA_TELEMETRY_ENABLED=false uv run --locked python doctor_profile.py

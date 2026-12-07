# Larkspur CRM: Rasa Mantle, Telegram and Google Sheets

PY := uv run --locked python -B

.DEFAULT_GOAL := help
.PHONY: help install secret telegram-setup sheet-init build verify validate run remind clean

help: ## Show targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-16s %s\n", $$1, $$2}'

install: ## Install the locked dependencies into .venv
	uv sync --locked

secret: ## Store one secret from stdin: pbpaste | make secret NAME=OPENAI_API_KEY
	@$(PY) scripts/manage.py secret $(NAME)

telegram-setup: ## Read the bot name, make a webhook secret, allow your chat
	@$(PY) scripts/manage.py telegram-setup

sheet-init: ## Add the four tabs and their header rows to your spreadsheet
	@$(PY) scripts/manage.py sheet-init

build: install ## Package the agent (needs RASA_LICENSE and your .env)
	@$(PY) scripts/manage.py train

verify: install ## Offline tests: no model, licence, credentials or provider calls
	$(PY) -m unittest discover -s tests -v

run: ## Start the agent, a tunnel and the Telegram webhook
	@$(PY) scripts/manage.py run

remind: ## Send due follow-ups once
	@$(PY) scripts/manage.py remind

clean: ## Remove models and local state
	rm -rf models .rasa .state

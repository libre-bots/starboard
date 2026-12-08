.PHONY: lint test e2e assets

BRAND_COMMIT := $(shell sed -n 's/^ARG BRAND_COMMIT=//p' Dockerfile)
BRAND_URL := https://raw.githubusercontent.com/libre-bots/.github/$(BRAND_COMMIT)/brand
SHARED_EMOJIS := back edit error language open reset success toggle_off toggle_on warning
STARBOARD_EMOJIS := behaviour board counting emojis post tiers
E2E_COMPOSE := docker compose --project-name starboard-e2e --file compose.e2e.yaml

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pyright
	actionlint

test:
	uv run --locked pytest

e2e:
	trap '$(E2E_COMPOSE) down --volumes' EXIT; \
	$(E2E_COMPOSE) up --detach --wait && \
	E2E_HUB_ADDRESS=127.0.0.1:55051 uv run --locked pytest e2e

assets:
	mkdir -p src/starboard/assets/emojis
	curl -fsSL -o src/starboard/assets/avatar.png $(BRAND_URL)/starboard/logo.png
	curl -fsSL -o src/starboard/assets/banner.gif $(BRAND_URL)/starboard/banner.gif
	for name in $(SHARED_EMOJIS); do curl -fsSL -o src/starboard/assets/emojis/$$name.png $(BRAND_URL)/emojis/$$name.png || exit 1; done
	for name in $(STARBOARD_EMOJIS); do curl -fsSL -o src/starboard/assets/emojis/$$name.png $(BRAND_URL)/starboard/emojis/$$name.png || exit 1; done

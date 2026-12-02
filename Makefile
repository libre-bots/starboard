.PHONY: lint test assets

BRAND_COMMIT := $(shell sed -n 's/^ARG BRAND_COMMIT=//p' Dockerfile)
BRAND_URL := https://raw.githubusercontent.com/libre-bots/.github/$(BRAND_COMMIT)/brand
SHARED_EMOJIS := back edit error language open reset success toggle_off toggle_on warning
STARBOARD_EMOJIS := board counting emojis

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pyright
	actionlint

test:
	uv run --locked pytest

assets:
	mkdir -p src/starboard/assets/emojis
	curl -fsSL -o src/starboard/assets/avatar.png $(BRAND_URL)/starboard/logo.png
	curl -fsSL -o src/starboard/assets/banner.gif $(BRAND_URL)/starboard/banner.gif
	for name in $(SHARED_EMOJIS); do curl -fsSL -o src/starboard/assets/emojis/$$name.png $(BRAND_URL)/emojis/$$name.png || exit 1; done
	for name in $(STARBOARD_EMOJIS); do curl -fsSL -o src/starboard/assets/emojis/$$name.png $(BRAND_URL)/starboard/emojis/$$name.png || exit 1; done

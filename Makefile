.PHONY: lint test assets

BRAND_COMMIT := $(shell sed -n 's/^ARG BRAND_COMMIT=//p' Dockerfile)
BRAND_URL := https://raw.githubusercontent.com/libre-bots/.github/$(BRAND_COMMIT)/brand/starboard

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pyright
	actionlint

test:
	uv run --locked pytest

assets:
	mkdir -p src/starboard/assets
	curl -fsSL -o src/starboard/assets/avatar.png $(BRAND_URL)/logo.png
	curl -fsSL -o src/starboard/assets/banner.gif $(BRAND_URL)/banner.gif

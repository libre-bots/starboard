from __future__ import annotations

import hikari
from librebots.kit import Catalog
from risa import ui

__all__ = ["RED", "refusal"]

RED = 0xE24B4A


def refusal(catalog: Catalog, locale: hikari.Locale | str, key: str, text: str) -> ui.Container:
    return ui.Container(
        ui.TextDisplay(f"### {catalog.text(locale, f'{key}.title')}"),
        ui.TextDisplay(text),
        accent_color=RED,
    )

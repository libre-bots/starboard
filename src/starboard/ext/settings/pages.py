from __future__ import annotations

from collections.abc import Sequence

import hikari
from librebots.kit import Catalog
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, Config, Emoji
from risa import ui

from starboard.ext.settings.checks import BOARD_PERMISSIONS

__all__ = ["RED", "board_page", "counting_page", "emoji_markup", "emojis_page", "refusal"]

RED = 0xE24B4A


def refusal(catalog: Catalog, locale: hikari.Locale | str, key: str, text: str) -> ui.Container:
    return ui.Container(
        ui.TextDisplay(f"### {catalog.text(locale, f'{key}.title')}"),
        ui.TextDisplay(text),
        accent_color=RED,
    )


def board_page(
    config: Config, missing: Sequence[hikari.Permissions], catalog: Catalog, locale: hikari.Locale | str, accent: int
) -> ui.Container:
    settings = config.settings
    channel = f"<#{settings.channel_id}>"
    lines = [
        f"### {catalog.text(locale, 'starboard-board.title')}",
        catalog.text(locale, "starboard-board.channel", channel=channel)
        if settings.channel_id
        else catalog.text(locale, "starboard-board.channel-none"),
        catalog.text(locale, "starboard-board.active" if settings.enabled else "starboard-board.inactive"),
    ]
    if missing:
        names = ", ".join(catalog.text(locale, BOARD_PERMISSIONS[permission]) for permission in missing)
        lines.append(catalog.text(locale, "starboard-board.missing", channel=channel, permissions=names))
    return ui.Container(*(ui.TextDisplay(line) for line in lines), accent_color=accent)


def counting_page(config: Config, catalog: Catalog, locale: hikari.Locale | str, accent: int) -> ui.Container:
    settings = config.settings
    lines = [
        f"### {catalog.text(locale, 'starboard-counting.title')}",
        catalog.text(locale, "starboard-counting.required", count=settings.required),
        catalog.text(locale, "starboard-counting.remove-at", count=settings.remove_at)
        if settings.HasField("remove_at")
        else catalog.text(locale, "starboard-counting.remove-at-default", count=settings.required - 1),
        catalog.text(
            locale, "starboard-counting.own-reactions" if settings.self_stars else "starboard-counting.no-own-reactions"
        ),
        catalog.text(
            locale, "starboard-counting.no-bot-messages" if settings.filter_bots else "starboard-counting.bot-messages"
        ),
    ]
    return ui.Container(*(ui.TextDisplay(line) for line in lines), accent_color=accent)


def emojis_page(config: Config, catalog: Catalog, locale: hikari.Locale | str, accent: int) -> ui.Container:
    plus = " ".join(
        emoji_markup(board_emoji.emoji) for board_emoji in config.emojis if board_emoji.kind == EMOJI_KIND_UP
    )
    minus = " ".join(
        emoji_markup(board_emoji.emoji) for board_emoji in config.emojis if board_emoji.kind == EMOJI_KIND_DOWN
    )
    none = catalog.text(locale, "starboard-emojis.none")
    lines = [
        f"### {catalog.text(locale, 'starboard-emojis.title')}",
        catalog.text(locale, "starboard-emojis.plus", emojis=plus or none),
        catalog.text(locale, "starboard-emojis.minus", emojis=minus or none),
        catalog.text(locale, "starboard-emojis.count", count=len(config.emojis)),
    ]
    return ui.Container(*(ui.TextDisplay(line) for line in lines), accent_color=accent)


def emoji_markup(emoji: Emoji) -> str:
    # Discord draws a custom emoji by its id alone, and the name is not stored.
    return f"<:e:{emoji.custom_id}>" if emoji.HasField("custom_id") else emoji.unicode

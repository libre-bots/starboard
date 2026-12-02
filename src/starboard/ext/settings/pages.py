from __future__ import annotations

from collections.abc import Iterable, Sequence

import hikari
from librebots.kit import Catalog, HubRequestError
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, Config, Emoji, EmojiKind
from risa import ui

from starboard.ext.settings.checks import BOARD_PERMISSIONS

__all__ = [
    "RED",
    "board_page",
    "counting_page",
    "emoji_markup",
    "emojis_page",
    "explain_refused_setting",
    "language_page",
    "overview_page",
    "permissions_refusal",
    "refusal",
    "typed_emojis",
]

RED = 0xE24B4A
_REFUSED_SETTINGS = {
    "REASON_INVALID_EMOJI": "starboard-error-emoji",
    "REASON_INVALID_THRESHOLD": "starboard-error-threshold",
    "REASON_INVALID_SETTING": "starboard-error-setting",
    "REASON_LIMIT_REACHED": "starboard-error-limit",
}


def refusal(catalog: Catalog, locale: hikari.Locale | str, key: str, text: str) -> ui.Container:
    return ui.Container(
        ui.TextDisplay(f"### {catalog.text(locale, f'{key}.title')}"),
        ui.TextDisplay(text),
        accent_color=RED,
    )


def permissions_refusal(
    channel_id: int, missing: Sequence[hikari.Permissions], catalog: Catalog, locale: hikari.Locale | str
) -> ui.Container:
    names = _permission_names(missing, catalog, locale)
    text = catalog.text(locale, "starboard-board-permissions", channel=f"<#{channel_id}>", permissions=names)
    return refusal(catalog, locale, "starboard-board-permissions", text)


def explain_refused_setting(
    errors: Iterable[BaseException], catalog: Catalog, locale: hikari.Locale | str
) -> ui.Container | None:
    """The refusal that says what to change, for the first hub refusal of a setting among `errors`, if any."""
    key = next(
        (
            _REFUSED_SETTINGS[error.reason]
            for error in errors
            if isinstance(error, HubRequestError) and error.reason in _REFUSED_SETTINGS
        ),
        None,
    )
    return None if key is None else refusal(catalog, locale, key, catalog.text(locale, key))


def overview_page(
    config: Config,
    missing: Sequence[hikari.Permissions],
    language: str,
    catalog: Catalog,
    locale: hikari.Locale | str,
    accent: int,
    *controls: ui.ContainerChild,
) -> ui.Container:
    settings = config.settings
    channel = (
        f"<#{settings.channel_id}>" if settings.channel_id else catalog.text(locale, "starboard-overview.no-channel")
    )
    remove_at = settings.remove_at if settings.HasField("remove_at") else settings.required - 1
    none = catalog.text(locale, "starboard-emojis.none")
    lines = [
        f"### {catalog.text(locale, 'starboard-overview.title')}",
        catalog.text(
            locale,
            "starboard-overview.board-on" if settings.enabled else "starboard-overview.board-off",
            channel=channel,
        ),
        catalog.text(locale, "starboard-overview.counting", required=settings.required, remove_at=remove_at),
        catalog.text(
            locale,
            "starboard-overview.emojis",
            plus=typed_emojis(config, EMOJI_KIND_UP) or none,
            minus=typed_emojis(config, EMOJI_KIND_DOWN) or none,
        ),
        catalog.text(locale, "starboard-language.current", language=catalog.text(language, "kit-language-name")),
    ]
    if missing:
        names = _permission_names(missing, catalog, locale)
        lines.append(catalog.text(locale, "starboard-board.missing", channel=channel, permissions=names))
    return ui.Container(*(ui.TextDisplay(line) for line in lines), *controls, accent_color=accent)


def board_page(
    config: Config,
    missing: Sequence[hikari.Permissions],
    catalog: Catalog,
    locale: hikari.Locale | str,
    accent: int,
    *controls: ui.ContainerChild,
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
        names = _permission_names(missing, catalog, locale)
        lines.append(catalog.text(locale, "starboard-board.missing", channel=channel, permissions=names))
    return ui.Container(*(ui.TextDisplay(line) for line in lines), *controls, accent_color=accent)


def counting_page(
    config: Config, catalog: Catalog, locale: hikari.Locale | str, accent: int, *controls: ui.ContainerChild
) -> ui.Container:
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
    return ui.Container(*(ui.TextDisplay(line) for line in lines), *controls, accent_color=accent)


def emojis_page(
    config: Config, catalog: Catalog, locale: hikari.Locale | str, accent: int, *controls: ui.ContainerChild
) -> ui.Container:
    none = catalog.text(locale, "starboard-emojis.none")
    lines = [
        f"### {catalog.text(locale, 'starboard-emojis.title')}",
        catalog.text(locale, "starboard-emojis.plus", emojis=typed_emojis(config, EMOJI_KIND_UP) or none),
        catalog.text(locale, "starboard-emojis.minus", emojis=typed_emojis(config, EMOJI_KIND_DOWN) or none),
        catalog.text(locale, "starboard-emojis.count", count=len(config.emojis)),
    ]
    return ui.Container(*(ui.TextDisplay(line) for line in lines), *controls, accent_color=accent)


def language_page(
    language: str, catalog: Catalog, locale: hikari.Locale | str, accent: int, *controls: ui.ContainerChild
) -> ui.Container:
    lines = [
        f"### {catalog.text(locale, 'starboard-language.title')}",
        catalog.text(locale, "starboard-language.current", language=catalog.text(language, "kit-language-name")),
        catalog.text(locale, "starboard-language.use"),
    ]
    return ui.Container(*(ui.TextDisplay(line) for line in lines), *controls, accent_color=accent)


def typed_emojis(config: Config, kind: EmojiKind.ValueType) -> str:
    """The board's emojis of one kind as `/settings emojis` takes them, such as `⭐ <:e:400>`."""
    return " ".join(emoji_markup(board_emoji.emoji) for board_emoji in config.emojis if board_emoji.kind == kind)


def emoji_markup(emoji: Emoji) -> str:
    # Discord draws a custom emoji by its id alone, and the name is not stored.
    return f"<:e:{emoji.custom_id}>" if emoji.HasField("custom_id") else emoji.unicode


def _permission_names(missing: Sequence[hikari.Permissions], catalog: Catalog, locale: hikari.Locale | str) -> str:
    return ", ".join(catalog.text(locale, BOARD_PERMISSIONS[permission]) for permission in missing)

from __future__ import annotations

import enum
from collections.abc import Iterable, Mapping, Sequence

import hikari
from librebots.kit import ApplicationEmojis, Catalog, HubRequestError
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    JUMP_LINK_BUTTON,
    JUMP_LINK_LINK,
    JUMP_LINK_MENTION,
    NAME_STYLE_DISPLAY_NAME,
    NAME_STYLE_NICKNAME,
    NAME_STYLE_USERNAME,
    ON_POST_DELETED_FREEZE,
    ON_POST_DELETED_NOTHING,
    ON_POST_DELETED_REPOST,
    ON_POST_DELETED_TRASH,
    POST_STYLE_COPY,
    POST_STYLE_FORWARD,
    REACT_ON_POST_NONE,
    REACT_ON_POST_UPVOTE,
    REACT_ON_POST_UPVOTE_DOWNVOTE,
    Config,
    Emoji,
    EmojiKind,
    JumpLink,
    NameStyle,
    OnPostDeleted,
    PostStyle,
    ReactOnPost,
    Settings,
    Tier,
)
from risa import ui

from starboard.ext.settings.checks import BOARD_PERMISSIONS

__all__ = [
    "JUMP_LINKS",
    "NAME_STYLES",
    "ON_POST_DELETED",
    "POST_LIMITS",
    "POST_STYLES",
    "REACT_ON_POST",
    "RED",
    "Page",
    "behaviour_page",
    "board_page",
    "counting_page",
    "emoji_markup",
    "emojis_page",
    "explain_refused_setting",
    "followed_behaviour",
    "followed_look",
    "language_page",
    "overview_page",
    "permissions_refusal",
    "post_page",
    "refusal",
    "shown_emojis",
    "tiers_page",
    "typed_emojis",
    "with_icon",
]

RED = 0xE24B4A
_REFUSED_SETTINGS = {
    "REASON_INVALID_EMOJI": "starboard-error-emoji",
    "REASON_INVALID_THRESHOLD": "starboard-error-threshold",
    "REASON_INVALID_SETTING": "starboard-error-setting",
    "REASON_LIMIT_REACHED": "starboard-error-limit",
}
# Each value's catalog key names it; `<key>-hint` says in a line what it does.
ON_POST_DELETED = {
    ON_POST_DELETED_NOTHING: "starboard-on-post-deleted.nothing",
    ON_POST_DELETED_REPOST: "starboard-on-post-deleted.repost",
    ON_POST_DELETED_FREEZE: "starboard-on-post-deleted.freeze",
    ON_POST_DELETED_TRASH: "starboard-on-post-deleted.trash",
}
REACT_ON_POST = {
    REACT_ON_POST_NONE: "starboard-react-on-post.none",
    REACT_ON_POST_UPVOTE: "starboard-react-on-post.upvote",
    REACT_ON_POST_UPVOTE_DOWNVOTE: "starboard-react-on-post.upvote-downvote",
}
POST_STYLES = {
    POST_STYLE_COPY: "starboard-post-style.copy",
    POST_STYLE_FORWARD: "starboard-post-style.forward",
}
NAME_STYLES = {
    NAME_STYLE_NICKNAME: "starboard-name-style.nickname",
    NAME_STYLE_DISPLAY_NAME: "starboard-name-style.display-name",
    NAME_STYLE_USERNAME: "starboard-name-style.username",
}
JUMP_LINKS = {
    JUMP_LINK_BUTTON: "starboard-jump-link.button",
    JUMP_LINK_LINK: "starboard-jump-link.link",
    JUMP_LINK_MENTION: "starboard-jump-link.mention",
}
# Each limit of a post by its setting: the lowest and the highest value the hub takes, and its catalog key.
POST_LIMITS = {
    "max_content": (1, 4000, "starboard-post-limits.content"),
    "max_images": (0, 10, "starboard-post-limits.images"),
    "max_embeds": (0, 10, "starboard-post-limits.embeds"),
}


class Page(enum.StrEnum):
    OVERVIEW = "overview"
    BOARD = "board"
    COUNTING = "counting"
    EMOJIS = "emojis"
    BEHAVIOUR = "behaviour"
    POST = "post"
    TIERS = "tiers"
    LANGUAGE = "language"


# An area's emoji file is named after its page, such as board.png.
_AREAS = {
    Page.BOARD: "starboard-board",
    Page.COUNTING: "starboard-counting",
    Page.EMOJIS: "starboard-emojis",
    Page.BEHAVIOUR: "starboard-behaviour",
    Page.POST: "starboard-post",
    Page.TIERS: "starboard-tiers",
    Page.LANGUAGE: "starboard-language",
}


def refusal(
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    key: str,
    *,
    hint: str | None = "hint",
    **args: str | int,
) -> ui.Container:
    """A red reply from `key`: its title behind the error emoji, its text, and in small print what to do.

    The texts take `args`. The small print is the attribute `hint` names; `None` leaves it out.
    """
    title = with_icon(icons.markup("error"), catalog.text(locale, f"{key}.title"))
    lines = [f"### {title}", catalog.text(locale, key, **args)]
    if hint is not None:
        lines.append(f"-# {catalog.text(locale, f'{key}.{hint}', **args)}")
    return ui.Container(*(ui.TextDisplay(line) for line in lines), accent_color=RED)


def permissions_refusal(
    channel_id: int,
    missing: Sequence[hikari.Permissions],
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> ui.Container:
    names = _permission_names(missing, catalog, locale)
    return refusal(catalog, icons, locale, "starboard-board-permissions", channel=f"<#{channel_id}>", permissions=names)


def explain_refused_setting(
    errors: Iterable[BaseException], catalog: Catalog, icons: ApplicationEmojis, locale: hikari.Locale | str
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
    return None if key is None else refusal(catalog, icons, locale, key)


def overview_page(
    config: Config,
    missing: Sequence[hikari.Permissions],
    avatar: str | None,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    opens: Mapping[Page, ui.Button],
) -> ui.Container:
    title, subtitle = (
        catalog.text(locale, "starboard-overview.title"),
        catalog.text(locale, "starboard-overview.subtitle"),
    )
    header = ui.TextDisplay(f"# {title}\n-# {subtitle}")
    children: list[ui.ContainerChild] = [
        header if avatar is None else ui.Section(header, accessory=ui.Thumbnail(avatar)),
        ui.Separator(),
    ]
    for page, key in _AREAS.items():
        area = with_icon(icons.markup(page.value), catalog.text(locale, f"{key}.title"))
        about = catalog.text(locale, f"{key}.subtitle")
        children.append(ui.Section(ui.TextDisplay(f"### {area}\n-# {about}"), accessory=opens[page]))
        if page is Page.BOARD and missing:
            children.append(_missing_permissions_warning(config.settings.channel_id, missing, catalog, icons, locale))
    return ui.Container(*children, accent_color=accent)


def board_page(
    config: Config,
    missing: Sequence[hikari.Permissions],
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    channels: ui.ChannelSelect,
    channel_link: ui.LinkButton | None,
    switch: ui.Button,
    back: ui.Button,
) -> ui.Container:
    settings = config.settings
    label = catalog.text(locale, "starboard-board.channel")
    channel: ui.ContainerChild = _labelled_value(label, f"### <#{settings.channel_id}>")
    if channel_link is not None:
        channel = ui.Section(ui.TextDisplay(f"### {label}"), accessory=channel_link)
    elif not settings.channel_id:
        no_channel, choose = (
            catalog.text(locale, "starboard-board.no-channel"),
            catalog.text(locale, "starboard-board.choose"),
        )
        channel = _labelled_value(label, f"{no_channel}\n-# {choose}")
    return ui.Container(
        _area_header(Page.BOARD, catalog, icons, locale),
        ui.Separator(),
        channel,
        *([_missing_permissions_warning(settings.channel_id, missing, catalog, icons, locale)] if missing else []),
        ui.Row(channels),
        ui.Separator(divider=False),
        ui.Section(ui.TextDisplay(f"### {catalog.text(locale, 'starboard-board.status')}"), accessory=switch),
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def counting_page(
    config: Config,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    numbers: ui.Button,
    own_reactions: ui.Button,
    bot_messages: ui.Button,
    back: ui.Button,
) -> ui.Container:
    settings = config.settings
    # Discord's highlighting colours numbers, which plain code blocks leave grey.
    required = f"```py\n{settings.required}\n```"
    remove_at = f"```py\n{settings.remove_at}\n```"
    if not settings.HasField("remove_at"):
        default = catalog.text(locale, "starboard-counting.remove-at-default")
        remove_at = f"```py\n{settings.required - 1}\n```\n-# {default}"
    return ui.Container(
        _area_header(Page.COUNTING, catalog, icons, locale),
        ui.Separator(),
        ui.Section(
            _labelled_value(catalog.text(locale, "starboard-counting.required"), required),
            _labelled_value(catalog.text(locale, "starboard-counting.remove-at"), remove_at),
            accessory=numbers,
        ),
        ui.Separator(divider=False),
        ui.Section(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-counting.own-reactions')}"), accessory=own_reactions
        ),
        ui.Section(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-counting.bot-messages')}"), accessory=bot_messages
        ),
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def emojis_page(
    config: Config,
    known: Mapping[int, hikari.CustomEmoji],
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    change: ui.Button,
    back: ui.Button,
) -> ui.Container:
    none = f"> *{catalog.text(locale, 'starboard-emojis.none')}*"
    shown: list[str] = []
    for kind in (EMOJI_KIND_UP, EMOJI_KIND_DOWN):
        drawn, deleted = shown_emojis(config, kind, known, catalog, locale)
        # A heading of nothing but emojis draws them large.
        lines = [f"> # {' '.join(drawn)}"] if drawn else []
        if deleted:
            lines.append(f"> -# {' · '.join(deleted)}")
        shown.append("\n".join(lines) or none)
    plus, minus = shown
    plus_hint = catalog.text(locale, "starboard-emojis.plus-hint")
    minus_hint = catalog.text(locale, "starboard-emojis.minus-hint")
    return ui.Container(
        _area_header(Page.EMOJIS, catalog, icons, locale),
        ui.Separator(),
        ui.Section(
            _labelled_value(catalog.text(locale, "starboard-emojis.plus"), f"-# {plus_hint}\n{plus}"),
            _labelled_value(catalog.text(locale, "starboard-emojis.minus"), f"-# {minus_hint}\n{minus}"),
            accessory=change,
        ),
        ui.TextDisplay(f"-# {catalog.text(locale, 'starboard-emojis.count', count=len(config.emojis))}"),
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def behaviour_page(
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    edits: ui.Button,
    deletions: ui.Button,
    deleted_post: ui.TextSelect,
    reactions: ui.TextSelect,
    back: ui.Button,
) -> ui.Container:
    return ui.Container(
        _area_header(Page.BEHAVIOUR, catalog, icons, locale),
        ui.Separator(),
        ui.Section(_explained_setting("starboard-sync-edits", catalog, locale), accessory=edits),
        ui.Section(_explained_setting("starboard-sync-deletes", catalog, locale), accessory=deletions),
        ui.Separator(divider=False),
        _explained_setting("starboard-on-post-deleted", catalog, locale),
        ui.Row(deleted_post),
        _explained_setting("starboard-react-on-post", catalog, locale),
        ui.Row(reactions),
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def post_page(
    config: Config,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    post_styles: ui.TextSelect,
    name_styles: ui.TextSelect,
    mention: ui.Button,
    avatar: ui.Button,
    reply: ui.Button,
    jump_links: ui.TextSelect,
    links_as_text: ui.Button,
    reupload: ui.Button,
    limits: ui.Button,
    back: ui.Button,
) -> ui.Container:
    settings = config.settings
    # Discord's highlighting colours numbers, which plain code blocks leave grey.
    numbers = [
        _labelled_value(
            catalog.text(locale, key),
            f"```py\n{getattr(settings, name)}\n```\n-# {catalog.text(locale, f'{key}-hint')}",
        )
        for name, (_, _, key) in POST_LIMITS.items()
    ]
    copy_only: tuple[ui.ContainerChild, ...] = ()
    copy_look: tuple[ui.ContainerChild, ...] = ()
    if settings.post_style != POST_STYLE_FORWARD:
        copy_only = (
            ui.Section(_explained_setting("starboard-show-avatar", catalog, locale), accessory=avatar),
            ui.Section(_explained_setting("starboard-show-reply", catalog, locale), accessory=reply),
        )
        copy_look = (
            ui.Section(_explained_setting("starboard-links-as-text", catalog, locale), accessory=links_as_text),
            ui.Section(_explained_setting("starboard-reupload-attachments", catalog, locale), accessory=reupload),
            ui.Separator(divider=False),
            ui.Section(*numbers, accessory=limits),
        )
    return ui.Container(
        _area_header(Page.POST, catalog, icons, locale),
        ui.Separator(),
        _explained_setting("starboard-post-style", catalog, locale),
        ui.Row(post_styles),
        ui.Separator(divider=False),
        _explained_setting("starboard-name-style", catalog, locale),
        ui.Row(name_styles),
        ui.Section(_explained_setting("starboard-mention-author", catalog, locale), accessory=mention),
        *copy_only,
        ui.Separator(divider=False),
        _explained_setting("starboard-jump-link", catalog, locale),
        ui.Row(jump_links),
        *copy_look,
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def tiers_page(
    config: Config,
    known: Mapping[int, hikari.CustomEmoji],
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    edits: Mapping[int, ui.Button],
    add: ui.Button | None,
    back: ui.Button,
) -> ui.Container:
    board_emoji = f"*{catalog.text(locale, 'starboard-tiers.board-emoji')}*"
    bot_color = f"*{catalog.text(locale, 'starboard-tiers.bot-color')}*"
    rows: list[ui.ContainerChild] = []
    emoji_from: Tier | None = None
    color_from: Tier | None = None
    for tier in sorted(config.tiers, key=lambda tier: tier.threshold):
        emoji_from = tier if tier.HasField("emoji") else emoji_from
        color_from = tier if tier.HasField("color") else color_from
        emoji, color = board_emoji, bot_color
        if (
            emoji_from is not None
            and emoji_from.emoji.HasField("custom_id")
            and emoji_from.emoji.custom_id not in known
        ):
            emoji = catalog.text(locale, "starboard-emojis.deleted", id=f"`{emoji_from.emoji.custom_id}`")
        elif emoji_from is not None:
            emoji = emoji_markup(emoji_from.emoji, known)
        if emoji_from is not None and emoji_from is not tier:
            emoji += f" *({catalog.text(locale, 'starboard-tiers.inherited', count=emoji_from.threshold)})*"
        if color_from is not None:
            color = f"`#{color_from.color:06X}`"
        if color_from is not None and color_from is not tier:
            color += f" *({catalog.text(locale, 'starboard-tiers.inherited', count=color_from.threshold)})*"
        heading = catalog.text(locale, "starboard-tiers.from", count=tier.threshold)
        rows.append(ui.Section(ui.TextDisplay(f"### {heading}\n{emoji} · {color}"), accessory=edits[tier.threshold]))
    if not rows:
        rows.append(ui.TextDisplay(f"-# {catalog.text(locale, 'starboard-tiers.none')}"))
    adding = (ui.Separator(divider=False), ui.Row(add)) if add is not None else ()
    return ui.Container(
        _area_header(Page.TIERS, catalog, icons, locale),
        ui.Separator(),
        *rows,
        *adding,
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def language_page(
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
    accent: int,
    languages: ui.TextSelect,
    back: ui.Button,
) -> ui.Container:
    return ui.Container(
        _area_header(Page.LANGUAGE, catalog, icons, locale),
        ui.Separator(),
        ui.TextDisplay(f"### {catalog.text(locale, 'starboard-language.current')}"),
        ui.Row(languages),
        ui.TextDisplay(f"-# {catalog.text(locale, 'starboard-language.panel')}"),
        ui.Separator(),
        ui.Row(back),
        accent_color=accent,
    )


def followed_behaviour(settings: Settings) -> tuple[OnPostDeleted.ValueType, ReactOnPost.ValueType]:
    """What a post deleted by hand leads to and how the bot reacts on its posts, as the posts follow them: an unset
    value as nothing and the first plus emoji."""
    return settings.on_post_deleted or ON_POST_DELETED_NOTHING, settings.react_on_post or REACT_ON_POST_UPVOTE


def followed_look(settings: Settings) -> tuple[PostStyle.ValueType, NameStyle.ValueType, JumpLink.ValueType]:
    """The style, the name and the link to the original as the posts follow them: an unset value as the copy, the
    display name and the message link."""
    return (
        settings.post_style or POST_STYLE_COPY,
        settings.name_style or NAME_STYLE_DISPLAY_NAME,
        settings.jump_link or JUMP_LINK_MENTION,
    )


def typed_emojis(config: Config, kind: EmojiKind.ValueType, known: Mapping[int, hikari.CustomEmoji]) -> str:
    """The board's emojis of one kind as `/settings emojis` takes them, such as `⭐ <a:party:400>`."""
    return " ".join(emoji_markup(board_emoji.emoji, known) for board_emoji in config.emojis if board_emoji.kind == kind)


def shown_emojis(
    config: Config,
    kind: EmojiKind.ValueType,
    known: Mapping[int, hikari.CustomEmoji],
    catalog: Catalog,
    locale: hikari.Locale | str,
) -> tuple[list[str], list[str]]:
    """The board's emojis of one kind that Discord can draw, and the custom ones the server deleted as their ids.

    `known` holds the server's custom emojis by id.
    """
    drawn: list[str] = []
    deleted: list[str] = []
    for board_emoji in config.emojis:
        if board_emoji.kind != kind:
            continue
        emoji = board_emoji.emoji
        if emoji.HasField("custom_id") and emoji.custom_id not in known:
            deleted.append(catalog.text(locale, "starboard-emojis.deleted", id=f"`{emoji.custom_id}`"))
        else:
            drawn.append(emoji_markup(emoji, known))
    return drawn, deleted


def emoji_markup(emoji: Emoji, known: Mapping[int, hikari.CustomEmoji]) -> str:
    """How Discord draws `emoji`; a custom one by its id alone when `known` does not hold its name."""
    if not emoji.HasField("custom_id"):
        return emoji.unicode
    found = known.get(emoji.custom_id)
    return f"<:e:{emoji.custom_id}>" if found is None else found.mention


def with_icon(icon: str, text: str) -> str:
    """`text` behind the emoji markup `icon`, or `text` alone when the bot has no such emoji."""
    return f"{icon} {text}" if icon else text


def _area_header(page: Page, catalog: Catalog, icons: ApplicationEmojis, locale: hikari.Locale | str) -> ui.TextDisplay:
    key = _AREAS[page]
    title = with_icon(icons.markup(page.value), catalog.text(locale, f"{key}.title"))
    return ui.TextDisplay(f"# {title}\n-# {catalog.text(locale, f'{key}.subtitle')}")


def _labelled_value(label: str, value: str) -> ui.TextDisplay:
    return ui.TextDisplay(f"### {label}\n{value}")


def _explained_setting(key: str, catalog: Catalog, locale: hikari.Locale | str) -> ui.TextDisplay:
    return _labelled_value(catalog.text(locale, key), f"-# {catalog.text(locale, f'{key}.hint')}")


def _missing_permissions_warning(
    channel_id: int,
    missing: Sequence[hikari.Permissions],
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> ui.TextDisplay:
    warning = catalog.text(locale, "starboard-board.missing", channel=f"<#{channel_id}>")
    names = _permission_names(missing, catalog, locale)
    return ui.TextDisplay(f"> {with_icon(icons.markup('warning'), f'**{warning}**')}\n> {names}")


def _permission_names(missing: Sequence[hikari.Permissions], catalog: Catalog, locale: hikari.Locale | str) -> str:
    return ", ".join(catalog.text(locale, BOARD_PERMISSIONS[permission]) for permission in missing)

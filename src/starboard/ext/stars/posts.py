from __future__ import annotations

import re

import hikari
from hikari.messages import MessageSnapshot
from librebots.kit import ApplicationEmojis, Catalog
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    JUMP_LINK_MENTION,
    JUMP_LINK_UNSPECIFIED,
    NAME_STYLE_DISPLAY_NAME,
    NAME_STYLE_UNSPECIFIED,
    POST_STYLE_COPY,
    POST_STYLE_UNSPECIFIED,
    REACT_ON_POST_UNSPECIFIED,
    REACT_ON_POST_UPVOTE,
    Config,
)
from risa import ui

from starboard.ext.stars.counting import Counts

__all__ = ["TEXT_LIMIT", "plus_emoji", "post_layout", "settings_not_built_yet"]

TEXT_LIMIT = 4000
_NAME_LIMIT = 40
_SNIPPET_LIMIT = 100
_FILES_LIMIT = 300
_EMBED_LIMIT = 250
_EMBED_FIELDS = 3
_MEDIA_TYPES = ("image/", "video/")
_MEDIA_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".mp4", ".mov", ".webm")
_MARKDOWN = re.compile(r"([\\*_~`|\[\]()])")


def post_layout(
    original: hikari.Message,
    guild_id: int,
    counts: Counts,
    config: Config,
    plus: hikari.UnicodeEmoji | hikari.CustomEmoji | None,
    catalog: Catalog,
    locale: str,
    icons: ApplicationEmojis,
    accent: int,
) -> ui.Container:
    """The copy of `original` that the board shows, with its texts in the guild's language `locale`.

    The author's name and avatar, the text up to `max_content` characters, the replied-to message as a snippet, up to
    `max_images` images and `max_embeds` embeds, and the count with `plus` beside the link to the original. The text is
    cut further when the message would hold more than Discord's 4000 characters of text otherwise.
    """
    settings = config.settings
    author = original.author
    name = author.display_name or author.username
    snapshot: MessageSnapshot | None = original.message_snapshots[0] if original.message_snapshots else None
    shown: hikari.Message | MessageSnapshot = snapshot or original

    when = f"<t:{int(original.timestamp.timestamp())}:f>"
    if snapshot is not None:
        when = f"{when} · {catalog.text(locale, 'starboard-post.forwarded')}"
    heading = f"### {_escape(_cut(name, _NAME_LIMIT))}\n-# {when}"
    avatar = ui.Thumbnail(
        str(author.display_avatar_url), description=catalog.text(locale, "starboard-post.avatar", author=name)
    )

    reply = ""
    replied = original.referenced_message
    if original.type == hikari.MessageType.REPLY and replied is not None:
        replied_name = "" if replied.author is hikari.UNDEFINED else replied.author.display_name or ""
        label = catalog.text(locale, "starboard-post.reply", author=f"**{_escape(_cut(replied_name, _NAME_LIMIT))}**")
        snippet = _escape(_cut(" ".join((replied.content or "").split()), _SNIPPET_LIMIT))
        reply = f"> -# {label}: {snippet}" if snippet else f"> -# {label}"

    media_files = [
        attachment
        for attachment in shown.attachments
        if (attachment.media_type or "").startswith(_MEDIA_TYPES)
        or attachment.filename.lower().endswith(_MEDIA_SUFFIXES)
    ]
    media = [
        ui.MediaGalleryItem(
            attachment.url, description=attachment.description, spoiler=attachment.filename.startswith("SPOILER_")
        )
        for attachment in media_files
    ]
    media.extend(
        ui.MediaGalleryItem(str(sticker.make_url()), description=sticker.name)
        for sticker in shown.stickers
        if sticker.format_type != hikari.StickerFormatType.LOTTIE
    )
    media = media[: settings.max_images]
    other_files = [_escape(attachment.filename) for attachment in shown.attachments if attachment not in media_files]
    files = _cut(f"-# 📎 {' · '.join(other_files)}", _FILES_LIMIT) if other_files else ""

    content = shown.content or ""
    embeds: list[ui.ContainerChild] = []
    embed_texts: list[str] = []
    for embed in shown.embeds[: settings.max_embeds]:
        lines: list[str] = []
        if embed.author is not None and embed.author.name:
            lines.append(f"-# {_escape(embed.author.name)}")
        if embed.title:
            lines.append(f"**[{_escape(embed.title)}]({embed.url})**" if embed.url else f"**{_escape(embed.title)}**")
        if embed.description:
            lines.append(embed.description)
        lines.extend(f"**{_escape(field.name)}**\n{field.value}" for field in embed.fields[:_EMBED_FIELDS])
        text = _cut("\n".join(f"> {line}" for line in "\n".join(lines).splitlines()), _EMBED_LIMIT)
        picture = embed.image or embed.thumbnail
        if not text and embed.video is not None and embed.video.proxy_url:
            picture = embed.video
            # Discord hides a GIF's link when the link is all the message says.
            if content.strip() == embed.url:
                content = ""
        if text:
            embed_texts.append(text)
            embeds.append(ui.TextDisplay(text))
        if picture is not None:
            embeds.append(ui.MediaGallery(ui.MediaGalleryItem(picture.url)))

    count = f"{plus.mention} **{counts.count}**" if plus is not None else f"**{counts.count}**"
    jump, arrow = original.make_link(guild_id), icons.markup("open")
    footer = f"{count} · {arrow} {jump}" if arrow else f"{count} · {jump}"

    room = TEXT_LIMIT - sum(len(text) for text in (heading, reply, files, *embed_texts, footer))
    content = _cut(content, min(settings.max_content, room))
    children: list[ui.ContainerChild] = [ui.Section(ui.TextDisplay(heading), accessory=avatar)]
    children.extend(ui.TextDisplay(text) for text in (reply, content) if text)
    if media:
        children.append(ui.MediaGallery(*media))
    if files:
        children.append(ui.TextDisplay(files))
    children.extend(embeds)
    children.extend((ui.Separator(), ui.TextDisplay(footer)))
    return ui.Container(*children, accent_color=accent)


def plus_emoji(config: Config, original: hikari.Message) -> hikari.UnicodeEmoji | hikari.CustomEmoji | None:
    """The board's first plus emoji, which the post shows its count with and the bot reacts with on the post."""
    board = next((board.emoji for board in config.emojis if board.kind == EMOJI_KIND_UP), None)
    if board is None:
        return None
    if not board.HasField("custom_id"):
        return hikari.UnicodeEmoji(board.unicode)
    # The hub keeps only the id; a reaction on the original knows the name and whether the emoji moves.
    reacted = next(
        (
            reaction.emoji
            for reaction in original.reactions
            if isinstance(reaction.emoji, hikari.CustomEmoji) and reaction.emoji.id == board.custom_id
        ),
        None,
    )
    return reacted or hikari.CustomEmoji(id=hikari.Snowflake(board.custom_id), name="e", is_animated=False)


def settings_not_built_yet(config: Config) -> list[str]:
    """The settings whose value the post cannot follow yet, so that it uses the default instead."""
    settings = config.settings
    differing = {
        "post_style": settings.post_style not in (POST_STYLE_UNSPECIFIED, POST_STYLE_COPY),
        "jump_link": settings.jump_link not in (JUMP_LINK_UNSPECIFIED, JUMP_LINK_MENTION),
        "name_style": settings.name_style not in (NAME_STYLE_UNSPECIFIED, NAME_STYLE_DISPLAY_NAME),
        "mention_author": settings.mention_author,
        "show_avatar": not settings.show_avatar,
        "show_reply": not settings.show_reply,
        "reupload_attachments": settings.reupload_attachments,
        "links_as_text": settings.links_as_text,
        "react_on_post": settings.react_on_post not in (REACT_ON_POST_UNSPECIFIED, REACT_ON_POST_UPVOTE),
        "tiers": bool(config.tiers),
    }
    return [name for name, differs in differing.items() if differs]


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…" if limit > 0 else ""


def _escape(text: str) -> str:
    return _MARKDOWN.sub(r"\\\1", text)

from __future__ import annotations

import re

import hikari
from hikari.messages import MessageSnapshot
from librebots.kit import Catalog
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    JUMP_LINK_MENTION,
    JUMP_LINK_UNSPECIFIED,
    NAME_STYLE_DISPLAY_NAME,
    NAME_STYLE_UNSPECIFIED,
    POST_STYLE_COPY,
    POST_STYLE_UNSPECIFIED,
    REACT_ON_POST_NONE,
    REACT_ON_POST_UPVOTE,
    REACT_ON_POST_UPVOTE_DOWNVOTE,
    Config,
    EmojiKind,
)
from risa import ui

from starboard.ext.stars.counting import Counts

__all__ = ["TEXT_LIMIT", "first_emoji", "post_layout", "post_reactions", "settings_not_built_yet"]

TEXT_LIMIT = 4000
_GALLERY_LIMIT = 10
_NAME_LIMIT = 40
_SNIPPET_LIMIT = 100
_FILES_LIMIT = 300
_TITLE_LIMIT = 80
_LINKED_TITLE_LIMIT = 180
_DESCRIPTION_LIMIT = 100
_EMBED_LIMIT = 250
_MEDIA_TYPES = ("image/", "video/")
_MEDIA_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".mp4", ".mov", ".webm")
_MARKDOWN = re.compile(r"([\\*_~`|\[\]()])")
# Where a GIF site keeps the looping image of the video Discord shows, as found on real media URLs of each site.
_GIF_OF_VIDEO = (
    (
        re.compile(r"https://media\d*\.tenor\.com/(?:m/)?([\w-]+)AAAPo/([\w.-]+)\.mp4(?:\?\S*)?"),
        r"https://media.tenor.com/\1AAAAd/\2.gif",
    ),
    (re.compile(r"(https://media\d*\.giphy\.com/media/(?:[\w.-]+/)+)giphy\.mp4(?:\?\S*)?"), r"\1giphy.gif"),
)
_ANIMATED_THUMBNAIL = re.compile(r"https://static\.klipy\.com/\S+\.webp(?:\?\S*)?|https://\S+\.gif(?:\?\S*)?", re.I)
_REACTION_KINDS = {
    REACT_ON_POST_NONE: (),
    REACT_ON_POST_UPVOTE: (EMOJI_KIND_UP,),
    REACT_ON_POST_UPVOTE_DOWNVOTE: (EMOJI_KIND_UP, EMOJI_KIND_DOWN),
}


def post_layout(
    original: hikari.Message,
    guild_id: int,
    counts: Counts,
    config: Config,
    plus: hikari.UnicodeEmoji | hikari.CustomEmoji | None,
    catalog: Catalog,
    locale: str,
    accent: int,
) -> list[ui.TopLevelComponent]:
    """The post of `original` on the board, with its texts in the guild's language `locale`.

    A line with `plus`, the count and the link to the original, then a container with the author's name and
    avatar, the replied-to message as a snippet, the text up to `max_content` characters, link previews in short, one
    gallery with up to `max_images` images and the pictures of up to `max_embeds` embeds, and the time. The text is
    cut further when the message would hold more than Discord's 4000 characters of text.
    """
    settings = config.settings
    author = original.author
    name = author.display_name or author.username
    snapshot: MessageSnapshot | None = original.message_snapshots[0] if original.message_snapshots else None
    shown: hikari.Message | MessageSnapshot = snapshot or original

    emoji = "" if plus is None else f"{plus.mention} "
    count_line = f"{emoji}**{counts.count}** | {original.make_link(guild_id)}"
    heading = f"**{_escape(_cut(name, _NAME_LIMIT))}**"
    replied = original.referenced_message
    if original.type == hikari.MessageType.REPLY and replied is not None:
        replied_name = "" if replied.author is hikari.UNDEFINED else replied.author.display_name or ""
        label = catalog.text(locale, "starboard-post.reply", author=f"**{_escape(_cut(replied_name, _NAME_LIMIT))}**")
        snippet = _escape(_cut(" ".join((replied.content or "").split()), _SNIPPET_LIMIT))
        heading += f"\n> -# {label}: {snippet}" if snippet else f"\n> -# {label}"
    stamp = f"<t:{int(original.timestamp.timestamp())}:f>"
    when = f"-# {stamp}" if snapshot is None else f"-# {catalog.text(locale, 'starboard-post.forwarded')} · {stamp}"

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
    previews: list[str] = []
    embedded: list[ui.MediaGalleryItem] = []
    for embed in shown.embeds[: settings.max_embeds]:
        # Discord plays a proxied video (a GIF, a video file) itself; a preview without text is an image link.
        if embed.video is not None and embed.video.proxy_url:
            video = embed.video.url
            # A gallery loops a GIF silently only as an image; it gives a video controls.
            looping = next(
                (found.expand(gif) for pattern, gif in _GIF_OF_VIDEO if (found := pattern.fullmatch(video))), None
            )
            thumbnail = "" if embed.thumbnail is None else embed.thumbnail.url
            if looping is None and _ANIMATED_THUMBNAIL.fullmatch(thumbnail):
                looping = thumbnail
            embedded.append(ui.MediaGalleryItem(looping or video))
            continue
        picture = embed.image or embed.thumbnail
        if not embed.title and not embed.description:
            if picture is not None:
                embedded.append(ui.MediaGalleryItem(picture.url))
            continue
        lines: list[str] = []
        if embed.title:
            title = _escape(_cut(" ".join(embed.title.split()), _TITLE_LIMIT))
            linked = f"> **[{title}]({embed.url})**"
            lines.append(linked if embed.url and len(linked) <= _LINKED_TITLE_LIMIT else f"> **{title}**")
        if embed.description:
            lines.append(f"> -# {_escape(_cut(' '.join(embed.description.split()), _DESCRIPTION_LIMIT))}")
        previews.append(_cut("\n".join(lines), _EMBED_LIMIT))
        if picture is not None:
            embedded.append(ui.MediaGalleryItem(picture.url))
    # The media or the preview Discord made of a message that is only a link stands for the link.
    only_a_link = len(content.split()) == 1 and content.strip().startswith(("https://", "http://"))
    embedded = embedded[: _GALLERY_LIMIT - len(media)]
    media.extend(embedded)
    if only_a_link and (previews or embedded):
        content = ""

    room = TEXT_LIMIT - sum(len(text) for text in (count_line, heading, *previews, files, when)) - 1
    content = _cut(content, min(settings.max_content, room))
    text = f"{heading}\n{content}" if content else heading
    avatar = ui.Thumbnail(
        str(author.display_avatar_url), description=catalog.text(locale, "starboard-post.avatar", author=name)
    )
    children: list[ui.ContainerChild] = [ui.Section(ui.TextDisplay(text), accessory=avatar)]
    children.extend(ui.TextDisplay(preview) for preview in previews)
    if media:
        children.append(ui.MediaGallery(*media))
    if files:
        children.append(ui.TextDisplay(files))
    children.append(ui.TextDisplay(when))
    return [ui.TextDisplay(count_line), ui.Container(*children, accent_color=accent)]


def post_reactions(config: Config, original: hikari.Message) -> list[hikari.UnicodeEmoji | hikari.CustomEmoji]:
    """The emojis the bot reacts with on the post of `original`, as the board's "react on post" says."""
    kinds = _REACTION_KINDS.get(config.settings.react_on_post, (EMOJI_KIND_UP,))
    return [emoji for kind in kinds if (emoji := first_emoji(config, kind, original)) is not None]


def first_emoji(
    config: Config, kind: EmojiKind.ValueType, original: hikari.Message
) -> hikari.UnicodeEmoji | hikari.CustomEmoji | None:
    """The board's first emoji of `kind`; the first plus emoji is the one the post shows its count with."""
    first = next((board_emoji.emoji for board_emoji in config.emojis if board_emoji.kind == kind), None)
    if first is None:
        return None
    if not first.HasField("custom_id"):
        return hikari.UnicodeEmoji(first.unicode)
    # The hub keeps only the id; a reaction on the original knows the name and whether the emoji moves.
    reacted = next(
        (
            reaction.emoji
            for reaction in original.reactions
            if isinstance(reaction.emoji, hikari.CustomEmoji) and reaction.emoji.id == first.custom_id
        ),
        None,
    )
    return reacted or hikari.CustomEmoji(id=hikari.Snowflake(first.custom_id), name="e", is_animated=False)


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
        "tiers": bool(config.tiers),
    }
    return [name for name, differs in differing.items() if differs]


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…" if limit > 0 else ""


def _escape(text: str) -> str:
    return _MARKDOWN.sub(r"\\\1", text)

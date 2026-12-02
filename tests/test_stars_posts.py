from __future__ import annotations

from datetime import datetime
from typing import Any

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    JUMP_LINK_BUTTON,
    NAME_STYLE_NICKNAME,
    POST_STYLE_FORWARD,
    REACT_ON_POST_NONE,
    BoardEmoji,
    Config,
    Emoji,
    Tier,
)
from risa import ui
from stars_bot import (
    ACCENT,
    CHANNEL,
    GUILD,
    LINK,
    OPEN_ICON,
    ORIGINAL,
    WHEN,
    Discord,
    Engine,
    Post,
    board_config,
    message,
    user,
)

from starboard.ext.stars.counting import Counts
from starboard.ext.stars.posts import TEXT_LIMIT, plus_emoji, post_layout, settings_not_built_yet

STAR = "⭐"
THREE = Counts(upvotes=3, downvotes=0)
HEADING = f"### Alice\n-# <t:{int(datetime.fromisoformat(WHEN).timestamp())}:f>"
FOOTER = f"{STAR} **3** · {OPEN_ICON} {LINK}"


def attachment(number: int, filename: str, content_type: str | None, **fields: Any) -> dict[str, Any]:
    url = f"https://cdn.discordapp.com/attachments/{CHANNEL}/{number}/{filename}?ex=1&is=2&hm=3"
    return {
        "id": str(number),
        "filename": filename,
        "size": 1000,
        "url": url,
        "proxy_url": url.replace("cdn", "media"),
        **({"content_type": content_type} if content_type else {}),
        **fields,
    }


def embed(**fields: Any) -> dict[str, Any]:
    return {"type": "rich", **fields}


def image(url: str) -> dict[str, Any]:
    return {"url": url, "proxy_url": f"https://images-ext-1.discordapp.net/external/{url}"}


def shown(
    engine: Engine,
    discord: Discord,
    payload: dict[str, Any],
    config: Config | None = None,
    locale: str = "en-US",
    counts: Counts = THREE,
) -> Post:
    discord.add(payload)
    original = discord.entities.deserialize_message({**payload, "reactions": discord.reactions_of(int(payload["id"]))})
    config = config or board_config()
    layout = post_layout(
        original, GUILD, counts, config, plus_emoji(config, original), engine.catalog, locale, engine.icons, ACCENT
    )
    return Post(ui.render(layout).components)


async def test_shows_the_author_the_text_and_the_count_with_the_link(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message())

    assert post.accent == ACCENT
    assert post.texts == [HEADING, "Look at this", FOOTER]
    assert post.kinds == [
        hikari.ComponentType.SECTION,
        hikari.ComponentType.TEXT_DISPLAY,
        hikari.ComponentType.SEPARATOR,
        hikari.ComponentType.TEXT_DISPLAY,
    ]
    assert post.thumbnail["media"]["url"].startswith("https://cdn.discordapp.com/embed/avatars/")
    assert post.thumbnail["description"] == "Alice's avatar"


async def test_speaks_the_guilds_language(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="Was meint ihr?", author=user(1, "bob"))
    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied), locale="de")

    assert post.texts[1] == "> -# Antwort auf **Bob**: Was meint ihr?"
    assert post.thumbnail["description"] == "Avatar von Alice"


async def test_shows_the_replied_to_message_as_a_short_snippet(engine: Engine, discord: Discord) -> None:
    long_text = "First *line*\nsecond line " + "word " * 40
    replied = message(499, content=long_text, author=user(1, "bob"))

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied))

    snippet = post.texts[1].removeprefix("> -# Replying to **Bob**: ")
    assert snippet.startswith(r"First \*line\* second line word")
    assert snippet.endswith("…")
    assert len(snippet.replace("\\", "")) == 100


async def test_a_reply_to_a_message_without_text_names_only_its_author(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="", author=user(1, "bob"))

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied))

    assert post.texts[1] == "> -# Replying to **Bob**"


async def test_shows_up_to_max_images_and_names_other_files(engine: Engine, discord: Discord) -> None:
    files = [
        attachment(1, "cat.png", "image/png", description="A cat"),
        attachment(2, "SPOILER_dog.jpg", "image/jpeg"),
        attachment(3, "clip.mp4", "video/mp4"),
        attachment(4, "old.gif", None),
        attachment(5, "fifth.webp", "image/webp"),
        attachment(6, "report.pdf", "application/pdf"),
    ]

    post = shown(engine, discord, message(attachments=files))

    (gallery,) = post.galleries
    assert [item["media"]["url"] for item in gallery] == [file["url"] for file in files[:4]]
    assert [item.get("spoiler", False) for item in gallery] == [False, True, False, False]
    assert gallery[0]["description"] == "A cat"
    assert post.texts[2] == "-# 📎 report.pdf"


async def test_shows_stickers_discord_can_draw_as_images(engine: Engine, discord: Discord) -> None:
    stickers = [{"id": "11", "name": "wave", "format_type": 1}, {"id": "12", "name": "dance", "format_type": 3}]

    post = shown(engine, discord, message(content="", sticker_items=stickers))

    assert post.media == ["https://media.discordapp.net/stickers/11.png?size=4096&passthrough=false"]


async def test_shows_embeds_as_quoted_text_with_their_pictures(engine: Engine, discord: Discord) -> None:
    article = embed(
        author={"name": "The *Paper*"},
        title="Stars [rise]",
        url="https://example.org/stars",
        description="Line one\nLine two",
        fields=[{"name": "When", "value": "Today", "inline": False}],
        thumbnail=image("https://example.org/thumb.png"),
    )
    photo = embed(image=image("https://example.org/photo.jpg"))

    post = shown(engine, discord, message(content="https://example.org/stars", embeds=[article, photo]))

    assert post.texts[2] == (
        "> -# The \\*Paper\\*\n"
        "> **[Stars \\[rise\\]](https://example.org/stars)**\n"
        "> Line one\n"
        "> Line two\n"
        "> **When**\n"
        "> Today"
    )
    assert post.media == ["https://example.org/thumb.png", "https://example.org/photo.jpg"]


async def test_shows_up_to_max_embeds(engine: Engine, discord: Discord) -> None:
    embeds = [embed(title=f"Embed {number}") for number in range(6)]

    post = shown(engine, discord, message(embeds=embeds), config=board_config(max_embeds=2))

    assert [text for text in post.texts if text.startswith("> **Embed")] == ["> **Embed 0**", "> **Embed 1**"]


async def test_a_gif_shows_as_the_gif_without_its_link(engine: Engine, discord: Discord) -> None:
    link = "https://tenor.com/view/stars-123"
    gif = embed(
        type="gifv",
        url=link,
        thumbnail=image("https://media.tenor.com/stars.png"),
        video=image("https://media.tenor.com/stars.mp4"),
    )

    post = shown(engine, discord, message(content=link, embeds=[gif]))

    assert post.texts == [HEADING, FOOTER]
    assert post.media == ["https://media.tenor.com/stars.mp4"]


async def test_shows_a_forwarded_message(engine: Engine, discord: Discord) -> None:
    snapshot = {
        "message": {
            "type": 0,
            "content": "Forwarded words",
            "timestamp": WHEN,
            "attachments": [attachment(1, "cat.png", "image/png")],
        }
    }

    post = shown(
        engine,
        discord,
        message(
            content="",
            message_snapshots=[snapshot],
            message_reference={"type": 1, "message_id": "1", "channel_id": "2"},
        ),
    )

    assert post.texts == [f"{HEADING} · Forwarded", "Forwarded words", FOOTER]
    assert len(post.media) == 1


async def test_cuts_the_text_to_max_content(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(content="x" * 1500))

    assert post.texts[1] == "x" * 999 + "…"


async def test_escapes_the_authors_name(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(author=user(400, "a_*b*_")))

    assert post.texts[0].startswith(r"### A\_\*B\*\_")


async def test_leaves_the_arrow_out_without_the_icon(engine: Engine, discord: Discord) -> None:
    engine.icons.markup.side_effect = dict[str, str]().get

    post = shown(engine, discord, message())

    assert post.texts[-1] == f"{STAR} **3** · {LINK}"


async def test_shows_the_count_with_a_custom_plus_emoji_as_reacted(engine: Engine, discord: Discord) -> None:
    config = board_config()
    config.ClearField("emojis")
    config.emojis.append(BoardEmoji(emoji=Emoji(custom_id=900), kind=EMOJI_KIND_UP))
    discord.animated.add(900)
    discord.react(ORIGINAL, 900, user(1, "bob"))

    post = shown(engine, discord, message(), config=config)

    assert post.texts[-1].startswith("<a:party:900> **3**")


def test_a_custom_plus_emoji_nobody_used_yet_is_drawn_by_its_id(discord: Discord) -> None:
    config = board_config()
    config.ClearField("emojis")
    config.emojis.append(BoardEmoji(emoji=Emoji(custom_id=900), kind=EMOJI_KIND_UP))
    original = discord.entities.deserialize_message({**message(), "reactions": []})

    emoji = plus_emoji(config, original)

    assert isinstance(emoji, hikari.CustomEmoji)
    assert (emoji.id, emoji.mention) == (900, "<:e:900>")


@pytest.mark.parametrize("max_images", [0, 4, 10])
async def test_stays_within_discords_limits(engine: Engine, discord: Discord, max_images: int) -> None:
    config = board_config(max_content=4000, max_images=max_images, max_embeds=10)
    config.ClearField("emojis")
    config.emojis.append(BoardEmoji(emoji=Emoji(custom_id=900), kind=EMOJI_KIND_UP))
    discord.animated.add(900)
    discord.react(ORIGINAL, 900, user(1, "bob"))
    replied = message(499, content="*_" * 2000, author=user(1, "b_" * 16))
    embeds = [
        embed(
            author={"name": "*" * 256},
            title="_" * 256,
            url="https://example.org/" + "a" * 200,
            description="d\n" * 2000,
            fields=[{"name": "*" * 256, "value": "v" * 1024, "inline": True}] * 25,
            image=image(f"https://example.org/{number}.png"),
        )
        for number in range(10)
    ]
    files = [attachment(number, f"{'_' * 60}{number}.png", "image/png") for number in range(10)]
    files += [attachment(100 + number, f"{'*' * 60}{number}.zip", "application/zip") for number in range(10)]

    post = shown(
        engine,
        discord,
        message(
            author=user(400, "*_" * 16),
            content="y" * 4000,
            type=hikari.MessageType.REPLY,
            referenced_message=replied,
            embeds=embeds,
            attachments=files,
        ),
        config=config,
        counts=Counts(upvotes=1000, downvotes=0),
    )

    assert post.text_length <= TEXT_LIMIT
    assert post.size <= 40
    assert all(len(gallery) <= 10 for gallery in post.galleries)
    assert len(post.media) == max_images + 10
    content = next(text for text in post.texts if text.startswith("y"))
    assert content.endswith("…")


def test_names_the_settings_posts_cannot_follow_yet() -> None:
    config = board_config(
        post_style=POST_STYLE_FORWARD,
        jump_link=JUMP_LINK_BUTTON,
        name_style=NAME_STYLE_NICKNAME,
        mention_author=True,
        show_avatar=False,
        show_reply=False,
        reupload_attachments=True,
        links_as_text=True,
        react_on_post=REACT_ON_POST_NONE,
    )
    config.tiers.append(Tier(threshold=5, color=0xFFFFFF))

    assert settings_not_built_yet(board_config()) == []
    assert settings_not_built_yet(config) == [
        "post_style",
        "jump_link",
        "name_style",
        "mention_author",
        "show_avatar",
        "show_reply",
        "reupload_attachments",
        "links_as_text",
        "react_on_post",
        "tiers",
    ]

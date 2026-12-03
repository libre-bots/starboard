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
from stars_bot import ACCENT, CHANNEL, GUILD, LINK, ORIGINAL, WHEN, Discord, Engine, Post, board_config, message, user

from starboard.ext.stars.counting import Counts
from starboard.ext.stars.posts import TEXT_LIMIT, plus_emoji, post_layout, settings_not_built_yet

STAR = "⭐"
THREE = Counts(upvotes=3, downvotes=0)
COUNT_LINE = f"{STAR} **3** | {LINK}"
TIME = f"-# <t:{int(datetime.fromisoformat(WHEN).timestamp())}:f>"
LONG_TEXT = "A message long enough to stand beside the avatar of its author"
KLIPY = "https://klipy.com/gifs/dancing-star"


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


def picture(url: str, proxied: bool = True) -> dict[str, Any]:
    return {"url": url, **({"proxy_url": f"https://images-ext-1.discordapp.net/external/x/{url}"} if proxied else {})}


def preview(**fields: Any) -> dict[str, Any]:
    return {"type": "rich", **fields}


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
    layout = post_layout(original, GUILD, counts, config, plus_emoji(config, original), engine.catalog, locale, ACCENT)
    return Post(ui.render(layout).components)


async def test_shows_the_count_above_and_the_message_with_its_time_below(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message())

    assert post.count_line == COUNT_LINE
    assert post.accent == ACCENT
    assert post.texts == ["**Alice**\nLook at this", TIME]
    assert post.kinds == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.TEXT_DISPLAY]


async def test_shows_the_avatar_beside_text_long_enough_to_fill_its_height(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(content=LONG_TEXT))

    assert post.kinds == [hikari.ComponentType.SECTION, hikari.ComponentType.TEXT_DISPLAY]
    assert post.texts == [f"**Alice**\n{LONG_TEXT}", TIME]
    assert post.thumbnail["media"]["url"].startswith("https://cdn.discordapp.com/embed/avatars/")
    assert post.thumbnail["description"] == "Alice's avatar"


async def test_shows_the_replied_to_message_small_and_quoted_above_the_text(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="What do you think?", author=user(1, "bob"))

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied))

    assert post.texts[0] == "**Alice**\n> -# Replying to **Bob**: What do you think?\nLook at this"
    assert post.kinds[0] == hikari.ComponentType.SECTION


async def test_speaks_the_guilds_language(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="Was meint ihr?", author=user(1, "bob"))
    snapshot = {"message": {"type": 0, "content": "Hallo", "timestamp": WHEN}}

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied), locale="de")
    forwarded = shown(
        engine,
        discord,
        message(
            ORIGINAL + 1,
            content="",
            message_snapshots=[snapshot],
            message_reference={"type": 1, "message_id": "1", "channel_id": "2"},
        ),
        locale="de",
    )

    assert post.texts[0] == "**Alice**\n> -# Antwort auf **Bob**: Was meint ihr?\nLook at this"
    assert post.thumbnail["description"] == "Avatar von Alice"
    assert forwarded.texts[-1] == TIME.replace("-# ", "-# Weitergeleitet · ")


async def test_cuts_the_replied_to_message_to_a_short_snippet(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="First *line*\nsecond line " + "word " * 40, author=user(1, "bob"))

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied))

    snippet = post.texts[0].splitlines()[1].removeprefix("> -# Replying to **Bob**: ")
    assert snippet.startswith(r"First \*line\* second line word")
    assert snippet.endswith("…")
    assert len(snippet.replace("\\", "")) == 100


async def test_a_reply_to_a_message_without_text_names_only_its_author(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="", author=user(1, "bob"))

    post = shown(engine, discord, message(type=hikari.MessageType.REPLY, referenced_message=replied))

    assert post.texts[0] == "**Alice**\n> -# Replying to **Bob**\nLook at this"


async def test_shows_images_videos_and_previews_in_one_gallery(engine: Engine, discord: Discord) -> None:
    files = [
        attachment(1, "cat.png", "image/png", description="A cat"),
        attachment(2, "SPOILER_dog.jpg", "image/jpeg"),
        attachment(3, "clip.mp4", "video/mp4"),
        attachment(4, "old.gif", None),
        attachment(5, "fifth.webp", "image/webp"),
        attachment(6, "report.pdf", "application/pdf"),
    ]
    gif = preview(url=KLIPY, video=picture("https://static.klipy.com/star.mp4"))

    post = shown(engine, discord, message(attachments=files, embeds=[gif]))

    (gallery,) = post.galleries
    assert [item["media"]["url"] for item in gallery] == [
        *(file["url"] for file in files[:4]),
        "https://static.klipy.com/star.mp4",
    ]
    assert [item.get("spoiler", False) for item in gallery] == [False, True, False, False, False]
    assert gallery[0]["description"] == "A cat"
    assert post.texts == ["**Alice**\nLook at this", "-# 📎 report.pdf", TIME]


async def test_a_klipy_gif_shows_as_its_animated_thumbnail(engine: Engine, discord: Discord) -> None:
    media = "https://static.klipy.com/ii/c3a19a0b747a76e98651f2b9a3cca5ff/ff/5b"
    gif = preview(
        type="gifv",
        url=KLIPY,
        title="Charlie Day GIF",
        provider={"name": "Klipy"},
        thumbnail=picture(f"{media}/OI3znYmm.webp"),
        video=picture(f"{media}/z4GeWEMwVV0YtAMrKwMO.mp4"),
    )

    post = shown(engine, discord, message(content=KLIPY, embeds=[gif]))

    assert post.texts == ["**Alice**", TIME]
    assert post.media == [f"{media}/OI3znYmm.webp"]


async def test_a_tenor_gif_shows_as_tenors_gif_of_its_video(engine: Engine, discord: Discord) -> None:
    link = "https://tenor.com/view/rickroll-roll-rick-never-gonna-give-you-up-never-gonna-gif-22954713"
    gif = preview(
        type="gifv",
        url=link,
        provider={"name": "Tenor"},
        thumbnail=picture("https://media.tenor.com/x8v1oNUOmg4AAAAe/rickroll-roll.png"),
        video=picture("https://media.tenor.com/x8v1oNUOmg4AAAPo/rickroll-roll.mp4"),
    )

    post = shown(engine, discord, message(content=link, embeds=[gif]))

    assert post.texts == ["**Alice**", TIME]
    assert post.media == ["https://media.tenor.com/x8v1oNUOmg4AAAAd/rickroll-roll.gif"]


async def test_a_giphy_gif_shows_as_giphys_gif_of_its_video(engine: Engine, discord: Discord) -> None:
    folder = "https://media2.giphy.com/media/v1.Y2lkPTc5MGI3NjEx/Ju7l5y9osyymQ"
    gif = preview(
        type="gifv",
        url="https://giphy.com/gifs/rick-astley-Ju7l5y9osyymQ",
        provider={"name": "GIPHY"},
        thumbnail=picture(f"{folder}/giphy_s.gif"),
        video=picture(f"{folder}/giphy.mp4?cid=1&rid=giphy.mp4"),
    )

    post = shown(engine, discord, message(embeds=[gif]))

    assert post.media == [f"{folder}/giphy.gif"]


@pytest.mark.parametrize("thumbnail", [None, "https://example.org/still.jpg", "https://example.org/still.webp"])
async def test_a_video_without_an_animated_image_stays_a_video(
    engine: Engine, discord: Discord, thumbnail: str | None
) -> None:
    link = "https://example.org/clip.mp4"
    video = preview(
        type="video", url=link, video=picture(link), **({"thumbnail": picture(thumbnail)} if thumbnail else {})
    )

    post = shown(engine, discord, message(content=link, embeds=[video]))

    assert post.texts == ["**Alice**", TIME]
    assert post.media == [link]


async def test_an_image_link_shows_only_the_image(engine: Engine, discord: Discord) -> None:
    link = "https://example.org/star.png"
    image_link = preview(type="image", url=link, thumbnail=picture(link))

    post = shown(engine, discord, message(content=link, embeds=[image_link]))

    assert post.texts == ["**Alice**", TIME]
    assert post.media == [link]


async def test_shows_a_link_preview_in_short_without_the_link_itself(engine: Engine, discord: Discord) -> None:
    link = "https://example.org/stars"
    article = preview(
        author={"name": "The Paper"},
        title="Stars [rise]",
        url=link,
        description="Line one\nLine two",
        fields=[{"name": "When", "value": "Today", "inline": False}],
        thumbnail=picture("https://example.org/thumb.png"),
    )
    video = preview(
        type="video",
        url="https://www.youtube.com/watch?v=1",
        title="A video",
        thumbnail=picture("https://i.ytimg.com/1.jpg"),
        video=picture("https://www.youtube.com/embed/1", proxied=False),
    )

    post = shown(engine, discord, message(content=link, embeds=[article, video]))

    assert post.texts == [
        "**Alice**",
        f"> **[Stars \\[rise\\]]({link})**\n> -# Line one Line two",
        "> **[A video](https://www.youtube.com/watch?v=1)**",
        TIME,
    ]
    assert post.media == ["https://example.org/thumb.png", "https://i.ytimg.com/1.jpg"]


async def test_keeps_a_link_with_words_around_it(engine: Engine, discord: Discord) -> None:
    gif = preview(url=KLIPY, video=picture("https://static.klipy.com/star.mp4"))

    post = shown(engine, discord, message(content=f"look {KLIPY}", embeds=[gif]))

    assert post.texts[0] == f"**Alice**\nlook {KLIPY}"


async def test_keeps_a_link_nothing_was_made_of(engine: Engine, discord: Discord) -> None:
    files = [attachment(1, "cat.png", "image/png")]

    post = shown(engine, discord, message(content="https://example.org", attachments=files))

    assert post.texts[0] == "**Alice**\nhttps://example.org"


async def test_shows_up_to_max_embeds(engine: Engine, discord: Discord) -> None:
    embeds = [preview(title=f"Embed {number}") for number in range(6)]

    post = shown(engine, discord, message(embeds=embeds), config=board_config(max_embeds=2))

    assert post.texts[1:3] == ["> **Embed 0**", "> **Embed 1**"]
    assert len(post.texts) == 4


async def test_shows_stickers_discord_can_draw_as_images(engine: Engine, discord: Discord) -> None:
    stickers = [{"id": "11", "name": "wave", "format_type": 1}, {"id": "12", "name": "dance", "format_type": 3}]

    post = shown(engine, discord, message(content="", sticker_items=stickers))

    assert post.media == ["https://media.discordapp.net/stickers/11.png?size=4096&passthrough=false"]
    assert post.texts == ["**Alice**", TIME]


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

    assert post.texts == ["**Alice**\nForwarded words", TIME.replace("-# ", "-# Forwarded · ")]
    assert len(post.media) == 1


async def test_cuts_the_text_to_max_content(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(content="x" * 1500))

    assert post.texts[0] == "**Alice**\n" + "x" * 999 + "…"


async def test_escapes_the_authors_name(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(author=user(400, "a_*b*_")))

    assert post.texts[0].startswith(r"**A\_\*B\*\_**")


async def test_shows_the_count_with_a_custom_plus_emoji_as_reacted(engine: Engine, discord: Discord) -> None:
    config = board_config()
    config.ClearField("emojis")
    config.emojis.append(BoardEmoji(emoji=Emoji(custom_id=900), kind=EMOJI_KIND_UP))
    discord.animated.add(900)
    discord.react(ORIGINAL, 900, user(1, "bob"))

    post = shown(engine, discord, message(), config=config)

    assert post.count_line == f"<a:party:900> **3** | {LINK}"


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
        preview(
            title="_" * 256,
            url="https://example.org/" + "a" * 60,
            description="*" * 4000,
            image=picture(f"https://example.org/{number}.png"),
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
    (gallery,) = post.galleries
    assert len(gallery) == 10
    assert post.media[:max_images] == [file["url"] for file in files[:max_images]]
    assert post.texts[0].endswith("…")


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


async def test_keeps_a_link_whose_media_finds_no_room_in_the_gallery(engine: Engine, discord: Discord) -> None:
    files = [attachment(number, f"{number}.png", "image/png") for number in range(10)]
    gif = preview(url=KLIPY, video=picture("https://static.klipy.com/star.mp4"))

    post = shown(engine, discord, message(content=KLIPY, attachments=files, embeds=[gif]), board_config(max_images=10))

    assert post.texts[0] == f"**Alice**\n{KLIPY}"
    assert post.media == [file["url"] for file in files]

from __future__ import annotations

from datetime import datetime
from typing import Any

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    JUMP_LINK_BUTTON,
    JUMP_LINK_LINK,
    JUMP_LINK_MENTION,
    JUMP_LINK_UNSPECIFIED,
    NAME_STYLE_DISPLAY_NAME,
    NAME_STYLE_NICKNAME,
    NAME_STYLE_UNSPECIFIED,
    NAME_STYLE_USERNAME,
    POST_STYLE_FORWARD,
    BoardEmoji,
    Config,
    Emoji,
    NameStyle,
    Tier,
)
from risa import ui
from stars_bot import (
    ACCENT,
    AUTHOR,
    GUILD,
    LINK,
    ORIGINAL,
    WHEN,
    CountMessage,
    Discord,
    Engine,
    Post,
    attachment,
    board_config,
    member,
    message,
    user,
)

from starboard.ext.stars.counting import Counts
from starboard.ext.stars.posts import (
    TEXT_LIMIT,
    can_be_forwarded,
    count_message_content,
    first_emoji,
    post_layout,
    post_look,
)

STAR = "⭐"
THREE = Counts(upvotes=3, downvotes=0)
COUNT_LINE = f"{STAR} **3** | {LINK}"
TIME = f"-# <t:{int(datetime.fromisoformat(WHEN).timestamp())}:f>"
KLIPY = "https://klipy.com/gifs/dancing-star"
POLL = {
    "question": {"text": "Pizza or pasta?"},
    "answers": [{"answer_id": 1, "poll_media": {"text": "Pizza"}}, {"answer_id": 2, "poll_media": {"text": "Pasta"}}],
    "expiry": "2026-12-03T12:00:00+00:00",
    "allow_multiselect": False,
    "layout_type": 1,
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
    member: hikari.Member | None = None,
    uploads: dict[hikari.Snowflake, hikari.Resourceish] | None = None,
) -> Post:
    discord.add(payload)
    original = discord.entities.deserialize_message({**payload, "reactions": discord.reactions_of(int(payload["id"]))})
    config = config or board_config()
    emoji, accent = post_look(config, counts, original, ACCENT, discord.cache)
    layout = post_layout(
        original, member, GUILD, counts, config, emoji, engine.catalog, locale, accent, uploads=uploads
    )
    return Post(ui.render(layout).components)


def counted(
    engine: Engine,
    discord: Discord,
    payload: dict[str, Any],
    config: Config | None = None,
    locale: str = "en-US",
    member: hikari.Member | None = None,
    counts: Counts = THREE,
) -> CountMessage:
    discord.add(payload)
    original = discord.entities.deserialize_message({**payload, "reactions": []})
    config = config or board_config()
    emoji, _ = post_look(config, counts, original, ACCENT, discord.cache)
    line, rows = count_message_content(original, member, GUILD, counts, config, emoji, engine.catalog, locale)
    return CountMessage(line, rows)


async def test_shows_the_count_above_and_the_message_with_its_time_below(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message())

    assert post.count_line == COUNT_LINE
    assert post.accent == ACCENT
    assert post.texts == ["**Alice**\nLook at this", TIME]
    assert post.kinds == [hikari.ComponentType.SECTION, hikari.ComponentType.TEXT_DISPLAY]


async def test_shows_the_avatar_beside_the_name(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message())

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


async def test_shows_uploaded_files_in_place_of_the_attachments(engine: Engine, discord: Discord) -> None:
    files = [
        attachment(1, "cat.png", "image/png", description="A cat"),
        attachment(2, "SPOILER_dog.jpg", "image/jpeg"),
        attachment(3, "clip.mp4", "video/mp4"),
        attachment(4, "report.pdf", "application/pdf"),
        attachment(5, "SPOILER_notes.txt", "text/plain"),
        attachment(6, "big.zip", "application/zip"),
    ]
    uploads: dict[hikari.Snowflake, hikari.Resourceish] = {
        hikari.Snowflake(1): hikari.Bytes(b"cat", "cat.png"),
        hikari.Snowflake(2): hikari.Bytes(b"dog", "SPOILER_dog.jpg"),
        hikari.Snowflake(4): hikari.URL("attachment://report.pdf"),
        hikari.Snowflake(5): hikari.Bytes(b"notes", "SPOILER_notes.txt"),
    }

    post = shown(engine, discord, message(attachments=files), uploads=uploads)

    (gallery,) = post.galleries
    assert [item["media"]["url"] for item in gallery] == [
        "attachment://cat.png",
        "attachment://SPOILER_dog.jpg",
        files[2]["url"],
    ]
    assert [item.get("spoiler", False) for item in gallery] == [False, True, False]
    assert gallery[0]["description"] == "A cat"
    assert post.files == [("attachment://report.pdf", False), ("attachment://SPOILER_notes.txt", True)]
    assert post.uploaded == {"cat.png": b"cat", "SPOILER_dog.jpg": b"dog", "SPOILER_notes.txt": b"notes"}
    assert post.texts == ["**Alice**\nLook at this", "-# 📎 big.zip", TIME]
    assert post.kinds == [
        hikari.ComponentType.SECTION,
        hikari.ComponentType.MEDIA_GALLERY,
        hikari.ComponentType.FILE,
        hikari.ComponentType.FILE,
        hikari.ComponentType.TEXT_DISPLAY,
        hikari.ComponentType.TEXT_DISPLAY,
    ]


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

    emoji = first_emoji(config, EMOJI_KIND_UP, original)

    assert isinstance(emoji, hikari.CustomEmoji)
    assert (emoji.id, emoji.mention) == (900, "<:e:900>")


@pytest.mark.parametrize("uploaded", [False, True])
@pytest.mark.parametrize("max_images", [0, 4, 10])
@pytest.mark.parametrize(
    "look",
    [{}, {"jump_link": JUMP_LINK_BUTTON}, {"jump_link": JUMP_LINK_LINK, "mention_author": True}],
    ids=["message-link", "button", "link-and-mention"],
)
async def test_stays_within_discords_limits(
    engine: Engine, discord: Discord, max_images: int, look: dict[str, Any], uploaded: bool
) -> None:
    config = board_config(max_content=4000, max_images=max_images, max_embeds=10, **look)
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
    uploads: dict[hikari.Snowflake, hikari.Resourceish] = {
        hikari.Snowflake(file["id"]): hikari.Bytes(b"data", file["filename"]) for file in files if uploaded
    }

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
        uploads=uploads,
    )

    assert post.text_length <= TEXT_LIMIT
    assert post.size <= 40
    (gallery,) = post.galleries
    assert len(gallery) == 10
    shown_files = [f"attachment://{file['filename']}" if uploaded else file["url"] for file in files[:max_images]]
    assert post.media[:max_images] == shown_files
    assert len(post.files) == (10 if uploaded else 0)
    assert post.texts[0].endswith("…")


async def test_keeps_a_link_whose_media_finds_no_room_in_the_gallery(engine: Engine, discord: Discord) -> None:
    files = [attachment(number, f"{number}.png", "image/png") for number in range(10)]
    gif = preview(url=KLIPY, video=picture("https://static.klipy.com/star.mp4"))

    post = shown(engine, discord, message(content=KLIPY, attachments=files, embeds=[gif]), board_config(max_images=10))

    assert post.texts[0] == f"**Alice**\n{KLIPY}"
    assert post.media == [file["url"] for file in files]


def test_an_unset_name_and_link_look_as_the_defaults(engine: Engine, discord: Discord) -> None:
    unset = board_config(name_style=NAME_STYLE_UNSPECIFIED, jump_link=JUMP_LINK_UNSPECIFIED)

    post = shown(engine, discord, message(), config=unset)

    assert post.count_line == COUNT_LINE
    assert post.texts == ["**Alice**\nLook at this", TIME]
    assert post.buttons == []


@pytest.mark.parametrize(
    ("name_style", "nick", "heading", "avatar"),
    [
        (NAME_STYLE_NICKNAME, "Ally", "**Ally**", "Ally's avatar"),
        (NAME_STYLE_NICKNAME, None, "**Alice**", "Alice's avatar"),
        (NAME_STYLE_DISPLAY_NAME, "Ally", "**Alice**", "Alice's avatar"),
        (NAME_STYLE_USERNAME, "Ally", "**alice**", "alice's avatar"),
    ],
    ids=["nickname", "nickname-unset", "display-name", "username"],
)
def test_names_the_author_as_the_board_says(
    engine: Engine,
    discord: Discord,
    name_style: NameStyle.ValueType,
    nick: str | None,
    heading: str,
    avatar: str,
) -> None:
    author = discord.entities.deserialize_member(member(AUTHOR, "alice", nick), guild_id=hikari.Snowflake(GUILD))

    post = shown(engine, discord, message(), config=board_config(name_style=name_style), member=author)

    assert post.texts[0] == f"{heading}\nLook at this"
    assert post.thumbnail["description"] == avatar


def test_a_nickname_without_the_member_falls_back_to_the_display_name(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(), config=board_config(name_style=NAME_STYLE_NICKNAME))

    assert post.texts[0] == "**Alice**\nLook at this"


def test_mentions_the_author_instead_of_naming_them(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="What do you think?", author=user(1, "bob"))

    post = shown(
        engine,
        discord,
        message(type=hikari.MessageType.REPLY, referenced_message=replied),
        config=board_config(mention_author=True),
    )

    assert post.texts[0] == f"<@{AUTHOR}>\n> -# Replying to **Bob**: What do you think?\nLook at this"
    assert post.thumbnail["description"] == "Alice's avatar"


def test_names_a_webhook_it_cannot_mention(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(webhook_id="600"), config=board_config(mention_author=True))

    assert post.texts[0] == "**Alice**\nLook at this"


def test_leaves_the_avatar_out(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(), config=board_config(show_avatar=False))

    assert post.kinds == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.TEXT_DISPLAY]
    assert post.texts == ["**Alice**\nLook at this", TIME]
    assert post.thumbnail == {}


def test_leaves_the_replied_to_message_out(engine: Engine, discord: Discord) -> None:
    replied = message(499, content="What do you think?", author=user(1, "bob"))

    post = shown(
        engine,
        discord,
        message(type=hikari.MessageType.REPLY, referenced_message=replied),
        config=board_config(show_reply=False),
    )

    assert post.texts[0] == "**Alice**\nLook at this"


@pytest.mark.parametrize(("locale", "label"), [("en-US", "Jump to message"), ("de", "Zur Nachricht springen")])
def test_links_to_the_original_with_a_button_at_the_bottom(
    engine: Engine, discord: Discord, locale: str, label: str
) -> None:
    post = shown(engine, discord, message(), config=board_config(jump_link=JUMP_LINK_BUTTON), locale=locale)

    assert post.count_line == f"{STAR} **3**"
    assert post.buttons == [(label, LINK)]
    assert post.kinds[-1] == hikari.ComponentType.ACTION_ROW
    assert post.texts == ["**Alice**\nLook at this", TIME]


@pytest.mark.parametrize(("locale", "label"), [("en-US", "Jump to message"), ("de", "Zur Nachricht springen")])
def test_links_to_the_original_with_a_link_in_the_count_line(
    engine: Engine, discord: Discord, locale: str, label: str
) -> None:
    post = shown(engine, discord, message(), config=board_config(jump_link=JUMP_LINK_LINK), locale=locale)

    assert post.count_line == f"{STAR} **3** | [{label}]({LINK})"
    assert post.buttons == []


def test_shows_the_message_link_as_it_is(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(), config=board_config(jump_link=JUMP_LINK_MENTION))

    assert post.count_line == COUNT_LINE
    assert post.buttons == []


def test_keeps_links_as_text_without_their_previews(engine: Engine, discord: Discord) -> None:
    link = "https://example.org/stars"
    article = preview(title="Stars", url=link, description="Rising", thumbnail=picture("https://example.org/t.png"))
    gif = preview(url=KLIPY, video=picture("https://static.klipy.com/star.mp4"))

    with_words = shown(
        engine, discord, message(content=f"see {link}", embeds=[article]), config=board_config(links_as_text=True)
    )
    only_a_gif = shown(
        engine, discord, message(ORIGINAL + 1, content=KLIPY, embeds=[gif]), config=board_config(links_as_text=True)
    )

    assert with_words.texts == [f"**Alice**\nsee {link}", TIME]
    assert with_words.media == []
    assert only_a_gif.texts == [f"**Alice**\n{KLIPY}", TIME]
    assert only_a_gif.media == []


def test_keeps_attachments_with_links_as_text(engine: Engine, discord: Discord) -> None:
    files = [attachment(1, "cat.png", "image/png")]

    post = shown(engine, discord, message(attachments=files), config=board_config(links_as_text=True))

    assert post.media == [files[0]["url"]]


@pytest.mark.parametrize(("max_content", "shown_text"), [(1, "…"), (5, "Look…"), (12, "Look at this")])
def test_cuts_the_text_to_the_boards_length(
    engine: Engine, discord: Discord, max_content: int, shown_text: str
) -> None:
    post = shown(engine, discord, message(), config=board_config(max_content=max_content))

    assert post.texts[0] == f"**Alice**\n{shown_text}"


def test_shows_no_images_and_no_embeds_when_the_board_takes_none(engine: Engine, discord: Discord) -> None:
    files = [attachment(1, "cat.png", "image/png")]
    article = preview(title="Stars", url="https://example.org", thumbnail=picture("https://example.org/t.png"))

    post = shown(
        engine,
        discord,
        message(attachments=files, embeds=[article]),
        config=board_config(max_images=0, max_embeds=0),
    )

    assert post.media == []
    assert post.texts == ["**Alice**\nLook at this", TIME]


@pytest.mark.parametrize(
    ("jump_link", "line", "buttons"),
    [
        (JUMP_LINK_MENTION, f"{STAR} **3** | From **Alice**: {LINK}", []),
        (JUMP_LINK_UNSPECIFIED, f"{STAR} **3** | From **Alice**: {LINK}", []),
        (JUMP_LINK_LINK, f"{STAR} **3** | From **Alice**: [Jump to message]({LINK})", []),
        (JUMP_LINK_BUTTON, f"{STAR} **3** | From **Alice**", [("Jump to message", LINK)]),
    ],
    ids=["mention", "unset", "link", "button"],
)
async def test_a_count_message_links_to_the_original_as_the_board_says(
    engine: Engine, discord: Discord, jump_link: int, line: str, buttons: list[tuple[str, str]]
) -> None:
    shown_count = counted(engine, discord, message(), board_config(jump_link=jump_link))

    assert shown_count.line == line
    assert shown_count.buttons == buttons


@pytest.mark.parametrize(
    ("settings", "author"),
    [
        ({}, "**Alice**"),
        ({"mention_author": True}, f"<@{AUTHOR}>"),
        ({"name_style": NAME_STYLE_USERNAME}, "**alice**"),
        ({"name_style": NAME_STYLE_NICKNAME}, "**Ally\\_\\***"),
        ({"name_style": NAME_STYLE_NICKNAME, "mention_author": True}, f"<@{AUTHOR}>"),
    ],
    ids=["display-name", "mention", "username", "nickname", "nickname-mention"],
)
async def test_a_count_message_names_the_author_as_the_board_says(
    engine: Engine, discord: Discord, settings: dict[str, bool | NameStyle.ValueType], author: str
) -> None:
    nickname = discord.entities.deserialize_member(member(AUTHOR, "alice", "Ally_*"), guild_id=hikari.Snowflake(GUILD))

    shown_count = counted(engine, discord, message(), board_config(**settings), member=nickname)

    assert shown_count.line == f"{STAR} **3** | From {author}: {LINK}"


async def test_a_count_message_names_a_webhook_it_cannot_mention(engine: Engine, discord: Discord) -> None:
    hook = message(author=user(700, "news"), webhook_id="700")

    shown_count = counted(engine, discord, hook, board_config(mention_author=True))

    assert shown_count.line == f"{STAR} **3** | From **News**: {LINK}"


async def test_a_count_message_cuts_a_long_name(engine: Engine, discord: Discord) -> None:
    shown_count = counted(engine, discord, message(author=user(AUTHOR, "a" * 60)))

    assert shown_count.line == f"{STAR} **3** | From **{'A' + 'a' * 38}…**: {LINK}"


async def test_a_count_message_speaks_the_guilds_language(engine: Engine, discord: Discord) -> None:
    shown_count = counted(engine, discord, message(), board_config(jump_link=JUMP_LINK_BUTTON), locale="de")

    assert shown_count.line == f"{STAR} **3** | Von **Alice**"
    assert shown_count.buttons == [("Zur Nachricht springen", LINK)]


@pytest.mark.parametrize(
    ("fields", "forwardable"),
    [
        ({}, True),
        ({"type": hikari.MessageType.REPLY}, True),
        ({"type": hikari.MessageType.CHAT_INPUT}, True),
        ({"type": hikari.MessageType.CONTEXT_MENU_COMMAND}, True),
        ({"type": hikari.MessageType.CHANNEL_PINNED_MESSAGE}, False),
        ({"type": hikari.MessageType.GUILD_MEMBER_JOIN}, False),
        ({"type": hikari.MessageType.POLL_RESULT}, False),
        ({"activity": {"type": 1, "party_id": "spotify:1"}}, False),
    ],
    ids=["default", "reply", "command", "context-menu", "pin", "join", "poll-result", "activity"],
)
async def test_only_plain_messages_can_be_forwarded(
    discord: Discord, fields: dict[str, Any], forwardable: bool
) -> None:
    original = discord.entities.deserialize_message({**message(**fields), "reactions": []})

    assert can_be_forwarded(original) is forwardable


async def test_a_poll_cannot_be_forwarded(discord: Discord) -> None:
    original = discord.entities.deserialize_message({**message(poll=POLL), "reactions": []})

    assert not can_be_forwarded(original)


def tiered(*tiers: Tier) -> Config:
    config = board_config()
    config.tiers.extend(tiers)
    return config


def fire(threshold: int) -> Tier:
    return Tier(threshold=threshold, emoji=Emoji(unicode="🔥"))


def red(threshold: int) -> Tier:
    return Tier(threshold=threshold, color=0xE24B4A)


@pytest.mark.parametrize(
    ("count", "line", "accent"),
    [
        (2, f"{STAR} **2** | {LINK}", ACCENT),
        (3, f"🔥 **3** | {LINK}", ACCENT),
        (4, f"🔥 **4** | {LINK}", ACCENT),
        (5, f"🔥 **5** | {LINK}", 0xE24B4A),
        (9, f"💥 **9** | {LINK}", 0xE24B4A),
    ],
    ids=["below-every-tier", "exactly-the-first", "between", "exactly-the-colour", "above-every-tier"],
)
def test_a_copy_takes_its_emoji_and_colour_from_the_highest_tier_that_sets_each(
    engine: Engine, discord: Discord, count: int, line: str, accent: int
) -> None:
    blast = Tier(threshold=8, emoji=Emoji(unicode="💥"))
    config = tiered(blast, red(5), fire(3))

    post = shown(engine, discord, message(), config=config, counts=Counts(upvotes=count, downvotes=0))

    assert post.count_line == line
    assert post.accent == accent


def test_a_tier_with_both_sets_both_and_a_higher_one_overrides_only_what_it_sets(
    engine: Engine, discord: Discord
) -> None:
    config = tiered(Tier(threshold=2, emoji=Emoji(unicode="🔥"), color=0x112233), red(3))

    post = shown(engine, discord, message(), config=config)

    assert post.count_line == f"🔥 **3** | {LINK}"
    assert post.accent == 0xE24B4A


def test_the_count_after_minus_reactions_picks_the_tier(engine: Engine, discord: Discord) -> None:
    post = shown(engine, discord, message(), config=tiered(fire(5)), counts=Counts(upvotes=6, downvotes=2))

    assert post.count_line == f"{STAR} **4** | {LINK}"
    assert post.accent == ACCENT


def test_a_custom_tier_emoji_is_drawn_as_the_server_has_it(engine: Engine, discord: Discord) -> None:
    discord.emojis[900] = discord.entities.deserialize_known_custom_emoji(
        {"id": "900", "name": "party", "animated": True, "require_colons": True, "managed": False, "available": True},
        guild_id=hikari.Snowflake(GUILD),
    )
    config = tiered(Tier(threshold=1, emoji=Emoji(custom_id=900)))

    post = shown(engine, discord, message(), config=config)

    assert post.count_line == f"<a:party:900> **3** | {LINK}"


def test_a_custom_tier_emoji_the_server_does_not_have_is_drawn_by_its_id(engine: Engine, discord: Discord) -> None:
    config = tiered(Tier(threshold=1, emoji=Emoji(custom_id=900)))

    post = shown(engine, discord, message(), config=config)

    assert post.count_line == f"<:e:900> **3** | {LINK}"


@pytest.mark.parametrize(
    ("count", "line"), [(2, f"{STAR} **2** | From **Alice**: {LINK}"), (3, f"🔥 **3** | From **Alice**: {LINK}")]
)
def test_a_count_message_takes_its_emoji_from_the_tiers(
    engine: Engine, discord: Discord, count: int, line: str
) -> None:
    config = tiered(fire(3), red(1))
    config.settings.post_style = POST_STYLE_FORWARD

    shown_count = counted(engine, discord, message(), config, counts=Counts(upvotes=count, downvotes=0))

    assert shown_count.line == line

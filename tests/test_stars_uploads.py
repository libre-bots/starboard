from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import cast

import aiohttp
import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import (
    ACTION_CREATE,
    ACTION_MOVE,
    ACTION_UPDATE,
    ON_POST_DELETED_REPOST,
    POST_STYLE_FORWARD,
    ConfirmPostResponse,
    Entry,
    MarkPostRemovedResponse,
    Post,
    ReportStarsResponse,
)
from stars_bot import (
    AUTHOR,
    BOARD,
    CHANNEL,
    GUILD,
    ME,
    ORIGINAL,
    Discord,
    Engine,
    StarsHub,
    attachment,
    board_config,
    message,
    user,
)

from starboard.ext.stars.tasks import Edited, PostDeleted, StarsChanged

POST = 600
OLD_BOARD = 220
STAR = "⭐"
MIB = 1024**2
EVENT = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
EDITED = Edited(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
POST_DELETED = PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=POST)
FILES = [
    attachment(1, "cat.png", "image/png", description="A cat"),
    attachment(2, "SPOILER_dog.jpg", "image/jpeg"),
    attachment(3, "report.pdf", "application/pdf"),
    attachment(4, "SPOILER_notes.txt", "text/plain"),
]
UPLOADED = {
    "1-cat.png": b"data of cat.png",
    "SPOILER_2-dog.jpg": b"data of SPOILER_dog.jpg",
    "3-report.pdf": b"data of report.pdf",
    "SPOILER_4-notes.txt": b"data of SPOILER_notes.txt",
}
GALLERY = ["attachment://1-cat.png", "attachment://SPOILER_2-dog.jpg"]
ATTACHED = [("attachment://3-report.pdf", False), ("attachment://SPOILER_4-notes.txt", True)]


def cdn_url(number: int, filename: str, channel_id: int = BOARD) -> str:
    return f"https://cdn.discordapp.com/attachments/{channel_id}/{number}/{filename}?ex=1&is=2&hm=3"


def starred_with(discord: Discord, files: Sequence[dict[str, object]]) -> None:
    discord.add(message(attachments=files))
    discord.react(ORIGINAL, STAR, *(user(number, f"person{number}") for number in range(1, 4)))


def post_holding(
    discord: Discord,
    *,
    shown: Sequence[str] = (),
    attached: Sequence[str] = (),
    listed: Sequence[dict[str, object]] = (),
    channel_id: int = BOARD,
) -> None:
    """A post in `channel_id` whose gallery shows the URLs `shown`, with files for the URLs `attached`, and whose
    attachments list holds `listed`, as Discord returns a Components V2 message."""
    children: list[dict[str, object]] = [{"type": hikari.ComponentType.TEXT_DISPLAY, "id": 2, "content": "**Alice**"}]
    if shown:
        children.append(
            {"type": hikari.ComponentType.MEDIA_GALLERY, "id": 3, "items": [{"media": {"url": url}} for url in shown]}
        )
    children.extend(
        {"type": hikari.ComponentType.FILE, "id": 4 + index, "file": {"url": url}, "spoiler": False}
        for index, url in enumerate(attached)
    )
    container = {"type": hikari.ComponentType.CONTAINER, "id": 1, "components": children}
    discord.add(
        message(
            POST,
            channel_id,
            user(ME, "librestarboard", bot=True),
            "",
            attachments=list(listed),
            components=[container],
            flags=hikari.MessageFlag.IS_COMPONENTS_V2,
        )
    )


def entry_with_post() -> Entry:
    return Entry(
        guild_id=GUILD,
        message_id=ORIGINAL,
        channel_id=CHANNEL,
        author_id=AUTHOR,
        post=Post(channel_id=BOARD, message_id=POST),
    )


def edit_attachments(discord: Discord) -> Sequence[hikari.Attachment] | hikari.UndefinedType | None:
    (edit,) = discord.rest.edit_message.await_args_list
    attachments: object = edit.kwargs.get("attachments", hikari.UNDEFINED)
    if attachments is None or isinstance(attachments, hikari.UndefinedType):
        return attachments
    assert isinstance(attachments, list)
    kept: list[hikari.Attachment] = []
    for retained in cast(list[object], attachments):
        assert isinstance(retained, hikari.Attachment)
        kept.append(retained)
    return kept


def kept_ids(discord: Discord) -> list[tuple[int, str]]:
    kept = edit_attachments(discord)
    assert kept is not None
    assert not isinstance(kept, hikari.UndefinedType)
    return [(int(retained.id), retained.filename) for retained in kept]


@pytest.fixture
def uploading(engine: Engine, discord: Discord) -> Discord:
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, FILES)
    return discord


async def test_a_new_post_sends_the_attachments_as_its_own_files(
    engine: Engine, uploading: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post),) = uploading.sent_posts()
    assert board == BOARD
    assert engine.downloads.ids == [1, 2, 3, 4]
    (gallery,) = post.galleries
    assert [item["media"]["url"] for item in gallery] == GALLERY
    assert [item.get("spoiler", False) for item in gallery] == [False, True]
    assert gallery[0]["description"] == "A cat"
    assert post.files == ATTACHED
    assert post.uploaded == UPLOADED
    assert not any("📎" in text for text in post.texts)
    assert len(entries.confirmations) == 1


@pytest.mark.parametrize(
    ("tier", "size", "uploaded"),
    [
        (None, 20 * MIB, True),
        (None, 20 * MIB + 1, False),
        (hikari.GuildPremiumTier.NONE, 20 * MIB, True),
        (hikari.GuildPremiumTier.NONE, 20 * MIB + 1, False),
        (hikari.GuildPremiumTier.TIER_1, 20 * MIB + 1, False),
        (hikari.GuildPremiumTier.TIER_2, 22 * MIB, True),
        (hikari.GuildPremiumTier.TIER_3, 24 * MIB, True),
        (hikari.GuildPremiumTier.TIER_3, 24 * MIB + 1, False),
    ],
    ids=[
        "not-cached",
        "not-cached-above",
        "none",
        "none-above",
        "tier-1-above",
        "tier-2",
        "tier-3-request-budget",
        "tier-3-above-request-budget",
    ],
)
async def test_uploads_a_file_only_within_the_guilds_upload_limit(
    engine: Engine,
    discord: Discord,
    stars_hub: StarsHub,
    tier: hikari.GuildPremiumTier | None,
    size: int,
    uploaded: bool,
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    files = [attachment(1, "clip.mp4", "video/mp4", size=size), attachment(2, "data.zip", "application/zip", size=size)]
    starred_with(discord, files)
    if tier is None:
        discord.cache.get_guild.return_value = None
    else:
        discord.cache.get_guild.return_value.premium_tier = tier
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    if uploaded:
        assert post.media == ["attachment://1-clip.mp4"]
        assert post.uploaded == {"1-clip.mp4": b"data of clip.mp4"}
    else:
        assert post.media == [files[0]["url"]]
        assert post.uploaded == {}
    assert post.files == []
    assert "-# 📎 data.zip" in post.texts


async def test_files_that_would_pass_the_request_budget_stay_links(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    files = [attachment(number, f"photo{number}.png", "image/png", size=7 * MIB) for number in range(1, 5)]
    files.append(attachment(5, "notes.txt", "text/plain", size=1000))
    starred_with(discord, files)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    assert engine.downloads.ids == [1, 2, 3, 5]
    assert post.media == [
        "attachment://1-photo1.png",
        "attachment://2-photo2.png",
        "attachment://3-photo3.png",
        files[3]["url"],
    ]
    assert post.files == [("attachment://5-notes.txt", False)]


async def test_a_failed_download_shows_the_attachment_by_its_link(
    engine: Engine, uploading: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    engine.downloads.failing = {
        1: hikari.NotFoundError(url=cdn_url(1, "cat.png", CHANNEL), headers={}, raw_body="", message="Not Found"),
        3: aiohttp.ClientConnectionError("connection reset"),
        4: TimeoutError(),
    }
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.uploads"):
        await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = uploading.sent_posts()
    assert post.media == [FILES[0]["url"], "attachment://SPOILER_2-dog.jpg"]
    assert post.files == []
    assert post.uploaded == {"SPOILER_2-dog.jpg": UPLOADED["SPOILER_2-dog.jpg"]}
    assert "-# 📎 report.pdf · SPOILER\\_notes.txt" in post.texts
    for number, error in ((1, "NotFoundError"), (3, "ClientConnectionError"), (4, "TimeoutError")):
        assert (
            f"Could not download attachment {number} of message {ORIGINAL} in guild {GUILD}, so the post links it: "
            f"{error}" in caplog.text
        )
    assert "cdn.discordapp.com" not in caplog.text
    assert "connection reset" not in caplog.text
    assert len(entries.confirmations) == 1


async def test_files_of_the_same_name_upload_under_names_of_their_own(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [attachment(1, "image.png", "image/png"), attachment(2, "image.png", "image/png")])
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    assert post.media == ["attachment://1-image.png", "attachment://2-image.png"]


@pytest.mark.parametrize("listed", [False, True], ids=["in-components", "in-attachments"])
async def test_an_update_keeps_the_uploaded_files_without_downloading_them_again(
    engine: Engine, uploading: Discord, stars_hub: StarsHub, listed: bool
) -> None:
    entries, _, _ = stars_hub
    shown = [cdn_url(801, "1-cat.png"), cdn_url(802, "SPOILER_2-dog.jpg")]
    attached = [cdn_url(803, "3-report.pdf"), cdn_url(804, "SPOILER_4-notes.txt")]
    if listed:
        names = ["1-cat.png", "SPOILER_2-dog.jpg", "3-report.pdf", "SPOILER_4-notes.txt"]
        files = [
            attachment(number, name, None, url=cdn_url(number, name)) for number, name in enumerate(names, start=801)
        ]
        post_holding(uploading, listed=files)
    else:
        post_holding(uploading, shown=shown, attached=attached)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post_id, post),) = uploading.edited_posts()
    assert (board, post_id) == (BOARD, POST)
    assert engine.downloads.ids == []
    assert kept_ids(uploading) == [
        (801, "1-cat.png"),
        (802, "SPOILER_2-dog.jpg"),
        (803, "3-report.pdf"),
        (804, "SPOILER_4-notes.txt"),
    ]
    assert post.media == GALLERY
    assert post.files == ATTACHED
    assert post.uploaded == {}
    uploading.rest.create_message.assert_not_awaited()


async def test_an_edit_that_changed_the_attachments_keeps_the_rest_and_uploads_what_is_new(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [FILES[0], FILES[2], attachment(5, "cat.png", "image/png")])
    post_holding(discord, shown=[cdn_url(801, "1-cat.png"), cdn_url(802, "9-gone.png")])
    entries.entries.append(entry_with_post())
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    assert await engine.stars.run_step(EDITED) is None

    ((_, _, post),) = discord.edited_posts()
    assert engine.downloads.ids == [5, 3]
    assert kept_ids(discord) == [(801, "1-cat.png")]
    assert post.media == ["attachment://1-cat.png", "attachment://5-cat.png"]
    assert post.files == [("attachment://3-report.pdf", False)]
    assert post.uploaded == {"5-cat.png": b"data of cat.png", "3-report.pdf": b"data of report.pdf"}


async def test_a_failed_download_never_drops_a_saved_file(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [FILES[0], attachment(5, "new.png", "image/png")])
    post_holding(discord, shown=[cdn_url(801, "1-cat.png")])
    engine.downloads.failing = {5: TimeoutError()}
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    ((_, _, post),) = discord.edited_posts()
    assert kept_ids(discord) == [(801, "1-cat.png")]
    assert post.media == ["attachment://1-cat.png", cdn_url(5, "new.png", CHANNEL)]


async def test_only_the_posts_own_file_for_the_same_attachment_counts_as_saved(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [attachment(1, "1-cat.png", "image/png"), attachment(2, "dog.png", "image/png")])
    post_holding(discord, shown=[cdn_url(1, "1-cat.png", CHANNEL), cdn_url(802, "7-dog.png")])
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    ((_, _, post),) = discord.edited_posts()
    assert engine.downloads.ids == [1, 2]
    assert edit_attachments(discord) is None
    assert post.media == ["attachment://1-1-cat.png", "attachment://2-dog.png"]


async def test_an_update_that_keeps_no_file_leaves_none_of_the_old_ones(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [])
    post_holding(discord, shown=[cdn_url(801, "1-cat.png")])
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    assert edit_attachments(discord) is None
    assert engine.downloads.ids == []


async def test_a_move_uploads_the_files_anew(engine: Engine, uploading: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    post_holding(uploading, shown=[cdn_url(801, "1-cat.png", OLD_BOARD)], channel_id=OLD_BOARD)
    entries.answers.append(
        ReportStarsResponse(action=ACTION_MOVE, claim_token=78, old_post=Post(channel_id=OLD_BOARD, message_id=POST))
    )

    await engine.stars.count_report_and_act(EVENT)

    uploading.rest.delete_message.assert_awaited_once_with(OLD_BOARD, POST)
    ((board, post),) = uploading.sent_posts()
    assert board == BOARD
    assert engine.downloads.ids == [1, 2, 3, 4]
    assert post.uploaded == UPLOADED


async def test_a_repost_uploads_the_files_anew(engine: Engine, uploading: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True, on_post_deleted=ON_POST_DELETED_REPOST)
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=79))
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=3)

    await engine.stars.mark_post_removed(POST_DELETED)

    ((_, post),) = uploading.sent_posts()
    assert engine.downloads.ids == [1, 2, 3, 4]
    assert post.uploaded == UPLOADED


async def test_without_the_setting_posts_link_the_attachments_as_before(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    starred_with(discord, FILES)
    post_holding(discord, shown=[cdn_url(801, "1-cat.png")])
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)
    await engine.stars.count_report_and_act(EVENT)

    ((_, sent),) = discord.sent_posts()
    ((_, _, edited),) = discord.edited_posts()
    for post in (sent, edited):
        assert post.media == [FILES[0]["url"], FILES[1]["url"]]
        assert post.files == []
        assert post.uploaded == {}
        assert "-# 📎 report.pdf · SPOILER\\_notes.txt" in post.texts
    assert engine.downloads.ids == []
    assert edit_attachments(discord) is hikari.UNDEFINED
    fetched = [int(call.args[1]) for call in discord.rest.fetch_message.await_args_list]
    assert POST not in fetched


async def test_a_forward_board_uploads_nothing_for_a_message_it_copies(
    engine: Engine, uploading: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True, post_style=POST_STYLE_FORWARD)
    uploading.unforwardable.add(ORIGINAL)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = uploading.sent_posts()
    assert engine.downloads.ids == []
    assert post.media == [FILES[0]["url"], FILES[1]["url"]]

from __future__ import annotations

import logging
from typing import Any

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
    "cat.png": b"data of cat.png",
    "SPOILER_dog.jpg": b"data of SPOILER_dog.jpg",
    "report.pdf": b"data of report.pdf",
    "SPOILER_notes.txt": b"data of SPOILER_notes.txt",
}
GALLERY = ["attachment://cat.png", "attachment://SPOILER_dog.jpg"]
ATTACHED = [("attachment://report.pdf", False), ("attachment://SPOILER_notes.txt", True)]


def starred_with(discord: Discord, files: list[dict[str, Any]]) -> None:
    discord.add(message(attachments=files))
    discord.react(ORIGINAL, STAR, *(user(number, f"person{number}") for number in range(1, 4)))


def post_holding(discord: Discord, files: list[dict[str, Any]], channel_id: int = BOARD) -> None:
    discord.add(message(POST, channel_id, user(ME, "librestarboard", bot=True), "", attachments=files))


def entry_with_post() -> Entry:
    return Entry(
        guild_id=GUILD,
        message_id=ORIGINAL,
        channel_id=CHANNEL,
        author_id=AUTHOR,
        post=Post(channel_id=BOARD, message_id=POST),
    )


def edit_attachments(discord: Discord) -> Any:
    (edit,) = discord.rest.edit_message.await_args_list
    return edit.kwargs.get("attachments", hikari.UNDEFINED)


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
    ("tier", "uploaded"),
    [
        (None, ["small.png", "ten.png"]),
        (hikari.GuildPremiumTier.NONE, ["small.png", "ten.png"]),
        (hikari.GuildPremiumTier.TIER_1, ["small.png", "ten.png"]),
        (hikari.GuildPremiumTier.TIER_2, ["small.png", "ten.png", "eleven.png", "twenty.mp4"]),
        (hikari.GuildPremiumTier.TIER_3, ["small.png", "ten.png", "eleven.png", "twenty.mp4", "sixty.zip"]),
    ],
    ids=["not-cached", "none", "tier-1", "tier-2", "tier-3"],
)
async def test_uploads_only_what_the_guilds_boost_tier_allows_and_links_the_rest(
    engine: Engine,
    discord: Discord,
    stars_hub: StarsHub,
    tier: hikari.GuildPremiumTier | None,
    uploaded: list[str],
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    files = [
        attachment(1, "small.png", "image/png"),
        attachment(2, "ten.png", "image/png", size=10 * MIB),
        attachment(3, "eleven.png", "image/png", size=10 * MIB + 1),
        attachment(4, "twenty.mp4", "video/mp4", size=20 * MIB),
        attachment(5, "sixty.zip", "application/zip", size=60 * MIB),
        attachment(6, "huge.zip", "application/zip", size=101 * MIB),
    ]
    starred_with(discord, files)
    if tier is None:
        discord.cache.get_guild.return_value = None
    else:
        discord.cache.get_guild.return_value.premium_tier = tier
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    assert sorted(post.uploaded) == sorted(uploaded)
    by_name = {file["filename"]: file for file in files}
    assert post.media == [
        f"attachment://{name}" if name in uploaded else by_name[name]["url"]
        for name in ("small.png", "ten.png", "eleven.png", "twenty.mp4")
    ]
    linked = [name for name in ("sixty.zip", "huge.zip") if name not in uploaded]
    assert post.files == [(f"attachment://{name}", False) for name in ("sixty.zip", "huge.zip") if name in uploaded]
    assert f"-# 📎 {' · '.join(linked)}" in post.texts


async def test_a_failed_download_shows_the_attachment_by_its_link(
    engine: Engine, uploading: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    engine.downloads.failing = {
        1: hikari.NotFoundError(url=FILES[0]["url"], headers={}, raw_body="", message="Not Found"),
        3: aiohttp.ClientConnectionError("connection reset"),
        4: TimeoutError(),
    }
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.uploads"):
        await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = uploading.sent_posts()
    assert post.media == [FILES[0]["url"], "attachment://SPOILER_dog.jpg"]
    assert post.files == []
    assert post.uploaded == {"SPOILER_dog.jpg": UPLOADED["SPOILER_dog.jpg"]}
    assert "-# 📎 report.pdf · SPOILER\\_notes.txt" in post.texts
    for number, error in ((1, "NotFoundError"), (3, "ClientConnectionError"), (4, "TimeoutError")):
        assert (
            f"Could not download attachment {number} of message {ORIGINAL} in guild {GUILD}, so the post links it: "
            f"{error}" in caplog.text
        )
    assert "cdn.discordapp.com" not in caplog.text
    assert "connection reset" not in caplog.text
    assert len(entries.confirmations) == 1


async def test_a_second_file_of_the_same_name_is_linked(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    files = [attachment(1, "image.png", "image/png"), attachment(2, "image.png", "image/png")]
    starred_with(discord, files)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    assert engine.downloads.ids == [1]
    assert post.media == ["attachment://image.png", files[1]["url"]]


async def test_an_update_keeps_the_uploaded_files_without_downloading_them_again(
    engine: Engine, uploading: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    held = [attachment(800 + int(file["id"]), file["filename"], file.get("content_type")) for file in FILES]
    post_holding(uploading, held)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post_id, post),) = uploading.edited_posts()
    assert (board, post_id) == (BOARD, POST)
    assert engine.downloads.ids == []
    assert [int(kept.id) for kept in edit_attachments(uploading)] == [801, 802, 803, 804]
    assert post.media == GALLERY
    assert post.files == ATTACHED
    assert post.uploaded == {}
    uploading.rest.create_message.assert_not_awaited()


async def test_an_edit_that_changed_the_attachments_keeps_the_rest_and_uploads_what_is_new(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [FILES[0], FILES[2], attachment(5, "cat.png", "image/png", size=2000)])
    post_holding(
        discord,
        [attachment(801, "cat.png", "image/png"), attachment(802, "gone.png", "image/png")],
    )
    entries.entries.append(entry_with_post())
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    assert await engine.stars.run_step(EDITED) is None

    ((_, _, post),) = discord.edited_posts()
    assert engine.downloads.ids == [3]
    assert [int(kept.id) for kept in edit_attachments(discord)] == [801]
    assert post.media == ["attachment://cat.png", "https://cdn.discordapp.com/attachments/200/5/cat.png?ex=1&is=2&hm=3"]
    assert post.files == [("attachment://report.pdf", False)]
    assert post.uploaded == {"report.pdf": UPLOADED["report.pdf"]}


async def test_an_update_that_keeps_no_file_leaves_none_of_the_old_ones(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(reupload_attachments=True)
    starred_with(discord, [])
    post_holding(discord, [attachment(801, "cat.png", "image/png")])
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    assert edit_attachments(discord) is None
    assert engine.downloads.ids == []


async def test_a_move_uploads_the_files_anew(engine: Engine, uploading: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    post_holding(uploading, [attachment(801, "cat.png", "image/png")], OLD_BOARD)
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
    post_holding(discord, [attachment(801, "cat.png", "image/png")])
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

from __future__ import annotations

import asyncio
import http
import logging
from typing import Any

import hikari
import pytest
from hub_fakes import FakeEntryService
from librebots.starboard.v1.starboard_pb2 import (
    ACTION_CREATE,
    ACTION_DELETE,
    ACTION_MOVE,
    ACTION_NONE,
    ACTION_UPDATE,
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    NAME_STYLE_NICKNAME,
    ON_POST_DELETED_FREEZE,
    ON_POST_DELETED_NOTHING,
    ON_POST_DELETED_REPOST,
    REACT_ON_POST_NONE,
    REACT_ON_POST_UPVOTE,
    REACT_ON_POST_UPVOTE_DOWNVOTE,
    BoardEmoji,
    Config,
    ConfirmPostDeletedRequest,
    ConfirmPostRequest,
    ConfirmPostResponse,
    Emoji,
    Entry,
    GetEntryRequest,
    MarkPostRemovedRequest,
    MarkPostRemovedResponse,
    OnPostDeleted,
    Post,
    ReactOnPost,
    RemoveEntryRequest,
    ReportStarsRequest,
    ReportStarsResponse,
    Tier,
)
from stars_bot import (
    ACCENT,
    AUTHOR,
    BOARD,
    CHANNEL,
    GUILD,
    ME,
    ORIGINAL,
    Discord,
    Engine,
    StarsHub,
    board_config,
    channel,
    member,
    message,
    user,
)

from starboard.ext.stars.steps import CONFIRM_PAUSE, CONFIRM_TRIES
from starboard.ext.stars.tasks import Edited, OriginalDeleted, PostDeleted, StarsChanged

POST = 600
OLD_BOARD = 220
STAR = "⭐"
THUMBS_DOWN = "👎"
EVENT = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
EDITED = Edited(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
DELETED = OriginalDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
POST_DELETED = PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=POST)
NO_PINGS = {"user_mentions": False, "role_mentions": False, "mentions_everyone": False}


def people(count: int) -> list[dict[str, Any]]:
    return [user(index, f"person{index}") for index in range(1, count + 1)]


def report(upvotes: int, downvotes: int = 0, **fields: Any) -> ReportStarsRequest:
    request = ReportStarsRequest(
        guild_id=GUILD,
        channel_id=CHANNEL,
        message_id=ORIGINAL,
        author_id=AUTHOR,
        upvotes=upvotes,
        downvotes=downvotes,
        board_channel_id=BOARD,
        required=3,
        remove_at=2,
    )
    for name, value in fields.items():
        setattr(request, name, value)
    return request


def entry_with_post(channel_id: int = BOARD, message_id: int = POST) -> Entry:
    return Entry(
        guild_id=GUILD,
        message_id=ORIGINAL,
        channel_id=CHANNEL,
        author_id=AUTHOR,
        post=Post(channel_id=channel_id, message_id=message_id),
    )


@pytest.fixture
def starred(discord: Discord) -> Discord:
    discord.add(message())
    discord.react(ORIGINAL, STAR, *people(3))
    return discord


async def test_reports_the_counts_with_the_boards_numbers(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(required=3, remove_at=1)

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(3, remove_at=1)]
    starred.rest.create_message.assert_not_awaited()
    starred.rest.edit_message.assert_not_awaited()


async def test_reports_counts_of_the_original_and_its_post(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())
    starred.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))
    starred.react(POST, STAR, user(1, "person1"), user(7, "grace"), user(ME, "librestarboard", bot=True))

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(4)]


async def test_a_message_without_an_entry_that_cannot_reach_required_is_not_reported(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    discord.add(message())
    discord.react(ORIGINAL, STAR, *people(2), user(ME, "librestarboard", bot=True))

    await engine.stars.count_report_and_act(EVENT)

    assert len(entries.lookups) == 1
    assert entries.reports == []
    discord.rest.fetch_reactions_for_emoji.assert_not_called()


async def test_a_message_with_an_entry_is_reported_below_required(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, author_id=AUTHOR))
    discord.add(message())
    discord.react(ORIGINAL, STAR, *people(1))

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(1)]


@pytest.mark.parametrize("enabled", [False, True])
async def test_nothing_is_read_without_an_enabled_board(engine: Engine, starred: Discord, enabled: bool) -> None:
    engine.configs[GUILD] = board_config(enabled=enabled, channel_id=0)

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.fetch_message.assert_not_awaited()


async def test_nothing_is_read_for_a_guild_without_a_config(engine: Engine, starred: Discord) -> None:
    del engine.configs[GUILD]

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.fetch_message.assert_not_awaited()


async def test_an_original_that_is_gone_is_not_reported(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == []
    assert entries.removals == []


@pytest.mark.parametrize("sync_deletes", [True, False])
async def test_an_original_that_is_gone_with_an_entry_is_handled_as_deleted(
    engine: Engine, discord: Discord, stars_hub: StarsHub, sync_deletes: bool
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(sync_deletes=sync_deletes)
    entries.entries.append(entry_with_post())
    discord.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))

    assert await engine.stars.count_report_and_act(EVENT) is None

    assert entries.reports == []
    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=sync_deletes)]
    if sync_deletes:
        discord.rest.delete_message.assert_awaited_once_with(BOARD, POST)
        assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=POST)]
    else:
        discord.rest.delete_message.assert_not_awaited()


async def test_a_bots_message_counts_zero_while_bot_messages_are_filtered(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(filter_bots=True)
    discord.add(message(author=user(AUTHOR, "helper", bot=True)))
    discord.react(ORIGINAL, STAR, *people(5))

    await engine.stars.count_report_and_act(EVENT)
    assert entries.reports == []

    entries.entries.append(entry_with_post())
    await engine.stars.count_report_and_act(EVENT)
    assert entries.reports == [report(0)]


async def test_an_age_restricted_message_counts_zero_on_a_board_that_is_not(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())
    starred.channels[CHANNEL] = channel(CHANNEL, nsfw=True)

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(0)]
    starred.rest.fetch_reactions_for_emoji.assert_not_called()


async def test_create_sends_the_post_reacts_and_confirms_it(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post),) = starred.sent_posts()
    sending = starred.rest.create_message.await_args_list[0]
    assert board == BOARD
    assert post.count_line.startswith(f"{STAR} **3** | ")
    assert {name: sending.kwargs[name] for name in NO_PINGS} == NO_PINGS
    sent = max(starred.messages)
    starred.rest.add_reaction.assert_awaited_once_with(BOARD, sent, STAR)
    assert entries.confirmations == [
        ConfirmPostRequest(
            guild_id=GUILD, message_id=ORIGINAL, claim_token=77, post=Post(channel_id=BOARD, message_id=sent)
        )
    ]
    assert len(entries.reports) == 1


@pytest.mark.parametrize(
    ("react_on_post", "reactions"),
    [
        (REACT_ON_POST_NONE, []),
        (REACT_ON_POST_UPVOTE, [STAR]),
        (REACT_ON_POST_UPVOTE_DOWNVOTE, [STAR, THUMBS_DOWN]),
    ],
    ids=["none", "upvote", "upvote-downvote"],
)
async def test_the_bot_reacts_on_a_new_post_as_the_board_says(
    engine: Engine,
    starred: Discord,
    stars_hub: StarsHub,
    react_on_post: ReactOnPost.ValueType,
    reactions: list[str],
) -> None:
    entries, _, _ = stars_hub
    config = board_config(react_on_post=react_on_post)
    config.emojis.append(BoardEmoji(emoji=Emoji(unicode=THUMBS_DOWN), kind=EMOJI_KIND_DOWN))
    engine.configs[GUILD] = config
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    sent = max(starred.messages)
    reacted = [reaction.args for reaction in starred.rest.add_reaction.await_args_list]
    assert reacted == [(BOARD, sent, emoji) for emoji in reactions]
    assert len(entries.confirmations) == 1


async def test_plus_and_minus_reacts_with_the_plus_alone_on_a_board_without_minus(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(react_on_post=REACT_ON_POST_UPVOTE_DOWNVOTE)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.add_reaction.assert_awaited_once_with(BOARD, max(starred.messages), STAR)


async def test_a_post_the_hub_does_not_keep_is_deleted(engine: Engine, starred: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.confirmed = ConfirmPostResponse(kept=False)

    await engine.stars.count_report_and_act(EVENT)

    (deleted,) = starred.rest.delete_message.await_args_list
    channel_id, sent = deleted.args
    assert int(channel_id) == BOARD
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=int(sent))]
    assert len(entries.reports) == 1
    starred.rest.add_reaction.assert_not_awaited()


async def test_counts_again_when_the_confirmed_counts_differ(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post(BOARD, 9000)))
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=4)
    send = starred.rest.create_message.side_effect

    async def star_while_sending(channel_id: int, **kwargs: Any) -> hikari.Message:
        starred.react(ORIGINAL, STAR, user(7, "grace"))
        return await send(channel_id, **kwargs)

    starred.rest.create_message.side_effect = star_while_sending

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(3), report(4)]
    ((_, first),) = starred.sent_posts()
    assert first.count_line.startswith(f"{STAR} **3** | ")
    ((board, post_id, post),) = starred.edited_posts()
    assert (board, post_id) == (BOARD, 9000)
    assert post.count_line.startswith(f"{STAR} **4** | ")


async def test_confirm_post_is_tried_again_while_the_hub_is_unavailable(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.unavailable = 3

    await engine.stars.count_report_and_act(EVENT)

    assert len(entries.confirmations) == 4
    assert engine.pauses.seconds == [CONFIRM_PAUSE] * 3
    starred.rest.delete_message.assert_not_awaited()


async def test_a_post_stays_when_the_hub_stays_unavailable_for_a_minute(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.unavailable = 100

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    assert len(entries.confirmations) == CONFIRM_TRIES
    assert sum(engine.pauses.seconds) == 60
    starred.rest.delete_message.assert_not_awaited()
    assert "stays unconfirmed, because the hub stayed unavailable" in caplog.text


async def test_update_edits_the_post(engine: Engine, starred: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post_id, post),) = starred.edited_posts()
    assert (board, post_id) == (BOARD, POST)
    assert post.count_line.startswith(f"{STAR} **3** | ")
    edit = starred.rest.edit_message.await_args_list[0]
    assert {name: edit.kwargs[name] for name in NO_PINGS} == NO_PINGS
    starred.rest.create_message.assert_not_awaited()


async def test_a_post_that_is_gone_when_updated_counts_as_deleted(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))
    starred.rest.edit_message.side_effect = unknown("Message", 10008)

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.steps"):
        assert await engine.stars.count_report_and_act(EVENT) is None

    assert f"Post {POST} in channel {BOARD} of guild {GUILD} is gone, so it counts as deleted" in caplog.text
    assert entries.marks == [mark(ON_POST_DELETED_FREEZE)]
    starred.rest.delete_message.assert_not_awaited()
    starred.rest.create_message.assert_not_awaited()


async def test_a_post_that_went_with_its_channel_when_updated_counts_as_deleted_doing_nothing(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(on_post_deleted=ON_POST_DELETED_REPOST)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))
    starred.rest.edit_message.side_effect = unknown("Channel", 10003)

    await engine.stars.count_report_and_act(EVENT)

    assert entries.marks == [mark(ON_POST_DELETED_NOTHING)]


async def test_a_post_that_is_gone_when_updated_is_posted_again_on_a_claim(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(on_post_deleted=ON_POST_DELETED_REPOST)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=79))
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=3)
    starred.rest.edit_message.side_effect = unknown("Message", 10008)

    assert await engine.stars.count_report_and_act(EVENT) is None

    assert entries.marks == [mark(ON_POST_DELETED_REPOST)]
    ((board, post),) = starred.sent_posts()
    assert board == BOARD
    assert post.count_line.startswith(f"{STAR} **3** | ")
    assert [confirmation.claim_token for confirmation in entries.confirmations] == [79]
    assert len(entries.reports) == 1


async def test_delete_deletes_the_old_post(engine: Engine, starred: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    starred.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.answers.append(ReportStarsResponse(action=ACTION_DELETE, old_post=Post(channel_id=BOARD, message_id=POST)))

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.delete_message.assert_awaited_once_with(BOARD, POST)
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=POST)]


async def test_move_deletes_the_old_post_and_posts_on_the_new_board(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    starred.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.answers.append(
        ReportStarsResponse(action=ACTION_MOVE, claim_token=78, old_post=Post(channel_id=OLD_BOARD, message_id=POST))
    )

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.delete_message.assert_awaited_once_with(OLD_BOARD, POST)
    ((board, _),) = starred.sent_posts()
    sent = max(starred.messages)
    assert board == BOARD
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=POST)]
    assert entries.confirmations == [
        ConfirmPostRequest(
            guild_id=GUILD, message_id=ORIGINAL, claim_token=78, post=Post(channel_id=BOARD, message_id=sent)
        )
    ]


async def test_a_hub_failure_stops_the_step(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.broken = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    assert f"Stopped counting message {ORIGINAL} of guild {GUILD}: GetEntry failed with INTERNAL" in caplog.text
    starred.rest.create_message.assert_not_awaited()


async def test_a_post_discord_refuses_to_send_is_not_confirmed(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    starred.rest.create_message.side_effect = hikari.ForbiddenError(
        url="", headers={}, raw_body="", message="Missing Permissions", code=50013
    )

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    assert entries.confirmations == []
    assert "Missing Permissions" in caplog.text


async def test_a_new_post_shows_its_tier_and_the_bot_reacts_with_the_plus_emoji(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD].tiers.append(Tier(threshold=3, emoji=Emoji(unicode="🔥"), color=0xE24B4A))
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = starred.sent_posts()
    assert post.count_line.startswith("🔥 **3** | ")
    assert post.accent == 0xE24B4A
    starred.rest.add_reaction.assert_awaited_once_with(BOARD, max(starred.messages), STAR)


async def test_an_update_moves_the_post_to_the_tier_of_its_new_count(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD].tiers.append(Tier(threshold=4, emoji=Emoji(unicode="🔥"), color=0xE24B4A))
    entries.answers.extend(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()) for _ in range(2))

    await engine.stars.count_report_and_act(EVENT)
    starred.react(ORIGINAL, STAR, user(4, "person4"))
    await engine.stars.count_report_and_act(EVENT)

    (_, _, before), (_, _, after) = starred.edited_posts()
    assert (before.count_line.split(" | ")[0], before.accent) == (f"{STAR} **3**", ACCENT)
    assert (after.count_line.split(" | ")[0], after.accent) == ("🔥 **4**", 0xE24B4A)


async def test_a_post_with_nicknames_reads_the_author_from_discord(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(name_style=NAME_STYLE_NICKNAME)
    starred.members[AUTHOR] = member(AUTHOR, "alice", "Ally")
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = starred.sent_posts()
    assert post.texts[0] == "**Ally**\nLook at this"
    starred.rest.fetch_member.assert_awaited_once_with(GUILD, AUTHOR)


async def test_a_post_with_nicknames_does_not_trust_an_old_nickname_in_the_cache(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(name_style=NAME_STYLE_NICKNAME)
    starred.cache.get_member.return_value = starred.entities.deserialize_member(
        member(AUTHOR, "alice", "Old"), guild_id=hikari.Snowflake(GUILD)
    )
    starred.members[AUTHOR] = member(AUTHOR, "alice", "Ally")
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = starred.sent_posts()
    assert post.texts[0] == "**Ally**\nLook at this"


@pytest.mark.parametrize(
    "error",
    [
        hikari.NotFoundError(url="", headers={}, raw_body="", message="Unknown Member", code=10007),
        hikari.ForbiddenError(url="", headers={}, raw_body="", message="Missing Access", code=50001),
        hikari.InternalServerError(url="", status=http.HTTPStatus.BAD_GATEWAY, headers={}, raw_body=""),
    ],
    ids=["left", "forbidden", "discord-down"],
)
async def test_a_post_with_nicknames_names_the_author_by_display_name_when_discord_has_no_member(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture, error: hikari.HTTPError
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(name_style=NAME_STYLE_NICKNAME)
    starred.rest.fetch_member.side_effect = error
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = starred.sent_posts()
    assert post.texts[0] == "**Alice**\nLook at this"
    assert len(entries.confirmations) == 1
    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings == [
        f"Could not read author {AUTHOR} of message {ORIGINAL} in guild {GUILD}: {type(error).__name__}"
    ]


async def test_a_moved_post_with_nicknames_goes_out_when_discord_has_no_member(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(name_style=NAME_STYLE_NICKNAME)
    starred.rest.fetch_member.side_effect = hikari.InternalServerError(
        url="", status=http.HTTPStatus.BAD_GATEWAY, headers={}, raw_body=""
    )
    entries.answers.append(
        ReportStarsResponse(action=ACTION_MOVE, claim_token=77, old_post=Post(channel_id=OLD_BOARD, message_id=POST))
    )
    starred.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))

    await engine.stars.count_report_and_act(EVENT)

    ((board, post),) = starred.sent_posts()
    assert board == BOARD
    assert post.texts[0] == "**Alice**\nLook at this"


async def test_a_post_of_a_webhook_with_nicknames_reads_no_member(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(name_style=NAME_STYLE_NICKNAME)
    discord.add(message(webhook_id="600"))
    discord.react(ORIGINAL, STAR, *people(3))
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((_, post),) = discord.sent_posts()
    assert post.texts[0] == "**Alice**\nLook at this"
    discord.rest.fetch_member.assert_not_awaited()


async def test_a_post_without_nicknames_reads_no_member(engine: Engine, starred: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    assert len(starred.sent_posts()) == 1
    starred.cache.get_member.assert_not_called()
    starred.rest.fetch_member.assert_not_awaited()


async def test_posts_to_one_board_channel_are_sent_one_at_a_time(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    second = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL + 1)
    starred.react(ORIGINAL + 1, STAR, *people(3))
    entries.answers.extend(ReportStarsResponse(action=ACTION_CREATE, claim_token=token) for token in (77, 78))
    # The avatar's alt text is the last text a post asks for.
    for message_id in (ORIGINAL, ORIGINAL + 1):
        starred.add(message(message_id))
    first_started, second_built, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    send = starred.rest.create_message.side_effect
    order: list[str] = []
    asked: list[str] = []

    def text(locale: str, key: str, **args: str | int) -> str:
        asked.append(key)
        if asked.count("starboard-post.avatar") == 2:
            second_built.set()
        return engine.catalog.text(locale, key, **args)

    async def create_message(channel_id: int, **kwargs: Any) -> hikari.Message:
        order.append("start")
        if len(order) == 1:
            first_started.set()
            await release.wait()
        message = await send(channel_id, **kwargs)
        order.append("end")
        return message

    engine.texts.text.side_effect = text
    starred.rest.create_message.side_effect = create_message
    async with asyncio.timeout(2):
        first_step = asyncio.create_task(engine.stars.count_report_and_act(EVENT))
        await first_started.wait()
        second_step = asyncio.create_task(engine.stars.count_report_and_act(second))
        await second_built.wait()
        release.set()
        await asyncio.gather(first_step, second_step)

    assert order == ["start", "end", "start", "end"]
    assert [int(reaction.args[1]) for reaction in starred.rest.add_reaction.await_args_list] == [9000, 9001]


async def test_a_post_in_a_former_board_channel_hands_its_stars_to_the_original(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post(OLD_BOARD, POST))
    discord.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))
    discord.react(POST, STAR, *people(5))

    follow_up = await engine.stars.count_report_and_act(
        StarsChanged(guild_id=GUILD, channel_id=OLD_BOARD, message_id=POST)
    )

    assert follow_up == EVENT
    assert entries.reports == []


async def test_a_post_discord_refuses_to_read_stops_the_step(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())
    starred.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))
    fetch = starred.rest.fetch_message.side_effect

    async def refuse_the_post(channel_id: int, message_id: int) -> hikari.Message:
        if message_id == POST:
            raise hikari.ForbiddenError(url="", headers={}, raw_body="", message="Missing Access", code=50001)
        return await fetch(channel_id, message_id)

    starred.rest.fetch_message.side_effect = refuse_the_post

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == []


async def test_a_post_that_is_gone_counts_only_the_original(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())

    await engine.stars.count_report_and_act(EVENT)

    assert entries.reports == [report(3)]


async def test_move_sends_the_new_post_when_the_old_ones_deletion_is_not_confirmed(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.deletions_fail = True
    starred.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.answers.append(
        ReportStarsResponse(action=ACTION_MOVE, claim_token=78, old_post=Post(channel_id=OLD_BOARD, message_id=POST))
    )

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.delete_message.assert_awaited_once_with(OLD_BOARD, POST)
    ((board, _),) = starred.sent_posts()
    assert board == BOARD
    assert len(entries.confirmations) == 1


@pytest.mark.parametrize("later", [board_config(enabled=False), board_config(channel_id=OLD_BOARD)])
async def test_a_board_switched_off_or_moved_during_the_step_gets_no_new_post(
    engine: Engine, starred: Discord, stars_hub: StarsHub, later: Config
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    engine.config_cache.get.side_effect = [board_config(), later]

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.create_message.assert_not_awaited()
    assert entries.confirmations == []


@pytest.mark.parametrize("later", [board_config(enabled=False), board_config(channel_id=OLD_BOARD)])
async def test_a_board_switched_off_or_moved_during_the_step_keeps_its_post_as_it_is(
    engine: Engine, starred: Discord, stars_hub: StarsHub, later: Config
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))
    engine.config_cache.get.side_effect = [board_config(), later]

    await engine.stars.count_report_and_act(EVENT)

    starred.rest.edit_message.assert_not_awaited()


def unknown(what: str, code: int) -> hikari.NotFoundError:
    return hikari.NotFoundError(url="", headers={}, raw_body="", message=f"Unknown {what}", code=code)


def mark(on_post_deleted: OnPostDeleted.ValueType, post_id: int = POST) -> MarkPostRemovedRequest:
    return MarkPostRemovedRequest(guild_id=GUILD, message_id=post_id, on_post_deleted=on_post_deleted)


async def test_an_edit_rebuilds_the_post_from_the_edited_original(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())
    starred.messages[ORIGINAL]["content"] = "Look at this, edited"
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))

    assert await engine.stars.run_step(EDITED) is None

    assert entries.reports == [report(3)]
    ((board, post_id, post),) = starred.edited_posts()
    assert (board, post_id) == (BOARD, POST)
    assert any("Look at this, edited" in text for text in post.texts)


async def test_an_edit_of_a_message_without_a_post_stops_after_asking_the_hub(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, author_id=AUTHOR))

    await engine.stars.run_step(EDITED)
    entries.entries.clear()
    await engine.stars.run_step(EDITED)

    assert entries.lookups == [GetEntryRequest(guild_id=GUILD, message_id=ORIGINAL)] * 2
    starred.rest.fetch_message.assert_not_awaited()
    assert entries.reports == []


async def test_an_edit_is_left_alone_once_the_guild_stopped_syncing_edits(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())
    engine.configs[GUILD] = board_config(sync_edits=False)

    await engine.stars.run_step(EDITED)

    assert entries.lookups == []
    assert entries.reports == []


@pytest.mark.parametrize("sync_deletes", [True, False])
async def test_a_deleted_original_removes_its_entry_and_deletes_the_post_the_hub_returns(
    engine: Engine, discord: Discord, stars_hub: StarsHub, sync_deletes: bool
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(sync_deletes=sync_deletes)
    entries.entries.append(entry_with_post())
    discord.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))

    assert await engine.stars.run_step(DELETED) is None

    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=sync_deletes)]
    assert entries.lookups == []
    deleted = [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=POST)]
    assert entries.deleted == (deleted if sync_deletes else [])
    assert (POST in discord.messages) is not sync_deletes


@pytest.mark.parametrize("settings", [{"enabled": False}, {"channel_id": 0}])
async def test_a_deleted_original_removes_its_entry_while_the_board_is_off(
    engine: Engine, discord: Discord, stars_hub: StarsHub, settings: dict[str, bool | int]
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(**settings)

    await engine.stars.run_step(DELETED)

    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=True)]


async def test_a_deleted_original_in_a_guild_without_a_config_asks_nothing(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    del engine.configs[GUILD]

    await engine.stars.run_step(DELETED)

    assert entries.removals == []


async def test_a_deleted_post_is_marked_removed_with_the_guilds_choice(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await engine.stars.run_step(POST_DELETED) is None

    assert entries.marks == [mark(ON_POST_DELETED_FREEZE)]
    discord.rest.fetch_message.assert_not_awaited()
    discord.rest.create_message.assert_not_awaited()


async def test_a_post_that_went_with_its_channel_is_marked_removed_doing_nothing(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    await engine.stars.run_step(
        PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=POST, with_channel=True)
    )

    assert entries.marks == [mark(ON_POST_DELETED_NOTHING)]


async def test_the_leftover_of_a_deleted_post_is_deleted(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    discord.add(message(601, BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.mark_answers.append(
        MarkPostRemovedResponse(action=ACTION_NONE, leftover=Post(channel_id=BOARD, message_id=601))
    )

    await engine.stars.run_step(POST_DELETED)

    discord.rest.delete_message.assert_awaited_once_with(BOARD, 601)
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=601)]


async def test_a_deleted_post_is_posted_again_and_confirmed_on_a_claim(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(on_post_deleted=ON_POST_DELETED_REPOST)
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80))
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=3)

    assert await engine.stars.run_step(POST_DELETED) is None

    assert entries.marks == [mark(ON_POST_DELETED_REPOST)]
    ((board, post),) = starred.sent_posts()
    assert board == BOARD
    assert post.count_line.startswith(f"{STAR} **3** | ")
    sent = max(starred.messages)
    starred.rest.add_reaction.assert_awaited_once_with(BOARD, sent, STAR)
    assert entries.confirmations == [
        ConfirmPostRequest(
            guild_id=GUILD, message_id=ORIGINAL, claim_token=80, post=Post(channel_id=BOARD, message_id=sent)
        )
    ]
    assert entries.reports == []


async def test_a_post_posted_again_with_other_counts_than_the_hubs_is_counted_again(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80))
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=5)

    assert await engine.stars.run_step(POST_DELETED) == EVENT


async def test_a_post_whose_original_is_gone_is_not_posted_again(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80))

    await engine.stars.run_step(POST_DELETED)

    discord.rest.create_message.assert_not_awaited()
    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=True)]


@pytest.mark.parametrize("event", [DELETED, POST_DELETED], ids=["original", "post"])
async def test_a_hub_failure_stops_a_deletion_step(
    engine: Engine,
    discord: Discord,
    stars_hub: StarsHub,
    caplog: pytest.LogCaptureFixture,
    event: OriginalDeleted | PostDeleted,
) -> None:
    entries, _, _ = stars_hub
    entries.broken = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        assert await engine.stars.run_step(event) is None

    assert f"Stopped handling a deletion for message {ORIGINAL} of guild {GUILD}: " in caplog.text


async def test_a_regional_letter_counts_and_the_bot_reacts_with_it(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    config = board_config()
    del config.emojis[:]
    config.emojis.append(BoardEmoji(emoji=Emoji(unicode="🇦"), kind=EMOJI_KIND_UP))
    engine.configs[GUILD] = config
    discord.add(message())
    discord.react(ORIGINAL, "🇦", *people(3))
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.run_step(EVENT)

    assert entries.reports == [report(3)]
    ((_, post),) = discord.sent_posts()
    assert post.count_line.startswith("🇦 **3** | ")
    discord.rest.add_reaction.assert_awaited_once_with(BOARD, max(discord.messages), hikari.UnicodeEmoji("🇦"))


async def test_an_edit_of_a_post_is_left_alone(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with_post())

    follow_up = await engine.stars.run_step(Edited(guild_id=GUILD, channel_id=BOARD, message_id=POST))

    assert follow_up is None
    discord.rest.fetch_message.assert_not_awaited()
    assert entries.reports == []


async def test_a_post_is_posted_again_when_its_leftovers_deletion_is_not_confirmed(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.deletions_fail = True
    starred.add(message(601, BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.mark_answers.append(
        MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80, leftover=Post(channel_id=BOARD, message_id=601))
    )
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=3)

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        assert await engine.stars.run_step(POST_DELETED) is None

    assert f"Reposting message {ORIGINAL} of guild {GUILD} on: ConfirmPostDeleted failed" in caplog.text
    starred.rest.delete_message.assert_awaited_once_with(BOARD, 601)
    ((board, _),) = starred.sent_posts()
    assert board == BOARD
    assert [confirmation.claim_token for confirmation in entries.confirmations] == [80]


async def test_a_post_whose_stars_cannot_count_is_not_posted_again(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(filter_bots=True)
    discord.add(message(author=user(AUTHOR, "helper", bot=True)))
    discord.react(ORIGINAL, STAR, *people(3))
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80))

    assert await engine.stars.run_step(POST_DELETED) is None

    discord.rest.create_message.assert_not_awaited()
    discord.rest.fetch_reactions_for_emoji.assert_not_called()
    assert entries.confirmations == []


def delete_once_reported(discord: Discord, entries: FakeEntryService) -> None:
    fetch = discord.rest.fetch_message.side_effect

    async def fetch_until_reported(channel_id: int, message_id: int) -> hikari.Message:
        if message_id == ORIGINAL and entries.reports:
            discord.messages.pop(ORIGINAL, None)
        return await fetch(channel_id, message_id)

    discord.rest.fetch_message.side_effect = fetch_until_reported


@pytest.mark.parametrize("sync_deletes", [True, False])
async def test_an_original_deleted_while_it_is_reported_gets_no_first_post(
    engine: Engine, starred: Discord, stars_hub: StarsHub, sync_deletes: bool
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(sync_deletes=sync_deletes)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    delete_once_reported(starred, entries)

    assert await engine.stars.count_report_and_act(EVENT) is None

    assert len(entries.reports) == 1
    starred.rest.create_message.assert_not_awaited()
    assert entries.confirmations == []
    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=sync_deletes)]


MOVED = ReportStarsResponse(action=ACTION_MOVE, claim_token=78, old_post=Post(channel_id=OLD_BOARD, message_id=POST))


async def test_a_post_moved_while_its_original_is_deleted_goes_with_sync_deletes_on(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    starred.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.answers.append(MOVED)
    delete_once_reported(starred, entries)

    assert await engine.stars.count_report_and_act(EVENT) is None

    starred.rest.delete_message.assert_awaited_once_with(OLD_BOARD, POST)
    starred.rest.create_message.assert_not_awaited()
    assert entries.confirmations == []
    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=True)]


async def test_a_post_moved_while_its_original_is_deleted_stays_with_sync_deletes_off(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(sync_deletes=False)
    starred.add(message(POST, OLD_BOARD, user(ME, "librestarboard", bot=True), ""))
    entries.answers.append(MOVED)
    delete_once_reported(starred, entries)

    assert await engine.stars.count_report_and_act(EVENT) is None

    starred.rest.delete_message.assert_awaited_once_with(OLD_BOARD, POST)
    ((board, post),) = starred.sent_posts()
    assert board == BOARD
    assert post.count_line.startswith(f"{STAR} **3** | ")
    sent = max(starred.messages)
    assert entries.confirmations == [
        ConfirmPostRequest(
            guild_id=GUILD, message_id=ORIGINAL, claim_token=78, post=Post(channel_id=BOARD, message_id=sent)
        )
    ]
    assert entries.removals == [RemoveEntryRequest(guild_id=GUILD, message_id=ORIGINAL, delete_post=False)]
    assert sent in starred.messages


async def test_an_age_restricted_original_is_not_posted_again_on_a_board_that_is_not(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    starred.channels[CHANNEL] = channel(CHANNEL, nsfw=True)
    entries.mark_answers.append(MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80))

    assert await engine.stars.run_step(POST_DELETED) is None

    starred.rest.create_message.assert_not_awaited()
    starred.rest.fetch_reactions_for_emoji.assert_not_called()
    assert entries.confirmations == []

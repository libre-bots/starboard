from __future__ import annotations

import asyncio
import logging
from typing import Any

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import (
    ACTION_CREATE,
    ACTION_DELETE,
    ACTION_MOVE,
    ACTION_UPDATE,
    JUMP_LINK_BUTTON,
    Config,
    ConfirmPostDeletedRequest,
    ConfirmPostRequest,
    ConfirmPostResponse,
    Entry,
    Post,
    ReportStarsRequest,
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
    board_config,
    channel,
    message,
    user,
)

from starboard.ext.stars.steps import CONFIRM_PAUSE, CONFIRM_TRIES
from starboard.ext.stars.tasks import StarsChanged

POST = 600
OLD_BOARD = 220
STAR = "⭐"
EVENT = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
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

    assert entries.lookups == []
    assert entries.reports == []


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


async def test_a_post_the_hub_does_not_keep_is_deleted(engine: Engine, starred: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.confirmed = ConfirmPostResponse(kept=False)

    await engine.stars.count_report_and_act(EVENT)

    sent = int(starred.rest.add_reaction.await_args_list[0].args[1])
    starred.rest.delete_message.assert_awaited_once_with(BOARD, sent)
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=sent)]
    assert len(entries.reports) == 1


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


async def test_a_post_that_is_gone_is_left_alone_when_updated(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()))
    starred.rest.edit_message.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message="Unknown Message", code=10008
    )

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    assert f"Post {POST} in channel {BOARD} of guild {GUILD} is gone, so it was not updated" in caplog.text
    starred.rest.delete_message.assert_not_awaited()
    starred.rest.create_message.assert_not_awaited()
    assert entries.deleted == []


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


async def test_settings_posts_cannot_follow_yet_are_logged_once_per_guild(
    engine: Engine, starred: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(jump_link=JUMP_LINK_BUTTON)
    entries.answers.extend(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with_post()) for _ in range(2))

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)
        await engine.stars.count_report_and_act(EVENT)

    assert caplog.text.count(f"Guild {GUILD} set jump_link, which posts cannot follow yet") == 1
    assert len(starred.edited_posts()) == 2


async def test_posts_to_one_board_channel_are_sent_one_at_a_time(
    engine: Engine, starred: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    second = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL + 1)
    starred.react(ORIGINAL + 1, STAR, *people(3))
    entries.answers.extend(ReportStarsResponse(action=ACTION_CREATE, claim_token=token) for token in (77, 78))
    # Text long enough to stand beside the avatar, whose alt text is the last text a post asks for.
    for message_id in (ORIGINAL, ORIGINAL + 1):
        starred.add(message(message_id, content="A message long enough to stand beside the avatar of its author"))
    first_sent, second_built, reacting = asyncio.Event(), asyncio.Event(), asyncio.Event()
    send = starred.rest.create_message.side_effect
    order: list[str] = []
    asked: list[str] = []

    def text(locale: str, key: str, **args: str | int) -> str:
        asked.append(key)
        if asked.count("starboard-post.avatar") == 2:
            second_built.set()
        return engine.catalog.text(locale, key, **args)

    async def create_message(channel_id: int, **kwargs: Any) -> hikari.Message:
        order.append("send")
        first_sent.set()
        return await send(channel_id, **kwargs)

    async def add_reaction(*_: Any) -> None:
        await reacting.wait()
        order.append("reacted")

    engine.texts.text.side_effect = text
    starred.rest.create_message.side_effect = create_message
    starred.rest.add_reaction.side_effect = add_reaction
    async with asyncio.timeout(2):
        first_step = asyncio.create_task(engine.stars.count_report_and_act(EVENT))
        await first_sent.wait()
        second_step = asyncio.create_task(engine.stars.count_report_and_act(second))
        await second_built.wait()
        reacting.set()
        await asyncio.gather(first_step, second_step)

    assert order == ["send", "reacted", "send", "reacted"]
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

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import (
    ACTION_CREATE,
    ACTION_DELETE,
    ACTION_MOVE,
    ACTION_NONE,
    ACTION_UPDATE,
    JUMP_LINK_BUTTON,
    ON_POST_DELETED_FREEZE,
    ON_POST_DELETED_NOTHING,
    ON_POST_DELETED_REPOST,
    ON_POST_DELETED_TRASH,
    POST_STYLE_COPY,
    POST_STYLE_FORWARD,
    ConfirmPostDeletedRequest,
    ConfirmPostRequest,
    ConfirmPostResponse,
    Emoji,
    Entry,
    MarkPostRemovedRequest,
    MarkPostRemovedResponse,
    OnPostDeleted,
    Post,
    ReportStarsResponse,
    Tier,
)
from stars_bot import (
    AUTHOR,
    BOARD,
    CHANNEL,
    GUILD,
    LINK,
    ME,
    ORIGINAL,
    Discord,
    Engine,
    StarsHub,
    board_config,
    message,
    user,
)

from starboard.ext.stars.tasks import Edited, PostDeleted, StarsChanged

FORWARD = 600
COUNT = 601
COPY = 602
OLD_BOARD = 220
STAR = "⭐"
EVENT = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
NO_PINGS = {"user_mentions": False, "role_mentions": False, "mentions_everyone": False}
FROM = "From **Alice**"
FORWARD_POST = Post(channel_id=BOARD, message_id=FORWARD, count_message_id=COUNT)
COPIED_POST = Post(channel_id=BOARD, message_id=COPY)
POLL = {
    "question": {"text": "Pizza or pasta?"},
    "answers": [{"answer_id": 1, "poll_media": {"text": "Pizza"}}, {"answer_id": 2, "poll_media": {"text": "Pasta"}}],
    "expiry": "2026-12-03T12:00:00+00:00",
    "allow_multiselect": False,
    "layout_type": 1,
}


def people(count: int) -> list[dict[str, Any]]:
    return [user(index, f"person{index}") for index in range(1, count + 1)]


def bot_message(message_id: int, channel_id: int = BOARD) -> dict[str, Any]:
    return message(message_id, channel_id, user(ME, "librestarboard", bot=True), "")


def entry_with(post: Post) -> Entry:
    return Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, author_id=AUTHOR, post=post)


def mark(on_post_deleted: OnPostDeleted.ValueType, post_id: int) -> MarkPostRemovedRequest:
    return MarkPostRemovedRequest(guild_id=GUILD, message_id=post_id, on_post_deleted=on_post_deleted)


def forwarded(discord: Discord) -> list[tuple[int, int]]:
    """The board and the original of each forward the bot sent, in order."""
    return [(int(call.args[0]), int(call.args[1].id)) for call in discord.rest.forward_message.await_args_list]


@pytest.fixture
def forwarding(engine: Engine, discord: Discord) -> Discord:
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_FORWARD)
    discord.add(message())
    discord.react(ORIGINAL, STAR, *people(3))
    return discord


async def test_a_forward_board_sends_the_count_message_and_forwards_the_original_below_it(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    ((board, count_message),) = forwarding.sent_count_messages()
    assert board == BOARD
    assert count_message.line == f"{STAR} **3** | {FROM}: {LINK}"
    assert count_message.buttons == []
    assert not count_message.components_v2
    sending = forwarding.rest.create_message.await_args_list[0]
    assert {name: sending.kwargs[name] for name in NO_PINGS} == NO_PINGS
    assert forwarded(forwarding) == [(BOARD, ORIGINAL)]
    count, forward = sorted(forwarding.messages)[-2:]
    assert "message_snapshots" not in forwarding.messages[count]
    assert forwarding.messages[forward]["message_snapshots"][0]["message"]["content"] == "Look at this"
    assert entries.confirmations == [
        ConfirmPostRequest(
            guild_id=GUILD,
            message_id=ORIGINAL,
            claim_token=77,
            post=Post(channel_id=BOARD, message_id=forward, count_message_id=count),
        )
    ]
    forwarding.rest.add_reaction.assert_awaited_once_with(BOARD, forward, STAR)


async def test_a_count_message_and_its_forward_stand_together_on_the_board(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    second = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL + 1)
    forwarding.add(message(ORIGINAL + 1))
    forwarding.react(ORIGINAL + 1, STAR, *people(3))
    entries.answers.extend(ReportStarsResponse(action=ACTION_CREATE, claim_token=token) for token in (77, 78))
    first_forwarding, second_built, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    forward, send = forwarding.rest.forward_message.side_effect, forwarding.rest.create_message.side_effect
    order: list[str] = []
    asked: list[str] = []

    # The author's line is the last text a count message asks for.
    def text(locale: str, key: str, **args: str | int) -> str:
        asked.append(key)
        if asked.count("starboard-post.from") == 2:
            second_built.set()
        return engine.catalog.text(locale, key, **args)

    async def forward_message(channel_id: int, original: hikari.Message) -> hikari.Message:
        order.append(f"forward {original.id}")
        if len(order) == 2:
            first_forwarding.set()
            await release.wait()
        return await forward(channel_id, original)

    async def create_message(
        channel_id: int, content: str, **kwargs: Sequence[hikari.api.ComponentBuilder] | bool
    ) -> hikari.Message:
        order.append("count message")
        return await send(channel_id, content, **kwargs)

    engine.texts.text.side_effect = text
    forwarding.rest.forward_message.side_effect = forward_message
    forwarding.rest.create_message.side_effect = create_message
    async with asyncio.timeout(2):
        first_step = asyncio.create_task(engine.stars.count_report_and_act(EVENT))
        await first_forwarding.wait()
        second_step = asyncio.create_task(engine.stars.count_report_and_act(second))
        await second_built.wait()
        release.set()
        await asyncio.gather(first_step, second_step)

    assert order == ["count message", f"forward {ORIGINAL}", "count message", f"forward {ORIGINAL + 1}"]
    assert [confirmation.post for confirmation in entries.confirmations] == [
        Post(channel_id=BOARD, message_id=9001, count_message_id=9000),
        Post(channel_id=BOARD, message_id=9003, count_message_id=9002),
    ]


async def test_a_count_message_whose_forward_discord_refuses_is_taken_back(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    forwarding.rest.forward_message.side_effect = hikari.ForbiddenError(
        url="", headers={}, raw_body="", message="Missing Permissions", code=50013
    )

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    forwarding.rest.delete_message.assert_awaited_once_with(BOARD, 9000)
    assert sorted(forwarding.messages) == [ORIGINAL]
    assert forwarding.sent_posts() == []
    assert entries.confirmations == []
    assert f"Stopped counting message {ORIGINAL} of guild {GUILD}" in caplog.text


async def test_a_forward_the_hub_does_not_keep_is_deleted_with_its_count_message(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.confirmed = ConfirmPostResponse(kept=False)

    await engine.stars.count_report_and_act(EVENT)

    assert [int(call.args[1]) for call in forwarding.rest.delete_message.await_args_list] == [9001, 9000]
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=sent) for sent in (9001, 9000)]
    assert sorted(forwarding.messages) == [ORIGINAL]
    forwarding.rest.add_reaction.assert_not_awaited()


@pytest.mark.parametrize(
    "fields",
    [{"poll": POLL}, {"type": hikari.MessageType.CHANNEL_PINNED_MESSAGE}, {"activity": {"type": 1}}],
    ids=["poll", "pin", "activity"],
)
async def test_a_message_discord_does_not_forward_goes_out_as_a_copy_on_a_forward_board(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub, fields: dict[str, Any]
) -> None:
    entries, _, _ = stars_hub
    forwarding.add(message(**fields))
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    await engine.stars.count_report_and_act(EVENT)

    forwarding.rest.forward_message.assert_not_awaited()
    ((board, post),) = forwarding.sent_posts()
    assert board == BOARD
    assert post.count_line == f"{STAR} **3** | {LINK}"
    assert [confirmation.post for confirmation in entries.confirmations] == [Post(channel_id=BOARD, message_id=9000)]


async def test_a_message_discord_refuses_to_forward_goes_out_as_a_copy_without_its_count_message(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    forwarding.unforwardable.add(ORIGINAL)
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))

    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.steps"):
        await engine.stars.count_report_and_act(EVENT)

    assert forwarded(forwarding) == [(BOARD, ORIGINAL)]
    forwarding.rest.delete_message.assert_awaited_once_with(BOARD, 9000)
    ((_, post),) = forwarding.sent_posts()
    assert post.texts[0] == "**Alice**\nLook at this"
    assert sorted(forwarding.messages) == [ORIGINAL, 9001]
    assert [confirmation.post for confirmation in entries.confirmations] == [Post(channel_id=BOARD, message_id=9001)]
    forwarding.rest.add_reaction.assert_awaited_once_with(BOARD, 9001, STAR)
    assert (
        f"Could not forward message {ORIGINAL} of guild {GUILD}, so it goes out as a copy: BadRequestError"
        in caplog.text
    )
    assert "Cannot forward" not in caplog.text


async def test_an_update_of_a_forward_edits_only_its_count_message(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_FORWARD, jump_link=JUMP_LINK_BUTTON)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with(FORWARD_POST)))

    await engine.stars.count_report_and_act(EVENT)

    ((board, edited, count_message),) = forwarding.edited_count_messages()
    assert (board, edited) == (BOARD, COUNT)
    assert count_message.line == f"{STAR} **3** | {FROM}"
    assert not count_message.components_v2
    assert count_message.buttons == [("Jump to message", LINK)]
    edit = forwarding.rest.edit_message.await_args_list[0]
    assert {name: edit.kwargs[name] for name in NO_PINGS} == NO_PINGS
    forwarding.rest.forward_message.assert_not_awaited()
    forwarding.rest.create_message.assert_not_awaited()


async def test_a_count_message_shows_the_emoji_of_its_tier_and_the_bot_reacts_with_the_plus_emoji(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD].tiers.extend(
        [Tier(threshold=3, emoji=Emoji(unicode="🔥"), color=0xE24B4A), Tier(threshold=4, emoji=Emoji(unicode="💥"))]
    )
    entries.answers.append(ReportStarsResponse(action=ACTION_CREATE, claim_token=77))
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with(FORWARD_POST)))

    await engine.stars.count_report_and_act(EVENT)
    forwarding.react(ORIGINAL, STAR, user(4, "person4"))
    await engine.stars.count_report_and_act(EVENT)

    ((_, sent),) = forwarding.sent_count_messages()
    ((_, _, edited),) = forwarding.edited_count_messages()
    assert sent.line == f"🔥 **3** | {FROM}: {LINK}"
    assert edited.line == f"💥 **4** | {FROM}: {LINK}"
    forwarding.rest.add_reaction.assert_awaited_once_with(BOARD, max(forwarding.messages), STAR)


async def test_a_count_message_that_is_gone_when_updated_counts_as_deleting_the_post(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    forwarding.add(bot_message(FORWARD))
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with(FORWARD_POST)))
    entries.mark_answers.append(
        MarkPostRemovedResponse(action=ACTION_NONE, leftover=Post(channel_id=BOARD, message_id=FORWARD))
    )
    forwarding.rest.edit_message.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message="Unknown Message", code=10008
    )

    await engine.stars.count_report_and_act(EVENT)

    assert entries.marks == [mark(ON_POST_DELETED_FREEZE, COUNT)]
    forwarding.rest.delete_message.assert_awaited_once_with(BOARD, FORWARD)


async def test_stars_on_the_forward_and_its_count_message_count_for_the_original(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with(FORWARD_POST))
    forwarding.add(bot_message(FORWARD))
    forwarding.add(bot_message(COUNT))
    forwarding.react(FORWARD, STAR, user(1, "person1"), user(7, "grace"), user(ME, "librestarboard", bot=True))
    forwarding.react(COUNT, STAR, user(7, "grace"), user(8, "heidi"))

    await engine.stars.count_report_and_act(EVENT)

    assert [(report.upvotes, report.downvotes) for report in entries.reports] == [(5, 0)]


@pytest.mark.parametrize(("deleted", "other"), [(FORWARD, COUNT), (COUNT, FORWARD)], ids=["forward", "count-message"])
@pytest.mark.parametrize("on_post_deleted", [ON_POST_DELETED_NOTHING, ON_POST_DELETED_TRASH])
async def test_deleting_either_message_of_a_forward_deletes_the_other(
    engine: Engine,
    forwarding: Discord,
    stars_hub: StarsHub,
    deleted: int,
    other: int,
    on_post_deleted: OnPostDeleted.ValueType,
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_FORWARD, on_post_deleted=on_post_deleted)
    forwarding.add(bot_message(other))
    entries.mark_answers.append(
        MarkPostRemovedResponse(action=ACTION_NONE, leftover=Post(channel_id=BOARD, message_id=other))
    )

    await engine.stars.run_step(PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=deleted))

    assert entries.marks == [mark(on_post_deleted, deleted)]
    forwarding.rest.delete_message.assert_awaited_once_with(BOARD, other)
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=other)]


async def test_a_deleted_forward_is_forwarded_again_on_a_repost(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_FORWARD, on_post_deleted=ON_POST_DELETED_REPOST)
    forwarding.add(bot_message(COUNT))
    entries.mark_answers.append(
        MarkPostRemovedResponse(action=ACTION_CREATE, claim_token=80, leftover=Post(channel_id=BOARD, message_id=COUNT))
    )
    entries.confirmed = ConfirmPostResponse(kept=True, upvotes=3)

    await engine.stars.run_step(PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=FORWARD))

    forwarding.rest.delete_message.assert_awaited_once_with(BOARD, COUNT)
    assert forwarded(forwarding) == [(BOARD, ORIGINAL)]
    assert [confirmation.post for confirmation in entries.confirmations] == [
        Post(channel_id=BOARD, message_id=9001, count_message_id=9000)
    ]


async def test_deleting_a_forward_post_deletes_both_its_messages(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    forwarding.add(bot_message(FORWARD))
    forwarding.add(bot_message(COUNT))
    entries.answers.append(ReportStarsResponse(action=ACTION_DELETE, old_post=FORWARD_POST))

    await engine.stars.count_report_and_act(EVENT)

    assert [int(call.args[1]) for call in forwarding.rest.delete_message.await_args_list] == [FORWARD, COUNT]
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=sent) for sent in (FORWARD, COUNT)]


async def test_an_edit_of_a_forwarded_original_changes_nothing(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(entry_with(FORWARD_POST))

    follow_up = await engine.stars.run_step(Edited(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL))

    assert follow_up is None
    assert entries.reports == []
    forwarding.rest.edit_message.assert_not_awaited()


async def test_a_copy_keeps_its_style_on_a_board_that_now_forwards(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with(COPIED_POST)))

    await engine.stars.count_report_and_act(EVENT)

    ((board, edited, post),) = forwarding.edited_posts()
    assert (board, edited) == (BOARD, COPY)
    assert post.count_line == f"{STAR} **3** | {LINK}"
    assert post.texts[0] == "**Alice**\nLook at this"
    forwarding.rest.forward_message.assert_not_awaited()


async def test_a_forward_keeps_its_style_on_a_board_that_now_copies(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_COPY)
    entries.answers.append(ReportStarsResponse(action=ACTION_UPDATE, entry=entry_with(FORWARD_POST)))

    await engine.stars.count_report_and_act(EVENT)

    ((board, edited, count_message),) = forwarding.edited_count_messages()
    assert (board, edited) == (BOARD, COUNT)
    assert count_message.line == f"{STAR} **3** | {FROM}: {LINK}"


async def test_a_moved_copy_goes_out_in_the_current_style(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    forwarding.add(bot_message(COPY, OLD_BOARD))
    entries.answers.append(
        ReportStarsResponse(action=ACTION_MOVE, claim_token=78, old_post=Post(channel_id=OLD_BOARD, message_id=COPY))
    )

    await engine.stars.count_report_and_act(EVENT)

    forwarding.rest.delete_message.assert_awaited_once_with(OLD_BOARD, COPY)
    assert forwarded(forwarding) == [(BOARD, ORIGINAL)]
    assert [confirmation.post for confirmation in entries.confirmations] == [
        Post(channel_id=BOARD, message_id=9001, count_message_id=9000)
    ]


async def test_a_moved_forward_whose_original_is_gone_goes_out_as_a_copy_without_sync_deletes(
    engine: Engine, forwarding: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    engine.configs[GUILD] = board_config(post_style=POST_STYLE_FORWARD, sync_deletes=False)
    forwarding.add(bot_message(FORWARD, OLD_BOARD))
    forwarding.add(bot_message(COUNT, OLD_BOARD))
    entries.answers.append(
        ReportStarsResponse(
            action=ACTION_MOVE,
            claim_token=78,
            old_post=Post(channel_id=OLD_BOARD, message_id=FORWARD, count_message_id=COUNT),
        )
    )
    fetch = forwarding.rest.fetch_message.side_effect

    async def fetch_until_reported(channel_id: int, message_id: int) -> hikari.Message:
        if message_id == ORIGINAL and entries.reports:
            forwarding.messages.pop(ORIGINAL, None)
        return await fetch(channel_id, message_id)

    forwarding.rest.fetch_message.side_effect = fetch_until_reported

    await engine.stars.count_report_and_act(EVENT)

    deleted = [(int(call.args[0]), int(call.args[1])) for call in forwarding.rest.delete_message.await_args_list]
    assert deleted == [(OLD_BOARD, FORWARD), (OLD_BOARD, COUNT), (BOARD, 9000)]
    ((board, post),) = forwarding.sent_posts()
    assert board == BOARD
    assert post.texts[0] == "**Alice**\nLook at this"
    assert [confirmation.post for confirmation in entries.confirmations] == [Post(channel_id=BOARD, message_id=9001)]

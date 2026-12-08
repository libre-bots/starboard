from __future__ import annotations

from typing import Any
from unittest.mock import create_autospec

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, BoardEmoji, Emoji, EmojiKind
from stars_bot import AUTHOR, BOARD, CHANNEL, ME, ORIGINAL, Discord, board_config, channel, message, user

from starboard.ext.stars.counting import Counts, could_reach_required, count_stars, is_board_emoji, stars_can_count

POST = 600
COUNT_MESSAGE = 601
STAR = "⭐"
BOB, CAROL, DAVE = user(1, "bob"), user(2, "carol"), user(3, "dave")
ALICE = user(AUTHOR, "alice")
HELPER_BOT = user(4, "helper", bot=True)
ME_USER = user(ME, "librestarboard", bot=True)


def plus(*unicode_or_ids: str | int) -> list[BoardEmoji]:
    return [board_emoji(emoji, EMOJI_KIND_UP) for emoji in unicode_or_ids]


def board_emoji(emoji: str | int, kind: EmojiKind.ValueType) -> BoardEmoji:
    found = Emoji(custom_id=emoji) if isinstance(emoji, int) else Emoji(unicode=emoji)
    return BoardEmoji(emoji=found, kind=kind)


async def counted(discord: Discord, with_post: bool = False, **settings: Any) -> Counts:
    config = board_config(**settings)
    original = await discord.rest.fetch_message(CHANNEL, ORIGINAL)
    posts = [await discord.rest.fetch_message(BOARD, POST)] if with_post else []
    return await count_stars(discord.rest, config, original, posts)


@pytest.fixture
def original(discord: Discord) -> Discord:
    discord.add(message())
    discord.add(message(POST, BOARD, ME_USER, ""))
    return discord


async def test_counts_each_person_who_reacted_with_a_plus_emoji(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB, CAROL)

    assert await counted(original) == Counts(upvotes=2, downvotes=0)


async def test_bots_never_count(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB, HELPER_BOT, ME_USER)

    assert await counted(original, self_stars=True) == Counts(upvotes=1, downvotes=0)


@pytest.mark.parametrize(("self_stars", "upvotes"), [(False, 1), (True, 2)])
async def test_the_author_counts_only_with_self_stars(original: Discord, self_stars: bool, upvotes: int) -> None:
    original.react(ORIGINAL, STAR, BOB, ALICE)
    original.react(POST, STAR, ALICE)

    assert await counted(original, with_post=True, self_stars=self_stars) == Counts(upvotes=upvotes, downvotes=0)


async def test_counts_the_people_on_the_original_and_its_post_once(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB, CAROL)
    original.react(POST, STAR, CAROL, DAVE, ME_USER)

    assert await counted(original, with_post=True) == Counts(upvotes=3, downvotes=0)


async def test_counts_the_people_on_a_forward_and_its_count_message_once(original: Discord) -> None:
    original.add(message(COUNT_MESSAGE, BOARD, ME_USER, ""))
    original.react(ORIGINAL, STAR, BOB)
    original.react(POST, STAR, BOB, CAROL, ME_USER)
    original.react(COUNT_MESSAGE, STAR, CAROL, DAVE)
    config = board_config()
    posts = [await original.rest.fetch_message(BOARD, message_id) for message_id in (POST, COUNT_MESSAGE)]

    found = await count_stars(original.rest, config, await original.rest.fetch_message(CHANNEL, ORIGINAL), posts)

    assert found == Counts(upvotes=3, downvotes=0)


async def test_super_reactions_count_like_normal_ones(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB)
    original.react(ORIGINAL, STAR, BOB, CAROL, kind=hikari.ReactionType.BURST)
    original.react(POST, STAR, DAVE, kind=hikari.ReactionType.BURST)

    assert await counted(original, with_post=True) == Counts(upvotes=3, downvotes=0)


async def test_reads_super_reactors_only_when_discord_reports_any(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB)

    await counted(original)

    kinds = [call.kwargs["reaction_type"] for call in original.rest.fetch_reactions_for_emoji.call_args_list]
    assert kinds == [hikari.ReactionType.NORMAL]


@pytest.mark.parametrize(("stored", "reacted"), [("\u2764\ufe0f", "\u2764"), ("\u2764", "\u2764\ufe0f")])
async def test_unicode_emojis_match_with_and_without_fe0f(original: Discord, stored: str, reacted: str) -> None:
    original.react(ORIGINAL, reacted, BOB)
    config = board_config()
    config.ClearField("emojis")
    config.emojis.extend(plus(stored))

    found = await count_stars(original.rest, config, await original.rest.fetch_message(CHANNEL, ORIGINAL), [])

    assert found == Counts(upvotes=1, downvotes=0)


async def test_counts_per_emoji_and_minus_emojis_against(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB, CAROL)
    original.react(ORIGINAL, 900, BOB)
    original.react(ORIGINAL, "👎", DAVE, BOB)
    original.react(ORIGINAL, "🎉", DAVE)
    config = board_config()
    config.ClearField("emojis")
    config.emojis.extend([*plus(STAR, 900), board_emoji("👎", EMOJI_KIND_DOWN)])

    found = await count_stars(original.rest, config, await original.rest.fetch_message(CHANNEL, ORIGINAL), [])

    assert found == Counts(upvotes=3, downvotes=2)
    assert found.count == 1


async def test_a_regional_letter_counts_as_a_board_emoji(original: Discord) -> None:
    original.react(ORIGINAL, "🇦", BOB, CAROL)
    original.react(ORIGINAL, "🇧", DAVE)
    config = board_config()
    del config.emojis[:]
    config.emojis.extend(plus("🇦"))
    message_read = await original.rest.fetch_message(CHANNEL, ORIGINAL)

    assert is_board_emoji(Emoji(unicode="🇦"), "🇦")
    assert not is_board_emoji(Emoji(unicode="🇦"), "🇧")
    assert await count_stars(original.rest, config, message_read, []) == Counts(upvotes=2, downvotes=0)


def test_a_custom_emoji_matches_only_by_its_id() -> None:
    party = hikari.CustomEmoji(id=hikari.Snowflake(900), name="party", is_animated=False)
    other = hikari.CustomEmoji(id=hikari.Snowflake(901), name="party", is_animated=False)

    assert is_board_emoji(Emoji(custom_id=900), party)
    assert not is_board_emoji(Emoji(custom_id=900), other)
    assert is_board_emoji(Emoji(custom_id=900), "party", 900)
    assert not is_board_emoji(Emoji(unicode=STAR), "party", 900)
    assert not is_board_emoji(Emoji(custom_id=900), STAR)


async def test_reaching_required_leaves_out_the_bots_own_reactions(original: Discord) -> None:
    original.react(ORIGINAL, STAR, BOB, ME_USER)
    original.react(ORIGINAL, STAR, CAROL, ME_USER, kind=hikari.ReactionType.BURST)
    config = board_config(required=3)

    assert not could_reach_required(config, await original.rest.fetch_message(CHANNEL, ORIGINAL))
    original.react(ORIGINAL, STAR, DAVE)
    assert could_reach_required(config, await original.rest.fetch_message(CHANNEL, ORIGINAL))


# Plus reactors, super reactors and minus reactors of a message without an entry.
REACTIONS: list[tuple[list[dict[str, Any]], ...]] = [
    ([BOB], [], []),
    ([BOB, ME_USER], [BOB], []),
    ([BOB, CAROL], [CAROL], [BOB]),
    ([ALICE, HELPER_BOT], [ME_USER], []),
    ([BOB, CAROL, ALICE], [DAVE], [DAVE, CAROL]),
]


@pytest.mark.parametrize(("normal", "burst", "minus"), REACTIONS)
@pytest.mark.parametrize("self_stars", [False, True])
async def test_the_shortcut_skips_only_messages_that_cannot_reach_required(
    original: Discord,
    normal: list[dict[str, Any]],
    burst: list[dict[str, Any]],
    minus: list[dict[str, Any]],
    self_stars: bool,
) -> None:
    original.react(ORIGINAL, STAR, *normal)
    original.react(ORIGINAL, STAR, *burst, kind=hikari.ReactionType.BURST)
    original.react(ORIGINAL, "👎", *minus)
    fetched = await original.rest.fetch_message(CHANNEL, ORIGINAL)
    for required in range(1, 6):
        config = board_config(required=required, self_stars=self_stars)
        config.emojis.append(board_emoji("👎", EMOJI_KIND_DOWN))

        exact = await count_stars(original.rest, config, fetched, [])

        assert could_reach_required(config, fetched) or exact.count < required


async def test_a_bots_message_counts_only_while_bot_messages_are_allowed(discord: Discord) -> None:
    discord.add(message(author=HELPER_BOT))
    bots_message = await discord.rest.fetch_message(CHANNEL, ORIGINAL)

    assert await stars_can_count(discord.bot, board_config().settings, bots_message)
    assert not await stars_can_count(discord.bot, board_config(filter_bots=True).settings, bots_message)


@pytest.mark.parametrize(("source", "board", "counts"), [(True, False, False), (True, True, True), (False, True, True)])
async def test_an_age_restricted_message_counts_only_for_an_age_restricted_board(
    discord: Discord, source: bool, board: bool, counts: bool
) -> None:
    discord.channels[CHANNEL] = channel(CHANNEL, nsfw=source)
    discord.channels[BOARD] = channel(BOARD, nsfw=board)
    discord.add(message())

    found = await stars_can_count(
        discord.bot, board_config().settings, await discord.rest.fetch_message(CHANNEL, ORIGINAL)
    )

    assert found is counts


async def test_a_thread_is_as_age_restricted_as_its_channel(discord: Discord) -> None:
    thread_id = 220
    thread = create_autospec(hikari.GuildPublicThread, instance=True)
    thread.parent_id = hikari.Snowflake(CHANNEL)
    discord.cache.get_thread.side_effect = {thread_id: thread}.get
    discord.channels[CHANNEL] = channel(CHANNEL, nsfw=True)
    discord.add(message(channel_id=thread_id))

    found = await stars_can_count(
        discord.bot, board_config().settings, await discord.rest.fetch_message(thread_id, ORIGINAL)
    )

    assert not found


async def test_a_channel_the_cache_lacks_is_fetched(discord: Discord) -> None:
    del discord.channels[CHANNEL]
    discord.rest.fetch_channel.return_value = channel(CHANNEL, nsfw=True)
    discord.add(message())

    found = await stars_can_count(
        discord.bot, board_config().settings, await discord.rest.fetch_message(CHANNEL, ORIGINAL)
    )

    assert not found
    discord.rest.fetch_channel.assert_awaited_once_with(CHANNEL)

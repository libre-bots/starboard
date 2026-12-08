from __future__ import annotations

from collections.abc import Sequence

import hikari
import msgspec
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, Config, Emoji, Settings

__all__ = ["Counts", "count_stars", "could_reach_required", "is_board_emoji", "stars_can_count"]


class Counts(msgspec.Struct, frozen=True):
    """The people who reacted for and against a message, after the counting rules."""

    upvotes: int
    downvotes: int

    @property
    def count(self) -> int:
        return self.upvotes - self.downvotes


async def count_stars(
    rest: hikari.api.RESTClient, config: Config, original: hikari.Message, posts: Sequence[hikari.Message]
) -> Counts:
    """Count, per board emoji, the people who reacted on the original or on the messages of its post, each once.

    Bots never count, the author only while self-stars are on. Super reactions count like normal ones.
    """
    author_id, self_stars = original.author.id, config.settings.self_stars
    reactors: list[set[hikari.Snowflake]] = [set() for _ in config.emojis]
    for message in (original, *posts):
        for reaction in message.reactions:
            index = next(
                (
                    index
                    for index, board_emoji in enumerate(config.emojis)
                    if is_board_emoji(board_emoji.emoji, reaction.emoji)
                ),
                None,
            )
            if index is None:
                continue
            details = reaction.count_details
            for kind, reacted in (
                (hikari.ReactionType.NORMAL, details.normal),
                (hikari.ReactionType.BURST, details.burst),
            ):
                if not reacted:
                    continue
                users = rest.fetch_reactions_for_emoji(
                    message.channel_id, message.id, reaction.emoji, reaction_type=kind
                )
                async for user in users:
                    if not user.is_bot and (self_stars or user.id != author_id):
                        reactors[index].add(user.id)

    upvotes = downvotes = 0
    for people, board_emoji in zip(reactors, config.emojis, strict=True):
        if board_emoji.kind == EMOJI_KIND_UP:
            upvotes += len(people)
        elif board_emoji.kind == EMOJI_KIND_DOWN:
            downvotes += len(people)
    return Counts(upvotes=upvotes, downvotes=downvotes)


def could_reach_required(config: Config, original: hikari.Message) -> bool:
    """Whether the plus reactions on the original, less the bot's own, add up to the required count.

    When this is false, every count `count_stars` can give for the original alone stays below `required`.
    """
    most = 0
    for reaction in original.reactions:
        if any(
            board_emoji.kind == EMOJI_KIND_UP and is_board_emoji(board_emoji.emoji, reaction.emoji)
            for board_emoji in config.emojis
        ):
            most += reaction.count - reaction.is_me - reaction.is_me_burst
    return most >= config.settings.required


async def stars_can_count(bot: hikari.GatewayBot, settings: Settings, original: hikari.Message) -> bool:
    """False for a message whose stars count as zero.

    That is a bot's message while bot messages are filtered, and a message from an age-restricted channel when the
    board channel is not age-restricted.
    """
    if settings.filter_bots and original.author.is_bot:
        return False
    return not await _is_age_restricted(bot, original.channel_id) or await _is_age_restricted(bot, settings.channel_id)


def is_board_emoji(stored: Emoji, emoji: hikari.Emoji | str | None, emoji_id: int | None = None) -> bool:
    """Whether a reaction's emoji is the board emoji `stored`.

    Takes the emoji of a reaction, or the name and the id a reaction event gives. Unicode emojis match with and
    without U+FE0F, which Discord's reaction names and the stored emojis do not always agree on.
    """
    if isinstance(emoji, hikari.CustomEmoji):
        emoji_id = emoji.id
    if stored.HasField("custom_id"):
        return emoji_id == stored.custom_id
    if emoji_id is not None or emoji is None:
        return False
    return str(emoji).replace("\ufe0f", "") == stored.unicode.replace("\ufe0f", "")


async def _is_age_restricted(bot: hikari.GatewayBot, channel_id: int) -> bool:
    channel = bot.cache.get_guild_channel(channel_id) or bot.cache.get_thread(channel_id)
    if channel is None:
        channel = await bot.rest.fetch_channel(channel_id)
    if isinstance(channel, hikari.GuildThreadChannel):
        return await _is_age_restricted(bot, channel.parent_id)
    return isinstance(channel, hikari.PermissibleGuildChannel) and channel.is_nsfw

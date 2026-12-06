from __future__ import annotations

import logging

import hikari
import lightbulb
from librebots.kit import HubError, call_hub
from librebots.starboard.v1.starboard_pb2 import Entry, GetEntryRequest
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

from starboard.config_cache import ConfigCache
from starboard.ext.stars.counting import is_board_emoji
from starboard.ext.stars.tasks import Edited, MessageTasks, OriginalDeleted, PostDeleted, StarsChanged

__all__ = ["ReactionEvent", "hand_deletion_to_its_message", "hand_edit_to_its_message", "hand_reaction_to_its_message"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10

type ReactionEvent = (
    hikari.GuildReactionAddEvent
    | hikari.GuildReactionDeleteEvent
    | hikari.GuildReactionDeleteEmojiEvent
    | hikari.GuildReactionDeleteAllEvent
)


async def hand_reaction_to_its_message(
    event: ReactionEvent,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigCache = lightbulb.di.INJECTED,
    entries: EntryServiceStub = lightbulb.di.INJECTED,
    tasks: MessageTasks = lightbulb.di.INJECTED,
) -> None:
    """Hand a reaction, or reactions cleared, that can change a message's stars to the task of that message.

    Only reactions with a board emoji in a guild with an enabled board count, and never those of bots; all reactions
    cleared count whatever their emojis. A reaction in the board channel belongs to the original of the post it was
    added to, which `GetEntry` finds.
    """
    config = configs.get(event.guild_id)
    if config is None or not config.settings.enabled or not config.settings.channel_id:
        return
    if not isinstance(event, hikari.GuildReactionDeleteAllEvent) and not any(
        is_board_emoji(board_emoji.emoji, event.emoji_name, event.emoji_id) for board_emoji in config.emojis
    ):
        return
    me = bot.get_me()
    if isinstance(event, hikari.GuildReactionAddEvent | hikari.GuildReactionDeleteEvent) and (
        (me is not None and event.user_id == me.id)
        or (isinstance(event, hikari.GuildReactionAddEvent) and event.member.is_bot)
    ):
        return
    if event.channel_id != config.settings.channel_id:
        tasks.hand_over(StarsChanged(guild_id=event.guild_id, channel_id=event.channel_id, message_id=event.message_id))
        return

    entry = await _find_entry(entries, event.guild_id, event.message_id, "a reaction on")
    if entry is not None:
        tasks.hand_over(StarsChanged(guild_id=event.guild_id, channel_id=entry.channel_id, message_id=entry.message_id))


async def hand_edit_to_its_message(
    event: hikari.GuildMessageUpdateEvent,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigCache = lightbulb.di.INJECTED,
    tasks: MessageTasks = lightbulb.di.INJECTED,
) -> None:
    """Hand an edit outside the board channel to the task of the edited message, when its guild syncs edits.

    Edits of the bot's own messages are dropped; whether the message has a post, the step asks the hub.
    """
    config = configs.get(event.guild_id)
    if config is None or not config.settings.enabled or not config.settings.channel_id:
        return
    if not config.settings.sync_edits or event.channel_id == config.settings.channel_id:
        return
    me, author = bot.get_me(), event.message.author
    if me is not None and author is not hikari.UNDEFINED and author.id == me.id:
        return
    tasks.hand_over(Edited(guild_id=event.guild_id, channel_id=event.channel_id, message_id=event.message_id))


async def hand_deletion_to_its_message(
    event: hikari.GuildMessageDeleteEvent | hikari.GuildBulkMessageDeleteEvent,
    configs: ConfigCache = lightbulb.di.INJECTED,
    entries: EntryServiceStub = lightbulb.di.INJECTED,
    tasks: MessageTasks = lightbulb.di.INJECTED,
) -> None:
    """Hand each deleted message to the task of its original, in a guild with a starboard config.

    Outside the board channel a deleted message is an original. In it, `GetEntry` finds the original of a deleted
    post; other messages there are dropped.
    """
    config = configs.get(event.guild_id)
    if config is None:
        return
    deleted = event.message_ids if isinstance(event, hikari.GuildBulkMessageDeleteEvent) else [event.message_id]
    for message_id in sorted(deleted):
        if event.channel_id != config.settings.channel_id:
            tasks.hand_over(
                OriginalDeleted(guild_id=event.guild_id, channel_id=event.channel_id, message_id=message_id)
            )
            continue
        entry = await _find_entry(entries, event.guild_id, message_id, "the deletion of")
        if entry is not None and message_id in (entry.post.message_id, entry.post.count_message_id):
            tasks.hand_over(
                PostDeleted(
                    guild_id=event.guild_id,
                    channel_id=entry.channel_id,
                    message_id=entry.message_id,
                    post_id=message_id,
                )
            )


async def _find_entry(entries: EntryServiceStub, guild_id: int, message_id: int, what: str) -> Entry | None:
    request = GetEntryRequest(guild_id=guild_id, message_id=message_id)
    try:
        found = await call_hub("GetEntry", entries.GetEntry(request, timeout=_HUB_TIMEOUT))
    except HubError as exc:
        _LOGGER.warning("Dropped %s message %s in the board channel of guild %s: %s", what, message_id, guild_id, exc)
        return None
    return found.entry if found.HasField("entry") else None

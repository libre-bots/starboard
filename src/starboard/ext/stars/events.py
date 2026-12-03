from __future__ import annotations

import logging

import hikari
import lightbulb
from librebots.kit import HubError, call_hub
from librebots.starboard.v1.starboard_pb2 import GetEntryRequest
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

from starboard.config_cache import ConfigCache
from starboard.ext.stars.counting import is_board_emoji
from starboard.ext.stars.tasks import MessageTasks, StarsChanged

__all__ = ["hand_reaction_to_its_message"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


async def hand_reaction_to_its_message(
    event: hikari.GuildReactionAddEvent | hikari.GuildReactionDeleteEvent,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigCache = lightbulb.di.INJECTED,
    entries: EntryServiceStub = lightbulb.di.INJECTED,
    tasks: MessageTasks = lightbulb.di.INJECTED,
) -> None:
    """Hand a reaction that can change a message's stars to the task of that message.

    Only reactions with a board emoji in a guild with an enabled board count, and never those of bots. A reaction in
    the board channel belongs to the original of the post it was added to, which `GetEntry` finds.
    """
    config = configs.get(event.guild_id)
    if config is None or not config.settings.enabled or not config.settings.channel_id:
        return
    if not any(is_board_emoji(board_emoji.emoji, event.emoji_name, event.emoji_id) for board_emoji in config.emojis):
        return
    me = bot.get_me()
    if (me is not None and event.user_id == me.id) or (
        isinstance(event, hikari.GuildReactionAddEvent) and event.member.is_bot
    ):
        return
    if event.channel_id != config.settings.channel_id:
        tasks.hand_over(StarsChanged(guild_id=event.guild_id, channel_id=event.channel_id, message_id=event.message_id))
        return

    request = GetEntryRequest(guild_id=event.guild_id, message_id=event.message_id)
    try:
        found = await call_hub("GetEntry", entries.GetEntry(request, timeout=_HUB_TIMEOUT))
    except HubError as exc:
        _LOGGER.warning(
            "Dropped a reaction on message %s in the board channel of guild %s: %s",
            event.message_id,
            event.guild_id,
            exc,
        )
        return
    if found.HasField("entry"):
        tasks.hand_over(
            StarsChanged(guild_id=event.guild_id, channel_id=found.entry.channel_id, message_id=found.entry.message_id)
        )

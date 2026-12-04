from __future__ import annotations

import logging

import hikari
from librebots.kit import call_hub
from librebots.starboard.v1.starboard_pb2 import ConfirmPostDeletedRequest
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

__all__ = ["delete_post_message"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


async def delete_post_message(
    bot: hikari.GatewayBot, entries: EntryServiceStub, guild_id: int, channel_id: int, message_id: int
) -> None:
    """Delete one message of a post on Discord if the bot wrote it, and confirm that with `ConfirmPostDeleted`.

    A message that is gone, or in a channel Discord no longer knows, is confirmed as deleted; so is one the bot did
    not write, which stays. One Discord refuses to read or delete is not confirmed, and the hub hands it out again an
    hour later. Nothing happens in a guild the bot is not in. Raises `HubError` when the confirmation fails.
    """
    me = bot.get_me()
    if me is None or bot.cache.get_guild(guild_id) is None:
        _LOGGER.info("Left post message %s of guild %s alone, because the bot is not in it", message_id, guild_id)
        return
    try:
        message = await bot.rest.fetch_message(channel_id, message_id)
        if message.author.id == me.id:
            await bot.rest.delete_message(channel_id, message_id)
            _LOGGER.info("Deleted post message %s in channel %s of guild %s", message_id, channel_id, guild_id)
        else:
            _LOGGER.warning(
                "Left message %s in channel %s of guild %s alone, because the bot did not write it",
                message_id,
                channel_id,
                guild_id,
            )
    except hikari.NotFoundError:
        _LOGGER.info("Post message %s in channel %s of guild %s was already gone", message_id, channel_id, guild_id)
    except hikari.HTTPError as exc:
        _LOGGER.warning(
            "Discord refused to delete post message %s in channel %s of guild %s: %s",
            message_id,
            channel_id,
            guild_id,
            exc,
        )
        return
    request = ConfirmPostDeletedRequest(guild_id=guild_id, message_id=message_id)
    await call_hub("ConfirmPostDeleted", entries.ConfirmPostDeleted(request, timeout=_HUB_TIMEOUT))

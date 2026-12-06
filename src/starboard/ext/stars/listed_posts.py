from __future__ import annotations

import logging

import hikari
import lightbulb
from librebots.hub.v1.shards_pb2 import ShardSet
from librebots.kit import HubError, call_hub
from librebots.starboard.v1.starboard_pb2 import TakePostsToDeleteRequest
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

from starboard.ext.stars.deleting import delete_post_message

__all__ = ["FULL_TAKE", "delete_listed_posts"]

FULL_TAKE = 100

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


async def delete_listed_posts(
    bot: hikari.GatewayBot = lightbulb.di.INJECTED, entries: EntryServiceStub = lightbulb.di.INJECTED
) -> None:
    """Delete the posts the hub lists for deletion in the guilds of this process's shards, each as `delete_post_message`
    does, and take again at once while a take returns `FULL_TAKE`, the most the hub hands out at once.

    Stops at the first hub failure; what was taken and not confirmed comes back an hour later.
    """
    if not bot.shards:
        return
    shards = ShardSet(shard_ids=sorted(bot.shards), shard_count=bot.shard_count)
    try:
        while True:
            request = TakePostsToDeleteRequest(shards=shards)
            taken = await call_hub("TakePostsToDelete", entries.TakePostsToDelete(request, timeout=_HUB_TIMEOUT))
            if taken.posts:
                _LOGGER.info("Deleting %d post messages the hub listed", len(taken.posts))
            for post in taken.posts:
                await delete_post_message(bot, entries, post.guild_id, post.channel_id, post.message_id)
            if len(taken.posts) < FULL_TAKE:
                return
    except HubError as exc:
        _LOGGER.warning("Stopped deleting the listed posts until the next round: %s", exc)

from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection

import grpc.aio
from librebots.hub.v1.shards_pb2 import ShardSet
from librebots.starboard.v1.starboard_pb2 import Config, WatchConfigRequest
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

__all__ = ["ConfigCache"]

_LOGGER = logging.getLogger(__name__)


class ConfigCache:
    """The starboard config of every guild on this process's shards, as the hub's `WatchConfig` sends it.

    `start` follows the watch until `close`. Until the first snapshot has arrived no guild has a config. When the
    stream ends or fails, the cache reconnects after `retry_after` seconds and replaces everything with the new
    snapshot.
    """

    def __init__(self, configs: ConfigServiceStub, *, retry_after: float = 5) -> None:
        self._configs = configs
        self._retry_after = retry_after
        self._by_guild: dict[int, Config] = {}
        self._watch: asyncio.Task[None] | None = None

    def get(self, guild_id: int) -> Config | None:
        """The guild's config, or `None` while it has none."""
        return self._by_guild.get(guild_id)

    def start(self, shard_ids: Collection[int], shard_count: int) -> None:
        """Follow the hub's watch for these shards until `close`."""
        if self._watch is not None:
            raise RuntimeError("the config cache already follows the watch")
        shards = ShardSet(shard_ids=sorted(shard_ids), shard_count=shard_count)
        self._watch = asyncio.create_task(self._follow_watch(shards), name="starboard config watch")

    async def close(self) -> None:
        """Stop following the watch."""
        if self._watch is None:
            return
        self._watch.cancel()
        await asyncio.wait({self._watch})
        self._watch = None

    async def _follow_watch(self, shards: ShardSet) -> None:
        while True:
            snapshot: dict[int, Config] = {}
            live = False
            try:
                async for message in self._configs.WatchConfig(WatchConfigRequest(shards=shards)):
                    configs = self._by_guild if live else snapshot
                    if message.snapshot_done:
                        self._by_guild = snapshot
                        live = True
                        _LOGGER.info("Following the starboard config of %d guilds", len(snapshot))
                    elif message.HasField("config"):
                        configs[message.config.settings.guild_id] = message.config
                    else:
                        configs.pop(message.removed_guild_id, None)
                _LOGGER.warning("The hub ended the config watch; reconnecting in %g seconds", self._retry_after)
            except grpc.aio.AioRpcError as exc:
                _LOGGER.warning(
                    "The config watch failed with %s: %s; reconnecting in %g seconds",
                    exc.code().name,
                    exc.details(),
                    self._retry_after,
                )
            except Exception:
                _LOGGER.exception("The config watch failed unexpectedly; reconnecting in %g seconds", self._retry_after)
            await asyncio.sleep(self._retry_after)

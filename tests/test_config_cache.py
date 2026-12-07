from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable
from unittest.mock import patch

import grpc
import pytest
from hub_fakes import FakeConfigService, WatchItem, serving
from librebots.hub.v1.shards_pb2 import ShardSet
from librebots.starboard.v1.starboard_pb2 import Config, Settings, WatchConfigRequest, WatchConfigResponse
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

from starboard.config_cache import ConfigCache


def config_of(guild_id: int, required: int = 3) -> WatchConfigResponse:
    return WatchConfigResponse(config=Config(settings=Settings(guild_id=guild_id, enabled=True, required=required)))


SNAPSHOT_DONE = WatchConfigResponse(snapshot_done=True)


async def until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0.01)


async def next_stream(fake: FakeConfigService) -> asyncio.Queue[WatchItem]:
    async with asyncio.timeout(2):
        return await fake.streams.get()


@pytest.fixture
async def watched() -> AsyncGenerator[tuple[ConfigCache, FakeConfigService]]:
    fake = FakeConfigService()
    async with serving(fake) as hub:
        cache = ConfigCache(ConfigServiceStub(hub.channel), retry_after=0)
        cache.start([2, 0], 4)
        yield cache, fake
        await cache.close()


async def test_watches_the_shards_of_the_process(watched: tuple[ConfigCache, FakeConfigService]) -> None:
    _, fake = watched
    await next_stream(fake)

    assert [request.shards for request in fake.watched] == [ShardSet(shard_ids=[0, 2], shard_count=4)]


async def test_fills_the_cache_from_the_snapshot(watched: tuple[ConfigCache, FakeConfigService]) -> None:
    cache, fake = watched
    stream = await next_stream(fake)
    await stream.put(config_of(1))
    await stream.put(config_of(2))
    await stream.put(config_of(3))

    await stream.put(SNAPSHOT_DONE)
    await until(lambda: cache.get(3) is not None)

    assert [cache.get(guild) is not None for guild in (1, 2, 3, 4)] == [True, True, True, False]


async def test_follows_changes_and_removals(watched: tuple[ConfigCache, FakeConfigService]) -> None:
    cache, fake = watched
    stream = await next_stream(fake)
    for item in (config_of(1), config_of(2), SNAPSHOT_DONE):
        await stream.put(item)
    await until(lambda: cache.get(2) is not None)

    await stream.put(config_of(1, required=7))
    await stream.put(WatchConfigResponse(removed_guild_id=2))
    await until(lambda: cache.get(2) is None)

    changed = cache.get(1)
    assert changed is not None
    assert changed.settings.required == 7


async def test_replaces_everything_after_the_watch_broke(watched: tuple[ConfigCache, FakeConfigService]) -> None:
    cache, fake = watched
    first = await next_stream(fake)
    for item in (config_of(1), config_of(2), SNAPSHOT_DONE):
        await first.put(item)
    await until(lambda: cache.get(2) is not None)

    await first.put(grpc.StatusCode.UNAVAILABLE)
    second = await next_stream(fake)
    await second.put(config_of(2))
    await second.put(config_of(3))
    await second.put(SNAPSHOT_DONE)
    await until(lambda: cache.get(3) is not None)

    assert [cache.get(guild) is not None for guild in (1, 2, 3)] == [False, True, True]


async def test_reconnects_when_the_hub_ends_the_watch(watched: tuple[ConfigCache, FakeConfigService]) -> None:
    _, fake = watched
    first = await next_stream(fake)

    await first.put(None)
    await next_stream(fake)

    assert len(fake.watched) == 2


async def test_an_unexpected_failure_is_logged_and_the_watch_reconnects(caplog: pytest.LogCaptureFixture) -> None:
    fake = FakeConfigService()
    async with serving(fake) as hub:
        stub = ConfigServiceStub(hub.channel)
        failures = [RuntimeError("something unexpected")]
        watch = stub.WatchConfig

        def fail_once(request: WatchConfigRequest) -> object:
            if failures:
                raise failures.pop()
            return watch(request)

        cache = ConfigCache(stub, retry_after=0)
        with patch.object(stub, "WatchConfig", side_effect=fail_once), caplog.at_level(logging.ERROR):
            cache.start([0], 1)
            await next_stream(fake)
        await cache.close()

    (record,) = [record for record in caplog.records if record.name == "starboard.config_cache"]
    assert record.getMessage() == "The config watch failed unexpectedly; reconnecting in 0 seconds"
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "something unexpected"

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import create_autospec

import hikari
import lightbulb
import lightbulb.tasks
import pytest
from librebots.hub.v1.shards_pb2 import ShardSet
from librebots.starboard.v1.starboard_pb2 import ConfirmPostDeletedRequest, PostToDelete, TakePostsToDeleteRequest
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub, EntryServiceStub
from stars_bot import BOARD, GUILD, ME, Clock, Discord, Engine, StarsHub, message, user

from starboard.config_cache import ConfigCache
from starboard.ext.stars.listed_posts import FULL_TAKE, delete_listed_posts
from starboard.ext.stars.tasks import MessageTasks

TAKE = TakePostsToDeleteRequest(shards=ShardSet(shard_ids=[0], shard_count=1))


def listed(discord: Discord, *message_ids: int) -> list[PostToDelete]:
    for message_id in message_ids:
        discord.add(message(message_id, BOARD, user(ME, "librestarboard", bot=True), ""))
    return [PostToDelete(guild_id=GUILD, channel_id=BOARD, message_id=message_id) for message_id in message_ids]


async def test_deletes_and_confirms_each_post_the_hub_lists(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.listed.append(listed(discord, 600, 601))

    await delete_listed_posts(discord.bot, engine.entries)

    assert entries.takes == [TAKE]
    assert [call.args for call in discord.rest.delete_message.await_args_list] == [(BOARD, 600), (BOARD, 601)]
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=id) for id in (600, 601)]


async def test_takes_again_at_once_while_a_take_is_full(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.listed.append(listed(discord, *range(1000, 1000 + FULL_TAKE)))
    entries.listed.append(listed(discord, 2000))

    await delete_listed_posts(discord.bot, engine.entries)

    assert entries.takes == [TAKE, TAKE]
    assert len(entries.deleted) == FULL_TAKE + 1


async def test_a_take_with_nothing_listed_ends_the_round(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub

    await delete_listed_posts(discord.bot, engine.entries)

    assert entries.takes == [TAKE]
    discord.rest.delete_message.assert_not_awaited()


async def test_takes_only_for_the_shards_of_the_process(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    shard = create_autospec(hikari.api.GatewayShard, instance=True)
    discord.bot.shards = {3: shard, 1: shard}
    discord.bot.shard_count = 4

    await delete_listed_posts(discord.bot, engine.entries)

    assert entries.takes == [TakePostsToDeleteRequest(shards=ShardSet(shard_ids=[1, 3], shard_count=4))]


async def test_takes_nothing_before_the_shards_run(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    discord.bot.shards = {}

    await delete_listed_posts(discord.bot, engine.entries)

    assert entries.takes == []


async def test_a_hub_failure_ends_the_round(
    engine: Engine, discord: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.listed.append(listed(discord, 600, 601))
    entries.deletions_fail = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.listed_posts"):
        await delete_listed_posts(discord.bot, engine.entries)

    assert "Stopped deleting the listed posts until the next round: ConfirmPostDeleted failed" in caplog.text
    discord.rest.delete_message.assert_awaited_once_with(BOARD, 600)


async def test_the_extension_deletes_every_minute_and_survives_an_unexpected_error(
    engine: Engine, discord: Discord, stars_hub: StarsHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    entries, _, _ = stars_hub
    clock = Clock()
    # The task loop waits with asyncio.sleep; only its own waits go to the clock.
    monkeypatch.setattr(
        lightbulb.tasks,
        "asyncio",
        SimpleNamespace(sleep=clock.sleep, create_task=asyncio.create_task, CancelledError=asyncio.CancelledError),
    )
    entries.listed.append(listed(discord, 600))
    entries.listed.append(listed(discord, 601))
    fetch = discord.rest.fetch_message.side_effect
    failures = [RuntimeError("something unexpected")]

    async def fail_once(channel_id: int, message_id: int) -> hikari.Message:
        if failures:
            raise failures.pop()
        return await fetch(channel_id, message_id)

    discord.rest.fetch_message.side_effect = fail_once
    app: hikari.GatewayBot = discord.bot
    client = lightbulb.client_from_app(app, sync_commands=False)
    registry = client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
    registry.register_value(ConfigCache, engine.config_cache)
    registry.register_value(ConfigServiceStub, create_autospec(ConfigServiceStub, instance=True))
    registry.register_value(EntryServiceStub, engine.entries)
    registry.register_value(MessageTasks, create_autospec(MessageTasks, instance=True))
    await client.load_extensions("starboard.ext.stars")
    await client.start()

    assert await clock.wake() == [60]
    assert await clock.wake() == [60]
    async with asyncio.timeout(2), clock.asleep:
        await clock.asleep.wait_for(lambda: len(clock.sleepers) == 1)

    assert entries.takes == [TAKE, TAKE]
    assert entries.deleted == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=601)]
    await client.stop()

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from unittest.mock import create_autospec

import grpc
import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import FakeConfigService, serving
from librebots.starboard.v1.starboard_pb2 import Config, Settings, UpdateSettingsRequest
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from stars_bot import BOARD, CHANNEL, GUILD, board_config

from starboard.config_cache import ConfigCache
from starboard.ext.stars.board_channel import switch_off_a_deleted_board

SWITCH_OFF = UpdateSettingsRequest(
    settings=Settings(guild_id=GUILD, enabled=False, channel_id=0),
    update_mask=FieldMask(paths=["enabled", "channel_id"]),
)


class Board:
    def __init__(self, service: FakeConfigService, stub: ConfigServiceStub) -> None:
        self.service, self.stub = service, stub
        self.configs: dict[int, Config] = {GUILD: board_config()}
        self.cache = create_autospec(ConfigCache, instance=True)
        self.cache.get.side_effect = self.configs.get

    async def delete_channel(self, channel_id: int) -> None:
        channel = create_autospec(hikari.GuildTextChannel, instance=True)
        channel.id = hikari.Snowflake(channel_id)
        channel.guild_id = hikari.Snowflake(GUILD)
        event = hikari.GuildChannelDeleteEvent(
            shard=create_autospec(hikari.api.GatewayShard, instance=True), channel=channel
        )
        await switch_off_a_deleted_board(event, self.cache, self.stub)


@pytest.fixture
async def board() -> AsyncGenerator[Board]:
    service = FakeConfigService()
    async with serving(service) as hub:
        yield Board(service, ConfigServiceStub(hub.channel))


async def test_a_deleted_board_channel_switches_the_board_off_and_clears_it(
    board: Board, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="starboard.ext.stars.board_channel"):
        await board.delete_channel(BOARD)

    assert board.service.updates == [SWITCH_OFF]
    assert (
        f"Switched off and cleared the board of guild {GUILD}, because its channel {BOARD} was deleted" in caplog.text
    )


async def test_another_deleted_channel_leaves_the_board_alone(board: Board) -> None:
    await board.delete_channel(CHANNEL)

    assert board.service.updates == []


async def test_a_board_that_is_off_loses_its_deleted_channel_too(board: Board) -> None:
    board.configs[GUILD] = board_config(enabled=False)

    await board.delete_channel(BOARD)

    assert board.service.updates == [SWITCH_OFF]


async def test_a_board_without_a_channel_stays_as_it_is(board: Board) -> None:
    board.configs[GUILD] = board_config(channel_id=0)

    await board.delete_channel(BOARD)

    assert board.service.updates == []


async def test_a_guild_without_a_config_is_left_alone(board: Board) -> None:
    del board.configs[GUILD]

    await board.delete_channel(BOARD)

    assert board.service.updates == []


async def test_a_hub_failure_is_logged(board: Board, caplog: pytest.LogCaptureFixture) -> None:
    board.service.unavailable = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.board_channel"):
        await board.delete_channel(BOARD)

    assert board.service.updates == [SWITCH_OFF]
    assert (
        f"Could not switch off and clear the board of guild {GUILD} after its channel {BOARD} was deleted"
        in caplog.text
    )
    assert grpc.StatusCode.UNAVAILABLE.name in caplog.text

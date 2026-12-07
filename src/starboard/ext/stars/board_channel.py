from __future__ import annotations

import logging

import hikari
import lightbulb
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.kit import HubError, call_hub
from librebots.starboard.v1.starboard_pb2 import Settings, UpdateSettingsRequest
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

from starboard.config_cache import ConfigCache

__all__ = ["switch_off_a_deleted_board"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


async def switch_off_a_deleted_board(
    event: hikari.GuildChannelDeleteEvent,
    configs: ConfigCache = lightbulb.di.INJECTED,
    config_service: ConfigServiceStub = lightbulb.di.INJECTED,
) -> None:
    """Switch the board off and clear its channel with `UpdateSettings` when the channel is deleted."""
    config = configs.get(event.guild_id)
    if config is None or config.settings.channel_id != event.channel_id:
        return
    request = UpdateSettingsRequest(
        settings=Settings(guild_id=event.guild_id, enabled=False, channel_id=0),
        update_mask=FieldMask(paths=["enabled", "channel_id"]),
    )
    try:
        await call_hub("UpdateSettings", config_service.UpdateSettings(request, timeout=_HUB_TIMEOUT))
    except HubError as exc:
        _LOGGER.warning(
            "Could not switch off and clear the board of guild %s after its channel %s was deleted: %s",
            event.guild_id,
            event.channel_id,
            exc,
        )
        return
    _LOGGER.info(
        "Switched off and cleared the board of guild %s, because its channel %s was deleted",
        event.guild_id,
        event.channel_id,
    )

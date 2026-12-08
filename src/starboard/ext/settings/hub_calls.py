from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence

import hikari
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.kit import GuildLanguages, GuildReporter, HubRequestError, call_hub
from librebots.starboard.v1.starboard_pb2 import (
    BoardEmoji,
    Config,
    GetConfigRequest,
    SetEmojisRequest,
    SetTiersRequest,
    Settings,
    Tier,
    UpdateSettingsRequest,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

__all__ = ["get_config", "set_emojis", "set_language", "set_tiers", "update_settings"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


async def get_config(
    configs: ConfigServiceStub, reporter: GuildReporter, bot: hikari.GatewayBot, guild_id: int
) -> Config:
    request = GetConfigRequest(guild_id=guild_id)
    response = await _call_reporting_an_unknown_guild(
        reporter, bot, guild_id, "GetConfig", lambda: configs.GetConfig(request, timeout=_HUB_TIMEOUT)
    )
    return response.config


async def update_settings(
    configs: ConfigServiceStub,
    reporter: GuildReporter,
    bot: hikari.GatewayBot,
    settings: Settings,
    paths: Sequence[str],
) -> Config:
    request = UpdateSettingsRequest(settings=settings, update_mask=FieldMask(paths=paths))
    response = await _call_reporting_an_unknown_guild(
        reporter,
        bot,
        settings.guild_id,
        "UpdateSettings",
        lambda: configs.UpdateSettings(request, timeout=_HUB_TIMEOUT),
    )
    return response.config


async def set_emojis(
    configs: ConfigServiceStub,
    reporter: GuildReporter,
    bot: hikari.GatewayBot,
    guild_id: int,
    emojis: Sequence[BoardEmoji],
) -> Config:
    request = SetEmojisRequest(guild_id=guild_id, emojis=emojis)
    response = await _call_reporting_an_unknown_guild(
        reporter, bot, guild_id, "SetEmojis", lambda: configs.SetEmojis(request, timeout=_HUB_TIMEOUT)
    )
    return response.config


async def set_tiers(
    configs: ConfigServiceStub,
    reporter: GuildReporter,
    bot: hikari.GatewayBot,
    guild_id: int,
    tiers: Sequence[Tier],
) -> Config:
    request = SetTiersRequest(guild_id=guild_id, tiers=tiers)
    response = await _call_reporting_an_unknown_guild(
        reporter, bot, guild_id, "SetTiers", lambda: configs.SetTiers(request, timeout=_HUB_TIMEOUT)
    )
    return response.config


async def set_language(
    languages: GuildLanguages, reporter: GuildReporter, bot: hikari.GatewayBot, guild_id: int, locale: str
) -> None:
    await _call_reporting_an_unknown_guild(
        reporter, bot, guild_id, "UpdateGuildSettings", lambda: languages.set_locale(guild_id, locale)
    )


async def _call_reporting_an_unknown_guild[T](
    reporter: GuildReporter, bot: hikari.GatewayBot, guild_id: int, method: str, call: Callable[[], Awaitable[T]]
) -> T:
    try:
        return await call_hub(method, call())
    except HubRequestError as exc:
        # A guild the bot joined while the hub was down stays unknown to the hub until the next sync.
        guild = bot.cache.get_guild(guild_id)
        if exc.reason != "REASON_GUILD_NOT_REGISTERED" or guild is None:
            raise
        _LOGGER.info("Reporting guild %s to the hub again, because the hub did not know it", guild_id)
        await reporter.joined(guild_id, preferred_locale=str(guild.preferred_locale), member_count=guild.member_count)
        return await call_hub(method, call())

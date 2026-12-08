from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

import aiohttp
import hikari

__all__ = ["UPLOAD_LIMITS", "upload_attachments"]

# What Discord takes from a bot per file in a guild, by the guild's boost tier.
UPLOAD_LIMITS: dict[hikari.GuildPremiumTier | int, int] = {
    hikari.GuildPremiumTier.NONE: 10 * 1024**2,
    hikari.GuildPremiumTier.TIER_1: 10 * 1024**2,
    hikari.GuildPremiumTier.TIER_2: 50 * 1024**2,
    hikari.GuildPremiumTier.TIER_3: 100 * 1024**2,
}

_LOGGER = logging.getLogger(__name__)
_DOWNLOAD_TIMEOUT = 60


async def upload_attachments(
    bot: hikari.GatewayBot,
    guild_id: int,
    original: hikari.Message,
    attachments: Sequence[hikari.Attachment],
    post: hikari.Message | None,
    download: Callable[[hikari.Attachment], Awaitable[bytes]],
) -> tuple[dict[hikari.Snowflake, hikari.Resourceish], list[hikari.Attachment]]:
    """The files a copy of `original` sends for `attachments`, by attachment id, and the attachments of `post` it keeps.

    A file the existing `post` already holds under the same name and size is kept and not downloaded again. Any other
    is downloaded with `download` when it fits the guild's upload limit, which grows with its boost tier; one that does
    not fit, whose download fails, or whose name an earlier one has, is left out and the post links it as before.
    """
    guild = bot.cache.get_guild(guild_id)
    tier = hikari.GuildPremiumTier.NONE if guild is None else guild.premium_tier
    limit = UPLOAD_LIMITS.get(tier, UPLOAD_LIMITS[hikari.GuildPremiumTier.NONE])
    held = {(attachment.filename, attachment.size): attachment for attachment in post.attachments} if post else {}
    uploads: dict[hikari.Snowflake, hikari.Resourceish] = {}
    kept: list[hikari.Attachment] = []
    # Components name an uploaded file by its name alone.
    names: set[str] = set()
    for attachment in attachments:
        if attachment.filename in names:
            continue
        names.add(attachment.filename)
        if (found := held.pop((attachment.filename, attachment.size), None)) is not None:
            kept.append(found)
            uploads[attachment.id] = hikari.URL(f"attachment://{found.filename}")
            continue
        if attachment.size > limit:
            continue
        try:
            async with asyncio.timeout(_DOWNLOAD_TIMEOUT):
                data = await download(attachment)
        except (hikari.HTTPError, aiohttp.ClientError, TimeoutError) as exc:
            _LOGGER.warning(
                "Could not download attachment %s of message %s in guild %s, so the post links it: %s",
                attachment.id,
                original.id,
                guild_id,
                type(exc).__name__,
            )
            continue
        uploads[attachment.id] = hikari.Bytes(data, attachment.filename)
    return uploads, kept

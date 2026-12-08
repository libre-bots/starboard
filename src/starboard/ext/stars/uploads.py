from __future__ import annotations

import asyncio
import logging
import re
import urllib.parse
from collections.abc import Awaitable, Callable, Sequence

import aiohttp
import hikari

__all__ = ["REQUEST_BUDGET", "UPLOAD_LIMITS", "upload_attachments"]

# What Discord takes from a bot per file in a guild, by the guild's boost tier.
UPLOAD_LIMITS: dict[hikari.GuildPremiumTier | int, int] = {
    hikari.GuildPremiumTier.NONE: 20 * 1024**2,
    hikari.GuildPremiumTier.TIER_1: 20 * 1024**2,
    hikari.GuildPremiumTier.TIER_2: 50 * 1024**2,
    hikari.GuildPremiumTier.TIER_3: 100 * 1024**2,
}
# Discord takes at most 25 MiB per request; the rest leaves room for the form and the JSON around the files.
REQUEST_BUDGET = 24 * 1024**2

_LOGGER = logging.getLogger(__name__)
_DOWNLOAD_TIMEOUT = 60
_UPLOADED = re.compile(r"https://(?:cdn|media)\.discord(?:app)?\.(?:com|net)/attachments/(\d+)/(\d+)/([^/?#]+)")
_SOURCE = re.compile(r"(?:SPOILER_)?(\d+)-")


async def upload_attachments(
    bot: hikari.GatewayBot,
    guild_id: int,
    original: hikari.Message,
    attachments: Sequence[hikari.Attachment],
    post: hikari.Message | None,
    download: Callable[[hikari.Attachment], Awaitable[bytes]],
) -> tuple[dict[hikari.Snowflake, hikari.Resourceish], list[hikari.Attachment]]:
    """The files a copy of `original` sends for `attachments`, by attachment id, and the files of `post` it keeps.

    Each uploaded file is named `<attachment id>-<name>`, behind `SPOILER_` for a spoiler, so a later update knows which
    attachment it stands for. A file the existing `post` holds for an attachment, in its attachments or only in its
    components, is kept and not downloaded again. Any other attachment is downloaded with `download` when it fits the
    guild's upload limit, which grows with its boost tier, and what is left of `REQUEST_BUDGET` for the message; one
    that does not fit or whose download fails is left out, and the post links it as before.
    """
    guild = bot.cache.get_guild(guild_id)
    tier = hikari.GuildPremiumTier.NONE if guild is None else guild.premium_tier
    limit = UPLOAD_LIMITS.get(tier, UPLOAD_LIMITS[hikari.GuildPremiumTier.NONE])
    saved: dict[int, hikari.Attachment] = {}
    if post is not None:
        # Discord lists a file in the attachments only while no component shows it.
        urls = [attachment.url for attachment in post.attachments]
        for top in post.components:
            for child in top.components if isinstance(top, hikari.ContainerComponent) else (top,):
                if isinstance(child, hikari.MediaGalleryComponent):
                    urls.extend(item.media.url for item in child.items)
                elif isinstance(child, hikari.FileComponent):
                    urls.append(child.file.url)
        for url in urls:
            found = _UPLOADED.match(url)
            if found is None or int(found[1]) != post.channel_id:
                continue
            filename = urllib.parse.unquote(found[3])
            if (source := _SOURCE.match(filename)) is not None:
                saved[int(source[1])] = hikari.Attachment(
                    id=hikari.Snowflake(found[2]),
                    url=url,
                    filename=filename,
                    title=None,
                    description=None,
                    media_type=None,
                    size=0,
                    proxy_url=url,
                    height=None,
                    width=None,
                    is_ephemeral=False,
                    duration=None,
                    waveform=None,
                )
    uploads: dict[hikari.Snowflake, hikari.Resourceish] = {}
    kept: list[hikari.Attachment] = []
    sent = 0
    for attachment in attachments:
        if (found_file := saved.pop(attachment.id, None)) is not None:
            kept.append(found_file)
            uploads[attachment.id] = hikari.URL(f"attachment://{found_file.filename}")
            continue
        if attachment.size > limit or sent + attachment.size > REQUEST_BUDGET:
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
        sent += attachment.size
        spoiler = "SPOILER_" if attachment.filename.startswith("SPOILER_") else ""
        filename = f"{spoiler}{attachment.id}-{attachment.filename.removeprefix('SPOILER_')}"
        uploads[attachment.id] = hikari.Bytes(data, filename)
    return uploads, kept

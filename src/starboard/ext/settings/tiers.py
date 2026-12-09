from __future__ import annotations

import asyncio
import re
from collections import defaultdict

import hikari
import lightbulb
import risa
from librebots.kit import ApplicationEmojis, Catalog, GuildReporter
from librebots.starboard.v1.starboard_pb2 import Emoji, Tier
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import parse_emojis
from starboard.ext.settings.group import settings
from starboard.ext.settings.hub_calls import get_config, set_tiers
from starboard.ext.settings.pages import Page, refusal
from starboard.ext.settings.panel import HIGHEST_THRESHOLD, TIERS_LIMIT, Panel

__all__ = ["change_tier"]

_COLOR = re.compile(r"#?(?P<hex>[0-9a-fA-F]{6})")
_CUSTOM_EMOJI = re.compile(r"<a?:\w+:(?P<custom_id>\d+)>")
# SetTiers replaces every tier, and every interaction of a guild reaches the process of its shard.
_GUILD_WRITES: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


@settings.register
class _Tiers(
    lightbulb.SlashCommand,
    name="starboard-cmd-tiers.name",
    description="starboard-cmd-tiers.description",
    localize=True,
):
    @lightbulb.invoke
    async def show_tiers(self, ctx: lightbulb.Context, views: risa.Client = lightbulb.di.INJECTED) -> None:
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/settings tiers runs in servers only")
        # Two hub calls and a member fetch can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        panel = Panel(page=Page.TIERS, guild_id=guild_id, locale=str(ctx.interaction.locale))
        await ctx.respond(**await views.build(panel), ephemeral=True)


async def change_tier(
    opened: Tier,
    typed_threshold: str,
    typed_emoji: str,
    typed_color: str,
    guild_id: hikari.Snowflake,
    bot: hikari.GatewayBot,
    configs: ConfigServiceStub,
    reporter: GuildReporter,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> ui.Container | None:
    """Write the tier a modal opened with as typed, or add it when `opened` has no threshold; an empty number removes
    it.

    The other tiers stay as the hub holds them, and so does a value of this tier typed as it opened. Returns the
    refusal to show when the tier does not fit, and writes nothing then.
    """
    removing = bool(opened.threshold) and not typed_threshold
    threshold = 0
    emoji: Emoji | None = None
    color: int | None = None
    if not removing:
        if not typed_threshold.isdecimal():
            return refusal(catalog, icons, locale, "starboard-counting-not-a-number", value=typed_threshold)
        threshold = int(typed_threshold)
        kept_threshold = bool(opened.threshold) and threshold == opened.threshold
        if not kept_threshold and not 1 <= threshold <= HIGHEST_THRESHOLD:
            return refusal(
                catalog,
                icons,
                locale,
                "starboard-post-limits-range",
                limit=catalog.text(locale, "starboard-tier-modal.threshold"),
                lowest="1",
                highest=str(HIGHEST_THRESHOLD),
                value=typed_threshold,
            )
        kept = _CUSTOM_EMOJI.fullmatch(typed_emoji)
        if kept and opened.emoji.HasField("custom_id") and opened.emoji.custom_id == int(kept["custom_id"]):
            # A custom emoji the server deleted since stays as it is while the colour or the number changes.
            emojis: list[Emoji] | str = [opened.emoji]
        else:
            emojis = await parse_emojis(typed_emoji, guild_id, bot.rest)
        if isinstance(emojis, str):
            return refusal(catalog, icons, locale, "starboard-tier-not-an-emoji", piece=emojis)
        if len(emojis) > 1:
            return refusal(catalog, icons, locale, "starboard-tier-emojis", count=len(emojis))
        emoji = emojis[0] if emojis else None
        if typed_color:
            found = _COLOR.fullmatch(typed_color)
            if found is None:
                return refusal(catalog, icons, locale, "starboard-tier-color", value=typed_color)
            color = int(found["hex"], 16)

    async with _GUILD_WRITES[guild_id]:
        stored = sorted((await get_config(configs, reporter, bot, guild_id)).tiers, key=lambda tier: tier.threshold)
        current = next((tier for tier in stored if opened.threshold and tier.threshold == opened.threshold), None)
        tiers = [tier for tier in stored if tier is not current]
        if not removing:
            if current is not None and emoji == (opened.emoji if opened.HasField("emoji") else None):
                emoji = current.emoji if current.HasField("emoji") else None
            if current is not None and color == (opened.color if opened.HasField("color") else None):
                color = current.color if current.HasField("color") else None
            if emoji is None and color is None:
                return refusal(catalog, icons, locale, "starboard-tier-empty")
            if any(tier.threshold == threshold for tier in tiers):
                return refusal(catalog, icons, locale, "starboard-tier-twice", threshold=threshold)
            if len(tiers) >= TIERS_LIMIT:
                return refusal(catalog, icons, locale, "starboard-tier-limit")
            tiers.append(Tier(threshold=threshold, emoji=emoji, color=color))
            tiers.sort(key=lambda tier: tier.threshold)
        if tiers != stored:
            await set_tiers(configs, reporter, bot, guild_id, tiers)
    return None

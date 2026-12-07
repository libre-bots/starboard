from __future__ import annotations

import asyncio
from collections import defaultdict

import hikari
import lightbulb
import risa
from librebots.kit import ApplicationEmojis, Catalog, GuildReporter
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, BoardEmoji, Emoji
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import TYPED_EMOJIS_LIMIT, parse_emojis
from starboard.ext.settings.group import settings
from starboard.ext.settings.hub_calls import get_config, set_emojis
from starboard.ext.settings.pages import Page, emoji_markup, refusal
from starboard.ext.settings.panel import Panel

__all__ = ["change_emojis"]

_EMOJI_LIMIT = 10
# SetEmojis replaces both lists, and every interaction of a guild reaches the process of its shard.
_GUILD_WRITES: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


@settings.register
class _Emojis(
    lightbulb.SlashCommand,
    name="starboard-cmd-emojis.name",
    description="starboard-cmd-emojis.description",
    localize=True,
):
    plus = lightbulb.string(
        "starboard-cmd-emojis-plus.name",
        "starboard-cmd-emojis-plus.description",
        localize=True,
        default=None,
        max_length=TYPED_EMOJIS_LIMIT,
    )
    minus = lightbulb.string(
        "starboard-cmd-emojis-minus.name",
        "starboard-cmd-emojis-minus.description",
        localize=True,
        default=None,
        max_length=TYPED_EMOJIS_LIMIT,
    )

    @lightbulb.invoke
    async def show_or_change_emojis(
        self,
        ctx: lightbulb.Context,
        bot: hikari.GatewayBot = lightbulb.di.INJECTED,
        configs: ConfigServiceStub = lightbulb.di.INJECTED,
        reporter: GuildReporter = lightbulb.di.INJECTED,
        catalog: Catalog = lightbulb.di.INJECTED,
        icons: ApplicationEmojis = lightbulb.di.INJECTED,
        views: risa.Client = lightbulb.di.INJECTED,
    ) -> None:
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/settings emojis runs in servers only")
        # Hub calls and custom emoji lookups can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        locale = ctx.interaction.locale

        if self.plus is not None or self.minus is not None:
            refused = await change_emojis(
                self.plus, self.minus, guild_id, bot, configs, reporter, catalog, icons, locale
            )
            if refused is not None:
                await ctx.respond(**ui.render(refused), ephemeral=True)
                return

        panel = Panel(page=Page.EMOJIS, guild_id=guild_id, locale=str(locale))
        await ctx.respond(**await views.build(panel), ephemeral=True)


async def change_emojis(
    typed_plus: str | None,
    typed_minus: str | None,
    guild_id: hikari.Snowflake,
    bot: hikari.GatewayBot,
    configs: ConfigServiceStub,
    reporter: GuildReporter,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> ui.Container | None:
    """Write the typed plus and minus lists, `-` for none, keeping a list left out as stored.

    Returns the refusal to show when the lists do not fit, and writes nothing then.
    """
    plus: list[Emoji] | str | None = None
    if typed_plus is not None:
        plus = [] if typed_plus.strip() == "-" else await parse_emojis(typed_plus, guild_id, bot.rest)
    minus: list[Emoji] | str | None = None
    if typed_minus is not None:
        minus = [] if typed_minus.strip() == "-" else await parse_emojis(typed_minus, guild_id, bot.rest)
    if isinstance(plus, str) or isinstance(minus, str):
        piece = next(typed for typed in (plus, minus) if isinstance(typed, str))
        return refusal(catalog, icons, locale, "starboard-emojis-not-an-emoji", piece=piece)

    async with _GUILD_WRITES[guild_id]:
        if plus is None or minus is None:
            stored = (await get_config(configs, reporter, bot, guild_id)).emojis
            if plus is None:
                plus = [board_emoji.emoji for board_emoji in stored if board_emoji.kind == EMOJI_KIND_UP]
            if minus is None:
                minus = [board_emoji.emoji for board_emoji in stored if board_emoji.kind == EMOJI_KIND_DOWN]
        together = [*plus, *minus]
        twice = next((emoji for index, emoji in enumerate(together) if emoji in together[:index]), None)
        if not plus:
            return refusal(catalog, icons, locale, "starboard-emojis-plus-empty")
        if twice is not None:
            return refusal(catalog, icons, locale, "starboard-emojis-twice", emoji=emoji_markup(twice, {}))
        if len(together) > _EMOJI_LIMIT:
            return refusal(catalog, icons, locale, "starboard-emojis-too-many", count=len(together))
        emojis = [
            *(BoardEmoji(emoji=emoji, kind=EMOJI_KIND_UP) for emoji in plus),
            *(BoardEmoji(emoji=emoji, kind=EMOJI_KIND_DOWN) for emoji in minus),
        ]
        await set_emojis(configs, reporter, bot, guild_id, emojis)
    return None

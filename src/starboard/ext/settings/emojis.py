from __future__ import annotations

import asyncio
from collections import defaultdict

import hikari
import lightbulb
from librebots.kit import BotInfo, Catalog, GuildReporter
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, BoardEmoji, Config, Emoji
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import parse_emojis
from starboard.ext.settings.group import settings
from starboard.ext.settings.hub_calls import get_config, set_emojis
from starboard.ext.settings.pages import emoji_markup, emojis_page, refusal

__all__: list[str] = []

_EMOJI_LIMIT = 10
# Fits ten animated custom emojis with 32-character names, spaced.
_TYPED_LIMIT = 600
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
        max_length=_TYPED_LIMIT,
    )
    minus = lightbulb.string(
        "starboard-cmd-emojis-minus.name",
        "starboard-cmd-emojis-minus.description",
        localize=True,
        default=None,
        max_length=_TYPED_LIMIT,
    )

    @lightbulb.invoke
    async def show_or_change_emojis(
        self,
        ctx: lightbulb.Context,
        bot: hikari.GatewayBot = lightbulb.di.INJECTED,
        configs: ConfigServiceStub = lightbulb.di.INJECTED,
        reporter: GuildReporter = lightbulb.di.INJECTED,
        catalog: Catalog = lightbulb.di.INJECTED,
        info: BotInfo = lightbulb.di.INJECTED,
    ) -> None:
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/settings emojis runs in servers only")
        # Hub calls and custom emoji lookups can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        locale = ctx.interaction.locale

        if self.plus is None and self.minus is None:
            config = await get_config(configs, reporter, bot, guild_id)
            await ctx.respond(**ui.render(emojis_page(config, catalog, locale, info.accent_color)), ephemeral=True)
            return

        plus: list[Emoji] | str | None = None
        if self.plus is not None:
            plus = [] if self.plus.strip() == "-" else await parse_emojis(self.plus, guild_id, bot.rest)
        minus: list[Emoji] | str | None = None
        if self.minus is not None:
            minus = [] if self.minus.strip() == "-" else await parse_emojis(self.minus, guild_id, bot.rest)
        if isinstance(plus, str) or isinstance(minus, str):
            piece = next(typed for typed in (plus, minus) if isinstance(typed, str))
            text = catalog.text(locale, "starboard-emojis-not-an-emoji", piece=piece)
            layout = refusal(catalog, locale, "starboard-emojis-not-an-emoji", text)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return

        answer: Config | ui.Container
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
                text = catalog.text(locale, "starboard-emojis-plus-empty")
                answer = refusal(catalog, locale, "starboard-emojis-plus-empty", text)
            elif twice is not None:
                text = catalog.text(locale, "starboard-emojis-twice", emoji=emoji_markup(twice))
                answer = refusal(catalog, locale, "starboard-emojis-twice", text)
            elif len(together) > _EMOJI_LIMIT:
                text = catalog.text(locale, "starboard-emojis-too-many", count=len(together))
                answer = refusal(catalog, locale, "starboard-emojis-too-many", text)
            else:
                emojis = [
                    *(BoardEmoji(emoji=emoji, kind=EMOJI_KIND_UP) for emoji in plus),
                    *(BoardEmoji(emoji=emoji, kind=EMOJI_KIND_DOWN) for emoji in minus),
                ]
                answer = await set_emojis(configs, reporter, bot, guild_id, emojis)

        if isinstance(answer, Config):
            answer = emojis_page(answer, catalog, locale, info.accent_color)
        await ctx.respond(**ui.render(answer), ephemeral=True)

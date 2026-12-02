from __future__ import annotations

import lightbulb
import risa

from starboard.ext.settings.group import settings
from starboard.ext.settings.panel import Panel

__all__: list[str] = []


@settings.register
class _Overview(
    lightbulb.SlashCommand,
    name="starboard-cmd-overview.name",
    description="starboard-cmd-overview.description",
    localize=True,
):
    @lightbulb.invoke
    async def show_overview(self, ctx: lightbulb.Context, views: risa.Client = lightbulb.di.INJECTED) -> None:
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/settings overview runs in servers only")
        # Two hub calls and a member fetch can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        panel = Panel(guild_id=guild_id, locale=str(ctx.interaction.locale))
        await ctx.respond(**await views.build(panel), ephemeral=True)

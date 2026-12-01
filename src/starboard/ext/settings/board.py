from __future__ import annotations

import hikari
import lightbulb
from librebots.kit import BotInfo, Catalog, GuildReporter
from librebots.starboard.v1.starboard_pb2 import Settings
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import BOARD_PERMISSIONS, missing_board_permissions
from starboard.ext.settings.group import settings
from starboard.ext.settings.hub_calls import get_config, update_settings
from starboard.ext.settings.pages import board_page, refusal

__all__: list[str] = []


@settings.register
class _Board(
    lightbulb.SlashCommand,
    name="starboard-cmd-board.name",
    description="starboard-cmd-board.description",
    localize=True,
):
    channel = lightbulb.channel(
        "starboard-cmd-board-channel.name",
        "starboard-cmd-board-channel.description",
        localize=True,
        default=None,
        channel_types=[hikari.ChannelType.GUILD_TEXT, hikari.ChannelType.GUILD_NEWS],
    )
    active = lightbulb.boolean(
        "starboard-cmd-board-active.name", "starboard-cmd-board-active.description", localize=True, default=None
    )

    @lightbulb.invoke
    async def show_or_change_board(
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
            raise RuntimeError("/settings board runs in servers only")
        # The hub calls and a member fetch can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        locale = ctx.interaction.locale

        changed = Settings(guild_id=guild_id)
        paths: list[str] = []
        if self.channel is not None:
            changed.channel_id = self.channel.id
            paths.append("channel_id")
        if self.active is not None:
            changed.enabled = self.active
            paths.append("enabled")

        if not paths:
            config = await get_config(configs, reporter, bot, guild_id)
        else:
            if self.channel is not None or self.active:
                channel_id = changed.channel_id
                if self.channel is None:
                    channel_id = (await get_config(configs, reporter, bot, guild_id)).settings.channel_id
                if not channel_id:
                    text = catalog.text(locale, "starboard-board-no-channel")
                    layout = refusal(catalog, locale, "starboard-board-no-channel", text)
                    await ctx.respond(**ui.render(layout), ephemeral=True)
                    return
                missing = await missing_board_permissions(bot, guild_id, hikari.Snowflake(channel_id))
                if missing:
                    names = ", ".join(catalog.text(locale, BOARD_PERMISSIONS[permission]) for permission in missing)
                    text = catalog.text(
                        locale, "starboard-board-permissions", channel=f"<#{channel_id}>", permissions=names
                    )
                    layout = refusal(catalog, locale, "starboard-board-permissions", text)
                    await ctx.respond(**ui.render(layout), ephemeral=True)
                    return
            config = await update_settings(configs, reporter, bot, changed, paths)

        stored = config.settings.channel_id
        missing = await missing_board_permissions(bot, guild_id, hikari.Snowflake(stored)) if stored else []
        layout = board_page(config, missing, catalog, locale, info.accent_color)
        await ctx.respond(**ui.render(layout), ephemeral=True)

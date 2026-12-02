from __future__ import annotations

import hikari
import lightbulb
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.kit import BotInfo, Catalog, GuildReporter
from librebots.starboard.v1.starboard_pb2 import Settings
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.group import settings
from starboard.ext.settings.hub_calls import get_config, update_settings
from starboard.ext.settings.pages import counting_page, refusal

__all__: list[str] = []


@settings.register
class _Counting(
    lightbulb.SlashCommand,
    name="starboard-cmd-counting.name",
    description="starboard-cmd-counting.description",
    localize=True,
):
    required = lightbulb.integer(
        "starboard-cmd-counting-required.name",
        "starboard-cmd-counting-required.description",
        localize=True,
        default=None,
        min_value=1,
        max_value=1000,
    )
    remove_at = lightbulb.integer(
        "starboard-cmd-counting-remove-at.name",
        "starboard-cmd-counting-remove-at.description",
        localize=True,
        default=None,
        min_value=0,
        max_value=999,
    )
    own_reactions = lightbulb.boolean(
        "starboard-cmd-counting-own-reactions.name",
        "starboard-cmd-counting-own-reactions.description",
        localize=True,
        default=None,
    )
    bot_messages = lightbulb.boolean(
        "starboard-cmd-counting-bot-messages.name",
        "starboard-cmd-counting-bot-messages.description",
        localize=True,
        default=None,
    )

    @lightbulb.invoke
    async def show_or_change_counting(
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
            raise RuntimeError("/settings counting runs in servers only")
        # Two hub calls can take longer than the three seconds Discord waits for an answer.
        await ctx.defer(ephemeral=True)
        locale = ctx.interaction.locale

        changed = Settings(guild_id=guild_id)
        paths: list[str] = []
        if self.required is not None:
            changed.required = self.required
            paths.append("required")
        if self.remove_at is not None:
            changed.remove_at = self.remove_at
            paths.append("remove_at")
        if self.own_reactions is not None:
            changed.self_stars = self.own_reactions
            paths.append("self_stars")
        if self.bot_messages is not None:
            changed.filter_bots = not self.bot_messages
            paths.append("filter_bots")

        if not paths:
            config = await get_config(configs, reporter, bot, guild_id)
        else:
            if self.required is not None or self.remove_at is not None:
                effective = (await get_config(configs, reporter, bot, guild_id)).settings
                FieldMask(paths=paths).MergeMessage(changed, effective)
                if effective.HasField("remove_at") and effective.remove_at >= effective.required:
                    text = catalog.text(
                        locale,
                        "starboard-counting-remove-at",
                        remove_at=effective.remove_at,
                        required=effective.required,
                    )
                    layout = refusal(catalog, locale, "starboard-counting-remove-at", text)
                    await ctx.respond(**ui.render(layout), ephemeral=True)
                    return
            config = await update_settings(configs, reporter, bot, changed, paths)

        await ctx.respond(**ui.render(counting_page(config, catalog, locale, info.accent_color)), ephemeral=True)

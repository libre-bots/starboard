"""Adds `/settings` for members who may manage the server: `overview`, `board`, `counting`, `emojis`, `behaviour`,
`post`, `tiers`, `language` and `reset`, and the settings panel that all of them but `language` and `reset` answer
with.

Needs `hikari.GatewayBot`, `ConfigServiceStub`, `GuildLanguages`, `GuildReporter`, `CommandMentions`, `BotInfo`, the
bot's `ApplicationEmojis`, a risa client and a `Catalog` with kit's and the bot's texts in lightbulb's dependency
injection.
"""

from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from librebots.kit import ApplicationEmojis, Catalog
from risa import ui

# Importing a command module adds its subcommand to the group.
from starboard.ext.settings import behaviour as behaviour
from starboard.ext.settings import board as board
from starboard.ext.settings import counting as counting
from starboard.ext.settings import emojis as emojis
from starboard.ext.settings import overview as overview
from starboard.ext.settings import post as post
from starboard.ext.settings import tiers as tiers
from starboard.ext.settings.group import settings
from starboard.ext.settings.pages import explain_refused_setting
from starboard.ext.settings.panel import Panel
from starboard.ext.settings.panel_modals import (
    change_counting_after_the_modal,
    change_emojis_after_the_modal,
    change_limits_after_the_modal,
    change_tier_after_the_modal,
)
from starboard.ext.settings.reset import ResetQuestion, reset_after_the_typed_name

__all__ = ["loader"]

_LOGGER = logging.getLogger(__name__)

loader = lightbulb.Loader()
loader.command(settings)
loader.listener(hikari.ModalInteractionCreateEvent)(reset_after_the_typed_name)
loader.listener(hikari.ModalInteractionCreateEvent)(change_counting_after_the_modal)
loader.listener(hikari.ModalInteractionCreateEvent)(change_emojis_after_the_modal)
loader.listener(hikari.ModalInteractionCreateEvent)(change_limits_after_the_modal)
loader.listener(hikari.ModalInteractionCreateEvent)(change_tier_after_the_modal)


# Resolving risa's client while the extension loads would freeze the registry before the bot is done with it.
@loader.listener(hikari.StartedEvent)
async def _route_settings_clicks(_: hikari.StartedEvent, views: risa.Client = lightbulb.di.INJECTED) -> None:
    views.add_view(ResetQuestion)
    views.add_view(Panel)
    views.error_handler(_answer_refused_click)


@loader.error_handler
async def _answer_refused_setting(
    exc: lightbulb.exceptions.ExecutionPipelineFailedException,
    catalog: Catalog = lightbulb.di.INJECTED,
    icons: ApplicationEmojis = lightbulb.di.INJECTED,
) -> bool:
    if exc.context.command_data.qualified_name.partition(" ")[0] != settings.name:
        return False
    layout = explain_refused_setting(exc.causes, catalog, icons, exc.context.interaction.locale)
    if layout is None:
        return False
    _LOGGER.info("The hub refused a setting of guild %s", exc.context.guild_id)
    await exc.context.respond(**ui.render(layout), ephemeral=True)
    return True


async def _answer_refused_click(
    pipeline: risa.ExecutionPipeline,
    ctx: risa.ComponentContext,
    catalog: Catalog = risa.INJECTED,
    icons: ApplicationEmojis = risa.INJECTED,
) -> bool:
    errors = (failure.error for failure in pipeline.failures)
    layout = explain_refused_setting(errors, catalog, icons, ctx.interaction.locale)
    if layout is None:
        return False
    _LOGGER.info("The hub refused a setting of guild %s from the panel", ctx.guild_id)
    await ctx.respond(**ui.render(layout), ephemeral=True)
    return True

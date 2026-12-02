"""Adds `/settings` with `board`, `counting`, `emojis`, `language` and `reset` for members who may manage the server.

Needs `hikari.GatewayBot`, `ConfigServiceStub`, `GuildLanguages`, `GuildReporter`, `CommandMentions`, `BotInfo`, a
risa client and a `Catalog` with kit's and the bot's texts in lightbulb's dependency injection.
"""

from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from librebots.kit import Catalog, HubRequestError
from risa import ui

# Importing a command module adds its subcommand to the group.
from starboard.ext.settings import board as board
from starboard.ext.settings import counting as counting
from starboard.ext.settings import emojis as emojis
from starboard.ext.settings.group import settings
from starboard.ext.settings.pages import refusal
from starboard.ext.settings.reset import ResetQuestion, reset_after_the_typed_name

__all__ = ["loader"]

_LOGGER = logging.getLogger(__name__)
# Hub reasons a server can fix by choosing something else, with the text that says what.
_REFUSED_SETTINGS = {
    "REASON_INVALID_EMOJI": "starboard-error-emoji",
    "REASON_INVALID_THRESHOLD": "starboard-error-threshold",
    "REASON_INVALID_SETTING": "starboard-error-setting",
    "REASON_LIMIT_REACHED": "starboard-error-limit",
}

loader = lightbulb.Loader()
loader.command(settings)
loader.listener(hikari.ModalInteractionCreateEvent)(reset_after_the_typed_name)


# Resolving risa's client while the extension loads would freeze the registry before the bot is done with it.
@loader.listener(hikari.StartedEvent)
async def _route_reset_clicks(_: hikari.StartedEvent, views: risa.Client = lightbulb.di.INJECTED) -> None:
    views.add_view(ResetQuestion)


@loader.error_handler
async def _answer_refused_setting(
    exc: lightbulb.exceptions.ExecutionPipelineFailedException, catalog: Catalog = lightbulb.di.INJECTED
) -> bool:
    if exc.context.command_data.qualified_name.partition(" ")[0] != settings.name:
        return False
    key = next(
        (
            _REFUSED_SETTINGS[cause.reason]
            for cause in exc.causes
            if isinstance(cause, HubRequestError) and cause.reason in _REFUSED_SETTINGS
        ),
        None,
    )
    if key is None:
        return False
    locale = exc.context.interaction.locale
    _LOGGER.info("The hub refused a setting of guild %s: %s", exc.context.guild_id, key)
    await exc.context.respond(**ui.render(refusal(catalog, locale, key, catalog.text(locale, key))), ephemeral=True)
    return True

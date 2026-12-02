from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from librebots.kit import Catalog, GuildReporter, HubRequestError, HubUnavailableError
from librebots.starboard.v1.starboard_pb2 import Settings
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.emojis import change_emojis
from starboard.ext.settings.hub_calls import update_settings
from starboard.ext.settings.pages import explain_refused_setting, refusal
from starboard.ext.settings.panel import COUNTING_MODAL, EMOJIS_MODAL, MINUS, PLUS, REMOVE_AT, REQUIRED, Page, Panel

__all__ = ["change_counting_after_the_modal", "change_emojis_after_the_modal"]

_LOGGER = logging.getLogger(__name__)


async def change_counting_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id != COUNTING_MODAL:
        return
    guild_id = interaction.guild_id
    if guild_id is None:
        raise RuntimeError("the settings panel runs in servers only")
    locale = interaction.locale
    typed = {field.custom_id: field.value.strip() for row in interaction.components for field in row.components}
    required, remove_at = typed.get(REQUIRED, ""), typed.get(REMOVE_AT, "")
    # The panel stays on screen while the hub writes, and Discord drops an answer that comes after three seconds.
    await interaction.create_initial_response(hikari.ResponseType.DEFERRED_MESSAGE_UPDATE)

    refused: ui.Container | None = None
    unreadable = next((value for value in (required, remove_at) if value and not value.isdecimal()), None)
    if unreadable is not None:
        text = catalog.text(locale, "starboard-counting-not-a-number", value=unreadable)
        refused = refusal(catalog, locale, "starboard-counting-not-a-number", text)
    elif not required or not 1 <= int(required) <= 1000:
        text = catalog.text(locale, "starboard-error-threshold")
        refused = refusal(catalog, locale, "starboard-error-threshold", text)
    elif remove_at and int(remove_at) >= int(required):
        text = catalog.text(locale, "starboard-counting-remove-at", remove_at=int(remove_at), required=int(required))
        refused = refusal(catalog, locale, "starboard-counting-remove-at", text)
    else:
        # An empty field in the mask clears the stored value, so the hub's default, one below required, applies.
        changed = Settings(guild_id=guild_id, required=int(required), remove_at=int(remove_at) if remove_at else None)
        try:
            await update_settings(configs, reporter, bot, changed, ["required", "remove_at"])
        except HubUnavailableError:
            refused = refusal(catalog, locale, "kit-error-hub", catalog.text(locale, "kit-error-hub"))
        except HubRequestError as exc:
            refused = explain_refused_setting([exc], catalog, locale)
            if refused is None:
                raise
            _LOGGER.info("The hub refused the counting of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.COUNTING, guild_id=guild_id, locale=str(locale))
    await interaction.edit_initial_response(**await views.build(panel))


async def change_emojis_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id != EMOJIS_MODAL:
        return
    guild_id = interaction.guild_id
    if guild_id is None:
        raise RuntimeError("the settings panel runs in servers only")
    locale = interaction.locale
    typed = {field.custom_id: field.value for row in interaction.components for field in row.components}
    # Custom emoji lookups and the hub can take longer than the three seconds Discord waits for an answer.
    await interaction.create_initial_response(hikari.ResponseType.DEFERRED_MESSAGE_UPDATE)

    try:
        refused = await change_emojis(
            typed.get(PLUS, ""), typed.get(MINUS, ""), guild_id, bot, configs, reporter, catalog, locale
        )
    except HubUnavailableError:
        refused = refusal(catalog, locale, "kit-error-hub", catalog.text(locale, "kit-error-hub"))
    except HubRequestError as exc:
        refused = explain_refused_setting([exc], catalog, locale)
        if refused is None:
            raise
        _LOGGER.info("The hub refused the emojis of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.EMOJIS, guild_id=guild_id, locale=str(locale))
    await interaction.edit_initial_response(**await views.build(panel))

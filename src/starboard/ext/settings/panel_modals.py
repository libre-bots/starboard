from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from librebots.kit import ApplicationEmojis, Catalog, GuildReporter, HubRequestError, HubUnavailableError
from librebots.starboard.v1.starboard_pb2 import Emoji, Settings, Tier
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.emojis import change_emojis
from starboard.ext.settings.hub_calls import update_settings
from starboard.ext.settings.pages import POST_LIMITS, Page, explain_refused_setting, refusal
from starboard.ext.settings.panel import (
    COLOR,
    COUNTING_MODAL,
    EMOJI,
    EMOJIS_MODAL,
    LIMITS_MODAL,
    MINUS,
    PLUS,
    REMOVE_AT,
    REQUIRED,
    THRESHOLD,
    TIER_MODAL,
    Panel,
)
from starboard.ext.settings.tiers import change_tier

__all__ = [
    "change_counting_after_the_modal",
    "change_emojis_after_the_modal",
    "change_limits_after_the_modal",
    "change_tier_after_the_modal",
]

_LOGGER = logging.getLogger(__name__)
_REFUSED_TIERS = {
    "REASON_INVALID_THRESHOLD": "starboard-tier-twice",
    "REASON_LIMIT_REACHED": "starboard-tier-limit",
}


async def change_counting_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
    icons: ApplicationEmojis = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id.partition(":")[0] != COUNTING_MODAL:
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
        refused = refusal(catalog, icons, locale, "starboard-counting-not-a-number", value=unreadable)
    elif not required or not 1 <= int(required) <= 1000:
        refused = refusal(catalog, icons, locale, "starboard-error-threshold")
    elif remove_at and int(remove_at) >= int(required):
        refused = refusal(
            catalog, icons, locale, "starboard-counting-remove-at", remove_at=int(remove_at), required=int(required)
        )
    else:
        # An empty field in the mask clears the stored value, so the hub's default, one below required, applies.
        changed = Settings(guild_id=guild_id, required=int(required), remove_at=int(remove_at) if remove_at else None)
        try:
            await update_settings(configs, reporter, bot, changed, ["required", "remove_at"])
        except HubUnavailableError:
            refused = refusal(catalog, icons, locale, "kit-error-hub", hint=None)
        except HubRequestError as exc:
            refused = explain_refused_setting([exc], catalog, icons, locale)
            if refused is None:
                raise
            _LOGGER.info("The hub refused the counting of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.COUNTING, guild_id=guild_id, locale=str(locale))
    await _show_the_page_again(interaction, views, panel, catalog, icons, locale)


async def change_emojis_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
    icons: ApplicationEmojis = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id.partition(":")[0] != EMOJIS_MODAL:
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
            typed.get(PLUS, ""), typed.get(MINUS, ""), guild_id, bot, configs, reporter, catalog, icons, locale
        )
    except HubUnavailableError:
        refused = refusal(catalog, icons, locale, "kit-error-hub", hint=None)
    except HubRequestError as exc:
        refused = explain_refused_setting([exc], catalog, icons, locale)
        if refused is None:
            raise
        _LOGGER.info("The hub refused the emojis of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.EMOJIS, guild_id=guild_id, locale=str(locale))
    await _show_the_page_again(interaction, views, panel, catalog, icons, locale)


async def change_limits_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
    icons: ApplicationEmojis = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id.partition(":")[0] != LIMITS_MODAL:
        return
    guild_id = interaction.guild_id
    if guild_id is None:
        raise RuntimeError("the settings panel runs in servers only")
    locale = interaction.locale
    typed = {field.custom_id: field.value.strip() for row in interaction.components for field in row.components}
    opened = dict(zip(POST_LIMITS, interaction.custom_id.split(":")[1:], strict=False))
    # The panel stays on screen while the hub writes, and Discord drops an answer that comes after three seconds.
    await interaction.create_initial_response(hikari.ResponseType.DEFERRED_MESSAGE_UPDATE)

    refused: ui.Container | None = None
    numbers: dict[str, int] = {}
    for name, (lowest, highest, key) in POST_LIMITS.items():
        value = typed.get(name, "")
        if not value.isdecimal():
            refused = refusal(catalog, icons, locale, "starboard-counting-not-a-number", value=value)
            break
        if not lowest <= int(value) <= highest:
            refused = refusal(
                catalog,
                icons,
                locale,
                "starboard-post-limits-range",
                limit=catalog.text(locale, key),
                lowest=str(lowest),
                highest=str(highest),
                value=value,
            )
            break
        numbers[name] = int(value)
    if refused is None:
        try:
            # A limit left as it was opened stays out, so one another admin changed meanwhile is kept.
            paths = [name for name, number in numbers.items() if str(number) != opened.get(name)]
            changed = Settings(guild_id=guild_id)
            for name in paths:
                setattr(changed, name, numbers[name])
            if paths:
                await update_settings(configs, reporter, bot, changed, paths)
        except HubUnavailableError:
            refused = refusal(catalog, icons, locale, "kit-error-hub", hint=None)
        except HubRequestError as exc:
            refused = explain_refused_setting([exc], catalog, icons, locale)
            if refused is None:
                raise
            _LOGGER.info("The hub refused the post limits of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.POST, guild_id=guild_id, locale=str(locale))
    await _show_the_page_again(interaction, views, panel, catalog, icons, locale)


async def change_tier_after_the_modal(
    event: hikari.ModalInteractionCreateEvent,
    views: risa.Client = lightbulb.di.INJECTED,
    bot: hikari.GatewayBot = lightbulb.di.INJECTED,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    reporter: GuildReporter = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
    icons: ApplicationEmojis = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    name, _, opened_values = interaction.custom_id.partition(":")
    if name != TIER_MODAL:
        return
    threshold, emoji, color = opened_values.split(":")
    guild_id = interaction.guild_id
    if guild_id is None:
        raise RuntimeError("the settings panel runs in servers only")
    locale = interaction.locale
    typed = {field.custom_id: field.value.strip() for row in interaction.components for field in row.components}
    opened = Tier(
        threshold=int(threshold or 0),
        emoji=(Emoji(custom_id=int(emoji)) if emoji.isdecimal() else Emoji(unicode=emoji)) if emoji else None,
        color=int(color, 16) if color else None,
    )
    # Custom emoji lookups and the hub can take longer than the three seconds Discord waits for an answer.
    await interaction.create_initial_response(hikari.ResponseType.DEFERRED_MESSAGE_UPDATE)

    try:
        refused = await change_tier(
            opened,
            typed.get(THRESHOLD, ""),
            typed.get(EMOJI, ""),
            typed.get(COLOR, ""),
            guild_id,
            bot,
            configs,
            reporter,
            catalog,
            icons,
            locale,
        )
    except HubUnavailableError:
        refused = refusal(catalog, icons, locale, "kit-error-hub", hint=None)
    except HubRequestError as exc:
        if exc.reason in _REFUSED_TIERS:
            key = _REFUSED_TIERS[exc.reason]
            refused = refusal(catalog, icons, locale, key, threshold=typed.get(THRESHOLD, ""))
        else:
            refused = explain_refused_setting([exc], catalog, icons, locale)
        if refused is None:
            raise
        _LOGGER.info("The hub refused the tiers of guild %s: %s", guild_id, exc.reason)

    if refused is not None:
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    panel = Panel(page=Page.TIERS, guild_id=guild_id, locale=str(locale))
    await _show_the_page_again(interaction, views, panel, catalog, icons, locale)


async def _show_the_page_again(
    interaction: hikari.ModalInteraction,
    views: risa.Client,
    panel: Panel,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> None:
    try:
        page = await views.build(panel)
    except HubUnavailableError:
        refused = refusal(catalog, icons, locale, "kit-error-hub", hint=None)
        await interaction.execute(**ui.render(refused), flags=hikari.MessageFlag.EPHEMERAL)
        return
    await interaction.edit_initial_response(**page)

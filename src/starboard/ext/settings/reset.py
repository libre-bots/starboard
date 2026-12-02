from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from librebots.kit import BotInfo, Catalog, CommandMentions, HubError, call_hub
from librebots.starboard.v1.starboard_pb2 import ResetSettingsRequest
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.group import settings
from starboard.ext.settings.pages import RED, refusal

__all__ = ["ResetQuestion", "reset_after_the_typed_name"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10
_RESET_MODAL = "starboard-reset"
_TYPED_NAME = "typed-name"


@settings.register
class _Reset(
    lightbulb.SlashCommand,
    name="starboard-cmd-reset.name",
    description="starboard-cmd-reset.description",
    localize=True,
):
    @lightbulb.invoke
    async def ask_to_reset(
        self,
        ctx: lightbulb.Context,
        views: risa.Client = lightbulb.di.INJECTED,
        catalog: Catalog = lightbulb.di.INJECTED,
    ) -> None:
        question = ResetQuestion(locale=str(ctx.interaction.locale), catalog=catalog)
        await ctx.respond(**await views.build(question), ephemeral=True)


@risa.register(name="starboard-reset")
class ResetQuestion(risa.View):
    locale: risa.Prop[str] = "en-US"
    catalog: risa.Prop[Catalog | None] = None

    def render(self) -> ui.Layout:
        if self.catalog is None:
            raise RuntimeError("the reset question renders only with its texts set")
        catalog, locale = self.catalog, self.locale
        return ui.Container(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-reset.title')}"),
            ui.TextDisplay(catalog.text(locale, "starboard-reset")),
            ui.TextDisplay(catalog.text(locale, "starboard-reset.warning")),
            ui.Row(
                ui.Button(
                    self.open_reset_modal,
                    label=catalog.text(locale, "starboard-reset.confirm"),
                    style=hikari.ButtonStyle.DANGER,
                ),
                ui.Button(
                    self.keep_board,
                    label=catalog.text(locale, "starboard-reset.cancel"),
                    style=hikari.ButtonStyle.SECONDARY,
                ),
            ),
            accent_color=RED,
        )

    @risa.handler
    async def open_reset_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        guild = ctx.interaction.get_guild() or await ctx.interaction.fetch_guild()
        if guild is None:
            raise RuntimeError("/settings reset runs in servers only")
        locale = ctx.interaction.locale
        field = hikari.impl.ModalActionRowBuilder().add_text_input(
            _TYPED_NAME, catalog.text(locale, "starboard-reset.input"), placeholder=guild.name, max_length=100
        )
        title = catalog.text(locale, "starboard-reset.modal")
        await ctx.interaction.create_modal_response(title, _RESET_MODAL, components=[field])

    @risa.handler
    async def keep_board(
        self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED, info: BotInfo = risa.INJECTED
    ) -> None:
        locale = ctx.interaction.locale
        await ctx.edit(
            ui.Container(
                ui.TextDisplay(f"### {catalog.text(locale, 'starboard-reset-kept.title')}"),
                ui.TextDisplay(catalog.text(locale, "starboard-reset-kept")),
                accent_color=info.accent_color,
            )
        )


async def reset_after_the_typed_name(
    event: hikari.ModalInteractionCreateEvent,
    configs: ConfigServiceStub = lightbulb.di.INJECTED,
    mentions: CommandMentions = lightbulb.di.INJECTED,
    catalog: Catalog = lightbulb.di.INJECTED,
    info: BotInfo = lightbulb.di.INJECTED,
) -> None:
    interaction = event.interaction
    if interaction.custom_id != _RESET_MODAL:
        return
    locale = interaction.locale
    guild = interaction.get_guild() or await interaction.fetch_guild()
    typed = next(
        (field.value for row in interaction.components for field in row.components if field.custom_id == _TYPED_NAME),
        "",
    )
    if guild is None or typed.strip().casefold() != guild.name.casefold():
        mismatch = catalog.text(locale, "starboard-reset.mismatch")
        await interaction.create_initial_response(
            hikari.ResponseType.MESSAGE_CREATE,
            **ui.render(refusal(catalog, locale, "starboard-reset-not-reset", mismatch)),
            flags=hikari.MessageFlag.EPHEMERAL,
        )
        return

    # The question stays on screen while the hub resets, and Discord drops an answer that comes after three seconds.
    await interaction.create_initial_response(hikari.ResponseType.DEFERRED_MESSAGE_UPDATE)
    try:
        await call_hub(
            "ResetSettings", configs.ResetSettings(ResetSettingsRequest(guild_id=guild.id), timeout=_HUB_TIMEOUT)
        )
    except HubError as exc:
        # A call that ran out of time may still have been carried out, so the answer must not say nothing happened.
        _LOGGER.warning("Could not confirm the reset of guild %s: %s", guild.id, exc)
        unconfirmed = catalog.text(locale, "starboard-reset-unconfirmed", reset=mentions.mention("settings reset"))
        finished = refusal(catalog, locale, "starboard-reset-unconfirmed", unconfirmed)
    else:
        done = catalog.text(locale, "starboard-reset-done", board=mentions.mention("settings board"))
        finished = ui.Container(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-reset-done.title')}"),
            ui.TextDisplay(done),
            accent_color=info.accent_color,
        )
    await interaction.edit_initial_response(**ui.render(finished))

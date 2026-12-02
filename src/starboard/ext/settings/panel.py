from __future__ import annotations

import enum

import hikari
import msgspec
import risa
from librebots.kit import BotInfo, Catalog, GuildLanguages, GuildReporter
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_DOWN, EMOJI_KIND_UP, Config, Settings
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import TYPED_EMOJIS_LIMIT, missing_board_permissions
from starboard.ext.settings.hub_calls import get_config, set_language, update_settings
from starboard.ext.settings.pages import (
    board_page,
    counting_page,
    emojis_page,
    language_page,
    overview_page,
    permissions_refusal,
    refusal,
    typed_emojis,
)

__all__ = ["COUNTING_MODAL", "EMOJIS_MODAL", "MINUS", "PLUS", "REMOVE_AT", "REQUIRED", "Page", "Panel"]

COUNTING_MODAL = "starboard-counting"
EMOJIS_MODAL = "starboard-emojis"
REQUIRED = "required"
REMOVE_AT = "remove-at"
PLUS = "plus"
MINUS = "minus"


class Page(enum.StrEnum):
    OVERVIEW = "overview"
    BOARD = "board"
    COUNTING = "counting"
    EMOJIS = "emojis"
    LANGUAGE = "language"


_AREA_TITLES = {
    Page.BOARD: "starboard-board.title",
    Page.COUNTING: "starboard-counting.title",
    Page.EMOJIS: "starboard-emojis.title",
    Page.LANGUAGE: "starboard-language.title",
}


@risa.register(name="starboard-settings", defer=risa.AutoDefer.UPDATE)
class Panel(risa.View):
    """The settings panel: an overview and one page per area, always drawn from what the hub returns.

    Send it with the guild and the caller's locale; `load` reads the rest.
    """

    page: Page = Page.OVERVIEW
    guild_id: risa.Prop[int] = 0
    locale: risa.Prop[str] = "en-US"
    config: risa.Prop[Config] = msgspec.field(default_factory=Config)
    missing: risa.Prop[tuple[hikari.Permissions, ...]] = ()
    language: risa.Prop[str] = "en-US"
    catalog: risa.Prop[Catalog | None] = None
    accent: risa.Prop[int] = 0

    async def load(
        self,
        interaction: hikari.ComponentInteraction | None = risa.INJECTED,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
        languages: GuildLanguages = risa.INJECTED,
        catalog: Catalog = risa.INJECTED,
        info: BotInfo = risa.INJECTED,
    ) -> None:
        # A click brings the guild and the locale; whoever sends the panel sets them instead.
        if interaction is not None:
            if interaction.guild_id is None:
                raise RuntimeError("the settings panel runs in servers only")
            self.guild_id, self.locale = interaction.guild_id, str(interaction.locale)
        self.catalog, self.accent = catalog, info.accent_color
        self.config = await get_config(configs, reporter, bot, self.guild_id)
        self.language = await languages.locale(self.guild_id)
        if channel_id := self.config.settings.channel_id:
            guild_id = hikari.Snowflake(self.guild_id)
            self.missing = tuple(await missing_board_permissions(bot, guild_id, hikari.Snowflake(channel_id)))

    def render(self) -> ui.Layout:
        catalog, config, locale, accent = self.catalog, self.config, self.locale, self.accent
        if catalog is None:
            raise RuntimeError("the settings panel renders only after load")
        settings = config.settings
        back = ui.Button(
            self.back_to_overview,
            label=catalog.text(locale, "starboard-panel.back"),
            style=hikari.ButtonStyle.SECONDARY,
        )
        navigation = (ui.Separator(), ui.Row(back))

        match self.page:
            case Page.OVERVIEW:
                areas = ui.TextSelect(
                    self.open_area,
                    *(ui.SelectOption(catalog.text(locale, title), page) for page, title in _AREA_TITLES.items()),
                    placeholder=catalog.text(locale, "starboard-overview.choose"),
                )
                return overview_page(config, self.missing, self.language, catalog, locale, accent, ui.Row(areas))
            case Page.BOARD:
                channel = ui.ChannelSelect(
                    self.choose_board_channel,
                    channel_types=[hikari.ChannelType.GUILD_TEXT, hikari.ChannelType.GUILD_NEWS],
                    placeholder=catalog.text(locale, "starboard-panel.channel"),
                )
                switch = ui.Button(
                    risa.bind(self.switch_board, not settings.enabled),
                    label=catalog.text(
                        locale, "starboard-panel.switch-off" if settings.enabled else "starboard-panel.switch-on"
                    ),
                    style=hikari.ButtonStyle.SECONDARY if settings.enabled else hikari.ButtonStyle.SUCCESS,
                )
                return board_page(
                    config, self.missing, catalog, locale, accent, ui.Row(channel), ui.Row(switch), *navigation
                )
            case Page.COUNTING:
                numbers = ui.Button(self.open_counting_modal, label=catalog.text(locale, "starboard-panel.numbers"))
                own = ui.Button(
                    risa.bind(self.count_own_reactions, not settings.self_stars),
                    label=catalog.text(
                        locale, "starboard-panel.ignore-own" if settings.self_stars else "starboard-panel.count-own"
                    ),
                    style=hikari.ButtonStyle.SECONDARY,
                )
                bots = ui.Button(
                    risa.bind(self.allow_bot_messages, settings.filter_bots),
                    label=catalog.text(
                        locale, "starboard-panel.allow-bots" if settings.filter_bots else "starboard-panel.ignore-bots"
                    ),
                    style=hikari.ButtonStyle.SECONDARY,
                )
                return counting_page(config, catalog, locale, accent, ui.Row(numbers, own, bots), *navigation)
            case Page.EMOJIS:
                emojis = ui.Button(self.open_emojis_modal, label=catalog.text(locale, "starboard-panel.emojis"))
                return emojis_page(config, catalog, locale, accent, ui.Row(emojis), *navigation)
            case Page.LANGUAGE:
                named = sorted(
                    ((catalog.text(code, "kit-language-name"), str(code)) for code in catalog.locales),
                    key=lambda language: language[0].casefold(),
                )
                languages = ui.TextSelect(
                    self.choose_language,
                    *(ui.SelectOption(name, code, default=code == self.language) for name, code in named),
                    placeholder=catalog.text(locale, "starboard-panel.language"),
                )
                return language_page(self.language, catalog, locale, accent, ui.Row(languages), *navigation)

    @risa.handler
    async def open_area(self, ctx: risa.ComponentContext) -> None:
        self.page = Page(ctx.values[0])
        await ctx.rerender()

    @risa.handler
    async def back_to_overview(self, ctx: risa.ComponentContext) -> None:
        self.page = Page.OVERVIEW
        await ctx.rerender()

    @risa.handler
    async def choose_board_channel(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
        catalog: Catalog = risa.INJECTED,
    ) -> None:
        channel_id = hikari.Snowflake(ctx.values[0])
        missing = await missing_board_permissions(bot, hikari.Snowflake(self.guild_id), channel_id)
        if missing:
            layout = permissions_refusal(channel_id, missing, catalog, self.locale)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        changed = Settings(guild_id=self.guild_id, channel_id=channel_id)
        self.config = await update_settings(configs, reporter, bot, changed, ["channel_id"])
        self.missing = ()
        await ctx.rerender()

    @risa.handler
    async def switch_board(
        self,
        ctx: risa.ComponentContext,
        active: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
        catalog: Catalog = risa.INJECTED,
    ) -> None:
        channel_id = self.config.settings.channel_id
        if active and not channel_id:
            text = catalog.text(self.locale, "starboard-board-no-channel.panel")
            layout = refusal(catalog, self.locale, "starboard-board-no-channel", text)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        if active and self.missing:
            layout = permissions_refusal(channel_id, self.missing, catalog, self.locale)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        changed = Settings(guild_id=self.guild_id, enabled=active)
        self.config = await update_settings(configs, reporter, bot, changed, ["enabled"])
        await ctx.rerender()

    # A modal has to be Discord's first answer to the click, so nothing may acknowledge the click before it.
    @risa.handler(defer=risa.AutoDefer.OFF)
    async def open_counting_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        settings, locale = self.config.settings, self.locale
        required = hikari.impl.ModalActionRowBuilder().add_text_input(
            REQUIRED,
            catalog.text(locale, "starboard-counting-modal.required"),
            placeholder=catalog.text(locale, "starboard-counting-modal.required-hint"),
            value=str(settings.required),
            max_length=4,
        )
        remove_at = hikari.impl.ModalActionRowBuilder().add_text_input(
            REMOVE_AT,
            catalog.text(locale, "starboard-counting-modal.remove-at"),
            placeholder=catalog.text(locale, "starboard-counting-modal.remove-at-hint"),
            value=str(settings.remove_at) if settings.HasField("remove_at") else hikari.UNDEFINED,
            required=False,
            max_length=4,
        )
        title = catalog.text(locale, "starboard-counting-modal.title")
        await ctx.interaction.create_modal_response(title, COUNTING_MODAL, components=[required, remove_at])

    @risa.handler
    async def count_own_reactions(
        self,
        ctx: risa.ComponentContext,
        counted: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, self_stars=counted)
        self.config = await update_settings(configs, reporter, bot, changed, ["self_stars"])
        await ctx.rerender()

    @risa.handler
    async def allow_bot_messages(
        self,
        ctx: risa.ComponentContext,
        allowed: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, filter_bots=not allowed)
        self.config = await update_settings(configs, reporter, bot, changed, ["filter_bots"])
        await ctx.rerender()

    @risa.handler(defer=risa.AutoDefer.OFF)
    async def open_emojis_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        locale = self.locale
        plus = hikari.impl.ModalActionRowBuilder().add_text_input(
            PLUS,
            catalog.text(locale, "starboard-emojis-modal.plus"),
            placeholder=catalog.text(locale, "starboard-emojis-modal.plus-hint"),
            value=typed_emojis(self.config, EMOJI_KIND_UP) or hikari.UNDEFINED,
            max_length=TYPED_EMOJIS_LIMIT,
        )
        minus = hikari.impl.ModalActionRowBuilder().add_text_input(
            MINUS,
            catalog.text(locale, "starboard-emojis-modal.minus"),
            placeholder=catalog.text(locale, "starboard-emojis-modal.minus-hint"),
            value=typed_emojis(self.config, EMOJI_KIND_DOWN) or hikari.UNDEFINED,
            required=False,
            max_length=TYPED_EMOJIS_LIMIT,
        )
        title = catalog.text(locale, "starboard-emojis-modal.title")
        await ctx.interaction.create_modal_response(title, EMOJIS_MODAL, components=[plus, minus])

    @risa.handler
    async def choose_language(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        languages: GuildLanguages = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        await set_language(languages, reporter, bot, self.guild_id, ctx.values[0])
        self.language = await languages.locale(self.guild_id)
        await ctx.rerender()

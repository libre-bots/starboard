from __future__ import annotations

import zlib
from collections.abc import Awaitable, Callable

import hikari
import msgspec
import risa
from librebots.kit import ApplicationEmojis, BotInfo, Catalog, GuildLanguages, GuildReporter
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    Config,
    JumpLink,
    NameStyle,
    OnPostDeleted,
    PostStyle,
    ReactOnPost,
    Settings,
    Tier,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

from starboard.ext.settings.checks import ONE_EMOJI_LIMIT, TYPED_EMOJIS_LIMIT, missing_board_permissions
from starboard.ext.settings.hub_calls import get_config, set_language, update_settings
from starboard.ext.settings.pages import (
    JUMP_LINKS,
    NAME_STYLES,
    ON_POST_DELETED,
    POST_LIMITS,
    POST_STYLES,
    REACT_ON_POST,
    Page,
    behaviour_page,
    board_page,
    counting_page,
    emoji_markup,
    emojis_page,
    followed_behaviour,
    followed_look,
    language_page,
    overview_page,
    permissions_refusal,
    post_page,
    refusal,
    tiers_page,
    typed_emojis,
)

__all__ = [
    "COLOR",
    "COUNTING_MODAL",
    "EMOJI",
    "EMOJIS_MODAL",
    "HIGHEST_THRESHOLD",
    "LIMITS_MODAL",
    "MINUS",
    "PLUS",
    "REMOVE_AT",
    "REQUIRED",
    "THRESHOLD",
    "TIERS_LIMIT",
    "TIER_MODAL",
    "Panel",
]

COUNTING_MODAL = "starboard-counting"
EMOJIS_MODAL = "starboard-emojis"
LIMITS_MODAL = "starboard-limits"
TIER_MODAL = "starboard-tier"
REQUIRED = "required"
REMOVE_AT = "remove-at"
PLUS = "plus"
MINUS = "minus"
THRESHOLD = "threshold"
EMOJI = "emoji"
COLOR = "color"
TIERS_LIMIT = 10
HIGHEST_THRESHOLD = 10000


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
    avatar: risa.Prop[str | None] = None
    channel_name: risa.Prop[str] = ""
    custom_emojis: risa.Prop[dict[int, hikari.CustomEmoji]] = msgspec.field(
        default_factory=dict[int, hikari.CustomEmoji]
    )
    catalog: risa.Prop[Catalog | None] = None
    icons: risa.Prop[ApplicationEmojis | None] = None
    accent: risa.Prop[int] = 0

    async def load(
        self,
        interaction: hikari.ComponentInteraction | None = risa.INJECTED,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
        languages: GuildLanguages = risa.INJECTED,
        catalog: Catalog = risa.INJECTED,
        icons: ApplicationEmojis = risa.INJECTED,
        info: BotInfo = risa.INJECTED,
    ) -> None:
        # A click brings the guild and the locale; whoever sends the panel sets them instead.
        if interaction is not None:
            if interaction.guild_id is None:
                raise RuntimeError("the settings panel runs in servers only")
            self.guild_id, self.locale = interaction.guild_id, str(interaction.locale)
        self.catalog, self.icons, self.accent = catalog, icons, info.accent_color
        # The own user is in the cache only once the gateway is ready.
        me = bot.get_me()
        self.avatar = None if me is None else str(me.display_avatar_url)
        self.config = await get_config(configs, reporter, bot, self.guild_id)
        self.language = await languages.locale(self.guild_id)
        # The hub keeps only a custom emoji's id; the cache knows its name and whether it moves while it exists.
        shown = [
            *(board_emoji.emoji for board_emoji in self.config.emojis),
            *(tier.emoji for tier in self.config.tiers if tier.HasField("emoji")),
        ]
        self.custom_emojis = {
            emoji.custom_id: found
            for emoji in shown
            if emoji.HasField("custom_id") and (found := bot.cache.get_emoji(emoji.custom_id)) is not None
        }
        if channel_id := self.config.settings.channel_id:
            guild_id = hikari.Snowflake(self.guild_id)
            self.missing = tuple(await missing_board_permissions(bot, guild_id, hikari.Snowflake(channel_id)))
            cached = bot.cache.get_guild_channel(channel_id)
            self.channel_name = cached.name or "" if isinstance(cached, hikari.GuildChannel) else ""

    def render(self) -> ui.Layout:
        catalog, icons, config, locale, accent = self.catalog, self.icons, self.config, self.locale, self.accent
        if catalog is None or icons is None:
            raise RuntimeError("the settings panel renders only after load")
        settings = config.settings
        back = ui.Button(
            self.back_to_overview,
            label=catalog.text(locale, "starboard-panel.back"),
            emoji=icons.emoji("back"),
            style=hikari.ButtonStyle.SECONDARY,
        )

        match self.page:
            case Page.OVERVIEW:
                opens = {
                    page: ui.Button(
                        risa.bind(self.open_area, page),
                        label=catalog.text(locale, "starboard-overview.open"),
                        emoji=icons.emoji("open"),
                        style=hikari.ButtonStyle.SECONDARY,
                    )
                    for page in Page
                    if page is not Page.OVERVIEW
                }
                return overview_page(
                    config,
                    self.missing,
                    self.avatar,
                    catalog,
                    icons,
                    locale,
                    accent,
                    opens,
                )
            case Page.BOARD:
                channels = ui.ChannelSelect(
                    self.choose_board_channel,
                    channel_types=[hikari.ChannelType.GUILD_TEXT, hikari.ChannelType.GUILD_NEWS],
                    placeholder=catalog.text(locale, "starboard-panel.channel"),
                )
                channel_link = None
                if settings.channel_id and self.channel_name:
                    channel_link = ui.LinkButton(
                        f"https://discord.com/channels/{self.guild_id}/{settings.channel_id}",
                        # Channel names run to 100 characters, button labels to 80.
                        label=f"#{self.channel_name}"[:80],
                    )
                switch = _switch_button(self.switch_board, settings.enabled, catalog, icons, locale)
                return board_page(
                    config, self.missing, catalog, icons, locale, accent, channels, channel_link, switch, back
                )
            case Page.COUNTING:
                numbers = ui.Button(
                    self.open_counting_modal,
                    label=catalog.text(locale, "starboard-panel.numbers"),
                    emoji=icons.emoji("edit"),
                )
                own = _switch_button(self.count_own_reactions, settings.self_stars, catalog, icons, locale)
                bots = _switch_button(self.allow_bot_messages, not settings.filter_bots, catalog, icons, locale)
                return counting_page(config, catalog, icons, locale, accent, numbers, own, bots, back)
            case Page.EMOJIS:
                change = ui.Button(
                    self.open_emojis_modal,
                    label=catalog.text(locale, "starboard-panel.emojis"),
                    emoji=icons.emoji("edit"),
                )
                return emojis_page(config, self.custom_emojis, catalog, icons, locale, accent, change, back)
            case Page.BEHAVIOUR:
                on_post_deleted, react_on_post = followed_behaviour(settings)
                edits = _switch_button(self.follow_edits, settings.sync_edits, catalog, icons, locale)
                deletions = _switch_button(self.follow_deletions, settings.sync_deletes, catalog, icons, locale)
                deleted_post = ui.TextSelect(
                    self.choose_on_post_deleted,
                    *(
                        ui.SelectOption(
                            catalog.text(locale, key),
                            OnPostDeleted.Name(value),
                            description=catalog.text(locale, f"{key}-hint"),
                            default=value == on_post_deleted,
                        )
                        for value, key in ON_POST_DELETED.items()
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.on-post-deleted"),
                )
                reactions = ui.TextSelect(
                    self.choose_react_on_post,
                    *(
                        ui.SelectOption(
                            catalog.text(locale, key),
                            ReactOnPost.Name(value),
                            description=catalog.text(locale, f"{key}-hint"),
                            default=value == react_on_post,
                        )
                        for value, key in REACT_ON_POST.items()
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.react-on-post"),
                )
                return behaviour_page(catalog, icons, locale, accent, edits, deletions, deleted_post, reactions, back)
            case Page.POST:
                post_style, name_style, jump_link = followed_look(settings)
                post_styles = ui.TextSelect(
                    self.choose_post_style,
                    *(
                        ui.SelectOption(
                            catalog.text(locale, key),
                            PostStyle.Name(value),
                            description=catalog.text(locale, f"{key}-hint"),
                            default=value == post_style,
                        )
                        for value, key in POST_STYLES.items()
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.post-style"),
                )
                name_styles = ui.TextSelect(
                    self.choose_name_style,
                    *(
                        ui.SelectOption(
                            catalog.text(locale, key),
                            NameStyle.Name(value),
                            description=catalog.text(locale, f"{key}-hint"),
                            default=value == name_style,
                        )
                        for value, key in NAME_STYLES.items()
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.name-style"),
                )
                jump_links = ui.TextSelect(
                    self.choose_jump_link,
                    *(
                        ui.SelectOption(
                            catalog.text(locale, key),
                            JumpLink.Name(value),
                            description=catalog.text(locale, f"{key}-hint"),
                            default=value == jump_link,
                        )
                        for value, key in JUMP_LINKS.items()
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.jump-link"),
                )
                mention = _switch_button(self.mention_the_author, settings.mention_author, catalog, icons, locale)
                avatar = _switch_button(self.show_the_avatar, settings.show_avatar, catalog, icons, locale)
                reply = _switch_button(self.show_the_reply, settings.show_reply, catalog, icons, locale)
                links_as_text = _switch_button(self.keep_links_as_text, settings.links_as_text, catalog, icons, locale)
                reupload = _switch_button(
                    self.upload_attachments_again, settings.reupload_attachments, catalog, icons, locale
                )
                limits = ui.Button(
                    self.open_limits_modal,
                    label=catalog.text(locale, "starboard-panel.limits"),
                    emoji=icons.emoji("edit"),
                )
                return post_page(
                    config,
                    catalog,
                    icons,
                    locale,
                    accent,
                    post_styles,
                    name_styles,
                    mention,
                    avatar,
                    reply,
                    jump_links,
                    links_as_text,
                    reupload,
                    limits,
                    back,
                )
            case Page.TIERS:
                edits = {
                    tier.threshold: ui.Button(
                        risa.bind(self.open_tier_modal, tier.threshold),
                        label=catalog.text(locale, "starboard-panel.edit-tier"),
                        emoji=icons.emoji("edit"),
                    )
                    for tier in config.tiers
                }
                add = None
                if len(config.tiers) < TIERS_LIMIT:
                    add = ui.Button(
                        risa.bind(self.open_tier_modal, 0),
                        label=catalog.text(locale, "starboard-panel.add-tier"),
                        emoji=icons.emoji("edit"),
                    )
                return tiers_page(config, self.custom_emojis, catalog, icons, locale, accent, edits, add, back)
            case Page.LANGUAGE:
                named = sorted(
                    ((catalog.text(code, "kit-language-name"), str(code)) for code in catalog.locales),
                    key=lambda language: language[0].casefold(),
                )
                languages = ui.TextSelect(
                    self.choose_language,
                    *(
                        ui.SelectOption(
                            name,
                            code,
                            emoji=catalog.text(code, "starboard-language.flag"),
                            default=code == self.language,
                        )
                        for name, code in named
                    ),
                    placeholder=catalog.text(locale, "starboard-panel.language"),
                )
                return language_page(catalog, icons, locale, accent, languages, back)

    @risa.handler
    async def open_area(self, ctx: risa.ComponentContext, page: Page) -> None:
        self.page = page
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
        icons: ApplicationEmojis = risa.INJECTED,
    ) -> None:
        channel_id = hikari.Snowflake(ctx.values[0])
        missing = await missing_board_permissions(bot, hikari.Snowflake(self.guild_id), channel_id)
        if missing:
            layout = permissions_refusal(channel_id, missing, catalog, icons, self.locale)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        changed = Settings(guild_id=self.guild_id, channel_id=channel_id)
        self.config = await update_settings(configs, reporter, bot, changed, ["channel_id"])
        self.missing = ()
        picked = ctx.interaction.resolved.channels.get(channel_id) if ctx.interaction.resolved else None
        self.channel_name = picked.name or "" if isinstance(picked, hikari.PartialChannel) else ""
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
        icons: ApplicationEmojis = risa.INJECTED,
    ) -> None:
        channel_id = self.config.settings.channel_id
        if active and not channel_id:
            layout = refusal(catalog, icons, self.locale, "starboard-board-no-channel", hint="panel-hint")
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        if active and self.missing:
            layout = permissions_refusal(channel_id, self.missing, catalog, icons, self.locale)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return
        changed = Settings(guild_id=self.guild_id, enabled=active)
        self.config = await update_settings(configs, reporter, bot, changed, ["enabled"])
        await ctx.rerender()

    # A modal has to be Discord's first answer to the click, so nothing may acknowledge the click before it.
    @risa.handler(defer=risa.AutoDefer.OFF)
    async def open_counting_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        settings, locale = self.config.settings, self.locale
        stored_required = str(settings.required)
        stored_remove_at = str(settings.remove_at) if settings.HasField("remove_at") else ""
        required = hikari.impl.ModalActionRowBuilder().add_text_input(
            REQUIRED,
            catalog.text(locale, "starboard-counting-modal.required"),
            placeholder=catalog.text(locale, "starboard-counting-modal.required-hint"),
            value=stored_required,
            max_length=4,
        )
        remove_at = hikari.impl.ModalActionRowBuilder().add_text_input(
            REMOVE_AT,
            catalog.text(locale, "starboard-counting-modal.remove-at"),
            placeholder=catalog.text(locale, "starboard-counting-modal.remove-at-hint"),
            value=stored_remove_at or hikari.UNDEFINED,
            required=False,
            max_length=4,
        )
        title = catalog.text(locale, "starboard-counting-modal.title")
        custom_id = _modal_id(COUNTING_MODAL, stored_required, stored_remove_at)
        await ctx.interaction.create_modal_response(title, custom_id, components=[required, remove_at])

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
        stored_plus, stored_minus = (
            typed_emojis(self.config, kind, self.custom_emojis) for kind in (EMOJI_KIND_UP, EMOJI_KIND_DOWN)
        )
        plus = hikari.impl.ModalActionRowBuilder().add_text_input(
            PLUS,
            catalog.text(locale, "starboard-emojis-modal.plus"),
            placeholder=catalog.text(locale, "starboard-emojis-modal.plus-hint"),
            value=stored_plus or hikari.UNDEFINED,
            max_length=TYPED_EMOJIS_LIMIT,
        )
        minus = hikari.impl.ModalActionRowBuilder().add_text_input(
            MINUS,
            catalog.text(locale, "starboard-emojis-modal.minus"),
            placeholder=catalog.text(locale, "starboard-emojis-modal.minus-hint"),
            value=stored_minus or hikari.UNDEFINED,
            required=False,
            max_length=TYPED_EMOJIS_LIMIT,
        )
        title = catalog.text(locale, "starboard-emojis-modal.title")
        custom_id = _modal_id(EMOJIS_MODAL, stored_plus, stored_minus)
        await ctx.interaction.create_modal_response(title, custom_id, components=[plus, minus])

    @risa.handler
    async def follow_edits(
        self,
        ctx: risa.ComponentContext,
        followed: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, sync_edits=followed)
        self.config = await update_settings(configs, reporter, bot, changed, ["sync_edits"])
        await ctx.rerender()

    @risa.handler
    async def follow_deletions(
        self,
        ctx: risa.ComponentContext,
        followed: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, sync_deletes=followed)
        self.config = await update_settings(configs, reporter, bot, changed, ["sync_deletes"])
        await ctx.rerender()

    @risa.handler
    async def choose_on_post_deleted(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, on_post_deleted=OnPostDeleted.Value(ctx.values[0]))
        self.config = await update_settings(configs, reporter, bot, changed, ["on_post_deleted"])
        await ctx.rerender()

    @risa.handler
    async def choose_react_on_post(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, react_on_post=ReactOnPost.Value(ctx.values[0]))
        self.config = await update_settings(configs, reporter, bot, changed, ["react_on_post"])
        await ctx.rerender()

    @risa.handler
    async def choose_post_style(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, post_style=PostStyle.Value(ctx.values[0]))
        self.config = await update_settings(configs, reporter, bot, changed, ["post_style"])
        await ctx.rerender()

    @risa.handler
    async def choose_name_style(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, name_style=NameStyle.Value(ctx.values[0]))
        self.config = await update_settings(configs, reporter, bot, changed, ["name_style"])
        await ctx.rerender()

    @risa.handler
    async def mention_the_author(
        self,
        ctx: risa.ComponentContext,
        mentioned: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, mention_author=mentioned)
        self.config = await update_settings(configs, reporter, bot, changed, ["mention_author"])
        await ctx.rerender()

    @risa.handler
    async def show_the_avatar(
        self,
        ctx: risa.ComponentContext,
        shown: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, show_avatar=shown)
        self.config = await update_settings(configs, reporter, bot, changed, ["show_avatar"])
        await ctx.rerender()

    @risa.handler
    async def show_the_reply(
        self,
        ctx: risa.ComponentContext,
        shown: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, show_reply=shown)
        self.config = await update_settings(configs, reporter, bot, changed, ["show_reply"])
        await ctx.rerender()

    @risa.handler
    async def choose_jump_link(
        self,
        ctx: risa.ComponentContext,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, jump_link=JumpLink.Value(ctx.values[0]))
        self.config = await update_settings(configs, reporter, bot, changed, ["jump_link"])
        await ctx.rerender()

    @risa.handler
    async def keep_links_as_text(
        self,
        ctx: risa.ComponentContext,
        kept: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, links_as_text=kept)
        self.config = await update_settings(configs, reporter, bot, changed, ["links_as_text"])
        await ctx.rerender()

    @risa.handler
    async def upload_attachments_again(
        self,
        ctx: risa.ComponentContext,
        uploaded: bool,
        bot: hikari.GatewayBot = risa.INJECTED,
        configs: ConfigServiceStub = risa.INJECTED,
        reporter: GuildReporter = risa.INJECTED,
    ) -> None:
        changed = Settings(guild_id=self.guild_id, reupload_attachments=uploaded)
        self.config = await update_settings(configs, reporter, bot, changed, ["reupload_attachments"])
        await ctx.rerender()

    @risa.handler(defer=risa.AutoDefer.OFF)
    async def open_limits_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        settings, locale = self.config.settings, self.locale
        stored = {name: str(getattr(settings, name)) for name in POST_LIMITS}
        fields = [
            hikari.impl.ModalActionRowBuilder().add_text_input(
                name,
                catalog.text(locale, key),
                # Digits only, as the field takes them; the catalog would group 4000 as 4,000.
                placeholder=catalog.text(
                    locale, "starboard-post-modal.range", lowest=str(lowest), highest=str(highest)
                ),
                value=stored[name],
                max_length=len(str(highest)),
            )
            for name, (lowest, highest, key) in POST_LIMITS.items()
        ]
        title = catalog.text(locale, "starboard-post-modal.title")
        # The opened values tell the submission what changed; they change the id for the draft rule too.
        custom_id = ":".join((LIMITS_MODAL, *stored.values()))
        await ctx.interaction.create_modal_response(title, custom_id, components=fields)

    @risa.handler(defer=risa.AutoDefer.OFF)
    async def open_tier_modal(
        self, ctx: risa.ComponentContext, threshold: int, catalog: Catalog = risa.INJECTED
    ) -> None:
        locale = self.locale
        # A tier someone removed since the page was drawn opens as a new one.
        tier = next((tier for tier in self.config.tiers if threshold and tier.threshold == threshold), None)
        stored = Tier() if tier is None else tier
        stored_threshold = str(stored.threshold) if stored.threshold else ""
        stored_emoji = emoji_markup(stored.emoji, self.custom_emojis) if stored.HasField("emoji") else ""
        stored_color = f"#{stored.color:06X}" if stored.HasField("color") else ""
        number = hikari.impl.ModalActionRowBuilder().add_text_input(
            THRESHOLD,
            catalog.text(locale, "starboard-tier-modal.threshold"),
            placeholder=catalog.text(
                locale,
                "starboard-tier-modal.remove-hint" if tier else "starboard-post-modal.range",
                lowest="1",
                highest=str(HIGHEST_THRESHOLD),
            ),
            value=stored_threshold or hikari.UNDEFINED,
            required=tier is None,
            max_length=len(str(HIGHEST_THRESHOLD)),
        )
        emoji = hikari.impl.ModalActionRowBuilder().add_text_input(
            EMOJI,
            catalog.text(locale, "starboard-tier-modal.emoji"),
            placeholder=catalog.text(locale, "starboard-tier-modal.emoji-hint"),
            value=stored_emoji or hikari.UNDEFINED,
            required=False,
            max_length=ONE_EMOJI_LIMIT,
        )
        color = hikari.impl.ModalActionRowBuilder().add_text_input(
            COLOR,
            catalog.text(locale, "starboard-tier-modal.color"),
            placeholder=catalog.text(locale, "starboard-tier-modal.color-hint"),
            value=stored_color or hikari.UNDEFINED,
            required=False,
            max_length=len("#RRGGBB"),
        )
        title = catalog.text(locale, "starboard-tier-modal.edit-title" if tier else "starboard-tier-modal.add-title")
        # The opened values tell the submission which tier and what changed; they change the id for the draft rule too.
        opened_emoji = ""
        if stored.HasField("emoji"):
            opened_emoji = str(stored.emoji.custom_id) if stored.emoji.HasField("custom_id") else stored.emoji.unicode
        custom_id = ":".join((TIER_MODAL, stored_threshold, opened_emoji, stored_color.removeprefix("#")))
        await ctx.interaction.create_modal_response(title, custom_id, components=[number, emoji, color])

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


def _switch_button(
    switch: Callable[[bool], Awaitable[None]],
    on: bool,
    catalog: Catalog,
    icons: ApplicationEmojis,
    locale: hikari.Locale | str,
) -> ui.Button:
    # The button carries the value it writes, so a click on an outdated panel still flips the state it showed.
    return ui.Button(
        risa.bind(switch, not on),
        label=catalog.text(locale, "starboard-state.on" if on else "starboard-state.off"),
        emoji=icons.emoji("toggle_on" if on else "toggle_off"),
        style=hikari.ButtonStyle.SECONDARY,
    )


def _modal_id(name: str, *prefilled: str) -> str:
    # Discord brings back an unsent draft of a modal with the same custom id instead of the values sent.
    return f"{name}:{zlib.crc32('\n'.join(prefilled).encode()):08x}"

"""Adds `/starboard setup` and `/starboard reset` for members who may manage the server.

Needs `ConfigServiceStub`, `GuildReporter`, `CommandMentions`, `BotInfo`, a risa client and a `Catalog` with the
bot's texts in lightbulb's dependency injection.
"""

from __future__ import annotations

import logging

import hikari
import lightbulb
import risa
from emoji import EMOJI_DATA, STATUS
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.kit import BotInfo, Catalog, CommandMentions, GuildReporter, HubError, HubRequestError, call_hub
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    BoardEmoji,
    Emoji,
    GetConfigRequest,
    ResetSettingsRequest,
    SetEmojisRequest,
    Settings,
    UpdateSettingsRequest,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from risa import ui

__all__ = ["loader"]

_LOGGER = logging.getLogger(__name__)
_RED = 0xE24B4A
# /starboard reset answers without a defer, so its call must end within Discord's three seconds.
_HUB_TIMEOUT = 2
_RESET_MODAL = "starboard-reset"
_TYPED_NAME = "typed-name"
# What the bot needs in the board channel to post, react and upload, with the text that names each permission.
_BOARD_PERMISSIONS = {
    hikari.Permissions.VIEW_CHANNEL: "starboard-permission-view-channel",
    hikari.Permissions.SEND_MESSAGES: "starboard-permission-send-messages",
    hikari.Permissions.READ_MESSAGE_HISTORY: "starboard-permission-read-message-history",
    hikari.Permissions.ADD_REACTIONS: "starboard-permission-add-reactions",
    hikari.Permissions.ATTACH_FILES: "starboard-permission-attach-files",
}
# Hub reasons a server can fix by choosing something else, with the text that says what.
_REFUSED_SETTINGS = {
    "REASON_INVALID_EMOJI": "starboard-error-emoji",
    "REASON_INVALID_THRESHOLD": "starboard-error-threshold",
}

loader = lightbulb.Loader()

starboard = lightbulb.Group(
    "starboard-cmd.name",
    "starboard-cmd.description",
    localize=True,
    contexts=[hikari.ApplicationContextType.GUILD],
    default_member_permissions=hikari.Permissions.MANAGE_GUILD,
)
loader.command(starboard)


@starboard.register
class _Setup(
    lightbulb.SlashCommand,
    name="starboard-cmd-setup.name",
    description="starboard-cmd-setup.description",
    localize=True,
):
    channel = lightbulb.channel(
        "starboard-cmd-setup-channel.name",
        "starboard-cmd-setup-channel.description",
        localize=True,
        channel_types=[hikari.ChannelType.GUILD_TEXT, hikari.ChannelType.GUILD_NEWS],
    )
    emoji = lightbulb.string(
        "starboard-cmd-setup-emoji.name", "starboard-cmd-setup-emoji.description", localize=True, default="⭐"
    )
    required = lightbulb.integer(
        "starboard-cmd-setup-required.name",
        "starboard-cmd-setup-required.description",
        localize=True,
        default=3,
        min_value=1,
        max_value=1000,
    )

    @lightbulb.invoke
    async def set_up_board(
        self,
        ctx: lightbulb.Context,
        bot: hikari.GatewayBot = lightbulb.di.INJECTED,
        configs: ConfigServiceStub = lightbulb.di.INJECTED,
        reporter: GuildReporter = lightbulb.di.INJECTED,
        catalog: Catalog = lightbulb.di.INJECTED,
        info: BotInfo = lightbulb.di.INJECTED,
    ) -> None:
        # The emoji, the permissions and the hub together can take longer than Discord's three seconds.
        await ctx.defer(ephemeral=True)
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/starboard setup runs in servers only")
        locale = ctx.interaction.locale
        channel = f"<#{self.channel.id}>"

        typed = self.emoji.strip()
        parsed = hikari.Emoji.parse(typed)
        board_emoji: Emoji | None = None
        if isinstance(parsed, hikari.CustomEmoji):
            try:
                await bot.rest.fetch_emoji(guild_id, parsed.id)
            except hikari.NotFoundError:
                pass
            else:
                board_emoji = Emoji(custom_id=parsed.id)
        else:
            # Keyboards add or drop U+FE0F; Discord names a reaction by the fully qualified form.
            bare = typed.replace("\ufe0f", "")
            unicode = next(
                (
                    form
                    for form in (typed, bare, f"{bare}\ufe0f")
                    if EMOJI_DATA.get(form, {}).get("status") == STATUS["fully_qualified"]
                ),
                None,
            )
            if unicode is not None:
                board_emoji = Emoji(unicode=unicode)
        if board_emoji is None:
            refusal = catalog.text(locale, "starboard-setup-emoji", emoji=typed)
            await ctx.respond(**ui.render(_refusal(catalog, locale, "starboard-setup-emoji", refusal)), ephemeral=True)
            return

        missing = await _missing_board_permissions(bot, guild_id, self.channel.id)
        if missing:
            names = ", ".join(catalog.text(locale, _BOARD_PERMISSIONS[permission]) for permission in missing)
            refusal = catalog.text(locale, "starboard-setup-permissions", channel=channel, permissions=names)
            layout = _refusal(catalog, locale, "starboard-setup-permissions", refusal)
            await ctx.respond(**ui.render(layout), ephemeral=True)
            return

        settings = UpdateSettingsRequest(
            settings=Settings(guild_id=guild_id, enabled=True, channel_id=self.channel.id, required=self.required),
            update_mask=FieldMask(paths=["enabled", "channel_id", "required"]),
        )
        try:
            await call_hub("UpdateSettings", configs.UpdateSettings(settings, timeout=_HUB_TIMEOUT))
        except HubRequestError as exc:
            guild = bot.cache.get_guild(guild_id)
            if exc.reason != "REASON_GUILD_NOT_REGISTERED" or guild is None:
                raise
            _LOGGER.info("Reporting guild %s to the hub again, because the hub did not know it", guild_id)
            await reporter.joined(
                guild_id, preferred_locale=str(guild.preferred_locale), member_count=guild.member_count
            )
            await call_hub("UpdateSettings", configs.UpdateSettings(settings, timeout=_HUB_TIMEOUT))
        emojis = SetEmojisRequest(guild_id=guild_id, emojis=[BoardEmoji(emoji=board_emoji, kind=EMOJI_KIND_UP)])
        await call_hub("SetEmojis", configs.SetEmojis(emojis, timeout=_HUB_TIMEOUT))

        shown = typed if board_emoji.HasField("custom_id") else board_emoji.unicode
        layout = ui.Container(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-setup-done.title')}"),
            ui.TextDisplay(
                catalog.text(locale, "starboard-setup-done", channel=channel, required=self.required, emoji=shown)
            ),
            accent_color=info.accent_color,
        )
        await ctx.respond(**ui.render(layout), ephemeral=True)


async def _missing_board_permissions(
    bot: hikari.GatewayBot, guild_id: hikari.Snowflake, channel_id: hikari.Snowflake
) -> list[hikari.Permissions]:
    me = bot.get_me()
    channel = bot.cache.get_guild_channel(channel_id)
    roles = bot.cache.get_roles_view_for_guild(guild_id)
    if me is None or channel is None or guild_id not in roles:
        raise RuntimeError(f"the cache does not hold guild {guild_id} and its channel {channel_id} yet")
    member = bot.cache.get_member(guild_id, me) or await bot.rest.fetch_member(guild_id, me)
    own_roles = [role_id for role_id in member.role_ids if role_id != guild_id]

    granted = roles[guild_id].permissions
    for role_id in own_roles:
        if role_id in roles:
            granted |= roles[role_id].permissions
    if hikari.Permissions.ADMINISTRATOR in granted:
        return []

    overwrites = channel.permission_overwrites
    if (everyone := overwrites.get(guild_id)) is not None:
        granted = (granted & ~everyone.deny) | everyone.allow
    allow = deny = hikari.Permissions.NONE
    for role_id in own_roles:
        if (overwrite := overwrites.get(role_id)) is not None:
            allow |= overwrite.allow
            deny |= overwrite.deny
    granted = (granted & ~deny) | allow
    if (own := overwrites.get(me.id)) is not None:
        granted = (granted & ~own.deny) | own.allow
    return [permission for permission in _BOARD_PERMISSIONS if permission not in granted]


@starboard.register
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
        configs: ConfigServiceStub = lightbulb.di.INJECTED,
        catalog: Catalog = lightbulb.di.INJECTED,
        info: BotInfo = lightbulb.di.INJECTED,
    ) -> None:
        guild_id = ctx.guild_id
        if guild_id is None:
            raise RuntimeError("/starboard reset runs in servers only")
        locale = ctx.interaction.locale
        found = await call_hub(
            "GetConfig", configs.GetConfig(GetConfigRequest(guild_id=guild_id), timeout=_HUB_TIMEOUT)
        )
        if not found.HasField("config"):
            nothing = ui.Container(
                ui.TextDisplay(f"### {catalog.text(locale, 'starboard-reset-none.title')}"),
                ui.TextDisplay(catalog.text(locale, "starboard-reset-none")),
                accent_color=info.accent_color,
            )
            await ctx.respond(**ui.render(nothing), ephemeral=True)
            return
        question = _ResetQuestion(locale=str(locale), catalog=catalog)
        await ctx.respond(**await views.build(question), ephemeral=True)


@risa.register(name="starboard-reset")
class _ResetQuestion(risa.View):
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
            accent_color=_RED,
        )

    @risa.handler
    async def open_reset_modal(self, ctx: risa.ComponentContext, catalog: Catalog = risa.INJECTED) -> None:
        guild = ctx.interaction.get_guild() or await ctx.interaction.fetch_guild()
        if guild is None:
            raise RuntimeError("/starboard reset runs in servers only")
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


@loader.listener(hikari.ModalInteractionCreateEvent)
async def _reset_after_the_typed_name(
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
            **ui.render(_refusal(catalog, locale, "starboard-reset-not-reset", mismatch)),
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
        unconfirmed = catalog.text(locale, "starboard-reset-unconfirmed", reset=mentions.mention("starboard reset"))
        finished = _refusal(catalog, locale, "starboard-reset-unconfirmed", unconfirmed)
    else:
        done = catalog.text(locale, "starboard-reset-done", setup=mentions.mention("starboard setup"))
        finished = ui.Container(
            ui.TextDisplay(f"### {catalog.text(locale, 'starboard-reset-done.title')}"),
            ui.TextDisplay(done),
            accent_color=info.accent_color,
        )
    await interaction.edit_initial_response(**ui.render(finished))


# Resolving risa's client while the extension loads would freeze the registry before the bot is done with it.
@loader.listener(hikari.StartedEvent)
async def _route_reset_clicks(_: hikari.StartedEvent, views: risa.Client = lightbulb.di.INJECTED) -> None:
    views.add_view(_ResetQuestion)


@loader.error_handler
async def _answer_refused_setting(
    exc: lightbulb.exceptions.ExecutionPipelineFailedException, catalog: Catalog = lightbulb.di.INJECTED
) -> bool:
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
    await exc.context.respond(**ui.render(_refusal(catalog, locale, key, catalog.text(locale, key))), ephemeral=True)
    return True


def _refusal(catalog: Catalog, locale: hikari.Locale | str, key: str, text: str) -> ui.Container:
    return ui.Container(
        ui.TextDisplay(f"### {catalog.text(locale, f'{key}.title')}"),
        ui.TextDisplay(text),
        accent_color=_RED,
    )

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterable, Iterator, Mapping, Sequence
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock, create_autospec

import hikari
import lightbulb
import pytest
import risa
from hub_fakes import FakeConfigService, FakeGuildService, serving
from librebots.kit import (
    LOCALES,
    ApplicationEmojis,
    BotInfo,
    Catalog,
    CommandMentions,
    GuildLanguages,
    GuildReporter,
    Hub,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

import starboard

GUILD = hikari.Snowflake(100)
CHANNEL = hikari.Snowflake(200)
ME = hikari.Snowflake(300)
PANEL_MESSAGE = hikari.Snowflake(700)
PARTY = hikari.Snowflake(400)
AVATAR = "https://cdn.discordapp.com/avatars/300/starboard.png"
STARBOARD = BotInfo(
    name="LibreStarboard",
    hub_name="starboard",
    version="1.0.0",
    accent_color=0xEF9F27,
    source_url="https://github.com/libre-bots/starboard",
)
ICON_IDS = {
    "back": hikari.Snowflake(801),
    "behaviour": hikari.Snowflake(814),
    "board": hikari.Snowflake(802),
    "counting": hikari.Snowflake(803),
    "edit": hikari.Snowflake(804),
    "emojis": hikari.Snowflake(805),
    "error": hikari.Snowflake(806),
    "language": hikari.Snowflake(807),
    "open": hikari.Snowflake(808),
    "post": hikari.Snowflake(815),
    "reset": hikari.Snowflake(809),
    "success": hikari.Snowflake(810),
    "tiers": hikari.Snowflake(816),
    "toggle_off": hikari.Snowflake(811),
    "toggle_on": hikari.Snowflake(812),
    "warning": hikari.Snowflake(813),
}
# Discord names each emoji after its file and the start of the file's hash.
ICON_NAMES = {emoji_id: f"{stem}_1a2b3c4d" for stem, emoji_id in ICON_IDS.items()}
ICONS = {stem: f"<:{ICON_NAMES[emoji_id]}:{emoji_id}>" for stem, emoji_id in ICON_IDS.items()}
BUTTON_ICONS = {stem: {"id": str(emoji_id)} for stem, emoji_id in ICON_IDS.items()}
ON_SWITCH = ("On", BUTTON_ICONS["toggle_on"])
OFF_SWITCH = ("Off", BUTTON_ICONS["toggle_off"])
BEHAVIOUR_ICON = ICONS["behaviour"]
BOARD_ICON = ICONS["board"]
COUNTING_ICON = ICONS["counting"]
EMOJIS_ICON = ICONS["emojis"]
LANGUAGE_ICON = ICONS["language"]
POST_ICON = ICONS["post"]
TIERS_ICON = ICONS["tiers"]
ON_ICON = ICONS["toggle_on"]
OFF_ICON = ICONS["toggle_off"]
ERROR_ICON = ICONS["error"]
WARNING_ICON = ICONS["warning"]
SUCCESS_ICON = ICONS["success"]
OVERVIEW_HEADER = "# Starboard settings\n-# How the starboard works on this server. Open an area to change it."
BOARD_HEADER = f"# {BOARD_ICON} Board\n-# Where starred messages are posted, and whether the board is on."
COUNTING_HEADER = (
    f"# {COUNTING_ICON} Counting\n-# How many reactions bring a message to the board, and which ones count."
)
EMOJIS_HEADER = f"# {EMOJIS_ICON} Emojis\n-# The reactions that count for or against a message."
BEHAVIOUR_HEADER = f"# {BEHAVIOUR_ICON} Behaviour\n-# How posts follow their messages, and how I react to them."
POST_HEADER = f"# {POST_ICON} Post\n-# How posts look: copy or forward, name, link and limits."
TIERS_HEADER = f"# {TIERS_ICON} Tiers\n-# How posts change their emoji and colour as their count grows."
LANGUAGE_HEADER = f"# {LANGUAGE_ICON} Language\n-# The language I use for messages everyone on the server can see."
BOARD_PERMISSIONS = (
    hikari.Permissions.VIEW_CHANNEL
    | hikari.Permissions.SEND_MESSAGES
    | hikari.Permissions.READ_MESSAGE_HISTORY
    | hikari.Permissions.ADD_REACTIONS
    | hikari.Permissions.ATTACH_FILES
)

type FakeHub = tuple[FakeConfigService, FakeGuildService, Hub]


class Screen:
    """What a message shows. A section's accessory is kept under the first line of its text without the markdown,
    such as `Status` for a section that starts with `### Status`."""

    def __init__(self, components: Sequence[hikari.api.ComponentBuilder]) -> None:
        (container,) = components
        self.payload, _ = container.build()
        self.accent = self.payload.get("accent_color")
        self.texts: list[str] = []
        self.buttons: dict[str, dict[str, Any]] = {}
        self.selects: dict[str, dict[str, Any]] = {}
        self.sections: dict[str, dict[str, Any]] = {}
        self.rows: list[list[str]] = []
        self.kinds: list[hikari.ComponentType] = []
        for child in self.payload["components"]:
            self.kinds.append(hikari.ComponentType(child["type"]))
            if child["type"] == hikari.ComponentType.TEXT_DISPLAY:
                self.texts.append(child["content"])
            elif child["type"] == hikari.ComponentType.SECTION:
                contents = [text["content"] for text in child["components"]]
                self.texts.extend(contents)
                self.sections[contents[0].partition("\n")[0].strip("*# ")] = child["accessory"]
            elif child["type"] == hikari.ComponentType.ACTION_ROW:
                self.rows.append([item.get("label") or item["placeholder"] for item in child["components"]])
                for item in child["components"]:
                    if item["type"] == hikari.ComponentType.BUTTON:
                        self.buttons[item["label"]] = item
                    else:
                        self.selects[item["placeholder"]] = item

    def switch(self, heading: str) -> tuple[str, dict[str, str] | None]:
        """The label and the emoji of the button beside the section headed `heading`."""
        button = self.sections[heading]
        return button["label"], button.get("emoji")

    @property
    def size(self) -> int:
        """The components Discord counts against its limit of 40, nested ones included."""
        return counted(self.payload)


class Modal:
    def __init__(self, interaction: NonCallableMagicMock) -> None:
        call = interaction.create_modal_response.await_args
        assert call is not None
        self.title, self.custom_id = call.args[:2]
        self.fields: list[dict[str, Any]] = []
        for row in call.kwargs["components"]:
            payload, _ = row.build()
            (field,) = payload["components"]
            self.fields.append(field)


def guild_emoji(
    app: hikari.GatewayBot, emoji_id: hikari.Snowflake, name: str, *, animated: bool = False
) -> hikari.KnownCustomEmoji:
    return hikari.KnownCustomEmoji(
        app=app,
        id=emoji_id,
        name=name,
        is_animated=animated,
        guild_id=GUILD,
        role_ids=[],
        user=None,
        is_colons_required=True,
        is_managed=False,
        is_available=True,
    )


def role(role_id: hikari.Snowflake, permissions: hikari.Permissions) -> hikari.Role:
    found = create_autospec(hikari.Role, instance=True)
    found.id = role_id
    found.permissions = permissions
    return found


def as_discord_sends(payload: Mapping[str, Any], ids: Iterator[int]) -> dict[str, Any]:
    # Discord numbers every component of a message it sends and names its emojis, and hikari reads both.
    found = {**payload, "id": next(ids)}
    if "emoji" in payload and "id" in payload["emoji"]:
        found["emoji"] = {**payload["emoji"], "name": ICON_NAMES[hikari.Snowflake(payload["emoji"]["id"])]}
    if "components" in payload:
        found["components"] = [as_discord_sends(child, ids) for child in payload["components"]]
    if "accessory" in payload:
        found["accessory"] = as_discord_sends(payload["accessory"], ids)
    return found


def counted(payload: Mapping[str, Any]) -> int:
    nested = [*payload.get("components", ()), *([payload["accessory"]] if "accessory" in payload else [])]
    return 1 + sum(counted(child) for child in nested)


class SettingsBot:
    """The settings extension on a bot whose application has the emojis `icons` names, all of `ICON_IDS` by default."""

    def __init__(self, hub: Hub, icons: Iterable[str] = ICON_IDS) -> None:
        self.catalog = Catalog.load(LOCALES, Path(starboard.__file__).parent / "locales")
        app = create_autospec(hikari.GatewayBot, instance=True)
        app.rest = self.rest = create_autospec(hikari.api.RESTClient, instance=True)
        app.cache = self.cache = create_autospec(hikari.api.Cache, instance=True)
        self.entities = hikari.impl.EntityFactoryImpl(app)
        app.event_manager = self.events = hikari.impl.EventManagerImpl(
            self.entities, hikari.impl.EventFactoryImpl(app), hikari.Intents.NONE
        )
        self.me = create_autospec(hikari.OwnUser, instance=True)
        self.me.id = ME
        self.me.display_avatar_url = hikari.URL(AVATAR)
        app.get_me.side_effect = lambda: self.me
        self.roles = {GUILD: role(GUILD, BOARD_PERMISSIONS)}
        self.cache.get_roles_view_for_guild.return_value = self.roles
        self.channel = create_autospec(hikari.GuildTextChannel, instance=True)
        self.channel.id = CHANNEL
        self.channel.name = "starboard"
        self.channel.permission_overwrites = {}
        self.cache.get_guild_channel.return_value = self.channel
        self.member = create_autospec(hikari.Member, instance=True)
        self.member.role_ids = [GUILD]
        self.cache.get_member.return_value = self.member
        self.guild = create_autospec(hikari.GatewayGuild, instance=True)
        self.guild.id = GUILD
        self.guild.name = "Starboard Test"
        self.guild.preferred_locale = hikari.Locale.DE
        self.guild.member_count = 12
        self.cache.get_guild.return_value = self.guild
        self.guild_emojis = {PARTY: guild_emoji(app, PARTY, "party")}
        self.cache.get_emoji.side_effect = self.guild_emojis.get
        self.rest.fetch_application_emojis.return_value = [
            hikari.KnownCustomEmoji(
                app=app,
                id=ICON_IDS[stem],
                name=ICON_NAMES[ICON_IDS[stem]],
                is_animated=False,
                guild_id=None,
                role_ids=[],
                user=None,
                is_colons_required=True,
                is_managed=False,
                is_available=True,
            )
            for stem in icons
        ]
        self.icons = ApplicationEmojis(self.rest)
        self.app: hikari.GatewayBot = app

        self.client = lightbulb.client_from_app(
            self.app, localization_provider=self.catalog.localization_provider, sync_commands=False
        )
        risa.client_from_lightbulb(self.client)
        self.reporter = create_autospec(GuildReporter, instance=True)
        mentions = create_autospec(CommandMentions, instance=True)
        mentions.mention.side_effect = "</{}:900>".format
        registry = self.client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
        registry.register_value(hikari.GatewayBot, self.app)
        registry.register_value(Catalog, self.catalog)
        registry.register_value(BotInfo, STARBOARD)
        registry.register_value(ConfigServiceStub, ConfigServiceStub(hub.channel))
        registry.register_value(GuildLanguages, GuildLanguages(hub))
        registry.register_value(GuildReporter, self.reporter)
        registry.register_value(CommandMentions, mentions)
        registry.register_value(ApplicationEmojis, self.icons)

    async def command(
        self, subcommand: str, *options: hikari.CommandInteractionOption, locale: hikari.Locale = hikari.Locale.EN_US
    ) -> Screen:
        interaction = self.interaction(subcommand, list(options), locale)
        await self.client.handle_interaction_create(interaction)
        answer = interaction.create_initial_response.await_args
        assert answer is not None
        assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        if answer.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_CREATE:
            answer = interaction.execute.await_args
            assert answer is not None
            assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        return Screen(answer.kwargs["components"])

    async def click(
        self, screen: Screen, name: str, *values: str, locale: hikari.Locale = hikari.Locale.EN_US
    ) -> NonCallableMagicMock:
        """Click the button labelled `name` or beside the section headed `name`, or pick `values` in the select menu
        with that placeholder."""
        interaction = create_autospec(hikari.ComponentInteraction, instance=True)
        interaction.custom_id = (screen.buttons.get(name) or screen.sections.get(name) or screen.selects[name])[
            "custom_id"
        ]
        interaction.values = values
        interaction.message = self.message_showing(screen)
        interaction.guild_id = GUILD
        interaction.get_guild.return_value = self.guild
        interaction.locale = locale
        self.rest.create_interaction_response.reset_mock()
        shard = create_autospec(hikari.api.GatewayShard, instance=True)
        await self.events.dispatch(
            hikari.ComponentInteractionCreateEvent(shard=shard, interaction=interaction), return_tasks=True
        )
        return interaction

    def updated_screen(self) -> Screen:
        call = self.rest.create_interaction_response.await_args
        assert call is not None
        assert call.args[2] == hikari.ResponseType.MESSAGE_UPDATE
        return Screen(call.kwargs["components"])

    def replied_screen(self) -> Screen:
        call = self.rest.create_interaction_response.await_args
        assert call is not None
        assert call.args[2] == hikari.ResponseType.MESSAGE_CREATE
        assert call.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        return Screen(call.kwargs["components"])

    async def submit(
        self, modal: Modal, *typed: str, locale: hikari.Locale = hikari.Locale.EN_US
    ) -> NonCallableMagicMock:
        interaction = create_autospec(hikari.ModalInteraction, instance=True)
        interaction.custom_id = modal.custom_id
        interaction.components = [
            hikari.ModalActionRowComponent(
                type=hikari.ComponentType.ACTION_ROW,
                id=index * 2 + 1,
                components=[
                    hikari.TextInputComponent(
                        type=hikari.ComponentType.TEXT_INPUT,
                        id=index * 2 + 2,
                        custom_id=field["custom_id"],
                        value=value,
                    )
                ],
            )
            for index, (field, value) in enumerate(zip(modal.fields, typed, strict=True))
        ]
        interaction.guild_id = GUILD
        interaction.get_guild.return_value = self.guild
        interaction.locale = locale
        shard = create_autospec(hikari.api.GatewayShard, instance=True)
        await self.events.dispatch(
            hikari.ModalInteractionCreateEvent(shard=shard, interaction=interaction), return_tasks=True
        )
        return interaction

    def message_showing(self, screen: Screen) -> hikari.Message:
        author = {"id": str(ME), "username": "LibreStarboard", "discriminator": "0", "avatar": None}
        return self.entities.deserialize_message(
            {
                "id": str(PANEL_MESSAGE),
                "channel_id": str(CHANNEL),
                "author": author,
                "content": "",
                "timestamp": "2026-12-02T12:00:00+00:00",
                "edited_timestamp": None,
                "tts": False,
                "attachments": [],
                "embeds": [],
                "pinned": False,
                "type": hikari.MessageType.DEFAULT,
                "flags": hikari.MessageFlag.EPHEMERAL | hikari.MessageFlag.IS_COMPONENTS_V2,
                "components": [as_discord_sends(screen.payload, count(1))],
            }
        )

    def interaction(
        self, subcommand: str, options: list[hikari.CommandInteractionOption], locale: hikari.Locale
    ) -> NonCallableMagicMock:
        interaction = create_autospec(hikari.CommandInteraction, instance=True)
        interaction.command_name = "settings"
        interaction.command_type = hikari.CommandType.SLASH
        interaction.options = [
            hikari.CommandInteractionOption(
                name=subcommand, type=hikari.OptionType.SUB_COMMAND, value=None, options=options
            )
        ]
        interaction.registered_guild_id = None
        interaction.guild_id = GUILD
        interaction.locale = locale
        resolved = create_autospec(hikari.ResolvedOptionData, instance=True)
        resolved.channels = {CHANNEL: self.channel}
        interaction.resolved = resolved
        return interaction


async def started_bot(hub: Hub, icons: Iterable[str] = ICON_IDS) -> SettingsBot:
    settings_bot = SettingsBot(hub, icons)
    await settings_bot.icons.load(ME)
    await settings_bot.client.load_extensions("starboard.ext.settings")
    await settings_bot.client.start()
    await settings_bot.events.dispatch(hikari.StartedEvent(app=settings_bot.app), return_tasks=True)
    return settings_bot


@pytest.fixture
async def hub() -> AsyncGenerator[FakeHub]:
    configs, guilds = FakeConfigService(), FakeGuildService()
    async with serving(configs, guilds) as connection:
        yield configs, guilds, connection


@pytest.fixture
async def bot(hub: FakeHub) -> AsyncGenerator[SettingsBot]:
    settings_bot = await started_bot(hub[2])
    yield settings_bot
    # Unloading drops the module, and importing it again would register its risa view a second time.
    await settings_bot.client.stop()


@pytest.fixture
async def bot_without_icons(hub: FakeHub) -> AsyncGenerator[SettingsBot]:
    """A bot whose application has none of its emojis, as before the first set-up step."""
    settings_bot = await started_bot(hub[2], icons=())
    yield settings_bot
    await settings_bot.client.stop()

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock, create_autospec

import hikari
import lightbulb
import pytest
import risa
from hub_fakes import FakeConfigService, FakeGuildService, serving
from librebots.kit import LOCALES, BotInfo, Catalog, CommandMentions, GuildLanguages, GuildReporter, Hub
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

import starboard

GUILD = hikari.Snowflake(100)
CHANNEL = hikari.Snowflake(200)
ME = hikari.Snowflake(300)
STARBOARD = BotInfo(
    name="LibreStarboard",
    hub_name="starboard",
    version="1.0.0",
    accent_color=0xEF9F27,
    source_url="https://github.com/libre-bots/starboard",
)
BOARD_PERMISSIONS = (
    hikari.Permissions.VIEW_CHANNEL
    | hikari.Permissions.SEND_MESSAGES
    | hikari.Permissions.READ_MESSAGE_HISTORY
    | hikari.Permissions.ADD_REACTIONS
    | hikari.Permissions.ATTACH_FILES
)

type FakeHub = tuple[FakeConfigService, FakeGuildService, Hub]


class Screen:
    def __init__(self, components: Sequence[hikari.api.ComponentBuilder]) -> None:
        (container,) = components
        payload, _ = container.build()
        self.accent = payload.get("accent_color")
        self.texts: list[str] = []
        self.buttons: dict[str, dict[str, Any]] = {}
        for child in payload["components"]:
            if child["type"] == hikari.ComponentType.TEXT_DISPLAY:
                self.texts.append(child["content"])
            elif child["type"] == hikari.ComponentType.ACTION_ROW:
                self.buttons.update({button["label"]: button for button in child["components"]})


class Modal:
    def __init__(self, interaction: NonCallableMagicMock) -> None:
        call = interaction.create_modal_response.await_args
        assert call is not None
        self.title, self.custom_id = call.args[:2]
        (row,) = call.kwargs["components"]
        payload, _ = row.build()
        (self.field,) = payload["components"]


def role(role_id: hikari.Snowflake, permissions: hikari.Permissions) -> hikari.Role:
    found = create_autospec(hikari.Role, instance=True)
    found.id = role_id
    found.permissions = permissions
    return found


class SettingsBot:
    def __init__(self, hub: Hub) -> None:
        self.catalog = Catalog.load(LOCALES, Path(starboard.__file__).parent / "locales")
        app = create_autospec(hikari.GatewayBot, instance=True)
        app.rest = self.rest = create_autospec(hikari.api.RESTClient, instance=True)
        app.cache = self.cache = create_autospec(hikari.api.Cache, instance=True)
        app.event_manager = self.events = hikari.impl.EventManagerImpl(
            hikari.impl.EntityFactoryImpl(app), hikari.impl.EventFactoryImpl(app), hikari.Intents.NONE
        )
        me = create_autospec(hikari.OwnUser, instance=True)
        me.id = ME
        app.get_me.return_value = me
        self.roles = {GUILD: role(GUILD, BOARD_PERMISSIONS)}
        self.cache.get_roles_view_for_guild.return_value = self.roles
        self.channel = create_autospec(hikari.GuildTextChannel, instance=True)
        self.channel.id = CHANNEL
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

    async def click(self, screen: Screen, label: str) -> NonCallableMagicMock:
        interaction = create_autospec(hikari.ComponentInteraction, instance=True)
        interaction.custom_id = screen.buttons[label]["custom_id"]
        interaction.guild_id = GUILD
        interaction.get_guild.return_value = self.guild
        interaction.locale = hikari.Locale.EN_US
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

    async def submit(self, modal: Modal, typed: str) -> NonCallableMagicMock:
        interaction = create_autospec(hikari.ModalInteraction, instance=True)
        interaction.custom_id = modal.custom_id
        text_input = hikari.TextInputComponent(
            type=hikari.ComponentType.TEXT_INPUT, id=2, custom_id=modal.field["custom_id"], value=typed
        )
        interaction.components = [
            hikari.ModalActionRowComponent(type=hikari.ComponentType.ACTION_ROW, id=1, components=[text_input])
        ]
        interaction.guild_id = GUILD
        interaction.get_guild.return_value = self.guild
        interaction.locale = hikari.Locale.EN_US
        shard = create_autospec(hikari.api.GatewayShard, instance=True)
        await self.events.dispatch(
            hikari.ModalInteractionCreateEvent(shard=shard, interaction=interaction), return_tasks=True
        )
        return interaction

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


@pytest.fixture
async def hub() -> AsyncGenerator[FakeHub]:
    configs, guilds = FakeConfigService(), FakeGuildService()
    async with serving(configs, guilds) as connection:
        yield configs, guilds, connection


@pytest.fixture
async def bot(hub: FakeHub) -> AsyncGenerator[SettingsBot]:
    settings_bot = SettingsBot(hub[2])
    await settings_bot.client.load_extensions("starboard.ext.settings")
    await settings_bot.client.start()
    await settings_bot.events.dispatch(hikari.StartedEvent(app=settings_bot.app), return_tasks=True)
    yield settings_bot
    # Unloading drops the module, and importing it again would register its risa view a second time.
    await settings_bot.client.stop()

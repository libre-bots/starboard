from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, create_autospec

import hikari
import lightbulb
import pytest
import risa
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import FakeConfigService, serving
from librebots.kit import LOCALES, BotInfo, Catalog, CommandMentions, GuildReporter
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    BoardEmoji,
    Config,
    Emoji,
    ResetSettingsRequest,
    SetEmojisRequest,
    Settings,
    UpdateSettingsRequest,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

import starboard

GUILD = hikari.Snowflake(100)
CHANNEL = hikari.Snowflake(200)
ME = hikari.Snowflake(300)
PARTY = hikari.Snowflake(400)
MODERATORS = hikari.Snowflake(500)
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
    def __init__(self, interaction: Any) -> None:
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


def overwrite(allow: hikari.Permissions, deny: hikari.Permissions) -> hikari.PermissionOverwrite:
    found = create_autospec(hikari.PermissionOverwrite, instance=True)
    found.allow = allow
    found.deny = deny
    return found


class Board:
    def __init__(self, configs: ConfigServiceStub) -> None:
        catalog = Catalog.load(LOCALES, Path(starboard.__file__).parent / "locales")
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
            self.app, localization_provider=catalog.localization_provider, sync_commands=False
        )
        risa.client_from_lightbulb(self.client)
        self.reporter = create_autospec(GuildReporter, instance=True)
        mentions = create_autospec(CommandMentions, instance=True)
        mentions.mention.side_effect = "</{}:900>".format
        registry = self.client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
        registry.register_value(hikari.GatewayBot, self.app)
        registry.register_value(Catalog, catalog)
        registry.register_value(BotInfo, STARBOARD)
        registry.register_value(ConfigServiceStub, configs)
        registry.register_value(GuildReporter, self.reporter)
        registry.register_value(CommandMentions, mentions)

    async def setup(
        self, emoji: str | None = None, required: int | None = None, locale: hikari.Locale = hikari.Locale.EN_US
    ) -> Screen:
        options = [
            hikari.CommandInteractionOption(name="channel", type=hikari.OptionType.CHANNEL, value=CHANNEL, options=None)
        ]
        if emoji is not None:
            options.append(
                hikari.CommandInteractionOption(name="emoji", type=hikari.OptionType.STRING, value=emoji, options=None)
            )
        if required is not None:
            options.append(
                hikari.CommandInteractionOption(
                    name="required", type=hikari.OptionType.INTEGER, value=required, options=None
                )
            )
        interaction = self.interaction("setup", options, locale)
        deferred: AsyncMock = interaction.create_initial_response
        answered: AsyncMock = interaction.execute
        await self.client.handle_interaction_create(interaction)
        deferral = deferred.await_args
        assert deferral is not None
        assert deferral.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_CREATE
        assert deferral.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        call = answered.await_args
        assert call is not None
        assert call.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        return Screen(call.kwargs["components"])

    async def reset(self) -> Screen:
        interaction = self.interaction("reset", [], hikari.Locale.EN_US)
        response: AsyncMock = interaction.create_initial_response
        await self.client.handle_interaction_create(interaction)
        call = response.await_args
        assert call is not None
        assert call.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
        return Screen(call.kwargs["components"])

    async def click(self, screen: Screen, label: str) -> Any:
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

    async def submit(self, modal: Modal, typed: str) -> Any:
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
    ) -> Any:
        interaction = create_autospec(hikari.CommandInteraction, instance=True)
        interaction.command_name = "starboard"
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
async def hub() -> AsyncGenerator[tuple[FakeConfigService, ConfigServiceStub]]:
    fake = FakeConfigService()
    async with serving(fake) as configs:
        yield fake, configs


@pytest.fixture
async def board(hub: tuple[FakeConfigService, ConfigServiceStub]) -> AsyncGenerator[Board]:
    board = Board(hub[1])
    await board.client.load_extensions("starboard.ext.board")
    await board.client.start()
    await board.events.dispatch(hikari.StartedEvent(app=board.app), return_tasks=True)
    yield board
    # Unloading drops the module, and importing it again would register its risa view a second time.
    await board.client.stop()


def stored_unicode(fake: FakeConfigService) -> list[str]:
    return [board_emoji.emoji.unicode for request in fake.emojis for board_emoji in request.emojis]


async def test_setup_turns_the_board_on(board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]) -> None:
    fake, _ = hub

    screen = await board.setup(emoji="⭐", required=5)

    assert fake.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=5),
            update_mask=FieldMask(paths=["enabled", "channel_id", "required"]),
        )
    ]
    assert fake.emojis == [
        SetEmojisRequest(guild_id=GUILD, emojis=[BoardEmoji(emoji=Emoji(unicode="⭐"), kind=EMOJI_KIND_UP)])
    ]
    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == ["### Starboard set up", "A message is posted to <#200> once it has 5 ⭐."]


async def test_setup_defaults_to_three_stars(board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]) -> None:
    fake, _ = hub

    screen = await board.setup(locale=hikari.Locale.DE)

    assert [request.settings.required for request in fake.updates] == [3]
    assert stored_unicode(fake) == ["⭐"]
    assert screen.texts == ["### Starboard eingerichtet", "Eine Nachricht kommt nach <#200>, sobald sie 3 ⭐ hat."]


@pytest.mark.parametrize(
    ("typed", "stored"), [("⭐\ufe0f", "⭐"), ("❤", "❤\ufe0f"), ("❤\ufe0f", "❤\ufe0f"), (" 👍🏽 ", "👍🏽")]
)
async def test_setup_stores_the_form_discord_uses(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub], typed: str, stored: str
) -> None:
    fake, _ = hub

    await board.setup(emoji=typed)

    assert stored_unicode(fake) == [stored]


async def test_setup_counts_an_emoji_of_this_server(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub

    screen = await board.setup(emoji="<:party:400>")

    board.rest.fetch_emoji.assert_awaited_once_with(GUILD, PARTY)
    assert [board_emoji.emoji.custom_id for request in fake.emojis for board_emoji in request.emojis] == [PARTY]
    assert screen.texts[1] == "A message is posted to <#200> once it has 3 <:party:400>."


@pytest.mark.parametrize("typed", ["star", "⭐⭐", "<:elsewhere:401>"])
async def test_setup_refuses_what_it_cannot_count(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub], typed: str
) -> None:
    fake, _ = hub
    board.rest.fetch_emoji.side_effect = hikari.NotFoundError(
        url="https://discord.com/api/v10/guilds/100/emojis/401", headers={}, raw_body=b""
    )

    screen = await board.setup(emoji=typed)

    assert screen.texts[0] == "### Not an emoji I can count"
    assert screen.accent == 0xE24B4A
    assert fake.updates == []
    assert fake.emojis == []


async def test_setup_names_the_permissions_it_misses(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    board.channel.permission_overwrites = {
        GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES),
        MODERATORS: overwrite(hikari.Permissions.ATTACH_FILES, hikari.Permissions.NONE),
    }

    screen = await board.setup()

    assert screen.texts == [
        "### Missing permissions",
        "In <#200> I still need these permissions: Add Reactions, Attach Files.",
    ]
    assert fake.updates == []


async def test_setup_follows_the_overwrites_of_its_roles(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    board.roles[MODERATORS] = role(MODERATORS, hikari.Permissions.NONE)
    board.member.role_ids = [GUILD, MODERATORS]
    board.channel.permission_overwrites = {
        GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES),
        MODERATORS: overwrite(
            hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES, hikari.Permissions.NONE
        ),
    }

    screen = await board.setup()

    assert screen.texts[0] == "### Starboard set up"
    assert len(fake.updates) == 1


async def test_setup_ignores_overwrites_as_administrator(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    board.roles[MODERATORS] = role(MODERATORS, hikari.Permissions.ADMINISTRATOR)
    board.member.role_ids = [MODERATORS]
    board.channel.permission_overwrites = {GUILD: overwrite(hikari.Permissions.NONE, BOARD_PERMISSIONS)}

    screen = await board.setup()

    assert screen.texts[0] == "### Starboard set up"


async def test_setup_reports_a_guild_the_hub_does_not_know(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    fake.unregistered.add(GUILD)

    screen = await board.setup()

    board.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert len(fake.updates) == 2
    assert len(fake.emojis) == 1
    assert screen.texts[0] == "### Starboard set up"


async def test_setup_explains_a_refused_setting(board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]) -> None:
    fake, _ = hub
    fake.refusal = "REASON_INVALID_THRESHOLD"

    screen = await board.setup()

    assert screen.texts == ["### Number not accepted", "The number of reactions must be between 1 and 1000."]
    assert fake.emojis == []


def a_board_in(fake: FakeConfigService) -> None:
    fake.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=3))


async def test_reset_says_when_there_is_no_board(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub

    screen = await board.reset()

    assert screen.texts == ["### Nothing to reset", "This server has no starboard to reset."]
    assert screen.buttons == {}
    assert fake.resets == []


async def test_reset_asks_for_the_server_name_before_it_deletes(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    a_board_in(fake)

    question = await board.reset()
    modal = Modal(await board.click(question, "Reset the starboard"))
    assert fake.resets == []
    submitted = await board.submit(modal, "  starboard TEST ")

    assert question.texts[0] == "### Reset the starboard?"
    assert question.texts[2] == "This can't be undone. Posts already on the board stay."
    assert question.accent == 0xE24B4A
    assert (modal.title, modal.field["placeholder"]) == ("Reset the starboard", "Starboard Test")
    assert fake.resets == [ResetSettingsRequest(guild_id=GUILD)]
    deferred = submitted.create_initial_response.await_args
    assert deferred is not None
    assert deferred.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_UPDATE
    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    assert Screen(edited.kwargs["components"]).texts == [
        "### Starboard reset",
        "The starboard is off and its settings are gone. Use </starboard setup:900> to set it up again.",
    ]


async def test_reset_keeps_the_board_when_the_name_does_not_match(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    a_board_in(fake)

    modal = Modal(await board.click(await board.reset(), "Reset the starboard"))
    submitted = await board.submit(modal, "Starboard")

    assert fake.resets == []
    answer = submitted.create_initial_response.await_args
    assert answer is not None
    assert answer.args[0] == hikari.ResponseType.MESSAGE_CREATE
    assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
    assert Screen(answer.kwargs["components"]).texts == [
        "### Nothing reset",
        "The name doesn't match this server's, so the starboard stays as it is.",
    ]


async def test_reset_does_not_claim_a_result_it_could_not_confirm(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    a_board_in(fake)
    fake.unavailable = True

    modal = Modal(await board.click(await board.reset(), "Reset the starboard"))
    submitted = await board.submit(modal, "Starboard Test")

    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    assert Screen(edited.kwargs["components"]).texts[0] == "### Reset not confirmed"


async def test_reset_keeps_the_board_when_cancelled(
    board: Board, hub: tuple[FakeConfigService, ConfigServiceStub]
) -> None:
    fake, _ = hub
    a_board_in(fake)

    await board.click(await board.reset(), "Cancel")

    assert fake.resets == []
    assert board.updated_screen().texts == ["### Starboard kept", "Nothing changed."]

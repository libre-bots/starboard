from __future__ import annotations

from unittest.mock import create_autospec

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import FakeConfigService
from librebots.starboard.v1.starboard_pb2 import Config, Settings, UpdateSettingsRequest
from settings_bot import (
    BOARD_HEADER,
    BOARD_ICON,
    BOARD_PERMISSIONS,
    BUTTON_ICONS,
    CHANNEL,
    ERROR_ICON,
    GUILD,
    OFF_SWITCH,
    ON_SWITCH,
    STARBOARD,
    WARNING_ICON,
    FakeHub,
    SettingsBot,
    role,
)

MODERATORS = hikari.Snowflake(500)
CHOSEN_CHANNEL = hikari.CommandInteractionOption(
    name="channel", type=hikari.OptionType.CHANNEL, value=CHANNEL, options=None
)
ON = hikari.CommandInteractionOption(name="active", type=hikari.OptionType.BOOLEAN, value=True, options=None)
OFF = hikari.CommandInteractionOption(name="active", type=hikari.OptionType.BOOLEAN, value=False, options=None)
ALL_FIVE = "View Channel, Send Messages, Read Message History, Add Reactions, Attach Files"
BOARD_CHANNEL = "### Channel"
NO_BOARD_CHANNEL = "### Channel\nNo channel yet\n-# Choose one in the menu below."
STATUS = "### Status"
PERMISSIONS_HINT = "-# Give them to me in the channel's settings, or choose another channel."


def overwrite(allow: hikari.Permissions, deny: hikari.Permissions) -> hikari.PermissionOverwrite:
    found = create_autospec(hikari.PermissionOverwrite, instance=True)
    found.allow = allow
    found.deny = deny
    return found


def a_board_in(configs: FakeConfigService, *, enabled: bool) -> None:
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, enabled=enabled, channel_id=CHANNEL, required=3))


async def test_board_shows_its_page_without_options(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=True)

    screen = await bot.command("board")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == ON_SWITCH
    assert configs.updates == []


async def test_board_page_speaks_the_callers_language(bot: SettingsBot) -> None:
    screen = await bot.command("board", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {BOARD_ICON} Board\n-# Wohin die Nachrichten mit Sternen kommen und ob das Board an ist.",
        "### Kanal\nNoch kein Kanal\n-# Wähle einen im Menü darunter.",
        "### Status",
    ]
    assert screen.switch("Status") == ("Aus", BUTTON_ICONS["toggle_off"])


async def test_board_sets_the_channel(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("board", CHOSEN_CHANNEL)

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, channel_id=CHANNEL), update_mask=FieldMask(paths=["channel_id"])
        )
    ]
    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == OFF_SWITCH


@pytest.mark.parametrize(
    ("options", "stored", "written", "paths"),
    [
        ([ON], True, Settings(guild_id=GUILD, enabled=True), ["enabled"]),
        (
            [CHOSEN_CHANNEL, ON],
            False,
            Settings(guild_id=GUILD, channel_id=CHANNEL, enabled=True),
            ["channel_id", "enabled"],
        ),
    ],
    ids=["stored-channel", "new-channel"],
)
async def test_board_switches_on(
    bot: SettingsBot,
    hub: FakeHub,
    options: list[hikari.CommandInteractionOption],
    stored: bool,
    written: Settings,
    paths: list[str],
) -> None:
    configs, _, _ = hub
    if stored:
        a_board_in(configs, enabled=False)

    screen = await bot.command("board", *options)

    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=paths))]
    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == ON_SWITCH


async def test_board_cannot_switch_on_without_a_channel(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("board", ON)

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} No board channel",
        "The board needs a channel before it can switch on.",
        "-# Choose one with the channel option.",
    ]
    assert configs.updates == []


@pytest.mark.parametrize(("options", "stored"), [([CHOSEN_CHANNEL], False), ([ON], True)], ids=["channel", "active"])
async def test_board_names_the_missing_permissions(
    bot: SettingsBot, hub: FakeHub, options: list[hikari.CommandInteractionOption], stored: bool
) -> None:
    configs, _, _ = hub
    if stored:
        a_board_in(configs, enabled=False)
    bot.channel.permission_overwrites = {
        GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES)
    }

    screen = await bot.command("board", *options)

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Missing permissions",
        "In <#200> I still need these permissions: Add Reactions, Attach Files.",
        PERMISSIONS_HINT,
    ]
    assert configs.updates == []


async def test_board_page_warns_about_lost_permissions(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=True)
    bot.channel.permission_overwrites = {GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.SEND_MESSAGES)}

    screen = await bot.command("board")

    assert screen.texts == [
        BOARD_HEADER,
        BOARD_CHANNEL,
        f"> {WARNING_ICON} **I'm missing permissions in <#200>**\n> Send Messages",
        STATUS,
    ]
    assert screen.switch("Status") == ON_SWITCH


async def test_board_switches_off_without_checks(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=True)
    bot.channel.permission_overwrites = {GUILD: overwrite(hikari.Permissions.NONE, BOARD_PERMISSIONS)}

    screen = await bot.command("board", OFF)

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, enabled=False), update_mask=FieldMask(paths=["enabled"])
        )
    ]
    assert screen.texts == [
        BOARD_HEADER,
        BOARD_CHANNEL,
        f"> {WARNING_ICON} **I'm missing permissions in <#200>**\n> {ALL_FIVE}",
        STATUS,
    ]
    assert screen.switch("Status") == OFF_SWITCH


async def test_board_page_warns_when_the_board_channel_is_gone(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=True)
    bot.cache.get_guild_channel.return_value = None

    screen = await bot.command("board")

    assert screen.texts == [
        BOARD_HEADER,
        "### Channel\n### <#200>",
        f"> {WARNING_ICON} **I'm missing permissions in <#200>**\n> {ALL_FIVE}",
        STATUS,
    ]
    assert screen.switch("Status") == ON_SWITCH


async def test_board_switches_off_when_the_board_channel_is_gone(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=True)
    bot.cache.get_guild_channel.return_value = None

    screen = await bot.command("board", OFF)

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, enabled=False), update_mask=FieldMask(paths=["enabled"])
        )
    ]
    assert screen.texts == [
        BOARD_HEADER,
        "### Channel\n### <#200>",
        f"> {WARNING_ICON} **I'm missing permissions in <#200>**\n> {ALL_FIVE}",
        STATUS,
    ]
    assert screen.switch("Status") == OFF_SWITCH


async def test_board_refuses_switching_on_when_the_board_channel_is_gone(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    a_board_in(configs, enabled=False)
    bot.cache.get_guild_channel.return_value = None

    screen = await bot.command("board", ON)

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Missing permissions",
        f"In <#200> I still need these permissions: {ALL_FIVE}.",
        PERMISSIONS_HINT,
    ]
    assert configs.updates == []


async def test_a_write_reports_an_unknown_guild_and_tries_again(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.unregistered.add(GUILD)

    screen = await bot.command("board", CHOSEN_CHANNEL)

    bot.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert len(configs.updates) == 2
    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == OFF_SWITCH


async def test_the_page_reports_an_unknown_guild_and_tries_again(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.unregistered.add(GUILD)

    screen = await bot.command("board")

    bot.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert screen.texts == [BOARD_HEADER, NO_BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == OFF_SWITCH


@pytest.mark.parametrize(
    ("reason", "texts"),
    [
        (
            "REASON_INVALID_SETTING",
            [
                f"### {ERROR_ICON} Setting not accepted",
                "The starboard doesn't take one of these values.",
                "-# Change it and try again.",
            ],
        ),
        (
            "REASON_LIMIT_REACHED",
            [
                f"### {ERROR_ICON} Too many",
                "That's more than the starboard can hold: at most 10 emojis in all.",
                "-# Choose fewer.",
            ],
        ),
    ],
)
async def test_board_explains_a_refused_setting(bot: SettingsBot, hub: FakeHub, reason: str, texts: list[str]) -> None:
    configs, _, _ = hub
    configs.refusal = reason

    screen = await bot.command("board", CHOSEN_CHANNEL)

    assert screen.accent == 0xE24B4A
    assert screen.texts == texts


async def test_board_ignores_overwrites_of_roles_it_lacks(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.channel.permission_overwrites = {
        GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES),
        MODERATORS: overwrite(hikari.Permissions.ATTACH_FILES, hikari.Permissions.NONE),
    }

    screen = await bot.command("board", CHOSEN_CHANNEL)

    assert screen.texts == [
        f"### {ERROR_ICON} Missing permissions",
        "In <#200> I still need these permissions: Add Reactions, Attach Files.",
        PERMISSIONS_HINT,
    ]
    assert configs.updates == []


async def test_board_follows_the_overwrites_of_its_roles(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.roles[MODERATORS] = role(MODERATORS, hikari.Permissions.NONE)
    bot.member.role_ids = [GUILD, MODERATORS]
    bot.channel.permission_overwrites = {
        GUILD: overwrite(hikari.Permissions.NONE, hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES),
        MODERATORS: overwrite(
            hikari.Permissions.ADD_REACTIONS | hikari.Permissions.ATTACH_FILES, hikari.Permissions.NONE
        ),
    }

    screen = await bot.command("board", CHOSEN_CHANNEL)

    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == OFF_SWITCH
    assert len(configs.updates) == 1


async def test_board_ignores_overwrites_as_administrator(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.roles[MODERATORS] = role(MODERATORS, hikari.Permissions.ADMINISTRATOR)
    bot.member.role_ids = [MODERATORS]
    bot.channel.permission_overwrites = {GUILD: overwrite(hikari.Permissions.NONE, BOARD_PERMISSIONS)}

    screen = await bot.command("board", CHOSEN_CHANNEL)

    assert screen.texts == [BOARD_HEADER, BOARD_CHANNEL, STATUS]
    assert screen.switch("Status") == OFF_SWITCH
    assert len(configs.updates) == 1

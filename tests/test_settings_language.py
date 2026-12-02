from __future__ import annotations

import hikari
import lightbulb
from settings_bot import GUILD, FakeHub, SettingsBot


async def test_language_is_a_settings_subcommand(bot: SettingsBot) -> None:
    (settings,) = [command for command in bot.client.registered_commands if isinstance(command, lightbulb.Group)]

    built = await settings.as_command_builder(hikari.Locale.EN_US, bot.catalog.localization_provider)

    assert isinstance(built, hikari.api.SlashCommandBuilder)
    assert built.name == "settings"
    assert "language" in [option.name for option in built.options]


async def test_language_changes_the_server_language(bot: SettingsBot, hub: FakeHub) -> None:
    _, guilds, _ = hub
    guilds.locales[GUILD] = "en-US"

    screen = await bot.command(
        "language",
        hikari.CommandInteractionOption(name="language", type=hikari.OptionType.STRING, value="de", options=None),
    )

    assert guilds.locales[GUILD] == "de"
    assert screen.accent == 0xEF9F27
    assert screen.texts == ["### Language changed", "LibreStarboard now writes in Deutsch on this server."]

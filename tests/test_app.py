from __future__ import annotations

import hikari
import lightbulb
from librebots.kit import Config

from starboard.app import EXTENSIONS, build_bot


async def test_the_commands_and_guild_reporting_are_loaded(config: Config) -> None:
    bot, client, _ = build_bot(config, sync_commands=False)

    await client.load_extensions(*EXTENSIONS)

    commands = client.registered_commands
    assert {command.__module__ for command in commands if not isinstance(command, lightbulb.Group)} == {
        "librebots.kit.ext.info",
        "librebots.kit.ext.privacy",
    }
    assert [group.extension for group in commands if isinstance(group, lightbulb.Group)] == ["starboard.ext.settings"]
    assert bot.event_manager.get_listeners(hikari.GuildJoinEvent)
    assert bot.event_manager.get_listeners(hikari.GuildLeaveEvent)


async def test_the_settings_group_is_named_in_english_and_german(config: Config) -> None:
    _, client, catalog = build_bot(config, sync_commands=False)
    await client.load_extensions(*EXTENSIONS)
    (settings,) = [command for command in client.registered_commands if isinstance(command, lightbulb.Group)]

    built = await settings.as_command_builder(hikari.Locale.EN_US, catalog.localization_provider)

    assert isinstance(built, hikari.api.SlashCommandBuilder)
    subcommands = {option.name: option for option in built.options}
    assert (built.name, built.name_localizations[hikari.Locale.DE]) == ("settings", "einstellungen")
    assert subcommands["reset"].name_localizations[hikari.Locale.DE] == "zurücksetzen"
    board_options = {option.name: option for option in subcommands["board"].options or ()}
    assert {name: option.name_localizations[hikari.Locale.DE] for name, option in board_options.items()} == {
        "channel": "kanal",
        "active": "aktiv",
    }
    for named in (built, *subcommands.values(), *board_options.values()):
        assert set(named.description_localizations) == {hikari.Locale.EN_US, hikari.Locale.DE}


def test_the_texts_load_in_english_and_german(config: Config) -> None:
    _, _, catalog = build_bot(config, sync_commands=False)

    assert {str(locale) for locale in catalog.locales} == {"en-US", "de"}
    assert catalog.text("de", "bot-description")
    for category in ("settings", "emojis", "tiers", "entries", "message-flags", "post-deletions"):
        assert catalog.text("de", f"privacy-category-starboard-{category}", count=2)

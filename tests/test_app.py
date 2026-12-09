from __future__ import annotations

from pathlib import Path

import hikari
import lightbulb
from fluent.syntax import ast, parse
from librebots.kit import Config

import starboard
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


async def test_the_bot_follows_reactions_messages_channels_and_emojis(config: Config) -> None:
    bot, client, _ = build_bot(config, sync_commands=False)

    await client.load_extensions(*EXTENSIONS)

    assert bot.intents == (
        hikari.Intents.GUILDS
        | hikari.Intents.GUILD_EMOJIS
        | hikari.Intents.GUILD_MESSAGES
        | hikari.Intents.GUILD_MESSAGE_REACTIONS
        | hikari.Intents.MESSAGE_CONTENT
    )
    for event in (
        hikari.GuildReactionAddEvent,
        hikari.GuildReactionDeleteEvent,
        hikari.GuildReactionDeleteEmojiEvent,
        hikari.GuildReactionDeleteAllEvent,
        hikari.GuildMessageUpdateEvent,
        hikari.GuildMessageDeleteEvent,
        hikari.GuildBulkMessageDeleteEvent,
        hikari.GuildChannelDeleteEvent,
    ):
        assert bot.event_manager.get_listeners(event), event


async def test_the_settings_group_is_named_in_english_and_german(config: Config) -> None:
    _, client, catalog = build_bot(config, sync_commands=False)
    await client.load_extensions(*EXTENSIONS)
    (settings,) = [command for command in client.registered_commands if isinstance(command, lightbulb.Group)]

    built = await settings.as_command_builder(hikari.Locale.EN_US, catalog.localization_provider)

    assert isinstance(built, hikari.api.SlashCommandBuilder)
    subcommands = {option.name: option for option in built.options}
    assert (built.name, built.name_localizations[hikari.Locale.DE]) == ("settings", "einstellungen")
    assert subcommands["reset"].name_localizations[hikari.Locale.DE] == "zurücksetzen"
    assert subcommands["overview"].name_localizations[hikari.Locale.DE] == "übersicht"
    assert subcommands["behaviour"].name_localizations[hikari.Locale.DE] == "verhalten"
    assert subcommands["post"].name_localizations[hikari.Locale.DE] == "post"
    assert subcommands["tiers"].name_localizations[hikari.Locale.DE] == "stufen"
    assert all(len(option.description) <= 100 for option in subcommands.values())
    board_options = {option.name: option for option in subcommands["board"].options or ()}
    assert {name: option.name_localizations[hikari.Locale.DE] for name, option in board_options.items()} == {
        "channel": "kanal",
        "active": "aktiv",
    }
    counting_options = {option.name: option for option in subcommands["counting"].options or ()}
    assert subcommands["counting"].name_localizations[hikari.Locale.DE] == "zählen"
    assert {
        name: (option.name_localizations[hikari.Locale.DE], option.min_value, option.max_value)
        for name, option in counting_options.items()
    } == {
        "required": ("anzahl", 1, 1000),
        "remove-at": ("entfernen-ab", 0, 999),
        "own-reactions": ("eigene-reaktionen", None, None),
        "bot-messages": ("bot-nachrichten", None, None),
    }
    emojis_options = {option.name: option for option in subcommands["emojis"].options or ()}
    assert subcommands["emojis"].name_localizations[hikari.Locale.DE] == "emojis"
    assert {name: option.name_localizations[hikari.Locale.DE] for name, option in emojis_options.items()} == {
        "plus": "plus",
        "minus": "minus",
    }
    for named in (
        built,
        *subcommands.values(),
        *board_options.values(),
        *counting_options.values(),
        *emojis_options.values(),
    ):
        assert set(named.description_localizations) == {hikari.Locale.EN_US, hikari.Locale.DE}


async def test_the_emoji_options_take_at_most_600_characters(config: Config) -> None:
    _, client, catalog = build_bot(config, sync_commands=False)
    await client.load_extensions(*EXTENSIONS)
    (settings,) = [command for command in client.registered_commands if isinstance(command, lightbulb.Group)]

    built = await settings.as_command_builder(hikari.Locale.EN_US, catalog.localization_provider)

    assert isinstance(built, hikari.api.SlashCommandBuilder)
    (emojis,) = [option for option in built.options if option.name == "emojis"]
    assert {option.name: option.max_length for option in emojis.options or ()} == {"plus": 600, "minus": 600}


def test_the_texts_load_in_english_and_german(config: Config) -> None:
    _, _, catalog = build_bot(config, sync_commands=False)

    assert {str(locale) for locale in catalog.locales} == {"en-US", "de"}
    assert catalog.text("de", "bot-description")
    for category in ("settings", "emojis", "tiers", "entries", "message-flags", "post-deletions"):
        assert catalog.text("de", f"privacy-category-starboard-{category}", count=2)


def test_the_english_and_german_texts_have_the_same_keys() -> None:
    locales = Path(starboard.__file__).parent / "locales"
    keys = {
        language: {
            key
            for entry in parse((locales / language / "starboard.ftl").read_text(encoding="utf-8")).body
            if isinstance(entry, ast.Message)
            for key in (entry.id.name, *(f"{entry.id.name}.{attribute.id.name}" for attribute in entry.attributes))
        }
        for language in ("en-US", "de")
    }

    assert keys["de"] == keys["en-US"]

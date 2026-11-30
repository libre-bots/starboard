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
    assert [group.extension for group in commands if isinstance(group, lightbulb.Group)] == ["starboard.ext.board"]
    assert bot.event_manager.get_listeners(hikari.GuildJoinEvent)
    assert bot.event_manager.get_listeners(hikari.GuildLeaveEvent)


def test_the_texts_load_in_english_and_german(config: Config) -> None:
    _, _, catalog = build_bot(config, sync_commands=False)

    assert {str(locale) for locale in catalog.locales} == {"en-US", "de"}
    assert catalog.text("de", "bot-description")
    for category in ("settings", "emojis", "tiers", "entries", "message-flags", "post-deletions"):
        assert catalog.text("de", f"privacy-category-starboard-{category}", count=2)

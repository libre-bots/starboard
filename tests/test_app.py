from __future__ import annotations

import hikari
from librebots.kit import Config

from starboard.app import EXTENSIONS, build_bot


async def test_info_privacy_and_guild_reporting_are_loaded(config: Config) -> None:
    bot, client, _ = build_bot(config, sync_commands=False)

    await client.load_extensions(*EXTENSIONS)

    assert {command.__module__ for command in client.registered_commands} == {
        "librebots.kit.ext.info",
        "librebots.kit.ext.privacy",
    }
    assert bot.event_manager.get_listeners(hikari.GuildJoinEvent)
    assert bot.event_manager.get_listeners(hikari.GuildLeaveEvent)


def test_the_texts_load_in_english_and_german(config: Config) -> None:
    _, _, catalog = build_bot(config, sync_commands=False)

    assert {str(locale) for locale in catalog.locales} == {"en-US", "de"}
    assert catalog.text("de", "bot-description")
    for category in ("settings", "emojis", "tiers", "entries", "message-flags", "post-deletions"):
        assert catalog.text("de", f"privacy-category-starboard-{category}", count=2)

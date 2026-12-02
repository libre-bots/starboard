from __future__ import annotations

import asyncio
import logging
import re
import sys
from importlib.metadata import version

import hikari
import lightbulb
from librebots.kit import (
    ApplicationEmojis,
    BotInfo,
    Catalog,
    CommandMentions,
    Config,
    ConfigError,
    GuildLanguages,
    GuildReporter,
    Hub,
    HubError,
    Privacy,
    connect_hub,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

from starboard.app import EMOJIS, EXTENSIONS, build_bot
from starboard.config_cache import ConfigCache

HUB_TIMEOUT = 60

_LOGGER = logging.getLogger("starboard")


def main(argv: list[str]) -> int:
    # Release candidates are tagged 1.2.3-rc.4, which the package metadata spells 1.2.3rc4.
    release = re.sub(r"rc(\d+)$", r"-rc.\1", version("librebots-starboard"))
    if argv == ["version"]:
        print(release)
        return 0
    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f"The configuration is not valid: {exc}", file=sys.stderr)
        return 1

    bot, client, catalog = build_bot(config, sync_commands=False)
    # hikari only logs what a start-up listener raises, so the hub is connected first, on the loop hikari will run on.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        hub = loop.run_until_complete(connect_hub(config, shards=bot, timeout=HUB_TIMEOUT))
    except HubError as exc:
        _LOGGER.error("Not starting, because the hub cannot be used: %s", exc)
        loop.close()
        return 1

    privacy = Privacy(hub)
    languages = GuildLanguages(hub)
    configs = ConfigServiceStub(hub.channel)
    config_cache = ConfigCache(configs)
    emojis = ApplicationEmojis(bot.rest)
    registry = client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
    registry.register_value(Config, config)
    registry.register_value(Catalog, catalog)
    registry.register_value(Hub, hub)
    registry.register_value(GuildReporter, GuildReporter(hub))
    registry.register_value(GuildLanguages, languages)
    registry.register_value(Privacy, privacy)
    registry.register_value(CommandMentions, CommandMentions(bot.rest))
    registry.register_value(ConfigServiceStub, configs)
    registry.register_value(ConfigCache, config_cache)
    registry.register_value(ApplicationEmojis, emojis)
    registry.register_value(
        BotInfo,
        BotInfo(
            name="LibreStarboard",
            hub_name="starboard",
            version=release,
            accent_color=0xEF9F27,
            source_url="https://github.com/libre-bots/starboard",
        ),
    )
    loop.run_until_complete(client.load_extensions(*EXTENSIONS))

    async def load_emojis(_: hikari.StartingEvent) -> None:
        await emojis.load(await bot.rest.fetch_application(), EMOJIS)

    async def follow_hub_changes(_: hikari.StartedEvent) -> None:
        config_cache.start(bot.shards.keys(), bot.shard_count)
        languages.start(bot.shards.keys(), bot.shard_count)

    async def close_hub(_: hikari.StoppingEvent) -> None:
        await config_cache.close()
        await languages.close()
        await privacy.close()
        await hub.close()

    # hikari awaits StartingEvent listeners before the shards connect, so the emojis are there for the first click.
    bot.subscribe(hikari.StartingEvent, load_emojis)
    bot.subscribe(hikari.StartedEvent, client.start)
    bot.subscribe(hikari.StartedEvent, follow_hub_changes)
    bot.subscribe(hikari.StoppingEvent, close_hub)
    bot.run(shard_ids=config.shard_ids, shard_count=config.shard_count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

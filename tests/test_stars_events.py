from __future__ import annotations

import logging
from unittest.mock import create_autospec

import hikari
import lightbulb
import pytest
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_UP, BoardEmoji, Emoji, Entry, GetEntryRequest, Post
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub
from stars_bot import BOARD, CHANNEL, GUILD, ME, ORIGINAL, Discord, Engine, StarsHub, board_config, user

from starboard.app import INTENTS
from starboard.config_cache import ConfigCache
from starboard.ext.stars.events import hand_reaction_to_its_message
from starboard.ext.stars.tasks import MessageTasks, StarsChanged

POST = 600
BOB = 1
STARRED = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)


def added(
    discord: Discord,
    channel_id: int = CHANNEL,
    message_id: int = ORIGINAL,
    emoji: str = "⭐",
    emoji_id: int | None = None,
    user_id: int = BOB,
    bot: bool = False,
) -> hikari.GuildReactionAddEvent:
    member = create_autospec(hikari.Member, instance=True)
    member.user = discord.entities.deserialize_user(user(user_id, "someone", bot=bot))
    member.guild_id = hikari.Snowflake(GUILD)
    member.is_bot = bot
    return hikari.GuildReactionAddEvent(
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        member=member,
        channel_id=hikari.Snowflake(channel_id),
        message_id=hikari.Snowflake(message_id),
        emoji_name=emoji,
        emoji_id=None if emoji_id is None else hikari.Snowflake(emoji_id),
        is_animated=False,
        is_burst=False,
        burst_colors=[],
    )


def removed(
    discord: Discord, channel_id: int = CHANNEL, message_id: int = ORIGINAL, user_id: int = BOB
) -> hikari.GuildReactionDeleteEvent:
    return hikari.GuildReactionDeleteEvent(
        app=discord.bot,
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        user_id=hikari.Snowflake(user_id),
        guild_id=hikari.Snowflake(GUILD),
        channel_id=hikari.Snowflake(channel_id),
        message_id=hikari.Snowflake(message_id),
        emoji_name="⭐",
        emoji_id=None,
        is_burst=False,
    )


class Routing:
    def __init__(self, engine: Engine, discord: Discord) -> None:
        self.engine, self.discord = engine, discord
        self.tasks = create_autospec(MessageTasks, instance=True)

    async def hand(self, event: hikari.GuildReactionAddEvent | hikari.GuildReactionDeleteEvent) -> list[StarsChanged]:
        await hand_reaction_to_its_message(
            event, self.discord.bot, self.engine.config_cache, self.engine.entries, self.tasks
        )
        return [handed.args[0] for handed in self.tasks.hand_over.call_args_list]


@pytest.fixture
def routing(engine: Engine, discord: Discord) -> Routing:
    return Routing(engine, discord)


async def test_a_star_added_or_removed_goes_to_its_message(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand(added(discord)) == [STARRED]
    assert await routing.hand(removed(discord)) == [STARRED, STARRED]
    assert entries.lookups == []


async def test_a_reaction_with_another_emoji_is_dropped(routing: Routing, discord: Discord) -> None:
    assert await routing.hand(added(discord, emoji="🎉")) == []


async def test_a_custom_board_emoji_counts_by_its_id(routing: Routing, engine: Engine, discord: Discord) -> None:
    engine.configs[GUILD].emojis.append(BoardEmoji(emoji=Emoji(custom_id=900), kind=EMOJI_KIND_UP))

    assert await routing.hand(added(discord, emoji="other_name", emoji_id=901)) == []
    assert await routing.hand(added(discord, emoji="party", emoji_id=900)) == [STARRED]


@pytest.mark.parametrize("settings", [{"enabled": False}, {"channel_id": 0}])
async def test_a_reaction_without_an_enabled_board_is_dropped(
    routing: Routing, engine: Engine, discord: Discord, settings: dict[str, object]
) -> None:
    engine.configs[GUILD] = board_config(**settings)

    assert await routing.hand(added(discord)) == []


async def test_a_reaction_in_a_guild_without_a_config_is_dropped(
    routing: Routing, engine: Engine, discord: Discord
) -> None:
    del engine.configs[GUILD]

    assert await routing.hand(added(discord)) == []


async def test_reactions_of_bots_are_dropped(routing: Routing, discord: Discord) -> None:
    assert await routing.hand(added(discord, user_id=ME, bot=True)) == []
    assert await routing.hand(added(discord, user_id=4, bot=True)) == []
    assert await routing.hand(removed(discord, user_id=ME)) == []


async def test_a_reaction_on_a_post_goes_to_the_original(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(
        Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, post=Post(channel_id=BOARD, message_id=POST))
    )

    assert await routing.hand(added(discord, BOARD, POST)) == [STARRED]
    assert await routing.hand(removed(discord, BOARD, POST)) == [STARRED, STARRED]
    assert entries.lookups == [GetEntryRequest(guild_id=GUILD, message_id=POST)] * 2


async def test_a_reaction_on_another_message_in_the_board_channel_is_dropped(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand(added(discord, BOARD, 601)) == []
    assert entries.lookups == [GetEntryRequest(guild_id=GUILD, message_id=601)]


async def test_a_reaction_in_the_board_channel_is_dropped_when_the_hub_fails(
    routing: Routing, discord: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.broken = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.events"):
        assert await routing.hand(added(discord, BOARD, POST)) == []
    assert f"Dropped a reaction on message {POST} in the board channel of guild {GUILD}" in caplog.text


async def test_the_extension_hands_reactions_over_through_its_listeners(engine: Engine, discord: Discord) -> None:
    app: hikari.GatewayBot = discord.bot
    events = hikari.impl.EventManagerImpl(discord.entities, hikari.impl.EventFactoryImpl(app), INTENTS)
    discord.bot.event_manager = events
    client = lightbulb.client_from_app(app, sync_commands=False)
    tasks = create_autospec(MessageTasks, instance=True)
    registry = client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
    registry.register_value(ConfigCache, engine.config_cache)
    registry.register_value(EntryServiceStub, engine.entries)
    registry.register_value(MessageTasks, tasks)
    await client.load_extensions("starboard.ext.stars")

    await events.dispatch(added(discord), return_tasks=True)
    await events.dispatch(removed(discord), return_tasks=True)

    assert [handed.args[0] for handed in tasks.hand_over.call_args_list] == [STARRED, STARRED]
    await client.unload_extensions("starboard.ext.stars")

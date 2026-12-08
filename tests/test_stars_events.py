from __future__ import annotations

import logging
from unittest.mock import create_autospec

import hikari
import lightbulb
import pytest
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_UP, BoardEmoji, Emoji, Entry, GetEntryRequest, Post
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub, EntryServiceStub
from stars_bot import (
    AUTHOR,
    BOARD,
    CHANNEL,
    GUILD,
    ME,
    ORIGINAL,
    Discord,
    Engine,
    StarsHub,
    board_config,
    message,
    user,
)

from starboard.app import INTENTS
from starboard.config_cache import ConfigCache
from starboard.ext.stars.events import (
    ReactionEvent,
    hand_deletion_to_its_message,
    hand_edit_to_its_message,
    hand_reaction_to_its_message,
)
from starboard.ext.stars.tasks import (
    Edited,
    MessageEvent,
    MessageTasks,
    OriginalDeleted,
    PostDeleted,
    StarsChanged,
)

POST = 600
BOB = 1
STARRED = StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
EDITED = Edited(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
DELETED = OriginalDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL)
POST_DELETED = PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=POST)
WITH_POST = Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, post=Post(channel_id=BOARD, message_id=POST))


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


def emoji_removed(
    discord: Discord, channel_id: int = CHANNEL, message_id: int = ORIGINAL, emoji: str = "⭐"
) -> hikari.GuildReactionDeleteEmojiEvent:
    return hikari.GuildReactionDeleteEmojiEvent(
        app=discord.bot,
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        guild_id=hikari.Snowflake(GUILD),
        channel_id=hikari.Snowflake(channel_id),
        message_id=hikari.Snowflake(message_id),
        emoji_name=emoji,
        emoji_id=None,
    )


def all_removed(
    discord: Discord, channel_id: int = CHANNEL, message_id: int = ORIGINAL
) -> hikari.GuildReactionDeleteAllEvent:
    return hikari.GuildReactionDeleteAllEvent(
        app=discord.bot,
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        guild_id=hikari.Snowflake(GUILD),
        channel_id=hikari.Snowflake(channel_id),
        message_id=hikari.Snowflake(message_id),
    )


def edited(
    discord: Discord, channel_id: int = CHANNEL, message_id: int = ORIGINAL, author_id: int = AUTHOR
) -> hikari.GuildMessageUpdateEvent:
    payload = message(message_id, channel_id, user(author_id), "Look at this, edited", guild_id=str(GUILD))
    return hikari.GuildMessageUpdateEvent(
        old_message=None,
        message=discord.entities.deserialize_partial_message(payload),
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
    )


def deleted(discord: Discord, channel_id: int = CHANNEL, message_id: int = ORIGINAL) -> hikari.GuildMessageDeleteEvent:
    return hikari.GuildMessageDeleteEvent(
        app=discord.bot,
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        channel_id=hikari.Snowflake(channel_id),
        guild_id=hikari.Snowflake(GUILD),
        message_id=hikari.Snowflake(message_id),
        old_message=None,
    )


def bulk_deleted(discord: Discord, channel_id: int, *message_ids: int) -> hikari.GuildBulkMessageDeleteEvent:
    return hikari.GuildBulkMessageDeleteEvent(
        app=discord.bot,
        shard=create_autospec(hikari.api.GatewayShard, instance=True),
        channel_id=hikari.Snowflake(channel_id),
        guild_id=hikari.Snowflake(GUILD),
        message_ids={hikari.Snowflake(message_id) for message_id in message_ids},
        old_messages={},
    )


class Routing:
    def __init__(self, engine: Engine, discord: Discord) -> None:
        self.engine, self.discord = engine, discord
        self.tasks = create_autospec(MessageTasks, instance=True)

    async def hand(self, event: ReactionEvent) -> list[MessageEvent]:
        await hand_reaction_to_its_message(
            event, self.discord.bot, self.engine.config_cache, self.engine.entries, self.tasks
        )
        return self.handed()

    async def hand_edit(self, event: hikari.GuildMessageUpdateEvent) -> list[MessageEvent]:
        await hand_edit_to_its_message(event, self.discord.bot, self.engine.config_cache, self.tasks)
        return self.handed()

    async def hand_deletion(
        self, event: hikari.GuildMessageDeleteEvent | hikari.GuildBulkMessageDeleteEvent
    ) -> list[MessageEvent]:
        await hand_deletion_to_its_message(event, self.engine.config_cache, self.engine.entries, self.tasks)
        return self.handed()

    def handed(self) -> list[MessageEvent]:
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


@pytest.mark.parametrize("message_id", [POST, 601], ids=["forward", "count-message"])
async def test_a_reaction_on_either_message_of_a_forward_goes_to_the_original(
    routing: Routing, discord: Discord, stars_hub: StarsHub, message_id: int
) -> None:
    entries, _, _ = stars_hub
    post = Post(channel_id=BOARD, message_id=POST, count_message_id=601)
    entries.entries.append(Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, post=post))

    assert await routing.hand(added(discord, BOARD, message_id)) == [STARRED]
    assert await routing.hand(removed(discord, BOARD, message_id)) == [STARRED, STARRED]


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
    assert f"Dropped a reaction on message {POST} of guild {GUILD}" in caplog.text


async def test_reactions_cleared_go_to_their_message(routing: Routing, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand(emoji_removed(discord)) == [STARRED]
    assert await routing.hand(all_removed(discord)) == [STARRED, STARRED]
    assert entries.lookups == []


async def test_an_emoji_cleared_that_is_no_board_emoji_is_dropped(routing: Routing, discord: Discord) -> None:
    assert await routing.hand(emoji_removed(discord, emoji="🎉")) == []


async def test_all_reactions_cleared_count_whatever_the_emojis(
    routing: Routing, engine: Engine, discord: Discord
) -> None:
    del engine.configs[GUILD].emojis[:]

    assert await routing.hand(all_removed(discord)) == [STARRED]


async def test_reactions_cleared_on_a_post_go_to_the_original(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)

    assert await routing.hand(emoji_removed(discord, BOARD, POST)) == [STARRED]
    assert await routing.hand(all_removed(discord, BOARD, POST)) == [STARRED, STARRED]
    assert await routing.hand(all_removed(discord, BOARD, 601)) == [STARRED, STARRED]
    assert entries.lookups == [
        GetEntryRequest(guild_id=GUILD, message_id=message_id) for message_id in (POST, POST, 601)
    ]


@pytest.mark.parametrize("settings", [{"enabled": False}, {"channel_id": 0}])
async def test_reactions_cleared_without_an_enabled_board_are_dropped(
    routing: Routing, engine: Engine, discord: Discord, settings: dict[str, object]
) -> None:
    engine.configs[GUILD] = board_config(**settings)

    assert await routing.hand(all_removed(discord)) == []


async def test_an_edit_goes_to_its_message_without_asking_the_hub(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand_edit(edited(discord)) == [EDITED]
    assert entries.lookups == []


@pytest.mark.parametrize("settings", [{"sync_edits": False}, {"enabled": False}, {"channel_id": 0}])
async def test_an_edit_is_dropped_unless_the_guild_syncs_edits_on_an_enabled_board(
    routing: Routing, engine: Engine, discord: Discord, settings: dict[str, object]
) -> None:
    engine.configs[GUILD] = board_config(**settings)

    assert await routing.hand_edit(edited(discord)) == []


async def test_an_edit_in_a_guild_without_a_config_is_dropped(
    routing: Routing, engine: Engine, discord: Discord
) -> None:
    del engine.configs[GUILD]

    assert await routing.hand_edit(edited(discord)) == []


async def test_edits_of_the_bots_own_messages_are_dropped(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand_edit(edited(discord, BOARD, POST, author_id=ME)) == []
    assert await routing.hand_edit(edited(discord, author_id=ME)) == []
    assert entries.lookups == []


async def test_an_edit_in_the_board_channel_goes_to_its_message(routing: Routing, discord: Discord) -> None:
    assert await routing.hand_edit(edited(discord, BOARD, 501)) == [
        Edited(guild_id=GUILD, channel_id=BOARD, message_id=501)
    ]


async def test_a_deleted_original_goes_to_its_task(routing: Routing, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)

    assert await routing.hand_deletion(deleted(discord)) == [DELETED]
    assert entries.lookups == [GetEntryRequest(guild_id=GUILD, message_id=ORIGINAL)]


async def test_an_original_deleted_in_the_board_channel_goes_to_its_task_as_an_original(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(Entry(guild_id=GUILD, message_id=501, channel_id=BOARD))

    assert await routing.hand_deletion(deleted(discord, BOARD, 501)) == [
        OriginalDeleted(guild_id=GUILD, channel_id=BOARD, message_id=501)
    ]


async def test_each_message_of_a_bulk_delete_goes_to_its_task(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)
    entries.entries.append(Entry(guild_id=GUILD, message_id=501, channel_id=CHANNEL))

    handed = await routing.hand_deletion(bulk_deleted(discord, CHANNEL, ORIGINAL, 501, 502))

    assert handed == [DELETED, OriginalDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=501)]
    assert [lookup.message_id for lookup in entries.lookups] == [ORIGINAL, 501, 502]


async def test_a_deleted_message_without_an_entry_is_dropped(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub

    assert await routing.hand_deletion(deleted(discord)) == []
    assert await routing.hand_deletion(deleted(discord, BOARD, 601)) == []
    assert len(entries.lookups) == 2


@pytest.mark.parametrize("settings", [{"enabled": False}, {"channel_id": 0}])
async def test_a_deleted_original_counts_while_the_board_is_off(
    routing: Routing, engine: Engine, discord: Discord, stars_hub: StarsHub, settings: dict[str, object]
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)
    engine.configs[GUILD] = board_config(**settings)

    assert await routing.hand_deletion(deleted(discord)) == [DELETED]


async def test_a_deletion_in_a_guild_without_a_config_is_dropped_without_asking_the_hub(
    routing: Routing, engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)
    del engine.configs[GUILD]

    assert await routing.hand_deletion(deleted(discord)) == []
    assert await routing.hand_deletion(bulk_deleted(discord, BOARD, POST)) == []
    assert entries.lookups == []


async def test_a_deleted_post_goes_to_its_original(routing: Routing, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)

    assert await routing.hand_deletion(deleted(discord, BOARD, POST)) == [POST_DELETED]
    assert await routing.hand_deletion(bulk_deleted(discord, BOARD, POST, 601)) == [POST_DELETED, POST_DELETED]
    assert entries.lookups == [
        GetEntryRequest(guild_id=GUILD, message_id=message_id) for message_id in (POST, POST, 601)
    ]


async def test_a_deleted_post_in_a_former_board_channel_goes_to_its_original(
    routing: Routing, engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    entries.entries.append(WITH_POST)
    engine.configs[GUILD] = board_config(channel_id=220)

    assert await routing.hand_deletion(deleted(discord, BOARD, POST)) == [POST_DELETED]


async def test_a_deleted_count_message_goes_to_its_original(
    routing: Routing, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    post = Post(channel_id=BOARD, message_id=POST, count_message_id=601)
    entries.entries.append(Entry(guild_id=GUILD, message_id=ORIGINAL, channel_id=CHANNEL, post=post))

    assert await routing.hand_deletion(deleted(discord, BOARD, 601)) == [
        PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=ORIGINAL, post_id=601)
    ]


async def test_a_deletion_is_dropped_when_the_hub_fails(
    routing: Routing, discord: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    entries.broken = True

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.events"):
        assert await routing.hand_deletion(deleted(discord, BOARD, POST)) == []
    assert f"Dropped the deletion of message {POST} of guild {GUILD}" in caplog.text


async def test_the_extension_hands_reactions_over_through_its_listeners(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    stars_hub[0].entries.append(WITH_POST)
    app: hikari.GatewayBot = discord.bot
    events = hikari.impl.EventManagerImpl(discord.entities, hikari.impl.EventFactoryImpl(app), INTENTS)
    discord.bot.event_manager = events
    client = lightbulb.client_from_app(app, sync_commands=False)
    tasks = create_autospec(MessageTasks, instance=True)
    registry = client.di.registry_for(lightbulb.di.Contexts.DEFAULT)
    registry.register_value(ConfigCache, engine.config_cache)
    registry.register_value(ConfigServiceStub, create_autospec(ConfigServiceStub, instance=True))
    registry.register_value(EntryServiceStub, engine.entries)
    registry.register_value(MessageTasks, tasks)
    await client.load_extensions("starboard.ext.stars")

    for event in (
        added(discord),
        removed(discord),
        emoji_removed(discord),
        all_removed(discord),
        edited(discord),
        deleted(discord),
        bulk_deleted(discord, CHANNEL, ORIGINAL),
    ):
        await events.dispatch(event, return_tasks=True)

    assert [handed.args[0] for handed in tasks.hand_over.call_args_list] == [
        *[STARRED] * 4,
        EDITED,
        DELETED,
        DELETED,
    ]
    await client.unload_extensions("starboard.ext.stars")

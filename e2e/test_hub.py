from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from itertools import count
from unittest.mock import create_autospec, patch

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.hub.v1.privacy_pb2 import DeleteUserDataRequest
from librebots.hub.v1.shards_pb2 import ShardSet
from librebots.kit import Config, GuildReporter, Hub, connect_hub
from librebots.starboard.v1.starboard_pb2 import (
    ENTRY_STATE_OFF,
    ENTRY_STATE_POSTED,
    ON_POST_DELETED_FREEZE,
    ON_POST_DELETED_REPOST,
    POST_STYLE_FORWARD,
    ConfirmPostDeletedRequest,
    ConfirmPostDeletedResponse,
    Emoji,
    Entry,
    GetEntryRequest,
    Settings,
    TakePostsToDeleteRequest,
    Tier,
    UpdateSettingsRequest,
)
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub
from stars_bot import BOARD, CHANNEL, GUILD, Discord, Engine, message, user

from starboard.ext.settings.hub_calls import set_tiers
from starboard.ext.stars.listed_posts import delete_listed_posts
from starboard.ext.stars.tasks import OriginalDeleted, PostDeleted, StarsChanged

# compose.e2e.yaml lists the hash of this token.
TOKEN = "starboard-e2e-token"
ENVIRONMENT = {
    "DISCORD_TOKEN": "not-used-by-the-e2e-tests",
    "HUB_TOKEN": TOKEN,
    "HUB_TLS": "false",
    "OPERATOR_NAME": "Libre Bots",
    "OPERATOR_CONTACT": "contact@example.org",
    "PRIVACY_POLICY_URL": "https://example.org/privacy",
}
STAR = "⭐"
TAKE = TakePostsToDeleteRequest(shards=ShardSet(shard_ids=[0], shard_count=1))
originals = count(5000)
posts = count(9000, 100)


class Starboard:
    """The bot's engine on the e2e hub and a stand-in Discord, in a guild with a board in `BOARD` that needs 3 stars."""

    def __init__(self, hub: Hub, settings: Settings) -> None:
        self.hub = hub
        self.discord = Discord()
        self.discord.ids = count(next(posts))
        self.engine = Engine(hub, self.discord)
        self.engine.configs[GUILD].settings.CopyFrom(settings)

    async def star(self, author_id: int = 400) -> int:
        """Post a new message of `author_id` with three stars and return its id."""
        original = next(originals)
        self.discord.add(message(original, author=user(author_id, "alice")))
        self.discord.react(original, STAR, *(user(person, f"person{person}") for person in (1, 2, 3)))
        await self.engine.stars.run_step(StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=original))
        return original

    async def entry(self, message_id: int) -> Entry | None:
        found = await self.engine.entries.GetEntry(GetEntryRequest(guild_id=GUILD, message_id=message_id))
        return found.entry if found.HasField("entry") else None

    async def listed(self) -> list[int]:
        taken = await self.engine.entries.TakePostsToDelete(TAKE)
        return [post.message_id for post in taken.posts]


@pytest.fixture
async def starboard() -> AsyncGenerator[Starboard]:
    address = os.environ.get("E2E_HUB_ADDRESS")
    if not address:
        pytest.fail("Set E2E_HUB_ADDRESS to the hub of compose.e2e.yaml, as make e2e does")
    hub = await connect_hub(Config.from_env({**ENVIRONMENT, "HUB_ADDRESS": address}), timeout=30)
    try:
        await GuildReporter(hub).joined(GUILD, preferred_locale="en-US", member_count=10)
        board = Settings(guild_id=GUILD, enabled=True, channel_id=BOARD, required=3)
        request = UpdateSettingsRequest(
            settings=board, update_mask=FieldMask(paths=["enabled", "channel_id", "required"])
        )
        changed = await ConfigServiceStub(hub.channel).UpdateSettings(request)
        yield Starboard(hub, changed.config.settings)
    finally:
        await hub.close()


def sent(starboard: Starboard) -> list[int]:
    return [int(call.args[1]) for call in starboard.discord.rest.add_reaction.await_args_list]


async def test_a_report_that_creates_a_post_and_its_confirmation(starboard: Starboard) -> None:
    original = await starboard.star()

    (post,) = sent(starboard)
    entry = await starboard.entry(original)
    assert entry is not None
    assert (entry.state, entry.post.channel_id, entry.post.message_id) == (ENTRY_STATE_POSTED, BOARD, post)
    assert (entry.upvotes, entry.downvotes) == (3, 0)


async def test_a_drop_below_remove_at_deletes_the_post(starboard: Starboard) -> None:
    original = await starboard.star()
    (post,) = sent(starboard)

    del starboard.discord.reactors[(original, STAR, hikari.ReactionType.NORMAL)][1:]
    await starboard.engine.stars.run_step(StarsChanged(guild_id=GUILD, channel_id=CHANNEL, message_id=original))

    entry = await starboard.entry(original)
    assert entry is not None
    assert (entry.state, entry.HasField("post"), entry.upvotes) == (ENTRY_STATE_OFF, False, 1)
    assert post not in starboard.discord.messages
    assert post not in await starboard.listed()


async def test_a_listed_post_comes_out_of_take_posts_to_delete_and_is_deleted(starboard: Starboard) -> None:
    await starboard.star(author_id=410)
    (post,) = sent(starboard)

    await starboard.hub.privacy.DeleteUserData(DeleteUserDataRequest(user_id=410))
    entries = starboard.engine.entries
    confirm = entries.ConfirmPostDeleted
    confirmed: list[ConfirmPostDeletedRequest] = []

    async def confirm_and_record(
        request: ConfirmPostDeletedRequest, timeout: float | None = None
    ) -> ConfirmPostDeletedResponse:
        response = await confirm(request, timeout=timeout)
        confirmed.append(request)
        return response

    with patch.object(entries, "ConfirmPostDeleted", side_effect=confirm_and_record):
        await delete_listed_posts(starboard.discord.bot, entries)

    assert confirmed == [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=post)]
    starboard.discord.rest.delete_message.assert_awaited_once_with(BOARD, post)
    assert post not in starboard.discord.messages
    assert post not in await starboard.listed()


async def test_remove_entry_returns_the_post_of_a_deleted_original(starboard: Starboard) -> None:
    original = await starboard.star()
    (post,) = sent(starboard)
    del starboard.discord.messages[original]

    await starboard.engine.stars.run_step(OriginalDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=original))

    assert await starboard.entry(original) is None
    assert post not in starboard.discord.messages


async def test_mark_post_removed_posts_again_on_a_repost(starboard: Starboard) -> None:
    starboard.engine.configs[GUILD].settings.on_post_deleted = ON_POST_DELETED_REPOST
    original = await starboard.star()
    (post,) = sent(starboard)
    del starboard.discord.messages[post]

    await starboard.engine.stars.run_step(
        PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=original, post_id=post)
    )

    first, again = sent(starboard)
    assert first == post
    entry = await starboard.entry(original)
    assert entry is not None
    assert (entry.state, entry.post.message_id) == (ENTRY_STATE_POSTED, again)


async def test_a_forward_and_its_count_message_are_confirmed_and_found_by_either_id(starboard: Starboard) -> None:
    starboard.engine.configs[GUILD].settings.post_style = POST_STYLE_FORWARD
    original = await starboard.star()

    (forward,) = sent(starboard)
    entry = await starboard.entry(original)
    assert entry is not None
    assert entry.state == ENTRY_STATE_POSTED
    assert (entry.post.channel_id, entry.post.message_id) == (BOARD, forward)
    count_message = entry.post.count_message_id
    assert count_message == forward - 1
    assert await starboard.entry(forward) == entry
    assert await starboard.entry(count_message) == entry


async def test_deleting_the_count_message_of_a_forward_deletes_the_forward(starboard: Starboard) -> None:
    starboard.engine.configs[GUILD].settings.post_style = POST_STYLE_FORWARD
    starboard.engine.configs[GUILD].settings.on_post_deleted = ON_POST_DELETED_FREEZE
    original = await starboard.star()
    (forward,) = sent(starboard)
    count_message = forward - 1
    del starboard.discord.messages[count_message]

    await starboard.engine.stars.run_step(
        PostDeleted(guild_id=GUILD, channel_id=CHANNEL, message_id=original, post_id=count_message)
    )

    entry = await starboard.entry(original)
    assert entry is not None
    assert (entry.state, entry.HasField("post"), entry.flags.frozen) == (ENTRY_STATE_OFF, False, True)
    assert forward not in starboard.discord.messages
    assert forward not in await starboard.listed()


async def test_tiers_come_back_by_threshold_and_a_post_shows_its_tier(starboard: Starboard) -> None:
    configs, reporter = ConfigServiceStub(starboard.hub.channel), GuildReporter(starboard.hub)
    bot = create_autospec(hikari.GatewayBot, instance=True)
    tiers = [Tier(threshold=10, color=0xE24B4A), Tier(threshold=3, emoji=Emoji(unicode="🔥"))]

    try:
        config = await set_tiers(configs, reporter, bot, GUILD, tiers)
        starboard.engine.configs[GUILD].tiers.extend(config.tiers)
        await starboard.star()
    finally:
        cleared = await set_tiers(configs, reporter, bot, GUILD, [])

    assert list(config.tiers) == [tiers[1], tiers[0]]
    assert list(cleared.tiers) == []
    ((_, post),) = starboard.discord.sent_posts()
    assert post.count_line.startswith("🔥 **3** | ")

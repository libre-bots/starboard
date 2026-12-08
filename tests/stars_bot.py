from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Mapping, Sequence
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import hikari
import hikari.iterators
import pytest
from hub_fakes import FakeConfigService, FakeEntryService, FakeGuildService, default_config, serving
from librebots.kit import LOCALES, Catalog, GuildLanguages, Hub
from librebots.starboard.v1.starboard_pb2 import Config
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

import starboard
from starboard.config_cache import ConfigCache
from starboard.ext.stars.steps import StarsToPosts

GUILD = 100
CHANNEL = 200
BOARD = 210
ME = 300
AUTHOR = 400
ORIGINAL = 500
ACCENT = 0xEF9F27
WHEN = "2026-12-02T12:00:00+00:00"
LINK = f"https://discord.com/channels/{GUILD}/{CHANNEL}/{ORIGINAL}"

type EmojiKey = str | int
type StarsHub = tuple[FakeEntryService, FakeGuildService, Hub]


def user(user_id: int, name: str = "someone", *, bot: bool = False) -> dict[str, Any]:
    return {
        "id": str(user_id),
        "username": name,
        "global_name": name.title(),
        "discriminator": "0",
        "avatar": None,
        "bot": bot,
    }


def message(
    message_id: int = ORIGINAL,
    channel_id: int = CHANNEL,
    author: dict[str, Any] | None = None,
    content: str = "Look at this",
    **fields: Any,
) -> dict[str, Any]:
    """A message as Discord's REST API sends it, which carries no guild id."""
    return {
        "id": str(message_id),
        "channel_id": str(channel_id),
        "author": author or user(AUTHOR, "alice"),
        "content": content,
        "timestamp": WHEN,
        "edited_timestamp": None,
        "tts": False,
        "attachments": [],
        "embeds": [],
        "pinned": False,
        "type": hikari.MessageType.DEFAULT,
        "flags": 0,
        **fields,
    }


def attachment(number: int, filename: str, content_type: str | None, **fields: Any) -> dict[str, Any]:
    """An attachment as Discord's REST API sends it, 1000 bytes large unless `fields` say otherwise."""
    url = f"https://cdn.discordapp.com/attachments/{CHANNEL}/{number}/{filename}?ex=1&is=2&hm=3"
    return {
        "id": str(number),
        "filename": filename,
        "size": 1000,
        "url": url,
        "proxy_url": url.replace("cdn", "media"),
        **({"content_type": content_type} if content_type else {}),
        **fields,
    }


def member(user_id: int, name: str, nick: str | None) -> dict[str, Any]:
    """A server member as Discord's REST API sends it."""
    return {"user": user(user_id, name), "nick": nick, "roles": [], "joined_at": WHEN, "deaf": False, "mute": False}


def channel(channel_id: int, *, nsfw: bool = False) -> hikari.GuildTextChannel:
    found = create_autospec(hikari.GuildTextChannel, instance=True)
    found.id = hikari.Snowflake(channel_id)
    found.is_nsfw = nsfw
    return found


class Discord:
    """Discord as the engine sees it: messages with the people who reacted on them, channels, and the bot's posts.

    `react` adds reactors, from which a fetched message gets its reaction totals. Messages the bot creates or
    forwards are kept and can be fetched and deleted; a forward of a message in `unforwardable` fails with Bad Request.
    `members` holds the server's members by id, which the cache does not know, and `emojis` the server's custom emojis
    the cache knows. `refusing` makes reading and deleting fail with Forbidden.
    """

    def __init__(self) -> None:
        bot = create_autospec(hikari.GatewayBot, instance=True)
        bot.rest = self.rest = create_autospec(hikari.api.RESTClient, instance=True)
        bot.cache = self.cache = create_autospec(hikari.api.Cache, instance=True)
        self.bot = bot
        self.entities = hikari.impl.EntityFactoryImpl(bot)
        self.me = create_autospec(hikari.OwnUser, instance=True)
        self.me.id = hikari.Snowflake(ME)
        bot.get_me.return_value = self.me
        bot.shards = {0: create_autospec(hikari.api.GatewayShard, instance=True)}
        bot.shard_count = 1
        self.messages: dict[int, dict[str, Any]] = {}
        self.reactors: dict[tuple[int, EmojiKey, hikari.ReactionType], list[dict[str, Any]]] = {}
        self.animated: set[int] = set()
        self.channels = {CHANNEL: channel(CHANNEL), BOARD: channel(BOARD)}
        self.refusing = False
        self.unforwardable: set[int] = set()
        self.ids = count(9000)
        self.cache.get_guild_channel.side_effect = self.channels.get
        self.cache.get_thread.return_value = None
        self.cache.get_guild.return_value = create_autospec(hikari.GatewayGuild, instance=True)
        self.cache.get_member.return_value = None
        self.members: dict[int, dict[str, Any]] = {}
        self.emojis: dict[int, hikari.KnownCustomEmoji] = {}
        self.cache.get_emoji.side_effect = self.emojis.get
        self.rest.fetch_member.side_effect = self.fetch_member
        self.rest.fetch_message.side_effect = self.fetch_message
        self.rest.fetch_reactions_for_emoji.side_effect = self.fetch_reactors
        self.rest.create_message.side_effect = self.create_message
        self.rest.forward_message.side_effect = self.forward_message
        self.rest.delete_message.side_effect = self.delete_message

    def add(self, payload: dict[str, Any]) -> None:
        self.messages[int(payload["id"])] = payload

    def react(
        self,
        message_id: int,
        emoji: EmojiKey,
        *people: dict[str, Any],
        kind: hikari.ReactionType = hikari.ReactionType.NORMAL,
    ) -> None:
        self.reactors.setdefault((message_id, emoji, kind), []).extend(people)

    async def fetch_message(
        self,
        channel: hikari.SnowflakeishOr[hikari.TextableChannel],
        message: hikari.SnowflakeishOr[hikari.PartialMessage],
    ) -> hikari.Message:
        if self.refusing:
            raise hikari.ForbiddenError(url="", headers={}, raw_body="", message="Missing Access", code=50001)
        payload = self.messages.get(int(message))
        if payload is None or int(payload["channel_id"]) != int(channel):
            raise hikari.NotFoundError(url="", headers={}, raw_body="", message="Unknown Message", code=10008)
        return self.entities.deserialize_message({**payload, "reactions": self.reactions_of(int(message))})

    def reactions_of(self, message_id: int) -> list[dict[str, Any]]:
        totals: dict[EmojiKey, dict[str, Any]] = {}
        for (reacted_on, emoji, kind), people in self.reactors.items():
            if reacted_on != message_id or not people:
                continue
            if isinstance(emoji, int):
                emoji_payload: dict[str, Any] = {"id": str(emoji), "name": "party", "animated": emoji in self.animated}
            else:
                emoji_payload = {"id": None, "name": emoji}
            reaction = totals.setdefault(
                emoji,
                {
                    "count": 0,
                    "count_details": {"normal": 0, "burst": 0},
                    "me": False,
                    "me_burst": False,
                    "emoji": emoji_payload,
                },
            )
            field = "normal" if kind == hikari.ReactionType.NORMAL else "burst"
            reaction["count"] += len(people)
            reaction["count_details"][field] += len(people)
            if any(int(person["id"]) == ME for person in people):
                reaction["me" if kind == hikari.ReactionType.NORMAL else "me_burst"] = True
        return list(totals.values())

    async def fetch_member(
        self, guild: hikari.SnowflakeishOr[hikari.PartialGuild], user: hikari.SnowflakeishOr[hikari.PartialUser]
    ) -> hikari.Member:
        payload = self.members.get(int(user))
        if payload is None:
            raise hikari.NotFoundError(url="", headers={}, raw_body="", message="Unknown Member", code=10007)
        return self.entities.deserialize_member(payload, guild_id=hikari.Snowflake(int(guild)))

    def fetch_reactors(
        self,
        channel: hikari.SnowflakeishOr[hikari.TextableChannel],
        message: hikari.SnowflakeishOr[hikari.PartialMessage],
        emoji: str | hikari.Emoji,
        emoji_id: hikari.UndefinedOr[hikari.SnowflakeishOr[hikari.CustomEmoji]] = hikari.UNDEFINED,
        reaction_type: hikari.UndefinedOr[hikari.ReactionType] = hikari.UNDEFINED,
    ) -> hikari.LazyIterator[hikari.User]:
        key: EmojiKey = int(emoji.id) if isinstance(emoji, hikari.CustomEmoji) else str(emoji)
        kind = hikari.ReactionType.NORMAL if reaction_type is hikari.UNDEFINED else reaction_type
        people = self.reactors.get((int(message), key, kind), [])
        return hikari.iterators.FlatLazyIterator([self.entities.deserialize_user(person) for person in people])

    async def create_message(
        self, channel: hikari.SnowflakeishOr[hikari.TextableChannel], content: Any = hikari.UNDEFINED, **_: Any
    ) -> hikari.Message:
        payload = message(next(self.ids), int(channel), user(ME, "librestarboard", bot=True), "")
        self.add(payload)
        return self.entities.deserialize_message({**payload, "reactions": []})

    async def forward_message(
        self,
        channel_to: hikari.SnowflakeishOr[hikari.TextableChannel],
        original: hikari.SnowflakeishOr[hikari.PartialMessage],
        channel_from: hikari.UndefinedOr[hikari.SnowflakeishOr[hikari.TextableChannel]] = hikari.UNDEFINED,
    ) -> hikari.Message:
        if int(original) in self.unforwardable:
            raise hikari.BadRequestError(url="", headers={}, raw_body="", message="Cannot forward", code=50035)
        forwarded = self.messages.get(int(original))
        if forwarded is None:
            raise hikari.NotFoundError(url="", headers={}, raw_body="", message="Unknown Message", code=10008)
        snapshot = {key: forwarded[key] for key in ("type", "content", "timestamp", "attachments", "embeds")}
        payload = message(
            next(self.ids),
            int(channel_to),
            user(ME, "librestarboard", bot=True),
            "",
            message_reference={"type": 1, "message_id": forwarded["id"], "channel_id": forwarded["channel_id"]},
            message_snapshots=[{"message": snapshot}],
        )
        self.add(payload)
        return self.entities.deserialize_message({**payload, "reactions": []})

    async def delete_message(
        self,
        channel: hikari.SnowflakeishOr[hikari.TextableChannel],
        message: hikari.SnowflakeishOr[hikari.PartialMessage],
    ) -> None:
        if self.refusing:
            raise hikari.ForbiddenError(url="", headers={}, raw_body="", message="Missing Permissions", code=50013)
        if self.messages.pop(int(message), None) is None:
            raise hikari.NotFoundError(url="", headers={}, raw_body="", message="Unknown Message", code=10008)

    def sent_posts(self) -> list[tuple[int, Post]]:
        """The channel and the layout of each copied post the bot sent, in order; count messages, which carry their
        line as content, are left out."""
        return [
            (int(call.args[0]), Post(call.kwargs["components"]))
            for call in self.rest.create_message.await_args_list
            if len(call.args) == 1
        ]

    def edited_posts(self) -> list[tuple[int, int, Post]]:
        return [
            (int(call.args[0]), int(call.args[1]), Post(call.kwargs["components"]))
            for call in self.rest.edit_message.await_args_list
        ]

    def sent_count_messages(self) -> list[tuple[int, CountMessage]]:
        """The channel and the layout of each count message the bot sent, in order."""
        return [
            (
                int(call.args[0]),
                CountMessage(call.args[1], call.kwargs["components"], call.kwargs.get("flags", hikari.UNDEFINED)),
            )
            for call in self.rest.create_message.await_args_list
            if len(call.args) == 2
        ]

    def edited_count_messages(self) -> list[tuple[int, int, CountMessage]]:
        return [
            (
                int(call.args[0]),
                int(call.args[1]),
                CountMessage(call.args[2], call.kwargs["components"], call.kwargs.get("flags", hikari.UNDEFINED)),
            )
            for call in self.rest.edit_message.await_args_list
        ]


class Post:
    """What a post shows: the count line above it, and in its container the accent, the texts in order, the media of
    its galleries, its files with whether each is a spoiler, its thumbnail and the labels and URLs of its link buttons.
    `uploaded` holds the data of the files it uploads by their names."""

    def __init__(self, components: Sequence[hikari.api.ComponentBuilder]) -> None:
        line, container = components
        line_payload, _ = line.build()
        assert line_payload["type"] == hikari.ComponentType.TEXT_DISPLAY
        self.count_line: str = line_payload["content"]
        self.payload, resources = container.build()
        self.uploaded = {
            resource.filename: resource.data for resource in resources if isinstance(resource, hikari.Bytes)
        }
        self.accent = self.payload.get("accent_color")
        self.kinds: list[hikari.ComponentType] = []
        self.texts: list[str] = []
        self.media: list[str] = []
        self.thumbnail: dict[str, Any] = {}
        self.buttons: list[tuple[str, str]] = []
        self.files: list[tuple[str, bool]] = []
        for child in self.payload["components"]:
            self.kinds.append(hikari.ComponentType(child["type"]))
            if child["type"] == hikari.ComponentType.TEXT_DISPLAY:
                self.texts.append(child["content"])
            elif child["type"] == hikari.ComponentType.SECTION:
                self.texts.extend(text["content"] for text in child["components"])
                self.thumbnail = child["accessory"]
            elif child["type"] == hikari.ComponentType.MEDIA_GALLERY:
                self.media.extend(item["media"]["url"] for item in child["items"])
            elif child["type"] == hikari.ComponentType.FILE:
                self.files.append((child["file"]["url"], child["spoiler"]))
            elif child["type"] == hikari.ComponentType.ACTION_ROW:
                self.buttons.extend((button["label"], button["url"]) for button in child["components"])
        self.galleries = [
            child["items"]
            for child in self.payload["components"]
            if child["type"] == hikari.ComponentType.MEDIA_GALLERY
        ]

    @property
    def text_length(self) -> int:
        return len(self.count_line) + sum(len(text) for text in [*self.texts, *(label for label, _ in self.buttons)])

    @property
    def size(self) -> int:
        """The components Discord counts against its limit of 40, nested ones included."""

        def counted(payload: Mapping[str, Any]) -> int:
            nested = [*payload.get("components", ()), *([payload["accessory"]] if "accessory" in payload else [])]
            return 1 + sum(counted(child) for child in nested)

        return 1 + counted(self.payload)


class CountMessage:
    """What the count message of a forward shows: its line, the labels and URLs of its link buttons, and whether it
    was sent as a Components V2 message."""

    def __init__(
        self,
        line: str,
        rows: Sequence[hikari.api.ComponentBuilder],
        flags: hikari.UndefinedOr[hikari.MessageFlag] = hikari.UNDEFINED,
    ) -> None:
        self.line = line
        self.components_v2 = flags is not hikari.UNDEFINED and hikari.MessageFlag.IS_COMPONENTS_V2 in flags
        self.buttons: list[tuple[str, str]] = []
        for row in rows:
            payload, _ = row.build()
            assert payload["type"] == hikari.ComponentType.ACTION_ROW
            self.buttons.extend((button["label"], button["url"]) for button in payload["components"])


class Clock:
    """Stands in for asyncio.sleep: a sleep lasts until the test wakes it."""

    def __init__(self) -> None:
        self.sleepers: list[tuple[float, asyncio.Future[None]]] = []
        self.asleep = asyncio.Condition()

    async def sleep(self, seconds: float) -> None:
        future = asyncio.get_running_loop().create_future()
        async with self.asleep:
            self.sleepers.append((seconds, future))
            self.asleep.notify_all()
        await future

    async def wake(self, count: int = 1) -> list[float]:
        """Wait until `count` sleeps have begun, end them, and return how long they were meant to last."""
        async with asyncio.timeout(2), self.asleep:
            await self.asleep.wait_for(lambda: len(self.sleepers) >= count)
        woken, self.sleepers = self.sleepers[:count], self.sleepers[count:]
        for _, future in woken:
            future.set_result(None)
        return [seconds for seconds, _ in woken]


class Downloads:
    """Stands in for hikari's download of an attachment: returns made-up data and keeps the ids it was asked for.

    A download of an attachment in `failing` fails with that error.
    """

    def __init__(self) -> None:
        self.ids: list[int] = []
        self.failing: dict[int, Exception] = {}

    async def download(self, attachment: hikari.Attachment) -> bytes:
        self.ids.append(int(attachment.id))
        if (error := self.failing.get(int(attachment.id))) is not None:
            raise error
        return f"data of {attachment.filename}".encode()


class Pauses:
    """Stands in for asyncio.sleep where a test only checks how long the code would have waited."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.seconds.append(seconds)


def board_config(**settings: Any) -> Config:
    """The default config of the hub with an enabled board in `BOARD`, changed by `settings`."""
    config = default_config(GUILD)
    config.settings.enabled = True
    config.settings.channel_id = BOARD
    for name, value in settings.items():
        setattr(config.settings, name, value)
    return config


class Engine:
    """`StarsToPosts` on a stand-in Discord and the fake hub, with the configs in `configs`."""

    def __init__(self, hub: Hub, discord: Discord) -> None:
        self.discord = discord
        self.configs: dict[int, Config] = {GUILD: board_config()}
        cache = create_autospec(ConfigCache, instance=True)
        cache.get.side_effect = self.configs.get
        self.config_cache = cache
        self.catalog = Catalog.load(LOCALES, Path(starboard.__file__).parent / "locales")
        self.texts = create_autospec(Catalog, instance=True)
        self.texts.text.side_effect = self.catalog.text
        self.pauses = Pauses()
        self.downloads = Downloads()
        self.entries = EntryServiceStub(hub.channel)
        self.stars = StarsToPosts(
            discord.bot,
            self.config_cache,
            self.entries,
            GuildLanguages(hub),
            self.texts,
            ACCENT,
            sleep=self.pauses.sleep,
            download=self.downloads.download,
        )


@pytest.fixture
async def stars_hub() -> AsyncGenerator[StarsHub]:
    entries, guilds = FakeEntryService(), FakeGuildService()
    async with serving(FakeConfigService(), guilds, entries) as connection:
        yield entries, guilds, connection


@pytest.fixture
def discord() -> Discord:
    return Discord()


@pytest.fixture
def engine(stars_hub: StarsHub, discord: Discord) -> Engine:
    return Engine(stars_hub[2], discord)

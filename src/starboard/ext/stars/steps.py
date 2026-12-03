from __future__ import annotations

import asyncio
import collections
import logging
from collections.abc import Awaitable, Callable

import hikari
from librebots.kit import Catalog, GuildLanguages, HubError, HubUnavailableError, call_hub
from librebots.starboard.v1.starboard_pb2 import (
    Action,
    Config,
    ConfirmPostRequest,
    ConfirmPostResponse,
    GetEntryRequest,
    Post,
    ReportStarsRequest,
    ReportStarsResponse,
)
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub
from risa import ui

from starboard.config_cache import ConfigCache
from starboard.ext.stars.counting import Counts, could_reach_required, count_stars, stars_can_count
from starboard.ext.stars.deleting import delete_post_message
from starboard.ext.stars.posts import plus_emoji, post_layout, settings_not_built_yet
from starboard.ext.stars.tasks import StarsChanged

__all__ = ["CONFIRM_PAUSE", "CONFIRM_TRIES", "StarsToPosts"]

CONFIRM_TRIES = 13
CONFIRM_PAUSE = 5

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10


class StarsToPosts:
    """The step a message task runs for "stars changed": count, report to the hub, and do what it answers.

    `accent` is the colour of every post. `ConfirmPost` is tried `CONFIRM_TRIES` times, `CONFIRM_PAUSE` seconds apart,
    while the hub is unavailable; `sleep` waits those seconds, `asyncio.sleep` unless a test stands in for it.
    """

    def __init__(
        self,
        bot: hikari.GatewayBot,
        configs: ConfigCache,
        entries: EntryServiceStub,
        languages: GuildLanguages,
        catalog: Catalog,
        accent: int,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._bot = bot
        self._configs = configs
        self._entries = entries
        self._languages = languages
        self._catalog = catalog
        self._accent = accent
        self._sleep = sleep
        self._board_locks: collections.defaultdict[int, asyncio.Lock] = collections.defaultdict(asyncio.Lock)
        self._logged_settings: set[tuple[int, str]] = set()

    async def count_report_and_act(self, event: StarsChanged) -> StarsChanged | None:
        """Count the stars of the message, report them with `ReportStars` and do what the hub answers.

        Runs again when `ConfirmPost` returns other counts than the new post shows. Stops without a report when the
        guild has no enabled board, when the message cannot be read, and when a message without an entry cannot
        reach the required count. Logs what Discord or the hub refused and stops. Returns the event of the original
        when the message turns out to be a post in a former board channel, whose stars count for its original.
        """
        guild_id, rest = event.guild_id, self._bot.rest
        try:
            while True:
                config = self._configs.get(guild_id)
                if config is None or not config.settings.enabled or not config.settings.channel_id:
                    return None
                original = await self._fetch_message_or_none(event.channel_id, event.message_id)
                if original is None:
                    return None
                found = await call_hub(
                    "GetEntry",
                    self._entries.GetEntry(
                        GetEntryRequest(guild_id=guild_id, message_id=original.id), timeout=_HUB_TIMEOUT
                    ),
                )
                entry = found.entry if found.HasField("entry") else None
                if entry is not None and entry.message_id != original.id:
                    return StarsChanged(guild_id=guild_id, channel_id=entry.channel_id, message_id=entry.message_id)
                if not await stars_can_count(self._bot, config.settings, original):
                    if entry is None:
                        return None
                    counts = Counts(upvotes=0, downvotes=0)
                elif entry is None and not could_reach_required(config, original):
                    return None
                else:
                    post = None
                    if entry is not None and entry.HasField("post"):
                        post = await self._fetch_message_or_none(entry.post.channel_id, entry.post.message_id)
                    counts = await count_stars(rest, config, original, post)

                settings = config.settings
                request = ReportStarsRequest(
                    guild_id=guild_id,
                    channel_id=original.channel_id,
                    message_id=original.id,
                    author_id=original.author.id,
                    upvotes=counts.upvotes,
                    downvotes=counts.downvotes,
                    board_channel_id=settings.channel_id,
                    required=settings.required,
                    remove_at=settings.remove_at if settings.HasField("remove_at") else settings.required - 1,
                )
                answer = await call_hub("ReportStars", self._entries.ReportStars(request, timeout=_HUB_TIMEOUT))
                if not await self.act_on_answer(guild_id, answer, config, original, counts):
                    return None
                _LOGGER.info(
                    "Counting message %s of guild %s again, because its post shows old counts", original.id, guild_id
                )
        except HubError as exc:
            _LOGGER.warning("Stopped counting message %s of guild %s: %s", event.message_id, guild_id, exc)
        except hikari.HTTPError as exc:
            _LOGGER.warning(
                "Stopped counting message %s of guild %s: Discord answered %s", event.message_id, guild_id, exc
            )
        return None

    async def act_on_answer(
        self, guild_id: int, answer: ReportStarsResponse, config: Config, original: hikari.Message, counts: Counts
    ) -> bool:
        """Do what `ReportStars` answered; true when the message has to be counted again."""
        match answer.action:
            case Action.ACTION_CREATE:
                return await self.send_and_confirm_post(guild_id, answer.claim_token, config, original, counts)
            case Action.ACTION_MOVE:
                try:
                    await self.delete_post(guild_id, answer.old_post)
                except HubError as exc:
                    # The hub hands an unconfirmed deletion out again through TakePostsToDelete.
                    _LOGGER.warning("Moving the post of message %s of guild %s on: %s", original.id, guild_id, exc)
                return await self.send_and_confirm_post(guild_id, answer.claim_token, config, original, counts)
            case Action.ACTION_UPDATE:
                await self.update_post(guild_id, answer.entry.post, config, original, counts)
            case Action.ACTION_DELETE:
                await self.delete_post(guild_id, answer.old_post)
            case _:
                pass
        return False

    async def send_and_confirm_post(
        self, guild_id: int, claim_token: int, config: Config, original: hikari.Message, counts: Counts
    ) -> bool:
        """Send the post, react on it and confirm it with `ConfirmPost`; true when the hub's counts differ from it.

        A post the hub does not keep is deleted again. One the hub could not be asked about stays.
        """
        board, rest = config.settings.channel_id, self._bot.rest
        plus = plus_emoji(config, original)
        layout = await self.build_post(guild_id, config, original, counts, plus)
        async with self._board_locks[board]:
            if not self._board_is_unchanged(guild_id, board):
                return False
            # A post shows the original's mentions without pinging anyone again.
            post = await rest.create_message(
                board, **ui.render(layout), user_mentions=False, role_mentions=False, mentions_everyone=False
            )
            if plus is not None:
                try:
                    await rest.add_reaction(board, post.id, plus)
                except hikari.HTTPError as exc:
                    _LOGGER.warning("Could not react on post %s in channel %s: %s", post.id, board, exc)

        request = ConfirmPostRequest(
            guild_id=guild_id,
            message_id=original.id,
            claim_token=claim_token,
            post=Post(channel_id=board, message_id=post.id),
        )
        confirmed: ConfirmPostResponse | None = None
        for attempt in range(CONFIRM_TRIES):
            if attempt:
                await self._sleep(CONFIRM_PAUSE)
            try:
                confirmed = await call_hub("ConfirmPost", self._entries.ConfirmPost(request, timeout=_HUB_TIMEOUT))
                break
            except HubUnavailableError as exc:
                _LOGGER.info("ConfirmPost for post %s of guild %s failed, trying again: %s", post.id, guild_id, exc)
        if confirmed is None:
            _LOGGER.warning(
                "Post %s of guild %s stays unconfirmed, because the hub stayed unavailable", post.id, guild_id
            )
            return False
        if not confirmed.kept:
            _LOGGER.info("The hub did not keep post %s of message %s in guild %s", post.id, original.id, guild_id)
            await delete_post_message(self._bot, self._entries, guild_id, board, post.id)
            return False
        _LOGGER.info("Posted message %s of guild %s as %s", original.id, guild_id, post.id)
        return Counts(upvotes=confirmed.upvotes, downvotes=confirmed.downvotes) != counts

    async def update_post(
        self, guild_id: int, post: Post, config: Config, original: hikari.Message, counts: Counts
    ) -> None:
        """Edit the post to show the message and its counts as they are now; a post that is gone is left alone."""
        layout = await self.build_post(guild_id, config, original, counts, plus_emoji(config, original))
        if not self._board_is_unchanged(guild_id, config.settings.channel_id):
            return
        try:
            await self._bot.rest.edit_message(
                post.channel_id,
                post.message_id,
                **ui.render(layout),
                user_mentions=False,
                role_mentions=False,
                mentions_everyone=False,
            )
        except hikari.NotFoundError:
            _LOGGER.info(
                "Post %s in channel %s of guild %s is gone, so it was not updated",
                post.message_id,
                post.channel_id,
                guild_id,
            )

    async def delete_post(self, guild_id: int, post: Post) -> None:
        """Delete every message of the post and confirm each with `ConfirmPostDeleted`."""
        for message_id in (post.message_id, post.count_message_id):
            if message_id:
                await delete_post_message(self._bot, self._entries, guild_id, post.channel_id, message_id)

    async def build_post(
        self,
        guild_id: int,
        config: Config,
        original: hikari.Message,
        counts: Counts,
        plus: hikari.UnicodeEmoji | hikari.CustomEmoji | None,
    ) -> list[ui.TopLevelComponent]:
        """The post's layout in the guild's language; logs once per guild each setting the post cannot follow yet."""
        for name in settings_not_built_yet(config):
            if (guild_id, name) not in self._logged_settings:
                self._logged_settings.add((guild_id, name))
                _LOGGER.info("Guild %s set %s, which posts cannot follow yet; they use the default", guild_id, name)
        locale = await self._languages.locale(guild_id)
        return post_layout(original, guild_id, counts, config, plus, self._catalog, locale, self._accent)

    def _board_is_unchanged(self, guild_id: int, board: int) -> bool:
        config = self._configs.get(guild_id)
        if config is not None and config.settings.enabled and config.settings.channel_id == board:
            return True
        _LOGGER.info("Left the post of guild %s alone, because its board was switched off or moved", guild_id)
        return False

    async def _fetch_message_or_none(self, channel_id: int, message_id: int) -> hikari.Message | None:
        try:
            return await self._bot.rest.fetch_message(channel_id, message_id)
        except hikari.NotFoundError:
            _LOGGER.info("Message %s in channel %s is gone", message_id, channel_id)
            return None

from __future__ import annotations

import asyncio
import collections
import logging
from collections.abc import Awaitable, Callable

import hikari
from librebots.kit import Catalog, GuildLanguages, HubError, HubUnavailableError, call_hub
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_UP,
    NAME_STYLE_NICKNAME,
    ON_POST_DELETED_NOTHING,
    POST_STYLE_FORWARD,
    Action,
    Config,
    ConfirmPostRequest,
    ConfirmPostResponse,
    GetEntryRequest,
    MarkPostRemovedRequest,
    Post,
    RemoveEntryRequest,
    ReportStarsRequest,
    ReportStarsResponse,
)
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub
from risa import ui

from starboard.config_cache import ConfigCache
from starboard.ext.stars.counting import Counts, could_reach_required, count_stars, stars_can_count
from starboard.ext.stars.deleting import delete_post_message
from starboard.ext.stars.posts import (
    can_be_forwarded,
    count_message_content,
    first_emoji,
    post_layout,
    post_reactions,
    settings_not_built_yet,
    shown_attachments,
)
from starboard.ext.stars.tasks import Edited, MessageEvent, PostDeleted, StarsChanged
from starboard.ext.stars.uploads import upload_attachments

__all__ = ["CONFIRM_PAUSE", "CONFIRM_TRIES", "StarsToPosts"]

CONFIRM_TRIES = 13
CONFIRM_PAUSE = 5

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 10
_UNKNOWN_CHANNEL = 10003


class StarsToPosts:
    """The steps a message task runs: count, report to the hub and do what it answers, or tell it of a deletion.

    `accent` is the colour of every post. `ConfirmPost` is tried `CONFIRM_TRIES` times, `CONFIRM_PAUSE` seconds apart,
    while the hub is unavailable; `sleep` waits those seconds, `asyncio.sleep` unless a test stands in for it.
    `download` reads an attachment the posts upload again, hikari's own download unless a test stands in for it.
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
        download: Callable[[hikari.Attachment], Awaitable[bytes]] = hikari.Attachment.read,
    ) -> None:
        self._bot = bot
        self._configs = configs
        self._entries = entries
        self._languages = languages
        self._catalog = catalog
        self._accent = accent
        self._sleep = sleep
        self._download = download
        self._board_locks: collections.defaultdict[int, asyncio.Lock] = collections.defaultdict(asyncio.Lock)
        self._logged_settings: set[tuple[int, str]] = set()

    async def run_step(self, event: MessageEvent) -> MessageEvent | None:
        """Run the step for `event`; returns the event to hand over next, if any.

        "Stars changed" and "edited" go to `count_report_and_act`, "original deleted" to `remove_entry` and "post
        deleted" to `mark_post_removed`. Logs what Discord or the hub refused and stops.
        """
        if isinstance(event, StarsChanged | Edited):
            return await self.count_report_and_act(event)
        guild_id = event.guild_id
        try:
            if isinstance(event, PostDeleted):
                return await self.mark_post_removed(event)
            config = self._configs.get(guild_id)
            if config is not None:
                await self.remove_entry(guild_id, event.message_id, config.settings.sync_deletes)
        except HubError as exc:
            _LOGGER.warning(
                "Stopped handling a deletion for message %s of guild %s: %s", event.message_id, guild_id, exc
            )
        except hikari.HTTPError as exc:
            _LOGGER.warning(
                "Stopped handling a deletion for message %s of guild %s: Discord answered %s",
                event.message_id,
                guild_id,
                exc,
            )
        return None

    async def count_report_and_act(self, event: StarsChanged | Edited) -> StarsChanged | None:
        """Count the stars of the message, report them with `ReportStars` and do what the hub answers.

        Runs again when `ConfirmPost` returns other counts than the new post shows. Stops without a report when the
        guild has no enabled board, when a message without an entry cannot reach the required count, and for an edit
        when the guild does not sync edits or the message is not an original with a copied post. An original that
        cannot be read is handled as deleted. Logs what Discord or the hub refused and stops. Returns the event of the
        original when the message turns out to be a post in a former board channel, whose stars count for its
        original.
        """
        guild_id, rest = event.guild_id, self._bot.rest
        try:
            while True:
                config = self._configs.get(guild_id)
                if config is None or not config.settings.enabled or not config.settings.channel_id:
                    return None
                if isinstance(event, Edited) and not config.settings.sync_edits:
                    return None
                found = await call_hub(
                    "GetEntry",
                    self._entries.GetEntry(
                        GetEntryRequest(guild_id=guild_id, message_id=event.message_id), timeout=_HUB_TIMEOUT
                    ),
                )
                entry = found.entry if found.HasField("entry") else None
                # A forward never changes, and its count message shows nothing an edit changes.
                if isinstance(event, Edited) and (
                    entry is None
                    or entry.message_id != event.message_id
                    or not entry.HasField("post")
                    or entry.post.count_message_id
                ):
                    return None
                if entry is not None and entry.message_id != event.message_id:
                    return StarsChanged(guild_id=guild_id, channel_id=entry.channel_id, message_id=entry.message_id)
                original = await self._fetch_message_or_none(event.channel_id, event.message_id)
                if original is None:
                    if entry is not None:
                        await self.remove_entry(guild_id, event.message_id, config.settings.sync_deletes)
                    return None
                if not await stars_can_count(self._bot, config.settings, original):
                    if entry is None:
                        return None
                    counts = Counts(upvotes=0, downvotes=0)
                elif entry is None and not could_reach_required(config, original):
                    return None
                else:
                    posts: list[hikari.Message] = []
                    if entry is not None and entry.HasField("post"):
                        for message_id in (entry.post.message_id, entry.post.count_message_id):
                            if message_id and (
                                post_message := await self._fetch_message_or_none(entry.post.channel_id, message_id)
                            ):
                                posts.append(post_message)
                    counts = await count_stars(rest, config, original, posts)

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
                event = StarsChanged(guild_id=guild_id, channel_id=original.channel_id, message_id=original.id)
        except HubError as exc:
            _LOGGER.warning("Stopped counting message %s of guild %s: %s", event.message_id, guild_id, exc)
        except hikari.HTTPError as exc:
            _LOGGER.warning(
                "Stopped counting message %s of guild %s: Discord answered %s", event.message_id, guild_id, exc
            )
        return None

    async def remove_entry(self, guild_id: int, message_id: int, sync_deletes: bool) -> None:
        """Tell the hub with `RemoveEntry` that the original is gone, and delete the post it returns.

        With `sync_deletes` the hub removes the entry and returns its post; without, the post stays.
        """
        request = RemoveEntryRequest(guild_id=guild_id, message_id=message_id, delete_post=sync_deletes)
        answer = await call_hub("RemoveEntry", self._entries.RemoveEntry(request, timeout=_HUB_TIMEOUT))
        if answer.HasField("post"):
            _LOGGER.info("Deleting the post of deleted message %s of guild %s", message_id, guild_id)
            await self.delete_post(guild_id, answer.post)

    async def mark_post_removed(self, event: PostDeleted) -> StarsChanged | None:
        """Tell the hub with `MarkPostRemoved` that the post is gone, and post again when it answers with a claim.

        The guild's "on post deleted" applies, but "nothing" for a post that went with its channel. An original whose
        stars cannot count is not posted again. Returns the event of the original when the counts the hub confirms
        differ from those of the new post.
        """
        guild_id = event.guild_id
        config = self._configs.get(guild_id)
        on_post_deleted = ON_POST_DELETED_NOTHING
        if config is not None and not event.with_channel:
            on_post_deleted = config.settings.on_post_deleted or ON_POST_DELETED_NOTHING
        request = MarkPostRemovedRequest(guild_id=guild_id, message_id=event.post_id, on_post_deleted=on_post_deleted)
        answer = await call_hub("MarkPostRemoved", self._entries.MarkPostRemoved(request, timeout=_HUB_TIMEOUT))
        _LOGGER.info("Post %s of message %s in guild %s was deleted", event.post_id, event.message_id, guild_id)
        if answer.HasField("leftover"):
            try:
                await self.delete_post(guild_id, answer.leftover)
            except HubError as exc:
                # The hub hands an unconfirmed deletion out again through TakePostsToDelete.
                _LOGGER.warning("Reposting message %s of guild %s on: %s", event.message_id, guild_id, exc)
        if answer.action != Action.ACTION_CREATE or config is None:
            return None
        original = await self._fetch_message_or_none(event.channel_id, event.message_id)
        if original is None:
            await self.remove_entry(guild_id, event.message_id, config.settings.sync_deletes)
            return None
        if not await stars_can_count(self._bot, config.settings, original):
            # The claim lapses unused, and the next report of the message counts it as zero.
            _LOGGER.info(
                "Left message %s of guild %s off the board, because its stars cannot count", original.id, guild_id
            )
            return None
        counts = await count_stars(self._bot.rest, config, original, [])
        if await self.send_and_confirm_post(guild_id, answer.claim_token, config, original, counts):
            return StarsChanged(guild_id=guild_id, channel_id=original.channel_id, message_id=original.id)
        return None

    async def act_on_answer(
        self, guild_id: int, answer: ReportStarsResponse, config: Config, original: hikari.Message, counts: Counts
    ) -> bool:
        """Do what `ReportStars` answered; true when the message has to be counted again.

        Before a new post the original is read again; one that is gone by then is handled as deleted. A moved post
        still goes out, from the original as read before, while the guild does not sync deletions.
        """
        match answer.action:
            case Action.ACTION_CREATE | Action.ACTION_MOVE:
                if answer.action == Action.ACTION_MOVE:
                    try:
                        await self.delete_post(guild_id, answer.old_post)
                    except HubError as exc:
                        # The hub hands an unconfirmed deletion out again through TakePostsToDelete.
                        _LOGGER.warning("Moving the post of message %s of guild %s on: %s", original.id, guild_id, exc)
                # A deletion routed while the report was not committed yet found no entry and was dropped.
                current = await self._fetch_message_or_none(original.channel_id, original.id)
                if current is None:
                    if answer.action == Action.ACTION_MOVE and not config.settings.sync_deletes:
                        # Without sync deletes a deleted original keeps its post, so the moved one still goes out.
                        await self.send_and_confirm_post(guild_id, answer.claim_token, config, original, counts)
                    await self.remove_entry(guild_id, original.id, config.settings.sync_deletes)
                    return False
                return await self.send_and_confirm_post(guild_id, answer.claim_token, config, current, counts)
            case Action.ACTION_UPDATE:
                return await self.update_post(guild_id, answer.entry.post, config, original, counts)
            case Action.ACTION_DELETE:
                await self.delete_post(guild_id, answer.old_post)
            case _:
                pass
        return False

    async def send_and_confirm_post(
        self, guild_id: int, claim_token: int, config: Config, original: hikari.Message, counts: Counts
    ) -> bool:
        """Send the post, confirm it with `ConfirmPost` and react on it; true when the hub's counts differ from it.

        On a forward board a message Discord forwards goes out as a count message and the forward below it, both sent
        while the board channel is held; any other message, and one Discord refuses to forward or no longer finds, as
        a copy, and the count message is deleted again. A post the hub does not keep is deleted again. One the hub
        could not be asked about stays.
        """
        board, rest = config.settings.channel_id, self._bot.rest
        plus = first_emoji(config, EMOJI_KIND_UP, original)
        forwarding = config.settings.post_style == POST_STYLE_FORWARD and can_be_forwarded(original)
        count_line, count_rows = "", list[hikari.api.MessageActionRowBuilder]()
        layout: list[ui.TopLevelComponent] = []
        if forwarding:
            count_line, count_rows = await self.build_count_message(guild_id, config, original, counts, plus)
        else:
            layout, _ = await self.build_post(guild_id, config, original, counts, plus)
        async with self._board_locks[board]:
            if not self._board_is_unchanged(guild_id, board):
                return False
            sent: Post | None = None
            if forwarding:
                count_message = await rest.create_message(
                    board,
                    count_line,
                    components=count_rows,
                    user_mentions=False,
                    role_mentions=False,
                    mentions_everyone=False,
                )
                # Discord refuses some messages that pass its type check, and finds none that is gone by now.
                try:
                    forward = await rest.forward_message(board, original)
                except (hikari.BadRequestError, hikari.NotFoundError) as exc:
                    _LOGGER.info(
                        "Could not forward message %s of guild %s, so it goes out as a copy: %s",
                        original.id,
                        guild_id,
                        type(exc).__name__,
                    )
                    try:
                        await rest.delete_message(board, count_message.id)
                    except hikari.HTTPError as cleanup:
                        _LOGGER.warning(
                            "Could not take back count message %s in channel %s: %s",
                            count_message.id,
                            board,
                            type(cleanup).__name__,
                        )
                    layout, _ = await self.build_post(guild_id, config, original, counts, plus)
                except hikari.HTTPError:
                    # Without its forward the count message would stand on the board without an entry.
                    await rest.delete_message(board, count_message.id)
                    raise
                else:
                    sent = Post(channel_id=board, message_id=forward.id, count_message_id=count_message.id)
            if sent is None:
                # A post shows the original's mentions without pinging anyone again.
                copy = await rest.create_message(
                    board, **ui.render(layout), user_mentions=False, role_mentions=False, mentions_everyone=False
                )
                sent = Post(channel_id=board, message_id=copy.id)

        request = ConfirmPostRequest(guild_id=guild_id, message_id=original.id, claim_token=claim_token, post=sent)
        confirmed: ConfirmPostResponse | None = None
        for attempt in range(CONFIRM_TRIES):
            if attempt:
                await self._sleep(CONFIRM_PAUSE)
            try:
                confirmed = await call_hub("ConfirmPost", self._entries.ConfirmPost(request, timeout=_HUB_TIMEOUT))
                break
            except HubUnavailableError as exc:
                _LOGGER.info(
                    "ConfirmPost for post %s of guild %s failed, trying again: %s", sent.message_id, guild_id, exc
                )
        if confirmed is None:
            _LOGGER.warning(
                "Post %s of guild %s stays unconfirmed, because the hub stayed unavailable", sent.message_id, guild_id
            )
            return False
        if not confirmed.kept:
            _LOGGER.info(
                "The hub did not keep post %s of message %s in guild %s", sent.message_id, original.id, guild_id
            )
            await self.delete_post(guild_id, sent)
            return False
        _LOGGER.info("Posted message %s of guild %s as %s", original.id, guild_id, sent.message_id)
        for emoji in post_reactions(config, original):
            try:
                await rest.add_reaction(board, sent.message_id, emoji)
            except hikari.HTTPError as exc:
                # The error text holds the request URL, which names a custom emoji.
                _LOGGER.warning(
                    "Could not react on post %s in channel %s: %s", sent.message_id, board, type(exc).__name__
                )
        return Counts(upvotes=confirmed.upvotes, downvotes=confirmed.downvotes) != counts

    async def update_post(
        self, guild_id: int, post: Post, config: Config, original: hikari.Message, counts: Counts
    ) -> bool:
        """Edit the post to show the message and its counts as they are now; of a forward only its count message.

        A post that is gone counts as deleted, as `mark_post_removed` handles it; true when that posted again with
        other counts than the hub confirmed.
        """
        plus = first_emoji(config, EMOJI_KIND_UP, original)
        count_line, count_rows = "", list[hikari.api.MessageActionRowBuilder]()
        layout: list[ui.TopLevelComponent] = []
        kept: list[hikari.Attachment] | None = None
        if post.count_message_id:
            edited = post.count_message_id
            count_line, count_rows = await self.build_count_message(guild_id, config, original, counts, plus)
        else:
            edited = post.message_id
            layout, kept = await self.build_post(guild_id, config, original, counts, plus, post)
        if not self._board_is_unchanged(guild_id, config.settings.channel_id):
            return False
        rest = self._bot.rest
        try:
            if post.count_message_id:
                await rest.edit_message(
                    post.channel_id,
                    edited,
                    count_line,
                    components=count_rows,
                    user_mentions=False,
                    role_mentions=False,
                    mentions_everyone=False,
                )
            else:
                await rest.edit_message(
                    post.channel_id,
                    edited,
                    **ui.render(layout),
                    # With an empty list hikari may leave the post's old files on it; None drops them.
                    attachments=hikari.UNDEFINED if kept is None else kept or None,
                    user_mentions=False,
                    role_mentions=False,
                    mentions_everyone=False,
                )
        except hikari.NotFoundError as exc:
            _LOGGER.info(
                "Post %s in channel %s of guild %s is gone, so it counts as deleted", edited, post.channel_id, guild_id
            )
            deleted = PostDeleted(
                guild_id=guild_id,
                channel_id=original.channel_id,
                message_id=original.id,
                post_id=edited,
                with_channel=exc.code == _UNKNOWN_CHANNEL,
            )
            return await self.mark_post_removed(deleted) is not None
        return False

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
        post: Post | None = None,
    ) -> tuple[list[ui.TopLevelComponent], list[hikari.Attachment] | None]:
        """The copy's layout in the guild's language, as `read_author_and_language` prepares it, and the files of
        `post` it keeps.

        While a copy board uploads attachments again, the original's attachments go with the copy as files, as
        `upload_attachments` chooses them; those the existing `post` holds are kept, and an edit has to name them.
        Otherwise the kept files are `None`.
        """
        member, locale = await self.read_author_and_language(guild_id, config, original)
        settings = config.settings
        uploads: dict[hikari.Snowflake, hikari.Resourceish] = {}
        kept: list[hikari.Attachment] | None = None
        if settings.reupload_attachments and settings.post_style != POST_STYLE_FORWARD:
            media, others = shown_attachments(original, settings.max_images)
            sent: hikari.Message | None = None
            if post is not None and (media or others):
                sent = await self._fetch_message_or_none(post.channel_id, post.message_id)
            uploads, kept = await upload_attachments(
                self._bot, guild_id, original, [*media, *others], sent, self._download
            )
        layout = post_layout(
            original, member, guild_id, counts, config, plus, self._catalog, locale, self._accent, uploads=uploads
        )
        return layout, kept

    async def build_count_message(
        self,
        guild_id: int,
        config: Config,
        original: hikari.Message,
        counts: Counts,
        plus: hikari.UnicodeEmoji | hikari.CustomEmoji | None,
    ) -> tuple[str, list[hikari.api.MessageActionRowBuilder]]:
        """The line and the rows of a forward's count message in the guild's language, as `read_author_and_language`
        prepares them."""
        member, locale = await self.read_author_and_language(guild_id, config, original)
        return count_message_content(original, member, guild_id, counts, config, plus, self._catalog, locale)

    async def read_author_and_language(
        self, guild_id: int, config: Config, original: hikari.Message
    ) -> tuple[hikari.Member | None, str]:
        """The author as a member of the server, which the nickname needs, and the guild's language.

        Logs once per guild each setting posts cannot follow yet. Without the nickname setting, and without a member,
        such as for an author who left or a failed request, the member is `None` and posts name the author as without
        the setting.
        """
        for name in settings_not_built_yet(config):
            if (guild_id, name) not in self._logged_settings:
                self._logged_settings.add((guild_id, name))
                _LOGGER.info("Guild %s set %s, which posts cannot follow yet; they use the default", guild_id, name)
        member: hikari.Member | None = None
        if config.settings.name_style == NAME_STYLE_NICKNAME and original.webhook_id is None:
            # Without the members intent the cache keeps nicknames from whenever it saw the member.
            try:
                member = await self._bot.rest.fetch_member(guild_id, original.author.id)
            except hikari.HTTPError as exc:
                _LOGGER.warning(
                    "Could not read author %s of message %s in guild %s: %s",
                    original.author.id,
                    original.id,
                    guild_id,
                    type(exc).__name__,
                )
        return member, await self._languages.locale(guild_id)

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

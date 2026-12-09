from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable
from contextlib import asynccontextmanager

import grpc
import grpc.aio
from google.rpc import error_details_pb2, status_pb2  # pyright: ignore[reportMissingTypeStubs]
from librebots.hub.v1 import guilds_pb2, guilds_pb2_grpc
from librebots.hub.v1.guilds_pb2_grpc import GuildServiceStub
from librebots.hub.v1.privacy_pb2_grpc import PrivacyServiceStub
from librebots.hub.v1.stats_pb2_grpc import StatsServiceStub
from librebots.kit import Hub
from librebots.starboard.v1 import starboard_pb2, starboard_pb2_grpc

type WatchItem = starboard_pb2.WatchConfigResponse | grpc.StatusCode | None


class FakeConfigService(starboard_pb2_grpc.ConfigServiceServicer):
    """The hub's ConfigService as the tests script it.

    `GetConfig` stores and returns `default_config` for a guild without a config, as the hub does, and shows up in
    `reads`; `UpdateSettings` changes the masked settings of that config, and `SetEmojis` replaces its emojis. All
    three refuse a guild in `unregistered` once with `REASON_GUILD_NOT_REGISTERED`, as if the bot reported it right
    after; the two writes refuse with the reason in `refusal` when it is set. `SetTiers` replaces the tiers and shows
    up in `tiers`; it refuses as `SetEmojis` does, and with `UNAVAILABLE` while `unavailable` is set; a guild in
    `unregistered_for_tiers` it refuses once as unregistered, while the other calls know it. Each
    `WatchConfig` stream shows up in `streams` as a queue: the test puts messages into it, a status code to end the
    stream with that error, or `None` to end it normally.
    """

    def __init__(self) -> None:
        self.streams: asyncio.Queue[asyncio.Queue[WatchItem]] = asyncio.Queue()
        self.watched: list[starboard_pb2.WatchConfigRequest] = []
        self.reads: list[starboard_pb2.GetConfigRequest] = []
        self.updates: list[starboard_pb2.UpdateSettingsRequest] = []
        self.emojis: list[starboard_pb2.SetEmojisRequest] = []
        self.tiers: list[starboard_pb2.SetTiersRequest] = []
        self.resets: list[starboard_pb2.ResetSettingsRequest] = []
        self.configs: dict[int, starboard_pb2.Config] = {}
        self.unregistered: set[int] = set()
        self.unregistered_for_tiers: set[int] = set()
        self.refusal: str | None = None
        self.unavailable = False
        self.unreadable = False

    async def WatchConfig(
        self,
        request: starboard_pb2.WatchConfigRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.WatchConfigRequest, AsyncIterator[starboard_pb2.WatchConfigResponse]
        ],
    ) -> AsyncIterator[starboard_pb2.WatchConfigResponse]:
        self.watched.append(request)
        stream: asyncio.Queue[WatchItem] = asyncio.Queue()
        await self.streams.put(stream)
        while (item := await stream.get()) is not None:
            if isinstance(item, grpc.StatusCode):
                await context.abort(item, "the watch broke")
            yield item

    async def GetConfig(
        self,
        request: starboard_pb2.GetConfigRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.GetConfigRequest, Awaitable[starboard_pb2.GetConfigResponse]],
    ) -> starboard_pb2.GetConfigResponse:
        self.reads.append(request)
        if self.unreadable:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        if request.guild_id in self.unregistered:
            self.unregistered.discard(request.guild_id)
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        config = self.configs.setdefault(request.guild_id, default_config(request.guild_id))
        return starboard_pb2.GetConfigResponse(config=config)

    async def SetTiers(
        self,
        request: starboard_pb2.SetTiersRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.SetTiersRequest, Awaitable[starboard_pb2.SetTiersResponse]],
    ) -> starboard_pb2.SetTiersResponse:
        self.tiers.append(request)
        if self.unavailable:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        if request.guild_id in self.unregistered | self.unregistered_for_tiers:
            self.unregistered.discard(request.guild_id)
            self.unregistered_for_tiers.discard(request.guild_id)
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        if self.refusal is not None:
            await abort_with_reason(context, grpc.StatusCode.INVALID_ARGUMENT, self.refusal)
        config = self.configs.setdefault(request.guild_id, default_config(request.guild_id))
        del config.tiers[:]
        config.tiers.extend(sorted(request.tiers, key=lambda tier: tier.threshold))
        return starboard_pb2.SetTiersResponse(config=config)

    async def UpdateSettings(
        self,
        request: starboard_pb2.UpdateSettingsRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.UpdateSettingsRequest, Awaitable[starboard_pb2.UpdateSettingsResponse]
        ],
    ) -> starboard_pb2.UpdateSettingsResponse:
        self.updates.append(request)
        if self.unavailable:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        if request.settings.guild_id in self.unregistered:
            self.unregistered.discard(request.settings.guild_id)
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        if self.refusal is not None:
            await abort_with_reason(context, grpc.StatusCode.INVALID_ARGUMENT, self.refusal)
        guild_id = request.settings.guild_id
        config = self.configs.setdefault(guild_id, default_config(guild_id))
        request.update_mask.MergeMessage(request.settings, config.settings)
        return starboard_pb2.UpdateSettingsResponse(config=config)

    async def SetEmojis(
        self,
        request: starboard_pb2.SetEmojisRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.SetEmojisRequest, Awaitable[starboard_pb2.SetEmojisResponse]],
    ) -> starboard_pb2.SetEmojisResponse:
        self.emojis.append(request)
        if request.guild_id in self.unregistered:
            self.unregistered.discard(request.guild_id)
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        if self.refusal is not None:
            await abort_with_reason(context, grpc.StatusCode.INVALID_ARGUMENT, self.refusal)
        config = self.configs.setdefault(request.guild_id, default_config(request.guild_id))
        del config.emojis[:]
        config.emojis.extend(request.emojis)
        return starboard_pb2.SetEmojisResponse(config=config)

    async def ResetSettings(
        self,
        request: starboard_pb2.ResetSettingsRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.ResetSettingsRequest, Awaitable[starboard_pb2.ResetSettingsResponse]
        ],
    ) -> starboard_pb2.ResetSettingsResponse:
        self.resets.append(request)
        if self.unavailable:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        if not request.fields:
            self.configs.pop(request.guild_id, None)
        return starboard_pb2.ResetSettingsResponse()


class FakeEntryService(starboard_pb2_grpc.EntryServiceServicer):
    """The hub's EntryService as the tests script it.

    `GetEntry` finds an entry of `entries` by the id of its original, its post or its count message, and shows up in
    `lookups`. `ReportStars` shows up in `reports` and answers with the next of `answers`, `ACTION_NONE` when none is
    left. `ConfirmPost` shows up in `confirmations`; it fails with `UNAVAILABLE` while `unavailable` is above 0,
    counting it down, and otherwise answers `confirmed`, by default a kept post with the counts last reported for
    that message. `ConfirmPostDeleted` shows up in `deleted`, or fails with `UNAVAILABLE` while `deletions_fail`.
    `RemoveEntry` shows up in `removals` and answers with the post of the message's entry in `entries` when it
    deletes the post, removing the entry. `MarkPostRemoved` shows up in `marks` and answers with the next of
    `mark_answers`, `ACTION_NONE` when none is left. `TakePostsToDelete` shows up in `takes` and answers with the next
    of `listed`, nothing when none is left. `GetFigures` answers `figures`. With `broken` set, every call but
    `ConfirmPost` and `ConfirmPostDeleted` fails with `INTERNAL`.
    """

    def __init__(self) -> None:
        self.entries: list[starboard_pb2.Entry] = []
        self.lookups: list[starboard_pb2.GetEntryRequest] = []
        self.reports: list[starboard_pb2.ReportStarsRequest] = []
        self.answers: list[starboard_pb2.ReportStarsResponse] = []
        self.confirmations: list[starboard_pb2.ConfirmPostRequest] = []
        self.confirmed: starboard_pb2.ConfirmPostResponse | None = None
        self.unavailable = 0
        self.deleted: list[starboard_pb2.ConfirmPostDeletedRequest] = []
        self.deletions_fail = False
        self.removals: list[starboard_pb2.RemoveEntryRequest] = []
        self.marks: list[starboard_pb2.MarkPostRemovedRequest] = []
        self.mark_answers: list[starboard_pb2.MarkPostRemovedResponse] = []
        self.takes: list[starboard_pb2.TakePostsToDeleteRequest] = []
        self.listed: list[list[starboard_pb2.PostToDelete]] = []
        self.figures = starboard_pb2.GetFiguresResponse()
        self.broken = False

    async def GetEntry(
        self,
        request: starboard_pb2.GetEntryRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.GetEntryRequest, Awaitable[starboard_pb2.GetEntryResponse]],
    ) -> starboard_pb2.GetEntryResponse:
        self.lookups.append(request)
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        for entry in self.entries:
            if entry.guild_id == request.guild_id and request.message_id in (
                entry.message_id,
                entry.post.message_id,
                entry.post.count_message_id,
            ):
                return starboard_pb2.GetEntryResponse(entry=entry)
        return starboard_pb2.GetEntryResponse()

    async def ReportStars(
        self,
        request: starboard_pb2.ReportStarsRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.ReportStarsRequest, Awaitable[starboard_pb2.ReportStarsResponse]
        ],
    ) -> starboard_pb2.ReportStarsResponse:
        self.reports.append(request)
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        if not self.answers:
            return starboard_pb2.ReportStarsResponse(action=starboard_pb2.ACTION_NONE)
        return self.answers.pop(0)

    async def ConfirmPost(
        self,
        request: starboard_pb2.ConfirmPostRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.ConfirmPostRequest, Awaitable[starboard_pb2.ConfirmPostResponse]
        ],
    ) -> starboard_pb2.ConfirmPostResponse:
        self.confirmations.append(request)
        if self.unavailable > 0:
            self.unavailable -= 1
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        if self.confirmed is not None:
            return self.confirmed
        last = next(
            report
            for report in reversed(self.reports)
            if (report.guild_id, report.message_id) == (request.guild_id, request.message_id)
        )
        return starboard_pb2.ConfirmPostResponse(kept=True, upvotes=last.upvotes, downvotes=last.downvotes)

    async def RemoveEntry(
        self,
        request: starboard_pb2.RemoveEntryRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.RemoveEntryRequest, Awaitable[starboard_pb2.RemoveEntryResponse]
        ],
    ) -> starboard_pb2.RemoveEntryResponse:
        self.removals.append(request)
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        entry = next(
            (
                entry
                for entry in self.entries
                if (entry.guild_id, entry.message_id) == (request.guild_id, request.message_id)
            ),
            None,
        )
        if entry is None or not request.delete_post:
            return starboard_pb2.RemoveEntryResponse()
        self.entries.remove(entry)
        return starboard_pb2.RemoveEntryResponse(post=entry.post if entry.HasField("post") else None)

    async def MarkPostRemoved(
        self,
        request: starboard_pb2.MarkPostRemovedRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.MarkPostRemovedRequest, Awaitable[starboard_pb2.MarkPostRemovedResponse]
        ],
    ) -> starboard_pb2.MarkPostRemovedResponse:
        self.marks.append(request)
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        if not self.mark_answers:
            return starboard_pb2.MarkPostRemovedResponse(action=starboard_pb2.ACTION_NONE)
        return self.mark_answers.pop(0)

    async def TakePostsToDelete(
        self,
        request: starboard_pb2.TakePostsToDeleteRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.TakePostsToDeleteRequest, Awaitable[starboard_pb2.TakePostsToDeleteResponse]
        ],
    ) -> starboard_pb2.TakePostsToDeleteResponse:
        self.takes.append(request)
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        return starboard_pb2.TakePostsToDeleteResponse(posts=self.listed.pop(0) if self.listed else [])

    async def ConfirmPostDeleted(
        self,
        request: starboard_pb2.ConfirmPostDeletedRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.ConfirmPostDeletedRequest, Awaitable[starboard_pb2.ConfirmPostDeletedResponse]
        ],
    ) -> starboard_pb2.ConfirmPostDeletedResponse:
        if self.deletions_fail:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "the hub is gone")
        self.deleted.append(request)
        return starboard_pb2.ConfirmPostDeletedResponse()

    async def GetFigures(
        self,
        request: starboard_pb2.GetFiguresRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.GetFiguresRequest, Awaitable[starboard_pb2.GetFiguresResponse]],
    ) -> starboard_pb2.GetFiguresResponse:
        if self.broken:
            await context.abort(grpc.StatusCode.INTERNAL, "the hub broke")
        return self.figures


class FakeGuildService(guilds_pb2_grpc.GuildServiceServicer):
    """The hub's GuildService for the guilds in `locales`, the only ones it knows.

    The tests report guilds through a stand-in `GuildReporter` and do not follow language changes, so those calls fail.
    """

    def __init__(self) -> None:
        self.locales: dict[int, str] = {}

    async def GuildJoined(
        self,
        request: guilds_pb2.GuildJoinedRequest,
        context: grpc.aio.ServicerContext[guilds_pb2.GuildJoinedRequest, Awaitable[guilds_pb2.GuildJoinedResponse]],
    ) -> guilds_pb2.GuildJoinedResponse:
        await context.abort(grpc.StatusCode.UNIMPLEMENTED, "the tests report guilds through a stand-in")

    async def GuildLeft(
        self,
        request: guilds_pb2.GuildLeftRequest,
        context: grpc.aio.ServicerContext[guilds_pb2.GuildLeftRequest, Awaitable[guilds_pb2.GuildLeftResponse]],
    ) -> guilds_pb2.GuildLeftResponse:
        await context.abort(grpc.StatusCode.UNIMPLEMENTED, "the tests report guilds through a stand-in")

    async def SyncGuilds(
        self,
        request: guilds_pb2.SyncGuildsRequest,
        context: grpc.aio.ServicerContext[guilds_pb2.SyncGuildsRequest, Awaitable[guilds_pb2.SyncGuildsResponse]],
    ) -> guilds_pb2.SyncGuildsResponse:
        await context.abort(grpc.StatusCode.UNIMPLEMENTED, "the tests report guilds through a stand-in")

    async def WatchGuildSettings(
        self,
        request: guilds_pb2.WatchGuildSettingsRequest,
        context: grpc.aio.ServicerContext[
            guilds_pb2.WatchGuildSettingsRequest, AsyncIterator[guilds_pb2.WatchGuildSettingsResponse]
        ],
    ) -> AsyncIterator[guilds_pb2.WatchGuildSettingsResponse]:
        await context.abort(grpc.StatusCode.UNIMPLEMENTED, "the tests do not follow language changes")
        yield guilds_pb2.WatchGuildSettingsResponse()

    async def GetGuildSettings(
        self,
        request: guilds_pb2.GetGuildSettingsRequest,
        context: grpc.aio.ServicerContext[
            guilds_pb2.GetGuildSettingsRequest, Awaitable[guilds_pb2.GetGuildSettingsResponse]
        ],
    ) -> guilds_pb2.GetGuildSettingsResponse:
        if request.guild_id not in self.locales:
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        settings = guilds_pb2.GuildSettings(guild_id=request.guild_id, locale=self.locales[request.guild_id])
        return guilds_pb2.GetGuildSettingsResponse(settings=settings)

    async def UpdateGuildSettings(
        self,
        request: guilds_pb2.UpdateGuildSettingsRequest,
        context: grpc.aio.ServicerContext[
            guilds_pb2.UpdateGuildSettingsRequest, Awaitable[guilds_pb2.UpdateGuildSettingsResponse]
        ],
    ) -> guilds_pb2.UpdateGuildSettingsResponse:
        if request.guild_id not in self.locales:
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        self.locales[request.guild_id] = request.locale
        settings = guilds_pb2.GuildSettings(guild_id=request.guild_id, locale=request.locale)
        return guilds_pb2.UpdateGuildSettingsResponse(settings=settings)


def default_config(guild_id: int) -> starboard_pb2.Config:
    """The config hub 0.3.0 creates for a guild that has none."""
    settings = starboard_pb2.Settings(
        guild_id=guild_id,
        required=3,
        react_on_post=starboard_pb2.REACT_ON_POST_UPVOTE,
        sync_edits=True,
        sync_deletes=True,
        on_post_deleted=starboard_pb2.ON_POST_DELETED_FREEZE,
        name_style=starboard_pb2.NAME_STYLE_DISPLAY_NAME,
        show_avatar=True,
        show_reply=True,
        jump_link=starboard_pb2.JUMP_LINK_MENTION,
        post_style=starboard_pb2.POST_STYLE_COPY,
        max_content=1000,
        max_images=4,
        max_embeds=4,
    )
    star = starboard_pb2.BoardEmoji(emoji=starboard_pb2.Emoji(unicode="⭐"), kind=starboard_pb2.EMOJI_KIND_UP)
    return starboard_pb2.Config(settings=settings, emojis=[star])


async def abort_with_reason[Request, Response](
    context: grpc.aio.ServicerContext[Request, Response], code: grpc.StatusCode, reason: str
) -> None:
    status = status_pb2.Status(code=code.value[0], message="refused")
    status.details.add().Pack(error_details_pb2.ErrorInfo(reason=reason, domain="hub.libre-bots"))
    await context.abort(code, "refused", trailing_metadata=(("grpc-status-details-bin", status.SerializeToString()),))


@asynccontextmanager
async def serving(
    configs: FakeConfigService, guilds: FakeGuildService | None = None, entries: FakeEntryService | None = None
) -> AsyncGenerator[Hub]:
    server = grpc.aio.server()
    starboard_pb2_grpc.add_ConfigServiceServicer_to_server(configs, server)
    if guilds is not None:
        guilds_pb2_grpc.add_GuildServiceServicer_to_server(guilds, server)
    if entries is not None:
        starboard_pb2_grpc.add_EntryServiceServicer_to_server(entries, server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    try:
        yield Hub(
            channel=channel,
            version="test",
            guilds=GuildServiceStub(channel),
            privacy=PrivacyServiceStub(channel),
            stats=StatsServiceStub(channel),
        )
    finally:
        await channel.close()
        await server.stop(0)

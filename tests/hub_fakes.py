from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable
from contextlib import asynccontextmanager

import grpc
import grpc.aio
from google.rpc import error_details_pb2, status_pb2  # pyright: ignore[reportMissingTypeStubs]
from librebots.starboard.v1 import starboard_pb2, starboard_pb2_grpc
from librebots.starboard.v1.starboard_pb2_grpc import ConfigServiceStub

type WatchItem = starboard_pb2.WatchConfigResponse | grpc.StatusCode | None


class FakeConfigService(starboard_pb2_grpc.ConfigServiceServicer):
    """The hub's ConfigService as the tests script it.

    Each `WatchConfig` stream shows up in `streams` as a queue: the test puts messages into it, a status code to end
    the stream with that error, or `None` to end it normally.
    """

    def __init__(self) -> None:
        self.streams: asyncio.Queue[asyncio.Queue[WatchItem]] = asyncio.Queue()
        self.watched: list[starboard_pb2.WatchConfigRequest] = []
        self.updates: list[starboard_pb2.UpdateSettingsRequest] = []
        self.emojis: list[starboard_pb2.SetEmojisRequest] = []
        self.resets: list[starboard_pb2.ResetSettingsRequest] = []
        self.configs: dict[int, starboard_pb2.Config] = {}
        self.unregistered: set[int] = set()
        self.refusal: str | None = None
        self.unavailable = False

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
        return starboard_pb2.GetConfigResponse(config=self.configs.get(request.guild_id))

    async def SetTiers(
        self,
        request: starboard_pb2.SetTiersRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.SetTiersRequest, Awaitable[starboard_pb2.SetTiersResponse]],
    ) -> starboard_pb2.SetTiersResponse:
        await context.abort(grpc.StatusCode.UNIMPLEMENTED, "the bot does not set tiers yet")

    async def UpdateSettings(
        self,
        request: starboard_pb2.UpdateSettingsRequest,
        context: grpc.aio.ServicerContext[
            starboard_pb2.UpdateSettingsRequest, Awaitable[starboard_pb2.UpdateSettingsResponse]
        ],
    ) -> starboard_pb2.UpdateSettingsResponse:
        self.updates.append(request)
        if request.settings.guild_id in self.unregistered:
            self.unregistered.discard(request.settings.guild_id)
            await abort_with_reason(context, grpc.StatusCode.NOT_FOUND, "REASON_GUILD_NOT_REGISTERED")
        if self.refusal is not None:
            await abort_with_reason(context, grpc.StatusCode.INVALID_ARGUMENT, self.refusal)
        return starboard_pb2.UpdateSettingsResponse(config=starboard_pb2.Config(settings=request.settings))

    async def SetEmojis(
        self,
        request: starboard_pb2.SetEmojisRequest,
        context: grpc.aio.ServicerContext[starboard_pb2.SetEmojisRequest, Awaitable[starboard_pb2.SetEmojisResponse]],
    ) -> starboard_pb2.SetEmojisResponse:
        self.emojis.append(request)
        return starboard_pb2.SetEmojisResponse()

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
        return starboard_pb2.ResetSettingsResponse()


async def abort_with_reason[Request, Response](
    context: grpc.aio.ServicerContext[Request, Response], code: grpc.StatusCode, reason: str
) -> None:
    status = status_pb2.Status(code=code.value[0], message="refused")
    status.details.add().Pack(error_details_pb2.ErrorInfo(reason=reason, domain="hub.libre-bots"))
    await context.abort(code, "refused", trailing_metadata=(("grpc-status-details-bin", status.SerializeToString()),))


@asynccontextmanager
async def serving(fake: FakeConfigService) -> AsyncGenerator[ConfigServiceStub]:
    server = grpc.aio.server()
    starboard_pb2_grpc.add_ConfigServiceServicer_to_server(fake, server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    try:
        yield ConfigServiceStub(channel)
    finally:
        await channel.close()
        await server.stop(0)

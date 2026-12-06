from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import create_autospec

import grpc.aio
import hikari
import lightbulb
import pytest
from conftest import ENVIRONMENT
from librebots.kit import ApplicationEmojis, Catalog, Config, Hub, HubUnavailableError, Presence, connect_hub

from starboard import __main__ as bot_main
from starboard.app import EMOJIS, build_bot
from starboard.ext.stars.tasks import MessageTasks


@pytest.fixture(autouse=True)
def no_event_loop_left() -> Iterator[None]:
    yield
    asyncio.set_event_loop(None)


def test_version_prints_the_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert bot_main.main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.0.0"


def test_version_prints_a_release_candidate_as_tagged(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(bot_main, "version", {"librebots-starboard": "1.2.3rc4"}.__getitem__)

    assert bot_main.main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "1.2.3-rc.4"


def test_an_invalid_configuration_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("DISCORD_TOKEN_FILE", raising=False)

    assert bot_main.main([]) == 1
    assert "The configuration is not valid" in capsys.readouterr().err


def test_a_hub_that_cannot_be_reached_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    connect = create_autospec(connect_hub, side_effect=HubUnavailableError("the hub did not answer"))
    monkeypatch.setattr(bot_main, "connect_hub", connect)

    with caplog.at_level(logging.ERROR, logger="starboard"):
        assert bot_main.main([]) == 1
    assert "Not starting, because the hub cannot be used" in caplog.text


def test_the_start_loads_the_emojis_before_the_shards_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    hub = create_autospec(Hub, instance=True)
    hub.channel = create_autospec(grpc.aio.Channel, instance=True)
    monkeypatch.setattr(bot_main, "connect_hub", create_autospec(connect_hub, return_value=hub))
    application = create_autospec(hikari.Application, instance=True)
    loaded: list[tuple[hikari.SnowflakeishOr[hikari.PartialApplication], Path | None]] = []

    async def fetch_application(_: hikari.impl.RESTClientImpl) -> hikari.Application:
        return application

    async def load(
        _: ApplicationEmojis, owner: hikari.SnowflakeishOr[hikari.PartialApplication], folder: Path | None = None
    ) -> None:
        loaded.append((owner, folder))

    async def start_until_the_shards_connect(bot: hikari.GatewayBot) -> None:
        await bot.event_manager.dispatch(hikari.StartingEvent(app=bot), return_tasks=True)

    def run(bot: hikari.GatewayBot, **_: object) -> None:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(start_until_the_shards_connect(bot))
        loop.close()

    monkeypatch.setattr(hikari.impl.RESTClientImpl, "fetch_application", fetch_application)
    # The real load would read src/starboard/assets/emojis, which only a checkout with the brand files has.
    monkeypatch.setattr(ApplicationEmojis, "load", load)
    monkeypatch.setattr(hikari.GatewayBot, "run", run)

    assert bot_main.main([]) == 0
    assert loaded == [(application, EMOJIS)]


def test_stopping_lets_the_message_tasks_finish_before_the_hub_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    order: list[str] = []
    hub = create_autospec(Hub, instance=True)
    hub.channel = create_autospec(grpc.aio.Channel, instance=True)
    hub.close.side_effect = lambda: order.append("hub closed")

    async def close(_: MessageTasks, timeout: float) -> None:
        order.append(f"tasks given {timeout} seconds")

    monkeypatch.setattr(bot_main, "connect_hub", create_autospec(connect_hub, return_value=hub))
    monkeypatch.setattr(MessageTasks, "close", close)

    async def stop(bot: hikari.GatewayBot) -> None:
        await bot.event_manager.dispatch(hikari.StoppingEvent(app=bot), return_tasks=True)

    def run(bot: hikari.GatewayBot, **_: object) -> None:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(stop(bot))
        loop.close()

    monkeypatch.setattr(hikari.GatewayBot, "run", run)

    assert bot_main.main([]) == 0
    assert order == [f"tasks given {bot_main.TASKS_FINISH_WITHIN} seconds", "hub closed"]


def test_the_start_registers_the_status_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    hub = create_autospec(Hub, instance=True)
    hub.channel = create_autospec(grpc.aio.Channel, instance=True)
    monkeypatch.setattr(bot_main, "connect_hub", create_autospec(connect_hub, return_value=hub))
    clients: list[lightbulb.Client] = []
    keys: list[str] = []

    def build_and_keep_the_client(
        config: Config, *, sync_commands: bool
    ) -> tuple[hikari.GatewayBot, lightbulb.Client, Catalog]:
        built = build_bot(config, sync_commands=sync_commands)
        clients.append(built[1])
        return built

    async def read_the_presence() -> None:
        async with clients[0].di.enter_context(lightbulb.di.Contexts.DEFAULT) as container:
            presence = await container.get(Presence)
        keys.extend(line.key for line in presence.lines)

    def run(_: hikari.GatewayBot, **__: object) -> None:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(read_the_presence())
        loop.close()

    monkeypatch.setattr(bot_main, "build_bot", build_and_keep_the_client)
    monkeypatch.setattr(hikari.GatewayBot, "run", run)

    assert bot_main.main([]) == 0
    assert keys == [
        "bot-presence-posts",
        "bot-presence-stars-align",
        "bot-presence-stars",
        "bot-presence-hall-of-fame",
        "bot-presence-boards",
        "bot-presence-shooting-stars",
    ]

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator
from unittest.mock import create_autospec

import pytest
from conftest import ENVIRONMENT
from librebots.kit import HubUnavailableError, connect_hub

from starboard import __main__ as bot_main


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

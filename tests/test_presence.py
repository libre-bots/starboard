from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Mapping
from unittest.mock import create_autospec

import hikari
import pytest
from hub_fakes import FakeConfigService, FakeEntryService, serving
from librebots.kit import Catalog, Config, Presence, PresenceLine
from librebots.starboard.v1.starboard_pb2 import GetFiguresResponse
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

from starboard.app import build_bot
from starboard.presence import build_presence


@pytest.fixture
def catalog(config: Config) -> Catalog:
    _, _, catalog = build_bot(config, sync_commands=False)
    return catalog


@pytest.fixture
def hub_entries() -> FakeEntryService:
    return FakeEntryService()


@pytest.fixture
async def presence(hub_entries: FakeEntryService) -> AsyncGenerator[Presence]:
    async with serving(FakeConfigService(), entries=hub_entries) as hub:
        yield build_presence(EntryServiceStub(hub.channel))


def line_with_key(presence: Presence, key: str) -> PresenceLine:
    (line,) = [line for line in presence.lines if line.key == key]
    return line


async def text_of(line: PresenceLine, catalog: Catalog) -> str | None:
    figures: Mapping[str, int | str] | None = {} if line.figures is None else await line.figures()
    if figures is None:
        return None
    return catalog.text("en-US", line.key, **figures)


def test_the_six_lines_come_in_order() -> None:
    presence = build_presence(create_autospec(EntryServiceStub, instance=True))

    assert [(line.activity, line.key) for line in presence.lines] == [
        (hikari.ActivityType.WATCHING, "bot-presence-posts"),
        (hikari.ActivityType.WATCHING, "bot-presence-stars-align"),
        (hikari.ActivityType.PLAYING, "bot-presence-stars"),
        (hikari.ActivityType.COMPETING, "bot-presence-hall-of-fame"),
        (hikari.ActivityType.WATCHING, "bot-presence-boards"),
        (hikari.ActivityType.WATCHING, "bot-presence-shooting-stars"),
    ]


async def test_the_lines_without_figures_read_as_written(catalog: Catalog) -> None:
    presence = build_presence(create_autospec(EntryServiceStub, instance=True))

    texts = [await text_of(line, catalog) for line in presence.lines if line.figures is None]

    assert texts == ["the stars align 🌟", "the hall of fame 💫", "for shooting stars 🌟"]


async def test_the_live_lines_show_the_hub_figures_grouped(
    presence: Presence, hub_entries: FakeEntryService, catalog: Catalog
) -> None:
    hub_entries.figures = GetFiguresResponse(posts=12345, stars=98765, boards=1234)

    texts = [await text_of(line, catalog) for line in presence.lines if line.figures is not None]

    assert texts == ["12,345 starred messages ⭐", "with 98,765 stars ✨", "over 1,234 starboards ⭐"]


async def test_the_live_lines_speak_of_one(presence: Presence, hub_entries: FakeEntryService, catalog: Catalog) -> None:
    hub_entries.figures = GetFiguresResponse(posts=1, stars=1, boards=1)

    texts = [await text_of(line, catalog) for line in presence.lines if line.figures is not None]

    assert texts == ["1 starred message ⭐", "with 1 star ✨", "over 1 starboard ⭐"]


@pytest.mark.parametrize("key", ["bot-presence-posts", "bot-presence-stars", "bot-presence-boards"])
async def test_a_figure_of_0_skips_its_line(presence: Presence, hub_entries: FakeEntryService, key: str) -> None:
    hub_entries.figures = GetFiguresResponse(
        posts=0 if key == "bot-presence-posts" else 5,
        stars=0 if key == "bot-presence-stars" else 5,
        boards=0 if key == "bot-presence-boards" else 5,
    )
    figures = line_with_key(presence, key).figures
    assert figures is not None

    assert await figures() is None


@pytest.mark.parametrize("key", ["bot-presence-posts", "bot-presence-stars", "bot-presence-boards"])
async def test_a_hub_error_skips_the_line_with_one_warning(
    presence: Presence, hub_entries: FakeEntryService, key: str, caplog: pytest.LogCaptureFixture
) -> None:
    hub_entries.broken = True
    figures = line_with_key(presence, key).figures
    assert figures is not None

    with caplog.at_level(logging.WARNING, logger="starboard.presence"):
        assert await figures() is None

    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    assert "GetFigures failed with INTERNAL" in record.getMessage()
    assert record.exc_info is None

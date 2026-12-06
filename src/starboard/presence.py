from __future__ import annotations

import logging
from functools import partial
from typing import Literal

import hikari
from librebots.kit import HubError, Presence, PresenceLine, call_hub
from librebots.starboard.v1.starboard_pb2 import GetFiguresRequest
from librebots.starboard.v1.starboard_pb2_grpc import EntryServiceStub

__all__ = ["build_presence"]

_LOGGER = logging.getLogger(__name__)
_HUB_TIMEOUT = 5


def build_presence(entries: EntryServiceStub) -> Presence:
    """Return the bot's own status lines; the starred messages, stars and starboards are counted by the hub."""
    return Presence(
        lines=(
            PresenceLine(
                activity=hikari.ActivityType.WATCHING,
                key="bot-presence-posts",
                figures=partial(_read_figure, entries, "posts"),
            ),
            PresenceLine(activity=hikari.ActivityType.WATCHING, key="bot-presence-stars-align"),
            PresenceLine(
                activity=hikari.ActivityType.PLAYING,
                key="bot-presence-stars",
                figures=partial(_read_figure, entries, "stars"),
            ),
            PresenceLine(activity=hikari.ActivityType.COMPETING, key="bot-presence-hall-of-fame"),
            PresenceLine(
                activity=hikari.ActivityType.WATCHING,
                key="bot-presence-boards",
                figures=partial(_read_figure, entries, "boards"),
            ),
            PresenceLine(activity=hikari.ActivityType.WATCHING, key="bot-presence-shooting-stars"),
        )
    )


async def _read_figure(entries: EntryServiceStub, name: Literal["posts", "stars", "boards"]) -> dict[str, int] | None:
    try:
        figures = await call_hub("GetFigures", entries.GetFigures(GetFiguresRequest(), timeout=_HUB_TIMEOUT))
    except HubError as exc:
        _LOGGER.warning("Skipping the %s in the presence: %s", name, exc)
        return None
    count: int = getattr(figures, name)
    return {name: count} if count > 0 else None

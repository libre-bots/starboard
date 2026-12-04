from __future__ import annotations

import logging

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import ConfirmPostDeletedRequest
from stars_bot import BOARD, GUILD, ME, Discord, Engine, StarsHub, message, user

from starboard.ext.stars.deleting import delete_post_message

POST = 600
CONFIRMED = [ConfirmPostDeletedRequest(guild_id=GUILD, message_id=POST)]


def forbidden() -> hikari.ForbiddenError:
    return hikari.ForbiddenError(url="", headers={}, raw_body="", message="Missing Permissions", code=50013)


async def test_deletes_the_bots_own_post_and_confirms_it(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    discord.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))

    await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    discord.rest.delete_message.assert_awaited_once_with(BOARD, POST)
    assert entries.deleted == CONFIRMED


async def test_leaves_a_message_the_bot_did_not_write_and_confirms_it(
    engine: Engine, discord: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    discord.add(message(POST, BOARD, user(1, "bob"), "not a post"))

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.deleting"):
        await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    discord.rest.delete_message.assert_not_awaited()
    assert entries.deleted == CONFIRMED
    assert f"Left message {POST} in channel {BOARD} of guild {GUILD} alone" in caplog.text


@pytest.mark.parametrize(("message_text", "code"), [("Unknown Message", 10008), ("Unknown Channel", 10003)])
async def test_confirms_a_message_discord_does_not_know(
    engine: Engine, discord: Discord, stars_hub: StarsHub, message_text: str, code: int
) -> None:
    entries, _, _ = stars_hub
    discord.rest.fetch_message.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message=message_text, code=code
    )

    await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    discord.rest.delete_message.assert_not_awaited()
    assert entries.deleted == CONFIRMED


async def test_confirms_a_post_that_went_while_it_was_deleted(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    discord.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))
    discord.rest.delete_message.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message="Unknown Message", code=10008
    )

    await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    assert entries.deleted == CONFIRMED


async def test_does_not_confirm_a_post_discord_refuses_to_read(
    engine: Engine, discord: Discord, stars_hub: StarsHub
) -> None:
    entries, _, _ = stars_hub
    discord.rest.fetch_message.side_effect = forbidden()

    await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    discord.rest.delete_message.assert_not_awaited()
    assert entries.deleted == []


async def test_does_not_confirm_a_post_discord_refuses_to_delete(
    engine: Engine, discord: Discord, stars_hub: StarsHub, caplog: pytest.LogCaptureFixture
) -> None:
    entries, _, _ = stars_hub
    discord.add(message(POST, BOARD, user(ME, "librestarboard", bot=True), ""))
    discord.rest.delete_message.side_effect = forbidden()

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.deleting"):
        await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    assert entries.deleted == []
    assert "Missing Permissions" in caplog.text


async def test_does_nothing_in_a_guild_the_bot_is_not_in(engine: Engine, discord: Discord, stars_hub: StarsHub) -> None:
    entries, _, _ = stars_hub
    discord.cache.get_guild.return_value = None

    await delete_post_message(discord.bot, engine.entries, GUILD, BOARD, POST)

    discord.rest.fetch_message.assert_not_awaited()
    assert entries.deleted == []

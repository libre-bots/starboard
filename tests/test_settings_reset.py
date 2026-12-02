from __future__ import annotations

import hikari
from librebots.starboard.v1.starboard_pb2 import Config, ResetSettingsRequest, Settings
from settings_bot import (
    BOARD_HEADER,
    BUTTON_ICONS,
    CHANNEL,
    ERROR_ICON,
    GUILD,
    OFF_SWITCH,
    SUCCESS_ICON,
    WARNING_ICON,
    FakeHub,
    Modal,
    Screen,
    SettingsBot,
)


async def test_reset_asks_for_the_server_name_before_it_deletes(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    question = await bot.command("reset")
    modal = Modal(await bot.click(question, "Reset the starboard"))
    assert configs.resets == []
    submitted = await bot.submit(modal, "  starboard TEST ")

    assert question.texts[0] == f"### {WARNING_ICON} Reset the starboard?"
    assert question.texts[2] == "-# This can't be undone. Posts already on the board stay."
    assert question.rows == [["Reset the starboard", "Cancel"]]
    assert question.buttons["Reset the starboard"]["style"] == hikari.ButtonStyle.DANGER
    assert question.buttons["Reset the starboard"]["emoji"] == BUTTON_ICONS["reset"]
    assert "emoji" not in question.buttons["Cancel"]
    assert question.accent == 0xE24B4A
    assert (modal.title, modal.fields[0]["placeholder"]) == ("Reset the starboard", "Starboard Test")
    assert configs.resets == [ResetSettingsRequest(guild_id=GUILD)]
    deferred = submitted.create_initial_response.await_args
    assert deferred is not None
    assert deferred.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_UPDATE
    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    assert Screen(edited.kwargs["components"]).texts[0] == f"### {SUCCESS_ICON} Starboard reset"


async def test_reset_done_mentions_settings_board(bot: SettingsBot) -> None:
    modal = Modal(await bot.click(await bot.command("reset"), "Reset the starboard"))
    submitted = await bot.submit(modal, "Starboard Test")

    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    assert Screen(edited.kwargs["components"]).texts == [
        f"### {SUCCESS_ICON} Starboard reset",
        "The starboard is off and its settings are gone.",
        "-# Set it up again with </settings board:900>.",
    ]


async def test_board_starts_over_after_a_reset(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=5))

    modal = Modal(await bot.click(await bot.command("reset"), "Reset the starboard"))
    await bot.submit(modal, "Starboard Test")
    screen = await bot.command("board")

    assert screen.texts == [
        BOARD_HEADER,
        "### Channel\nNo channel yet\n-# Choose one in the menu below.",
        "### Status",
    ]
    assert screen.switch("Status") == OFF_SWITCH


async def test_reset_keeps_the_board_when_the_name_does_not_match(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    modal = Modal(await bot.click(await bot.command("reset"), "Reset the starboard"))
    submitted = await bot.submit(modal, "Starboard")

    assert configs.resets == []
    answer = submitted.create_initial_response.await_args
    assert answer is not None
    assert answer.args[0] == hikari.ResponseType.MESSAGE_CREATE
    assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
    assert Screen(answer.kwargs["components"]).texts == [
        f"### {ERROR_ICON} Nothing reset",
        "The name doesn't match this server's, so the starboard stays as it is.",
        "-# Type the server's name as Discord shows it.",
    ]


async def test_reset_does_not_claim_a_result_it_could_not_confirm(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.unavailable = True

    modal = Modal(await bot.click(await bot.command("reset"), "Reset the starboard"))
    submitted = await bot.submit(modal, "Starboard Test")

    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    unconfirmed = Screen(edited.kwargs["components"])
    assert unconfirmed.accent == 0xE24B4A
    assert unconfirmed.texts == [
        f"### {ERROR_ICON} Reset not confirmed",
        "I couldn't reach my data to finish, so I don't know whether the starboard was reset.",
        "-# Check again with </settings reset:900> in a minute.",
    ]


async def test_reset_keeps_the_board_when_cancelled(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    await bot.click(await bot.command("reset"), "Cancel")

    assert configs.resets == []
    assert bot.updated_screen().texts == [f"### {SUCCESS_ICON} Starboard kept", "Nothing changed."]

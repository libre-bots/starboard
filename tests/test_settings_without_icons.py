from __future__ import annotations

from typing import Any

import hikari
import pytest
from librebots.starboard.v1.starboard_pb2 import EMOJI_KIND_UP, BoardEmoji, Config, Emoji, Settings
from settings_bot import CHANNEL, GUILD, OVERVIEW_HEADER, FakeHub, Modal, Screen, SettingsBot

ALL_FIVE = "View Channel, Send Messages, Read Message History, Add Reactions, Attach Files"
ON = hikari.CommandInteractionOption(name="active", type=hikari.OptionType.BOOLEAN, value=True, options=None)


def buttons(screen: Screen) -> list[dict[str, Any]]:
    accessories = [accessory for accessory in screen.sections.values() if "label" in accessory]
    return [*accessories, *screen.buttons.values()]


async def test_the_overview_reads_well_without_icons(bot_without_icons: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(
        settings=Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=3),
        emojis=[BoardEmoji(emoji=Emoji(unicode="⭐"), kind=EMOJI_KIND_UP)],
    )
    bot_without_icons.cache.get_guild_channel.return_value = None

    screen = await bot_without_icons.command("overview")

    assert screen.texts == [
        OVERVIEW_HEADER,
        "### Board\n-# Where starred messages are posted, and whether the board is on.",
        f"> **I'm missing permissions in <#200>**\n> {ALL_FIVE}",
        "### Counting\n-# How many reactions bring a message to the board, and which ones count.",
        "### Emojis\n-# The reactions that count for or against a message.",
        "### Behaviour\n-# How posts follow their messages, and how I react to them.",
        "### Post\n-# How posts look: copy or forward, name, link and limits.",
        "### Tiers\n-# How posts change their emoji and colour as their count grows.",
        "### Language\n-# The language I use for messages everyone on the server can see.",
    ]
    assert [(button["label"], "emoji" in button) for button in buttons(screen)] == [("Open", False)] * 7


@pytest.mark.parametrize(
    ("area", "texts", "labels"),
    [
        (
            "Board",
            [
                "# Board\n-# Where starred messages are posted, and whether the board is on.",
                "### Channel\nNo channel yet\n-# Choose one in the menu below.",
                "### Status",
            ],
            ["Off", "Back to overview"],
        ),
        (
            "Counting",
            [
                "# Counting\n-# How many reactions bring a message to the board, and which ones count.",
                "### Reactions needed\n```py\n3\n```",
                "### Post removed at\n```py\n2\n```\n"
                "-# One below the reactions needed, as long as you set nothing else.",
                "### Count own reactions",
                "### Allow bot messages",
            ],
            ["Change numbers", "Off", "On", "Back to overview"],
        ),
        (
            "Emojis",
            [
                "# Emojis\n-# The reactions that count for or against a message.",
                "### Plus\n-# Count for a message\n> # ⭐",
                "### Minus\n-# Count against a message\n> *none*",
                "-# 1 of 10 emojis, plus and minus together",
            ],
            ["Change emojis", "Back to overview"],
        ),
        (
            "Behaviour",
            [
                "# Behaviour\n-# How posts follow their messages, and how I react to them.",
                "### Follow edits\n-# When someone edits a starred message, I update its copied post.",
                "### Follow deletions\n-# When someone deletes a starred message, I delete its post too.",
                "### When a post is deleted\n-# What happens when someone deletes a post on the board by hand.",
                "### My reactions on posts\n-# Which emojis I react with on a post when I post a message.",
            ],
            ["On", "On", "Back to overview"],
        ),
        (
            "Post",
            [
                "# Post\n-# How posts look: copy or forward, name, link and limits.",
                "### Post style\n-# How I post a message on the board: as a copy I build, or as a Discord forward.",
                "### Author's name\n-# Which of the author's names the post shows.",
                "### Mention the author\n-# The post mentions the author without a ping instead of naming them.",
                "### Avatar\n-# The post shows the author's avatar beside their name.",
                "### Replied-to message\n-# The post of a reply shows a snippet of the message it answers.",
                "### Link to the message\n-# How the post links to the message it copies.",
                "### Links as text\n-# The post leaves out link previews and keeps the links in its text.",
                "### Upload attachments again\n"
                "-# The post copies files within the upload limit; larger ones stay links.",
                "### Text length\n```py\n1000\n```\n-# Longer text is cut at this many characters.",
                "### Images\n```py\n4\n```\n-# A post shows at most this many images, videos and stickers.",
                "### Embeds\n```py\n4\n```\n-# A post shows at most this many link previews and embeds.",
            ],
            ["Off", "On", "On", "Off", "Off", "Change limits", "Back to overview"],
        ),
        (
            "Tiers",
            [
                "# Tiers\n-# How posts change their emoji and colour as their count grows.",
                "-# No tiers yet. A tier gives posts from a number of reactions their own emoji, colour or both.",
            ],
            ["Add tier", "Back to overview"],
        ),
        (
            "Language",
            [
                "# Language\n-# The language I use for messages everyone on the server can see.",
                "### Server language",
                "-# This panel stays in your own Discord language.",
            ],
            ["Back to overview"],
        ),
    ],
)
async def test_each_area_reads_well_without_icons(
    bot_without_icons: SettingsBot, area: str, texts: list[str], labels: list[str]
) -> None:
    overview = await bot_without_icons.command("overview")

    await bot_without_icons.click(overview, area)

    screen = bot_without_icons.updated_screen()
    assert screen.texts == texts
    assert [(button["label"], "emoji" in button) for button in buttons(screen)] == [(label, False) for label in labels]


async def test_a_red_reply_reads_well_without_icons(bot_without_icons: SettingsBot) -> None:
    screen = await bot_without_icons.command("board", ON)

    assert screen.texts == [
        "### No board channel",
        "The board needs a channel before it can switch on.",
        "-# Choose one with the channel option.",
    ]


async def test_the_reset_reads_well_without_icons(bot_without_icons: SettingsBot) -> None:
    question = await bot_without_icons.command("reset")
    await bot_without_icons.click(question, "Cancel")
    kept = bot_without_icons.updated_screen()
    modal = Modal(await bot_without_icons.click(question, "Reset the starboard"))
    submitted = await bot_without_icons.submit(modal, "Starboard Test")

    assert question.texts[0] == "### Reset the starboard?"
    assert [(button["label"], "emoji" in button) for button in buttons(question)] == [
        ("Reset the starboard", False),
        ("Cancel", False),
    ]
    assert kept.texts[0] == "### Starboard kept"
    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    assert Screen(edited.kwargs["components"]).texts[0] == "### Starboard reset"

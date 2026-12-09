from __future__ import annotations

from unittest.mock import NonCallableMagicMock, create_autospec

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import FakeConfigService
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    BoardEmoji,
    Config,
    Emoji,
    SetEmojisRequest,
    Settings,
    UpdateSettingsRequest,
)
from settings_bot import (
    AVATAR,
    BEHAVIOUR_HEADER,
    BEHAVIOUR_ICON,
    BOARD_HEADER,
    BOARD_ICON,
    BUTTON_ICONS,
    CHANNEL,
    COUNTING_HEADER,
    COUNTING_ICON,
    EMOJIS_HEADER,
    EMOJIS_ICON,
    ERROR_ICON,
    GUILD,
    LANGUAGE_HEADER,
    LANGUAGE_ICON,
    OFF_SWITCH,
    ON_SWITCH,
    OVERVIEW_HEADER,
    POST_HEADER,
    POST_ICON,
    STARBOARD,
    TIERS_HEADER,
    TIERS_ICON,
    WARNING_ICON,
    FakeHub,
    Modal,
    Screen,
    SettingsBot,
    started_bot,
)

PARTY = hikari.Snowflake(400)
AREAS = [
    f"{BOARD_ICON} Board",
    f"{COUNTING_ICON} Counting",
    f"{EMOJIS_ICON} Emojis",
    f"{BEHAVIOUR_ICON} Behaviour",
    f"{POST_ICON} Post",
    f"{TIERS_ICON} Tiers",
    f"{LANGUAGE_ICON} Language",
]
OVERVIEW = [
    OVERVIEW_HEADER,
    f"### {BOARD_ICON} Board\n-# Where starred messages are posted, and whether the board is on.",
    f"### {COUNTING_ICON} Counting\n-# How many reactions bring a message to the board, and which ones count.",
    f"### {EMOJIS_ICON} Emojis\n-# The reactions that count for or against a message.",
    f"### {BEHAVIOUR_ICON} Behaviour\n-# How posts follow their messages, and how I react to them.",
    f"### {POST_ICON} Post\n-# How posts look: copy or forward, name, link and limits.",
    f"### {TIERS_ICON} Tiers\n-# How posts change their emoji and colour as their count grows.",
    f"### {LANGUAGE_ICON} Language\n-# The language I use for messages everyone on the server can see.",
]
REMOVE_AT_DEFAULT = "-# One below the reactions needed, as long as you set nothing else."
NUMBER_NOT_ACCEPTED = [
    f"### {ERROR_ICON} Number not accepted",
    "The board can't use that number of reactions.",
    "-# Choose a number from 1 to 1000.",
]
PLUS_EMPTY = [
    f"### {ERROR_ICON} Plus can't be empty",
    "At least one emoji has to count for a message.",
    "-# Give plus one emoji or more.",
]


def up(emoji: str | int) -> BoardEmoji:
    found = Emoji(custom_id=emoji) if isinstance(emoji, int) else Emoji(unicode=emoji)
    return BoardEmoji(emoji=found, kind=EMOJI_KIND_UP)


def down(emoji: str) -> BoardEmoji:
    return BoardEmoji(emoji=Emoji(unicode=emoji), kind=EMOJI_KIND_DOWN)


def stored(configs: FakeConfigService, settings: Settings, *emojis: BoardEmoji) -> None:
    configs.configs[GUILD] = Config(settings=settings, emojis=emojis)


def lacking(*permissions: hikari.Permissions) -> dict[hikari.Snowflake, hikari.PermissionOverwrite]:
    overwrite = create_autospec(hikari.PermissionOverwrite, instance=True)
    overwrite.allow = hikari.Permissions.NONE
    overwrite.deny = hikari.Permissions.NONE
    for permission in permissions:
        overwrite.deny |= permission
    return {GUILD: overwrite}


def redrawn(submitted: NonCallableMagicMock) -> Screen:
    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    return Screen(edited.kwargs["components"])


def refused(submitted: NonCallableMagicMock) -> Screen:
    answer = submitted.execute.await_args
    assert answer is not None
    assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
    return Screen(answer.kwargs["components"])


async def test_overview_shows_every_area(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("overview")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == OVERVIEW
    assert list(screen.sections) == ["Starboard settings", *AREAS]
    assert screen.sections["Starboard settings"]["media"] == {"url": AVATAR}
    assert [
        (screen.sections[area]["label"], screen.sections[area]["style"], screen.sections[area]["emoji"])
        for area in AREAS
    ] == [("Open", hikari.ButtonStyle.SECONDARY, BUTTON_ICONS["open"])] * 7
    assert screen.kinds[:2] == [hikari.ComponentType.SECTION, hikari.ComponentType.SEPARATOR]
    assert screen.rows == []
    assert len(configs.reads) == 1


async def test_overview_goes_without_the_avatar_before_the_gateway_is_ready(bot: SettingsBot) -> None:
    bot.me = None

    screen = await bot.command("overview")

    assert screen.texts == OVERVIEW
    assert screen.kinds[0] == hikari.ComponentType.TEXT_DISPLAY
    assert list(screen.sections) == AREAS


async def test_overview_names_the_areas_without_their_values(bot: SettingsBot, hub: FakeHub) -> None:
    configs, guilds, _ = hub
    stored(
        configs,
        Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=5, remove_at=1),
        up("⭐"),
        up(PARTY),
        up(402),
        down("👎"),
    )
    guilds.locales[GUILD] = "de"

    screen = await bot.command("overview")

    assert screen.texts == OVERVIEW


async def test_overview_warns_about_missing_permissions(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=3))
    bot.channel.permission_overwrites = lacking(hikari.Permissions.ATTACH_FILES)

    screen = await bot.command("overview")

    assert screen.texts[1:3] == [
        OVERVIEW[1],
        f"> {WARNING_ICON} **I'm missing permissions in <#200>**\n> Attach Files",
    ]


async def test_overview_leaves_room_for_two_more_areas(bot: SettingsBot, hub: FakeHub) -> None:
    configs, guilds, _ = hub
    stored(
        configs,
        Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=5, remove_at=1),
        *(up(emoji) for emoji in "⭐👍👌😀😁😂🤣"),
        *(down(emoji) for emoji in "👎😐😡"),
    )
    guilds.locales[GUILD] = "de"
    bot.cache.get_guild_channel.return_value = None

    screen = await bot.command("overview", locale=hikari.Locale.DE)

    assert f"> {WARNING_ICON}" in screen.texts[2]
    # An area takes a section, its text and its button.
    assert screen.size + 2 * 3 <= 40


@pytest.mark.parametrize(
    ("area", "header", "sections", "rows"),
    [
        (
            f"{BOARD_ICON} Board",
            BOARD_HEADER,
            {"Status": "Off"},
            [["Choose the board channel"], ["Back to overview"]],
        ),
        (
            f"{COUNTING_ICON} Counting",
            COUNTING_HEADER,
            {
                "Reactions needed": "Change numbers",
                "Count own reactions": "Off",
                "Allow bot messages": "On",
            },
            [["Back to overview"]],
        ),
        (f"{EMOJIS_ICON} Emojis", EMOJIS_HEADER, {"Plus": "Change emojis"}, [["Back to overview"]]),
        (
            f"{BEHAVIOUR_ICON} Behaviour",
            BEHAVIOUR_HEADER,
            {"Follow edits": "On", "Follow deletions": "On"},
            [["Choose what happens to deleted posts"], ["Choose my reactions on posts"], ["Back to overview"]],
        ),
        (
            f"{POST_ICON} Post",
            POST_HEADER,
            {
                "Mention the author": "Off",
                "Avatar": "On",
                "Replied-to message": "On",
                "Links as text": "Off",
                "Upload attachments again": "Off",
                "Text length": "Change limits",
            },
            [
                ["Choose how messages are posted"],
                ["Choose the name posts show"],
                ["Choose how posts link to the message"],
                ["Back to overview"],
            ],
        ),
        (f"{TIERS_ICON} Tiers", TIERS_HEADER, {}, [["Add tier"], ["Back to overview"]]),
        (f"{LANGUAGE_ICON} Language", LANGUAGE_HEADER, {}, [["Choose a language"], ["Back to overview"]]),
    ],
)
async def test_overview_opens_each_area(
    bot: SettingsBot, hub: FakeHub, area: str, header: str, sections: dict[str, str], rows: list[list[str]]
) -> None:
    configs, _, _ = hub
    overview = await bot.command("overview")

    await bot.click(overview, area)

    screen = bot.updated_screen()
    assert screen.texts[0] == header
    assert {heading: accessory["label"] for heading, accessory in screen.sections.items()} == sections
    assert screen.rows == rows
    assert screen.buttons["Back to overview"]["emoji"] == BUTTON_ICONS["back"]
    assert screen.kinds[:2] == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.SEPARATOR]
    assert screen.kinds[-2:] == [hikari.ComponentType.SEPARATOR, hikari.ComponentType.ACTION_ROW]
    assert screen.accent == STARBOARD.accent_color
    assert len(configs.reads) == 2
    assert configs.updates == []


@pytest.mark.parametrize(
    ("area", "setting"), [("counting", "Reactions needed"), ("emojis", "Plus"), ("post", "Text length")]
)
async def test_the_buttons_that_open_a_modal_carry_the_edit_icon(bot: SettingsBot, area: str, setting: str) -> None:
    screen = await bot.command(area)

    assert screen.sections[setting]["emoji"] == BUTTON_ICONS["edit"]
    assert screen.sections[setting]["style"] == hikari.ButtonStyle.PRIMARY


async def test_back_to_overview_returns(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    board = await bot.command("board")

    await bot.click(board, "Back to overview")

    assert bot.updated_screen().texts == OVERVIEW
    assert len(configs.reads) == 2


async def test_navigation_shows_what_changed_elsewhere(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    overview = await bot.command("overview")
    stored(configs, Settings(guild_id=GUILD, required=7))

    await bot.click(overview, f"{COUNTING_ICON} Counting")

    assert bot.updated_screen().texts[1] == "### Reactions needed\n```py\n7\n```"


@pytest.mark.parametrize(
    ("subcommand", "option", "rows"),
    [
        (
            "board",
            hikari.CommandInteractionOption(name="active", type=hikari.OptionType.BOOLEAN, value=False, options=None),
            [["Choose the board channel"], ["Back to overview"]],
        ),
        (
            "counting",
            hikari.CommandInteractionOption(name="required", type=hikari.OptionType.INTEGER, value=5, options=None),
            [["Back to overview"]],
        ),
        (
            "emojis",
            hikari.CommandInteractionOption(name="plus", type=hikari.OptionType.STRING, value="👍", options=None),
            [["Back to overview"]],
        ),
    ],
)
async def test_a_command_with_options_answers_with_the_panel(
    bot: SettingsBot, subcommand: str, option: hikari.CommandInteractionOption, rows: list[list[str]]
) -> None:
    screen = await bot.command(subcommand, option)

    assert screen.rows == rows
    await bot.click(screen, "Back to overview")
    assert bot.updated_screen().texts[0] == OVERVIEW_HEADER


async def test_board_channel_select_writes_only_the_channel(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    board = await bot.command("board")

    await bot.click(board, "Choose the board channel", str(CHANNEL))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, channel_id=CHANNEL), update_mask=FieldMask(paths=["channel_id"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == [BOARD_HEADER, "### Channel\n### <#200>", "### Status"]
    assert screen.switch("Status") == OFF_SWITCH


async def test_board_channel_select_refuses_a_missing_permission(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    board = await bot.command("board")
    bot.channel.permission_overwrites = lacking(hikari.Permissions.ADD_REACTIONS)

    await bot.click(board, "Choose the board channel", str(CHANNEL))

    reply = bot.replied_screen()
    assert reply.accent == 0xE24B4A
    assert reply.texts == [
        f"### {ERROR_ICON} Missing permissions",
        "In <#200> I still need these permissions: Add Reactions.",
        "-# Give them to me in the channel's settings, or choose another channel.",
    ]
    assert configs.updates == []


async def test_board_switches_on_and_off(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, channel_id=CHANNEL, required=3))
    board = await bot.command("board")

    await bot.click(board, "Status")
    switched_on = bot.updated_screen()
    await bot.click(switched_on, "Status")

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, enabled=True), update_mask=FieldMask(paths=["enabled"])
        ),
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, enabled=False), update_mask=FieldMask(paths=["enabled"])
        ),
    ]
    assert switched_on.texts == [BOARD_HEADER, "### Channel", "### Status"]
    assert board.switch("Status") == OFF_SWITCH
    assert switched_on.switch("Status") == ON_SWITCH
    assert bot.updated_screen().switch("Status") == OFF_SWITCH


async def test_board_cannot_switch_on_without_a_channel(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    board = await bot.command("board")

    await bot.click(board, "Status")

    reply = bot.replied_screen()
    assert reply.accent == 0xE24B4A
    assert reply.texts == [
        f"### {ERROR_ICON} No board channel",
        "The board needs a channel before it can switch on.",
        "-# Choose one in the channel menu first.",
    ]
    assert configs.updates == []


async def test_board_cannot_switch_on_with_a_missing_permission(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, channel_id=CHANNEL, required=3))
    board = await bot.command("board")
    bot.channel.permission_overwrites = lacking(hikari.Permissions.SEND_MESSAGES)

    await bot.click(board, "Status")

    assert bot.replied_screen().texts == [
        f"### {ERROR_ICON} Missing permissions",
        "In <#200> I still need these permissions: Send Messages.",
        "-# Give them to me in the channel's settings, or choose another channel.",
    ]
    assert configs.updates == []


async def test_a_switch_is_a_heading_with_a_button_that_shows_the_state(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3, self_stars=False, filter_bots=False))

    screen = await bot.command("counting")

    assert screen.texts[3:5] == ["### Count own reactions", "### Allow bot messages"]
    assert screen.switch("Count own reactions") == OFF_SWITCH
    assert screen.switch("Allow bot messages") == ON_SWITCH
    own, bots = screen.sections["Count own reactions"], screen.sections["Allow bot messages"]
    assert own["style"] == bots["style"] == hikari.ButtonStyle.SECONDARY


@pytest.mark.parametrize(
    ("setting", "written", "path", "shown"),
    [
        ("Count own reactions", Settings(guild_id=GUILD, self_stars=True), "self_stars", ON_SWITCH),
        ("Allow bot messages", Settings(guild_id=GUILD, filter_bots=True), "filter_bots", OFF_SWITCH),
    ],
)
async def test_counting_switches_write_only_their_field(
    bot: SettingsBot, hub: FakeHub, setting: str, written: Settings, path: str, shown: tuple[str, dict[str, str]]
) -> None:
    configs, _, _ = hub
    counting = await bot.command("counting")

    await bot.click(counting, setting)

    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=[path]))]
    assert bot.updated_screen().switch(setting) == shown


async def test_a_hub_refusal_leaves_the_panel_unchanged(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    counting = await bot.command("counting")
    configs.refusal = "REASON_INVALID_SETTING"

    await bot.click(counting, "Count own reactions")

    reply = bot.replied_screen()
    assert reply.accent == 0xE24B4A
    assert reply.texts == [
        f"### {ERROR_ICON} Setting not accepted",
        "The starboard doesn't take one of these values.",
        "-# Change it and try again.",
    ]
    assert not configs.configs[GUILD].settings.self_stars


@pytest.mark.parametrize(
    ("settings", "typed"),
    [
        (Settings(guild_id=GUILD, required=3), ("3", "")),
        (Settings(guild_id=GUILD, required=8, remove_at=0), ("8", "0")),
    ],
    ids=["default-remove-at", "stored-remove-at"],
)
async def test_counting_modal_shows_the_stored_numbers(
    bot: SettingsBot, hub: FakeHub, settings: Settings, typed: tuple[str, str]
) -> None:
    configs, _, _ = hub
    stored(configs, settings)

    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))

    assert modal.title == "Change numbers"
    assert [field["label"] for field in modal.fields] == ["Reactions needed", "Post removed at"]
    assert tuple(field.get("value", "") for field in modal.fields) == typed
    assert modal.fields[1]["placeholder"] == "Empty: one below the reactions needed"
    assert (modal.fields[0]["required"], modal.fields[1]["required"]) == (True, False)


async def test_counting_modal_writes_both_numbers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))

    submitted = await bot.submit(modal, " 6 ", "4")

    deferred = submitted.create_initial_response.await_args
    assert deferred is not None
    assert deferred.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_UPDATE
    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, required=6, remove_at=4),
            update_mask=FieldMask(paths=["required", "remove_at"]),
        )
    ]
    assert redrawn(submitted).texts[:3] == [
        COUNTING_HEADER,
        "### Reactions needed\n```py\n6\n```",
        "### Post removed at\n```py\n4\n```",
    ]


async def test_counting_modal_clears_remove_at_when_empty(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3, remove_at=1))
    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))

    submitted = await bot.submit(modal, "5", " ")

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, required=5), update_mask=FieldMask(paths=["required", "remove_at"])
        )
    ]
    assert not configs.configs[GUILD].settings.HasField("remove_at")
    assert redrawn(submitted).texts[2] == f"### Post removed at\n```py\n4\n```\n{REMOVE_AT_DEFAULT}"


@pytest.mark.parametrize(
    ("typed", "texts"),
    [
        (
            ("3", "3"),
            [
                f"### {ERROR_ICON} Numbers don't fit",
                "'Post removed at' is 3, but it has to be below the reactions needed (3).",
                "-# Lower it, or raise the reactions needed.",
            ],
        ),
        (
            ("4", "9"),
            [
                f"### {ERROR_ICON} Numbers don't fit",
                "'Post removed at' is 9, but it has to be below the reactions needed (4).",
                "-# Lower it, or raise the reactions needed.",
            ],
        ),
        (("0", ""), NUMBER_NOT_ACCEPTED),
        (("1001", ""), NUMBER_NOT_ACCEPTED),
        (
            ("three", ""),
            [f"### {ERROR_ICON} Not a number", "I can't read three as a number.", "-# Type a whole number, such as 3."],
        ),
        (
            ("3", "-1"),
            [f"### {ERROR_ICON} Not a number", "I can't read -1 as a number.", "-# Type a whole number, such as 3."],
        ),
    ],
    ids=["remove-at-at-required", "remove-at-above-required", "zero", "above-1000", "word", "negative"],
)
async def test_counting_modal_refuses_numbers_that_do_not_fit(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str], texts: list[str]
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))

    submitted = await bot.submit(modal, *typed)

    reply = refused(submitted)
    assert reply.accent == 0xE24B4A
    assert reply.texts == texts
    assert configs.updates == []
    submitted.edit_initial_response.assert_not_awaited()


async def test_counting_modal_explains_a_refusal_of_the_hub(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))
    configs.refusal = "REASON_INVALID_THRESHOLD"

    submitted = await bot.submit(modal, "5", "")

    assert refused(submitted).texts == NUMBER_NOT_ACCEPTED
    assert configs.configs[GUILD].settings.required == 3
    submitted.edit_initial_response.assert_not_awaited()


async def test_counting_modal_says_when_the_hub_is_out_of_reach(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("counting"), "Reactions needed"))
    configs.unavailable = True

    submitted = await bot.submit(modal, "5", "")

    reply = refused(submitted)
    assert reply.accent == 0xE24B4A
    assert reply.texts == [
        f"### {ERROR_ICON} Not reachable right now",
        "I can't reach my data at the moment. Try again in a minute.",
    ]
    submitted.edit_initial_response.assert_not_awaited()


async def test_emojis_modal_shows_the_stored_emojis(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3), up("⭐"), up(PARTY), down("👎"), down("😐"))

    modal = Modal(await bot.click(await bot.command("emojis"), "Plus"))

    assert modal.title == "Change emojis"
    assert [field["label"] for field in modal.fields] == [
        "Plus (count for a message)",
        "Minus (count against a message)",
    ]
    assert [field.get("value", "") for field in modal.fields] == ["⭐ <:party:400>", "👎 😐"]
    assert [field["max_length"] for field in modal.fields] == [600, 600]


@pytest.mark.parametrize("minus", ["", " - "], ids=["empty", "dash"])
async def test_emojis_modal_writes_both_lists(bot: SettingsBot, hub: FakeHub, minus: str) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3), up("⭐"), down("👎"))
    modal = Modal(await bot.click(await bot.command("emojis"), "Plus"))

    submitted = await bot.submit(modal, "⭐ <:party:400>👍", minus)

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐"), up(PARTY), up("👍")])]
    assert redrawn(submitted).texts == [
        EMOJIS_HEADER,
        "### Plus\n-# Count for a message\n> # ⭐ <:party:400> 👍",
        "### Minus\n-# Count against a message\n> *none*",
        "-# 3 of 10 emojis, plus and minus together",
    ]


async def test_the_emojis_modal_is_a_new_one_when_the_emojis_changed(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3), up("⭐"))
    before = Modal(await bot.click(await bot.command("emojis"), "Plus"))
    again = Modal(await bot.click(await bot.command("emojis"), "Plus"))
    stored(configs, Settings(guild_id=GUILD, required=3), up("⭐"), up("👍"))
    changed = Modal(await bot.click(await bot.command("emojis"), "Plus"))

    assert before.custom_id == again.custom_id
    assert changed.custom_id != before.custom_id
    assert changed.custom_id.startswith("starboard-emojis:")
    await bot.submit(changed, "⭐ 👍 😀", "")
    assert configs.emojis[-1] == SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐"), up("👍"), up("😀")])


@pytest.mark.parametrize(
    ("typed", "texts"),
    [
        (("-", "👎"), PLUS_EMPTY),
        (("", ""), PLUS_EMPTY),
        (
            ("⭐ 👍", "👍"),
            [
                f"### {ERROR_ICON} Emoji given twice",
                "👍 comes up twice.",
                "-# Give each emoji once, in plus or in minus.",
            ],
        ),
        (
            ("⭐👍👌😀😁😂🤣😃", "👎😐😡"),
            [
                f"### {ERROR_ICON} Too many emojis",
                "That's 11 emojis, but the board takes at most 10, plus and minus together.",
                "-# Choose fewer.",
            ],
        ),
        (
            ("⭐ star", ""),
            [
                f"### {ERROR_ICON} Not an emoji I can count",
                "I can't count star.",
                "-# Use standard emojis or this server's own.",
            ],
        ),
    ],
    ids=["dash-plus", "empty-plus", "twice", "more-than-ten", "not-an-emoji"],
)
async def test_emojis_modal_follows_the_commands_rules(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str], texts: list[str]
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("emojis"), "Plus"))

    submitted = await bot.submit(modal, *typed)

    reply = refused(submitted)
    assert reply.accent == 0xE24B4A
    assert reply.texts == texts
    assert configs.emojis == []
    submitted.edit_initial_response.assert_not_awaited()


async def test_language_select_marks_the_stored_language(bot: SettingsBot, hub: FakeHub) -> None:
    _, guilds, _ = hub
    guilds.locales[GUILD] = "de"

    overview = await bot.command("overview")
    await bot.click(overview, f"{LANGUAGE_ICON} Language")

    screen = bot.updated_screen()
    assert screen.texts == [
        LANGUAGE_HEADER,
        "### Server language",
        "-# This panel stays in your own Discord language.",
    ]
    options = screen.selects["Choose a language"]["options"]
    assert [(option["label"], option["value"], option["emoji"], option["default"]) for option in options] == [
        ("Deutsch", "de", {"name": "🇩🇪"}, True),
        ("English", "en-US", {"name": "🇺🇸"}, False),
    ]


async def test_language_select_writes_the_locale_and_the_next_page_speaks_it(bot: SettingsBot, hub: FakeHub) -> None:
    _, guilds, _ = hub
    guilds.locales[GUILD] = "en-US"
    overview = await bot.command("overview")
    await bot.click(overview, f"{LANGUAGE_ICON} Language")

    await bot.click(bot.updated_screen(), "Choose a language", "de")

    assert guilds.locales[GUILD] == "de"
    language = bot.updated_screen()
    assert language.texts[1] == "### Server language"
    assert [option["default"] for option in language.selects["Choose a language"]["options"]] == [True, False]
    await bot.click(language, "Back to overview")
    await bot.click(bot.updated_screen(), f"{LANGUAGE_ICON} Language")
    reopened = bot.updated_screen().selects["Choose a language"]["options"]
    assert [option["default"] for option in reopened] == [True, False]


async def test_language_select_reports_an_unknown_guild_and_tries_again(bot: SettingsBot, hub: FakeHub) -> None:
    _, guilds, _ = hub
    overview = await bot.command("overview")
    await bot.click(overview, f"{LANGUAGE_ICON} Language")

    async def register(guild_id: int, *, preferred_locale: str, member_count: int | None) -> str:
        guilds.locales[guild_id] = preferred_locale
        return preferred_locale

    bot.reporter.joined.side_effect = register
    await bot.click(bot.updated_screen(), "Choose a language", "en-US")

    bot.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert guilds.locales[GUILD] == "en-US"
    options = bot.updated_screen().selects["Choose a language"]["options"]
    assert [option["default"] for option in options] == [False, True]


async def test_a_panel_from_before_a_restart_still_answers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, connection = hub
    counting = await bot.command("counting")

    restarted = await started_bot(connection)
    try:
        await restarted.click(counting, "Count own reactions")
        screen = restarted.updated_screen()
        await restarted.click(screen, "Back to overview")
    finally:
        await restarted.client.stop()

    assert configs.configs[GUILD].settings.self_stars
    assert screen.switch("Count own reactions") == ON_SWITCH
    assert restarted.updated_screen().texts == OVERVIEW


async def test_a_panel_from_before_a_restart_shows_the_icons_the_new_process_has(
    bot: SettingsBot, hub: FakeHub
) -> None:
    _, _, connection = hub
    counting = await bot.command("counting")

    restarted = await started_bot(connection, icons=())
    try:
        await restarted.click(counting, "Count own reactions")
    finally:
        await restarted.client.stop()

    screen = restarted.updated_screen()
    assert screen.texts[0].startswith("# Counting\n")
    assert screen.switch("Count own reactions") == ("On", None)
    assert "emoji" not in screen.buttons["Back to overview"]


async def test_panel_speaks_german(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, enabled=True, channel_id=CHANNEL, required=4, remove_at=1), up("⭐"))

    overview = await bot.command("overview", locale=hikari.Locale.DE)
    await bot.click(overview, f"{COUNTING_ICON} Zählen", locale=hikari.Locale.DE)
    counting = bot.updated_screen()
    modal = Modal(await bot.click(counting, "Nötige Reaktionen", locale=hikari.Locale.DE))

    assert overview.texts == [
        "# Starboard-Einstellungen\n-# So arbeitet das Starboard auf diesem Server. "
        "Öffne einen Bereich, um ihn zu ändern.",
        f"### {BOARD_ICON} Board\n-# Wohin die Nachrichten mit Sternen kommen und ob das Board an ist.",
        f"### {COUNTING_ICON} Zählen\n-# Wie viele Reaktionen eine Nachricht aufs Board bringen und welche zählen.",
        f"### {EMOJIS_ICON} Emojis\n-# Die Reaktionen, die für oder gegen eine Nachricht zählen.",
        f"### {BEHAVIOUR_ICON} Verhalten\n-# Wie Posts ihren Nachrichten folgen und wie ich auf sie reagiere.",
        f"### {POST_ICON} Post\n-# Wie Posts aussehen: Kopie oder Weiterleitung, Name, Link, Grenzen.",
        f"### {TIERS_ICON} Stufen\n-# Wie Posts mit wachsender Zahl ihr Emoji und ihre Farbe wechseln.",
        f"### {LANGUAGE_ICON} Sprache\n-# Die Sprache, in der ich Nachrichten schreibe, die alle auf dem Server sehen.",
    ]
    assert overview.sections[f"{BOARD_ICON} Board"]["label"] == "Öffnen"
    assert counting.texts == [
        f"# {COUNTING_ICON} Zählen\n-# Wie viele Reaktionen eine Nachricht aufs Board bringen und welche zählen.",
        "### Nötige Reaktionen\n```py\n4\n```",
        "### Post entfernt bei\n```py\n1\n```",
        "### Eigene Reaktionen zählen",
        "### Bot-Nachrichten zulassen",
    ]
    assert {heading: accessory["label"] for heading, accessory in counting.sections.items()} == {
        "Nötige Reaktionen": "Zahlen ändern",
        "Eigene Reaktionen zählen": "Aus",
        "Bot-Nachrichten zulassen": "An",
    }
    assert counting.rows == [["Zurück zur Übersicht"]]
    assert modal.title == "Zahlen ändern"
    assert [field["label"] for field in modal.fields] == ["Nötige Reaktionen", "Post entfernt bei"]


async def test_the_emojis_page_from_the_overview_names_deleted_emojis_by_id(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3), up(402), up("⭐"), down("👎"))
    overview = await bot.command("overview")

    await bot.click(overview, f"{EMOJIS_ICON} Emojis")

    assert bot.updated_screen().texts[1] == "### Plus\n-# Count for a message\n> # ⭐\n> -# `402` (deleted)"


async def test_emojis_modal_keeps_a_deleted_emoji_as_its_id(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Settings(guild_id=GUILD, required=3), up("⭐"), up(402))

    modal = Modal(await bot.click(await bot.command("emojis"), "Plus"))

    assert modal.fields[0]["value"] == "⭐ <:e:402>"

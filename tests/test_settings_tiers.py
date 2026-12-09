from __future__ import annotations

from unittest.mock import NonCallableMagicMock

import hikari
import pytest
from hub_fakes import FakeConfigService, default_config
from librebots.starboard.v1.starboard_pb2 import Emoji, SetTiersRequest, Tier
from settings_bot import (
    BUTTON_ICONS,
    ERROR_ICON,
    GUILD,
    PARTY,
    STARBOARD,
    TIERS_HEADER,
    TIERS_ICON,
    FakeHub,
    Modal,
    Screen,
    SettingsBot,
)

NONE_YET = "-# No tiers yet. A tier sets the emoji, colour or both of posts from a count."
FIRE = Tier(threshold=10, emoji=Emoji(unicode="🔥"), color=0xE24B4A)
GREEN = Tier(threshold=3, color=0x1D9E75)
PARTYING = Tier(threshold=25, emoji=Emoji(custom_id=PARTY))
NOT_ACCEPTED = [
    f"### {ERROR_ICON} Setting not accepted",
    "The starboard doesn't take one of these values.",
    "-# Change it and try again.",
]


def stored(configs: FakeConfigService, *tiers: Tier) -> None:
    config = default_config(GUILD)
    config.tiers.extend(tiers)
    configs.configs[GUILD] = config


def written(*tiers: Tier) -> SetTiersRequest:
    return SetTiersRequest(guild_id=GUILD, tiers=tiers)


def redrawn(submitted: NonCallableMagicMock) -> Screen:
    edited = submitted.edit_initial_response.await_args
    assert edited is not None
    return Screen(edited.kwargs["components"])


def refused(submitted: NonCallableMagicMock) -> Screen:
    answer = submitted.execute.await_args
    assert answer is not None
    assert answer.kwargs["flags"] == hikari.MessageFlag.EPHEMERAL
    submitted.edit_initial_response.assert_not_awaited()
    return Screen(answer.kwargs["components"])


async def add_modal(bot: SettingsBot) -> Modal:
    return Modal(await bot.click(await bot.command("tiers"), "Add tier"))


async def edit_modal(bot: SettingsBot, heading: str = "From 10 reactions") -> Modal:
    return Modal(await bot.click(await bot.command("tiers"), heading))


async def test_tiers_without_any_say_what_tiers_do(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("tiers")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == [TIERS_HEADER, NONE_YET]
    assert screen.rows == [["Add tier"], ["Back to overview"]]
    assert screen.buttons["Add tier"]["emoji"] == BUTTON_ICONS["edit"]
    assert screen.buttons["Add tier"]["style"] == hikari.ButtonStyle.PRIMARY
    assert screen.kinds[:2] == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.SEPARATOR]
    assert screen.kinds[-2:] == [hikari.ComponentType.SEPARATOR, hikari.ComponentType.ACTION_ROW]
    assert configs.tiers == []


async def test_tiers_are_listed_by_threshold_with_their_emoji_and_colour(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    deleted = Tier(threshold=50, emoji=Emoji(custom_id=402), color=0x0000FF)
    stored(configs, FIRE, deleted, Tier(threshold=1, emoji=Emoji(unicode="✨")), PARTYING, GREEN)

    screen = await bot.command("tiers")

    assert screen.texts == [
        TIERS_HEADER,
        "### From 1 reaction\n✨ · *bot colour*",
        "### From 3 reactions\n✨ *(from 1)* · `#1D9E75`",
        "### From 10 reactions\n🔥 · `#E24B4A`",
        "### From 25 reactions\n<:party:400> · `#E24B4A` *(from 10)*",
        "### From 50 reactions\n`402` (deleted) · `#0000FF`",
    ]
    assert {heading: (button["label"], button["emoji"]) for heading, button in screen.sections.items()} == {
        heading: ("Edit", BUTTON_ICONS["edit"])
        for heading in (
            "From 1 reaction",
            "From 3 reactions",
            "From 10 reactions",
            "From 25 reactions",
            "From 50 reactions",
        )
    }
    assert screen.rows == [["Add tier"], ["Back to overview"]]


async def test_a_tier_shows_the_values_it_takes_from_lower_tiers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(
        configs,
        Tier(threshold=3, color=0xE24B4A),
        Tier(threshold=10, emoji=Emoji(unicode="🔥")),
        Tier(threshold=1000, emoji=Emoji(custom_id=PARTY)),
        Tier(threshold=2000, color=0x0000FF),
    )

    screen = await bot.command("tiers")
    german = await bot.command("tiers", locale=hikari.Locale.DE)

    assert screen.texts[1:] == [
        "### From 3 reactions\n*board emoji* · `#E24B4A`",
        "### From 10 reactions\n🔥 · `#E24B4A` *(from 3)*",
        "### From 1,000 reactions\n<:party:400> · `#E24B4A` *(from 3)*",
        "### From 2,000 reactions\n<:party:400> *(from 1,000)* · `#0000FF`",
    ]
    assert german.texts[3] == "### Ab 1.000 Reaktionen\n<:party:400> · `#E24B4A` *(ab 3)*"


async def test_a_lowest_tier_without_an_emoji_or_colour_shows_the_boards(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Tier(threshold=2, emoji=Emoji(unicode="🔥")), Tier(threshold=4, color=0x0000FF))

    screen = await bot.command("tiers")

    assert screen.texts[1:] == [
        "### From 2 reactions\n🔥 · *bot colour*",
        "### From 4 reactions\n🔥 *(from 2)* · `#0000FF`",
    ]


async def test_ten_tiers_leave_out_the_add_button_and_fit_discords_limit(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, *(Tier(threshold=1000 + number, emoji=Emoji(custom_id=PARTY), color=0) for number in range(10)))

    screen = await bot.command("tiers", locale=hikari.Locale.DE)

    assert len(screen.sections) == 10
    assert screen.texts[1] == "### Ab 1.000 Reaktionen\n<:party:400> · `#000000`"
    assert screen.rows == [["Zurück zur Übersicht"]]
    assert screen.size <= 40


async def test_tiers_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, Tier(threshold=1, emoji=Emoji(unicode="✨")))

    screen = await bot.command("tiers", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {TIERS_ICON} Stufen\n-# Wie Posts mit wachsender Zahl ihr Emoji und ihre Farbe wechseln.",
        "### Ab 1 Reaktion\n✨ · *Bot-Farbe*",
        "### Ab 3 Reaktionen\n✨ *(ab 1)* · `#1D9E75`",
    ]
    assert screen.sections["Ab 3 Reaktionen"]["label"] == "Bearbeiten"
    assert screen.rows == [["Stufe hinzufügen"], ["Zurück zur Übersicht"]]


async def test_tiers_without_any_speak_the_callers_language(bot: SettingsBot) -> None:
    screen = await bot.command("tiers", locale=hikari.Locale.DE)

    assert screen.texts[1] == "-# Noch keine Stufen. Eine Stufe setzt ab einer Zahl Emoji, Farbe oder beides."


async def test_the_add_modal_asks_for_the_number_the_emoji_and_the_colour(bot: SettingsBot) -> None:
    modal = await add_modal(bot)

    assert modal.title == "Add tier"
    assert modal.custom_id == "starboard-tier:::"
    assert [
        (field["custom_id"], field["label"], field.get("value"), field["placeholder"], field["required"])
        for field in modal.fields
    ] == [
        ("threshold", "From how many reactions", None, "1 to 10000", True),
        ("emoji", "Emoji", None, "Empty: a lower tier's emoji, else the board emoji", False),
        ("color", "Colour", None, "#RRGGBB, such as #EF9F27; empty: a lower tier's, else the bot colour", False),
    ]
    assert [field["max_length"] for field in modal.fields] == [5, 60, 7]


async def test_the_edit_modal_shows_the_tier_and_how_to_remove_it(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE, PARTYING)

    fire = await edit_modal(bot)
    party = await edit_modal(bot, "From 25 reactions")

    assert fire.title == "Edit tier"
    assert fire.custom_id == "starboard-tier:10:🔥:E24B4A"
    assert [(field["label"], field.get("value"), field["required"]) for field in fire.fields] == [
        ("From how many reactions (empty: remove)", "10", False),
        ("Emoji", "🔥", False),
        ("Colour", "#E24B4A", False),
    ]
    assert all(len(field["label"]) <= 45 for field in fire.fields)
    assert party.custom_id == f"starboard-tier:25:{PARTY}:"
    assert [field.get("value") for field in party.fields] == ["25", "<:party:400>", None]


async def test_the_modals_speak_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    tiers = await bot.command("tiers", locale=hikari.Locale.DE)

    added = Modal(await bot.click(tiers, "Stufe hinzufügen", locale=hikari.Locale.DE))
    edited = Modal(await bot.click(tiers, "Ab 10 Reaktionen", locale=hikari.Locale.DE))

    assert (added.title, edited.title) == ("Stufe hinzufügen", "Stufe bearbeiten")
    assert [(field["label"], field["placeholder"]) for field in added.fields] == [
        ("Ab wie vielen Reaktionen", "1 bis 10000"),
        ("Emoji", "Leer: das Emoji einer tieferen Stufe, sonst das Board-Emoji"),
        ("Farbe", "#RRGGBB, zum Beispiel #EF9F27; leer: die einer tieferen Stufe, sonst die Bot-Farbe"),
    ]
    assert edited.fields[0]["label"] == "Ab wie vielen Reaktionen (leer: entfernen)"
    assert all(len(field["label"]) <= 45 for field in [*added.fields, *edited.fields])


async def test_an_edit_modal_is_a_new_one_when_its_tier_changed(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    before = await edit_modal(bot)
    again = await edit_modal(bot)
    configs.configs[GUILD].tiers[0].color = 0x0000FF

    changed = await edit_modal(bot)

    assert before.custom_id == again.custom_id == "starboard-tier:10:🔥:E24B4A"
    assert changed.custom_id == "starboard-tier:10:🔥:0000FF"
    assert changed.fields[2]["value"] == "#0000FF"


async def test_an_edit_button_of_a_tier_removed_meanwhile_opens_the_add_modal(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    tiers = await bot.command("tiers")
    del configs.configs[GUILD].tiers[:]

    modal = Modal(await bot.click(tiers, "From 10 reactions"))

    assert (modal.title, modal.custom_id) == ("Add tier", "starboard-tier:::")


@pytest.mark.parametrize(
    ("typed", "added"),
    [
        (("5", "💥", "#ff8800"), Tier(threshold=5, emoji=Emoji(unicode="💥"), color=0xFF8800)),
        (("5", "", "FF8800"), Tier(threshold=5, color=0xFF8800)),
        ((" 5 ", " 💥 ", ""), Tier(threshold=5, emoji=Emoji(unicode="💥"))),
        (("5", "<:party:400>", ""), Tier(threshold=5, emoji=Emoji(custom_id=PARTY))),
    ],
    ids=["both", "colour", "emoji", "custom-emoji"],
)
async def test_adding_writes_the_stored_tiers_with_the_new_one(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str], added: Tier
) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE)
    modal = await add_modal(bot)

    submitted = await bot.submit(modal, *typed)

    deferred = submitted.create_initial_response.await_args
    assert deferred is not None
    assert deferred.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_UPDATE
    assert configs.tiers == [written(GREEN, added, FIRE)]
    screen = redrawn(submitted)
    assert screen.texts[0] == TIERS_HEADER
    assert list(screen.sections) == ["From 3 reactions", "From 5 reactions", "From 10 reactions"]


async def test_the_first_tier_replaces_the_line_about_tiers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = await add_modal(bot)

    submitted = await bot.submit(modal, "1", "✨", "")

    assert configs.tiers == [written(Tier(threshold=1, emoji=Emoji(unicode="✨")))]
    assert redrawn(submitted).texts == [TIERS_HEADER, "### From 1 reaction\n✨ · *bot colour*"]


@pytest.mark.parametrize(
    ("typed", "changed"),
    [
        (("10", "💥", "#E24B4A"), Tier(threshold=10, emoji=Emoji(unicode="💥"), color=0xE24B4A)),
        (("10", "🔥", ""), Tier(threshold=10, emoji=Emoji(unicode="🔥"))),
        (("10", "", "#E24B4A"), Tier(threshold=10, color=0xE24B4A)),
    ],
    ids=["emoji", "clear-colour", "clear-emoji"],
)
async def test_editing_writes_the_changed_tier_and_keeps_the_others(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str], changed: Tier
) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE, PARTYING)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, *typed)

    assert configs.tiers == [written(GREEN, changed, PARTYING)]
    assert redrawn(submitted).texts[0] == TIERS_HEADER


async def test_editing_the_number_moves_the_tier(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE, PARTYING)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "30", "🔥", "#E24B4A")

    moved = Tier(threshold=30, emoji=Emoji(unicode="🔥"), color=0xE24B4A)
    assert configs.tiers == [written(GREEN, PARTYING, moved)]
    assert list(redrawn(submitted).sections) == ["From 3 reactions", "From 25 reactions", "From 30 reactions"]


async def test_editing_without_changes_writes_nothing(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "10", "🔥", "#e24b4a")

    assert configs.tiers == []
    assert redrawn(submitted).texts[1] == "### From 10 reactions\n🔥 · `#E24B4A`"


async def test_an_empty_number_removes_the_tier(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE, PARTYING)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "", "🔥", "not a colour")

    assert configs.tiers == [written(GREEN, PARTYING)]
    assert list(redrawn(submitted).sections) == ["From 3 reactions", "From 25 reactions"]


async def test_removing_the_last_tier_brings_back_the_line_about_tiers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "", "", "")

    assert configs.tiers == [written()]
    screen = redrawn(submitted)
    assert screen.texts == [TIERS_HEADER, NONE_YET]
    assert screen.rows == [["Add tier"], ["Back to overview"]]


async def test_removing_a_tier_someone_removed_already_writes_nothing(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE)
    modal = await edit_modal(bot)
    stored(configs, GREEN)

    submitted = await bot.submit(modal, "", "🔥", "#E24B4A")

    assert configs.tiers == []
    assert list(redrawn(submitted).sections) == ["From 3 reactions"]


async def test_a_write_keeps_what_another_admin_changed_meanwhile(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)
    blue = Tier(threshold=10, emoji=Emoji(unicode="🔥"), color=0x0000FF)
    stored(configs, GREEN, blue, PARTYING)

    await bot.submit(modal, "10", "💥", "#E24B4A")

    changed = Tier(threshold=10, emoji=Emoji(unicode="💥"), color=0x0000FF)
    assert configs.tiers == [written(GREEN, changed, PARTYING)]


async def test_a_value_typed_over_another_admins_change_wins(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)
    stored(configs, Tier(threshold=10, emoji=Emoji(unicode="🔥"), color=0x0000FF))

    await bot.submit(modal, "10", "🔥", "#00FF00")

    assert configs.tiers == [written(Tier(threshold=10, emoji=Emoji(unicode="🔥"), color=0x00FF00))]


async def test_an_edit_of_a_tier_removed_meanwhile_adds_it_again(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)
    stored(configs, GREEN)

    await bot.submit(modal, "10", "💥", "#E24B4A")

    assert configs.tiers == [written(GREEN, Tier(threshold=10, emoji=Emoji(unicode="💥"), color=0xE24B4A))]


@pytest.mark.parametrize(
    ("typed", "texts"),
    [
        (
            ("ten", "🔥", ""),
            [f"### {ERROR_ICON} Not a number", "I can't read ten as a number.", "-# Type a whole number, such as 3."],
        ),
        (
            ("0", "🔥", ""),
            [
                f"### {ERROR_ICON} Number out of range",
                "'From how many reactions' takes a number from 1 to 10000, not 0.",
                "-# Type a number in that range.",
            ],
        ),
        (
            ("10001", "🔥", ""),
            [
                f"### {ERROR_ICON} Number out of range",
                "'From how many reactions' takes a number from 1 to 10000, not 10001.",
                "-# Type a number in that range.",
            ],
        ),
        (
            ("3", "🔥", ""),
            [
                f"### {ERROR_ICON} Tier already there",
                "Another tier already starts at 3.",
                "-# Edit that tier, or choose another number.",
            ],
        ),
        (
            ("5", "star", ""),
            [
                f"### {ERROR_ICON} Not an emoji I can show",
                "I can't show star as an emoji.",
                "-# Use a standard emoji or one of this server's own.",
            ],
        ),
        (
            ("5", "🔥💥", ""),
            [
                f"### {ERROR_ICON} One emoji per tier",
                "That's 2 emojis, but a tier shows one.",
                "-# Keep the one posts should show.",
            ],
        ),
        (
            ("5", "", "#12345G"),
            [
                f"### {ERROR_ICON} Not a colour",
                "I can't read #12345G as a colour.",
                "-# Type it as #RRGGBB, such as #EF9F27.",
            ],
        ),
        (
            ("5", "", "red"),
            [
                f"### {ERROR_ICON} Not a colour",
                "I can't read red as a colour.",
                "-# Type it as #RRGGBB, such as #EF9F27.",
            ],
        ),
        (
            ("5", "", ""),
            [
                f"### {ERROR_ICON} Nothing to show",
                "A tier needs an emoji, a colour or both.",
                "-# Fill in at least one of them.",
            ],
        ),
    ],
    ids=["not-a-number", "zero", "too-high", "twice", "not-an-emoji", "two-emojis", "bad-hex", "colour-name", "empty"],
)
async def test_adding_refuses_what_does_not_fit(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str], texts: list[str]
) -> None:
    configs, _, _ = hub
    stored(configs, GREEN)
    modal = await add_modal(bot)

    submitted = await bot.submit(modal, *typed)

    reply = refused(submitted)
    assert reply.accent == 0xE24B4A
    assert reply.texts == texts
    assert configs.tiers == []


async def test_an_emoji_of_another_server_is_refused(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.rest.fetch_emoji.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message="Unknown Emoji", code=10014
    )
    modal = await add_modal(bot)

    submitted = await bot.submit(modal, "5", "<:elsewhere:999>", "")

    assert refused(submitted).texts[1] == "I can't show <:elsewhere:999> as an emoji."
    bot.rest.fetch_emoji.assert_awaited_once_with(GUILD, 999)
    assert configs.tiers == []


async def test_editing_refuses_a_number_another_tier_has(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN, FIRE)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "3", "🔥", "#E24B4A")

    assert refused(submitted).texts[1] == "Another tier already starts at 3."
    assert configs.tiers == []


async def test_an_edit_that_leaves_neither_emoji_nor_colour_is_refused(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)

    submitted = await bot.submit(modal, "10", "", "")

    assert refused(submitted).texts[0] == f"### {ERROR_ICON} Nothing to show"
    assert configs.tiers == []


async def test_an_eleventh_tier_is_refused(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, *(Tier(threshold=number, color=0) for number in range(1, 10)))
    modal = await add_modal(bot)
    configs.configs[GUILD].tiers.append(Tier(threshold=20, color=0))

    submitted = await bot.submit(modal, "30", "", "#FFFFFF")

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Too many tiers",
        "The board already has 10 tiers, the most it takes.",
        "-# Remove a tier first by emptying its number.",
    ]
    assert configs.tiers == []


async def test_a_refusal_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, GREEN)
    tiers = await bot.command("tiers", locale=hikari.Locale.DE)
    modal = Modal(await bot.click(tiers, "Stufe hinzufügen", locale=hikari.Locale.DE))

    submitted = await bot.submit(modal, "3", "", "#FFFFFF", locale=hikari.Locale.DE)

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Stufe gibt es schon",
        "Eine andere Stufe beginnt schon bei 3.",
        "-# Bearbeite diese Stufe oder wähle eine andere Zahl.",
    ]


async def test_a_refusal_of_the_hub_is_explained(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = await add_modal(bot)
    configs.refusal = "REASON_INVALID_SETTING"

    submitted = await bot.submit(modal, "5", "🔥", "")

    assert refused(submitted).texts == NOT_ACCEPTED
    assert list(configs.configs[GUILD].tiers) == []


@pytest.mark.parametrize(
    ("reason", "texts"),
    [
        (
            "REASON_INVALID_THRESHOLD",
            [
                f"### {ERROR_ICON} Tier already there",
                "Another tier already starts at 5.",
                "-# Edit that tier, or choose another number.",
            ],
        ),
        (
            "REASON_LIMIT_REACHED",
            [
                f"### {ERROR_ICON} Too many tiers",
                "The board already has 10 tiers, the most it takes.",
                "-# Remove a tier first by emptying its number.",
            ],
        ),
    ],
    ids=["threshold", "limit"],
)
async def test_a_tier_refusal_of_the_hub_speaks_of_tiers(
    bot: SettingsBot, hub: FakeHub, reason: str, texts: list[str]
) -> None:
    configs, _, _ = hub
    modal = await add_modal(bot)
    configs.refusal = reason

    submitted = await bot.submit(modal, "5", "🔥", "")

    assert refused(submitted).texts == texts


async def test_a_deleted_custom_emoji_stays_while_the_rest_of_its_tier_changes(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Tier(threshold=10, emoji=Emoji(custom_id=402), color=0xE24B4A))
    bot.rest.fetch_emoji.side_effect = hikari.NotFoundError(
        url="", headers={}, raw_body="", message="Unknown Emoji", code=10014
    )
    modal = await edit_modal(bot)
    assert modal.fields[1]["value"] == "<:e:402>"

    submitted = await bot.submit(modal, "12", "<:e:402>", "#0000FF")

    assert configs.tiers == [written(Tier(threshold=12, emoji=Emoji(custom_id=402), color=0x0000FF))]
    bot.rest.fetch_emoji.assert_not_awaited()
    assert redrawn(submitted).texts[1] == "### From 12 reactions\n`402` (deleted) · `#0000FF`"


async def test_the_modal_says_when_the_hub_is_out_of_reach(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    modal = await edit_modal(bot)
    configs.unavailable = True

    submitted = await bot.submit(modal, "10", "💥", "#E24B4A")

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Not reachable right now",
        "I can't reach my data at the moment. Try again in a minute.",
    ]


async def test_an_unknown_guild_is_reported_and_its_tier_written(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = await add_modal(bot)
    configs.unregistered_for_tiers.add(GUILD)

    submitted = await bot.submit(modal, "5", "🔥", "")

    bot.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert configs.tiers == [written(Tier(threshold=5, emoji=Emoji(unicode="🔥")))] * 2
    assert redrawn(submitted).texts[1] == "### From 5 reactions\n🔥 · *bot colour*"


async def test_the_overview_opens_the_tiers(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, FIRE)
    overview = await bot.command("overview")

    await bot.click(overview, f"{TIERS_ICON} Tiers")

    screen = bot.updated_screen()
    assert screen.texts == [TIERS_HEADER, "### From 10 reactions\n🔥 · `#E24B4A`"]
    await bot.click(screen, "Back to overview")
    assert bot.updated_screen().texts[0].startswith("# Starboard settings")


async def test_a_tier_above_the_bots_range_opens_and_keeps_its_number(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Tier(threshold=2_000_000_000, emoji=Emoji(unicode="🔥")))
    modal = await edit_modal(bot, "From 2,000,000,000 reactions")

    submitted = await bot.submit(modal, "2000000000", "🔥", "#E24B4A")

    assert modal.fields[0]["max_length"] == 10
    kept = Tier(threshold=2_000_000_000, emoji=Emoji(unicode="🔥"), color=0xE24B4A)
    assert configs.tiers == [written(kept)]
    assert redrawn(submitted).texts[0] == TIERS_HEADER


async def test_a_new_number_above_the_bots_range_is_still_refused(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, Tier(threshold=2_000_000_000, emoji=Emoji(unicode="🔥")))
    modal = await edit_modal(bot, "From 2,000,000,000 reactions")

    submitted = await bot.submit(modal, "2000000001", "🔥", "")

    assert refused(submitted).texts[0] == f"### {ERROR_ICON} Number out of range"
    assert configs.tiers == []

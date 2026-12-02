from __future__ import annotations

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.starboard.v1.starboard_pb2 import Config, Settings, UpdateSettingsRequest
from settings_bot import (
    BUTTON_ICONS,
    COUNTING_HEADER,
    COUNTING_ICON,
    ERROR_ICON,
    GUILD,
    OFF_SWITCH,
    ON_SWITCH,
    STARBOARD,
    FakeHub,
    SettingsBot,
)

REMOVE_AT_DEFAULT = "-# One below the reactions needed, as long as you set nothing else."
DEFAULT_PAGE = [
    COUNTING_HEADER,
    "### Reactions needed\n```py\n3\n```",
    f"### Post removed at\n```py\n2\n```\n{REMOVE_AT_DEFAULT}",
    "### Count own reactions",
    "### Allow bot messages",
]


def option(name: str, value: int | bool) -> hikari.CommandInteractionOption:
    kind = hikari.OptionType.BOOLEAN if isinstance(value, bool) else hikari.OptionType.INTEGER
    return hikari.CommandInteractionOption(name=name, type=kind, value=value, options=None)


async def test_counting_shows_its_page_without_options(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == DEFAULT_PAGE
    assert screen.switch("Count own reactions") == OFF_SWITCH
    assert screen.switch("Allow bot messages") == ON_SWITCH
    assert configs.updates == []


async def test_counting_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(
        settings=Settings(guild_id=GUILD, required=4, remove_at=1, self_stars=True, filter_bots=True)
    )

    screen = await bot.command("counting", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {COUNTING_ICON} Zählen\n-# Wie viele Reaktionen eine Nachricht aufs Board bringen und welche zählen.",
        "### Nötige Reaktionen\n```py\n4\n```",
        "### Post entfernt bei\n```py\n1\n```",
        "### Eigene Reaktionen zählen",
        "### Bot-Nachrichten zulassen",
    ]
    assert screen.switch("Eigene Reaktionen zählen") == ("An", BUTTON_ICONS["toggle_on"])
    assert screen.switch("Bot-Nachrichten zulassen") == ("Aus", BUTTON_ICONS["toggle_off"])


@pytest.mark.parametrize(("required", "removed"), [(5, 4), (1, 0)])
async def test_counting_sets_the_reactions_needed(bot: SettingsBot, hub: FakeHub, required: int, removed: int) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting", option("required", required))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, required=required), update_mask=FieldMask(paths=["required"])
        )
    ]
    assert screen.texts[1:3] == [
        f"### Reactions needed\n```py\n{required}\n```",
        f"### Post removed at\n```py\n{removed}\n```\n{REMOVE_AT_DEFAULT}",
    ]


@pytest.mark.parametrize(
    ("options", "written", "paths", "texts"),
    [
        (
            [option("remove-at", 1)],
            Settings(guild_id=GUILD, remove_at=1),
            ["remove_at"],
            ["### Reactions needed\n```py\n3\n```", "### Post removed at\n```py\n1\n```"],
        ),
        (
            [option("remove-at", 0)],
            Settings(guild_id=GUILD, remove_at=0),
            ["remove_at"],
            ["### Reactions needed\n```py\n3\n```", "### Post removed at\n```py\n0\n```"],
        ),
        (
            [option("required", 8), option("remove-at", 6)],
            Settings(guild_id=GUILD, required=8, remove_at=6),
            ["required", "remove_at"],
            ["### Reactions needed\n```py\n8\n```", "### Post removed at\n```py\n6\n```"],
        ),
    ],
    ids=["below-stored", "zero", "with-required"],
)
async def test_counting_sets_remove_at(
    bot: SettingsBot,
    hub: FakeHub,
    options: list[hikari.CommandInteractionOption],
    written: Settings,
    paths: list[str],
    texts: list[str],
) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting", *options)

    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=paths))]
    assert screen.texts[1:3] == texts


@pytest.mark.parametrize("required", [2, 1])
async def test_counting_refuses_a_required_count_at_or_below_remove_at(
    bot: SettingsBot, hub: FakeHub, required: int
) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3, remove_at=2))

    screen = await bot.command("counting", option("required", required))

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Numbers don't fit",
        f"'Post removed at' is 2, but it has to be below the reactions needed ({required}).",
        "-# Lower it, or raise the reactions needed.",
    ]
    assert configs.updates == []
    assert configs.configs[GUILD].settings == Settings(guild_id=GUILD, required=3, remove_at=2)


@pytest.mark.parametrize(
    ("options", "removed", "required"),
    [
        ([option("remove-at", 5)], 5, 3),
        ([option("remove-at", 3)], 3, 3),
        ([option("required", 4), option("remove-at", 4)], 4, 4),
    ],
    ids=["above", "at", "with-required"],
)
async def test_counting_refuses_remove_at_at_or_above_required(
    bot: SettingsBot, hub: FakeHub, options: list[hikari.CommandInteractionOption], removed: int, required: int
) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting", *options)

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Numbers don't fit",
        f"'Post removed at' is {removed}, but it has to be below the reactions needed ({required}).",
        "-# Lower it, or raise the reactions needed.",
    ]
    assert configs.updates == []


async def test_counting_refusal_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    screen = await bot.command("counting", option("remove-at", 5), locale=hikari.Locale.DE)

    assert screen.texts == [
        f"### {ERROR_ICON} Zahlen passen nicht zusammen",
        "„Post entfernt bei“ ist 5, muss aber unter den nötigen Reaktionen (3) liegen.",
        "-# Senke den Wert oder erhöhe die nötigen Reaktionen.",
    ]


@pytest.mark.parametrize(("value", "filtered", "shown"), [(True, False, ON_SWITCH), (False, True, OFF_SWITCH)])
async def test_counting_maps_bot_messages_to_the_opposite_filter(
    bot: SettingsBot, hub: FakeHub, value: bool, filtered: bool, shown: tuple[str, dict[str, str]]
) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3, filter_bots=not filtered))

    screen = await bot.command("counting", option("bot-messages", value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, filter_bots=filtered), update_mask=FieldMask(paths=["filter_bots"])
        )
    ]
    assert screen.switch("Allow bot messages") == shown


async def test_counting_sets_own_reactions(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting", option("own-reactions", True))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, self_stars=True), update_mask=FieldMask(paths=["self_stars"])
        )
    ]
    assert screen.texts == DEFAULT_PAGE
    assert screen.switch("Count own reactions") == ON_SWITCH


async def test_counting_keeps_a_stored_remove_at_when_other_options_change(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3, remove_at=2))

    screen = await bot.command("counting", option("required", 6), option("own-reactions", True))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, required=6, self_stars=True),
            update_mask=FieldMask(paths=["required", "self_stars"]),
        )
    ]
    assert screen.texts[1:3] == ["### Reactions needed\n```py\n6\n```", "### Post removed at\n```py\n2\n```"]
    assert screen.switch("Count own reactions") == ON_SWITCH

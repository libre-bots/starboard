from __future__ import annotations

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from librebots.starboard.v1.starboard_pb2 import Config, Settings, UpdateSettingsRequest
from settings_bot import GUILD, STARBOARD, FakeHub, SettingsBot

DEFAULT_PAGE = [
    "### Counting",
    "Reactions needed: 3",
    "Post removed at: 2 (one below the reactions needed)",
    "Own reactions count: no",
    "Bot messages on the board: yes",
]


def option(name: str, value: int | bool) -> hikari.CommandInteractionOption:
    kind = hikari.OptionType.BOOLEAN if isinstance(value, bool) else hikari.OptionType.INTEGER
    return hikari.CommandInteractionOption(name=name, type=kind, value=value, options=None)


async def test_counting_shows_its_page_without_options(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == DEFAULT_PAGE
    assert configs.updates == []


async def test_counting_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(
        settings=Settings(guild_id=GUILD, required=4, remove_at=1, self_stars=True, filter_bots=True)
    )

    screen = await bot.command("counting", locale=hikari.Locale.DE)

    assert screen.texts == [
        "### Zählen",
        "Nötige Reaktionen: 4",
        "Post entfernt bei: 1",
        "Eigene Reaktionen zählen: ja",
        "Bot-Nachrichten auf dem Board: nein",
    ]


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
        f"Reactions needed: {required}",
        f"Post removed at: {removed} (one below the reactions needed)",
    ]


@pytest.mark.parametrize(
    ("options", "written", "paths", "texts"),
    [
        (
            [option("remove-at", 1)],
            Settings(guild_id=GUILD, remove_at=1),
            ["remove_at"],
            ["Reactions needed: 3", "Post removed at: 1"],
        ),
        (
            [option("remove-at", 0)],
            Settings(guild_id=GUILD, remove_at=0),
            ["remove_at"],
            ["Reactions needed: 3", "Post removed at: 0"],
        ),
        (
            [option("required", 8), option("remove-at", 6)],
            Settings(guild_id=GUILD, required=8, remove_at=6),
            ["required", "remove_at"],
            ["Reactions needed: 8", "Post removed at: 6"],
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
        "### Numbers don't fit",
        f"'Post removed at' is 2, but it must be below the reactions needed ({required}). "
        "Lower remove-at or raise the reactions needed.",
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
        "### Numbers don't fit",
        f"'Post removed at' is {removed}, but it must be below the reactions needed ({required}). "
        "Lower remove-at or raise the reactions needed.",
    ]
    assert configs.updates == []


async def test_counting_refusal_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    screen = await bot.command("counting", option("remove-at", 5), locale=hikari.Locale.DE)

    assert screen.texts == [
        "### Zahlen passen nicht zusammen",
        "„Post entfernt bei“ ist 5, muss aber unter den nötigen Reaktionen (3) liegen. "
        "Senke entfernen-ab oder erhöhe anzahl.",
    ]


@pytest.mark.parametrize(("value", "filtered", "shown"), [(True, False, "yes"), (False, True, "no")])
async def test_counting_maps_bot_messages_to_the_opposite_filter(
    bot: SettingsBot, hub: FakeHub, value: bool, filtered: bool, shown: str
) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3, filter_bots=not filtered))

    screen = await bot.command("counting", option("bot-messages", value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, filter_bots=filtered), update_mask=FieldMask(paths=["filter_bots"])
        )
    ]
    assert screen.texts[4] == f"Bot messages on the board: {shown}"


async def test_counting_sets_own_reactions(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("counting", option("own-reactions", True))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, self_stars=True), update_mask=FieldMask(paths=["self_stars"])
        )
    ]
    assert screen.texts == [*DEFAULT_PAGE[:3], "Own reactions count: yes", DEFAULT_PAGE[4]]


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
    assert screen.texts[1:4] == ["Reactions needed: 6", "Post removed at: 2", "Own reactions count: yes"]

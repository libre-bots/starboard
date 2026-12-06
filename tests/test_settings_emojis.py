from __future__ import annotations

import asyncio

import hikari
import pytest
from hub_fakes import FakeConfigService
from librebots.starboard.v1.starboard_pb2 import (
    EMOJI_KIND_DOWN,
    EMOJI_KIND_UP,
    BoardEmoji,
    Config,
    Emoji,
    SetEmojisRequest,
    Settings,
)
from settings_bot import (
    EMOJIS_HEADER,
    EMOJIS_ICON,
    ERROR_ICON,
    GUILD,
    STARBOARD,
    FakeHub,
    SettingsBot,
    guild_emoji,
)

PARTY = hikari.Snowflake(400)
ELSEWHERE = hikari.Snowflake(401)


def option(name: str, value: str) -> hikari.CommandInteractionOption:
    return hikari.CommandInteractionOption(name=name, type=hikari.OptionType.STRING, value=value, options=None)


def up(emoji: str | int) -> BoardEmoji:
    found = Emoji(custom_id=emoji) if isinstance(emoji, int) else Emoji(unicode=emoji)
    return BoardEmoji(emoji=found, kind=EMOJI_KIND_UP)


def down(emoji: str) -> BoardEmoji:
    return BoardEmoji(emoji=Emoji(unicode=emoji), kind=EMOJI_KIND_DOWN)


def stored(configs: FakeConfigService, *emojis: BoardEmoji) -> None:
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3), emojis=emojis)


def page(plus: str, minus: str, count: int) -> list[str]:
    return [
        EMOJIS_HEADER,
        f"### Plus\n-# Count for a message\n{plus}",
        f"### Minus\n-# Count against a message\n{minus}",
        f"-# {count} of 10 emojis, plus and minus together",
    ]


async def test_emojis_show_their_page_without_options(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), up("👍"), down("👎"))

    screen = await bot.command("emojis")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == page("> # ⭐ 👍", "> # 👎", 3)
    assert configs.emojis == []


async def test_emojis_page_speaks_the_callers_language(bot: SettingsBot) -> None:
    screen = await bot.command("emojis", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {EMOJIS_ICON} Emojis\n-# Die Reaktionen, die für oder gegen eine Nachricht zählen.",
        "### Plus\n-# Zählen für eine Nachricht\n> # ⭐",
        "### Minus\n-# Zählen gegen eine Nachricht\n> *keine*",
        "-# 1 von 10 Emojis, plus und minus zusammen",
    ]


async def test_emojis_set_plus_and_keep_minus(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), down("👎"))

    screen = await bot.command("emojis", option("plus", "⭐ 👍"))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐"), up("👍"), down("👎")])]
    assert screen.texts == page("> # ⭐ 👍", "> # 👎", 3)


async def test_emojis_set_minus_and_keep_plus(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), up("👍"))

    screen = await bot.command("emojis", option("minus", "👎 😐"))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐"), up("👍"), down("👎"), down("😐")])]
    assert screen.texts == page("> # ⭐ 👍", "> # 👎 😐", 4)


async def test_emojis_changed_at_once_keep_both_changes(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), down("👎"))

    await asyncio.gather(bot.command("emojis", option("plus", "👍")), bot.command("emojis", option("minus", "😐")))

    assert list(configs.configs[GUILD].emojis) == [up("👍"), down("😐")]


async def test_emojis_empty_minus_with_a_dash(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), down("👎"))

    screen = await bot.command("emojis", option("minus", " - "))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐")])]
    assert screen.texts == page("> # ⭐", "> *none*", 1)


@pytest.mark.parametrize(
    ("typed", "emojis"),
    [
        ("👍👌", ["👍", "👌"]),
        ("👩🏽\u200d💻👍🏽", ["👩🏽\u200d💻", "👍🏽"]),
        ("👨\u200d👩\u200d👧⭐", ["👨\u200d👩\u200d👧", "⭐"]),
        ("⭐<:party:400>👍", ["⭐", PARTY, "👍"]),
    ],
    ids=["plain", "skin-tone-and-zwj", "family", "custom"],
)
async def test_emojis_split_emojis_written_together(
    bot: SettingsBot, hub: FakeHub, typed: str, emojis: list[str | int]
) -> None:
    configs, _, _ = hub

    await bot.command("emojis", option("plus", typed))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up(emoji) for emoji in emojis])]


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("⭐\ufe0f", "⭐"),
        ("❤", "❤\ufe0f"),
        ("❤\ufe0f", "❤\ufe0f"),
        ("👍🏽", "👍🏽"),
        ("🏳\u200d🌈", "🏳\ufe0f\u200d🌈"),
        ("❤\u200d🔥", "❤\ufe0f\u200d🔥"),
        ("1\u20e3", "1\ufe0f\u20e3"),
    ],
    ids=["star", "heart", "qualified-heart", "skin-tone", "rainbow-flag", "heart-on-fire", "keycap"],
)
async def test_emojis_store_the_form_discord_uses(bot: SettingsBot, hub: FakeHub, typed: str, kept: str) -> None:
    configs, _, _ = hub

    await bot.command("emojis", option("plus", typed))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up(kept)])]


@pytest.mark.parametrize("typed", ["<:party:400>", "<a:party:400>"], ids=["still", "animated"])
async def test_emojis_accept_a_custom_emoji_of_this_server(bot: SettingsBot, hub: FakeHub, typed: str) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option("plus", f"⭐ {typed}"))

    bot.rest.fetch_emoji.assert_awaited_once_with(GUILD, PARTY)
    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("⭐"), up(PARTY)])]
    assert screen.texts[1] == "### Plus\n-# Count for a message\n> # ⭐ <:party:400>"


async def test_emojis_refuse_a_custom_emoji_of_another_server(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.rest.fetch_emoji.side_effect = hikari.NotFoundError(
        url="https://discord.com/api/v10/guilds/100/emojis/401", headers={}, raw_body=b""
    )

    screen = await bot.command("emojis", option("plus", "⭐ <:elsewhere:401>"))

    bot.rest.fetch_emoji.assert_awaited_once_with(GUILD, ELSEWHERE)
    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Not an emoji I can count",
        "I can't count <:elsewhere:401>.",
        "-# Use standard emojis or this server's own.",
    ]
    assert configs.emojis == []


async def test_emojis_refuse_a_custom_emoji_discord_cannot_look_up(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.rest.fetch_emoji.side_effect = hikari.BadRequestError(
        url="https://discord.com/api/v10/guilds/100/emojis/18446744073709551615", headers={}, raw_body=b""
    )

    screen = await bot.command("emojis", option("plus", "⭐ <:x:18446744073709551615>"))

    bot.rest.fetch_emoji.assert_awaited_once_with(GUILD, 2**64 - 1)
    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Not an emoji I can count",
        "I can't count <:x:18446744073709551615>.",
        "-# Use standard emojis or this server's own.",
    ]
    assert configs.emojis == []


async def test_emojis_refuse_a_custom_emoji_id_beyond_64_bits(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option("plus", "⭐ <:x:18446744073709551616>"))

    bot.rest.fetch_emoji.assert_not_awaited()
    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Not an emoji I can count",
        "I can't count <:x:18446744073709551616>.",
        "-# Use standard emojis or this server's own.",
    ]
    assert configs.emojis == []


@pytest.mark.parametrize(
    ("name", "typed", "piece"),
    [
        ("plus", "⭐abc", "abc"),
        ("plus", "star", "star"),
        ("plus", "⭐ <:party:400>x 👍", "x"),
        ("plus", "👍\u200d👌", "👍\u200d👌"),
        ("minus", "👎 :(", ":("),
    ],
    ids=["after-an-emoji", "word", "after-a-custom-emoji", "unknown-sequence", "minus"],
)
async def test_emojis_refuse_text(bot: SettingsBot, hub: FakeHub, name: str, typed: str, piece: str) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option(name, typed))

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Not an emoji I can count",
        f"I can't count {piece}.",
        "-# Use standard emojis or this server's own.",
    ]
    assert configs.emojis == []


async def test_emojis_refuse_an_empty_plus(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option("plus", "-"))

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Plus can't be empty",
        "At least one emoji has to count for a message.",
        "-# Give plus one emoji or more.",
    ]
    assert configs.emojis == []


@pytest.mark.parametrize(
    ("options", "kept", "twice"),
    [
        ([option("plus", "⭐ 👍👍")], [], "👍"),
        ([option("plus", "⭐ ⭐\ufe0f")], [], "⭐"),
        ([option("plus", "<:party:400> <a:party:400>")], [], "<:e:400>"),
        ([option("plus", "⭐ 👍"), option("minus", "👍")], [], "👍"),
        ([option("plus", "⭐ 👎")], [up("⭐"), down("👎")], "👎"),
    ],
    ids=["plus", "same-after-normalising", "custom", "plus-and-minus", "kept-minus"],
)
async def test_emojis_refuse_a_duplicate(
    bot: SettingsBot,
    hub: FakeHub,
    options: list[hikari.CommandInteractionOption],
    kept: list[BoardEmoji],
    twice: str,
) -> None:
    configs, _, _ = hub
    if kept:
        stored(configs, *kept)

    screen = await bot.command("emojis", *options)

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Emoji given twice",
        f"{twice} comes up twice.",
        "-# Give each emoji once, in plus or in minus.",
    ]
    assert configs.emojis == []


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("⭐👍👌😀😁😂🤣😃😄😅😆", []),
        ("⭐👍👌😀😁😂🤣😃", [down("👎"), down("😐"), down("😡")]),
    ],
    ids=["plus", "with-kept-minus"],
)
async def test_emojis_refuse_more_than_ten(bot: SettingsBot, hub: FakeHub, typed: str, kept: list[BoardEmoji]) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), *kept)

    screen = await bot.command("emojis", option("plus", typed))

    assert screen.accent == 0xE24B4A
    assert screen.texts == [
        f"### {ERROR_ICON} Too many emojis",
        "That's 11 emojis, but the board takes at most 10, plus and minus together.",
        "-# Choose fewer.",
    ]
    assert configs.emojis == []


async def test_emojis_take_ten(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option("plus", "⭐👍👌😀😁😂🤣"), option("minus", "👎😐😡"))

    assert len(configs.emojis[0].emojis) == 10
    assert screen.texts[3] == "-# 10 of 10 emojis, plus and minus together"


async def test_emojis_report_an_unknown_guild_and_try_again(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.unregistered.add(GUILD)

    screen = await bot.command("emojis", option("plus", "👍"), option("minus", "👎"))

    bot.reporter.joined.assert_awaited_once_with(GUILD, preferred_locale="de", member_count=12)
    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up("👍"), down("👎")])] * 2
    assert screen.texts == page("> # 👍", "> # 👎", 2)


@pytest.mark.parametrize(
    ("reason", "texts"),
    [
        (
            "REASON_INVALID_EMOJI",
            [f"### {ERROR_ICON} Emoji not accepted", "I can't use this emoji for the board.", "-# Choose another one."],
        ),
        (
            "REASON_LIMIT_REACHED",
            [
                f"### {ERROR_ICON} Too many",
                "That's more than the starboard can hold: at most 10 emojis in all.",
                "-# Choose fewer.",
            ],
        ),
    ],
)
async def test_emojis_explain_a_refusal_of_the_hub(
    bot: SettingsBot, hub: FakeHub, reason: str, texts: list[str]
) -> None:
    configs, _, _ = hub
    configs.refusal = reason

    screen = await bot.command("emojis", option("plus", "👍"))

    assert screen.accent == 0xE24B4A
    assert screen.texts == texts
    assert list(configs.configs[GUILD].emojis) == [up("⭐")]


@pytest.mark.parametrize(
    ("typed", "emojis"),
    [("🇦", ["🇦"]), ("🇦\ufe0f", ["🇦"]), ("🇦🇧 ⭐", ["🇦", "🇧", "⭐"]), ("🇩🇪🇦", ["🇩🇪", "🇦"])],
    ids=["letter", "letter-with-fe0f", "two-letters", "flag-then-letter"],
)
async def test_emojis_take_single_regional_letters(
    bot: SettingsBot, hub: FakeHub, typed: str, emojis: list[str]
) -> None:
    configs, _, _ = hub

    await bot.command("emojis", option("plus", typed))

    assert configs.emojis == [SetEmojisRequest(guild_id=GUILD, emojis=[up(emoji) for emoji in emojis])]


async def test_emojis_refuse_a_regional_letter_run_with_text(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("emojis", option("plus", "a🇦"))

    assert screen.texts[1] == "I can't count a🇦."
    assert configs.emojis == []


async def test_emojis_page_draws_animated_emojis_and_names_deleted_ones_by_id(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    bot.guild_emojis[hikari.Snowflake(403)] = guild_emoji(bot.app, hikari.Snowflake(403), "dance", animated=True)
    stored(configs, up("⭐"), up(PARTY), up(402), up(403), BoardEmoji(emoji=Emoji(custom_id=404), kind=EMOJI_KIND_DOWN))

    screen = await bot.command("emojis")

    assert screen.texts == page("> # ⭐ <:party:400> <a:dance:403>\n> -# `402` (deleted)", "> -# `404` (deleted)", 5)


async def test_emojis_page_names_deleted_emojis_in_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    stored(configs, up("⭐"), up(402), up(405))

    screen = await bot.command("emojis", locale=hikari.Locale.DE)

    assert screen.texts[1] == "### Plus\n-# Zählen für eine Nachricht\n> # ⭐\n> -# `402` (gelöscht) · `405` (gelöscht)"

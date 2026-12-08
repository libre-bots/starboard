from __future__ import annotations

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import default_config
from librebots.starboard.v1.starboard_pb2 import (
    ON_POST_DELETED_FREEZE,
    ON_POST_DELETED_NOTHING,
    ON_POST_DELETED_REPOST,
    ON_POST_DELETED_TRASH,
    POST_STYLE_FORWARD,
    REACT_ON_POST_NONE,
    REACT_ON_POST_UPVOTE,
    REACT_ON_POST_UPVOTE_DOWNVOTE,
    Config,
    OnPostDeleted,
    ReactOnPost,
    Settings,
    UpdateSettingsRequest,
)
from settings_bot import (
    BEHAVIOUR_HEADER,
    BEHAVIOUR_ICON,
    BUTTON_ICONS,
    ERROR_ICON,
    GUILD,
    OFF_SWITCH,
    ON_SWITCH,
    STARBOARD,
    FakeHub,
    Screen,
    SettingsBot,
)

DELETED_POSTS = "Choose what happens to deleted posts"
REACTIONS = "Choose my reactions on posts"
EDITS = "### Follow edits\n-# When someone edits a starred message, I edit its post to match."
DELETIONS = "### Follow deletions\n-# When someone deletes a starred message, I delete its post too."
ON_POST_DELETED = "### When a post is deleted\n-# What happens when someone deletes a post on the board by hand."
REACTIONS_LINE = "### My reactions on posts\n-# Which emojis I react with on a post when I post a message."
PAGE = [BEHAVIOUR_HEADER, EDITS, DELETIONS, ON_POST_DELETED, REACTIONS_LINE]
DELETED_POST_OPTIONS = [
    (
        "Nothing",
        "ON_POST_DELETED_NOTHING",
        "When someone deletes a post, the next reaction can post the message again.",
    ),
    ("Post again", "ON_POST_DELETED_REPOST", "When someone deletes a post, I post the message again right away."),
    (
        "Freeze",
        "ON_POST_DELETED_FREEZE",
        "When someone deletes a post, the message stops counting and stays off the board.",
    ),
    (
        "Trash",
        "ON_POST_DELETED_TRASH",
        "When someone deletes a post, the message stops counting and is marked as removed by a moderator.",
    ),
]
REACTION_OPTIONS = [
    ("None", "REACT_ON_POST_NONE", "When I post a message, I add no reactions to the post."),
    ("Plus", "REACT_ON_POST_UPVOTE", "When I post a message, I react to the post with the first plus emoji."),
    (
        "Plus and minus",
        "REACT_ON_POST_UPVOTE_DOWNVOTE",
        "When I post a message, I react to the post with the first plus and the first minus emoji.",
    ),
]


def options(screen: Screen, placeholder: str) -> list[tuple[str, str, str]]:
    return [
        (option["label"], option["value"], option["description"]) for option in screen.selects[placeholder]["options"]
    ]


def picked(screen: Screen, placeholder: str) -> list[str]:
    return [option["label"] for option in screen.selects[placeholder]["options"] if option.get("default")]


async def test_behaviour_shows_its_page(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("behaviour")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == PAGE
    assert screen.switch("Follow edits") == ON_SWITCH
    assert screen.switch("Follow deletions") == ON_SWITCH
    assert screen.sections["Follow edits"]["style"] == hikari.ButtonStyle.SECONDARY
    assert options(screen, DELETED_POSTS) == DELETED_POST_OPTIONS
    assert options(screen, REACTIONS) == REACTION_OPTIONS
    assert picked(screen, DELETED_POSTS) == ["Freeze"]
    assert picked(screen, REACTIONS) == ["Plus"]
    assert screen.rows == [[DELETED_POSTS], [REACTIONS], ["Back to overview"]]
    assert screen.buttons["Back to overview"]["emoji"] == BUTTON_ICONS["back"]
    assert screen.kinds[:2] == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.SEPARATOR]
    assert screen.kinds[-2:] == [hikari.ComponentType.SEPARATOR, hikari.ComponentType.ACTION_ROW]
    assert configs.updates == []


async def test_follow_edits_is_shown_but_cannot_change_on_a_forward_board(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = default_config(GUILD)
    configs.configs[GUILD].settings.post_style = POST_STYLE_FORWARD

    screen = await bot.command("behaviour")

    assert screen.texts == [
        BEHAVIOUR_HEADER,
        f"{EDITS}\n-# Forwards never change once they're posted, so they don't follow edits.",
        DELETIONS,
        ON_POST_DELETED,
        REACTIONS_LINE,
    ]
    assert screen.switch("Follow edits") == ON_SWITCH
    assert screen.sections["Follow edits"]["disabled"] is True
    assert not screen.sections["Follow deletions"].get("disabled")
    assert configs.updates == []


async def test_follow_edits_can_change_on_a_copy_board(bot: SettingsBot, hub: FakeHub) -> None:
    screen = await bot.command("behaviour")

    assert not screen.sections["Follow edits"].get("disabled")


async def test_the_forward_line_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = default_config(GUILD)
    configs.configs[GUILD].settings.post_style = POST_STYLE_FORWARD

    screen = await bot.command("behaviour", locale=hikari.Locale.DE)

    assert screen.texts[1] == (
        "### Bearbeitungen übernehmen\n-# Bearbeitet jemand eine Nachricht mit Sternen, passe ich ihren Post an.\n"
        "-# Weiterleitungen ändern sich nach dem Posten nie, deshalb übernehmen sie keine Bearbeitungen."
    )


async def test_behaviour_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(
        settings=Settings(
            guild_id=GUILD,
            required=3,
            sync_edits=False,
            sync_deletes=False,
            on_post_deleted=ON_POST_DELETED_TRASH,
            react_on_post=REACT_ON_POST_UPVOTE_DOWNVOTE,
        )
    )

    screen = await bot.command("behaviour", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {BEHAVIOUR_ICON} Verhalten\n-# Wie Posts ihren Nachrichten folgen und wie ich auf sie reagiere.",
        "### Bearbeitungen übernehmen\n-# Bearbeitet jemand eine Nachricht mit Sternen, passe ich ihren Post an.",
        "### Löschungen übernehmen\n-# Löscht jemand eine Nachricht mit Sternen, lösche ich auch ihren Post.",
        "### Wenn ein Post gelöscht wird\n-# Was geschieht, wenn jemand einen Post auf dem Board von Hand löscht.",
        "### Meine Reaktionen auf Posts\n-# Womit ich auf einen Post reagiere, wenn ich eine Nachricht poste.",
    ]
    assert screen.switch("Bearbeitungen übernehmen") == ("Aus", BUTTON_ICONS["toggle_off"])
    assert screen.switch("Löschungen übernehmen") == ("Aus", BUTTON_ICONS["toggle_off"])
    assert [label for label, _, _ in options(screen, "Umgang mit gelöschten Posts wählen")] == [
        "Nichts",
        "Neu posten",
        "Einfrieren",
        "Papierkorb",
    ]
    assert picked(screen, "Umgang mit gelöschten Posts wählen") == ["Papierkorb"]
    assert [label for label, _, _ in options(screen, "Reaktionen auf Posts wählen")] == [
        "Keine",
        "Plus",
        "Plus und Minus",
    ]
    assert picked(screen, "Reaktionen auf Posts wählen") == ["Plus und Minus"]
    assert screen.rows[-1] == ["Zurück zur Übersicht"]


@pytest.mark.parametrize("locale", [hikari.Locale.EN_US, hikari.Locale.DE])
async def test_every_choice_fits_discords_select_menu(bot: SettingsBot, locale: hikari.Locale) -> None:
    screen = await bot.command("behaviour", locale=locale)

    for select in screen.selects.values():
        assert all(len(option["label"]) <= 100 for option in select["options"])
        assert all(len(option["description"]) <= 100 for option in select["options"])


async def test_unset_choices_show_what_posts_follow(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3))

    screen = await bot.command("behaviour")

    assert screen.texts == PAGE
    assert picked(screen, DELETED_POSTS) == ["Nothing"]
    assert picked(screen, REACTIONS) == ["Plus"]


@pytest.mark.parametrize(
    ("setting", "written", "path"),
    [
        ("Follow edits", Settings(guild_id=GUILD, sync_edits=False), "sync_edits"),
        ("Follow deletions", Settings(guild_id=GUILD, sync_deletes=False), "sync_deletes"),
    ],
)
async def test_behaviour_switches_write_only_their_field(
    bot: SettingsBot, hub: FakeHub, setting: str, written: Settings, path: str
) -> None:
    configs, _, _ = hub
    behaviour = await bot.command("behaviour")

    await bot.click(behaviour, setting)

    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=[path]))]
    screen = bot.updated_screen()
    assert screen.switch(setting) == OFF_SWITCH
    assert screen.texts == PAGE
    await bot.click(screen, setting)
    assert bot.updated_screen().switch(setting) == ON_SWITCH


async def test_a_switch_on_an_outdated_panel_writes_the_state_it_showed(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    behaviour = await bot.command("behaviour")

    await bot.click(behaviour, "Follow edits")
    await bot.click(behaviour, "Follow edits")

    written = Settings(guild_id=GUILD, sync_edits=False)
    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=["sync_edits"]))] * 2
    assert bot.updated_screen().switch("Follow edits") == OFF_SWITCH


@pytest.mark.parametrize(
    ("value", "label", "hint"),
    [
        (
            ON_POST_DELETED_NOTHING,
            "Nothing",
            "When someone deletes a post, the next reaction can post the message again.",
        ),
        (ON_POST_DELETED_REPOST, "Post again", "When someone deletes a post, I post the message again right away."),
        (
            ON_POST_DELETED_FREEZE,
            "Freeze",
            "When someone deletes a post, the message stops counting and stays off the board.",
        ),
        (
            ON_POST_DELETED_TRASH,
            "Trash",
            "When someone deletes a post, the message stops counting and is marked as removed by a moderator.",
        ),
    ],
)
async def test_on_post_deleted_select_writes_only_its_field(
    bot: SettingsBot, hub: FakeHub, value: OnPostDeleted.ValueType, label: str, hint: str
) -> None:
    configs, _, _ = hub
    behaviour = await bot.command("behaviour")

    await bot.click(behaviour, DELETED_POSTS, OnPostDeleted.Name(value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, on_post_deleted=value), update_mask=FieldMask(paths=["on_post_deleted"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == PAGE
    assert picked(screen, DELETED_POSTS) == [label]
    assert (label, OnPostDeleted.Name(value), hint) in options(screen, DELETED_POSTS)


@pytest.mark.parametrize(
    ("value", "label", "hint"),
    [
        (REACT_ON_POST_NONE, "None", "When I post a message, I add no reactions to the post."),
        (REACT_ON_POST_UPVOTE, "Plus", "When I post a message, I react to the post with the first plus emoji."),
        (
            REACT_ON_POST_UPVOTE_DOWNVOTE,
            "Plus and minus",
            "When I post a message, I react to the post with the first plus and the first minus emoji.",
        ),
    ],
)
async def test_react_on_post_select_writes_only_its_field(
    bot: SettingsBot, hub: FakeHub, value: ReactOnPost.ValueType, label: str, hint: str
) -> None:
    configs, _, _ = hub
    behaviour = await bot.command("behaviour")

    await bot.click(behaviour, REACTIONS, ReactOnPost.Name(value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, react_on_post=value), update_mask=FieldMask(paths=["react_on_post"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == PAGE
    assert picked(screen, REACTIONS) == [label]
    assert (label, ReactOnPost.Name(value), hint) in options(screen, REACTIONS)


async def test_a_hub_refusal_leaves_the_behaviour_unchanged(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    behaviour = await bot.command("behaviour")
    configs.refusal = "REASON_INVALID_SETTING"

    await bot.click(behaviour, REACTIONS, "REACT_ON_POST_NONE")

    reply = bot.replied_screen()
    assert reply.accent == 0xE24B4A
    assert reply.texts == [
        f"### {ERROR_ICON} Setting not accepted",
        "The starboard doesn't take one of these values.",
        "-# Change it and try again.",
    ]
    assert configs.configs[GUILD].settings.react_on_post == REACT_ON_POST_UPVOTE


async def test_a_changed_behaviour_shows_when_the_page_opens_again(bot: SettingsBot) -> None:
    behaviour = await bot.command("behaviour")
    await bot.click(behaviour, DELETED_POSTS, "ON_POST_DELETED_REPOST")
    await bot.click(bot.updated_screen(), "Back to overview")

    await bot.click(bot.updated_screen(), f"{BEHAVIOUR_ICON} Behaviour")

    assert picked(bot.updated_screen(), DELETED_POSTS) == ["Post again"]

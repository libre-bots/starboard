from __future__ import annotations

from unittest.mock import NonCallableMagicMock

import hikari
import pytest
from google.protobuf.field_mask_pb2 import FieldMask
from hub_fakes import default_config
from librebots.starboard.v1.starboard_pb2 import (
    JUMP_LINK_BUTTON,
    JUMP_LINK_LINK,
    JUMP_LINK_MENTION,
    NAME_STYLE_DISPLAY_NAME,
    NAME_STYLE_NICKNAME,
    NAME_STYLE_USERNAME,
    POST_STYLE_COPY,
    POST_STYLE_FORWARD,
    Config,
    JumpLink,
    NameStyle,
    Settings,
    UpdateSettingsRequest,
)
from settings_bot import (
    BUTTON_ICONS,
    ERROR_ICON,
    GUILD,
    OFF_SWITCH,
    ON_SWITCH,
    POST_HEADER,
    POST_ICON,
    STARBOARD,
    FakeHub,
    Modal,
    Screen,
    SettingsBot,
)

STYLES = "Choose how messages are posted"
NAMES = "Choose the name posts show"
JUMP_LINKS = "Choose how posts link to the message"
STYLE = "### Post style\n-# How I post a message on the board: as a copy I build, or as a Discord forward."
SETTINGS = [
    STYLE,
    "### Author's name\n-# Which of the author's names the post shows.",
    "### Mention the author\n-# The post mentions the author without a ping instead of naming them.",
    "### Avatar\n-# The post shows the author's avatar beside their name.",
    "### Replied-to message\n-# The post of a reply shows a snippet of the message it answers.",
    "### Link to the message\n-# How the post links to the message it copies.",
    "### Links as text\n-# The post leaves out link previews and keeps the links in its text.",
    "### Upload attachments again\n-# The post carries its own copies of the files, which outlast the message.",
]
LIMITS = [
    "### Text length\n```py\n1000\n```\n-# Longer text is cut at this many characters.",
    "### Images\n```py\n4\n```\n-# A post shows at most this many images, videos and stickers.",
    "### Embeds\n```py\n4\n```\n-# A post shows at most this many link previews and embeds.",
]
PAGE = [POST_HEADER, *SETTINGS, *LIMITS]
FORWARD_PAGE = [POST_HEADER, STYLE, SETTINGS[1], SETTINGS[2], SETTINGS[5]]
STYLE_OPTIONS = [
    ("Copy", "POST_STYLE_COPY", "I build the post from the message: the author, the text, previews and images."),
    ("Forward", "POST_STYLE_FORWARD", "A Discord forward of the message as it is now, with my count message above it."),
]
NAME_OPTIONS = [
    (
        "Nickname",
        "NAME_STYLE_NICKNAME",
        "Posts show the author's nickname on this server, or their display name if they have none.",
    ),
    ("Display name", "NAME_STYLE_DISPLAY_NAME", "Posts show the name the author has on every server."),
    ("Username", "NAME_STYLE_USERNAME", "Posts show the author's unique username."),
]
JUMP_LINK_OPTIONS = [
    ("Button", "JUMP_LINK_BUTTON", "A 'Jump to message' button at the bottom of the post."),
    ("Link", "JUMP_LINK_LINK", "A 'Jump to message' link beside the count."),
    (
        "Message link",
        "JUMP_LINK_MENTION",
        "The message's link beside the count, which Discord shows with the channel's name.",
    ),
]
NOT_ACCEPTED = [
    f"### {ERROR_ICON} Setting not accepted",
    "The starboard doesn't take one of these values.",
    "-# Change it and try again.",
]


def options(screen: Screen, placeholder: str) -> list[tuple[str, str, str]]:
    return [
        (option["label"], option["value"], option["description"]) for option in screen.selects[placeholder]["options"]
    ]


def picked(screen: Screen, placeholder: str) -> list[str]:
    return [option["label"] for option in screen.selects[placeholder]["options"] if option.get("default")]


def limits(**changed: int) -> UpdateSettingsRequest:
    settings = Settings(guild_id=GUILD)
    for name, value in changed.items():
        setattr(settings, name, value)
    return UpdateSettingsRequest(settings=settings, update_mask=FieldMask(paths=list(changed)))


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


async def test_post_shows_its_page(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub

    screen = await bot.command("post")

    assert screen.accent == STARBOARD.accent_color
    assert screen.texts == PAGE
    assert screen.switch("Mention the author") == OFF_SWITCH
    assert screen.switch("Avatar") == ON_SWITCH
    assert screen.switch("Replied-to message") == ON_SWITCH
    assert screen.switch("Links as text") == OFF_SWITCH
    assert screen.switch("Upload attachments again") == OFF_SWITCH
    assert screen.switch("Text length") == ("Change limits", BUTTON_ICONS["edit"])
    assert options(screen, STYLES) == STYLE_OPTIONS
    assert options(screen, NAMES) == NAME_OPTIONS
    assert options(screen, JUMP_LINKS) == JUMP_LINK_OPTIONS
    assert picked(screen, STYLES) == ["Copy"]
    assert picked(screen, NAMES) == ["Display name"]
    assert picked(screen, JUMP_LINKS) == ["Message link"]
    assert screen.rows == [[STYLES], [NAMES], [JUMP_LINKS], ["Back to overview"]]
    assert screen.kinds[:2] == [hikari.ComponentType.TEXT_DISPLAY, hikari.ComponentType.SEPARATOR]
    assert screen.kinds[-2:] == [hikari.ComponentType.SEPARATOR, hikari.ComponentType.ACTION_ROW]
    assert screen.size <= 40
    assert configs.updates == []


async def test_post_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(
        settings=Settings(
            guild_id=GUILD,
            required=3,
            name_style=NAME_STYLE_NICKNAME,
            mention_author=True,
            jump_link=JUMP_LINK_BUTTON,
            links_as_text=True,
            reupload_attachments=True,
            max_content=200,
            max_images=1,
            max_embeds=0,
        )
    )

    screen = await bot.command("post", locale=hikari.Locale.DE)

    assert screen.texts == [
        f"# {POST_ICON} Post\n-# Wie Posts aussehen: Kopie oder Weiterleitung, Name, Link, Grenzen.",
        "### Art der Posts\n-# Wie ich eine Nachricht auf das Board bringe: als Kopie, die ich baue, oder als "
        "Discord-Weiterleitung.",
        "### Name des Autors\n-# Welchen der Namen des Autors der Post zeigt.",
        "### Autor erwähnen\n-# Der Post erwähnt den Autor ohne Ping, statt ihn beim Namen zu nennen.",
        "### Avatar\n-# Der Post zeigt den Avatar des Autors neben seinem Namen.",
        "### Beantwortete Nachricht\n-# Der Post einer Antwort zeigt einen Ausschnitt der beantworteten Nachricht.",
        "### Link zur Nachricht\n-# Wie der Post auf die Nachricht verlinkt, die er zeigt.",
        "### Links als Text\n-# Der Post lässt Linkvorschauen weg und behält die Links in seinem Text.",
        "### Anhänge neu hochladen\n-# Der Post trägt eigene Kopien der Dateien, die die Nachricht überdauern.",
        "### Textlänge\n```py\n200\n```\n-# Längerer Text wird nach so vielen Zeichen gekürzt.",
        "### Bilder\n```py\n1\n```\n-# Ein Post zeigt höchstens so viele Bilder, Videos und Sticker.",
        "### Embeds\n```py\n0\n```\n-# Ein Post zeigt höchstens so viele Linkvorschauen und Embeds.",
    ]
    assert screen.switch("Autor erwähnen") == ("An", BUTTON_ICONS["toggle_on"])
    assert screen.switch("Avatar") == ("Aus", BUTTON_ICONS["toggle_off"])
    assert screen.switch("Beantwortete Nachricht") == ("Aus", BUTTON_ICONS["toggle_off"])
    assert screen.switch("Links als Text") == ("An", BUTTON_ICONS["toggle_on"])
    assert screen.switch("Anhänge neu hochladen") == ("An", BUTTON_ICONS["toggle_on"])
    assert screen.switch("Textlänge") == ("Grenzen ändern", BUTTON_ICONS["edit"])
    assert [label for label, _, _ in options(screen, "Namen für Posts wählen")] == [
        "Spitzname",
        "Anzeigename",
        "Benutzername",
    ]
    assert [label for label, _, _ in options(screen, "Art der Posts wählen")] == ["Kopie", "Weiterleitung"]
    assert picked(screen, "Art der Posts wählen") == ["Kopie"]
    assert picked(screen, "Namen für Posts wählen") == ["Spitzname"]
    assert [label for label, _, _ in options(screen, "Link zur Nachricht wählen")] == [
        "Button",
        "Link",
        "Nachrichtenlink",
    ]
    assert picked(screen, "Link zur Nachricht wählen") == ["Button"]
    assert screen.rows[-1] == ["Zurück zur Übersicht"]


@pytest.mark.parametrize("locale", [hikari.Locale.EN_US, hikari.Locale.DE])
async def test_every_choice_fits_discords_select_menu(bot: SettingsBot, locale: hikari.Locale) -> None:
    screen = await bot.command("post", locale=locale)

    for select in screen.selects.values():
        assert all(len(option["label"]) <= 100 for option in select["options"])
        assert all(len(option["description"]) <= 100 for option in select["options"])


async def test_unset_choices_show_what_posts_follow(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = Config(settings=Settings(guild_id=GUILD, required=3))

    screen = await bot.command("post")

    assert screen.texts[:9] == [POST_HEADER, *SETTINGS]
    assert picked(screen, STYLES) == ["Copy"]
    assert picked(screen, NAMES) == ["Display name"]
    assert picked(screen, JUMP_LINKS) == ["Message link"]


@pytest.mark.parametrize(
    ("setting", "written", "path"),
    [
        ("Mention the author", Settings(guild_id=GUILD, mention_author=True), "mention_author"),
        ("Avatar", Settings(guild_id=GUILD, show_avatar=False), "show_avatar"),
        ("Replied-to message", Settings(guild_id=GUILD, show_reply=False), "show_reply"),
        ("Links as text", Settings(guild_id=GUILD, links_as_text=True), "links_as_text"),
        (
            "Upload attachments again",
            Settings(guild_id=GUILD, reupload_attachments=True),
            "reupload_attachments",
        ),
    ],
)
async def test_post_switches_write_only_their_field(
    bot: SettingsBot, hub: FakeHub, setting: str, written: Settings, path: str
) -> None:
    configs, _, _ = hub
    post = await bot.command("post")
    before = post.switch(setting)

    await bot.click(post, setting)

    assert configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=[path]))]
    screen = bot.updated_screen()
    assert screen.switch(setting) != before
    assert screen.texts == PAGE
    await bot.click(screen, setting)
    assert bot.updated_screen().switch(setting) == before


async def test_a_switch_on_an_outdated_panel_writes_the_state_it_showed(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    post = await bot.command("post")

    await bot.click(post, "Avatar")
    await bot.click(post, "Avatar")

    written = Settings(guild_id=GUILD, show_avatar=False)
    assert (
        configs.updates == [UpdateSettingsRequest(settings=written, update_mask=FieldMask(paths=["show_avatar"]))] * 2
    )


@pytest.mark.parametrize(
    ("value", "label"),
    [(NAME_STYLE_NICKNAME, "Nickname"), (NAME_STYLE_DISPLAY_NAME, "Display name"), (NAME_STYLE_USERNAME, "Username")],
)
async def test_name_select_writes_only_its_field(
    bot: SettingsBot, hub: FakeHub, value: NameStyle.ValueType, label: str
) -> None:
    configs, _, _ = hub
    post = await bot.command("post")

    await bot.click(post, NAMES, NameStyle.Name(value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, name_style=value), update_mask=FieldMask(paths=["name_style"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == PAGE
    assert picked(screen, NAMES) == [label]


async def test_style_select_writes_only_its_field_and_leaves_only_what_forwards_follow(
    bot: SettingsBot, hub: FakeHub
) -> None:
    configs, _, _ = hub
    post = await bot.command("post")

    await bot.click(post, STYLES, "POST_STYLE_FORWARD")

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, post_style=POST_STYLE_FORWARD),
            update_mask=FieldMask(paths=["post_style"]),
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == FORWARD_PAGE
    assert picked(screen, STYLES) == ["Forward"]
    assert screen.rows == [[STYLES], [NAMES], [JUMP_LINKS], ["Back to overview"]]
    assert list(screen.sections) == ["Mention the author"]
    assert screen.kinds[-2:] == [hikari.ComponentType.SEPARATOR, hikari.ComponentType.ACTION_ROW]


async def test_forward_page_speaks_the_callers_language(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = default_config(GUILD)
    configs.configs[GUILD].settings.post_style = POST_STYLE_FORWARD

    screen = await bot.command("post", locale=hikari.Locale.DE)

    assert [text.partition("\n")[0] for text in screen.texts[1:]] == [
        "### Art der Posts",
        "### Name des Autors",
        "### Autor erwähnen",
        "### Link zur Nachricht",
    ]
    assert picked(screen, "Art der Posts wählen") == ["Weiterleitung"]


async def test_a_forward_board_hides_the_upload_switch_it_does_not_follow(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = default_config(GUILD)
    configs.configs[GUILD].settings.post_style = POST_STYLE_FORWARD
    configs.configs[GUILD].settings.reupload_attachments = True

    screen = await bot.command("post")

    assert screen.texts == FORWARD_PAGE
    assert "Upload attachments again" not in screen.sections


async def test_style_select_writes_the_copy_back(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    configs.configs[GUILD] = default_config(GUILD)
    configs.configs[GUILD].settings.post_style = POST_STYLE_FORWARD
    post = await bot.command("post")
    assert post.texts == FORWARD_PAGE

    await bot.click(post, STYLES, "POST_STYLE_COPY")

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, post_style=POST_STYLE_COPY), update_mask=FieldMask(paths=["post_style"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == PAGE
    assert picked(screen, STYLES) == ["Copy"]


@pytest.mark.parametrize(
    ("value", "label"), [(JUMP_LINK_BUTTON, "Button"), (JUMP_LINK_LINK, "Link"), (JUMP_LINK_MENTION, "Message link")]
)
async def test_jump_link_select_writes_only_its_field(
    bot: SettingsBot, hub: FakeHub, value: JumpLink.ValueType, label: str
) -> None:
    configs, _, _ = hub
    post = await bot.command("post")

    await bot.click(post, JUMP_LINKS, JumpLink.Name(value))

    assert configs.updates == [
        UpdateSettingsRequest(
            settings=Settings(guild_id=GUILD, jump_link=value), update_mask=FieldMask(paths=["jump_link"])
        )
    ]
    screen = bot.updated_screen()
    assert screen.texts == PAGE
    assert picked(screen, JUMP_LINKS) == [label]


async def test_a_hub_refusal_leaves_the_post_page_unchanged(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    post = await bot.command("post")
    configs.refusal = "REASON_INVALID_SETTING"

    await bot.click(post, NAMES, "NAME_STYLE_USERNAME")

    reply = bot.replied_screen()
    assert reply.accent == 0xE24B4A
    assert reply.texts == NOT_ACCEPTED
    assert configs.configs[GUILD].settings.name_style == NAME_STYLE_DISPLAY_NAME


async def test_limits_modal_shows_the_stored_limits(bot: SettingsBot) -> None:
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))

    assert modal.title == "Change limits"
    assert [
        (field["custom_id"], field["label"], field["value"], field["placeholder"], field["max_length"])
        for field in modal.fields
    ] == [
        ("max_content", "Text length", "1000", "1 to 4000", 4),
        ("max_images", "Images", "4", "0 to 10", 2),
        ("max_embeds", "Embeds", "4", "0 to 10", 2),
    ]
    assert all(field["required"] for field in modal.fields)


async def test_limits_modal_speaks_the_callers_language(bot: SettingsBot) -> None:
    post = await bot.command("post", locale=hikari.Locale.DE)

    modal = Modal(await bot.click(post, "Textlänge", locale=hikari.Locale.DE))

    assert modal.title == "Grenzen ändern"
    assert [(field["label"], field["placeholder"]) for field in modal.fields] == [
        ("Textlänge", "1 bis 4000"),
        ("Bilder", "0 bis 10"),
        ("Embeds", "0 bis 10"),
    ]


@pytest.mark.parametrize(
    ("typed", "written"),
    [
        (("500", "4", "4"), limits(max_content=500)),
        ((" 4000 ", "0", "4"), limits(max_content=4000, max_images=0)),
        (("1", "10", "10"), limits(max_content=1, max_images=10, max_embeds=10)),
        (("1000", "4", "0"), limits(max_embeds=0)),
    ],
    ids=["text", "text-and-images", "all", "embeds"],
)
async def test_limits_modal_writes_only_the_changed_limits(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str], written: UpdateSettingsRequest
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))

    submitted = await bot.submit(modal, *typed)

    deferred = submitted.create_initial_response.await_args
    assert deferred is not None
    assert deferred.args[0] == hikari.ResponseType.DEFERRED_MESSAGE_UPDATE
    assert configs.updates == [written]
    screen = redrawn(submitted)
    assert screen.texts[0] == POST_HEADER
    assert [text.split("\n")[2] for text in screen.texts[9:]] == [value.strip() for value in typed]


async def test_limits_modal_without_changes_writes_nothing(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))

    submitted = await bot.submit(modal, "1000", "4", "04")

    assert configs.updates == []
    assert redrawn(submitted).texts[9:] == LIMITS


@pytest.mark.parametrize(
    ("typed", "text"),
    [
        (("0", "4", "4"), "'Text length' takes a number from 1 to 4000, not 0."),
        (("4001", "4", "4"), "'Text length' takes a number from 1 to 4000, not 4001."),
        (("1000", "11", "4"), "'Images' takes a number from 0 to 10, not 11."),
        (("1000", "4", "99"), "'Embeds' takes a number from 0 to 10, not 99."),
    ],
    ids=["text-zero", "text-above", "images-above", "embeds-above"],
)
async def test_limits_modal_refuses_numbers_out_of_range(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str], text: str
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))

    submitted = await bot.submit(modal, *typed)

    reply = refused(submitted)
    assert reply.accent == 0xE24B4A
    assert reply.texts == [f"### {ERROR_ICON} Number out of range", text, "-# Type a number in that range."]
    assert configs.updates == []


@pytest.mark.parametrize("typed", [("many", "4", "4"), ("1000", "-1", "4"), ("1000", "4", "2.5")])
async def test_limits_modal_refuses_what_is_not_a_number(
    bot: SettingsBot, hub: FakeHub, typed: tuple[str, str, str]
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))

    submitted = await bot.submit(modal, *typed)

    unreadable = next(value for value in typed if not value.isdecimal())
    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Not a number",
        f"I can't read {unreadable} as a number.",
        "-# Type a whole number, such as 3.",
    ]
    assert configs.updates == []


async def test_limits_modal_refusal_speaks_the_callers_language(bot: SettingsBot) -> None:
    post = await bot.command("post", locale=hikari.Locale.DE)
    modal = Modal(await bot.click(post, "Textlänge", locale=hikari.Locale.DE))

    submitted = await bot.submit(modal, "5000", "4", "4", locale=hikari.Locale.DE)

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Zahl außerhalb des Bereichs",
        "„Textlänge“ nimmt eine Zahl von 1 bis 4000, nicht 5000.",
        "-# Gib eine Zahl in diesem Bereich ein.",
    ]


async def test_limits_modal_explains_a_refusal_of_the_hub(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.refusal = "REASON_INVALID_SETTING"

    submitted = await bot.submit(modal, "500", "4", "4")

    assert refused(submitted).texts == NOT_ACCEPTED
    assert configs.configs[GUILD].settings.max_content == 1000


async def test_limits_modal_says_when_the_hub_is_out_of_reach(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.unavailable = True

    submitted = await bot.submit(modal, "500", "4", "4")

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Not reachable right now",
        "I can't reach my data at the moment. Try again in a minute.",
    ]


async def test_limits_modal_says_when_the_hub_is_gone_before_the_page_is_shown_again(
    bot: SettingsBot, hub: FakeHub
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.unreadable = True

    submitted = await bot.submit(modal, "1000", "4", "4")

    assert refused(submitted).texts == [
        f"### {ERROR_ICON} Not reachable right now",
        "I can't reach my data at the moment. Try again in a minute.",
    ]


async def test_the_limits_modal_is_a_new_one_when_the_limits_changed(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    before = Modal(await bot.click(await bot.command("post"), "Text length"))
    again = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.configs[GUILD].settings.max_images = 2

    changed = Modal(await bot.click(await bot.command("post"), "Text length"))

    assert before.custom_id == again.custom_id == "starboard-limits:1000:4:4"
    assert changed.custom_id == "starboard-limits:1000:2:4"
    assert changed.fields[1]["value"] == "2"


async def test_limits_modal_keeps_a_limit_someone_changed_since_it_opened(bot: SettingsBot, hub: FakeHub) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.configs[GUILD].settings.max_images = 2

    submitted = await bot.submit(modal, "500", "4", "4")

    assert configs.updates == [limits(max_content=500)]
    assert configs.configs[GUILD].settings.max_images == 2
    assert [text.split("\n")[2] for text in redrawn(submitted).texts[9:]] == ["500", "2", "4"]


async def test_limits_modal_writes_what_was_typed_over_a_limit_changed_since_it_opened(
    bot: SettingsBot, hub: FakeHub
) -> None:
    configs, _, _ = hub
    modal = Modal(await bot.click(await bot.command("post"), "Text length"))
    configs.configs[GUILD].settings.max_images = 2

    await bot.submit(modal, "1000", "6", "4")

    assert configs.updates == [limits(max_images=6)]
    assert configs.configs[GUILD].settings.max_images == 6


async def test_a_changed_look_shows_when_the_page_opens_again(bot: SettingsBot) -> None:
    post = await bot.command("post")
    await bot.click(post, JUMP_LINKS, "JUMP_LINK_BUTTON")
    await bot.click(bot.updated_screen(), "Back to overview")

    await bot.click(bot.updated_screen(), f"{POST_ICON} Post")

    assert picked(bot.updated_screen(), JUMP_LINKS) == ["Button"]

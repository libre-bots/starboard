from __future__ import annotations

import itertools
import re

import emoji
import hikari
from librebots.starboard.v1.starboard_pb2 import Emoji

__all__ = ["BOARD_PERMISSIONS", "missing_board_permissions", "parse_emojis"]

# What the bot needs in the board channel to post, react and upload, with the text that names each permission.
BOARD_PERMISSIONS = {
    hikari.Permissions.VIEW_CHANNEL: "starboard-permission-view-channel",
    hikari.Permissions.SEND_MESSAGES: "starboard-permission-send-messages",
    hikari.Permissions.READ_MESSAGE_HISTORY: "starboard-permission-read-message-history",
    hikari.Permissions.ADD_REACTIONS: "starboard-permission-add-reactions",
    hikari.Permissions.ATTACH_FILES: "starboard-permission-attach-files",
}

# A custom emoji, or a run of other characters up to the next space or custom emoji.
_EMOJI_PIECES = re.compile(r"<a?:\w+:(?P<custom_id>\d+)>|(?:(?!<a?:\w+:\d+>)\S)+")


async def missing_board_permissions(
    bot: hikari.GatewayBot, guild_id: hikari.Snowflake, channel_id: hikari.Snowflake
) -> list[hikari.Permissions]:
    me = bot.get_me()
    roles = bot.cache.get_roles_view_for_guild(guild_id)
    if me is None or guild_id not in roles:
        raise RuntimeError(f"the cache does not hold guild {guild_id} yet")
    channel = bot.cache.get_guild_channel(channel_id)
    if channel is None:
        # A channel the cache does not hold was deleted or is hidden from the bot, so it can post nothing there.
        return list(BOARD_PERMISSIONS)
    member = bot.cache.get_member(guild_id, me) or await bot.rest.fetch_member(guild_id, me)
    own_roles = [role_id for role_id in member.role_ids if role_id != guild_id]

    granted = roles[guild_id].permissions
    for role_id in own_roles:
        if role_id in roles:
            granted |= roles[role_id].permissions
    if hikari.Permissions.ADMINISTRATOR in granted:
        return []

    overwrites = channel.permission_overwrites
    if (everyone := overwrites.get(guild_id)) is not None:
        granted = (granted & ~everyone.deny) | everyone.allow
    allow = deny = hikari.Permissions.NONE
    for role_id in own_roles:
        if (overwrite := overwrites.get(role_id)) is not None:
            allow |= overwrite.allow
            deny |= overwrite.deny
    granted = (granted & ~deny) | allow
    if (own := overwrites.get(me.id)) is not None:
        granted = (granted & ~own.deny) | own.allow
    return [permission for permission in BOARD_PERMISSIONS if permission not in granted]


async def parse_emojis(text: str, guild_id: hikari.Snowflake, rest: hikari.api.RESTClient) -> list[Emoji] | str:
    """The emojis in `text` in order, or the first piece of it that is not an emoji the board can count."""
    emojis: list[Emoji] = []
    for piece in _EMOJI_PIECES.finditer(text):
        if piece["custom_id"] is not None:
            custom_id = int(piece["custom_id"])
            # Discord ids and Emoji.custom_id are unsigned 64-bit integers.
            if custom_id >= 2**64:
                return piece[0]
            try:
                await rest.fetch_emoji(guild_id, custom_id)
            except hikari.NotFoundError, hikari.BadRequestError:
                return piece[0]
            emojis.append(Emoji(custom_id=custom_id))
            continue
        for is_text, tokens in itertools.groupby(
            emoji.analyze(piece[0], non_emoji=True), key=lambda token: isinstance(token.value, str)
        ):
            if is_text:
                return "".join(token.chars for token in tokens)
            for token in tokens:
                # Keyboards add or drop U+FE0F; Discord names a reaction by the fully qualified form.
                bare = token.chars.replace("\ufe0f", "")
                unicode = next(
                    (
                        form
                        for form in (token.chars, bare, f"{bare}\ufe0f")
                        if emoji.EMOJI_DATA.get(form, {}).get("status") == emoji.STATUS["fully_qualified"]
                    ),
                    None,
                )
                if unicode is None:
                    return token.chars
                emojis.append(Emoji(unicode=unicode))
    return emojis

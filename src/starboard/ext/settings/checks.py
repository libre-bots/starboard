from __future__ import annotations

import hikari

__all__ = ["BOARD_PERMISSIONS", "missing_board_permissions"]

# What the bot needs in the board channel to post, react and upload, with the text that names each permission.
BOARD_PERMISSIONS = {
    hikari.Permissions.VIEW_CHANNEL: "starboard-permission-view-channel",
    hikari.Permissions.SEND_MESSAGES: "starboard-permission-send-messages",
    hikari.Permissions.READ_MESSAGE_HISTORY: "starboard-permission-read-message-history",
    hikari.Permissions.ADD_REACTIONS: "starboard-permission-add-reactions",
    hikari.Permissions.ATTACH_FILES: "starboard-permission-attach-files",
}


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

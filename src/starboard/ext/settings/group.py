from __future__ import annotations

import hikari
import lightbulb
from librebots.kit import LanguageSetting

__all__ = ["settings"]

settings = lightbulb.Group(
    "starboard-cmd-settings.name",
    "starboard-cmd-settings.description",
    localize=True,
    contexts=[hikari.ApplicationContextType.GUILD],
    default_member_permissions=hikari.Permissions.MANAGE_GUILD,
)
settings.register(LanguageSetting)

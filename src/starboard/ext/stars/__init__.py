"""Turns reactions into starboard posts.

A reaction with a board emoji, on a message or on its post, starts or joins the task of that message in
`MessageTasks`, which counts the message's stars, reports them to the hub and sends, edits or deletes the post as the
hub answers. Needs `hikari.GatewayBot`, `ConfigCache`, `EntryServiceStub` and `MessageTasks` in lightbulb's dependency
injection.
"""

from __future__ import annotations

import hikari
import lightbulb

from starboard.ext.stars.events import hand_reaction_to_its_message

__all__ = ["loader"]

loader = lightbulb.Loader()
loader.listener(hikari.GuildReactionAddEvent)(hand_reaction_to_its_message)
loader.listener(hikari.GuildReactionDeleteEvent)(hand_reaction_to_its_message)

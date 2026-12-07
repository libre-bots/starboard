"""Turns reactions into starboard posts and keeps the posts in step with their originals.

A reaction with a board emoji, on a message or on its post, reactions cleared, an edit, and a deleted original or
post start or join the task of that message in `MessageTasks`, which counts the message's stars, reports them or the
deletion to the hub and sends, edits or deletes the post as the hub answers. A deleted board channel switches the
board off, and once a minute the posts the hub lists for deletion are deleted. Needs `hikari.GatewayBot`,
`ConfigCache`, `ConfigServiceStub`, `EntryServiceStub` and `MessageTasks` in lightbulb's dependency injection.
"""

from __future__ import annotations

import hikari
import lightbulb

from starboard.ext.stars.board_channel import switch_off_a_deleted_board
from starboard.ext.stars.events import (
    hand_deletion_to_its_message,
    hand_edit_to_its_message,
    hand_reaction_to_its_message,
)
from starboard.ext.stars.listed_posts import delete_listed_posts

__all__ = ["loader"]

loader = lightbulb.Loader()
loader.listener(hikari.GuildReactionAddEvent)(hand_reaction_to_its_message)
loader.listener(hikari.GuildReactionDeleteEvent)(hand_reaction_to_its_message)
loader.listener(hikari.GuildReactionDeleteEmojiEvent)(hand_reaction_to_its_message)
loader.listener(hikari.GuildReactionDeleteAllEvent)(hand_reaction_to_its_message)
loader.listener(hikari.GuildMessageUpdateEvent)(hand_edit_to_its_message)
loader.listener(hikari.GuildMessageDeleteEvent)(hand_deletion_to_its_message)
loader.listener(hikari.GuildBulkMessageDeleteEvent)(hand_deletion_to_its_message)
loader.listener(hikari.GuildChannelDeleteEvent)(switch_off_a_deleted_board)
# The first round waits a minute, until the guilds of the shards are in the cache. With lightbulb's default of one
# failure, a single unexpected error would stop the deletions until the next restart.
loader.task(lightbulb.uniformtrigger(minutes=1), max_failures=-1)(delete_listed_posts)

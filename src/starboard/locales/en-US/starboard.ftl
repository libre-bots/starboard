bot-description = Puts the messages your members like most on a board of their own.

privacy-category-starboard-settings = { $count ->
    [one] the server's starboard settings
   *[other] { $count } sets of starboard settings
}
privacy-category-starboard-emojis = { $count ->
    [one] { $count } starboard emoji
   *[other] { $count } starboard emojis
}
privacy-category-starboard-tiers = { $count ->
    [one] { $count } display tier
   *[other] { $count } display tiers
}
privacy-category-starboard-entries = { $count ->
    [one] { $count } message on a starboard
   *[other] { $count } messages on a starboard
}
privacy-category-starboard-message-flags = { $count ->
    [one] { $count } moderator decision on a message
   *[other] { $count } moderator decisions on messages
}
privacy-category-starboard-post-deletions = { $count ->
    [one] { $count } starboard post the bot still has to delete
   *[other] { $count } starboard posts the bot still has to delete
}

starboard-cmd =
    .name = starboard
    .description = Set up the starboard of this server
starboard-cmd-setup =
    .name = setup
    .description = Choose the board channel, the emoji and how many reactions a message needs
starboard-cmd-setup-channel =
    .name = channel
    .description = The channel the starred messages are posted in
starboard-cmd-setup-emoji =
    .name = emoji
    .description = The emoji that counts, ⭐ if you leave it out
starboard-cmd-setup-required =
    .name = required
    .description = How many reactions a message needs, 3 if you leave it out
starboard-cmd-reset =
    .name = reset
    .description = Switch the starboard off and delete its settings

starboard-setup-done = A message is posted to { $channel } once it has { $required } { $emoji }.
    .title = Starboard set up
starboard-setup-emoji = I can't count { $emoji }. Choose a standard emoji or one of this server's own.
    .title = Not an emoji I can count
starboard-setup-permissions = In { $channel } I still need these permissions: { $permissions }.
    .title = Missing permissions

starboard-permission-view-channel = View Channel
starboard-permission-send-messages = Send Messages
starboard-permission-read-message-history = Read Message History
starboard-permission-add-reactions = Add Reactions
starboard-permission-attach-files = Attach Files

starboard-reset = This switches the starboard off and deletes its settings: the board channel, the emoji and how many reactions a message needs.
    .title = Reset the starboard?
    .warning = This can't be undone. Posts already on the board stay.
    .confirm = Reset the starboard
    .cancel = Cancel
    .modal = Reset the starboard
    .input = Type the server's name to confirm
    .mismatch = The name doesn't match this server's, so the starboard stays as it is.
starboard-reset-none = This server has no starboard to reset.
    .title = Nothing to reset
starboard-reset-not-reset =
    .title = Nothing reset
starboard-reset-done = The starboard is off and its settings are gone. Use { $setup } to set it up again.
    .title = Starboard reset
starboard-reset-unconfirmed = I couldn't reach my data to finish, so I don't know whether the starboard was reset. Check again with { $reset } in a minute.
    .title = Reset not confirmed
starboard-reset-kept = Nothing changed.
    .title = Starboard kept

starboard-error-emoji = I can't use this emoji for the board. Choose another one.
    .title = Emoji not accepted
starboard-error-threshold = The number of reactions must be between 1 and 1000.
    .title = Number not accepted

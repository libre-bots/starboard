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

starboard-reset = This switches the starboard off and deletes all its settings. Posts already on the board stay.
    .title = Reset the starboard?
    .confirm = Reset
    .cancel = Keep it
starboard-reset-done = The starboard is off and its settings are gone. Use { $setup } to set it up again.
    .title = Starboard reset
starboard-reset-kept = Nothing changed.
    .title = Starboard kept

starboard-error-emoji = I can't use this emoji for the board. Choose another one.
    .title = Emoji not accepted
starboard-error-threshold = The number of reactions must be between 1 and 1000.
    .title = Number not accepted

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

starboard-cmd-settings =
    .name = settings
    .description = Change how the starboard works on this server
starboard-cmd-overview =
    .name = overview
    .description = Open the settings panel with all settings at a glance
starboard-cmd-board =
    .name = board
    .description = Show or change the board channel and switch the board on or off
starboard-cmd-board-channel =
    .name = channel
    .description = The channel the starred messages are posted in
starboard-cmd-board-active =
    .name = active
    .description = Whether messages are posted to the board
starboard-cmd-counting =
    .name = counting
    .description = Show or change how many reactions a message needs and which ones count
starboard-cmd-counting-required =
    .name = required
    .description = How many reactions bring a message to the board
starboard-cmd-counting-remove-at =
    .name = remove-at
    .description = At how many reactions a post leaves the board again
starboard-cmd-counting-own-reactions =
    .name = own-reactions
    .description = Whether the author's own reactions count
starboard-cmd-counting-bot-messages =
    .name = bot-messages
    .description = Whether messages from bots can come to the board
starboard-cmd-emojis =
    .name = emojis
    .description = Show or change the emojis that count for or against a message
starboard-cmd-emojis-plus =
    .name = plus
    .description = Emojis that count for a message, one after the other
starboard-cmd-emojis-minus =
    .name = minus
    .description = Emojis that count against a message, one after the other, or - for none
starboard-cmd-reset =
    .name = reset
    .description = Switch the starboard off and delete its settings

starboard-permission-view-channel = View Channel
starboard-permission-send-messages = Send Messages
starboard-permission-read-message-history = Read Message History
starboard-permission-add-reactions = Add Reactions
starboard-permission-attach-files = Attach Files

starboard-board =
    .title = Board
    .channel = Channel: { $channel }
    .channel-none = Channel: none
    .active = Active: yes
    .inactive = Active: no
    .missing = I'm missing these permissions in { $channel }: { $permissions }
starboard-board-no-channel = The board needs a channel before it can switch on. Choose one with the channel option.
    .title = No board channel
    .panel = The board needs a channel before it can switch on. Choose one in the channel menu first.
starboard-board-permissions = In { $channel } I still need these permissions: { $permissions }.
    .title = Missing permissions

starboard-counting =
    .title = Counting
    .required = Reactions needed: { $count }
    .remove-at = Post removed at: { $count }
    .remove-at-default = Post removed at: { $count } (one below the reactions needed)
    .own-reactions = Own reactions count: yes
    .no-own-reactions = Own reactions count: no
    .bot-messages = Bot messages on the board: yes
    .no-bot-messages = Bot messages on the board: no
starboard-counting-remove-at = 'Post removed at' is { $remove_at }, but it must be below the reactions needed ({ $required }). Lower remove-at or raise the reactions needed.
    .title = Numbers don't fit
starboard-counting-not-a-number = I can't read { $value } as a number. Type a whole number, such as 3.
    .title = Not a number

starboard-emojis =
    .title = Emojis
    .plus = Plus: { $emojis }
    .minus = Minus: { $emojis }
    .none = none
    .count = { $count } of 10 emojis
starboard-emojis-not-an-emoji = I can't count { $piece }. Use standard emojis or this server's own.
    .title = Not an emoji I can count
starboard-emojis-plus-empty = At least one emoji has to count for a message, so plus needs one or more.
    .title = Plus can't be empty
starboard-emojis-twice = { $emoji } comes up twice. Give each emoji once, in plus or in minus.
    .title = Emoji given twice
starboard-emojis-too-many = That's { $count } emojis, but the board takes at most 10, plus and minus together. Choose fewer.
    .title = Too many emojis

starboard-language =
    .title = Language
    .current = Language: { $language }
    .use = I use it for messages everyone on the server can see.

starboard-overview =
    .title = Starboard settings
    .board-on = Board: { $channel }, on
    .board-off = Board: { $channel }, off
    .no-channel = no channel
    .counting = Counting: { $required } needed, removed at { $remove_at }
    .emojis = Emojis: plus { $plus }, minus { $minus }
    .choose = Choose a setting

starboard-panel =
    .back = Back to overview
    .channel = Choose the board channel
    .switch-on = Switch on
    .switch-off = Switch off
    .numbers = Change numbers
    .count-own = Count own reactions
    .ignore-own = Ignore own reactions
    .allow-bots = Allow bot messages
    .ignore-bots = Ignore bot messages
    .emojis = Change emojis
    .language = Choose a language

starboard-counting-modal =
    .title = Change numbers
    .required = Reactions needed
    .required-hint = 1 to 1000
    .remove-at = Post removed at
    .remove-at-hint = Empty: one below the reactions needed
starboard-emojis-modal =
    .title = Change emojis
    .plus = Plus (count for a message)
    .plus-hint = For example ⭐ 👍
    .minus = Minus (count against a message)
    .minus-hint = Empty or - for none

starboard-reset = This switches the starboard off and deletes its settings: the board channel, the emojis and how many reactions a message needs.
    .title = Reset the starboard?
    .warning = This can't be undone. Posts already on the board stay.
    .confirm = Reset the starboard
    .cancel = Cancel
    .modal = Reset the starboard
    .input = Type the server's name to confirm
    .mismatch = The name doesn't match this server's, so the starboard stays as it is.
starboard-reset-not-reset =
    .title = Nothing reset
starboard-reset-done = The starboard is off and its settings are gone. Use { $board } to set it up again.
    .title = Starboard reset
starboard-reset-unconfirmed = I couldn't reach my data to finish, so I don't know whether the starboard was reset. Check again with { $reset } in a minute.
    .title = Reset not confirmed
starboard-reset-kept = Nothing changed.
    .title = Starboard kept

starboard-error-emoji = I can't use this emoji for the board. Choose another one.
    .title = Emoji not accepted
starboard-error-threshold = The number of reactions must be between 1 and 1000.
    .title = Number not accepted
starboard-error-setting = The starboard doesn't take one of these values. Change it and try again.
    .title = Setting not accepted
starboard-error-limit = That's more than the starboard can hold: at most 10 emojis in all. Choose fewer.
    .title = Too many

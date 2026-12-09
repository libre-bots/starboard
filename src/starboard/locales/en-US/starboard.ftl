bot-description = Puts the messages your members like most on a board of their own.

bot-presence-posts = { $posts ->
    [one] { $posts } starred message ⭐
   *[other] { $posts } starred messages ⭐
}
bot-presence-stars-align = the stars align 🌟
bot-presence-stars = with { $stars ->
    [one] { $stars } star ✨
   *[other] { $stars } stars ✨
}
bot-presence-hall-of-fame = the hall of fame 💫
bot-presence-boards = over { $boards ->
    [one] { $boards } starboard ⭐
   *[other] { $boards } starboards ⭐
}
bot-presence-shooting-stars = for shooting stars 🌟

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
starboard-cmd-behaviour =
    .name = behaviour
    .description = Show or change how posts follow their messages and which reactions I add to them
starboard-cmd-post =
    .name = post
    .description = Show or change how posts look: copy or forward, the author's name, the link, previews and limits
starboard-cmd-tiers =
    .name = tiers
    .description = Show or change the tiers that give posts their own emoji and colour by their count
starboard-cmd-reset =
    .name = reset
    .description = Switch the starboard off and delete its settings

starboard-permission-view-channel = View Channel
starboard-permission-send-messages = Send Messages
starboard-permission-read-message-history = Read Message History
starboard-permission-add-reactions = Add Reactions
starboard-permission-attach-files = Attach Files

starboard-state =
    .on = On
    .off = Off

starboard-board =
    .title = Board
    .subtitle = Where starred messages are posted, and whether the board is on.
    .channel = Channel
    .no-channel = No channel yet
    .choose = Choose one in the menu below.
    .status = Status
    .missing = I'm missing permissions in { $channel }
starboard-board-no-channel = The board needs a channel before it can switch on.
    .title = No board channel
    .hint = Choose one with the channel option.
    .panel-hint = Choose one in the channel menu first.
starboard-board-permissions = In { $channel } I still need these permissions: { $permissions }.
    .title = Missing permissions
    .hint = Give them to me in the channel's settings, or choose another channel.

starboard-counting =
    .title = Counting
    .subtitle = How many reactions bring a message to the board, and which ones count.
    .required = Reactions needed
    .remove-at = Post removed at
    .remove-at-default = One below the reactions needed, as long as you set nothing else.
    .own-reactions = Count own reactions
    .bot-messages = Allow bot messages
starboard-counting-remove-at = 'Post removed at' is { $remove_at }, but it has to be below the reactions needed ({ $required }).
    .title = Numbers don't fit
    .hint = Lower it, or raise the reactions needed.
starboard-counting-not-a-number = I can't read { $value } as a number.
    .title = Not a number
    .hint = Type a whole number, such as 3.

starboard-emojis =
    .title = Emojis
    .subtitle = The reactions that count for or against a message.
    .plus = Plus
    .plus-hint = Count for a message
    .minus = Minus
    .minus-hint = Count against a message
    .none = none
    .count = { $count } of 10 emojis, plus and minus together
    .deleted = { $id } (deleted)
starboard-emojis-not-an-emoji = I can't count { $piece }.
    .title = Not an emoji I can count
    .hint = Use standard emojis or this server's own.
starboard-emojis-plus-empty = At least one emoji has to count for a message.
    .title = Plus can't be empty
    .hint = Give plus one emoji or more.
starboard-emojis-twice = { $emoji } comes up twice.
    .title = Emoji given twice
    .hint = Give each emoji once, in plus or in minus.
starboard-emojis-too-many = That's { $count } emojis, but the board takes at most 10, plus and minus together.
    .title = Too many emojis
    .hint = Choose fewer.

starboard-behaviour =
    .title = Behaviour
    .subtitle = How posts follow their messages, and how I react to them.
starboard-sync-edits = Follow edits
    .hint = When someone edits a starred message, I update its copied post.
starboard-sync-deletes = Follow deletions
    .hint = When someone deletes a starred message, I delete its post too.
starboard-on-post-deleted = When a post is deleted
    .hint = What happens when someone deletes a post on the board by hand.
    .nothing = Nothing
    .nothing-hint = When someone deletes a post, the next reaction can post the message again.
    .repost = Post again
    .repost-hint = When someone deletes a post, I post the message again right away.
    .freeze = Freeze
    .freeze-hint = When someone deletes a post, the message stops counting and stays off the board.
    .trash = Trash
    .trash-hint = When someone deletes a post, the message stops counting and is marked as removed by a moderator.
starboard-react-on-post = My reactions on posts
    .hint = Which emojis I react with on a post when I post a message.
    .none = None
    .none-hint = When I post a message, I add no reactions to the post.
    .upvote = Plus
    .upvote-hint = When I post a message, I react to the post with the first plus emoji.
    .upvote-downvote = Plus and minus
    .upvote-downvote-hint = When I post a message, I react to the post with the first plus and the first minus emoji.

starboard-post-style = Post style
    .hint = How I post a message on the board: as a copy I build, or as a Discord forward.
    .copy = Copy
    .copy-hint = I build the post from the message: the author, the text, previews and images.
    .forward = Forward
    .forward-hint = A Discord forward of the message as it is now, with my count message above it.
starboard-name-style = Author's name
    .hint = Which of the author's names the post shows.
    .nickname = Nickname
    .nickname-hint = Posts show the author's nickname on this server, or their display name if they have none.
    .display-name = Display name
    .display-name-hint = Posts show the name the author has on every server.
    .username = Username
    .username-hint = Posts show the author's unique username.
starboard-mention-author = Mention the author
    .hint = The post mentions the author without a ping instead of naming them.
starboard-show-avatar = Avatar
    .hint = The post shows the author's avatar beside their name.
starboard-show-reply = Replied-to message
    .hint = The post of a reply shows a snippet of the message it answers.
starboard-jump-link = Link to the message
    .hint = How the post links to the message it copies.
    .button = Button
    .button-hint = A 'Jump to message' button at the bottom of the post.
    .link = Link
    .link-hint = A 'Jump to message' link beside the count.
    .mention = Message link
    .mention-hint = The message's link beside the count, which Discord shows with the channel's name.
starboard-links-as-text = Links as text
    .hint = The post leaves out link previews and keeps the links in its text.
starboard-reupload-attachments = Upload attachments again
    .hint = The post copies files within the upload limit; larger ones stay links.
starboard-post-limits =
    .content = Text length
    .content-hint = Longer text is cut at this many characters.
    .images = Images
    .images-hint = A post shows at most this many images, videos and stickers.
    .embeds = Embeds
    .embeds-hint = A post shows at most this many link previews and embeds.
starboard-post-limits-range = '{ $limit }' takes a number from { $lowest } to { $highest }, not { $value }.
    .title = Number out of range
    .hint = Type a number in that range.

starboard-tiers =
    .title = Tiers
    .subtitle = How posts change their emoji and colour as their count grows.
    .from = { $count ->
        [one] From { $count } reaction
       *[other] From { $count } reactions
    }
    .board-emoji = board emoji
    .bot-color = bot colour
    .inherited = from { $count }
    .none = No tiers yet. A tier sets the emoji, colour or both of posts from a count.
starboard-tier-not-an-emoji = I can't show { $piece } as an emoji.
    .title = Not an emoji I can show
    .hint = Use a standard emoji or one of this server's own.
starboard-tier-emojis = That's { $count } emojis, but a tier shows one.
    .title = One emoji per tier
    .hint = Keep the one posts should show.
starboard-tier-color = I can't read { $value } as a colour.
    .title = Not a colour
    .hint = Type it as #RRGGBB, such as #EF9F27.
starboard-tier-empty = A tier needs an emoji, a colour or both.
    .title = Nothing to show
    .hint = Fill in at least one of them.
starboard-tier-twice = Another tier already starts at { $threshold }.
    .title = Tier already there
    .hint = Edit that tier, or choose another number.
starboard-tier-limit = The board already has 10 tiers, the most it takes.
    .title = Too many tiers
    .hint = Remove a tier first by emptying its number.

starboard-language =
    .title = Language
    .subtitle = The language I use for messages everyone on the server can see.
    .current = Server language
    .flag = 🇺🇸
    .panel = This panel stays in your own Discord language.

starboard-overview =
    .title = Starboard settings
    .subtitle = How the starboard works on this server. Open an area to change it.
    .open = Open

starboard-panel =
    .back = Back to overview
    .channel = Choose the board channel
    .numbers = Change numbers
    .emojis = Change emojis
    .language = Choose a language
    .on-post-deleted = Choose what happens to deleted posts
    .react-on-post = Choose my reactions on posts
    .post-style = Choose how messages are posted
    .name-style = Choose the name posts show
    .jump-link = Choose how posts link to the message
    .limits = Change limits
    .add-tier = Add tier
    .edit-tier = Edit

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
starboard-post-modal =
    .title = Change limits
    .range = { $lowest } to { $highest }
starboard-tier-modal =
    .add-title = Add tier
    .edit-title = Edit tier
    .threshold = From how many reactions
    .remove-label = From how many reactions (empty: remove)
    .emoji = Emoji
    .emoji-hint = Empty: a lower tier's emoji, else the board emoji
    .color = Colour
    .color-hint = #RRGGBB, such as #EF9F27; empty: a lower tier's, else the bot colour

starboard-reset = This switches the starboard off and deletes its settings: the board channel, the emojis and how many reactions a message needs.
    .title = Reset the starboard?
    .warning = This can't be undone. Posts already on the board stay.
    .confirm = Reset the starboard
    .cancel = Cancel
    .modal = Reset the starboard
    .input = Type the server's name to confirm
starboard-reset-not-reset = The name doesn't match this server's, so the starboard stays as it is.
    .title = Nothing reset
    .hint = Type the server's name as Discord shows it.
starboard-reset-done = The starboard is off and its settings are gone.
    .title = Starboard reset
    .hint = Set it up again with { $board }.
starboard-reset-unconfirmed = I couldn't reach my data to finish, so I don't know whether the starboard was reset.
    .title = Reset not confirmed
    .hint = Check again with { $reset } in a minute.
starboard-reset-kept = Nothing changed.
    .title = Starboard kept

starboard-error-emoji = I can't use this emoji for the board.
    .title = Emoji not accepted
    .hint = Choose another one.
starboard-error-threshold = The board can't use that number of reactions.
    .title = Number not accepted
    .hint = Choose a number from 1 to 1000.
starboard-error-setting = The starboard doesn't take one of these values.
    .title = Setting not accepted
    .hint = Change it and try again.
starboard-error-limit = That's more than the starboard can hold: at most 10 emojis in all.
    .title = Too many
    .hint = Choose fewer.

starboard-post =
    .title = Post
    .subtitle = How posts look: copy or forward, name, link and limits.
    .jump = Jump to message
    .avatar = { $author }'s avatar
    .reply = Replying to { $author }
    .forwarded = Forwarded
    .from = From { $author }

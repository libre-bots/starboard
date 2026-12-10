# Changelog

<!-- towncrier release notes start -->

## 0.1.0 (2026-12-10)

### Features

- Add the bot, which keeps its data in the hub and offers `/info` and `/privacy`:
  - `python -m starboard` runs the bot
  - `python -m starboard.setup` registers the slash commands and sets the avatar and banner unless `APPLY_PROFILE` is `false`
  - `python -m starboard version` prints the version ([#1](https://github.com/libre-bots/starboard/pull/1))
- Add `/settings` for members who may manage the server:
  - `/settings board` sets the board channel and switches the board on or off, naming the permissions the bot lacks there
  - `/settings counting` sets how many reactions bring a message to the board and take it off again, and whether own reactions and bot messages count
  - `/settings emojis` sets up to 10 emojis that count for (`plus`) or against (`minus`) a message
  - `/settings language` sets the language the bot writes in
  - `/settings reset` switches the starboard off and deletes its settings ([#2](https://github.com/libre-bots/starboard/pull/2))
- Add the settings panel, which only the member who opens it sees:
  - `/settings overview` opens it on an overview of every area, and `/settings board`, `counting` and `emojis` on their own page
  - Its menus and buttons change the settings at once
  - `python -m starboard.setup` uploads the bot's emojis as the application's emojis and removes any others ([#3](https://github.com/libre-bots/starboard/pull/3))
- Post a message on the board once enough members react to it with one of the board's emojis:
  - The post shows the emoji, the count and a link above a copy of the message, which never pings anyone
  - Reactions on the post count too, each member once per emoji; bots never count
  - The post follows the count and leaves the board when it falls to the set number
  - The bot needs the privileged `Message Content Intent`, switched on in the Discord developer portal ([#4](https://github.com/libre-bots/starboard/pull/4))
- Add the bot's own status lines, with how many messages are on starboards, their stars and the servers with a starboard switched on ([#5](https://github.com/libre-bots/starboard/pull/5))
- Follow edits and deletions of starred messages:
  - Rebuild a copied post when its message is edited and delete a post with its message, as the server chose
  - Leave a post deleted by hand off the board, post it again or freeze its message, as the server chose
  - Switch the board off and clear its channel when the channel is deleted
  - Delete the posts the hub lists for deletion once a minute, such as those of a member whose data was deleted
  - Count regional indicator letters as board emojis ([#7](https://github.com/libre-bots/starboard/pull/7))
- Choose under `/settings behaviour` whether posts follow edits and deletions, what happens to a post deleted by hand and whether the bot reacts on its new posts ([#8](https://github.com/libre-bots/starboard/pull/8))
- Add the post page to the settings panel, under `/settings post`:
  - Name the author by nickname, display name or username, or mention them without a ping
  - Show or hide the avatar and the replied-to message
  - Link to the message with a button, a link beside the count or the message link itself
  - Leave out link previews and keep links as text
  - Limit the text, the images and the embeds a post shows ([#9](https://github.com/libre-bots/starboard/pull/9))
- Add Discord forwards as a post style under `/settings post`, with a one-line count message above each forward that follows the count ([#10](https://github.com/libre-bots/starboard/pull/10))
- Upload a copy's attachments again, switched on under `/settings post`, so the post keeps its own files; files beyond the upload limits stay links ([#11](https://github.com/libre-bots/starboard/pull/11))
- Add tiers that change a post's emoji and accent colour by its star count, under `/settings tiers` ([#12](https://github.com/libre-bots/starboard/pull/12))

No dependency updates.

---

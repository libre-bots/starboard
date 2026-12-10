# LibreStarboard

The starboard bot of Libre Bots. It is built with hikari, lightbulb and risa on top of
[kit](https://github.com/libre-bots/kit), and keeps its data in the [hub](https://github.com/libre-bots/hub).

The bot puts a message on the server's board once enough people react to it with one of the board's emojis. Its post
starts with a line of the emoji, the count and a link to the original, followed by a copy of the message: the author,
the message it replies to, the text, link previews in short, its images, GIFs and videos, and the time. Mentions in it
never ping anyone. Reactions on the post count as well, each person once per emoji; bots never count, and the author
only when own reactions count. The post follows the count, and leaves the board when the count falls to the number set
for that. Each message's reactions are read about a second after the first new one, so a burst of reactions costs one
count; the bot then reports the counts to the hub, which decides whether to post, update, move or delete the post.
A board can post Discord forwards instead of copies: the forward shows the message as it was when posted and never
changes, and a one-line count message above it shows the count, the author and the link and follows the count; messages
Discord does not forward, such as polls, still go out as copies, and posts keep their style when the setting changes.

Posts keep up with their originals: an edit rebuilds the post while the server syncs edits, deleting the original
deletes its post while it syncs deletions, and a post deleted by hand is left off the board, posted again or frozen,
as the server chose. Deleting the board channel switches the board off and clears its channel until a new one is chosen. Once a minute the
bot deletes the posts the hub still lists for deletion, such as those of a person who had their data deleted.

Members who may manage a server change the starboard with `/settings`:

- `/settings overview`: the settings panel, opened on its overview of every area
- `/settings board`: the board channel, and whether the board is on
- `/settings counting`: how many reactions bring a message to the board and take it off again, whether the
  author's own reactions count, and whether messages from bots can come to the board
- `/settings emojis`: the emojis that count for (`plus`) and against (`minus`) a message, at most 10 together;
  single letters such as 🇦 count too
- `/settings behaviour`: whether posts follow edits and deletions of their messages, what happens when someone
  deletes a post by hand (nothing, post it again, freeze the message or mark it as removed by a moderator), and
  whether the bot reacts on its new posts with the first plus emoji, the first plus and minus emojis, or not at all
- `/settings post`: how posts look: whether they are copies or Discord forwards, whether they name the author by nickname, display name or username or mention
  them without a ping, whether they show the avatar and the replied-to message, whether they link to the message with
  a button, a link beside the count or the message link itself, whether link previews are left out and links stay as
  text, whether a copy uploads the message's attachments again so they outlast it (files within Discord's upload limit
  are copied, larger ones stay links), and how much text, how many images and how many embeds a post shows
- `/settings tiers`: up to 10 display tiers, each from a number of reactions, that give posts their own emoji, accent
  colour or both: a post shows the emoji and the colour of the highest tier at or below its count that sets them, and
  otherwise the first plus emoji and the bot's colour; a forward's count message follows the emoji
- `/settings language`: the language the bot writes in on the server, also in its posts
- `/settings reset`: switches the starboard off and deletes its settings

`overview`, `board`, `counting`, `emojis`, `behaviour`, `post` and `tiers` open the settings panel, visible only to the
one who used the command: an overview, and a page per area with menus and buttons that change its values at once. With
options, `board`, `counting` and `emojis` change what the options name first and open the panel on their page. Without
options, `language` shows the current language. The bot also offers `/info` and `/privacy`.

The bot's status changes every minute. After kit's server count and version it shows how many messages are on
starboards, how many stars they have together and how many servers have a starboard switched on, each from the hub and
left out while it is 0, between lines such as "Watching the stars align 🌟" and "Competing in the hall of fame 💫".

The bot connects with the intents for servers, server emojis, server messages, reactions in servers and message
content. Message
content is privileged: switch on "Message Content Intent" for the bot in the Discord developer portal, or Discord
refuses the bot's connection. In the board channel the bot needs View Channel, Send Messages, Read Message History,
Add Reactions and Attach Files; `/settings board` names the ones it misses. Where people star messages it needs View
Channel and Read Message History.

## Running it

The bot and its set-up step read the same environment variables:

| Variable | Meaning |
|---|---|
| `DISCORD_TOKEN` or `DISCORD_TOKEN_FILE` | The bot's token, or a file that holds it |
| `HUB_ADDRESS` | Where the hub listens, for example `hub:50051` |
| `HUB_TOKEN` or `HUB_TOKEN_FILE` | The bot's token for the hub, named `starboard` in the hub's `HUB_BOT_TOKENS` |
| `HUB_TLS` | `true` when the hub is reached over TLS; `HUB_CA_FILE` names a CA certificate for it |
| `OPERATOR_NAME`, `OPERATOR_CONTACT` | Who runs this instance, shown in `/info` and `/privacy` |
| `PRIVACY_POLICY_URL`, `SUPPORT_URL` | Links shown in `/info` and `/privacy`; the support link is optional |
| `SHARD_IDS`, `SHARD_COUNT` | The shards this process runs; both unset means all of them |
| `REST_URL` | Another base URL for Discord's REST API, such as a proxy, optional. It receives the bot's token, so use `https` unless it is inside your own network |
| `LOG_LEVEL` | `DEBUG`, `INFO` (the default), `WARNING`, `ERROR`, `CRITICAL` or `TRACE_HIKARI` |
| `APPLY_PROFILE` | `false` keeps the bot's avatar and banner as they are; the default is `true` |

- `python -m starboard` runs the bot. It does not register commands, upload emojis or change the bot's profile; it
  reads the application's emojis once when it starts.
- `python -m starboard.setup` registers the slash commands, uploads the bot's emojis from `src/starboard/assets/emojis`
  as the application's emojis (removing any others the application has), sets the bot's avatar and banner, and exits.
  `APPLY_PROFILE` only decides about the avatar and banner. Run it once per rollout, before the bot starts, since the
  bot reads its emojis when it starts.
- `python -m starboard version` prints the version.

## Development

You need [mise](https://mise.jdx.dev) and Docker.

```sh
mise install
```

- `make lint`: ruff, pyright and actionlint
- `make test`: the tests
- `make e2e`: starts the released hub with Postgres from `compose.e2e.yaml` (project `starboard-e2e`, port 55051),
  runs the tests in `e2e/` that drive the bot's hub calls against it, and removes it again
- `make assets`: downloads the bot's avatar, banner and emojis from the `.github` repository into
  `src/starboard/assets/`, which `python -m starboard.setup` needs outside Docker. The image downloads them when it is
  built, at the commit named by `BRAND_COMMIT` in the `Dockerfile`.

To try the bot, put the token of a test bot into `secrets/discord_token` (the folder is not part of the repository)
and start Postgres, the hub, the set-up step and the bot. `compose.yaml` turns `APPLY_PROFILE` off, so the test bot
keeps its own avatar and banner.

```sh
docker compose up --build
```

## Releases

Every pull request except Renovate's and the release pull requests adds a changelog fragment to `changes/`, as the
[contributing guide](https://github.com/libre-bots/.github/blob/main/CONTRIBUTING.md#changelog-fragments) describes;
CI fails without one. A maintainer runs `release` in the Actions tab on `main` and chooses `patch`, `minor` or
`major`, optionally as a release candidate. The run opens a release pull request that turns the fragments into a
section of `CHANGELOG.md`. Merging it publishes the image `ghcr.io/libre-bots/starboard` and the GitHub release, and
announces the release on Discord unless it is a release candidate.

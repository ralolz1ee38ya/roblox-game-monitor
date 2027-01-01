# Roblox game monitor

This public repository checks Roblox place IDs `91874108909712` and
`82339662511706` and edits a single Discord bot message with the latest
player count, server capacity, visit count, and check status.

## Setup

1. Create a Discord application and bot in the Discord Developer Portal, then
   invite the bot to your server with permission to send messages and embed links
   in the monitor channel. No Gateway intents are needed; the workflow uses the
   Discord HTTP API.
2. In **Settings → Secrets and variables → Actions**, add the repository secret
   `DISCORD_BOT_TOKEN` with the bot token. Never commit or share the token.
3. The workflow posts to channel ID `1588608984884187299`; change
   `DISCORD_CHANNEL_ID` in `.github/workflows/roblox-monitor.yml` to use another
   channel.
4. In **Actions**, enable the **Roblox game monitor** workflow. You can also
   start a check manually with **Run workflow**.

The workflow updates one message in place to avoid posting a new message on
every check. It saves that message's ID in a GitHub Actions cache. If that cache
is missing or expires, the workflow creates a replacement message. If migrating
from a webhook, the bot cannot edit the webhook's old message, so it creates a
new bot-authored message on its first run.

## Timing limitations

GitHub Actions scheduled workflows have a minimum five-minute interval and can
start later than scheduled. They cannot provide a persistent 24/7 process or a
two-second polling interval. The workflow polls every five minutes when GitHub
Actions runs it; for near-real-time two-second polling, use an always-on host
instead.

## Local checks

Run the unit tests with:

```sh
python -m unittest discover -s tests
```

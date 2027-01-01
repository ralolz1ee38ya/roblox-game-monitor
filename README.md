# Roblox game monitor

This public repository checks Roblox place IDs `91874108909712` and
`82339662511706` and edits a single Discord webhook message with the latest
player count, server capacity, visit count, and check status.

## Setup

1. In **Settings → Secrets and variables → Actions**, add the repository secret
   `DISCORD_WEBHOOK_URL`. Its value must be the complete Discord incoming-webhook
   URL, not just the webhook token.
2. The workflow already records channel ID `1588608984884187299` in the status
   embed. A Discord webhook posts to the channel it was created for; the channel
   ID is informational and does not redirect the webhook.
3. In **Actions**, enable the **Roblox game monitor** workflow. You can also
   start a check manually with **Run workflow**.

The workflow updates one message in place to avoid posting a new message on
every check. It saves that message's ID in a GitHub Actions cache. If that cache
is missing or expires, the workflow creates a replacement message.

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

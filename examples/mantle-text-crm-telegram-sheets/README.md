# Larkspur CRM: a Telegram agent that keeps a Google Sheet

<!-- codespaces:start -->
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/RasaHQ/rasa-community-resources?ref=main&devcontainer_path=.devcontainer/examples-mantle-text-crm-telegram-sheets/devcontainer.json)

- **You need:** the free Rasa Developer Edition license and the keys it names: required `RASA_LICENSE`, `OPENAI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `CRM_SPREADSHEET_ID`, saved once as personal Codespaces secrets ([how](../../README.md#run-any-resource-in-a-github-codespace)). Use this button rather than the Codespaces picker, so you get this resource's setup.
- **Before the first command:** Share your blank spreadsheet with the service account's `client_email` address, as Editor.
- **First command:** `make sheet-init`. The terminal opens in this folder, and the creation log ends with `READY`.
- **You should see:** `ready` beside each of the four tabs. Then follow [Run in a Codespace](#run-in-a-codespace).
<!-- codespaces:end -->

```
Author:        Rasa Community maintainers
Assessed on:   2026-12-07
Assessed by:   Rasa Community maintainers (offline checks only)
Verified with: rasa-pro 3.22.3, Python 3.12, uv
Audience:      Developers connecting a Rasa Mantle agent to a chat app and a spreadsheet
Time:          45 minutes, mostly creating the bot and the Google key
You learn:     How a Mantle agent keeps a CRM in Google Sheets from Telegram, asking before each write.
Catalog name:  Telegram CRM agent with Google Sheets
Industry:      General
```

> **Not yet run live.** The offline tests pass and Mantle accepts the project.
> Nobody has run it against a model, Telegram or Google yet, so there are no
> screenshots. Treat the setup steps as untested until this note is gone.

Message a Telegram bot to keep a small CRM for Larkspur Supplies, a fictional
wholesaler:

- "Add Ada Okafor from Fernhill Foods."
- "What do we know about Fernhill?"
- "Move the pilot deal to proposal."
- "Remind me on Friday to send Ada the quote."

The agent shows you each change and saves it only after you say yes.

## What you need

- Python 3.12 and [uv](https://docs.astral.sh/uv/).
- [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/),
  so Telegram can reach your machine. If you have another HTTPS address that
  forwards to port 5005, set `PUBLIC_URL` to it instead.
- A Rasa licence and an OpenAI API key. Model calls are billed.
- A Telegram bot: message `@BotFather`, send `/newbot`, and copy the token.
- A Google service account key: in Google Cloud, enable the Sheets API, create
  a service account and download a JSON key.
- An empty Google spreadsheet.

## Set up

Copy each value, then run its line. `make secret` reads the value from your
clipboard, so it never appears in your shell history. On Linux, replace
`pbpaste` with `xclip -o -selection clipboard`.

```sh
make install
pbpaste | make secret NAME=RASA_LICENSE
pbpaste | make secret NAME=OPENAI_API_KEY
pbpaste | make secret NAME=TELEGRAM_BOT_TOKEN
```

Load the Google key from the file you downloaded (change the path). The command
prints an email address. Share your spreadsheet with it as Editor.

```sh
make secret NAME=GOOGLE_SERVICE_ACCOUNT_JSON < ~/Downloads/service-account.json
```

Copy the spreadsheet's address from your browser, then create its tabs:

```sh
pbpaste | make secret NAME=CRM_SPREADSHEET_ID
make sheet-init
```

Allow your chat. The command prints a short code: send it to your bot in
Telegram, press Enter, then confirm your name.

```sh
make telegram-setup
```

## Run

```sh
make build
make run
```

Wait for `Ready`, then message the bot.

Send due follow-ups with:

```sh
make remind
```

Run that on a schedule, for example once each morning from cron. Dates are UTC.

## Run in a Codespace

Your Codespaces secrets replace the `make secret` lines. Save
`CRM_SPREADSHEET_ID` as the identifier alone: the part of the spreadsheet's
address between `/d/` and the next `/`.

After `make sheet-init`, run these. `make telegram-setup` prints a code to send
to your bot.

```sh
make telegram-setup
make build
PUBLIC_URL="https://$CODESPACE_NAME-5005.$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN" make run
```

When `make run` is waiting or prints `Ready`, open the **Ports** tab and set
port 5005 to **Public**, so Telegram can reach it. Anyone with that address can
reach the server, so stop it and set the port back to **Private** when you finish.

## Who can see the data

Only the chats listed in `TELEGRAM_ALLOWED_CHAT_IDS` can use the bot. Messages
from anyone else are dropped before they reach the model, so they get no reply
and cost you nothing in model calls. The CRM tools check the list again. Group
chats are never allowed, because every member would see the data.

Telegram is the only channel enabled in `integrations.yml`. Keep it that way
while the tunnel is open: Rasa's REST and web chat channels let a caller pick
any sender id, including yours.

While the agent runs, anyone who has its public address can reach it. Messages
are accepted at `/webhooks/telegram/webhook` only with your webhook secret. The
Telegram health and `set_webhook` routes need no secret; calling `set_webhook`
registers your configured address with Telegram again. Rasa's HTTP API is not
enabled. Stop the agent when you are not using it.

Anyone with access to the spreadsheet can read it, and what you type in the
chat goes to Telegram and the model provider. Use made-up data while you try it.

Secrets live in `.env`, which git ignores. Variables already set in your
environment take priority, so a secret manager can supply them instead.

## When something goes wrong

- **A save fails.** The agent says it is not confirmed. Check the sheet before
  asking again.
- **A reminder is `uncertain`.** The send may or may not have arrived. It is
  never repeated automatically. Check the chat, then set the row's status to
  `sent` or `open`.
- **Someone edited the row first.** The agent writes nothing and asks you to
  prepare the change again.
- **`make remind` reports `row_changed`.** The row was edited while the reminder
  was being handled, so the worker left your edit alone. Check whether the
  message arrived, then set the row's status.

The agent and `make remind` take turns writing when they run on one machine with
the same state folder. That is `.state/` in this project, or `CRM_STATE_DIR` if
you set it. The folder holds lock files and the tunnel log. The agent creates it
so that only your user can open it. A folder that already exists, including one
from an earlier run or one named in `CRM_STATE_DIR`, keeps its permissions, so
check them yourself. Google Sheets has no conditional write,
so an edit you make by hand in the same moment as a save can still be overwritten.

Pending confirmations live in the running process. Restarting the agent drops
them, and nothing is written. Run one copy of the agent per spreadsheet.

## Check your changes

```sh
make verify
```

The tests use a fake sheet and a fake send, and need no credentials.

## How it connects

| Part | What does the work |
|---|---|
| Telegram messages and replies | Rasa's `telegram` channel with a webhook secret, wrapped by `lib/telegram_channel.py` |
| Reminders | `TelegramClient` from [`zeo-integrations`](https://pypi.org/project/zeo-integrations/) |
| Google Sheets | `GoogleSheetsService` from `zeo-integrations` |
| CRM rules | `lib/crm.py`, plain Python |
| Conversation | `skills/` and `tools/` |

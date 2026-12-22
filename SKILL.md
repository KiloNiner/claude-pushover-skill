---
name: pushover
description: Send a push notification to the user's phone via Pushover. Use when the user asks to be pinged, notified, messaged or updated by Pushover, push or phone, e.g. "ping me when it's done", "send me updates on Pushover", "let me know on my phone if it fails", "push me a summary". Not for messaging other people.
---

# Pushover

Sends one-way notifications to the user. Replies cannot be received: never send a
question and wait for the answer to come back through Pushover.

## Send

Pass the message on stdin with a quoted heredoc so the shell expands nothing:

```bash
~/.claude/skills/pushover/scripts/pushover.py send --title "Backup: done" <<'MSG'
All 14 containers backed up in 22 min. No errors.
MSG
```

Options: `--priority -2|-1|0|1` (default 0), `--url URL`, `--url-title TEXT`,
`--sound NAME`, `--device NAME`, `--dry-run` (print, don't send).
Limits: message 1024 characters, title 250. Too long is an error; shorten and resend.

## When to send

- "Ping me when X is done": one message when X finishes, **whether it succeeded or failed**.
- "Keep me updated": one at each real milestone, on a blocker needing the user, and at
  the end. Not for every step.
- A request covers the task it was made for, not later tasks.
- For long commands, use a background run so its completion wakes you, then send.
- If blocked on a decision, say what is needed and that the answer goes in the session.

## What to write

- Title: task and outcome ("Tests: 3 failed"). Body: result first, then what the user
  must do, if anything. Plain text, readable on a lock screen.
- Report only what is verified.
- Messages pass through a third party and show on a lock screen. Never include secrets,
  tokens, personal data, or confidential work details (client names, vulnerability
  specifics, internal hosts). Say "details in the session" instead.
- Priority 1 bypasses quiet hours: only for something urgent the user asked to hear about.

## Errors

Exit 0 means Pushover accepted the message, not that it was read. On failure, tell the
user in the session, with the error. Do not retry a 4xx unchanged. Do not loop.

If credentials are missing, ask the user to run this in their own terminal (it needs
hidden input). Never ask for the keys in chat, and never print them:

```
~/.claude/skills/pushover/scripts/pushover.py setup
```

# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not** open a public issue.

Email the maintainer directly or open a private GitHub Security Advisory.

Include:
- Description of the vulnerability
- Steps to reproduce
- Potential impact

We will respond within 48 hours.

---

## Key Security Notes for Users

### 1. Never commit `.env`
The `.gitignore` already excludes `.env`. Double-check with:
```bash
git status   # .env should NOT appear here
```

### 2. Rotate keys if accidentally exposed
If you accidentally push an API key:
1. Immediately revoke it in the provider dashboard (Telegram BotFather, Anthropic Console)
2. Generate a new key
3. Use `git filter-repo` or BFG to purge the commit history

### 3. Telegram bot access
The bot only responds to the `TELEGRAM_CHAT_ID` you configure. Anyone who finds your bot token cannot receive your alerts unless they know your chat ID — but rotate the token if it leaks.

### 4. Flask API
The API (`api/app.py`) binds to `0.0.0.0` by default. In production:
- Bind to `127.0.0.1` only, or
- Add authentication middleware, or
- Run behind a reverse proxy (nginx) with IP allowlist

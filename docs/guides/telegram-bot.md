# Guide: create the Telegram bot

Time: about 10 minutes. You need: the Telegram app (phone or desktop) and PowerShell.

You'll end up with two values: the **bot token** (a secret, like a password) and your **chat id** (a number). Both go into the git-ignored `.env` file, never into the repo.

## 1. Create the bot

1. In Telegram, search for **@BotFather**. Pick the one with the blue verified tick.
2. Send `/newbot`.
3. **Name:** anything, for example `Job Agents`.
4. **Username:** must be unique and end in `bot`, for example `yourname_jobagents_bot`.
5. BotFather replies with a token like `123456789:AAH...`. **Copy it into your password manager.** Don't paste it into code, chat, a screenshot, or any file in this repo.

## 2. Lock it down

Still in the BotFather chat:

1. `/setjoingroups` → choose your bot → **Disable**. Nobody can add it to groups.
2. Optional: `/setdescription` and `/setuserpic` to make it look nice.

The app itself also ignores every chat except yours (it checks your chat id).

## 3. Get your chat id

1. Open your bot (`t.me/<your bot username>`), press **Start**, and send it any message, for example `hi`.
2. Copy **only the token**: in BotFather's message, click the token (it's in monospace); Telegram copies just that and shows "Copied".
3. In PowerShell, read the token without showing it or saving it in history. Paste once (right-click or Ctrl+V), then press Enter:

   ```powershell
   $token = [System.Net.NetworkCredential]::new("", (Read-Host "Paste bot token" -AsSecureString)).Password.Trim()
   "Length: $($token.Length)"; $token -match '^\d+:[A-Za-z0-9_-]{30,}$'
   ```

   Expect a length of about 46 and `True`. Anything else means extra text was pasted; run the first line again.

4. Check the token works. This prints your bot's username:

   ```powershell
   (Invoke-RestMethod "https://api.telegram.org/bot$token/getMe").result | Select-Object id, username
   ```

5. Get your chat id. Type the command exactly as written: `id` is the column name, not a placeholder.

   ```powershell
   (Invoke-RestMethod "https://api.telegram.org/bot$token/getUpdates").result.message.chat | Select-Object id, first_name -Unique
   ```

   The `id` it prints (a positive number for a private chat) is your **chat id**. It's your own Telegram user id, so it differs from the bot's id that `getMe` printed (the number at the start of the token).

**Error `404 Not Found`?** The token text is wrong (usually extra characters pasted); redo step 3. **`401 Unauthorized`?** The token was revoked or mistyped. **Empty result?** Send the bot another message and run step 5 again. **`409 Conflict`?** `jobagents run` is running and reading the same updates; stop it with Ctrl+C first.

## 4. Test that the bot can reach you

In the same PowerShell window:

```powershell
Invoke-RestMethod -Method Post "https://api.telegram.org/bot$token/sendMessage" -Body @{ chat_id = "<your chat id>"; text = "Job Agents test: it works" }
```

The message should appear in Telegram within a second. Then clear the variable: `Remove-Variable token`.

## 5. Put the values in `.env`

In the project folder, copy the example once (`Copy-Item .env.example .env`), open `.env` in an editor and fill in the two lines:

```
TELEGRAM_BOT_TOKEN=<the bot token>
TELEGRAM_CHAT_ID=<your chat id>
```

`.env` is git-ignored, so it's never committed. Then start the bot and send it `/status`:

```powershell
uv run jobagents run
```

It replies with `✅ Running · database ok · jobs stored: N`. The bot answers only your chat id; messages from anyone else are ignored.

## If the token ever leaks

BotFather → `/revoke` → choose your bot. You get a new token; put it in `.env` and restart `jobagents run`. The old token stops working immediately.

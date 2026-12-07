# Guide: create the Telegram bot

Time: about 10 minutes. You need: the Telegram app (phone or desktop) and PowerShell.

You'll end up with two values: the **bot token** (a secret, like a password) and your **chat id** (a number). Phase 1 needs both; they go into AWS SSM Parameter Store at go-live, never into the repo.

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
2. In PowerShell, run this. It asks for the token without showing it or saving it in history:

   ```powershell
   $token = [System.Net.NetworkCredential]::new("", (Read-Host "Paste bot token" -AsSecureString)).Password
   (Invoke-RestMethod "https://api.telegram.org/bot$token/getUpdates").result.message.chat | Select-Object id, first_name -Unique
   ```

3. Note the `id` (a positive number for a private chat). That's your **chat id**.

**Empty result?** Send the bot another message and run the second line again. (`getUpdates` only works while no webhook is set; we set the webhook later, in Phase 1 Task 17.)

## 4. Test that the bot can reach you

In the same PowerShell window:

```powershell
Invoke-RestMethod -Method Post "https://api.telegram.org/bot$token/sendMessage" -Body @{ chat_id = "<your chat id>"; text = "Job Agents test: it works" }
```

The message should appear in Telegram within a second. Then clear the variable: `Remove-Variable token`.

## 5. Later, at go-live: store the values in AWS

Do this after the AWS account exists ([aws-account.md](aws-account.md)), at Phase 1 Task 18. In the AWS console, region **Asia Pacific (Mumbai)**:

1. Open **Systems Manager → Parameter Store → Create parameter**.
2. Create three parameters, each with **Tier: Standard** and **Type: SecureString**:

   | Name | Value |
   |---|---|
   | `/jobagents/telegram/token` | the bot token |
   | `/jobagents/telegram/chat_id` | your chat id |
   | `/jobagents/telegram/webhook_secret` | a random string from the command below |

   ```powershell
   $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b) -replace '[+/=]', ''
   ```

   (Telegram allows only `A-Z a-z 0-9 _ -` in the secret, which is why `+ / =` are removed.)

## If the token ever leaks

BotFather → `/revoke` → choose your bot. You get a new token; update `/jobagents/telegram/token` in Parameter Store. The old token stops working immediately.

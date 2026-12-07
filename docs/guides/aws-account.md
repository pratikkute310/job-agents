# Guide: create and secure the AWS account

Time: about 45 minutes (plus up to a day for the quota request). You need: an email address only for AWS, a phone, a debit/credit card that allows international or online payments, and an authenticator app (Google Authenticator, Microsoft Authenticator, or a passkey).

Everything below stays inside the free allowances. Nothing in this guide starts a paid resource.

## 1. Sign up

1. Go to <https://aws.amazon.com> → **Create an AWS account**.
2. **Root email + account name:** use an email you'll keep for years. Account name: `job-agents`.
3. Verify the email code, then set a strong root password (store it in your password manager).
4. **Contact info:** choose **Personal**. With an India address, your agreement is with AWS India.
   - "Do you have a PAN?": optional. **Yes** puts it on tax invoices; **No** is fine and can be changed later.
5. **Payment:** add your card. AWS India charges **₹2** to verify it and refunds it.
6. **Identity:** verify your phone by SMS or call.
7. **Plan:** choose the **Free plan**.
   - You get starting credits, and nothing is charged while you're on it.
   - It lasts up to 6 months or until the credits are used. **Upgrade to the Paid plan before then** (Billing → **Upgrade plan**), or the account closes. The always-free allowances this project relies on (Lambda, SQS, DynamoDB, EventBridge) continue after the upgrade.
8. **Support plan:** **Basic (free)**.

Wait for the "your account is ready" email (minutes, occasionally a few hours).

> ⚠️ **Don't enable AWS Organizations, Control Tower or IAM Identity Center** on this account while it's on the Free plan. Joining an organization upgrades the account to the Paid plan and **ends the free-plan credits immediately**, and turning on IAM Identity Center can create an organization. This guide uses an IAM user with `aws login` instead, which needs neither.

## 2. Secure the root user

1. Sign in at <https://console.aws.amazon.com> as **Root user**.
2. Top right, switch the region to **Asia Pacific (Mumbai) ap-south-1**. Use it for everything in this project.
3. Account menu (top right) → **Security credentials** → **Assign MFA device**: add a passkey or authenticator app.
4. On the same page, make sure there are **no root access keys**. Never create any.

From now on you only use the root user for billing and account-level settings.

## 3. Create your everyday admin user

1. Open **IAM → Users → Create user**.
2. **User name:** `admin`. Tick **Provide user access to the AWS Management Console** → **I want to create an IAM user** → **Custom password** (store it), and untick "must create a new password".
3. **Permissions:** **Attach policies directly** → **AdministratorAccess**. Create the user.
4. **IAM → Dashboard:** copy the **sign-in URL** (`https://<12-digit-account-id>.signin.aws.amazon.com/console`) and bookmark it.
5. Sign out, sign in through that URL as `admin`, then **IAM → Users → admin → Security credentials → Assign MFA device**.

Use `admin` for all project work. Don't create access keys for it either; the CLI uses `aws login` (step 6).

## 4. Guardrails against surprise bills

All in **Billing and Cost Management** (search "Billing" in the console):

1. **Budgets → Create budget → Use a template → Zero spend budget.** Your email gets an alert the moment anything costs even $0.01.
2. **Budgets → Create budget → Use a template → Monthly cost budget:** amount **$5**. (Phase 1's Terraform adds $5 and $10 budgets for prod too.)
3. **Billing preferences → Alert preferences:** turn on **AWS Free Tier alerts** and enter your email.
4. Optional: **Cost Anomaly Detection** → make sure a default monitor exists.

## 5. Raise the Lambda concurrency limit

New accounts can start with only 10 concurrent Lambda runs, which is too tight once the scanner runs in parallel.

1. **Service Quotas** → **AWS services** → **AWS Lambda** → **Concurrent executions** (check the region is Mumbai).
2. **Request increase at account level** → **1000** (the normal default) → submit.

It's free and usually approved within a day. You don't need to wait for it to continue.

## 6. Install the AWS CLI and log in without access keys

1. Install **AWS CLI v2** (version **2.32 or later**, which has `aws login`): download and run the MSI from <https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html>, then open a new terminal.
2. Check it: `aws --version`.
3. Log in through the browser as `admin`:

   ```powershell
   aws login --profile jobagents
   ```

   When asked, set the region to `ap-south-1`. A browser tab opens; sign in as `admin` and approve.
4. Make it the default for this project's terminals and check who you are:

   ```powershell
   $env:AWS_PROFILE = "jobagents"
   aws sts get-caller-identity
   ```

   You should see your account id and `user/admin`.

The CLI gets 15-minute credentials and refreshes them for up to 12 hours; after that, run `aws login --profile jobagents` again. Nothing long-lived is stored on your PC.

**If Terraform or a Python script says "no valid credential sources"** (some tools are older than `aws login`), let the CLI hand them credentials. Add this to `%USERPROFILE%\.aws\config`:

```ini
[profile jobagents-tools]
region = ap-south-1
credential_process = aws configure export-credentials --profile jobagents --format process
```

and use `$env:AWS_PROFILE = "jobagents-tools"` for those tools.

## 7. Done: what you have now

- [ ] Account on the Free plan, region Mumbai
- [ ] Root user with MFA and no access keys
- [ ] `admin` user with MFA; you sign in with the bookmarked URL
- [ ] Zero-spend budget, $5 budget and Free Tier alerts
- [ ] Lambda concurrency increase requested
- [ ] `aws sts get-caller-identity` works

Next, at Phase 1 Tasks 15–18, Terraform creates the state bucket, ECR, the GitHub deploy role and the app stack; and you add the Telegram secrets to Parameter Store ([telegram-bot.md](telegram-bot.md) step 5).

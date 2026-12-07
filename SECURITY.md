# Security

## Reporting

Please report security issues privately to the repository owner, not in a public issue.

## How this project handles secrets and personal data

- **Secrets** (Telegram bot token, API keys) live only in AWS SSM Parameter Store as `SecureString`. They are never in git, Terraform state values, container images or `.env` files.
- **AWS access from CI** uses GitHub OIDC with a narrowly scoped role; there are no long-lived AWS keys anywhere.
- **Personal data** (profile, resumes, company list) lives in git-ignored `config/local/` and a private, encrypted S3 bucket.
- **Outbound actions** (messages, emails) only happen after one-tap human approval, and the approved text is locked by hash, so content from job posts or web pages can't inject instructions into what gets sent.
- **Telegram webhook** accepts requests only with the secret header and only from the configured chat.

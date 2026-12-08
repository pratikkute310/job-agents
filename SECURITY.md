# Security

## Reporting

Please report security issues privately to the repository owner, not in a public issue.

## How this project handles secrets and personal data

- **Secrets** (Telegram bot token, API keys) live only in the git-ignored `.env`; OAuth tokens and browser data live in the git-ignored `local_cache/`. They are never committed, logged or shown in error messages: Telegram errors are re-raised without the URL that carries the token.
- **Personal data** (profile, resumes, company list, form answers) lives in the git-ignored `config/local/`. Contact details are never put into Claude prompts or traces.
- **Third-party requests** carry only what the action needs: freehire gets a generic `User-Agent` and the search filters, Hunter gets a person's name and company domain.
- **Outbound actions** (applications, emails) only happen after a one-tap approval on Telegram, and the approved content is locked by hash, so text from job posts or web pages can't change what gets sent. Nodes that read untrusted text have no tools that send or submit. LinkedIn is never automated.
- **The Telegram bot** answers only the configured chat id and ignores everyone else.

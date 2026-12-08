# 0006. Approve every application and email; LinkedIn notes are sent by you

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The agent can apply to jobs and email people. A wrong resume or a wrong address can't be taken back, and text inside a job post could try to steer what the agent sends. Tools like ApplyFly offer an "Autopilot" mode. LinkedIn forbids automation and bans accounts for it.

## Decision

Every application and every email waits for one tap on a Telegram approval card. What you approve (PDF, form answers, email text) is locked by a hash that the sender checks before acting. LinkedIn is never automated: the agent drafts the note and sends you a card with the profile link, and you send it yourself.

## Consequences

- Nothing goes out unseen, and a prompt injected through a job post can't send anything: nodes that read untrusted text have no send tools.
- It costs a tap per action, within daily caps of 15 applications and 10 emails.
- Autopilot can be added later as a setting if the approval rate shows the drafts are reliably good.

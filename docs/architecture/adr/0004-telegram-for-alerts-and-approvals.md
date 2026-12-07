# 0004. Use Telegram for alerts and approvals

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

Alerts must reach a phone within seconds, and outbound actions need a one-tap human approval. Options considered: email (slow, noisy), SMS (costs money, no buttons), WhatsApp Business API (paid, template approval), a custom mobile app (too much work), Telegram bot (free, instant push, inline buttons, webhooks).

## Decision

A private Telegram bot sends alerts and digests, and its inline buttons (Open, Tailor, Skip, Watch company, Approve) drive the workflow through a webhook Lambda. The bot acts only for one configured chat id and requires a secret header on every webhook call.

## Consequences

- Free, instant, works on every device, and buttons need no app of our own.
- Telegram callback data is limited to 64 bytes, which constrains ids (company ids are at most 50 characters).
- The dashboard (Phase 4) is for review and stats, not for alerts.

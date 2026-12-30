# 10 — WhatsApp Webhook Flow (CURRENT adapter; LIVE Meta call NOT verified)

```mermaid
sequenceDiagram
    autonumber
    participant WA as WhatsApp user
    participant META as Meta Cloud API
    participant WH as POST /webhooks/whatsapp
    participant DB as Postgres
    participant AI as Conversation service
    participant G as Graph API send

    WA->>META: sends message
    META->>WH: POST raw JSON + X-Hub-Signature-256<br/>?phone_number_id=…
    WH->>WH: resolve account → decrypt app_secret
    alt no app secret configured
        WH->>DB: webhook_events FAILED (loud)
        WH-->>META: 503 fail-closed
    else secret present
        WH->>WH: HMAC-SHA256(raw body) constant-time compare
        alt signature invalid
            WH->>DB: webhook_events FAILED
            WH-->>META: 401
        else valid
            WH->>DB: persist raw event (RECEIVED)
            WH-->>META: 200 processed async (inline today)
            WH->>DB: status webhooks → deliveries<br/>(pricing fields verbatim)
            WH->>DB: dedup by wamid (existing message → skip turn)
            WH->>AI: process_turn (CHANNEL_VERIFIED)
            AI-->>WH: validated answer / refusal / handover
            alt CSW open (<24h since inbound) and token configured
                WH->>G: POST /{phone_number_id}/messages (text)
                G-->>DB: provider id → delivery SENT
            else CSW closed
                alt approved utility template mapped in org config
                    WH->>G: send template (variables from VERIFIED state only)
                else
                    WH->>DB: delivery FAILED BLOCKED_NO_WINDOW<br/>(visible to agents; never a marketing template)
                end
            end
        end
    end
```

GET verification (`hub.verify_token`/`hub.challenge`) is implemented against env or
per-account encrypted credentials. Live Meta verification (real app + test number) remains
an open spike — see `docs/security/audit-2026-12-30.md` §4.

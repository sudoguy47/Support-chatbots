# 5. Channel Integration Architecture

Status: **D1–D7 approved 2026-12-30** · v1.0 (D3 Botpress spike ADR-0003, D6 Messenger/IG deferred ADR-0006, template-commitment guardrail §5.3) · pending final architecture review

## 5.1 The port

```python
class ChannelPort(Protocol):
    async def verify_webhook(self, req) -> WebhookVerification   # GET handshake etc.
    async def parse_webhook(self, raw: bytes, headers) -> list[InboundEvent] | list[StatusEvent]
    async def send_text(self, account, to_ref, text) -> SendReceipt
    async def send_attachments / interactive(...) -> SendReceipt  # capability-gated
    async def health_check(self, account) -> HealthStatus
    capabilities: CapabilitySet                                   # §5.6 matrix, data-driven
```

Adapters translate at the boundary only. Core code depends on `InboundEvent`, `send_text`,
and capability checks — an adapter that cannot do an operation raises `UnsupportedOperation`
with a typed reason the conversation service turns into a graceful fallback (e.g. text
fallback for a button, or "continue in webchat" link), never a crash or a silent drop.

## 5.2 Channel catalogue & sequencing

| Channel | Phase | Notes |
|---|---|---|
| Website live chat (our widget) | 7 | SSE streaming; widget token scoped org+agent; embeddable script |
| WhatsApp Business Cloud API | 8 | §5.3 — first external channel, direct to Meta (no BSP middleman) |
| Email | 10 (with handoff) | inbound IMAP/SES-class webhook → conversation; threading via References/In-Reply-To mapped to conversation |
| Telegram Bot API | 11 | simple HTTPS bot API; webhook secret-token validation |
| Facebook Messenger / Instagram | **Deferred (D6/ADR-0006)** — 11+ eligibility spike only | Meta Graph webhooks; Instagram messaging eligibility/permission review is a gating spike — **not promised until eligibility is verified**; no customer dates committed |
| Voice | 12 | §5.7 — provider-led (Voiceflow Voice), no custom telephony |
| Custom API | throughout | inbound `POST /api/v1/channels/{id}/messages` with per-account API key → same pipeline |

## 5.3 WhatsApp Business Platform (direct Cloud API)

**Receiving.** Webhook endpoint per platform (one endpoint, routed by phone_number_id →
channel_account): GET verification compares `hub.verify_token` (stored hashed) and echoes
`hub.challenge`; POST validates `X-Hub-Signature-256` = HMAC-SHA256(raw body, app secret)
with constant-time compare **before** JSON parsing. Valid events are persisted to
`webhook_events` (raw payload to S3) and ACKed 200 fast; processing is async.

**Idempotency.** Unique `(channel_account_id, provider_event_id)` where provider id is the
message `wamid` (or status event id). Duplicates are marked `DUPLICATE` and dropped with a
metric — Meta retries on timeouts, so duplicates are expected, not exceptional.

**Sending.** Graph API `POST /{phone_number_id}/messages` with a system-user token
(encrypted at rest, per account; multiple numbers per org supported as multiple accounts).
Pre-send checks in order:
1. **Customer-service window (CSW):** if the customer's last inbound was <24h ago, free-form
   service messages (text/media/interactive) are allowed.
2. **Outside CSW:** only pre-approved **template** messages may be sent. The adapter sends a
   template only if a template is mapped to this purpose in org config *and* policy allows
   it (support replies outside CSW default to: queue + notify, or approved utility template
   if mapped — never a marketing template dressed as support). If neither applies, the
   conversation service creates an internal task and the message is marked
   `FAILED/BLOCKED_NO_WINDOW` with the reason visible to agents.
3. Opt-in: sends only to users with recorded opt-in where the use-case requires it (marketing);
   service replies follow the user's own inbound.
4. **Template guardrail:** template variables are filled only from verified states (TOOL
   §6.3.1). A utility template may *report* a verified state ("refund RF-1042 completed");
   it must never *create* a commitment ("your refund of $X is approved") from a request,
   a model draft, or an unverified tool response. Templates carrying amounts/statuses are
   HIGH-risk content and pass the same policy engine as free-form sends.

**Statuses & pricing.** Status webhooks (`sent/delivered/read/failed`) update `deliveries`;
the pricing object (`billable`, `pricing_model`, `category`) is recorded verbatim.
Meta charges per **delivered** message by category×market (since 1 Jul 2025); rates vary —
we surface *recorded* billable counts and never publish an invented price list in-product.
(Verified Oct-2026 note in Meta docs: utility-in-CSW pricing type changed `free_customer_service`
→ `regular` — another reason to record provider fields rather than assume.)

**Media.** Inbound media downloaded via media endpoint with account token → S3.
Outbound media/interactive (buttons, lists) capability-gated per adapter.

**Settings page:** connection status, last webhook (time, signature valid y/n, processing
lag), token expiry/action needed, CSW/template diagnostics, test-send to a safe number,
"replay failed webhook" — replay is a re-processing of the stored raw payload, clearly
labelled, idempotency still applied.

## 5.4 Botpress adapter

Botpress is an **engine**, not a channel owner. Facts (verified Dec 2026):
- **Chat API** (`api.botpress.cloud/v1/chat/…`) talks to a bot via the *Chat integration*;
  conversations created there belong to that integration only — it cannot read WhatsApp/
  Webchat conversations. Good for: our server proxying chat turns to a Botpress bot.
- **Runtime API** (`/v1/chat/conversations|messages|events|actions`) requires bot/integration
  auth (PAT or Integration Access Key; IAK scopes to Runtime+Files). Richer, but full use
  means building a Botpress **custom integration** (TypeScript, deployed into Botpress) —
  a significant sub-project.
- **Pricing:** per-conversation since May 2026 (conversation = exchange with ≥2 end-user
  messages); Free 100 conv/mo, Plus $150/mo annual (250 incl., +$65/100), Team $750/mo
  (1,500 incl.) — verify at purchase time; budgets/`usage_events` must meter Botpress
  conversations we initiate or costs surprise.

**Adapter plan (approved D3/ADR-0003 — spike-gated, Phase 9):**
1. Default path: Chat API proxy — `EnginePort.run_turn()` maps our InboundEvent →
   Botpress user/conversation/message, polls/streams response, maps back. Our DB remains
   canonical; Botpress ids stored in `conversations.external_ref`.
2. Webhooks/events from Botpress (if a custom integration is later built) enter through the
   same `webhook_events` intake with signature/secret validation per Botpress docs.
3. Tools: Botpress must call **our** tool endpoints (authenticated, org-scoped) — Botpress
   holds no direct DB/API keys to tenant systems except short-lived scoped tokens we issue.
4. If the spike shows Chat API limits block requirements (e.g. no streaming, no events),
   the fallback is the custom-integration build — estimated separately, not silently assumed.

## 5.5 Voiceflow adapter

Facts (verified Dec 2026): REST APIs (Conversations/General Runtime with traces, Knowledge
Base API incl. `POST /v1/stable/knowledge-base/query` returning chunks or a synthesised
answer, Projects/Environments, Analytics); one PAT authenticates REST + CLI + their MCP
server; **credits**: chat $0.005/message, phone $0.05/min + LLM tokens + plan fee (plan
prices not published; Free is one-time credits only) — metering required like Botpress.

**Adapter plan:** `EnginePort` implementation using Conversations API as the turn transport
and (optionally) KB Query API only when the admin explicitly selects "Voiceflow KB" for that
agent — default remains our RAG even for Voiceflow-engine agents, by calling VF without
synthesis and grounding in our chunks where the API shape allows; otherwise VF synthesises
and we record provider-cited sources as returned (labelled provider-sourced citations).
Voice agents (Phase 12) ride Voiceflow's Voice product behind the same port.

## 5.6 Capability matrix (normative — unsupported ⇒ explicit error/fallback)

| Capability | Web | WhatsApp | Email | Telegram | Messenger/IG* | Botpress eng. | Voiceflow eng. |
|---|---|---|---|---|---|---|---|
| Text in/out | ✅ | ✅ | ✅ | ✅ | ✅* | ✅ (Chat API) | ✅ |
| Streaming tokens | ✅ SSE | ❌ | ❌ | ❌ | ❌ | ⚠️ verify in spike | ⚠️ verify |
| Media in | ✅ | ✅ | ✅ | ✅ | ✅* | ⚠️ | ✅ |
| Media out | ✅ | ✅ | ✅ | ✅ | ⚠️* | ⚠️ | ⚠️ |
| Interactive buttons/lists | ✅ | ✅ (template/CSW rules) | ❌ | ✅ inline | ⚠️* | ⚠️ | ⚠️ |
| Templates (pre-approved) | n/a | ✅ required outside CSW | n/a | n/a | ✅* | n/a | n/a |
| Read receipts | ✅ | ✅ | ⚠️ (DSN dependent) | ✅ | ✅* | ⚠️ | ❌ |
| Human takeover API | ✅ | ✅ (our control state) | ✅ | ✅ | ✅* | ⚠️ via our state | ⚠️ via our state |

\* Messenger/Instagram subject to Meta app review & IG messaging eligibility — spike first.

## 5.7 Voice (Phase 12, provider-led)

Voiceprint: telephony + STT/TTS + interruption handling are bought (Voiceflow Voice or
equivalent), integrated via the engine port + call-webhook intake (transcript, summary,
recording ref, outcome → conversation + ticket). We build: call-to-conversation mapping,
transcript storage/review, human transfer signalling. We do **not** build a custom
real-time telephony/media stack.

## 5.8 Cross-channel rules

- One canonical customer; one conversation per channel-identity(+agent); cross-channel
  continuity via summary injection (§3.2), never transcript merging.
- CSW/window rules are per-channel server-side checks in adapters, not prompt instructions.
- Channel outages degrade per-adapter (health status in settings; queue where the channel
  allows retries — email/Telegram yes, WhatsApp send-failure is recorded + surfaced).

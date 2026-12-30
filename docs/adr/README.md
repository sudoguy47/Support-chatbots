# Architecture Decision Records

Status: **Accepted 2026-12-30** (owner-approved decisions D1–D7, see `../architecture/TECHNOLOGY_DECISIONS.md` §10.5).

| ADR | Title | Decision |
|---|---|---|
| [0001](./0001-temporal-hosting.md) | Temporal hosting (D1) | Self-hosted in Docker Compose for dev; Cloud-compatible for production |
| [0002](./0002-extraction-docling-only.md) | Document extraction (D2) | Docling only for v1; PyMuPDF only on measured need + licence decision |
| [0003](./0003-botpress-chat-api-spike.md) | Botpress integration depth (D3) | Chat API proxy spike first; custom integration only if spike fails |
| [0004](./0004-llm-embedding-providers.md) | LLM & embedding providers (D4) | Configurable; hosted LLM + local FastEmbed in dev; production by measured evaluation |
| [0005](./0005-authentication-email-jwt.md) | Authentication (D5) | Email + JWT first; IdP/SSO/MFA-extensible; validate in Phase 3 |
| [0006](./0006-messenger-instagram-deferred.md) | Messenger / Instagram (D6) | Deferred until Meta eligibility/access verified |
| [0007](./0007-phoenix-self-hosted.md) | Arize Phoenix hosting (D7) | Self-hosted initially |

Conventions: one decision per ADR; status line at top; superseding an ADR means a new ADR
file that links back — accepted ADRs are never edited except for typos.
Trustworthy-AI requirements (policy engine, risk levels, 100-question benchmark, refusal
semantics) are specified in the architecture docs, not ADRs, as they are product
requirements rather than technology choices.

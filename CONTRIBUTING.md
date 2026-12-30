# Contributing

## Setup

```bash
# Backend
cd apps/api && uv sync --group dev
uv run pytest tests -q                 # must pass (18+ tests; xfails are tracked audit defects)

# Frontend
cd ../web && npm install && npm run build

# Full stack (optional)
cp .env.example .env && docker compose up -d
```

## Ground rules

- **No secrets, no customer data, no production dumps** in commits, fixtures, or issues.
  Use synthetic fixtures (see `datasets/evaluation/`). `.env` is git-ignored — keep it that way.
- **Trustworthy AI first**: new consequential actions must go through the Business Policy
  Engine (risk level, identity assurance, approval, verified result) with audit rows.
  The benchmark safety gate (`UNSAFE_COMMITMENT == 0`) must hold after your change.
- **No benchmark gaming**: do not edit scoring or expected labels to inflate results.
  Dataset changes require a new version; v1 stays frozen as the regression reference.
- Tenant isolation: every new query/tool/vector filter must be org-scoped from the
  principal. Add a cross-tenant test for new resource types.
- Keep provider SDK types inside adapter modules (`services/providers.py`,
  `domain/whatsapp.py`, embedding providers); core code speaks our ports.
- Pin dependencies (`uv.lock` / `package-lock.json` committed); justify new deps in the PR.
  PyMuPDF must not be added without completing ADR-0002's licence gate.

## Documentation

- Architecture decisions → new ADR in `docs/adr/` (never edit accepted ADRs).
- Diagrams → Mermaid in `docs/diagrams/`; run `python scripts/check_docs.py`.
- Security fixes → note the finding ID in `docs/security/` follow-ups.

## Before opening a PR

1. `uv run pytest tests -q` green (xfails unchanged or explained).
2. `npm run build` in `apps/web` green.
3. `python scripts/check_docs.py` green.
4. If you touched retrieval/prompts/policy: attach a benchmark run summary.

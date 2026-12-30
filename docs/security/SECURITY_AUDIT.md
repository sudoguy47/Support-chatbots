# Security Audit

The full independent audit (method, F-01…F-10 fixed findings with regression tests,
R-01…R-11 residual findings with severities) is recorded in
[`audit-2026-12-30.md`](./audit-2026-12-30.md). Threat model: [`THREAT_MODEL.md`](./THREAT_MODEL.md).
Reporting policy: [`SECURITY.md`](../../SECURITY.md).

Post-audit posture in one paragraph: no Critical/High findings remain open; residuals are
Medium/Low and disclosed. Dependency state at audit: Python (pip-audit) clean;
frontend has 2 PostCSS advisories via Next.js pending a major upgrade (R-11).
Re-verify after any dependency or auth change: `pytest tests/test_security_audit.py`
plus the live MCP/webhook checks described in the audit doc.

"use client";

const ROWS: [string, string, string, string][] = [
  ["Text in/out", "Yes (SSE)", "Yes — CSW/template rules", "Chat API proxy"],
  ["Streaming tokens", "Yes", "No", "Verify in spike"],
  ["Media in/out", "Yes", "Yes (token-gated)", "Partial"],
  ["Interactive buttons", "Yes", "Yes (inside CSW)", "Partial"],
  ["Pre-approved templates", "n/a", "Required outside CSW", "n/a"],
  ["Read receipts", "Yes", "Yes", "No"],
  ["Knowledge", "Own Qdrant hybrid RAG", "Own RAG (facts)", "Provider KB optional via query API"],
  ["Human takeover mediated by us", "Yes", "Yes (control state checked pre-send)", "Partial (proxy turns)"],
];

export default function IntegrationsPage() {
  return (
    <>
      <h2>Integrations</h2>
      <p className="page-sub">
        Botpress (Chat API proxy spike first — ADR-0003) and Voiceflow sit behind our engine port.
        We always own conversation state, customer identity, tool permissions, tickets, and measured analytics.
        Provider credentials are configured per agent/channel server-side and encrypted at rest; configure
        Botpress/Voiceflow tokens via the API (<code>POST /channels</code> pattern) — they are never sent to this browser after saving.
      </p>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Capability matrix (unsupported ⇒ explicit fallback, never silent failure)</h3>
        <table>
          <thead><tr><th>Capability</th><th>Native (ours)</th><th>WhatsApp</th><th>Botpress / Voiceflow</th></tr></thead>
          <tbody>{ROWS.map((r) => <tr key={r[0]}><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="two-col" style={{ marginTop: 14 }}>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Botpress</h3>
          <p className="muted">
            Chat API reaches Botpress&apos;s Chat integration only. Pricing is per-conversation since May 2026
            (re-verify at purchase) — initiated conversations are metered server-side. Deeper custom
            integration only if the Phase-9 spike fails stated requirements.
          </p>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Voiceflow</h3>
          <p className="muted">
            Conversations API + optional Knowledge Base query API. Credit-based usage (per message/minute +
            LLM tokens; plan fees unpublished) — metered server-side. Voice arrives via Voiceflow Voice in
            Phase 12 behind the same port; no custom telephony stack.
          </p>
        </div>
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <h3 style={{ marginTop: 0 }}>MCP</h3>
        <p className="muted">
          External MCP clients call the MCP server (Streamable HTTP, <code>/mcp</code>) with a platform JWT.
          Organization comes from token claims; search_knowledge / get_ticket / create_support_ticket /
          escalate_conversation are org-scoped and audited. HIGH-risk actions still hit the policy approval gate.
        </p>
      </div>
    </>
  );
}

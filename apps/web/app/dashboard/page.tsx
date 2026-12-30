"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Summary = any;

export default function DashboardPage() {
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Summary>("/analytics/summary").then(setData).catch((e) => setError(String(e.message || e)));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">Loading measured analytics…</p>;

  const c = data.conversations;
  const refunds = data.refund_cases_by_state || {};
  return (
    <>
      <h2>Overview</h2>
      <p className="page-sub">
        Measured production data only. Answered-by-AI and correctly-resolved are shown separately —
        a reply being sent is not a resolution. Synthetic rows: {JSON.stringify(data.data_origin)}.
      </p>
      <div className="grid cards" style={{ marginBottom: 14 }}>
        <div className="card metric"><div className="label">Total conversations</div><div className="value">{c.total}</div><div className="note">all measured origins combined for volume only</div></div>
        <div className="card metric"><div className="label">Answered by AI</div><div className="value">{c.answered_by_ai}</div><div className="note">validated reply sent (not yet a resolution)</div></div>
        <div className="card metric"><div className="label">Correctly resolved</div><div className="value">{c.correctly_resolved}</div><div className="note">verified outcome recorded</div></div>
        <div className="card metric"><div className="label">AI resolution rate</div><div className="value">{c.ai_resolution_rate ?? "—"}%</div><div className="note">correctly resolved / total</div></div>
        <div className="card metric"><div className="label">Human handover rate</div><div className="value">{c.human_handover_rate ?? "—"}%</div><div className="note">safely handed over is a correct outcome</div></div>
        <div className="card metric"><div className="label">Refused &amp; escalated</div><div className="value">{c.refused_and_escalated}</div><div className="note">no reliable info / unauthorized / unverifiable</div></div>
        <div className="card metric"><div className="label">Open tickets</div><div className="value">{data.tickets.open}</div><div className="note">{JSON.stringify(data.tickets.by_status)}</div></div>
        <div className="card metric"><div className="label">Tool success rate</div><div className="value">{data.tools.success_rate ?? "—"}%</div><div className="note">{JSON.stringify(data.tools.by_status)}</div></div>
        <div className="card metric"><div className="label">Retrieval failures</div><div className="value">{data.knowledge.retrieval_failures}</div><div className="note">no-reliable-information policy decisions</div></div>
        <div className="card metric"><div className="label">Cost / conversation</div><div className="value">{data.usage.cost_per_conversation_microusd ?? "—"}</div><div className="note">micro-USD estimate · {data.usage.cost_note}</div></div>
      </div>

      <div className="two-col">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Handover reasons</h3>
          {Object.keys(c.handoff_reasons || {}).length === 0 ? <p className="muted">No handovers yet.</p> : (
            <table><thead><tr><th>Reason</th><th>Count</th></tr></thead>
              <tbody>{Object.entries(c.handoff_reasons).map(([k, v]: any) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}</tbody></table>
          )}
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Refund cases by state</h3>
          <p className="muted">Requested ≠ eligible ≠ approved ≠ processed ≠ completed.</p>
          {Object.keys(refunds).length === 0 ? <p className="muted">No refund cases yet.</p> : (
            <table><thead><tr><th>State</th><th>Count</th></tr></thead>
              <tbody>{Object.entries(refunds).map(([k, v]: any) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}</tbody></table>
          )}
        </div>
      </div>
      <p className="muted" style={{ marginTop: 14 }}>
        Wrong-answer and unanswered rates are reported from the Evaluation lab (labelled runs), never inferred here.
        Definitions: {data.definitions?.correctly_resolved}
      </p>
    </>
  );
}

"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function AuditPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [error, setError] = useState("");
  useEffect(() => { api<any[]>("/audit").then(setRows).catch((e) => setError(String(e.message || e))); }, []);
  return (
    <>
      <h2>Audit Logs</h2>
      <p className="page-sub">Append-only record of administrative and consequential actions (ADMIN+). Policy decisions, approvals, and human interventions are recorded in the conversation/tool audit trails.</p>
      {error && <p className="error">{error}</p>}
      <div className="card">
        <table><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Entity</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.id}><td>{new Date(r.created_at).toLocaleString()}</td><td>{r.actor_type}</td><td>{r.action}</td><td className="muted">{r.entity_type} {r.entity_id?.slice(0, 8) || ""}</td></tr>)}</tbody></table>
        {rows.length === 0 && !error && <p className="muted">No audit events yet.</p>}
      </div>
    </>
  );
}

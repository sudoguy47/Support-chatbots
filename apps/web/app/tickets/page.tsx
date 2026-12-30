"use client";

import { useEffect, useState } from "react";
import { api, apiPatch, apiPost } from "@/lib/api";

const STATUSES = ["OPEN", "IN_PROGRESS", "WAITING_FOR_CUSTOMER", "WAITING_FOR_INTERNAL_TEAM", "RESOLVED", "CLOSED"];

export default function TicketsPage() {
  const [tickets, setTickets] = useState<any[]>([]);
  const [refunds, setRefunds] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [selected, setSelected] = useState<any>(null);

  async function load() {
    try {
      setTickets(await api<any[]>("/tickets"));
      setRefunds(await api<any[]>("/refund-cases"));
      setApprovals(await api<any[]>("/tools/executions?pending_only=true"));
    } catch (e: any) { setError(String(e.message || e)); }
  }
  useEffect(() => { load(); }, []);

  async function openTicket(id: string) {
    try { setSelected(await api<any>(`/tickets/${id}`)); } catch (e: any) { setError(String(e.message || e)); }
  }
  async function setStatus(id: string, status: string) {
    try { await apiPatch(`/tickets/${id}`, { status }); await load(); if (selected?.id === id) await openTicket(id); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function addNote() {
    if (!selected || !note.trim()) return;
    try { await apiPost(`/tickets/${selected.id}/notes`, { body: note }); setNote(""); await openTicket(selected.id); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function decide(executionId: string, decision: string) {
    try { await apiPost(`/tools/executions/${executionId}/decision`, { decision, note: "From inbox UI" }); await load(); }
    catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>Tickets &amp; approvals</h2>
      <p className="page-sub">High-risk actions appear below as pending approvals. Approving proceeds to the next verified/human state — it never fabricates a completed refund.</p>
      {error && <p className="error">{error}</p>}

      <div className="card" style={{ marginBottom: 14 }}>
        <h3 style={{ marginTop: 0 }}>Pending human approvals ({approvals.length})</h3>
        {approvals.length === 0 && <p className="muted">None pending.</p>}
        {approvals.map((a) => (
          <div key={a.id} className="row" style={{ marginBottom: 8 }}>
            <span className="pill warn">{a.tool_name} · {a.risk_level}</span>
            <span className="muted">{a.id.slice(0, 8)}</span>
            <button onClick={() => decide(a.id, "APPROVE")}>Approve step</button>
            <button className="secondary" onClick={() => decide(a.id, "REJECT")}>Reject</button>
          </div>
        ))}
      </div>

      <div className="two-col">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Tickets</h3>
          {tickets.length === 0 && <p className="muted">No tickets yet.</p>}
          <table><thead><tr><th>Subject</th><th>Status</th><th>Priority</th></tr></thead>
            <tbody>{tickets.map((t) => (
              <tr key={t.id} onClick={() => openTicket(t.id)} style={{ cursor: "pointer" }}>
                <td>{t.subject}</td><td><span className="pill">{t.status}</span></td><td>{t.priority}</td>
              </tr>))}</tbody></table>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Refund cases</h3>
          {refunds.length === 0 && <p className="muted">No refund cases. Requested ≠ approved ≠ completed.</p>}
          {refunds.map((r) => (
            <div key={r.id} className="msg">
              <div className="who">{r.id.slice(0, 8)} · state: <b>{r.state}</b></div>
              <div className="muted">Requested: {r.requested_amount_minor ?? "—"} minor units · Verified: {r.verified_amount_minor ?? "—"}</div>
            </div>
          ))}
        </div>
      </div>

      {selected && (
        <div className="card" style={{ marginTop: 14 }}>
          <h3 style={{ marginTop: 0 }}>{selected.subject}</h3>
          <div className="row">
            <select value={selected.status} onChange={(e) => setStatus(selected.id, e.target.value)} style={{ width: 240 }}>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
          </div>
          <h4>History</h4>
          {(selected.events || []).map((ev: any) => <div key={ev.id} className="muted">{ev.event_type} · {ev.actor_type}</div>)}
          <h4>Internal notes</h4>
          {(selected.notes || []).map((n: any) => <div key={n.id} className="msg">{n.body}</div>)}
          <div className="row">
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Internal note (never sent to customer)" style={{ flex: 1 }} />
            <button onClick={addNote}>Add note</button>
          </div>
        </div>
      )}
    </>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { api, apiPost } from "@/lib/api";

type Conv = any;
type Msg = any;

export default function InboxPage() {
  const [convs, setConvs] = useState<Conv[]>([]);
  const [selected, setSelected] = useState<Conv | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [reply, setReply] = useState("");
  const [customerText, setCustomerText] = useState("");
  const [lastTurn, setLastTurn] = useState<any>(null);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  async function loadConvs() {
    try { setConvs(await api<Conv[]>("/conversations")); } catch (e: any) { setError(String(e.message || e)); }
  }
  async function loadMessages(id: string) {
    try { setMessages(await api<Msg[]>(`/conversations/${id}/messages`)); } catch (e: any) { setError(String(e.message || e)); }
  }

  useEffect(() => {
    loadConvs();
    timer.current = setInterval(loadConvs, 8000);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, []);

  useEffect(() => { if (selected) loadMessages(selected.id); }, [selected?.id]);

  async function sendCustomer() {
    if (!selected || !customerText.trim()) return;
    setError("");
    try {
      const res = await apiPost<any>(`/conversations/${selected.id}/messages`, { text: customerText, assurance: "VERIFIED" });
      setLastTurn(res); setCustomerText("");
      const fresh = await api<Conv>(`/conversations/${selected.id}`);
      setSelected(fresh); await loadMessages(selected.id); await loadConvs();
    } catch (e: any) { setError(String(e.message || e)); }
  }

  async function act(path: string, body?: any) {
    if (!selected) return;
    setError("");
    try {
      const res = await apiPost<any>(`/conversations/${selected.id}/${path}`, body || {});
      setSelected(res); await loadMessages(selected.id); await loadConvs();
    } catch (e: any) { setError(String(e.message || e)); }
  }

  async function sendHuman() {
    if (!selected || !reply.trim()) return;
    setError("");
    try {
      await apiPost(`/conversations/${selected.id}/human-message`, { text: reply });
      setReply(""); await loadMessages(selected.id); await loadConvs();
    } catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>Inbox</h2>
      <p className="page-sub">
        AI stops sending when a human takes control. Suggested AI drafts (when enabled) appear here only — never auto-sent.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="two-col" style={{ gridTemplateColumns: "380px 1fr" }}>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Conversations</h3>
          {convs.length === 0 && <p className="muted">No conversations yet. Create one from the widget or use the test panel.</p>}
          {convs.map((c) => (
            <div key={c.id} className="msg" style={{ cursor: "pointer", outline: selected?.id === c.id ? "1px solid var(--accent)" : undefined }}
                 onClick={() => setSelected(c)}>
              <div className="who">{c.id.slice(0, 8)} · {c.state} · control: <b>{c.control}</b></div>
              <div>{c.intent || "—"} · {c.resolution_status}</div>
              {c.handoff_reason_code && <div className="muted">Handoff: {c.handoff_reason_code}</div>}
            </div>
          ))}
        </div>

        <div>
          {selected ? (
            <>
              <div className="card" style={{ marginBottom: 14 }}>
                <div className="row">
                  <span className="pill">state: {selected.state}</span>
                  <span className={`pill ${selected.control === "AI" ? "ok" : "warn"}`}>control: {selected.control}</span>
                  <span className="pill">resolution: {selected.resolution_status}</span>
                  {selected.language_detected && <span className="pill">{selected.language_detected}</span>}
                </div>
                {selected.handoff_reason_detail && <p className="muted">Last customer context: {selected.handoff_reason_detail}</p>}
                <div className="row" style={{ marginTop: 10 }}>
                  <button className="secondary" onClick={() => act("takeover")}>Take over (human)</button>
                  <button className="secondary" onClick={() => act("resume-ai")}>Resume AI</button>
                  <button className="secondary" onClick={() => act("resolve")}>Mark correctly resolved</button>
                </div>
              </div>

              <div className="card" style={{ marginBottom: 14 }}>
                {messages.length === 0 && <p className="muted">No messages yet.</p>}
                {messages.map((m) => (
                  <div key={m.id} className="msg">
                    <div className="who">{m.sender_type} · #{m.sequence_no} · {new Date(m.created_at).toLocaleTimeString()}</div>
                    <div>{m.body_text}</div>
                    {m.metadata?.citations?.length > 0 && <div className="muted">Citations: {JSON.stringify(m.metadata.citations)}</div>}
                  </div>
                ))}
              </div>

              <div className="two-col">
                <div className="card">
                  <h3 style={{ marginTop: 0 }}>Customer turn (test)</h3>
                  <textarea rows={3} value={customerText} onChange={(e) => setCustomerText(e.target.value)}
                            placeholder="e.g. What are your support hours? / I want a refund / বাংলায় সাহায্য চাই" />
                  <button style={{ marginTop: 10 }} onClick={sendCustomer}>Send as customer</button>
                  {lastTurn && <p className="muted">Outcome: {lastTurn.outcome} · intent: {lastTurn.intent} · policy: {lastTurn.policy_decision}</p>}
                </div>
                <div className="card">
                  <h3 style={{ marginTop: 0 }}>Human reply</h3>
                  <textarea rows={3} value={reply} onChange={(e) => setReply(e.target.value)}
                            placeholder="Reply as a human agent (takes control)" />
                  <button style={{ marginTop: 10 }} onClick={sendHuman}>Send as human</button>
                </div>
              </div>
            </>
          ) : <div className="card muted">Select a conversation.</div>}
        </div>
      </div>
    </>
  );
}

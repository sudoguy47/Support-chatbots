"use client";

import { useEffect, useState } from "react";
import { api, apiPost } from "@/lib/api";

const TONES = ["PROFESSIONAL", "FRIENDLY", "EMPATHETIC", "CONCISE", "FORMAL", "BRAND"];

export default function AgentsPage() {
  const [agents, setAgents] = useState<any[]>([]);
  const [kbs, setKbs] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ name: "Support Agent", engine: "NATIVE", tone: "PROFESSIONAL", instructions: "You are a helpful, honest support agent.", primary_language: "en" });
  const [selectedKbIds, setSelectedKbIds] = useState<string[]>([]);
  const [detail, setDetail] = useState<any>(null);
  const [widgetKey, setWidgetKey] = useState("");

  async function load() {
    try {
      setAgents(await api<any[]>("/agents"));
      setKbs(await api<any[]>("/knowledge/bases"));
      if (detail) setDetail(await api<any>(`/agents/${detail.id}`));
    } catch (e: any) { setError(String(e.message || e)); }
  }
  useEffect(() => { load(); }, []);

  async function createAgent() {
    setError("");
    try {
      const a = await apiPost<any>("/agents", { name: form.name, engine: form.engine, description: "" });
      const v = await apiPost<any>(`/agents/${a.id}/versions`, {
        system_instructions: form.instructions, tone: form.tone,
        primary_language: form.primary_language, supported_languages: ["en", "bn"],
        knowledge_base_ids: selectedKbIds,
        brand_tone_config: form.tone === "BRAND" ? { voice: "warm, precise, never overpromising" } : {},
      });
      const pub = await apiPost<any>(`/agents/${a.id}/publish`, {});
      setWidgetKey(pub.widget_key || "");
      setDetail(await api<any>(`/agents/${a.id}`));
      await load();
      void v;
    } catch (e: any) { setError(String(e.message || e)); }
  }

  async function publish(agentId: string) {
    try {
      const pub = await apiPost<any>(`/agents/${agentId}/publish`, {});
      setWidgetKey(pub.widget_key || "");
      setDetail(await api<any>(`/agents/${agentId}`)); await load();
    } catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>AI Agents</h2>
      <p className="page-sub">
        Engine: Native (ours), Botpress, or Voiceflow. Versions are immutable — changes create a new version;
        publishing flips the pointer. Tone and Bangla/English language support are versioned configuration.
      </p>
      {error && <p className="error">{error}</p>}
      {widgetKey && <div className="card" style={{ marginBottom: 14 }}><b>Widget key (shown once):</b> <code>{widgetKey}</code></div>}

      <div className="two-col">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Create agent + v1 + publish</h3>
          <div className="field"><label>Name</label><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div className="two-col">
            <div className="field"><label>Engine</label>
              <select value={form.engine} onChange={(e) => setForm({ ...form, engine: e.target.value })}>
                <option>NATIVE</option><option>BOTPRESS</option><option>VOICEFLOW</option>
              </select></div>
            <div className="field"><label>Tone</label>
              <select value={form.tone} onChange={(e) => setForm({ ...form, tone: e.target.value })}>
                {TONES.map((t) => <option key={t}>{t}</option>)}
              </select></div>
          </div>
          <div className="field"><label>Primary language</label>
            <select value={form.primary_language} onChange={(e) => setForm({ ...form, primary_language: e.target.value })}>
              <option value="en">English</option><option value="bn">Bangla</option>
            </select></div>
          <div className="field"><label>System instructions</label>
            <textarea rows={3} value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} /></div>
          <div className="field"><label>Knowledge bases</label>
            {kbs.length === 0 && <p className="muted">No KBs yet — create one under Knowledge.</p>}
            {kbs.map((kb) => (
              <label key={kb.id} style={{ display: "flex", gap: 8, alignItems: "center", color: "var(--text)" }}>
                <input type="checkbox" style={{ width: "auto" }} checked={selectedKbIds.includes(kb.id)}
                  onChange={(e) => setSelectedKbIds(e.target.checked ? [...selectedKbIds, kb.id] : selectedKbIds.filter((x) => x !== kb.id))} />
                {kb.name}
              </label>
            ))}
          </div>
          <button onClick={createAgent}>Create, version &amp; publish</button>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Agents</h3>
          {agents.length === 0 && <p className="muted">No agents yet.</p>}
          {agents.map((a) => (
            <div key={a.id} className="msg" onClick={() => setDetail(null)} style={{ cursor: "pointer" }}>
              <b>{a.name}</b> <span className="pill">{a.engine}</span> <span className="pill">{a.status}</span>
              <div className="row" style={{ marginTop: 6 }}>
                <button className="secondary" onClick={(e) => { e.stopPropagation(); publish(a.id); }}>Publish latest</button>
                <button className="secondary" onClick={async (e) => { e.stopPropagation(); setDetail(await api<any>(`/agents/${a.id}`)); }}>Versions</button>
              </div>
            </div>
          ))}
          {detail && (
            <div>
              <h4>Versions — {detail.name}</h4>
              {(detail.versions || []).map((v: any) => (
                <div key={v.id} className="muted">v{v.version} · tone {v.tone} · langs {(v.supported_languages || []).join(", ")} · KBs {(v.knowledge_base_ids || []).length}</div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

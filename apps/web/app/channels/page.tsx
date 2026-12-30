"use client";

import { useEffect, useState } from "react";
import { api, apiPost } from "@/lib/api";

export default function ChannelsPage() {
  const [channels, setChannels] = useState<any[]>([]);
  const [diag, setDiag] = useState<any>(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ phone_number_id: "", display_name: "WhatsApp Support", access_token: "", app_secret: "", verify_token: "", utility_template_name: "", agent_id: "" });

  async function load() {
    try {
      setChannels(await api<any[]>("/channels"));
      setDiag(await api<any>("/channels/whatsapp/diagnostics"));
    } catch (e: any) { setError(String(e.message || e)); }
  }
  useEffect(() => { load(); }, []);

  async function create() {
    setError("");
    try {
      await apiPost("/channels", {
        kind: "WHATSAPP", external_account_id: form.phone_number_id, display_name: form.display_name,
        credentials: { access_token: form.access_token, app_secret: form.app_secret, phone_number_id: form.phone_number_id, verify_token: form.verify_token },
        config: { utility_template_name: form.utility_template_name, agent_id: form.agent_id || undefined },
      });
      await load();
    } catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>Channels</h2>
      <p className="page-sub">
        WhatsApp uses the official Meta Cloud API directly. Free-form messages only inside the 24-hour
        customer-service window; outside it, only pre-approved templates mapped here — and template
        variables are filled only from verified states (never invented commitments).
        Messenger/Instagram are deferred until Meta eligibility is verified (ADR-0006).
      </p>
      {error && <p className="error">{error}</p>}

      <div className="two-col">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Connect WhatsApp Business number</h3>
          <p className="muted">Webhook URL: <code>POST /webhooks/whatsapp?phone_number_id=&lt;your-phone-number-id&gt;</code></p>
          <div className="field"><label>Phone number ID (Meta)</label><input value={form.phone_number_id} onChange={(e) => setForm({ ...form, phone_number_id: e.target.value })} /></div>
          <div className="field"><label>Display name</label><input value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></div>
          <div className="field"><label>Access token (stored encrypted, never shown back)</label><input type="password" value={form.access_token} onChange={(e) => setForm({ ...form, access_token: e.target.value })} /></div>
          <div className="field"><label>App secret (webhook HMAC)</label><input type="password" value={form.app_secret} onChange={(e) => setForm({ ...form, app_secret: e.target.value })} /></div>
          <div className="field"><label>Webhook verify token</label><input value={form.verify_token} onChange={(e) => setForm({ ...form, verify_token: e.target.value })} /></div>
          <div className="field"><label>Approved utility template (outside CSW, optional)</label><input value={form.utility_template_name} onChange={(e) => setForm({ ...form, utility_template_name: e.target.value })} placeholder="e.g. support_update" /></div>
          <div className="field"><label>Agent ID to bind</label><input value={form.agent_id} onChange={(e) => setForm({ ...form, agent_id: e.target.value })} placeholder="agent uuid" /></div>
          <button onClick={create}>Connect WhatsApp</button>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Connected channels</h3>
          {channels.length === 0 && <p className="muted">None connected.</p>}
          {channels.map((c) => (
            <div key={c.id} className="msg">
              <b>{c.kind}</b> · {c.display_name} <span className="pill">{c.status}</span>
              <div className="muted">{c.external_account_id}</div>
            </div>
          ))}
          <h3>Webhook diagnostics</h3>
          {diag ? (
            <>
              <p className="muted">Recent events (signature validity is recorded, failures are loud — never silent drops):</p>
              {(diag.recent_webhooks || []).length === 0 && <p className="muted">No webhook events yet.</p>}
              {(diag.recent_webhooks || []).map((e: any) => (
                <div key={e.id} className="muted">
                  {new Date(e.received_at).toLocaleTimeString()} · sig {String(e.signature_valid)} · {e.status} {e.error_detail}
                </div>
              ))}
            </>
          ) : <p className="muted">Diagnostics require ADMIN.</p>}
        </div>
      </div>
    </>
  );
}

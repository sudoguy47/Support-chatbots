"use client";

import { useEffect, useState } from "react";
import { api, apiPost } from "@/lib/api";

export default function SettingsPage() {
  const [org, setOrg] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);
  const [workspaces, setWorkspaces] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [invite, setInvite] = useState({ email: "", role: "SUPPORT_AGENT" });

  async function load() {
    try {
      setOrg(await api<any>("/org"));
      setMembers(await api<any[]>("/org/members"));
      setWorkspaces(await api<any[]>("/org/workspaces"));
    } catch (e: any) { setError(String(e.message || e)); }
  }
  useEffect(() => { load(); }, []);

  async function doInvite() {
    setError("");
    try { await apiPost("/org/members/invite", invite); await load(); }
    catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>Settings</h2>
      <p className="page-sub">Organization, workspaces, and members/roles (OWNER · ADMIN · SUPPORT_MANAGER · SUPPORT_AGENT · VIEWER).</p>
      {error && <p className="error">{error}</p>}
      {org && (
        <div className="card" style={{ marginBottom: 14 }}>
          <b>{org.name}</b> <span className="pill">{org.slug}</span> <span className="pill">{org.status}</span>
          <div className="muted" style={{ marginTop: 6 }}>Workspaces: {(workspaces || []).map((w: any) => w.name).join(", ") || "—"}</div>
        </div>
      )}
      <div className="card" style={{ marginBottom: 14 }}>
        <h3 style={{ marginTop: 0 }}>Invite member (ADMIN+)</h3>
        <div className="row">
          <input value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} placeholder="teammate@company.example" style={{ flex: 1 }} />
          <select value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value })} style={{ width: 220 }}>
            {["OWNER", "ADMIN", "SUPPORT_MANAGER", "SUPPORT_AGENT", "VIEWER"].map((r) => <option key={r}>{r}</option>)}
          </select>
          <button onClick={doInvite}>Invite</button>
        </div>
      </div>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Members</h3>
        <table><thead><tr><th>Email</th><th>Name</th><th>Role</th></tr></thead>
          <tbody>{members.map((m) => <tr key={m.membership_id}><td>{m.email}</td><td>{m.display_name}</td><td><span className="pill">{m.role}</span></td></tr>)}</tbody></table>
      </div>
    </>
  );
}

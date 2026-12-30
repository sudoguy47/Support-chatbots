"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiPost, setTokens } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("owner@acme.example");
  const [password, setPassword] = useState("correct-horse-battery");
  const [displayName, setDisplayName] = useState("Acme Owner");
  const [orgName, setOrgName] = useState("Acme Support");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const data = mode === "register"
        ? await apiPost<{ access_token: string; refresh_token: string }>("/auth/register",
            { email, password, display_name: displayName, organization_name: orgName })
        : await apiPost<{ access_token: string; refresh_token: string }>("/auth/login", { email, password });
      setTokens(data.access_token, data.refresh_token);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally { setBusy(false); }
  }

  return (
    <div style={{ maxWidth: 440, margin: "10vh auto" }}>
      <h2 style={{ fontSize: 28, marginBottom: 6 }}>Enterprise AI Support Platform</h2>
      <p className="page-sub">
        Trustworthy Resolution: solve what the AI is authorized to solve — safely refuse or hand over the rest.
      </p>
      <form className="card" onSubmit={submit}>
        <div className="row" style={{ marginBottom: 16 }}>
          <button type="button" className={mode === "register" ? "" : "secondary"} onClick={() => setMode("register")}>Create workspace</button>
          <button type="button" className={mode === "login" ? "" : "secondary"} onClick={() => setMode("login")}>Sign in</button>
        </div>
        {mode === "register" && (
          <>
            <div className="field"><label>Organization name</label><input value={orgName} onChange={(e) => setOrgName(e.target.value)} required /></div>
            <div className="field"><label>Your name</label><input value={displayName} onChange={(e) => setDisplayName(e.target.value)} /></div>
          </>
        )}
        <div className="field"><label>Email</label><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
        <div className="field"><label>Password</label><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} /></div>
        {error && <p className="error">{error}</p>}
        <button disabled={busy} style={{ width: "100%" }}>{busy ? "Please wait…" : mode === "register" ? "Create organization & account" : "Sign in"}</button>
        <p className="muted" style={{ marginTop: 12 }}>
          Dev note: email + JWT authentication (ADR-0005), extensible to external IdP/SSO/MFA.
        </p>
      </form>
    </div>
  );
}

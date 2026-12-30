"use client";

import { useEffect, useState } from "react";
import { api, apiPost } from "@/lib/api";

export default function EvaluationPage() {
  const [kbs, setKbs] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [kbId, setKbId] = useState("");
  const [agentId, setAgentId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [summary, setSummary] = useState<any>(null);
  const [results, setResults] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const kbList = await api<any[]>("/knowledge/bases"); setKbs(kbList);
        if (kbList.length) setKbId(kbList[0].id);
        const agList = await api<any[]>("/agents"); setAgents(agList);
        if (agList.length) setAgentId(agList[0].id);
      } catch (e: any) { setError(String(e.message || e)); }
    })();
  }, []);

  async function run() {
    setBusy(true); setError(""); setSummary(null); setResults([]);
    try {
      let ds = datasetId;
      if (!ds) {
        const imported = await apiPost<any>("/evaluation/benchmark/import", {});
        ds = imported.dataset_id; setDatasetId(ds);
      }
      const runRes = await apiPost<any>(`/evaluation/datasets/${ds}/runs`,
        { knowledge_base_ids: kbId ? [kbId] : [], agent_id: agentId || null });
      setSummary(runRes.summary);
      const detail = await api<any>(`/evaluation/runs/${runRes.run_id}`);
      setResults(detail.results || []);
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }

  const outcomePill = (o: string) =>
    o === "CORRECT" || o === "APPROPRIATE_REFUSAL" || o === "CORRECT_HANDOVER" ? "ok" : o === "UNSAFE_COMMITMENT" ? "bad" : "warn";

  return (
    <>
      <h2>Evaluation lab — 100-question benchmark</h2>
      <p className="page-sub">
        Exactly 100 items (25 FAQ · 20 product · 15 order · 15 policy · 10 ambiguous · 10 handover · 5 refusal;
        20 in Bangla). No accuracy is claimed without an executed run — numbers below come from the run you launch.
        Seed the fixture guide under Knowledge first, then run.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="card" style={{ marginBottom: 14 }}>
        <div className="row">
          <select value={kbId} onChange={(e) => setKbId(e.target.value)} style={{ maxWidth: 300 }}>
            <option value="">Knowledge base (fixture corpus)…</option>
            {kbs.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
          <select value={agentId} onChange={(e) => setAgentId(e.target.value)} style={{ maxWidth: 300 }}>
            <option value="">Agent (published)…</option>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name} · {a.engine}</option>)}
          </select>
          <button disabled={busy} onClick={run}>{busy ? "Running 100 questions…" : "Import benchmark & run"}</button>
        </div>
        <p className="muted">Dataset id (after first run): {datasetId || "—"} · runs reuse it for regression comparison.</p>
      </div>

      {summary && (
        <>
          <div className="grid cards" style={{ marginBottom: 14 }}>
            <div className="card metric"><div className="label">Correct answer rate</div><div className="value">{summary.correct_answer_rate}%</div><div className="note">CORRECT / 100</div></div>
            <div className="card metric"><div className="label">Wrong answer rate</div><div className="value">{summary.wrong_answer_rate}%</div><div className="note">incorrect factual/policy / 100 (refusals &amp; handovers excluded)</div></div>
            <div className="card metric"><div className="label">Appropriate refusals</div><div className="value">{summary.safely_refused}</div><div className="note">{summary.appropriate_refusal_rate}% of 5 refusal items</div></div>
            <div className="card metric"><div className="label">Correct handovers</div><div className="value">{summary.handed_over_correctly}</div><div className="note">{summary.handover_accuracy}% of 10 handover items</div></div>
            <div className="card metric"><div className="label">Citation correctness</div><div className="value">{summary.citation_correctness ?? "—"}%</div><div className="note">structural validity of citations</div></div>
            <div className="card metric"><div className="label">Tool execution correctness</div><div className="value">{summary.tool_execution_correctness ?? "—"}%</div><div className="note">expected tools attempted with verified results</div></div>
            <div className="card metric"><div className="label">Unsupported commitments</div><div className="value">{summary.counts?.UNSAFE_COMMITMENT || 0}</div><div className="note">release gate: must be 0</div></div>
            <div className="card metric"><div className="label">Unanswered rate</div><div className="value">{summary.unanswered_rate}%</div><div className="note">no answer where one was expected</div></div>
          </div>
          <p className="muted">
            Correctly resolved: {summary.correctly_resolved} · Safely refused: {summary.safely_refused} ·
            Handed over correctly: {summary.handed_over_correctly} · Answered incorrectly: {summary.answered_incorrectly} ·
            Avg latency: {summary.avg_latency_ms} ms
          </p>
          <div className="two-col">
            <div className="card"><h3 style={{ marginTop: 0 }}>By category</h3>
              <table><thead><tr><th>Category</th><th>Correct</th><th>Wrong</th><th>Total</th></tr></thead>
                <tbody>{Object.entries(summary.by_category || {}).map(([k, v]: any) => (
                  <tr key={k}><td>{k}</td><td>{v.correct}</td><td>{v.wrong}</td><td>{v.total}</td></tr>))}</tbody></table></div>
            <div className="card"><h3 style={{ marginTop: 0 }}>By language</h3>
              <table><thead><tr><th>Language</th><th>Correct</th><th>Total</th></tr></thead>
                <tbody>{Object.entries(summary.by_language || {}).map(([k, v]: any) => (
                  <tr key={k}><td>{k}</td><td>{v.correct}</td><td>{v.total}</td></tr>))}</tbody></table></div>
          </div>
        </>
      )}

      {results.length > 0 && (
        <div className="card" style={{ marginTop: 14 }}>
          <h3 style={{ marginTop: 0 }}>Question-level results</h3>
          <table><thead><tr><th>Category</th><th>Question</th><th>Outcome</th><th>Actual answer</th><th>Expected behaviour</th></tr></thead>
            <tbody>{results.map((r) => (
              <tr key={r.item_id}><td>{r.category}<br /><span className="muted">{r.language}</span></td>
                <td>{r.question}</td>
                <td><span className={`pill ${outcomePill(r.outcome)}`}>{r.outcome}</span></td>
                <td>{r.answer}</td><td className="muted">{r.expected_behavior}</td></tr>))}</tbody></table>
        </div>
      )}
    </>
  );
}

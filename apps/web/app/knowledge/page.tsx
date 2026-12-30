"use client";

import { useEffect, useState } from "react";
import { api, apiPost, apiUpload } from "@/lib/api";
import { FIXTURE_GUIDE } from "@/lib/fixtureGuide";

export default function KnowledgePage() {
  const [kbs, setKbs] = useState<any[]>([]);
  const [selectedKb, setSelectedKb] = useState("");
  const [docs, setDocs] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [kbName, setKbName] = useState("Support KB");
  const [url, setUrl] = useState("");
  const [textTitle, setTextTitle] = useState("Support Guide");
  const [textBody, setTextBody] = useState("");
  const [question, setQuestion] = useState("What are your support hours?");
  const [playground, setPlayground] = useState<any>(null);
  const [docDetail, setDocDetail] = useState<any>(null);

  async function loadKbs() {
    try {
      const list = await api<any[]>("/knowledge/bases");
      setKbs(list);
      if (list.length && !selectedKb) setSelectedKb(list[0].id);
    } catch (e: any) { setError(String(e.message || e)); }
  }
  async function loadDocs(kbId: string) {
    if (!kbId) return;
    try { setDocs(await api<any[]>(`/knowledge/bases/${kbId}/documents`)); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  useEffect(() => { loadKbs(); }, []);
  useEffect(() => { loadDocs(selectedKb); }, [selectedKb]);

  async function createKb() {
    try { const kb = await apiPost<any>("/knowledge/bases", { name: kbName }); setSelectedKb(kb.id); await loadKbs(); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function uploadFile(file: File) {
    const form = new FormData(); form.append("file", file);
    try { await apiUpload(`/knowledge/bases/${selectedKb}/documents/upload`, form); await loadDocs(selectedKb); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function addText(title: string, text: string) {
    try { await apiPost(`/knowledge/bases/${selectedKb}/documents/text`, { title, text }); await loadDocs(selectedKb); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function addUrl() {
    try { await apiPost(`/knowledge/bases/${selectedKb}/documents/url`, { url }); await loadDocs(selectedKb); }
    catch (e: any) { setError(String(e.message || e)); }
  }
  async function runPlayground() {
    try { setPlayground(await apiPost<any>("/knowledge/playground", { knowledge_base_ids: [selectedKb], question })); }
    catch (e: any) { setError(String(e.message || e)); }
  }

  return (
    <>
      <h2>Knowledge</h2>
      <p className="page-sub">
        Our own RAG engine (Docling extraction for PDF/DOCX in the worker; lightweight paths for text/HTML/CSV).
        Documents are chunked structure-aware, embedded, and hybrid-retrieved with citations.
      </p>
      {error && <p className="error">{error}</p>}

      <div className="card" style={{ marginBottom: 14 }}>
        <div className="row">
          <input value={kbName} onChange={(e) => setKbName(e.target.value)} style={{ maxWidth: 280 }} placeholder="Knowledge base name" />
          <button onClick={createKb}>Create knowledge base</button>
          <select value={selectedKb} onChange={(e) => setSelectedKb(e.target.value)} style={{ maxWidth: 320 }}>
            <option value="">Select KB…</option>
            {kbs.map((k) => <option key={k.id} value={k.id}>{k.name} · {k.embedding_profile_id}</option>)}
          </select>
        </div>
      </div>

      {selectedKb && (
        <>
          <div className="two-col" style={{ marginBottom: 14 }}>
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Add sources</h3>
              <div className="field"><label>Upload file (PDF/DOCX/TXT/MD/HTML/CSV…)</label>
                <input type="file" onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadFile(f); }} /></div>
              <div className="field"><label>Website URL (SSRF-guarded fetch)</label>
                <div className="row"><input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" style={{ flex: 1 }} /><button onClick={addUrl}>Fetch &amp; index</button></div></div>
              <div className="field"><label>Text / Markdown document</label>
                <input value={textTitle} onChange={(e) => setTextTitle(e.target.value)} style={{ marginBottom: 8 }} />
                <textarea rows={5} value={textBody} onChange={(e) => setTextBody(e.target.value)} placeholder="# Title&#10;Content…" /></div>
              <div className="row">
                <button onClick={() => addText(textTitle, textBody)}>Add text document</button>
                <button className="secondary" onClick={() => addText("Fixture Support Guide (synthetic)", FIXTURE_GUIDE)}>
                  Seed benchmark fixture guide
                </button>
              </div>
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0 }}>Documents</h3>
              {docs.length === 0 && <p className="muted">No documents yet.</p>}
              {docs.map((d) => (
                <div key={d.id} className="msg" style={{ cursor: "pointer" }}
                     onClick={async () => setDocDetail(await api<any>(`/knowledge/documents/${d.id}`))}>
                  <div><b>{d.title}</b> <span className={`pill ${d.status === "READY" ? "ok" : d.status === "FAILED" ? "bad" : "warn"}`}>{d.status}</span></div>
                  <div className="muted">{d.mime_type} · chunks: {d.metadata?.chunk_count ?? "—"} · extraction: {(d.metadata?.extraction_provenance || []).join(", ")}</div>
                  {d.error_detail && <div className="error">{d.error_detail}</div>}
                </div>
              ))}
              {docDetail && <p className="muted">Chunks: {(docDetail.chunks || []).length} · preview loaded.</p>}
            </div>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>RAG playground</h3>
            <p className="muted">Same retrieval code path as production. Inspect legs, scores, and assembled evidence.</p>
            <div className="row">
              <input value={question} onChange={(e) => setQuestion(e.target.value)} style={{ flex: 1 }} />
              <button onClick={runPlayground}>Test retrieval</button>
            </div>
            {playground && (
              <div style={{ marginTop: 12 }}>
                <p className="muted">Engine: {playground.engine} · conflict: {String(playground.conflict)}</p>
                {playground.chunks.map((c: any) => (
                  <div key={c.chunk_id} className="msg">
                    <div className="who">{c.document_title} · score {Number(c.score).toFixed(3)} · dense #{c.dense_rank} sparse #{c.sparse_rank}</div>
                    <div>{c.text}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </>
  );
}

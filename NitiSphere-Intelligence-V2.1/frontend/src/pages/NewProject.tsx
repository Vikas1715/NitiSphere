import { FormEvent, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { useToast } from "../components/Toast";
import { Project } from "../types";
import { fmtSize } from "../utils/format";

const SECTORS = ["Agriculture", "Banking and finance", "Consumer protection", "Education", "Energy", "Environment", "Health", "Information technology", "Labour and employment", "Telecommunications", "Transport", "Urban development", "Other"];

export function NewProject() {
  const nav = useNavigate(); const toast = useToast(); const { config } = useAuth();
  const [f, setF] = useState({ title: "", sector: "", issue: "", description: "", prompt: "", context: "", external: false });
  const [files, setFiles] = useState<File[]>([]); const [errs, setErrs] = useState<Record<string, string>>({}); const [busy, setBusy] = useState(false);
  const inp = useRef<HTMLInputElement>(null);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const addFiles = (list: FileList | null) => { if (!list) return; const arr = Array.from(list); setFiles((x) => [...x, ...arr]); };
  const maxBytes = (config?.max_upload_mb ?? 25) * 1048576;
  const allowed = config?.allowed_extensions ?? [".pdf", ".docx", ".txt", ".csv", ".xlsx"];
  const submit = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {};
    if (f.title.trim().length < 3) er.title = "Enter a project name (at least 3 characters).";
    if (f.issue.trim().length < 3) er.issue = "Describe the policy or regulatory issue.";
    for (const x of files) {
      const ext = x.name.slice(x.name.lastIndexOf(".")).toLowerCase();
      if (!allowed.includes(ext)) er.files = `"${x.name}" is not a supported type (${allowed.join(", ")}).`;
      else if (x.size > maxBytes) er.files = `"${x.name}" exceeds ${config?.max_upload_mb} MB.`;
    }
    setErrs(er); if (Object.keys(er).length) return;
    setBusy(true);
    try {
      const p = await api.post<Project>("/api/projects", { title: f.title, sector: f.sector, issue: f.issue, description: f.description, prompt: f.prompt, context: f.context, external_research_enabled: f.external });
      if (files.length) {
        const r = await api.upload<{ rejected: { filename: string; error: string }[] }>(`/api/projects/${p.id}/documents`, files);
        if (r.rejected.length) toast("error", r.rejected.map((x) => `${x.filename}: ${x.error}`).join(" | "));
      }
      toast("success", "Project created and saved."); nav(`/projects/${p.id}`);
    } catch (x: any) { setErrs({ form: x.message }); setBusy(false); }
  };
  return (
    <div className="stack" style={{ maxWidth: 860 }}>
      <div><h1>Create new project</h1><p className="muted">Provide the issue and context. You can upload more documents later.</p></div>
      {errs.form && <div className="alert error" role="alert">{errs.form}</div>}
      <form className="card stack" onSubmit={submit} noValidate>
        <label className="field">Project name<input type="text" value={f.title} onChange={set("title")} maxLength={300} />{errs.title && <div className="field-error">{errs.title}</div>}</label>
        <label className="field">Sector<select value={f.sector} onChange={set("sector")}><option value="">Select a sector</option>{SECTORS.map((s) => <option key={s}>{s}</option>)}</select>
          <span className="hint">The applicable Indian regulatory context depends on the sector and is never assumed.</span></label>
        <label className="field">Policy / regulatory issue<textarea value={f.issue} onChange={set("issue")} />{errs.issue && <div className="field-error">{errs.issue}</div>}</label>
        <label className="field">Project description <span className="hint">(optional)</span><textarea value={f.description} onChange={set("description")} /></label>
        <label className="field">Initial prompt <span className="hint">(optional: tell the agents what you want examined)</span><textarea value={f.prompt} onChange={set("prompt")} /></label>
        <label className="field">Optional context <span className="hint">(background, constraints, known stakeholders)</span><textarea value={f.context} onChange={set("context")} /></label>
        <div className="field" style={{ fontWeight: 600 }}>
          Supporting documents <span className="hint">({allowed.join(", ")}; up to {config?.max_upload_mb ?? 25} MB each)</span>
          <div className="row" style={{ marginTop: 6 }}>
            <button type="button" className="btn" onClick={() => inp.current?.click()}>Choose files...</button>
            <input ref={inp} type="file" multiple hidden accept={allowed.join(",")} onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          </div>
          {errs.files && <div className="field-error">{errs.files}</div>}
          {files.length > 0 && <ul>{files.map((x, i) => <li key={i} style={{ fontWeight: 400 }}>{x.name} <span className="muted small">({fmtSize(x.size)})</span> <button type="button" className="btn link small" onClick={() => setFiles(files.filter((_, j) => j !== i))}>remove</button></li>)}</ul>}
        </div>
        <label className="check"><input type="checkbox" checked={f.external} onChange={(e) => setF({ ...f, external: e.target.checked })} />
          <span><strong>Enable external research (optional)</strong><br /><span className="muted small">Uploaded documents always remain the primary evidence. External sources are only searched where evidence is missing, and are clearly labelled.</span></span></label>
        <div className="row"><button className="btn primary" disabled={busy}>{busy && <span className="spinner" />} Create project</button><button type="button" className="btn" onClick={() => nav(-1)} disabled={busy}>Cancel</button></div>
      </form>
    </div>
  );
}

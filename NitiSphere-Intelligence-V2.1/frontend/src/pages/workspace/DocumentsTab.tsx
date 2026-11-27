import { useRef, useState } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useToast } from "../../components/Toast";
import { EmptyState, StatusBadge } from "../../components/ui";
import { api } from "../../services/api";
import { useAuth } from "../../services/auth";
import { Doc, Project, can } from "../../types";
import { fmtDateTime, fmtSize } from "../../utils/format";
import styles from "./Workspace.module.css";

export function DocumentsTab({ project, docs, reload }: { project: Project; docs: Doc[]; reload: () => void }) {
  const { config } = useAuth(); const toast = useToast();
  const [over, setOver] = useState(false); const [busy, setBusy] = useState(false); const [del, setDel] = useState<Doc | null>(null);
  const inp = useRef<HTMLInputElement>(null);
  const editable = can(project.my_role, "editor");
  const upload = async (list: FileList | File[] | null) => {
    if (!list || !editable) return; const files = Array.from(list); if (!files.length) return;
    setBusy(true);
    try {
      const r = await api.upload<{ documents: Doc[]; rejected: { filename: string; error: string }[] }>(`/api/projects/${project.id}/documents`, files);
      if (r.documents.length) toast("success", `${r.documents.length} document(s) uploaded. Extracting text...`);
      r.rejected.forEach((x) => toast("error", `${x.filename}: ${x.error}`));
      reload();
    } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const analyse = async () => {
    try { await api.post(`/api/projects/${project.id}/analyse`); toast("info", "Document analysis started."); reload(); } catch (e: any) { toast("error", e.message); }
  };
  const remove = async () => {
    if (!del) return;
    try { await api.del(`/api/projects/${project.id}/documents/${del.id}`); toast("success", "Document deleted."); setDel(null); reload(); } catch (e: any) { toast("error", e.message); setDel(null); }
  };
  const download = (d: Doc) => api.download(`/api/projects/${project.id}/documents/${d.id}/download`, d.filename).catch((e) => toast("error", e.message));
  const extracting = docs.some((d) => ["uploaded", "extracting"].includes(d.status));
  return (
    <div className="stack">
      {editable && (
        <div className={`${styles.drop} ${over ? styles.dropOn : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
          <p><strong>Drag and drop documents here</strong> or</p>
          <button className="btn" onClick={() => inp.current?.click()} disabled={busy}>{busy && <span className="spinner" />} Choose files</button>
          <input ref={inp} type="file" multiple hidden accept={(config?.allowed_extensions ?? []).join(",")} onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
          <p className="muted small">PDF, DOCX, TXT, CSV, XLSX &middot; up to {config?.max_upload_mb ?? 25} MB each &middot; {config?.ocr_available ? "OCR for scanned PDFs is available" : "OCR for scanned PDFs is NOT available on this server"}</p>
        </div>
      )}
      <div className="card">
        <div className="row spread"><h2>Uploaded documents</h2>
          {editable && <button className="btn primary" onClick={analyse} disabled={project.analysis_status === "running" || extracting || docs.length === 0}>
            {project.analysis_status === "running" && <span className="spinner" />} Start document analysis</button>}</div>
        {project.analysis_message && <div className={`alert ${project.analysis_status === "failed" ? "error" : "info"}`}>{project.analysis_message}</div>}
        {docs.length === 0 ? <EmptyState title="No documents yet" text="Upload research papers, government reports, regulations, statistics or news articles. They are the primary evidence for every stage." /> : (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Document</th><th>Size</th><th>Extraction</th><th>Analysis</th><th>Pages</th><th>Uploaded</th><th></th></tr></thead>
            <tbody>{docs.map((d) => (
              <tr key={d.id}>
                <td><strong>{d.filename}</strong>{Object.keys(d.metadata || {}).length > 0 && <div className="muted small">{Object.entries(d.metadata).filter(([, v]) => typeof v === "string").slice(0, 3).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>}</td>
                <td>{fmtSize(d.size_bytes)}</td>
                <td><StatusBadge status={d.status} />{d.used_ocr && <span className="badge blue">OCR</span>}{d.status_message && <div className={`small ${d.status === "failed" ? "field-error" : "muted"}`}>{d.status_message}</div>}</td>
                <td><StatusBadge status={d.analysis_status} />{d.analysis_message && <div className="small muted">{d.analysis_message}</div>}</td>
                <td>{d.page_count ?? "n/a"}</td><td>{fmtDateTime(d.created_at)}</td>
                <td className="row"><button className="btn sm" onClick={() => download(d)}>Download</button>{editable && <button className="btn sm danger" onClick={() => setDel(d)}>Delete</button>}</td>
              </tr>))}</tbody>
          </table></div>
        )}
      </div>
      <ConfirmDialog open={!!del} title="Delete document?" danger confirmLabel="Delete" onConfirm={remove} onCancel={() => setDel(null)}>
        <strong>{del?.filename}</strong> and its extracted evidence will be permanently removed. Existing agent outputs that cited it keep their text but the source link will be lost.
      </ConfirmDialog>
    </div>
  );
}

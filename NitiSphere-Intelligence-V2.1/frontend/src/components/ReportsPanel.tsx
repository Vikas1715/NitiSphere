import { useEffect, useState } from "react";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { Report, ReportSection } from "../types";
import { fmtDateTime, parseBody } from "../utils/format";
import { useToast } from "./Toast";
import { EmptyState, ErrorBox, PageLoading, StatusBadge } from "./ui";
import styles from "./ReportsPanel.module.css";

export function ReportBody({ s }: { s: ReportSection }) {
  const blocks = parseBody(s.body);
  const out: JSX.Element[] = []; let bullets: string[] = [];
  const flush = () => { if (bullets.length) { out.push(<ul key={`u${out.length}`}>{bullets.map((b, i) => <li key={i}>{b}</li>)}</ul>); bullets = []; } };
  blocks.forEach((b, i) => {
    if (b.kind === "b") { bullets.push(b.text); return; }
    flush();
    out.push(b.kind === "h" ? <h4 key={i}>{b.text}</h4> : <p key={i}>{b.text}</p>);
  });
  flush();
  return (
    <>
      {out}
      {s.tables?.map((t, i) => (
        <div key={i} className="table-wrap" style={{ margin: "0.75rem 0" }}>
          <table className="table"><caption className="small muted" style={{ textAlign: "left", padding: 4 }}>{t.caption}</caption>
            <thead><tr>{t.columns.map((c, j) => <th key={j}>{c}</th>)}</tr></thead>
            <tbody>{t.rows.map((r, j) => <tr key={j}>{t.columns.map((_, k) => <td key={k}>{r[k] ?? ""}</td>)}</tr>)}</tbody></table>
        </div>
      ))}
    </>
  );
}

export function ReportsPanel({ projectId, canEdit, canReview = false }: { projectId: string; canEdit: boolean; canReview?: boolean }) {
  const toast = useToast();
  const list = useAsync(() => api.get<Report[]>(`/api/projects/${projectId}/reports`), [projectId]);
  const [sel, setSel] = useState<string | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [edit, setEdit] = useState<ReportSection[] | null>(null);
  const [busy, setBusy] = useState(false); const [loadingR, setLoadingR] = useState(false);

  useEffect(() => { if (!sel && list.data?.length) setSel(list.data[0].id); }, [list.data, sel]);
  useEffect(() => {
    if (!sel) { setReport(null); return; }
    setLoadingR(true); setEdit(null);
    api.get<Report>(`/api/projects/${projectId}/reports/${sel}`).then(setReport).catch((e) => toast("error", e.message)).finally(() => setLoadingR(false));
  }, [sel, projectId]); // eslint-disable-line

  const generate = async () => {
    setBusy(true);
    try { const r = await api.post<Report>(`/api/projects/${projectId}/reports`, {}); await list.reload(true); setSel(r.id); toast("success", `Report version ${r.version} generated.`); }
    catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const setReview = async (status: string) => {
    if (!report) return;
    try { const r = await api.patch<Report>(`/api/projects/${projectId}/reports/${report.id}/review-status`, { status }); setReport({ ...report, review_status: r.review_status }); list.reload(true); toast("success", `Report marked ${status.replace("_", " ")}.`); }
    catch (e: any) { toast("error", e.message); }
  };
  const save = async () => {
    if (!report || !edit) return; setBusy(true);
    try { const r = await api.put<Report>(`/api/projects/${projectId}/reports/${report.id}`, { sections: edit, base_version: report.version }); await list.reload(true); setSel(r.id); setReport(r); setEdit(null); toast("success", `Saved as version ${r.version}.`); }
    catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const dl = async (fmt: "pdf" | "docx") => {
    if (!report) return;
    try { await api.download(`/api/projects/${projectId}/reports/${report.id}/download?format=${fmt}`, `report_v${report.version}.${fmt}`); }
    catch (e: any) { toast("error", e.message); }
  };

  if (list.loading) return <PageLoading />;
  if (list.error) return <ErrorBox message={list.error} onRetry={list.reload} />;
  return (
    <div className={styles.layout}>
      <div className="card">
        <h3>Report versions</h3>
        {canEdit && <button className="btn primary" onClick={generate} disabled={busy} style={{ width: "100%", justifyContent: "center", marginBottom: 12 }}>{busy && <span className="spinner" />} Generate new report</button>}
        {!list.data?.length ? <p className="muted small">No reports yet. Generate one from the current stage outputs.</p> :
          <ul className={styles.versions}>{list.data.map((r) => (
            <li key={r.id}><button className={`${styles.ver} ${sel === r.id ? styles.sel : ""}`} onClick={() => setSel(r.id)}>
              <strong>Version {r.version}</strong> {r.is_mock && <span className="badge mock">MOCK</span>}<br /><span className="muted small">{fmtDateTime(r.created_at)}<br />{r.note}</span></button></li>))}</ul>}
      </div>
      <div className="card">
        {!sel ? <EmptyState title="No report selected" text="Generate a report to preview, edit and export it." /> : loadingR || !report?.content ? <PageLoading /> : (
          <>
            <div className="row spread">
              <div><h2>{report.content.title}</h2><span className="muted small">Version {report.version} &middot; {fmtDateTime(report.created_at)}</span> <StatusBadge status={report.review_status} /></div>
              <div className="row">
                {canEdit && !edit && <button className="btn" onClick={() => setEdit(JSON.parse(JSON.stringify(report.content!.sections)))}>Edit</button>}
                {edit && <><button className="btn primary" onClick={save} disabled={busy}>{busy && <span className="spinner" />} Save as new version</button><button className="btn" onClick={() => setEdit(null)}>Cancel</button></>}
                {canEdit && !edit && report.review_status === "draft" && <button className="btn" onClick={() => setReview("in_review")}>Send for review</button>}
                {canReview && !edit && report.review_status === "in_review" && <><button className="btn" onClick={() => setReview("changes_requested")}>Request changes</button><button className="btn primary" onClick={() => setReview("approved")}>Approve report</button></>}
                <button className="btn dark" onClick={() => dl("pdf")}>Download PDF</button>
                <button className="btn dark" onClick={() => dl("docx")}>Download Word</button>
              </div>
            </div>
            {report.content.notice && <div className="alert warn" style={{ marginTop: 12 }}><strong>{report.content.notice}</strong></div>}
            <div className="alert info" style={{ marginTop: 12 }}>AI-assisted draft. Review, edit and validate before finalising. Editing saves a new version; earlier versions are preserved.</div>
            {(edit ?? report.content.sections).map((s, i) => (
              <section key={s.id} className={styles.section}>
                <h3 className={styles.h3}>{s.id.slice(1)}. {s.title}</h3>
                {edit ? (
                  <>
                    <textarea value={edit[i].body} style={{ minHeight: 180, fontFamily: "inherit" }} aria-label={`Edit ${s.title}`} onChange={(e) => { const n = [...edit]; n[i] = { ...n[i], body: e.target.value }; setEdit(n); }} />
                    <div className="muted small">Format: blank line = new paragraph, "- " = bullet, "### " = sub-heading. Tables are edited in the source stage and regenerated.</div>
                  </>
                ) : <ReportBody s={s} />}
              </section>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

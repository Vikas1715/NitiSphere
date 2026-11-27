import { useState } from "react";
import { useToast } from "../../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { Evidence, Project, STAGES, STAGE_LABELS, can } from "../../types";

export function EvidenceTab({ project, reload }: { project: Project; reload: () => void }) {
  const toast = useToast();
  const [stage, setStage] = useState(""); const [src, setSrc] = useState(""); const [kind, setKind] = useState(""); const [busy, setBusy] = useState(false);
  const { data, error, loading, reload: rl } = useAsync(() => {
    const p = new URLSearchParams(); if (stage) p.set("stage", stage); if (src) p.set("source_type", src); if (kind) p.set("kind", kind);
    return api.get<Evidence[]>(`/api/projects/${project.id}/evidence?${p}`);
  }, [project.id, project.analysis_status, stage, src, kind]);
  const research = async () => {
    setBusy(true);
    try { const r = await api.post<{ message: string }>(`/api/projects/${project.id}/external-research`, {}); toast("info", r.message); rl(true); reload(); } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const byId = Object.fromEntries((data || []).map((e) => [e.id, e]));
  return (
    <div className="stack">
      <div className="card row">
        <select value={stage} onChange={(e) => setStage(e.target.value)} style={{ maxWidth: 170, marginTop: 0 }} aria-label="Stage"><option value="">All stages</option>{STAGES.map((s) => <option key={s} value={s}>{STAGE_LABELS[s]}</option>)}</select>
        <select value={src} onChange={(e) => setSrc(e.target.value)} style={{ maxWidth: 200, marginTop: 0 }} aria-label="Source"><option value="">All sources</option><option value="uploaded">Uploaded documents</option><option value="external">External research</option></select>
        <select value={kind} onChange={(e) => setKind(e.target.value)} style={{ maxWidth: 170, marginTop: 0 }} aria-label="Type"><option value="">All types</option><option value="fact">Facts</option><option value="finding">Findings</option><option value="statistic">Statistics</option><option value="gap">Gaps</option><option value="conflict">Conflicts</option></select>
        {project.external_research_enabled && can(project.my_role, "editor") && <button className="btn" onClick={research} disabled={busy}>{busy && <span className="spinner" />} Run external research for gaps</button>}
      </div>
      {!project.external_research_enabled && <div className="alert info small">External research is off: only uploaded documents are used. Enable it in the Overview tab if uploaded evidence is insufficient.</div>}
      {loading ? <PageLoading /> : error ? <ErrorBox message={error} onRetry={rl} /> : !data?.length ? (
        <EmptyState title="The evidence library is empty" text="Upload documents and choose 'Start document analysis'. Extracted facts, statistics, gaps and conflicts will appear here with their sources." />
      ) : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Stage</th><th>Type</th><th>Evidence</th><th>Source</th></tr></thead>
          <tbody>{data.map((e) => (
            <tr key={e.id} style={e.kind === "conflict" ? { background: "#fff4e5" } : e.kind === "gap" ? { background: "#fffbd0" } : undefined}>
              <td>{STAGE_LABELS[e.stage]}</td>
              <td><span className={`badge ${e.kind === "conflict" ? "red" : e.kind === "gap" ? "yellow" : ""}`}>{e.kind}</span>{e.is_mock && <span className="badge mock">MOCK</span>}</td>
              <td>{e.text}{e.kind === "conflict" && e.related_ids.length > 0 && <div className="small muted">Between: {e.related_ids.map((i) => byId[i]?.text?.slice(0, 60) ?? "(filtered out)").join(" ⟷ ")}</div>}</td>
              <td className="small">{e.source_type === "external" ? (
                <><span className="badge blue">EXTERNAL</span><br />{e.source_url ? <a href={e.source_url} target="_blank" rel="noreferrer noopener">{e.source_title || e.source_url}</a> : e.source_title}<br />{e.source_org} {e.source_date && `· ${e.source_date}`}</>
              ) : e.document_name ? <>{e.document_name}<br />{e.page_ref ? `Page ${e.page_ref}` : e.section || "Page not available"}</> : <span className="muted">{e.source_title}</span>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useToast } from "../../components/Toast";
import { EmptyState, PageLoading, StatusBadge } from "../../components/ui";
import { HelpLink } from "../../components/HelpLink";
import { Modal } from "../../components/Modal";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { Output, Project, Run, STAGES, STAGE_LABELS, STAGE_STATUS_LABELS, Stage, StageContent, can } from "../../types";
import { fmtDateTime } from "../../utils/format";
import { CommentsPanel } from "./CommentsPanel";
import styles from "./Workspace.module.css";

const BASIS: Record<string, string> = {
  uploaded_evidence: "Uploaded evidence", external_evidence: "External source", methodological_guidance: "Methodological guidance (general)",
  indian_regulatory_reference: "Indian regulatory reference", ai_analysis: "AI-generated analysis", assumption: "Assumption",
};
interface AgentInfo { stage: Stage; name: string; purpose: string; responsibilities: string[]; sections: { key: string; title: string }[] }

export function StagesTab({ project, runs, reload, initialStage }: { project: Project; runs: { active: boolean; latest: Record<string, Run> } | null; reload: () => void; initialStage: string | null }) {
  const [stage, setStage] = useState<Stage>((STAGES.includes(initialStage as Stage) ? initialStage : project.current_stage) as Stage);
  const agents = useAsync(() => api.get<AgentInfo[]>(`/api/projects/${project.id}/agents`), [project.id]);
  const outputs = useAsync(() => api.get<Record<string, Output>>(`/api/projects/${project.id}/outputs`), [project.id, project.stages_completed, runs?.active, project.updated_at]);
  const prog = Object.fromEntries(project.stages.map((s) => [s.stage, s]));
  return (
    <div className={styles.stageLayout}>
      <nav className={styles.stageNav} aria-label="RIA stages">
        {STAGES.map((s, i) => (
          <button key={s} className={`${styles.stageBtn} ${stage === s ? styles.stageSel : ""}`} onClick={() => setStage(s)}>
            <span className={styles.num}>{i + 1}</span><span style={{ flex: 1 }}>{STAGE_LABELS[s]}</span>
            <span className={`badge ${{ approved: "green", completed: "blue", needs_review: "yellow", running: "black", queued: "yellow", failed: "red", not_started: "" }[prog[s].status]}`} title={STAGE_STATUS_LABELS[prog[s].status]}>{{ approved: "✓", completed: "●", needs_review: "!", running: "…", queued: "…", failed: "✕", not_started: "–" }[prog[s].status]}</span>
          </button>))}
      </nav>
      {agents.loading || outputs.loading ? <PageLoading /> : (
        <AgentView key={stage} project={project} stage={stage} agent={agents.data?.find((a) => a.stage === stage)} output={outputs.data?.[stage] ?? null} run={runs?.latest[stage]} running={!!runs?.active} reload={() => { reload(); outputs.reload(true); }} />
      )}
    </div>
  );
}

function AgentView({ project, stage, agent, output, run, running, reload }: { project: Project; stage: Stage; agent?: AgentInfo; output: Output | null; run?: Run; running: boolean; reload: () => void }) {
  const toast = useToast(); const role = project.my_role; const editor = can(role, "editor");
  const [instr, setInstr] = useState(""); const [edit, setEdit] = useState<StageContent | null>(null); const [saving, setSaving] = useState(false);
  const [confirm, setConfirm] = useState(false); const [showVer, setShowVer] = useState(false);
  const versions = useAsync(() => (showVer ? api.get<Output[]>(`/api/projects/${project.id}/outputs/${stage}/versions`) : Promise.resolve([])), [showVer, output?.id]);
  const [viewVer, setViewVer] = useState<Output | null>(null);
  const [note, setNote] = useState<string | null>(null); const [ask, setAsk] = useState(false); const [askMsg, setAskMsg] = useState("");
  useEffect(() => setViewVer(null), [output?.id]);
  const shown = viewVer ?? output; const c: StageContent | undefined = shown?.content;
  const refs = Object.fromEntries((c?.references || []).map((r) => [r.code, r]));
  const prog = project.stages.find((s) => s.stage === stage)!;
  const approved = output?.review_status === "approved";

  const start = async (overwrite: boolean) => {
    setConfirm(false);
    try { await api.post(`/api/projects/${project.id}/runs`, { stages: [stage], instructions: instr, overwrite_approved: overwrite }); toast("info", `${STAGE_LABELS[stage]} agent started.`); reload(); } catch (e: any) { toast("error", e.message); }
  };
  const setStatus = async (status: string, noteText = "") => {
    try { await api.patch(`/api/projects/${project.id}/outputs/${stage}/review-status`, { status, note: noteText }); setNote(null); toast("success", status === "approved" ? `${STAGE_LABELS[stage]} approved.` : "Changes requested. The author was notified."); reload(); } catch (e: any) { toast("error", e.message); }
  };
  const requestReview = async () => {
    try { const r = await api.post<{ requested: number }>(`/api/projects/${project.id}/outputs/${stage}/request-review`, { message: askMsg }); setAsk(false); setAskMsg(""); toast("success", `Review requested from ${r.requested} reviewer${r.requested === 1 ? "" : "s"}.`); reload(); } catch (e: any) { toast("error", e.message); }
  };
  const save = async () => {
    if (!edit) return; setSaving(true);
    try { await api.put(`/api/projects/${project.id}/outputs/${stage}`, { content: edit, base_version: output?.version }); toast("success", "Saved as a new version."); setEdit(null); reload(); } catch (e: any) { toast("error", e.message); } finally { setSaving(false); }
  };
  const lines = (a: string[]) => a.join("\n");
  const fromLines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
  const upd = (fn: (d: StageContent) => void) => { const d = JSON.parse(JSON.stringify(edit)); fn(d); setEdit(d); };

  return (
    <div className="stack">
      <div className="card accent">
        <div className="row spread">
          <div><h2>{agent?.name ?? STAGE_LABELS[stage] + " Agent"}</h2><p className="muted">{agent?.purpose}</p></div>
          <div className="row"><StatusBadge status={prog.status} mock={prog.is_mock} />{output && <span className="badge">v{output.version}{output.source === "human_edit" ? " · edited" : ""}</span>}</div>
        </div>
        {run && <p className="muted small">Last run: {run.status}{run.provider ? ` via ${run.provider}${run.model ? ` / ${run.model}` : ""}` : ""} {run.finished_at && `· ${fmtDateTime(run.finished_at)}`}</p>}
        {run && ["failed", "skipped"].includes(run.status) && run.message && <div className={`alert ${run.status === "failed" ? "error" : "warn"}`}>{run.message}</div>}
        <details><summary className="small">Responsibilities and input context</summary>
          <ul className="small">{agent?.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
          <p className="small muted"><strong>Input:</strong> project issue and context, evidence library items classified to this stage plus retrieved source excerpts, summaries of earlier stages, and your instructions below. External research: {project.external_research_enabled ? "enabled" : "off"}.</p>
          {run?.instructions && <p className="small muted"><strong>Instructions used last run:</strong> {run.instructions}</p>}
        </details>
        {editor && (
          <div className="stack" style={{ marginTop: 12 }}>
            <label className="field" style={{ marginBottom: 0 }}>Additional information or instructions for this stage<textarea value={instr} onChange={(e) => setInstr(e.target.value)} style={{ minHeight: 60 }} /></label>
            <div className="row">
              <button className="btn primary" disabled={running} onClick={() => (approved ? setConfirm(true) : start(false))}>{running && <span className="spinner" />} {output ? "Rerun stage" : "Run stage"}</button>
              {output && !edit && !viewVer && <button className="btn" onClick={() => setEdit(JSON.parse(JSON.stringify(output.content)))}>Edit output</button>}
              {output && <button className="btn" onClick={() => setShowVer(!showVer)}>Version history</button>}
            </div>
          </div>)}
        {output && (
          <div className="row" style={{ marginTop: 12 }}>
            {editor && output.review_status !== "in_review" && output.review_status !== "approved" && <button className="btn" onClick={() => setAsk(true)}>Request review</button>}
            {(can(role, "owner") || role === "reviewer") && <>
              <button className="btn primary" disabled={output.review_status === "approved"} onClick={() => setStatus("approved")}>Approve</button>
              <button className="btn" disabled={output.review_status === "changes_requested"} onClick={() => setNote("")}>Request changes</button></>}
            {output.review_status === "changes_requested" && output.review_note && <span className="small"><strong>Changes requested:</strong> {output.review_note}</span>}
            <HelpLink topic="approve-output" label="About approval" />
          </div>)}
        <Modal open={note !== null} title="Request changes" onClose={() => setNote(null)}>
          <label className="field">What needs to change?<textarea value={note ?? ""} onChange={(e) => setNote(e.target.value)} placeholder="Be specific so the author knows what to fix" /></label>
          <div className="row" style={{ justifyContent: "flex-end" }}><button className="btn" onClick={() => setNote(null)}>Cancel</button><button className="btn primary" disabled={!note?.trim()} onClick={() => setStatus("changes_requested", note ?? "")}>Send</button></div>
        </Modal>
        <Modal open={ask} title="Request review" onClose={() => setAsk(false)}>
          <p className="muted small">All reviewers on this project are notified. Add a message if you like.</p>
          <label className="field">Message (optional)<textarea value={askMsg} onChange={(e) => setAskMsg(e.target.value)} style={{ minHeight: 60 }} /></label>
          <div className="row" style={{ justifyContent: "flex-end" }}><button className="btn" onClick={() => setAsk(false)}>Cancel</button><button className="btn primary" onClick={requestReview}>Request review</button></div>
        </Modal>
        {showVer && (
          <div className="table-wrap" style={{ marginTop: 12 }}><table className="table"><thead><tr><th>Version</th><th>Source</th><th>Status</th><th>Created</th><th></th></tr></thead>
            <tbody>{(versions.data || []).map((v) => <tr key={v.id}><td>v{v.version}{v.is_current && " (current)"}</td><td>{v.source === "human_edit" ? "Human edit" : "AI"}{v.is_mock && " · MOCK"}</td><td>{v.review_status}</td><td>{fmtDateTime(v.created_at)}</td><td><button className="btn sm" onClick={() => setViewVer(v.is_current ? null : v)}>View</button></td></tr>)}</tbody></table></div>)}
      </div>

      {!c ? (
        prog.status === "running" ? <PageLoading label="Agent is working..." /> : <EmptyState title={`No ${STAGE_LABELS[stage]} output yet`} text={editor ? "Run this stage to generate analysis from your evidence." : "This stage has not been run."} />
      ) : (
        <>
          {viewVer && <div className="alert warn">Viewing historical version v{viewVer.version}. <button className="btn link" onClick={() => setViewVer(null)}>Back to current</button></div>}
          {c.meta?.notice && <div className={`alert ${c.meta.is_mock ? "warn" : "info"}`}><strong>{c.meta.is_mock ? "MOCK OUTPUT. " : ""}</strong>{c.meta.notice}</div>}
          <div className="card stack">
            <h3>Stage summary</h3>
            {edit ? <textarea value={edit.summary} onChange={(e) => upd((d) => { d.summary = e.target.value; })} aria-label="Summary" /> : <p className="prose"><span style={{ whiteSpace: "pre-wrap" }}>{c.summary}</span></p>}
          </div>
          {(edit ?? c).sections.map((s, si) => (
            <div className="card stack" key={s.key}>
              <h3>{s.title}</h3>
              {edit ? <textarea value={edit.sections[si].content} onChange={(e) => upd((d) => { d.sections[si].content = e.target.value; })} aria-label={`${s.title} narrative`} /> : s.content && <p style={{ whiteSpace: "pre-wrap" }}>{s.content}</p>}
              {s.findings.map((f, fi) => (
                <div key={fi} className={`${styles.finding} ${styles[f.basis] || ""}`}>
                  {edit ? <textarea value={edit.sections[si].findings[fi].text} onChange={(e) => upd((d) => { d.sections[si].findings[fi].text = e.target.value; })} style={{ minHeight: 60 }} aria-label="Finding" /> : <div>{f.text}</div>}
                  <div className={styles.refs}>
                    <span className="badge">{BASIS[f.basis] ?? f.basis}</span>{" "}{f.needs_verification && <span className="badge red">Needs expert verification</span>}{" "}
                    {f.evidence.length > 0 ? f.evidence.map((e) => <span key={e} title={refs[e]?.label}>[{e}: {refs[e]?.label ?? "source"}] </span>) : f.basis !== "assumption" && f.basis !== "methodological_guidance" ? <span className="muted">No source cited</span> : null}
                  </div>
                </div>))}
              {s.table && s.table.rows.length > 0 && (
                <div className="table-wrap"><table className="table"><thead><tr>{s.table.columns.map((h) => <th key={h}>{h}</th>)}</tr></thead>
                  <tbody>{s.table.rows.map((r, i) => <tr key={i}>{s.table!.columns.map((_, k) => <td key={k}>{r[k]}</td>)}</tr>)}</tbody></table></div>)}
            </div>))}
          <div className={styles.cols}>
            {([["assumptions", "Assumptions"], ["information_gaps", "Information gaps"], ["unsupported_statements", "Unsupported statements to review"], ["recommendations", "Recommendations / next steps"]] as const).map(([k, label]) => (
              <div className="card" key={k}><h3>{label}</h3>
                {edit ? <textarea value={lines(edit[k])} onChange={(e) => upd((d) => { d[k] = fromLines(e.target.value); })} aria-label={label} /> : c[k].length ? <ul>{c[k].map((x, i) => <li key={i}>{x}</li>)}</ul> : <p className="muted small">None recorded.</p>}
              </div>))}
          </div>
          {c.regulatory_references?.length > 0 && <div className="card"><h3>Regulatory references (expert verification required)</h3><ul>{c.regulatory_references.map((r, i) => <li key={i}>{r.title} {r.authority && `· ${r.authority}`} {r.date && `· ${r.date}`} {r.section && `· ${r.section}`} <span className="badge red">Unverified</span></li>)}</ul></div>}
          {c.references?.length > 0 && <div className="card"><h3>Evidence references used</h3><ul className="small">{c.references.map((r) => <li key={r.code}><strong>{r.code}</strong> · {r.label} {r.source_type === "external" ? <span className="badge blue">EXTERNAL</span> : <span className="badge">Uploaded</span>}{r.url && <> · <a href={r.url} target="_blank" rel="noreferrer noopener">link</a></>}</li>)}</ul></div>}
          {edit && <div className="row"><button className="btn primary" onClick={save} disabled={saving}>{saving && <span className="spinner" />} Save as new version</button><button className="btn" onClick={() => setEdit(null)}>Discard changes</button></div>}
        </>
      )}
      <div className="card"><h3>Review comments: {STAGE_LABELS[stage]}</h3><p className="muted small">Type @ to notify a team member.</p><CommentsPanel projectId={project.id} role={role} targetType="stage" targetId={stage} /></div>
      <ConfirmDialog open={confirm} title="This stage is approved" confirmLabel="Overwrite with new draft" onConfirm={() => start(true)} onCancel={() => setConfirm(false)}>
        Re-running creates a new draft version. The approved version is kept in the version history and is not deleted.
      </ConfirmDialog>
    </div>
  );
}

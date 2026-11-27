import { useState } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useToast } from "../../components/Toast";
import { ProgressBar, StatusBadge } from "../../components/ui";
import { HelpLink } from "../../components/HelpLink";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { Doc, Output, Project, Run, STAGE_LABELS, can } from "../../types";

interface Props { project: Project; docs: Doc[]; runs: { active: boolean; latest: Record<string, Run> } | null; reload: () => void; goto: (t: string) => void; onDeleted: () => void }

export function OverviewTab({ project, docs, runs, reload, goto, onDeleted }: Props) {
  const toast = useToast(); const editable = can(project.my_role, "editor");
  const [f, setF] = useState({ title: project.title, sector: project.sector, issue: project.issue, description: project.description ?? "", prompt: project.prompt ?? "", context: project.context ?? "", external: project.external_research_enabled });
  const [saving, setSaving] = useState(false); const [instr, setInstr] = useState(""); const [confirmRun, setConfirmRun] = useState(false); const [del, setDel] = useState(false);
  const orch = useAsync(() => api.get<Record<string, Output>>(`/api/projects/${project.id}/outputs`).then((o) => o.orchestrator || null), [project.id, project.stages_completed, runs?.active]);
  const dirty = f.title !== project.title || f.sector !== project.sector || f.issue !== project.issue || f.description !== (project.description ?? "") || f.prompt !== (project.prompt ?? "") || f.context !== (project.context ?? "") || f.external !== project.external_research_enabled;
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    setSaving(true);
    try { await api.patch(`/api/projects/${project.id}`, { title: f.title, sector: f.sector, issue: f.issue, description: f.description, prompt: f.prompt, context: f.context, external_research_enabled: f.external }); toast("success", "Project saved."); reload(); } catch (e: any) { toast("error", e.message); } finally { setSaving(false); }
  };
  const hasApproved = project.stages.some((s) => s.status === "approved");
  const run = async (overwrite: boolean) => {
    setConfirmRun(false);
    try {
      const r = await api.post<{ warning: string | null }>(`/api/projects/${project.id}/runs`, { instructions: instr, overwrite_approved: overwrite });
      toast("info", "Six-stage assessment started."); if (r.warning) toast("info", r.warning); reload();
    } catch (e: any) { toast("error", e.message); }
  };
  const remove = async () => { try { await api.del(`/api/projects/${project.id}?confirm_title=${encodeURIComponent(project.title)}`); toast("success", "Project deleted."); onDeleted(); } catch (e: any) { toast("error", e.message); setDel(false); } };
  const o = orch.data?.content;
  const analysed = docs.filter((d) => d.analysis_status === "done").length;
  return (
    <div className="stack">
      <div className="grid grid-2">
        <div className="card accent stack">
          <h2>Run the assessment</h2>
          <p className="muted small">Documents: {docs.length} uploaded, {analysed} analysed. {docs.length === 0 && "Upload documents first for evidence-based outputs. "}{project.analysis_status === "not_started" && docs.length > 0 && "Run document analysis in the Documents tab before the agents."}</p>
          {project.analysis_status === "failed" && <div className="alert error small">{project.analysis_message}</div>}
          <label className="field" style={{ marginBottom: 0 }}>Optional instructions for the agents<textarea value={instr} onChange={(e) => setInstr(e.target.value)} disabled={!editable} placeholder="e.g. Focus on small enterprises; compare against the no-intervention option" /></label>
          <div className="row">
            <button className="btn primary" disabled={!editable || runs?.active} onClick={() => (hasApproved ? setConfirmRun(true) : run(false))}>{runs?.active && <span className="spinner" />} Run all six stages</button>
            <button className="btn" onClick={() => goto("stages")}>Open stage view</button>
            <button className="btn" onClick={() => goto("documents")}>Documents</button>
          </div>
          <p className="muted small">The orchestrator runs Rationale, Objective, Appraisal, Monitoring, Evaluation, Feedback in order, then consolidates. Approved outputs are never overwritten silently.</p>
        </div>
        <div className="card stack">
          <div className="row spread"><h2>Stage progress</h2><HelpLink topic="six-stages" label="Help" /></div>
          {project.stages.map((s) => (
            <div className="row spread" key={s.stage}><span>{STAGE_LABELS[s.stage]}{s.edited && <span className="muted small"> (edited)</span>}</span>
              <span className="row"><StatusBadge status={s.status} mock={s.is_mock} /></span></div>))}
          <ProgressBar label="Execution: stages generated" value={project.progress.execution_percent} />
          <ProgressBar label="Review: stages reviewed" value={project.progress.review_percent} tone="blue" />
          <ProgressBar label="Approval: stages approved" value={project.progress.approval_percent} tone="green" />
        </div>
      </div>
      {o && (
        <div className="card stack">
          <h2>Orchestrator: consolidation and work plan</h2>
          {o.meta?.is_mock && <div className="alert warn">MOCK output. Not evidence-based.</div>}
          {o.note && <div className="alert info small">{o.note}</div>}
          {o.narrative && <p>{o.narrative}</p>}
          {o.inconsistencies?.length > 0 && <div><h3>Inconsistencies and checks</h3><ul>{o.inconsistencies.map((i: string, k: number) => <li key={k}>{i}</li>)}</ul></div>}
          <h3>RIA work plan (indicative)</h3>
          <div className="table-wrap"><table className="table"><thead><tr><th>Activity</th><th>Description</th><th>Responsible (role)</th><th>Deliverable</th><th>Timeline</th><th>Dependencies</th><th>Required information</th></tr></thead>
            <tbody>{o.work_plan.map((w: any, i: number) => <tr key={i}><td><strong>{w.activity}</strong></td><td>{w.description}</td><td>{w.responsible_role}</td><td>{w.deliverable}</td><td>{w.timeline}</td><td>{w.dependencies}</td><td>{w.required_information}</td></tr>)}</tbody></table></div>
        </div>
      )}
      <div className="card stack">
        <h2>Project details</h2>
        <div className="grid grid-2">
          <label className="field">Project name<input type="text" value={f.title} onChange={set("title")} disabled={!editable} /></label>
          <label className="field">Sector<input type="text" value={f.sector} onChange={set("sector")} disabled={!editable} /></label>
        </div>
        <label className="field">Policy / regulatory issue<textarea value={f.issue} onChange={set("issue")} disabled={!editable} /></label>
        <label className="field">Description<textarea value={f.description} onChange={set("description")} disabled={!editable} /></label>
        <div className="grid grid-2">
          <label className="field">Initial prompt<textarea value={f.prompt} onChange={set("prompt")} disabled={!editable} /></label>
          <label className="field">Optional context<textarea value={f.context} onChange={set("context")} disabled={!editable} /></label>
        </div>
        <label className="check"><input type="checkbox" checked={f.external} disabled={!editable} onChange={(e) => setF({ ...f, external: e.target.checked })} /><span>Enable external research (uploaded documents remain primary; external items are labelled)</span></label>
        {editable && <div><button className="btn primary" onClick={save} disabled={!dirty || saving}>{saving && <span className="spinner" />} Save changes</button></div>}
      </div>
      <div className="card row spread"><div><h2>Project history</h2><p className="muted small" style={{ margin: 0 }}>A readable timeline of uploads, runs, reviews, comments and team changes.</p></div><button className="btn" onClick={() => goto("activity")}>Open activity</button></div>
      {can(project.my_role, "owner") && (
        <div className="card" style={{ borderTopColor: "#c62828" }}><h3>Danger zone</h3><p className="muted small">Permanently deletes this project, its documents, evidence, outputs, reports and comments. This cannot be undone.</p>
          <button className="btn danger" onClick={() => setDel(true)}>Delete project</button></div>
      )}
      <ConfirmDialog open={confirmRun} title="Approved stages exist" confirmLabel="Re-run and overwrite" onConfirm={() => run(true)} onCancel={() => setConfirmRun(false)}>
        Some stage outputs are approved. By default they are skipped. Choosing to overwrite creates a new draft version; the approved version stays in the version history.
        <div className="row" style={{ marginTop: 8 }}><button className="btn sm" onClick={() => run(false)}>Run, but skip approved stages</button></div>
      </ConfirmDialog>
      <ConfirmDialog open={del} title="Delete this project?" danger requireText={project.title} confirmLabel="Delete permanently" onConfirm={remove} onCancel={() => setDel(false)}>This action is permanent.</ConfirmDialog>
    </div>
  );
}

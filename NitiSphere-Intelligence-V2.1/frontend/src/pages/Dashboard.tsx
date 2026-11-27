import { AlertTriangle, CheckCircle2, ClipboardCheck, FolderKanban, ListChecks, PlusCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { EmptyState, ErrorBox, PageLoading, ProgressBar, StageDots, StatusBadge } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { ActivityItem, Project, STAGES, STAGE_LABELS, StageStatus } from "../types";
import { fmtDate, lcFirst, timeAgo } from "../utils/format";

interface Dash {
  total: number; active: number; awaiting_review: number; completed: number; draft: number; recent: Project[];
  review_queue: { project_id: string; project_title: string; stage: string; label: string }[];
  stage_distribution: Record<string, Record<StageStatus, number>> | null;
  tasks: { id: string; title: string; project_id: string; due_date: string | null; status: string }[];
  team_activity: ActivityItem[];
}

export function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useAsync(() => api.get<Dash>("/api/dashboard"), [], "dashboard");
  if (loading) return <PageLoading />;
  if (error || !data) return <ErrorBox message={error || "Failed to load"} onRetry={reload} />;
  const stats = [[FolderKanban, "Total projects", data.total], [AlertTriangle, "Active", data.active], [ClipboardCheck, "Awaiting review", data.awaiting_review], [CheckCircle2, "Approved or completed", data.completed]] as const;
  return (
    <div className="stack">
      <div className="page-title">
        <div><h1>Welcome back, {user?.full_name || user?.email}</h1><p className="muted">Intelligence. Evidence. Impact. Here is where your assessments stand.</p></div>
        <Link to="/projects/new" className="btn primary"><PlusCircle size={18} /> Create new project</Link>
      </div>
      <div className="grid grid-4">
        {stats.map(([Icon, l, v]) => <div className="stat" key={l}><div className="row" style={{ gap: 6 }}><Icon size={16} color="var(--ink-3)" /><span className="lbl">{l}</span></div><div className="num">{v}</div></div>)}
      </div>
      {data.total === 0 ? (
        <EmptyState title="No projects yet" text="Describe the issue, upload evidence and run the six stage agents." action={<Link to="/projects/new" className="btn primary">Create your first project</Link>} />
      ) : (
        <>
          <div className="grid grid-2">
            <div className="card">
              <h2>Needs your review</h2>
              {data.review_queue.length === 0 ? <p className="muted">Nothing is waiting for your review.</p> : (
                <ul style={{ paddingLeft: 0, listStyle: "none", margin: 0 }}>{data.review_queue.map((r, i) => (
                  <li key={i} className="row spread" style={{ padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
                    <span><strong>{r.label}</strong> · {r.project_title}</span><Link className="btn sm" to={`/projects/${r.project_id}?tab=stages&stage=${r.stage}`}>Review</Link></li>))}</ul>)}
            </div>
            <div className="card">
              <div className="row spread"><h2>My open tasks</h2><Link to="/tasks" className="small">All tasks</Link></div>
              {data.tasks.length === 0 ? <p className="muted"><ListChecks size={14} /> No open tasks assigned to you.</p> : (
                <ul style={{ paddingLeft: 0, listStyle: "none", margin: 0 }}>{data.tasks.map((t) => (
                  <li key={t.id} className="row spread" style={{ padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
                    <Link to={`/projects/${t.project_id}?tab=tasks`}>{t.title}</Link>
                    <span className={`small ${t.due_date && new Date(t.due_date) < new Date() ? "" : "muted"}`} style={t.due_date && new Date(t.due_date) < new Date() ? { color: "var(--red)", fontWeight: 600 } : undefined}>{t.due_date ? `Due ${fmtDate(t.due_date)}` : "No due date"}</span></li>))}</ul>)}
            </div>
          </div>
          {data.stage_distribution && (
            <div className="card"><h2>Stage status across projects</h2>
              <div className="table-wrap" style={{ boxShadow: "none" }}><table className="table">
                <thead><tr><th>Stage</th><th>Not started</th><th>Running</th><th>Needs review</th><th>Completed</th><th>Approved</th><th>Failed</th></tr></thead>
                <tbody>{STAGES.map((s) => { const d = data.stage_distribution![s]; return <tr key={s}><td><strong>{STAGE_LABELS[s]}</strong></td><td>{d.not_started}</td><td>{d.running + d.queued}</td><td>{d.needs_review}</td><td>{d.completed}</td><td>{d.approved}</td><td style={d.failed ? { color: "var(--red)", fontWeight: 700 } : undefined}>{d.failed}</td></tr>; })}</tbody>
              </table></div></div>)}
          <div className="card">
            <div className="row spread"><h2>Recent projects</h2><Link to="/projects">View all</Link></div>
            <div className="table-wrap" style={{ boxShadow: "none" }}><table className="table">
              <thead><tr><th>Project</th><th>Status</th><th style={{ width: 220 }}>Progress</th><th>Updated</th></tr></thead>
              <tbody>{data.recent.map((p) => (
                <tr key={p.id}>
                  <td><Link to={`/projects/${p.id}`}><strong>{p.title}</strong></Link><div className="muted small">{p.sector || "No sector"} · Owner {p.owner_name}</div></td>
                  <td><StatusBadge status={p.lifecycle} />{p.execution_status !== "idle" && <> <StatusBadge status={p.execution_status} /></>}</td>
                  <td><ProgressBar label={`${p.progress.approved}/6 approved`} value={p.progress.approval_percent} tone="green" /><div style={{ marginTop: 4 }}><StageDots stages={p.stages} /></div></td>
                  <td>{fmtDate(p.updated_at)}</td></tr>))}</tbody>
            </table></div>
          </div>
          <div className="card">
            <h2>Team activity</h2>
            {data.team_activity.length === 0 ? <p className="muted">No activity yet.</p> : data.team_activity.map((a) => (
              <div key={a.id} className="row" style={{ padding: "6px 0", borderBottom: "1px solid var(--line)", flexWrap: "nowrap" }}>
                <Avatar person={a.actor} size={28} />
                <span style={{ flex: 1 }}>{a.actor?.id ? <><strong>{a.actor.name}</strong> {lcFirst(a.text)}</> : a.text} <Link to={`/projects/${a.project_id}?tab=${a.link.tab}`} className="small">{a.project_title}</Link></span>
                <span className="muted small">{timeAgo(a.created_at)}</span></div>))}
          </div>
        </>)}
    </div>
  );
}

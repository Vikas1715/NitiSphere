import { useState } from "react";
import { Link } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { useDebounced } from "../hooks/useDebounced";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { Project } from "../types";
import { fmtDate } from "../utils/format";
import { EmptyState, ErrorBox, PageLoading, StageDots, StatusBadge } from "../components/ui";

/** Project history: browse all accessible projects and resume work. */
export function ProjectsPage() {
  const { user } = useAuth();
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [all, setAll] = useState(false);
  const dq = useDebounced(q, 250);   // one request per pause in typing, not one per keystroke
  const { data, error, loading, reload } = useAsync(() => {
    const p = new URLSearchParams({ scope: all ? "all" : "mine" }); if (dq) p.set("q", dq); if (status) p.set("status", status);
    return api.get<Project[]>(`/api/projects?${p}`);
  }, [dq, status, all], `projects:${all}:${status}:${dq}`, true);
  return (
    <div className="stack">
      <div className="page-title"><div><h1>Projects</h1><p className="muted">Browse previous projects and resume from the last saved stage.</p></div>
        <Link to="/projects/new" className="btn primary">New project</Link></div>
      <div className="card row">
        <input type="search" placeholder="Search by title..." value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 280, marginTop: 0 }} aria-label="Search projects" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ maxWidth: 180, marginTop: 0 }} aria-label="Filter by status">
          <option value="">All (excluding archived)</option><option value="draft">Draft</option><option value="active">Active</option><option value="in_review">In review</option><option value="changes_requested">Changes requested</option><option value="approved">Approved</option><option value="completed">Completed</option><option value="archived">Archived</option>
        </select>
        {user?.role === "admin" && <label className="row small"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Show all users' projects</label>}
      </div>
      {loading ? <PageLoading /> : error ? <ErrorBox message={error} onRetry={reload} /> : !data?.length ? (
        <EmptyState title="No projects found" text="Adjust your filters or create a new project." />
      ) : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Project</th><th>Owner</th><th>Your role</th><th>Status</th><th>Execution</th><th>Stages</th><th>Created</th><th>Updated</th><th></th></tr></thead>
          <tbody>{data.map((p) => (
            <tr key={p.id}>
              <td><strong>{p.title}</strong><div className="muted small">{p.sector}</div></td><td>{p.owner_name}</td><td><span className="badge">{p.my_role}</span></td>
              <td><StatusBadge status={p.lifecycle} /></td><td><StatusBadge status={p.execution_status} /></td>
              <td><StageDots stages={p.stages} /> <span className="muted small">{p.progress.approved}/6 approved</span></td><td>{fmtDate(p.created_at)}</td><td>{fmtDate(p.updated_at)}</td>
              <td><Link className="btn sm" to={`/projects/${p.id}`}>Resume</Link></td>
            </tr>))}</tbody>
        </table></div>
      )}
    </div>
  );
}

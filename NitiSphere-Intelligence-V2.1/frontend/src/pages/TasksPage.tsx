import { useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { useToast } from "../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { Task } from "../types";
import { fmtDate } from "../utils/format";

export function TasksPage() {
  const toast = useToast(); const [done, setDone] = useState(false);
  const { data, error, loading, reload } = useAsync(() => api.get<Task[]>(`/api/tasks?include_done=${done}`), [done], `tasks:${done}`, true);
  const setStatus = async (t: Task, status: string) => { try { await api.patch(`/api/projects/${t.project_id}/tasks/${t.id}`, { status }); reload(true); } catch (e: any) { toast("error", e.message); } };
  return (
    <div className="stack">
      <div className="page-title"><div><h1>My tasks</h1><p className="muted">Tasks assigned to you across all projects.</p></div>
        <label className="row small"><input type="checkbox" checked={done} onChange={(e) => setDone(e.target.checked)} /> Show completed</label></div>
      {loading ? <PageLoading /> : error || !data ? <ErrorBox message={error || "Failed"} onRetry={reload} /> : data.length === 0 ? <EmptyState title="No tasks" text="When someone assigns you a task it will appear here and in your notifications." /> : (
        <div className="table-wrap"><table className="table"><thead><tr><th>Task</th><th>Project</th><th>Assigned by</th><th>Due</th><th>Status</th></tr></thead>
          <tbody>{data.map((t) => (
            <tr key={t.id}><td><strong>{t.title}</strong>{t.description && <div className="muted small">{t.description}</div>}</td>
              <td><Link to={`/projects/${t.project_id}?tab=tasks`}>{t.project_title}</Link></td>
              <td>{t.created_by ? <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}><Avatar person={t.created_by} size={22} />{t.created_by.name}</div> : "-"}</td>
              <td className="small" style={t.overdue ? { color: "var(--red)", fontWeight: 700 } : undefined}>{t.due_date ? fmtDate(t.due_date) : "-"}{t.overdue && " (overdue)"}</td>
              <td><select value={t.status} onChange={(e) => setStatus(t, e.target.value)} style={{ marginTop: 0, width: "auto" }} aria-label={`Status of ${t.title}`}><option value="open">Open</option><option value="in_progress">In progress</option><option value="done">Done</option></select></td></tr>))}</tbody></table></div>)}
    </div>
  );
}

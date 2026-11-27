import { Plus, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import { Avatar } from "../../components/Avatar";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { Member, Project, STAGES, STAGE_LABELS, Task, can } from "../../types";
import { fmtDate } from "../../utils/format";
import { useAuth } from "../../services/auth";

export function TasksTab({ project }: { project: Project }) {
  const { user } = useAuth(); const toast = useToast(); const editor = can(project.my_role, "editor");
  const tasks = useAsync(() => api.get<Task[]>(`/api/projects/${project.id}/tasks`), [project.id]);
  const members = useAsync(() => api.get<Member[]>(`/api/projects/${project.id}/members`), [project.id]);
  const [show, setShow] = useState(false); const [busy, setBusy] = useState(false);
  const [f, setF] = useState({ title: "", description: "", assignee_id: "", stage: "", due_date: "" });
  const create = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    try { await api.post(`/api/projects/${project.id}/tasks`, { title: f.title, description: f.description, assignee_id: f.assignee_id || null, stage: f.stage || null, due_date: f.due_date || null }); setShow(false); setF({ title: "", description: "", assignee_id: "", stage: "", due_date: "" }); toast("success", "Task created."); tasks.reload(true); } catch (x: any) { toast("error", x.message); } finally { setBusy(false); }
  };
  const setStatus = async (t: Task, status: string) => { try { await api.patch(`/api/projects/${project.id}/tasks/${t.id}`, { status }); tasks.reload(true); } catch (x: any) { toast("error", x.message); } };
  const del = async (t: Task) => { try { await api.del(`/api/projects/${project.id}/tasks/${t.id}`); tasks.reload(true); } catch (x: any) { toast("error", x.message); } };
  if (tasks.loading) return <PageLoading />; if (tasks.error) return <ErrorBox message={tasks.error} onRetry={tasks.reload} />;
  return (
    <div className="stack">
      <div className="row spread"><div><h2>Tasks</h2><p className="muted small">Assign work to team members. Assignees are notified; they can update the status of their own tasks.</p></div>
        {editor && <button className="btn primary" onClick={() => setShow(true)}><Plus size={16} /> New task</button>}</div>
      {!tasks.data?.length ? <EmptyState title="No tasks yet" text={editor ? "Create a task, for example 'Review the Appraisal options' and assign it to a reviewer." : "Tasks created by editors will appear here."} /> : (
        <div className="table-wrap"><table className="table"><thead><tr><th>Task</th><th>Stage</th><th>Assignee</th><th>Due</th><th>Status</th><th></th></tr></thead>
          <tbody>{tasks.data.map((t) => (
            <tr key={t.id} style={t.status === "done" ? { opacity: 0.65 } : undefined}>
              <td><strong style={t.status === "done" ? { textDecoration: "line-through" } : undefined}>{t.title}</strong>{t.description && <div className="muted small">{t.description}</div>}</td>
              <td>{t.stage ? STAGE_LABELS[t.stage as keyof typeof STAGE_LABELS] ?? t.stage : "-"}</td>
              <td>{t.assignee ? <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}><Avatar person={t.assignee} size={24} />{t.assignee.name}</div> : <span className="muted">Unassigned</span>}</td>
              <td className="small" style={t.overdue ? { color: "var(--red)", fontWeight: 700 } : undefined}>{t.due_date ? fmtDate(t.due_date) : "-"}{t.overdue && " (overdue)"}</td>
              <td>{editor || t.assignee?.id === user?.id ? <select value={t.status} onChange={(e) => setStatus(t, e.target.value)} style={{ marginTop: 0, width: "auto" }} aria-label={`Status of ${t.title}`}><option value="open">Open</option><option value="in_progress">In progress</option><option value="done">Done</option></select> : t.status}</td>
              <td>{editor && (t.created_by?.id === user?.id || can(project.my_role, "owner")) && <button className="btn sm icon" onClick={() => del(t)} aria-label={`Delete ${t.title}`}><Trash2 size={14} /></button>}</td></tr>))}</tbody></table></div>)}
      <Modal open={show} title="New task" onClose={() => setShow(false)}>
        <form onSubmit={create}>
          <label className="field">Title<input type="text" required minLength={2} maxLength={300} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <label className="field">Description <span className="hint">(optional)</span><textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} style={{ minHeight: 60 }} /></label>
          <div className="grid grid-2">
            <label className="field">Assign to<select value={f.assignee_id} onChange={(e) => setF({ ...f, assignee_id: e.target.value })}><option value="">Unassigned</option>{members.data?.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name || m.name}</option>)}</select></label>
            <label className="field">Related stage<select value={f.stage} onChange={(e) => setF({ ...f, stage: e.target.value })}><option value="">None</option>{STAGES.map((s) => <option key={s} value={s}>{STAGE_LABELS[s]}</option>)}</select></label>
            <label className="field">Due date<input type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></label>
          </div>
          <div className="row" style={{ justifyContent: "flex-end" }}><button type="button" className="btn" onClick={() => setShow(false)}>Cancel</button><button className="btn primary" disabled={busy}>{busy && <span className="spinner" />} Create task</button></div>
        </form>
      </Modal>
    </div>
  );
}

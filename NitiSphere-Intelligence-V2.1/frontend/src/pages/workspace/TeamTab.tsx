import { Copy, Mail, RefreshCw, Trash2, UserPlus } from "lucide-react";
import { FormEvent, useState } from "react";
import { Avatar } from "../../components/Avatar";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { HelpLink } from "../../components/HelpLink";
import { useToast } from "../../components/Toast";
import { ErrorBox, PageLoading, StatusBadge } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { Invitation, Member, Project, can } from "../../types";
import { fmtDate } from "../../utils/format";

const DESC: Record<string, string> = { owner: "Manages project, team and deletion", editor: "Uploads, runs agents, edits content", reviewer: "Reviews, comments, approves", viewer: "Read-only access" };
const EMAIL_NOTE: Record<string, string> = { sent: "Email sent", not_configured: "Email not sent: this server has no email configured. Share the link instead.", failed: "Email could not be sent. Share the link instead.", not_sent: "Not emailed" };

export function TeamTab({ project }: { project: Project }) {
  const toast = useToast(); const manage = can(project.my_role, "owner");
  const members = useAsync(() => api.get<Member[]>(`/api/projects/${project.id}/members`), [project.id]);
  const invites = useAsync(() => (manage ? api.get<Invitation[]>(`/api/projects/${project.id}/invitations`) : Promise.resolve([])), [project.id, manage]);
  const [email, setEmail] = useState(""); const [role, setRole] = useState("viewer"); const [rm, setRm] = useState<Member | null>(null); const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<"invite" | "add">("invite"); const [shown, setShown] = useState<Invitation | null>(null);
  const reload = () => { members.reload(true); invites.reload(true); };
  const add = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    try {
      if (mode === "add") { await api.post(`/api/projects/${project.id}/members`, { email, role }); toast("success", "Member added and notified."); }
      else { const inv = await api.post<Invitation>(`/api/projects/${project.id}/invitations`, { email, role }); setShown(inv); toast(inv.email_status === "sent" ? "success" : "info", inv.email_status === "sent" ? "Invitation emailed." : "Invitation created. Email was not sent: copy the link to share it."); }
      setEmail(""); reload();
    } catch (x: any) { toast("error", x.message); } finally { setBusy(false); }
  };
  const change = async (m: Member, r: string) => { try { await api.patch(`/api/projects/${project.id}/members/${m.user_id}`, { role: r }); toast("success", `${m.name} is now ${r}.`); reload(); } catch (x: any) { toast("error", x.message); } };
  const remove = async () => { if (!rm) return; try { await api.del(`/api/projects/${project.id}/members/${rm.user_id}`); toast("success", "Member removed."); setRm(null); reload(); } catch (x: any) { toast("error", x.message); setRm(null); } };
  const resend = async (i: Invitation) => { try { const r = await api.post<Invitation>(`/api/projects/${project.id}/invitations/${i.id}/resend`); setShown(r); toast(r.email_status === "sent" ? "success" : "info", r.email_status === "sent" ? "Invitation re-sent." : "New link created. Email was not sent."); reload(); } catch (x: any) { toast("error", x.message); } };
  const revoke = async (i: Invitation) => { try { await api.del(`/api/projects/${project.id}/invitations/${i.id}`); toast("success", "Invitation revoked."); reload(); } catch (x: any) { toast("error", x.message); } };
  const copy = async (t: string) => { try { await navigator.clipboard.writeText(t); toast("success", "Link copied."); } catch { toast("info", "Copy the link manually from the box."); } };
  if (members.loading) return <PageLoading />; if (members.error) return <ErrorBox message={members.error} onRetry={members.reload} />;
  return (
    <div className="stack">
      <div className="card"><div className="row spread"><h2>Team members</h2><HelpLink topic="teams" label="About teams" /></div>
        <div className="table-wrap" style={{ boxShadow: "none" }}><table className="table"><thead><tr><th>Member</th><th>Role</th><th>Joined</th><th></th></tr></thead>
          <tbody>{members.data!.map((m) => (
            <tr key={m.user_id}>
              <td><div className="row" style={{ flexWrap: "nowrap" }}><Avatar person={m} size={34} /><div><strong>{m.full_name || m.name}</strong><div className="muted small">{m.email}{m.organisation ? ` · ${m.organisation}` : ""}</div></div></div></td>
              <td>{m.role === "owner" || !manage ? <span className="badge black">{m.role}</span> : <select value={m.role} onChange={(e) => change(m, e.target.value)} style={{ marginTop: 0, width: "auto" }} aria-label={`Role for ${m.email}`}><option value="editor">editor</option><option value="reviewer">reviewer</option><option value="viewer">viewer</option></select>}
                <div className="muted small">{DESC[m.role]}</div></td>
              <td className="small">{fmtDate(m.joined_at)}</td>
              <td>{manage && m.role !== "owner" && <button className="btn sm danger" onClick={() => setRm(m)}><Trash2 size={14} /> Remove</button>}</td></tr>))}</tbody></table></div></div>
      {manage ? (
        <>
          <form className="card" onSubmit={add}>
            <div className="row spread"><h3>{mode === "invite" ? "Invite by email" : "Add an existing user"}</h3>
              <button type="button" className="btn link small" onClick={() => setMode(mode === "invite" ? "add" : "invite")}>{mode === "invite" ? "Add someone who already has an account" : "Invite by email instead"}</button></div>
            <p className="muted small">{mode === "invite" ? "They receive a link to accept or decline. Invitations expire after 7 days." : "The person must already have registered an account. They are notified immediately."}</p>
            <div className="row"><input type="email" required placeholder="colleague@example.com" value={email} onChange={(e) => setEmail(e.target.value)} style={{ maxWidth: 320, marginTop: 0 }} aria-label="Email address" />
              <select value={role} onChange={(e) => setRole(e.target.value)} style={{ width: "auto", marginTop: 0 }} aria-label="Role"><option value="viewer">Viewer</option><option value="reviewer">Reviewer</option><option value="editor">Editor</option></select>
              <button className="btn primary" disabled={busy}>{busy ? <span className="spinner" /> : mode === "invite" ? <Mail size={16} /> : <UserPlus size={16} />} {mode === "invite" ? "Send invitation" : "Add member"}</button></div>
          </form>
          {shown?.accept_link && (
            <div className="alert warn"><strong>Share this link with {shown.email}</strong><div className="small">{EMAIL_NOTE[shown.email_status] ?? ""}</div>
              <div className="row" style={{ marginTop: 6 }}><input type="text" readOnly value={shown.accept_link} style={{ flex: 1, marginTop: 0 }} aria-label="Invitation link" onFocus={(e) => e.target.select()} /><button className="btn" onClick={() => copy(shown.accept_link!)}><Copy size={14} /> Copy</button></div>
              <div className="small muted">The link is shown only now. If you lose it, use Resend to create a new one.</div></div>)}
          <div className="card"><h3>Invitations</h3>
            {!invites.data?.length ? <p className="muted small">No invitations yet.</p> : (
              <div className="table-wrap" style={{ boxShadow: "none" }}><table className="table"><thead><tr><th>Email</th><th>Role</th><th>Status</th><th>Email delivery</th><th>Expires</th><th></th></tr></thead>
                <tbody>{invites.data.map((i) => (
                  <tr key={i.id}><td>{i.email}<div className="muted small">Invited by {i.invited_by?.name}</div></td><td>{i.role}</td><td><StatusBadge status={i.status} /></td>
                    <td className="small">{EMAIL_NOTE[i.email_status]?.split(":")[0] ?? i.email_status}</td><td className="small">{fmtDate(i.expires_at)}</td>
                    <td className="row" style={{ gap: 4 }}>{["pending", "expired"].includes(i.status) && <button className="btn sm" onClick={() => resend(i)}><RefreshCw size={13} /> Resend</button>}{i.status === "pending" && <button className="btn sm danger" onClick={() => revoke(i)}>Revoke</button>}</td></tr>))}</tbody></table></div>)}
          </div>
        </>
      ) : <div className="alert info small">Only the project owner or an administrator can manage the team.</div>}
      <ConfirmDialog open={!!rm} title="Remove member?" danger confirmLabel="Remove" onConfirm={remove} onCancel={() => setRm(null)}>{rm?.email} will immediately lose access to this project, and their open tasks will become unassigned.</ConfirmDialog>
    </div>
  );
}

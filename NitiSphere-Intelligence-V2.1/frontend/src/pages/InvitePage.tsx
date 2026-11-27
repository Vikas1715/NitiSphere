import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { useToast } from "../components/Toast";
import { ErrorBox, PageLoading, StatusBadge } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { Person } from "../types";

interface Inv { id: string; project_title: string; role: string; status: string; invited_by: Person; expires_at: string; email_matches: boolean; invited_email_hint: string }

export function InvitePage() {
  const { token = "" } = useParams(); const nav = useNavigate(); const toast = useToast(); const { user } = useAuth();
  const { data, error, loading, reload } = useAsync(() => api.get<Inv>(`/api/invitations/${token}`), [token]);
  const [busy, setBusy] = useState(false);
  const respond = async (accept: boolean) => {
    setBusy(true);
    try {
      const r = await api.post<{ project_id?: string }>(`/api/invitations/${token}/${accept ? "accept" : "decline"}`);
      if (accept && r.project_id) { toast("success", "You have joined the project."); nav(`/projects/${r.project_id}`); } else { toast("info", "Invitation declined."); nav("/"); }
    } catch (e: any) { toast("error", e.message); reload(true); } finally { setBusy(false); }
  };
  if (loading) return <PageLoading />; if (error || !data) return <div className="stack" style={{ maxWidth: 520 }}><ErrorBox message={error || "Invitation not found"} /><Link className="btn" to="/">Go to dashboard</Link></div>;
  return (
    <div className="card stack" style={{ maxWidth: 520 }}>
      <h1>Project invitation</h1>
      <div className="row"><Avatar person={data.invited_by} size={40} /><span><strong>{data.invited_by.name}</strong> invited you to collaborate on <strong>{data.project_title}</strong> as <strong>{data.role}</strong>.</span></div>
      <div className="row small"><span className="muted">Status</span><StatusBadge status={data.status} /></div>
      {!data.email_matches && <div className="alert error">This invitation was sent to {data.invited_email_hint}, but you are signed in as {user?.email}. Sign in with the invited address to accept it.</div>}
      {data.status !== "pending" && <div className="alert warn">This invitation is {data.status}. Ask the project owner for a new one.</div>}
      {data.status === "pending" && data.email_matches && <div className="row"><button className="btn primary" disabled={busy} onClick={() => respond(true)}>Accept invitation</button><button className="btn" disabled={busy} onClick={() => respond(false)}>Decline</button></div>}
    </div>
  );
}

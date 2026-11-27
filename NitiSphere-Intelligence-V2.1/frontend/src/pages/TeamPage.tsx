import { useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { EmptyState, ErrorBox, PageLoading } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { Person } from "../types";

interface Colleague extends Person { user_id: string; organisation?: string; projects: { id: string; title: string; role: string }[] }

export function TeamPage() {
  const { data, error, loading, reload } = useAsync(() => api.get<Colleague[]>("/api/team"), [], "team");
  const [q, setQ] = useState("");
  if (loading) return <PageLoading />; if (error || !data) return <ErrorBox message={error || "Failed"} onRetry={reload} />;
  const rows = data.filter((p) => !q || `${p.name} ${p.email} ${p.organisation}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="stack">
      <div className="page-title"><div><h1>Team</h1><p className="muted">People you share at least one project with. Add or invite people from a project's Team tab.</p></div></div>
      <div className="card"><input type="search" placeholder="Filter by name, email or organisation" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter team" style={{ maxWidth: 360, marginTop: 0 }} /></div>
      {rows.length === 0 ? <EmptyState title="No team members yet" text="Invite colleagues to a project to see them here." action={<Link to="/projects" className="btn">Open a project</Link>} /> : (
        <div className="grid grid-2">{rows.map((p) => (
          <div className="card" key={p.user_id}>
            <div className="row" style={{ flexWrap: "nowrap" }}><Avatar person={p} size={48} /><div><strong>{p.name}</strong><div className="muted small">{p.designation ? `${p.designation} · ` : ""}{p.organisation || ""}</div><div className="muted small">{p.email}</div></div></div>
            <div style={{ marginTop: 10 }} className="small"><strong>Shared projects</strong><ul style={{ margin: "4px 0 0", paddingLeft: "1.1rem" }}>{p.projects.map((pr) => <li key={pr.id}><Link to={`/projects/${pr.id}?tab=team`}>{pr.title}</Link> <span className="badge">{pr.role}</span></li>)}</ul></div>
          </div>))}</div>)}
    </div>
  );
}

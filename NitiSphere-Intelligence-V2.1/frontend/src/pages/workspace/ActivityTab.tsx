import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Avatar } from "../../components/Avatar";
import { EmptyState, ErrorBox, PageLoading } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { ActivityItem, Project } from "../../types";
import { fmtDateTime, lcFirst, timeAgo } from "../../utils/format";

const CATS = [["all", "All"], ["project", "Project"], ["documents", "Documents"], ["ai", "AI"], ["comments", "Comments"], ["team", "Team"], ["reviews", "Reviews"]] as const;

export function ActivityTab({ project }: { project: Project }) {
  const nav = useNavigate(); const [cat, setCat] = useState("all");
  const { data, error, loading, reload } = useAsync(() => api.get<ActivityItem[]>(`/api/projects/${project.id}/activity?category=${cat}&limit=100`), [project.id, cat, project.updated_at], undefined, true);
  return (
    <div className="stack">
      <div className="row spread"><h2>Activity</h2><div className="pill-tabs">{CATS.map(([k, l]) => <button key={k} className="pill" aria-pressed={cat === k} onClick={() => setCat(k)}>{l}</button>)}</div></div>
      {loading ? <PageLoading /> : error || !data ? <ErrorBox message={error || "Failed"} onRetry={reload} /> : data.length === 0 ? <EmptyState title="No activity here yet" text="Actions in this project, such as uploads, runs, reviews and team changes, will be listed here." /> : (
        <div className="card" style={{ padding: 0 }}>{data.map((a) => (
          <button key={a.id} onClick={() => nav(`/projects/${project.id}?tab=${a.link.tab}${a.link.stage ? `&stage=${a.link.stage}` : ""}`)} className="row" style={{ width: "100%", textAlign: "left", background: "none", border: "none", borderBottom: "1px solid var(--line)", padding: "0.7rem 1rem", cursor: "pointer", font: "inherit", flexWrap: "nowrap" }}>
            <Avatar person={a.actor} size={32} />
            <span style={{ flex: 1 }}>{a.actor?.id ? <><strong>{a.actor.name}</strong> {lcFirst(a.text)}</> : a.text}</span>
            <span className="muted small" title={fmtDateTime(a.created_at)}>{timeAgo(a.created_at)}</span></button>))}</div>)}
    </div>
  );
}

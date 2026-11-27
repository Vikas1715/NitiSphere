import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ReportsPanel } from "../../components/ReportsPanel";
import { useToast } from "../../components/Toast";
import { ErrorBox, PageLoading, ProgressBar, StageDots, StatusBadge } from "../../components/ui";
import { HelpLink } from "../../components/HelpLink";
import { usePolling } from "../../hooks/usePolling";
import { api } from "../../services/api";
import { Doc, Project, Run, can } from "../../types";
import { fmtDate } from "../../utils/format";
import { CommentsPanel } from "./CommentsPanel";
import { DocumentsTab } from "./DocumentsTab";
import { EvidenceTab } from "./EvidenceTab";
import { OverviewTab } from "./OverviewTab";
import { StagesTab } from "./StagesTab";
import { ActivityTab } from "./ActivityTab";
import { TasksTab } from "./TasksTab";
import { TeamTab } from "./TeamTab";
import styles from "./Workspace.module.css";

const TABS = [["overview", "Overview"], ["documents", "Documents"], ["evidence", "Evidence library"], ["stages", "RIA stages"], ["comments", "Comments"], ["tasks", "Tasks"], ["reports", "Reports"], ["team", "Team"], ["activity", "Activity"]] as const;
const LIFECYCLE_LABELS: Record<string, string> = { draft: "Draft", active: "Active", in_review: "In review", changes_requested: "Changes requested", approved: "Approved", completed: "Completed", archived: "Archived" };
const LIFECYCLE_BY_ROLE: Record<string, string[]> = { owner: Object.keys(LIFECYCLE_LABELS), admin: Object.keys(LIFECYCLE_LABELS), reviewer: ["active", "in_review", "changes_requested", "approved"], editor: ["draft", "active", "in_review"], viewer: [] };

export function Workspace() {
  const { id = "" } = useParams(); const nav = useNavigate(); const toast = useToast();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") || "overview";
  const [project, setProject] = useState<Project | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [runs, setRuns] = useState<{ active: boolean; latest: Record<string, Run> } | null>(null);
  const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [p, d, r] = await Promise.all([api.get<Project>(`/api/projects/${id}`), api.get<Doc[]>(`/api/projects/${id}/documents`), api.get<any>(`/api/projects/${id}/runs`)]);
      setProject(p); setDocs(d); setRuns(r); setError(null);
    } catch (e: any) { setError(e.message); } finally { setLoading(false); }
  }, [id]);
  useEffect(() => { setLoading(true); load(); }, [load]);

  const busy = !!(runs?.active || project?.analysis_status === "running" || docs.some((d) => ["uploaded", "extracting"].includes(d.status)));
  usePolling(load, busy, 2500);

  if (loading) return <PageLoading label="Opening project..." />;
  if (error || !project) return <div className="stack"><ErrorBox message={error || "Project not found"} onRetry={load} /><Link to="/projects" className="btn">Back to projects</Link></div>;
  const role = project.my_role;
  const setTab = (t: string) => setSp({ tab: t }, { replace: true });
  const setReview = async (status: string) => {
    try { await api.patch(`/api/projects/${id}/lifecycle`, { status }); toast("success", `Project marked ${status.replace("_", " ")}.`); load(); } catch (e: any) { toast("error", e.message); }
  };
  return (
    <div className="stack">
      <div className={styles.header}>
        <div>
          <div className="muted small"><Link to="/projects">Projects</Link> / {project.sector || "No sector"}</div>
          <h1>{project.title}</h1>
          <div className="row small">
            <StatusBadge status={project.lifecycle} />{project.execution_status !== "idle" && <StatusBadge status={project.execution_status} />} <span className="muted">Owner {project.owner_name}</span> <span className="muted">Created {fmtDate(project.created_at)}</span>
            <span className="muted">Updated {fmtDate(project.updated_at)}</span> <span className="badge black">{role}</span>
            {project.external_research_enabled && <span className="badge blue">External research on</span>}
          </div>
        </div>
        <div className="stack" style={{ minWidth: 260 }}>
          <div className="row spread"><span className="small muted">Project status</span>
            <select value={project.lifecycle} onChange={(e) => setReview(e.target.value)} disabled={!LIFECYCLE_BY_ROLE[role ?? "viewer"]?.length} style={{ width: "auto", marginTop: 0 }} aria-label="Project status">
              {Object.entries(LIFECYCLE_LABELS).map(([k, l]) => <option key={k} value={k} disabled={!LIFECYCLE_BY_ROLE[role ?? "viewer"]?.includes(k) && k !== project.lifecycle}>{l}</option>)}</select></div>
          <ProgressBar label={`${project.progress.approved} of 6 stages approved`} value={project.progress.approval_percent} tone="green" />
          <div className="row spread"><StageDots stages={project.stages} /><span className="muted small">{project.progress.produced}/6 produced</span></div>
          <HelpLink topic="six-stages" label="How stages work" />
        </div>
      </div>
      {busy && <div className="alert info"><span className="spinner" /> Work in progress ({runs?.active ? "agents running" : project.analysis_status === "running" ? "analysing documents" : "extracting documents"}). This page updates automatically; you can safely leave and return.</div>}
      <div className={styles.tabs} role="tablist">
        {TABS.map(([k, label]) => <button key={k} role="tab" aria-selected={tab === k} className={`${styles.tab} ${tab === k ? styles.active : ""}`} onClick={() => setTab(k)}>{label}</button>)}
      </div>
      {tab === "overview" && <OverviewTab project={project} docs={docs} runs={runs} reload={load} goto={setTab} onDeleted={() => nav("/projects")} />}
      {tab === "documents" && <DocumentsTab project={project} docs={docs} reload={load} />}
      {tab === "evidence" && <EvidenceTab project={project} reload={load} />}
      {tab === "stages" && <StagesTab project={project} runs={runs} reload={load} initialStage={sp.get("stage")} />}
      {tab === "comments" && <div className="card"><h2>Project comments</h2><CommentsPanel projectId={id} role={role} targetType="project" targetId="" /></div>}
      {tab === "reports" && <ReportsPanel projectId={id} canEdit={can(role, "editor")} canReview={can(role, "owner") || role === "reviewer"} />}
      {tab === "tasks" && <TasksTab project={project} />}
      {tab === "activity" && <ActivityTab project={project} />}
      {tab === "team" && <TeamTab project={project} />}
    </div>
  );
}

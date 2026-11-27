import { Link } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { Report } from "../types";
import { fmtDateTime } from "../utils/format";
import { useToast } from "../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../components/ui";

export function ReportsPage() {
  const toast = useToast();
  const { data, error, loading, reload } = useAsync(() => api.get<Report[]>("/api/reports"), [], "reports");
  const dl = (r: Report, f: "pdf" | "docx") => api.download(`/api/projects/${r.project_id}/reports/${r.id}/download?format=${f}`, `report.${f}`).catch((e) => toast("error", e.message));
  return (
    <div className="stack">
      <div><h1>Reports</h1><p className="muted">All generated report versions across your projects.</p></div>
      {loading ? <PageLoading /> : error ? <ErrorBox message={error} onRetry={reload} /> : !data?.length ? (
        <EmptyState title="No reports yet" text="Open a project and generate a report once stages have run." action={<Link className="btn primary" to="/projects">Go to projects</Link>} />
      ) : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Project</th><th>Version</th><th>Note</th><th>Created</th><th>Actions</th></tr></thead>
          <tbody>{data.map((r) => (
            <tr key={r.id}>
              <td><strong>{r.project_title}</strong> {r.is_mock && <span className="badge mock">MOCK</span>}</td><td>v{r.version}</td><td>{r.note}</td><td>{fmtDateTime(r.created_at)}</td>
              <td className="row"><Link className="btn sm" to={`/projects/${r.project_id}?tab=reports`}>Preview / edit</Link>
                <button className="btn sm" onClick={() => dl(r, "pdf")}>PDF</button><button className="btn sm" onClick={() => dl(r, "docx")}>DOCX</button></td>
            </tr>))}</tbody>
        </table></div>
      )}
    </div>
  );
}

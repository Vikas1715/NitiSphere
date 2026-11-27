import { useState } from "react";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { Profile } from "../types";
import { fmtDateTime } from "../utils/format";
import { useToast } from "../components/Toast";
import { ErrorBox, PageLoading } from "../components/ui";

const TABS = ["Users", "AI providers", "Usage", "Audit log"] as const;

export function AdminPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Users");
  return (
    <div className="stack">
      <div><h1>Admin panel</h1><p className="muted">User and role management, AI provider configuration, usage and audit information.</p></div>
      <div className="row" role="tablist">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} className={`btn ${tab === t ? "dark" : ""}`} onClick={() => setTab(t)}>{t}</button>)}</div>
      {tab === "Users" && <Users />}{tab === "AI providers" && <Providers />}{tab === "Usage" && <Usage />}{tab === "Audit log" && <Audit />}
    </div>
  );
}

function Users() {
  const { user } = useAuth(); const toast = useToast();
  const { data, error, loading, reload } = useAsync(() => api.get<Profile[]>("/api/admin/users"));
  const upd = async (id: string, body: any) => { try { await api.patch(`/api/admin/users/${id}`, body); toast("success", "User updated."); reload(true); } catch (e: any) { toast("error", e.message); } };
  if (loading) return <PageLoading />; if (error) return <ErrorBox message={error} onRetry={reload} />;
  return (
    <div className="table-wrap"><table className="table">
      <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Projects</th><th>Last login</th><th>Active</th></tr></thead>
      <tbody>{data!.map((u) => (
        <tr key={u.id}><td>{u.full_name || "-"}</td><td>{u.email}</td>
          <td><select value={u.role} disabled={u.id === user?.id} onChange={(e) => upd(u.id, { role: e.target.value })} style={{ marginTop: 0 }} aria-label={`Role for ${u.email}`}><option value="user">User</option><option value="admin">Admin</option></select></td>
          <td>{u.projects_owned}</td><td>{fmtDateTime(u.last_login_at)}</td>
          <td><button className={`btn sm ${u.is_active ? "" : "danger"}`} disabled={u.id === user?.id} onClick={() => upd(u.id, { is_active: !u.is_active })}>{u.is_active ? "Deactivate" : "Reactivate"}</button></td></tr>))}</tbody>
    </table></div>
  );
}

function Providers() {
  const toast = useToast();
  const { data, error, loading, reload } = useAsync(() => api.get<any[]>("/api/admin/providers"));
  const [edits, setEdits] = useState<Record<string, any>>({});
  const save = async (name: string) => {
    try { await api.put(`/api/admin/providers/${name}`, edits[name] || {}); toast("success", `${name} updated.`); setEdits({ ...edits, [name]: {} }); reload(true); } catch (e: any) { toast("error", e.message); }
  };
  if (loading) return <PageLoading />; if (error) return <ErrorBox message={error} onRetry={reload} />;
  const set = (n: string, k: string, v: any) => setEdits({ ...edits, [n]: { ...(edits[n] || {}), [k]: v } });
  return (
    <div className="stack">
      <div className="alert info">API keys are configured only as backend environment variables and are never shown or stored here. Quota limits below are your own safety limits; check each provider's current free-tier terms. The platform never rotates accounts or switches to paid models.</div>
      <div className="grid grid-2">{data!.map((p) => (
        <div className="card accent" key={p.name}>
          <div className="row spread"><h3 style={{ textTransform: "capitalize" }}>{p.name}</h3><span className={`badge ${p.state === "ready" ? "green" : p.state.startsWith("active") || p.state === "mock_mode_active" ? "yellow" : "red"}`}>{p.state.replace(/_/g, " ")}</span></div>
          <p className="small muted">Key configured: <strong>{p.configured ? "yes" : "no"}</strong> &middot; Used today: <strong>{p.used_today}</strong>{p.daily_limit ? ` / ${p.daily_limit}` : ""}{p.cooldown_seconds ? ` &middot; cooling down ${p.cooldown_seconds}s` : ""}</p>
          {p.last_error && <div className="alert warn small">Last error: {p.last_error}</div>}
          {p.name !== "mock" ? (
            <>
              <label className="check"><input type="checkbox" checked={edits[p.name]?.enabled ?? p.enabled} onChange={(e) => set(p.name, "enabled", e.target.checked)} /> Enabled</label>
              <div className="grid grid-2">
                <label className="field">Priority (lower = first)<input type="text" defaultValue={p.priority} onChange={(e) => set(p.name, "priority", parseInt(e.target.value) || 0)} /></label>
                <label className="field">Requests / minute<input type="text" defaultValue={p.rpm_limit} onChange={(e) => set(p.name, "rpm_limit", parseInt(e.target.value) || 1)} /></label>
                <label className="field">Requests / day<input type="text" defaultValue={p.daily_limit} onChange={(e) => set(p.name, "daily_limit", parseInt(e.target.value) || 1)} /></label>
              </div>
              <label className="field">Model for complex tasks (appraisal, evaluation, consolidation)<input type="text" defaultValue={p.model_heavy} onChange={(e) => set(p.name, "model_heavy", e.target.value)} /></label>
              <label className="field">Model for simple tasks (extraction, classification)<input type="text" defaultValue={p.model_light} onChange={(e) => set(p.name, "model_light", e.target.value)} /></label>
              <button className="btn primary" onClick={() => save(p.name)}>Save configuration</button>
            </>
          ) : <p className="small">Development-only provider. Enabled through <code>AI_MOCK_MODE=true</code> on the backend. Its output is always labelled MOCK.</p>}
        </div>))}</div>
    </div>
  );
}

function Usage() {
  const { data, error, loading, reload } = useAsync(() => api.get<any>("/api/admin/usage"));
  if (loading) return <PageLoading />; if (error) return <ErrorBox message={error} onRetry={reload} />;
  return (
    <div className="stack">
      <div className="grid grid-4"><div className="card accent"><div className="muted small">Users</div><h2>{data.totals.users}</h2></div><div className="card accent"><div className="muted small">Projects</div><h2>{data.totals.projects}</h2></div></div>
      <div className="card"><h3>AI usage, last {data.window_days} days</h3>
        <div className="table-wrap"><table className="table"><thead><tr><th>Provider</th><th>Requests</th><th>Failures</th><th>Prompt tokens</th><th>Completion tokens</th></tr></thead>
          <tbody>{data.by_provider.length ? data.by_provider.map((r: any) => <tr key={r.provider}><td>{r.provider}</td><td>{r.requests}</td><td>{r.failures}</td><td>{r.prompt_tokens}</td><td>{r.completion_tokens}</td></tr>) : <tr><td colSpan={5} className="muted">No AI usage recorded yet.</td></tr>}</tbody></table></div>
        <p className="muted small">Token counts appear only where the provider returns them.</p></div>
      <div className="card"><h3>Recent provider errors</h3>
        <div className="table-wrap"><table className="table"><thead><tr><th>When</th><th>Provider</th><th>Model</th><th>Task</th><th>Error</th></tr></thead>
          <tbody>{data.recent_errors.length ? data.recent_errors.map((e: any, i: number) => <tr key={i}><td>{fmtDateTime(e.at)}</td><td>{e.provider}</td><td>{e.model}</td><td>{e.task}</td><td>{e.error}</td></tr>) : <tr><td colSpan={5} className="muted">No errors recorded.</td></tr>}</tbody></table></div></div>
    </div>
  );
}

function Audit() {
  const { data, error, loading, reload } = useAsync(() => api.get<any[]>("/api/admin/audit?limit=200"));
  if (loading) return <PageLoading />; if (error) return <ErrorBox message={error} onRetry={reload} />;
  return (
    <div className="table-wrap"><table className="table"><thead><tr><th>When</th><th>User</th><th>Action</th><th>Entity</th><th>Detail</th></tr></thead>
      <tbody>{data!.map((a) => <tr key={a.id}><td>{fmtDateTime(a.created_at)}</td><td>{a.user_email}</td><td><code>{a.action}</code></td><td>{a.entity_type}</td><td className="small">{JSON.stringify(a.detail)}</td></tr>)}</tbody></table></div>
  );
}

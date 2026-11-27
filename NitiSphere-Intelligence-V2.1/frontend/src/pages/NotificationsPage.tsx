import { Check, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { useToast } from "../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { unreadStore, useUnread } from "../services/unread";
import { AppNotification } from "../types";
import { fmtDateTime, timeAgo } from "../utils/format";

const CATS = [["all", "All"], ["mentions", "Mentions"], ["comments", "Comments"], ["team", "Team"], ["tasks", "Tasks"], ["ai", "AI runs"], ["documents", "Documents"], ["reviews", "Reviews"], ["system", "System"]] as const;

export function NotificationsPage() {
  const nav = useNavigate(); const toast = useToast(); const { unread } = useUnread();
  const [cat, setCat] = useState("all"); const [unreadOnly, setUnreadOnly] = useState(false);
  const { data, error, loading, reload, setData } = useAsync(() => api.get<{ items: AppNotification[]; total: number; unread: number }>(`/api/notifications?limit=100&category=${cat}&unread_only=${unreadOnly}`), [cat, unreadOnly], undefined, true);
  const patch = (fn: (items: AppNotification[]) => AppNotification[]) => setData((d) => (d ? { ...d, items: fn(d.items) } : d));
  const settle = () => { unreadStore.refresh(); reload(true); };
  // Every action updates the screen and the red badges first (optimistic), then confirms with the server.
  const open = async (n: AppNotification) => {
    if (!n.is_read) { unreadStore.adjust(-1); patch((it) => it.map((x) => (x.id === n.id ? { ...x, is_read: true } : x))); api.post(`/api/notifications/${n.id}/read`).catch(() => {}).finally(settle); }
    if (n.link) nav(n.link);
  };
  const toggle = async (n: AppNotification) => {
    const nowRead = !n.is_read;
    unreadStore.adjust(nowRead ? -1 : 1);
    patch((it) => it.map((x) => (x.id === n.id ? { ...x, is_read: nowRead } : x)));
    try { await api.post(`/api/notifications/${n.id}/read?read=${nowRead}`); } catch (e: any) { toast("error", e.message); }
    settle();
  };
  const del = async (n: AppNotification) => {
    if (!n.is_read) unreadStore.adjust(-1);
    patch((it) => it.filter((x) => x.id !== n.id));
    try { await api.del(`/api/notifications/${n.id}`); } catch (e: any) { toast("error", e.message); }
    settle();
  };
  const readAll = async () => {
    unreadStore.set(0); patch((it) => it.map((x) => ({ ...x, is_read: true })));
    try { await api.post("/api/notifications/read-all"); } catch (e: any) { toast("error", e.message); }
    settle();
  };
  return (
    <div className="stack">
      <div className="page-title"><div><h1>Notifications</h1><p className="muted">Mentions, assignments, reviews and AI run results. They are kept until you delete them.</p></div>
        <button className="btn" onClick={readAll} disabled={!unread}><Check size={16} /> Mark all as read</button></div>
      <div className="card row spread">
        <div className="pill-tabs">{CATS.map(([k, l]) => <button key={k} className="pill" aria-pressed={cat === k} onClick={() => setCat(k)}>{l}</button>)}</div>
        <label className="row small"><input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} /> Unread only</label>
      </div>
      {loading ? <PageLoading /> : error || !data ? <ErrorBox message={error || "Failed"} onRetry={reload} /> : data.items.length === 0 ? (
        <EmptyState title="Nothing here" text={unreadOnly || cat !== "all" ? "No notifications match these filters." : "You will be notified when someone mentions you, assigns you a task or requests a review."} />
      ) : (
        <div className="card" style={{ padding: 0 }}>
          {data.items.map((n) => (
            <div key={n.id} className="row" style={{ padding: "0.8rem 1rem", borderBottom: "1px solid var(--line)", background: n.is_read ? undefined : "var(--brand-soft)", flexWrap: "nowrap" }}>
              <Avatar person={n.actor} size={34} />
              <button onClick={() => open(n)} style={{ flex: 1, textAlign: "left", background: "none", border: "none", cursor: "pointer", font: "inherit", minWidth: 0 }}>
                <div style={{ fontWeight: n.is_read ? 500 : 700 }}>{n.title}</div>
                {n.body && <div className="muted small" style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{n.body}</div>}
                <div className="muted small" title={fmtDateTime(n.created_at)}>{timeAgo(n.created_at)}</div>
              </button>
              <button className="btn sm" onClick={() => toggle(n)}>{n.is_read ? "Mark unread" : "Mark read"}</button>
              <button className="btn sm icon" onClick={() => del(n)} aria-label="Delete notification"><Trash2 size={15} /></button>
            </div>))}
        </div>)}
    </div>
  );
}

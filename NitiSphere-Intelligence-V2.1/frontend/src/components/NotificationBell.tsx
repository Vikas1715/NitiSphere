import { Bell, Check } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../services/api";
import { unreadStore, useUnread } from "../services/unread";
import { AppNotification } from "../types";
import { timeAgo } from "../utils/format";
import { Avatar } from "./Avatar";
import styles from "./NotificationBell.module.css";

export { useUnread };

export function NotificationBell() {
  const { unread } = useUnread();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<AppNotification[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const nav = useNavigate();
  const load = useCallback(async () => {
    try { setItems((await api.get<{ items: AppNotification[] }>("/api/notifications?limit=8")).items); setErr(null); } catch (e: any) { setErr(e.message); }
  }, []);
  useEffect(() => { if (open) load(); }, [open, load]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (open && ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", h); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open]);
  const openItem = async (n: AppNotification) => {
    if (!n.is_read) {
      // update the badge and the list straight away; the server call confirms it in the background
      unreadStore.adjust(-1);
      setItems((cur) => cur && cur.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)));
      api.post(`/api/notifications/${n.id}/read`).catch(() => {}).finally(() => unreadStore.refresh());
    }
    setOpen(false); if (n.link) nav(n.link);
  };
  const readAll = async () => {
    unreadStore.set(0);
    setItems((cur) => cur && cur.map((x) => ({ ...x, is_read: true })));
    try { await api.post("/api/notifications/read-all"); } catch (e: any) { setErr(e.message); }
    unreadStore.refresh(); load();
  };
  return (
    <div className={styles.wrap} ref={ref}>
      <button className="btn icon" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        <Bell size={19} />{unread > 0 && <span className={styles.count}>{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className={styles.panel} role="dialog" aria-label="Notifications">
          <div className={styles.head}><strong>Notifications</strong><button className="btn link small" onClick={readAll} disabled={!unread}><Check size={14} /> Mark all read</button></div>
          {err && <div className="alert error" style={{ margin: 8 }}>{err}</div>}
          {!items && !err && <div className="center" style={{ padding: 20 }}><span className="spinner" /></div>}
          {items && items.length === 0 && <p className="muted" style={{ padding: 20, textAlign: "center" }}>You are all caught up. New mentions, assignments and reviews will appear here.</p>}
          <ul className={styles.list}>
            {items?.map((n) => (
              <li key={n.id}><button className={`${styles.item} ${n.is_read ? "" : styles.unread}`} onClick={() => openItem(n)}>
                <Avatar person={n.actor} size={30} /><span className={styles.txt}><span>{n.title}</span><span className="muted small">{timeAgo(n.created_at)}</span></span>
                {!n.is_read && <span className={styles.dot} aria-label="Unread" />}
              </button></li>))}
          </ul>
          <div className={styles.foot}><Link to="/notifications" onClick={() => setOpen(false)}>View all notifications</Link></div>
        </div>)}
    </div>
  );
}

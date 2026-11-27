import { BookOpen, FileText, History, LayoutDashboard, ListChecks, LogOut, Menu, PlusCircle, Settings, Shield, Users, Bell, X, HelpCircle } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Avatar, clearAvatarCache } from "../components/Avatar";
import { BrandLogo, BrandMark } from "../components/Brand";
import { GlobalSearch } from "../components/GlobalSearch";
import { NotificationBell } from "../components/NotificationBell";
import { useAuth } from "../services/auth";
import { useUnread, useUnreadSync } from "../services/unread";
import { prefetchPages } from "../services/prefetch";
import { PageLoading } from "../components/ui";
import styles from "./AppLayout.module.css";

export function AppLayout() {
  const { user, signOut, config } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(() => { try { return localStorage.getItem("nitisphere_sidebar") === "collapsed"; } catch { return false; } });
  const [tip, setTip] = useState<{ text: string; top: number } | null>(null);
  useUnreadSync(!!user);
  useEffect(() => { prefetchPages(); }, []);
  useEffect(() => { try { localStorage.setItem("nitisphere_sidebar", collapsed ? "collapsed" : "expanded"); } catch { /* storage unavailable */ } }, [collapsed]);
  const isMobile = () => window.matchMedia("(max-width: 900px)").matches;
  // One button: opens the drawer on phones, collapses / expands the sidebar on larger screens.
  const toggleNav = () => { if (isMobile()) setOpen((o) => !o); else { setCollapsed((c) => !c); setTip(null); } };
  const showTip = (e: React.MouseEvent | React.FocusEvent) => {
    if (!collapsed || isMobile()) return;
    const el = (e.target as HTMLElement).closest("[data-tip]") as HTMLElement | null;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setTip({ text: el.dataset.tip || "", top: r.top + r.height / 2 });
  };
  const link = ({ isActive }: { isActive: boolean }) => `${styles.link} ${isActive ? styles.active : ""}`;
  const close = () => setOpen(false);
  const person = user ? { id: user.id, name: user.full_name || user.email, email: user.email, avatar_version: user.avatar_version ?? null, oauth_avatar_url: user.oauth_avatar_url } : null;
  return (
    <div className={styles.shell}>
      <a href="#main" className={styles.skip}>Skip to content</a>
      {open && <div className={styles.scrim} onClick={close} aria-hidden="true" />}
      <aside className={`${styles.sidebar} ${open ? styles.open : ""} ${collapsed ? styles.collapsed : ""}`} aria-label="Sidebar">
        <div className={styles.brand}>{collapsed ? <Link to="/" className={styles.markLink} aria-label="NitiSphere Intelligence home"><BrandMark size={40} /></Link> : <BrandLogo width={168} to="/" />}<button className={styles.closeBtn} onClick={close} aria-label="Close navigation"><X size={20} /></button></div>
        <nav aria-label="Main" onMouseOver={showTip} onMouseOut={() => setTip(null)} onFocus={showTip} onBlur={() => setTip(null)}>
          <NavLink to="/" end className={link} onClick={close} data-tip="Dashboard"><LayoutDashboard size={18} /><span className={styles.label}>Dashboard</span></NavLink>
          <NavLink to="/projects/new" className={link} onClick={close} data-tip="New project"><PlusCircle size={18} /><span className={styles.label}>New project</span></NavLink>
          <NavLink to="/projects" end className={link} onClick={close} data-tip="Projects"><History size={18} /><span className={styles.label}>Projects</span></NavLink>
          <NavLink to="/tasks" className={link} onClick={close} data-tip="My tasks"><ListChecks size={18} /><span className={styles.label}>My tasks</span></NavLink>
          <NavLink to="/team" className={link} onClick={close} data-tip="Team"><Users size={18} /><span className={styles.label}>Team</span></NavLink>
          <NavLink to="/reports" className={link} onClick={close} data-tip="Reports"><FileText size={18} /><span className={styles.label}>Reports</span></NavLink>
          <NavLink to="/notifications" className={link} onClick={close} data-tip="Notifications"><NavBadge /></NavLink>
          <div className={styles.sep} />
          <NavLink to="/help" className={link} onClick={close} data-tip="Help Centre"><BookOpen size={18} /><span className={styles.label}>Help Centre</span></NavLink>
          <NavLink to="/settings" className={link} onClick={close} data-tip="Settings"><Settings size={18} /><span className={styles.label}>Settings</span></NavLink>
          {user?.role === "admin" && <NavLink to="/admin" className={link} onClick={close} data-tip="Admin"><Shield size={18} /><span className={styles.label}>Admin</span></NavLink>}
        </nav>
        {config?.ai_mock_mode && <div className={styles.mock}><strong>MOCK AI MODE</strong><span>Outputs are samples only</span></div>}
      </aside>
      {tip && <div className={styles.tip} style={{ top: tip.top }} role="tooltip">{tip.text}</div>}
      <div className={styles.main}>
        <header className={styles.top}>
          <button className={`btn icon ${styles.burger}`} onClick={toggleNav} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} title={collapsed ? "Expand sidebar" : "Collapse sidebar"}><Menu size={20} /></button>
          <GlobalSearch />
          <div className={styles.right}>
            <Link to="/help" className="btn icon" aria-label="Help Centre" title="Help Centre"><HelpCircle size={20} /></Link>
            <NotificationBell />
            <div className={styles.userWrap}>
              <button className={styles.userBtn} onClick={() => setMenu(!menu)} aria-haspopup="true" aria-expanded={menu} aria-label="Account menu">
                <Avatar person={person} size={34} /><span className={styles.uname}>{user?.full_name || user?.email}</span>
              </button>
              {menu && (<>
                <div className={styles.scrim2} onClick={() => setMenu(false)} />
                <div className={styles.menu} role="menu">
                  <div className={styles.mhead}><strong>{user?.full_name || "Account"}</strong><span className="muted small">{user?.email}</span></div>
                  <Link role="menuitem" to="/settings" onClick={() => setMenu(false)}>Profile and settings</Link>
                  <Link role="menuitem" to="/settings?tab=notifications" onClick={() => setMenu(false)}>Notification preferences</Link>
                  <Link role="menuitem" to="/help" onClick={() => setMenu(false)}>Help Centre</Link>
                  <button role="menuitem" onClick={async () => { clearAvatarCache(); await signOut(); nav("/login"); }}><LogOut size={15} /> Log out</button>
                </div></>)}
            </div>
          </div>
        </header>
        <main id="main" className={styles.content}><Suspense fallback={<PageLoading />}><Outlet /></Suspense></main>
      </div>
    </div>
  );
}
function NavBadge() {
  const { unread } = useUnread();
  return <><span className={styles.iconWrap}><Bell size={18} />{unread > 0 && <span className={styles.dotBadge} aria-hidden="true" />}</span><span className={styles.label}>Notifications</span>{unread > 0 && <span className={styles.nbadge} aria-label={`${unread} unread`}>{unread > 99 ? "99+" : unread}</span>}</>;
}

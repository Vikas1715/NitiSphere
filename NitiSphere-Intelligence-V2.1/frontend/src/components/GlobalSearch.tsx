import { FileText, FolderKanban, ListChecks, MessageSquare, Search, User } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../services/api";
import { SearchHit } from "../types";
import styles from "./GlobalSearch.module.css";

const ICON = { project: FolderKanban, document: FileText, comment: MessageSquare, task: ListChecks, person: User };

export function GlobalSearch() {
  const [q, setQ] = useState(""); const [hits, setHits] = useState<SearchHit[] | null>(null); const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null); const [active, setActive] = useState(0);
  const ref = useRef<HTMLDivElement>(null); const nav = useNavigate();
  useEffect(() => {
    if (q.trim().length < 2) { setHits(null); setErr(null); return; }
    let live = true;
    const t = setTimeout(async () => {
      try { const r = await api.get<SearchHit[]>(`/api/search?q=${encodeURIComponent(q.trim())}`); if (live) { setHits(r); setErr(null); setActive(0); } } catch (e: any) { if (live) setErr(e.message); }
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [q]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h); return () => document.removeEventListener("mousedown", h);
  }, []);
  const go = (h: SearchHit) => { setOpen(false); setQ(""); nav(h.link); };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { setOpen(false); return; }
    if (!hits?.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    if (e.key === "Enter") go(hits[active]);
  };
  return (
    <div className={styles.wrap} ref={ref}>
      <Search size={16} className={styles.icon} />
      <input type="search" placeholder="Search projects, documents, comments, tasks, people" aria-label="Global search" value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
      {open && q.trim().length >= 2 && (
        <div className={styles.panel} role="listbox">
          {err && <div className="alert error" style={{ margin: 8 }}>{err}</div>}
          {!err && hits === null && <div className="center" style={{ padding: 16 }}><span className="spinner" /></div>}
          {hits && hits.length === 0 && <p className="muted" style={{ padding: 16, margin: 0 }}>No results for "{q}". Search covers only projects you can access.</p>}
          {hits?.map((h, i) => { const Icon = ICON[h.type]; return (
            <button key={`${h.type}-${h.id}`} role="option" aria-selected={i === active} className={`${styles.hit} ${i === active ? styles.act : ""}`} onClick={() => go(h)} onMouseEnter={() => setActive(i)}>
              <Icon size={16} /><span className={styles.t}><span>{h.title}</span><span className="muted small">{h.type}{h.subtitle ? ` · ${h.subtitle}` : ""}</span></span>
            </button>); })}
        </div>)}
    </div>
  );
}

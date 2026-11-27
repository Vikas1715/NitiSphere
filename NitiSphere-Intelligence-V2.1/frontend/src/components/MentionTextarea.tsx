import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../services/api";
import { Person } from "../types";
import { Avatar } from "./Avatar";
import styles from "./MentionTextarea.module.css";

export interface MentionRef { user_id: string; display: string }
interface Cand extends Person { user_id: string }

/** Textarea with @mention autocomplete. Only authorised project members are offered; mentions are structured (ids), not parsed from text. */
export function MentionTextarea({ projectId, value, onChange, mentions, onMentions, placeholder, label = "Comment", rows = 3 }: {
  projectId: string; value: string; onChange: (v: string) => void; mentions: MentionRef[]; onMentions: (m: MentionRef[]) => void; placeholder?: string; label?: string; rows?: number;
}) {
  const ta = useRef<HTMLTextAreaElement>(null);
  const [cands, setCands] = useState<Cand[]>([]); const [open, setOpen] = useState(false); const [active, setActive] = useState(0);
  const [query, setQuery] = useState<{ start: number; q: string } | null>(null);
  const [all, setAll] = useState<Cand[] | null>(null);
  useEffect(() => { let live = true; api.get<Cand[]>(`/api/projects/${projectId}/mentionable`).then((r) => live && setAll(r)).catch(() => live && setAll([])); return () => { live = false; }; }, [projectId]);
  const filtered = useMemo(() => (all ?? []).filter((c) => !query || c.name.toLowerCase().includes(query.q.toLowerCase()) || (c.email || "").toLowerCase().includes(query.q.toLowerCase())).slice(0, 6), [all, query]);
  useEffect(() => { setCands(filtered); setActive(0); }, [filtered]);

  const detect = (text: string, caret: number) => {
    const before = text.slice(0, caret); const m = /(^|\s)@([^\s@]{0,30})$/.exec(before);
    if (m) { setQuery({ start: caret - m[2].length - 1, q: m[2] }); setOpen(true); } else { setQuery(null); setOpen(false); }
  };
  const pick = (c: Cand) => {
    if (!query || !ta.current) return;
    const caret = ta.current.selectionStart; const name = c.name;
    const next = value.slice(0, query.start) + `@${name} ` + value.slice(caret);
    onChange(next);
    if (!mentions.some((m) => m.user_id === c.user_id)) onMentions([...mentions, { user_id: c.user_id, display: name }]);
    setOpen(false); setQuery(null);
    requestAnimationFrame(() => { const pos = query.start + name.length + 2; ta.current?.focus(); ta.current?.setSelectionRange(pos, pos); });
  };
  const change = (v: string, caret: number) => {
    onChange(v); detect(v, caret);
    onMentions(mentions.filter((m) => v.includes(`@${m.display}`))); // drop mentions whose text was deleted
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (!open || !cands.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % cands.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a - 1 + cands.length) % cands.length); }
    else if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); pick(cands[active]); }
    else if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
  };
  return (
    <div className={styles.wrap}>
      <textarea ref={ta} rows={rows} value={value} placeholder={placeholder ?? "Write a comment. Type @ to mention a team member."} aria-label={label}
        onChange={(e) => change(e.target.value, e.target.selectionStart)} onKeyDown={onKey} onClick={(e) => detect(value, (e.target as HTMLTextAreaElement).selectionStart)} aria-autocomplete="list" aria-expanded={open} />
      {open && (
        <ul className={styles.list} role="listbox" aria-label="Team members">
          {all === null && <li className="muted small" style={{ padding: 10 }}>Loading team...</li>}
          {all && cands.length === 0 && <li className="muted small" style={{ padding: 10 }}>No matching team member. Only people on this project can be mentioned.</li>}
          {cands.map((c, i) => (
            <li key={c.user_id} role="option" aria-selected={i === active}>
              <button type="button" className={`${styles.opt} ${i === active ? styles.act : ""}`} onMouseDown={(e) => { e.preventDefault(); pick(c); }}>
                <Avatar person={c} size={26} /><span><strong>{c.name}</strong><br /><span className="muted small">{c.email}</span></span>
              </button>
            </li>))}
        </ul>)}
    </div>
  );
}

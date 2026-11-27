import { useEffect, useState } from "react";
import { api } from "../services/api";

export interface PersonLike { id?: string | null; name?: string; full_name?: string; email?: string; avatar_version?: number | null; oauth_avatar_url?: string | null }

const cache = new Map<string, string>(); // `${id}:${version}` -> blob URL
const pending = new Map<string, Promise<string | null>>();

export function initials(name?: string, email?: string) {
  const src = (name || email || "?").replace(/@.*/, "").trim();
  const parts = src.split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
const PALETTE = ["#ffc107", "#ffd54f", "#ffe082", "#f0c36a", "#e6b84a", "#d4a537"];
function colourFor(s: string) { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return PALETTE[h % PALETTE.length]; }

async function fetchAvatar(id: string, version: number): Promise<string | null> {
  const key = `${id}:${version}`;
  if (cache.has(key)) return cache.get(key)!;
  if (!pending.has(key)) {
    pending.set(key, api.blob(`/api/users/${id}/avatar`).then((b) => { const u = URL.createObjectURL(b); cache.set(key, u); return u; }).catch(() => null).finally(() => pending.delete(key)));
  }
  return pending.get(key)!;
}
export function clearAvatarCache() { cache.forEach((u) => URL.revokeObjectURL(u)); cache.clear(); }

/** Uploaded picture (fetched with auth), else OAuth picture, else initials. Never blocks the UI. */
export function Avatar({ person, size = 32, title }: { person?: PersonLike | null; size?: number; title?: string }) {
  const name = person?.name || person?.full_name || "";
  const [src, setSrc] = useState<string | null>(person?.id && person.avatar_version ? cache.get(`${person.id}:${person.avatar_version}`) ?? null : null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true; setFailed(false);
    if (person?.id && person.avatar_version) fetchAvatar(person.id, person.avatar_version).then((u) => { if (live) setSrc(u); }); else setSrc(null);
    return () => { live = false; };
  }, [person?.id, person?.avatar_version]);
  const url = src || (!person?.avatar_version && person?.oauth_avatar_url && !failed ? person.oauth_avatar_url : null);
  const base = { width: size, height: size, borderRadius: "50%", flexShrink: 0 } as const;
  const label = title ?? (name || person?.email || "User");
  if (url) return <img src={url} alt={label} title={label} referrerPolicy="no-referrer" onError={() => (src ? setSrc(null) : setFailed(true))} style={{ ...base, objectFit: "cover", border: "1px solid var(--line)" }} />;
  return (
    <span role="img" aria-label={label} title={label} style={{ ...base, display: "inline-flex", alignItems: "center", justifyContent: "center", background: colourFor(person?.email || name || "x"), color: "#14171c", fontWeight: 700, fontSize: Math.max(10, size * 0.38), userSelect: "none" }}>
      {initials(name, person?.email)}
    </span>
  );
}

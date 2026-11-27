export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "-");
export const fmtDateTime = (s?: string | null) => (s ? new Date(s).toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "-");
export const fmtSize = (n: number) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** Body markup shared with the PDF/DOCX renderers: blank line = paragraph, "- " = bullet, "### " = sub-heading. */
export type Block = { kind: "p" | "b" | "h"; text: string };
export function parseBody(body: string): Block[] {
  const out: Block[] = []; let para: string[] = [];
  const flush = () => { if (para.length) { out.push({ kind: "p", text: para.join(" ") }); para = []; } };
  for (const raw of (body || "").split("\n")) {
    const s = raw.trimEnd();
    if (s.startsWith("### ")) { flush(); out.push({ kind: "h", text: s.slice(4).trim() }); }
    else if (s.startsWith("- ")) { flush(); out.push({ kind: "b", text: s.slice(2).trim() }); }
    else if (!s.trim()) flush();
    else para.push(s.trim());
  }
  flush();
  return out;
}

export function timeAgo(s?: string | null, now: number = Date.now()): string {
  if (!s) return "";
  const sec = Math.max(0, Math.round((now - new Date(s).getTime()) / 1000));
  if (sec < 60) return "just now";
  if (sec < 3600) return `${Math.floor(sec / 60)} min ago`;
  if (sec < 86400) return `${Math.floor(sec / 3600)} h ago`;
  if (sec < 7 * 86400) return `${Math.floor(sec / 86400)} d ago`;
  return fmtDate(s);
}

/** Split a comment body into text and @mention segments for rendering (structured mentions only). */
export function splitMentions(body: string, mentions: { display: string }[]): { text: string; mention: boolean }[] {
  const names = mentions.map((m) => `@${m.display}`).filter(Boolean);
  if (!names.length) return [{ text: body, mention: false }];
  const re = new RegExp(`(${names.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
  return body.split(re).filter((t) => t !== "").map((t) => ({ text: t, mention: names.includes(t) }));
}

/** "Completed the Appraisal stage" -> "completed ..." but keep acronyms ("AI assessment ...") intact. */
export const lcFirst = (t: string) => (t.length > 1 && t[1] === t[1].toUpperCase() && t[1] !== t[1].toLowerCase() ? t : t.charAt(0).toLowerCase() + t.slice(1));

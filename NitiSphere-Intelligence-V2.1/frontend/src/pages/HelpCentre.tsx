import { ArrowLeft, ArrowRight, BookOpen, ChevronDown, ChevronRight, FileText, FolderOpen, Layers, Lightbulb, LifeBuoy, Rocket, Search, ShieldCheck, UserCircle, Users } from "lucide-react";
import { ReactNode, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import data from "../help/articles.json";
import { EmptyState } from "../components/ui";
import styles from "./HelpCentre.module.css";

interface Article { id: string; category: string; title: string; summary: string; body: string[]; steps: string[]; links: { label: string; to: string }[]; faq: { q: string; a: string }[]; tips: string[] }
const ARTICLES = data.articles as Article[];
const CATS = data.categories as { id: string; title: string }[];
const ICONS: Record<string, ReactNode> = {
  start: <Rocket size={17} />, projects: <FolderOpen size={17} />, stages: <Layers size={17} />, reports: <FileText size={17} />,
  team: <Users size={17} />, account: <UserCircle size={17} />, platform: <ShieldCheck size={17} />,
};
const icon = (id: string, size = 17) => (ICONS[id] ? ICONS[id] : <BookOpen size={size} />);

export function HelpCentre() {
  const { topic } = useParams(); const nav = useNavigate();
  const [q, setQ] = useState(""); const [cat, setCat] = useState("all");
  const article = ARTICLES.find((a) => a.id === topic);
  const results = useMemo(() => {
    const t = q.trim().toLowerCase();
    return ARTICLES.filter((a) => (cat === "all" || a.category === cat) && (!t || [a.title, a.summary, ...a.body, ...a.steps, ...a.tips, ...a.faq.flatMap((f) => [f.q, f.a])].join(" ").toLowerCase().includes(t)));
  }, [q, cat]);

  if (topic) {
    if (!article) return <div className="stack"><EmptyState title="Help article not found" action={<Link className="btn" to="/help">Back to Help Centre</Link>} /></div>;
    const idx = ARTICLES.findIndex((a) => a.id === article.id); const prev = ARTICLES[idx - 1]; const next = ARTICLES[idx + 1];
    const catTitle = CATS.find((c) => c.id === article.category)?.title;
    const siblings = ARTICLES.filter((a) => a.category === article.category);
    return (
      <div className="stack">
        <div className={styles.crumbs}><Link to="/help">Help Centre</Link><ChevronRight size={14} />{catTitle}<ChevronRight size={14} /><span style={{ color: "var(--ink)", fontWeight: 600 }}>{article.title}</span></div>
        <div className={styles.layout}>
          <aside className={styles.side} aria-label="Articles in this category">
            <h4>{catTitle}</h4>
            {siblings.map((a) => <Link key={a.id} to={`/help/${a.id}`} className={a.id === article.id ? styles.cur : ""} aria-current={a.id === article.id ? "page" : undefined}>{a.title}</Link>)}
            <Link to="/help" className={styles.back}><ArrowLeft size={14} /> All help topics</Link>
          </aside>
          <div>
            <article className={styles.article}>
              <header className={styles.aHead}>
                <span className={styles.cat}>{icon(article.category, 12)} {catTitle}</span>
                <h1>{article.title}</h1><p>{article.summary}</p>
              </header>
              <div className={styles.aBody}>
                {article.body.map((p, i) => <p key={i}>{p}</p>)}
                {article.steps.length > 0 && <div><h3>Step by step</h3><ol className={styles.steps}>{article.steps.map((s, i) => <li key={i}>{s}</li>)}</ol></div>}
                {article.tips.length > 0 && <div className={styles.tips}><strong><Lightbulb size={16} /> Good to know</strong><ul>{article.tips.map((t, i) => <li key={i}>{t}</li>)}</ul></div>}
                {article.faq.length > 0 && <div><h3>Questions</h3><div className={styles.faq}>{article.faq.map((f, i) => <Faq key={i} q={f.q} a={f.a} />)}</div></div>}
                {article.links.length > 0 && <div className={styles.related}>{article.links.map((l) => <Link key={l.to} className="btn primary" to={l.to}>{l.label} <ArrowRight size={14} /></Link>)}</div>}
              </div>
            </article>
            <div className={styles.pager}>
              {prev ? <Link className={styles.pg} to={`/help/${prev.id}`}><small><ArrowLeft size={12} /> Previous</small><strong>{prev.title}</strong></Link> : <span />}
              {next && <Link className={`${styles.pg} ${styles.next}`} to={`/help/${next.id}`}><small>Next <ArrowRight size={12} /></small><strong>{next.title}</strong></Link>}
            </div>
          </div>
        </div>
      </div>
    );
  }

  const start = ["introduction", "create-project", "upload-documents", "run-all", "approve-output", "reports"].map((id) => ARTICLES.find((a) => a.id === id)).filter(Boolean) as Article[];
  return (
    <div className="stack">
      <section className={styles.hero}>
        <div className={styles.eyebrow}><LifeBuoy size={15} /> Help Centre</div>
        <h1>How can we help you today?</h1>
        <p>Guides for every feature of NitiSphere Intelligence: projects, evidence, the six stages, reports, teamwork and your account.</p>
        <div className={styles.searchBox}>
          <Search size={18} className={styles.searchIcon} />
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search help articles, e.g. approve, mention, invite" aria-label="Search help articles" />
        </div>
        <div className={styles.count}>{q || cat !== "all" ? `${results.length} article${results.length === 1 ? "" : "s"} found` : `${ARTICLES.length} articles in ${CATS.length} categories`}</div>
      </section>

      <div className={styles.chips} role="group" aria-label="Filter by category">
        <button className={styles.chip} aria-pressed={cat === "all"} onClick={() => setCat("all")}>All topics</button>
        {CATS.map((c) => <button key={c.id} className={styles.chip} aria-pressed={cat === c.id} onClick={() => setCat(c.id)}>{icon(c.id, 14)} {c.title}</button>)}
      </div>

      {!q && cat === "all" && (
        <section className={styles.start}>
          <h2><Rocket size={19} /> Getting started in six steps</h2>
          <div className={styles.startGrid}>{start.map((a, i) => (
            <Link key={a.id} to={`/help/${a.id}`} className={styles.startItem}><span className={styles.num}>{i + 1}</span><span><strong>{a.title}</strong><span className={styles.s}>{a.summary}</span></span></Link>))}
          </div>
        </section>)}

      {results.length === 0 ? <EmptyState title="No articles match" text="Try different words or choose All topics." /> : (
        CATS.filter((c) => results.some((r) => r.category === c.id)).map((c) => {
          const list = results.filter((r) => r.category === c.id);
          return (
            <section key={c.id}>
              <div className={styles.secHead}><span className={styles.secIcon}>{icon(c.id)}</span><h2>{c.title}</h2><span className={styles.n}>{list.length} article{list.length === 1 ? "" : "s"}</span></div>
              <div className={styles.cards}>{list.map((a) => (
                <button key={a.id} className={styles.topic} onClick={() => nav(`/help/${a.id}`)}>
                  <h3>{a.title}</h3><p>{a.summary}</p><span className={styles.go}>Read guide <ArrowRight size={13} /></span>
                </button>))}
              </div>
            </section>);
        }))}
    </div>
  );
}

function Faq({ q, a }: { q: string; a: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.faqItem}>
      <button className={styles.faqQ} onClick={() => setOpen(!open)} aria-expanded={open}>{q}<ChevronDown size={17} /></button>
      {open && <div className={styles.faqA}>{a}</div>}
    </div>
  );
}

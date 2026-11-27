"""Optional external research. Uploaded documents stay primary; external items are always labelled."""
import re
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import STAGES
from app.models import EvidenceItem, Project

STAGE_TERMS = {"rationale": "problem causes evidence", "objective": "objectives outcomes targets",
               "appraisal": "costs benefits options impact", "monitoring": "monitoring indicators data",
               "evaluation": "evaluation methodology impact", "feedback": "lessons learned review"}


def _clean(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def search(query: str, limit: int = 3) -> list[dict]:
    s = get_settings()
    prov = s.EXTERNAL_SEARCH_PROVIDER.lower()
    if prov == "none":
        raise RuntimeError("External search is disabled (EXTERNAL_SEARCH_PROVIDER=none)")
    if prov == "brave":
        if not s.BRAVE_SEARCH_API_KEY:
            raise RuntimeError("BRAVE_SEARCH_API_KEY is not set")
        r = httpx.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": limit}, timeout=30,
                      headers={"X-Subscription-Token": s.BRAVE_SEARCH_API_KEY, "Accept": "application/json"})
        r.raise_for_status()
        return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": _clean(x.get("description", "")),
                 "org": urlparse(x.get("url", "")).netloc, "date": x.get("page_age", "") or ""}
                for x in r.json().get("web", {}).get("results", [])[:limit]]
    r = httpx.get("https://en.wikipedia.org/w/api.php", timeout=30, headers={"User-Agent": "RIA-Platform/1.0"},
                  params={"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": limit})
    r.raise_for_status()
    out = []
    for x in r.json().get("query", {}).get("search", []):
        out.append({"title": x["title"], "url": f"https://en.wikipedia.org/wiki/{x['title'].replace(' ', '_')}",
                    "snippet": _clean(x.get("snippet", "")), "org": "Wikipedia (general reference)",
                    "date": (x.get("timestamp") or "")[:10]})
    return out


def run_external_research(db: Session, project: Project, user_id: str | None, queries: list[str] | None = None,
                          stages: list[str] | None = None) -> str:
    """Searches only where evidence is missing/insufficient (or for explicit queries)."""
    s = get_settings()
    plan: list[tuple[str, str]] = []
    if queries:
        plan = [(q, (stages or ["rationale"])[0]) for q in queries]
    else:
        for st in (stages or STAGES):
            n = db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.stage == st,
                                              EvidenceItem.kind.in_(["fact", "finding", "statistic"]),
                                              EvidenceItem.source_type == "uploaded").count()
            if n < s.EXTERNAL_MIN_EVIDENCE_PER_STAGE:
                plan.append((f"{project.issue} {project.sector} {STAGE_TERMS[st]}"[:200], st))
    if not plan:
        return "External research: uploaded evidence appeared sufficient for every stage, so no external search was run."
    added = 0
    try:
        for q, st in plan:
            for hit in search(q):
                if db.query(EvidenceItem).filter_by(project_id=project.id, source_url=hit["url"], stage=st).first():
                    continue
                db.add(EvidenceItem(project_id=project.id, stage=st, kind="finding", source_type="external",
                                    text=f"[Search snippet - verify against the full source] {hit['snippet']}"[:1500],
                                    source_title=hit["title"], source_url=hit["url"], source_org=hit["org"],
                                    source_date=hit["date"]))
                added += 1
        db.commit()
        return f"External research added {added} clearly-labelled external item(s)."
    except Exception as e:
        db.rollback()
        for _, st in plan[:6]:
            db.add(EvidenceItem(project_id=project.id, stage=st, kind="gap", source_type="external",
                                text=f"External research was unavailable ({type(e).__name__}); the information gap remains.",
                                source_title="External research"))
        db.commit()
        return "External research was unavailable; continuing with uploaded documents and flagging information gaps."

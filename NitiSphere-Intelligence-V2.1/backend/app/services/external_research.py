"""Optional external research. Uploaded documents stay primary; external items are always labelled."""
import logging
import re
import time
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import STAGES
from app.models import EvidenceItem, Project

log = logging.getLogger("external_research")

STOP = set("the a an and or of to in for on with by is are was were be been that this these those it its as at from into than should would could can may will how what which who whom their there about over under between across and/or".split())


def keywords(text: str, n: int = 6) -> str:
    """Wikipedia full-text search ANDs every word, so a whole sentence returns nothing; keep a few distinctive words."""
    seen, out = set(), []
    for w in re.findall(r"[A-Za-z][A-Za-z-]{3,}", text or ""):
        lw = w.lower()
        if lw in STOP or lw in seen:
            continue
        seen.add(lw); out.append(w)
        if len(out) >= n:
            break
    return " ".join(out)


STAGE_TERMS = {"rationale": "problem causes evidence", "objective": "objectives outcomes targets",
               "appraisal": "costs benefits options impact", "monitoring": "monitoring indicators data",
               "evaluation": "evaluation methodology impact", "feedback": "lessons learned review"}


def _clean(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def _retry_delay(r: httpx.Response, attempt: int) -> float:
    ra = r.headers.get("Retry-After", "")
    if ra.isdigit():
        return min(float(ra), 10.0)
    return 1.5 * (attempt + 1)


def _get(url: str, **kw) -> httpx.Response:
    """GET with a descriptive User-Agent (Wikimedia answers generic/cloud-looking clients with 403/429), a connect/read
    timeout, and up to 3 attempts on 429/5xx/network errors. Non-retryable errors (e.g. 403) are raised at once. The status
    and a short response excerpt are logged (never request headers, so API keys cannot leak)."""
    ua = get_settings().EXTERNAL_USER_AGENT
    kw.setdefault("headers", {}).setdefault("User-Agent", ua)
    host = urlparse(url).netloc
    last: Exception | None = None
    for i in range(3):
        try:
            r = httpx.get(url, timeout=httpx.Timeout(20.0, connect=8.0), **kw)
        except httpx.HTTPError as e:
            last = e
            log.warning("External search network error from %s (attempt %d/3): %s", host, i + 1, type(e).__name__)
            if i < 2:
                time.sleep(1.5 * (i + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504) and i < 2:
            log.warning("External search HTTP %d from %s (attempt %d/3); retrying", r.status_code, host, i + 1)
            time.sleep(_retry_delay(r, i)); continue
        if r.status_code >= 400:
            log.error("External search HTTP %d from %s: %s", r.status_code, host, re.sub(r"\s+", " ", r.text or "")[:300])
        r.raise_for_status()
        return r
    raise last  # type: ignore[misc]


def describe_error(e: Exception) -> str:
    if isinstance(e, httpx.HTTPStatusError):
        return f"HTTP {e.response.status_code} from {urlparse(str(e.request.url)).netloc}"
    if isinstance(e, httpx.TimeoutException):
        return "timed out"
    return type(e).__name__


def search(query: str, limit: int = 3) -> list[dict]:
    s = get_settings()
    prov = s.EXTERNAL_SEARCH_PROVIDER.lower()
    if prov == "none":
        raise RuntimeError("External search is disabled (EXTERNAL_SEARCH_PROVIDER=none)")
    if prov == "brave":
        try:
            return _brave(query, limit)
        except Exception as e:   # configured fallback: Wikipedia results stay labelled as such; the failure is logged, not hidden
            log.error("Brave search failed (%s); falling back to Wikipedia", describe_error(e))
    return _wikipedia(query, limit)


def _brave(query: str, limit: int) -> list[dict]:
    s = get_settings()
    if not s.BRAVE_SEARCH_API_KEY:
        raise RuntimeError("BRAVE_SEARCH_API_KEY is not set")
    r = _get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": limit},
             headers={"X-Subscription-Token": s.BRAVE_SEARCH_API_KEY, "Accept": "application/json"})
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": _clean(x.get("description", "")),
             "org": urlparse(x.get("url", "")).netloc, "date": x.get("page_age", "") or ""}
            for x in r.json().get("web", {}).get("results", [])[:limit]]


def _wikipedia(query: str, limit: int) -> list[dict]:
    r = _get("https://en.wikipedia.org/w/api.php",
             params={"action": "query", "list": "search", "srsearch": keywords(query, 6) or query, "format": "json", "srlimit": limit})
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
                plan.append((f"{project.sector} {keywords(project.issue, 4)} {STAGE_TERMS[st].split()[0]}"[:200], st))
    if not plan:
        return "External research: uploaded evidence appeared sufficient for every stage, so no external search was run."
    added, failures = 0, []
    for q, st in plan:
        try:
            hits = search(q)
        except Exception as e:   # one failing query must not discard the others
            failures.append((st, describe_error(e)))
            log.warning("External search failed for stage %s: %s", st, describe_error(e))
            continue
        for hit in hits:
            if db.query(EvidenceItem).filter_by(project_id=project.id, source_url=hit["url"], stage=st).first():
                continue
            db.add(EvidenceItem(project_id=project.id, stage=st, kind="finding", source_type="external",
                                text=f"[Search snippet - verify against the full source] {hit['snippet']}"[:1500],
                                source_title=hit["title"], source_url=hit["url"], source_org=hit["org"], source_date=hit["date"]))
            added += 1
    for st, why in failures:   # honest, de-duplicated gap markers (one per stage, with the real reason)
        text = f"External research was unavailable ({why}); the information gap remains."
        if not db.query(EvidenceItem).filter_by(project_id=project.id, stage=st, kind="gap", source_type="external", text=text).first():
            db.add(EvidenceItem(project_id=project.id, stage=st, kind="gap", source_type="external", text=text, source_title="External research"))
    db.commit()
    if failures and not added:
        return f"External research was unavailable ({failures[0][1]}); continuing with uploaded documents and flagging information gaps."
    msg = f"External research added {added} clearly-labelled external item(s)."
    return msg + (f" {len(failures)} search(es) failed." if failures else "")

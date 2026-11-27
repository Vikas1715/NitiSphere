"""Document Intelligence Agent: turns extracted chunks into a sourced evidence library.

Page/section references always come from the stored chunk, never from the model.
"""
import re

from sqlalchemy.orm import Session

from app.agents.schemas import ConflictResult, IntelResult
from app.ai_providers.base import AllProvidersUnavailable, InvalidModelOutput, LLMRequest
from app.ai_providers.manager import manager
from app.core.config import get_settings
from app.core.constants import STAGES, scrub_obj
from app.models import Document, DocumentChunk, EvidenceItem, Project

INTEL_SYSTEM = """You are the Document Intelligence Agent for an RIA platform. Read the numbered source excerpts and extract
facts, findings and statistics that are relevant to a policy appraisal. Rules:
- Only extract what is stated in the excerpt. Quote or closely paraphrase; never add outside knowledge; never invent numbers.
- Refer to the excerpt by its number in "chunk". Do not output page numbers.
- Classify each item to exactly one stage: rationale (problem, causes, stakeholders, scale), objective (goals, targets, outcomes),
  appraisal (options, costs, benefits, impacts, risks), monitoring (indicators, data sources, reporting), evaluation (methods, outcomes, impact),
  feedback (lessons, implementation challenges, reviews).
- kind is one of: fact, finding, statistic.
- Never expand the abbreviation RIA.
Reply with JSON only: {"metadata": {"title": str, "issuing_authority": str, "date": str, "document_type": str},
"findings": [{"chunk": int, "text": str, "stage": str, "kind": str}]}. Use empty strings for unknown metadata; do not guess."""

NUM = re.compile(r"\d[\d,\.]*")


def _grounded(text: str, chunk_text: str) -> bool:
    """Cheap anti-hallucination check: every number quoted must occur in the chunk."""
    nums = [n.strip(".,") for n in NUM.findall(text)]
    return all(n in chunk_text for n in nums if len(n) >= 2)


def analyse_document(db: Session, doc: Document, project: Project, user_id: str | None) -> int:
    s = get_settings()
    chunks = db.query(DocumentChunk).filter_by(document_id=doc.id).order_by(DocumentChunk.chunk_index).all()
    if not chunks:
        doc.analysis_status, doc.analysis_message = "skipped", "No extracted text to analyse."
        db.commit(); return 0
    doc.analysis_status = "running"; db.commit()
    by_idx = {c.chunk_index: c for c in chunks}
    batches, cur, size = [], [], 0
    for c in chunks:
        if size + len(c.text) > s.INTEL_CHARS_PER_CALL and cur:
            batches.append(cur); cur, size = [], 0
        cur.append(c); size += len(c.text)
    if cur:
        batches.append(cur)
    # Spread the call budget across the document instead of only reading the start.
    if len(batches) > s.INTEL_MAX_CALLS_PER_DOC:
        step = len(batches) / s.INTEL_MAX_CALLS_PER_DOC
        batches = [batches[int(i * step)] for i in range(s.INTEL_MAX_CALLS_PER_DOC)]
        doc.analysis_message = "Large document: a representative subset of sections was analysed to respect AI quota limits."
    added, is_mock = 0, False
    try:
        for bi, batch in enumerate(batches):
            body = "\n".join(f"[C{c.chunk_index}] {c.text}" for c in batch)
            req = LLMRequest(system=INTEL_SYSTEM, task="document_intelligence", tier="light", max_tokens=3000,
                             prompt=f"Project sector: {project.sector}\nIssue: {project.issue}\nDocument: {doc.filename}\n\nEXCERPTS:\n{body}",
                             project_id=project.id, user_id=user_id)
            res, resp = manager.generate_json(req, IntelResult)
            res = IntelResult.model_validate(scrub_obj(res.model_dump()))
            is_mock = is_mock or resp.is_mock
            if bi == 0 and res.metadata:
                doc.doc_metadata = {**(doc.doc_metadata or {}),
                                    **{k: v for k, v in res.metadata.items() if isinstance(v, str) and v.strip()}}
            for f in res.findings:
                ch = by_idx.get(f.chunk)
                if not ch or not f.text.strip():
                    continue
                if not resp.is_mock and not _grounded(f.text, ch.text):
                    continue
                db.add(EvidenceItem(project_id=project.id, document_id=doc.id, chunk_id=ch.id, source_type="uploaded",
                                    stage=f.stage if f.stage in STAGES else "rationale",
                                    kind=f.kind if f.kind in ("fact", "finding", "statistic") else "finding",
                                    text=f.text.strip()[:1500],
                                    page_ref=str(ch.page_number) if ch.page_number else None, section=ch.section,
                                    source_title=doc.filename, is_mock=resp.is_mock))
                added += 1
        doc.analysis_status = "done"
        if is_mock:
            doc.analysis_message = "Analysed with the MOCK provider: evidence items are sample extractions only."
        db.commit()
    except (AllProvidersUnavailable, InvalidModelOutput) as e:
        db.rollback()
        d = db.get(Document, doc.id)
        d.analysis_status, d.analysis_message = "failed", f"Not analysed: {str(e)[:400]}"
        db.commit()
        raise
    return added


CONFLICT_SYSTEM = """You compare numbered evidence items and identify genuine CONFLICTS (contradictory figures, claims or findings about the
same thing). Only report conflicts clearly visible in the text; do not speculate. Cite the two item codes. Never expand "RIA".
JSON only: {"conflicts": [{"a": "E1", "b": "E7", "description": str}]}"""


def detect_conflicts_and_gaps(db: Session, project: Project, user_id: str | None) -> dict:
    db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.kind.in_(["gap", "conflict"])).delete(synchronize_session=False)
    items = db.query(EvidenceItem).filter_by(project_id=project.id).order_by(EvidenceItem.created_at).all()
    gaps = 0
    for st in STAGES:
        n = sum(1 for e in items if e.stage == st)
        if n == 0:
            db.add(EvidenceItem(project_id=project.id, stage=st, kind="gap", source_type="uploaded",
                                text=f"No evidence was found in the uploaded documents for the {st.title()} stage.",
                                source_title="Gap analysis")); gaps += 1
    conflicts = 0
    note = ""
    if len(items) >= 2:
        subset = items[:60]
        code = {f"E{i}": e for i, e in enumerate(subset, 1)}
        body = "\n".join(f"[{c}] ({e.source_type}; {e.source_title or 'n/a'}) {e.text[:300]}" for c, e in code.items())
        try:
            res, resp = manager.generate_json(LLMRequest(system=CONFLICT_SYSTEM, prompt=body, task="conflict_detection",
                                                         tier="light", max_tokens=1500, project_id=project.id, user_id=user_id), ConflictResult)
            for c in res.conflicts[:15]:
                a, b = code.get(c.a.upper()), code.get(c.b.upper())
                if a and b and a.id != b.id:
                    ext = "external vs uploaded " if a.source_type != b.source_type else ""
                    db.add(EvidenceItem(project_id=project.id, stage=a.stage, kind="conflict", source_type="uploaded",
                                        text=f"Possible {ext}conflict: {c.description}"[:1500],
                                        related_ids=[a.id, b.id], source_title="Conflict detection", is_mock=resp.is_mock))
                    conflicts += 1
        except (AllProvidersUnavailable, InvalidModelOutput) as e:
            note = f"Conflict detection was not run: {str(e)[:200]}"
    db.commit()
    return {"gaps": gaps, "conflicts": conflicts, "note": note}


def analyse_project(project_id: str, user_id: str | None) -> None:
    """Full 'Start document analysis' job. Runs in a background task."""
    from app.database.session import SessionLocal
    from app.services.external_research import run_external_research
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            return
        project.analysis_status, project.analysis_message, project.status = "running", "", "analysing"
        if project.lifecycle == "draft":
            project.lifecycle = "active"
        db.commit()
        msgs, failed = [], 0
        docs = db.query(Document).filter(Document.project_id == project_id, Document.status.in_(["extracted", "partial"]),
                                         Document.analysis_status.in_(["pending", "failed", "running"])).all()
        try:
            for d in docs:
                try:
                    analyse_document(db, d, project, user_id)
                except (AllProvidersUnavailable, InvalidModelOutput) as e:
                    failed += 1; msgs.append(str(e)[:300])
                    break  # providers are down; stop burning quota
            res = detect_conflicts_and_gaps(db, project, user_id)
            if res["note"]:
                msgs.append(res["note"])
            if project.external_research_enabled:
                msgs.append(run_external_research(db, project, user_id))
            project.analysis_status = "failed" if failed else "done"
            project.analysis_message = " | ".join(m for m in msgs if m)[:1500]
            project.status = "in_progress"
        except Exception as e:
            db.rollback()
            project = db.get(Project, project_id)
            project.analysis_status, project.analysis_message = "failed", f"Analysis stopped unexpectedly ({type(e).__name__})."
            project.status = "in_progress"
        db.commit()

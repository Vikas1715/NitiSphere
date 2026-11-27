"""Shared machinery for the six stage agents."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session, joinedload

from app.agents.schemas import StageOutput
from app.ai_providers.base import LLMRequest
from app.ai_providers.manager import manager
from app.core.constants import BASIS_LABELS, STAGE_LABELS, MOCK_NOTICE, scrub_obj
from app.document_processing.retrieval import hybrid_rank
from app.models import DocumentChunk, EvidenceItem, Project

SYSTEM_RULES = """You are a specialist agent inside a structured policy appraisal platform that supports RIA work.
Hard rules:
- Write the abbreviation "RIA" only. Never expand it.
- Base statements about the project on the numbered evidence supplied: [E#] are evidence items already extracted from sources, [S#] are raw source excerpts. Cite codes in each finding's "evidence" list. Use ONLY codes that appear in the input. Never invent citations, page numbers, documents, statistics, laws, notifications or institutional positions.
- Evidence labelled UPLOADED comes from the user's own documents (primary source). Evidence labelled EXTERNAL comes from outside research; never describe external evidence as coming from an uploaded document.
- Set each finding's "basis" to one of: uploaded_evidence, external_evidence, methodological_guidance, indian_regulatory_reference, ai_analysis, assumption.
  * methodological_guidance: general principles from the Green Book (appraisal) or Magenta Book (evaluation). These are general methodological references, NOT an India-specific framework.
  * indian_regulatory_reference: only if the supplied evidence names it. Otherwise do not cite specific Indian laws, rules or notifications; instead list the need for sector-specific regulatory verification under information_gaps and set needs_verification=true.
  * Anything not directly supported by cited evidence must be ai_analysis or assumption.
- List missing information in information_gaps and key assumptions in assumptions. Put statements you could not support in unsupported_statements. Flag contradictory or insufficient evidence explicitly.
- Do not claim any option is definitively best; give preferred-option considerations with caveats.
- Respond with a single JSON object only (no markdown fences)."""

OUTPUT_SPEC = """JSON schema:
{"summary": str,
 "sections": [{"key": str, "title": str, "content": str (short narrative), "findings": [{"text": str, "basis": str, "evidence": ["E1","S2"], "needs_verification": bool}], "table": {"columns": [str], "rows": [[str]]} | null}],
 "assumptions": [str], "information_gaps": [str], "unsupported_statements": [str], "recommendations": [str],
 "regulatory_references": [{"title": str, "authority": str, "date": str, "section": str, "source": str, "verified": false}]}
Return one entry in "sections" for EVERY section key listed, in the same order, using the same keys."""


@dataclass
class SectionDef:
    key: str
    title: str
    guidance: str
    table: Optional[List[str]] = None


@dataclass
class StageAgent:
    stage: str
    name: str
    purpose: str
    responsibilities: List[str]
    sections: List[SectionDef]
    tier: str = "heavy"
    extra_guidance: str = ""
    query_terms: str = ""

    @property
    def label(self) -> str:
        return STAGE_LABELS[self.stage]

    def build_prompt(self, project: Project, evidence_text: str, upstream: str, instructions: str, external: bool) -> str:
        secs = "\n".join(f'- key="{s.key}" title="{s.title}": {s.guidance}'
                         + (f' (include a table with columns {s.table})' if s.table else "") for s in self.sections)
        resp = "\n".join(f"- {r}" for r in self.responsibilities)
        return f"""AGENT: {self.name} - stage {self.label}
PURPOSE: {self.purpose}
RESPONSIBILITIES:
{resp}
{self.extra_guidance}

PROJECT
Title: {project.title}
Sector: {project.sector}
Policy/regulatory issue: {project.issue}
Description: {project.description}
Initial prompt: {project.prompt}
Optional context: {project.context}
External research enabled: {external}

OUTPUT SECTIONS (all required):
{secs}

FINDINGS FROM PREVIOUS STAGES (summaries, for consistency):
{upstream or '(none yet)'}

REVIEWER INSTRUCTIONS FOR THIS RUN:
{instructions or '(none)'}

EVIDENCE:
{evidence_text or '(no evidence available - state this clearly and list what is needed)'}

{OUTPUT_SPEC}"""


def gather_evidence(db: Session, project: Project, agent: StageAgent, k: int):
    """Return (evidence_text, code_map). code_map: code -> dict describing the source."""
    own = db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.stage == agent.stage,
                                        EvidenceItem.kind != "gap").options(joinedload(EvidenceItem.document)).order_by(EvidenceItem.created_at).limit(30).all()
    others = db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.stage != agent.stage,
                                           EvidenceItem.kind != "gap").options(joinedload(EvidenceItem.document)).limit(200).all()
    query = f"{project.issue} {project.sector} {agent.query_terms}"
    extra = hybrid_rank(others, query, lambda e: e.text, k=8, group_of=lambda e: e.document_id, per_group_cap=4) if others else []
    conflicts = db.query(EvidenceItem).options(joinedload(EvidenceItem.document)).filter_by(project_id=project.id, kind="conflict").limit(8).all()
    items, seen = [], set()
    for e in own + extra + conflicts:
        if e.id not in seen:
            seen.add(e.id); items.append(e)
    code_map, lines = {}, []
    for i, e in enumerate(items, 1):
        code = f"E{i}"
        label = _label(e)
        code_map[code] = {"code": code, "type": "evidence", "evidence_id": e.id, "document_id": e.document_id,
                          "label": label, "source_type": e.source_type, "page": e.page_ref, "url": e.source_url}
        tag = "EXTERNAL" if e.source_type == "external" else "UPLOADED"
        kind = f" ({e.kind})" if e.kind in ("conflict",) else ""
        lines.append(f"[{code}] {tag}{kind} {label}: {e.text[:600]}")
    used_chunks = {e.chunk_id for e in items if e.chunk_id}
    chunks = db.query(DocumentChunk).options(joinedload(DocumentChunk.document)).filter_by(project_id=project.id).limit(1500).all()
    chunks = [c for c in chunks if c.id not in used_chunks]
    for j, c in enumerate(hybrid_rank(chunks, query, lambda c: c.text, k=k // 2, group_of=lambda c: c.document_id, per_group_cap=max(2, k // 4)), 1):
        code = f"S{j}"
        doc = c.document
        label = f"{doc.filename}, " + (f"p.{c.page_number}" if c.page_number else (c.section or "page not available"))
        code_map[code] = {"code": code, "type": "source", "chunk_id": c.id, "document_id": c.document_id,
                          "label": label, "source_type": "uploaded", "page": str(c.page_number) if c.page_number else None, "url": ""}
        lines.append(f"[{code}] UPLOADED excerpt {label}: {c.text[:900]}")
    return "\n".join(lines), code_map


def _label(e: EvidenceItem) -> str:
    if e.source_type == "external":
        return f"{e.source_title or e.source_url} ({e.source_org or 'organisation n/a'}, {e.source_date or 'date n/a'})"
    name = e.document.filename if e.document else "document"
    loc = f"p.{e.page_ref}" if e.page_ref else (e.section or "page not available")
    return f"{name}, {loc}"


def postprocess(out: StageOutput, agent: StageAgent, code_map: dict, provider: str, model: str, is_mock: bool) -> dict:
    """Validate citations, enforce basis rules, guarantee all sections exist, scrub terminology."""
    data = out.model_dump()
    unsupported = list(data["unsupported_statements"])
    used = {}
    by_key = {s["key"]: s for s in data["sections"]}
    final_sections = []
    for sd in agent.sections:
        s = by_key.get(sd.key) or {"key": sd.key, "title": sd.title, "content": "", "findings": [], "table": None}
        s["title"] = sd.title
        if not s["content"] and not s["findings"] and not s.get("table"):
            s["content"] = "No content was generated for this section; consider re-running the stage."
        for f in s["findings"]:
            valid = [c.strip().upper() for c in f["evidence"] if c.strip().upper() in code_map]
            f["evidence"] = valid
            for c in valid:
                used[c] = code_map[c]
            kinds = {code_map[c]["source_type"] for c in valid}
            basis = f["basis"]
            if basis == "uploaded_evidence" and "uploaded" not in kinds:
                f["basis"] = "ai_analysis"; f["needs_verification"] = True
                unsupported.append(f"No valid uploaded-document source for: {f['text'][:160]}")
            elif basis == "external_evidence" and "external" not in kinds:
                f["basis"] = "ai_analysis"; f["needs_verification"] = True
                unsupported.append(f"No valid external source for: {f['text'][:160]}")
            if f["basis"] == "indian_regulatory_reference" and not valid:
                f["needs_verification"] = True
        final_sections.append(s)
    for r in data["regulatory_references"]:
        r["verified"] = False  # the platform cannot verify legal texts; always requires expert verification
    data.update(sections=final_sections, unsupported_statements=unsupported,
                references=list(used.values()))
    data["meta"] = {"stage": agent.stage, "agent": agent.name, "provider": provider, "model": model,
                    "is_mock": is_mock, "generated_at": datetime.now(timezone.utc).isoformat(),
                    "evidence_available": len(code_map),
                    "notice": MOCK_NOTICE if is_mock else "AI-generated draft. Requires expert review before use.",
                    "basis_labels": BASIS_LABELS}
    if not code_map:
        data["information_gaps"].insert(0, "No evidence was available for this stage; outputs rely on AI analysis and methodology only.")
    return scrub_obj(data)


def run_agent(db: Session, project: Project, agent: StageAgent, upstream: str, instructions: str,
              user_id: Optional[str]):
    from app.core.config import get_settings
    evidence_text, code_map = gather_evidence(db, project, agent, get_settings().RETRIEVAL_TOP_K)
    prompt = agent.build_prompt(project, evidence_text, upstream, instructions, project.external_research_enabled)
    req = LLMRequest(system=SYSTEM_RULES, prompt=prompt, task=f"stage:{agent.stage}", tier=agent.tier, max_tokens=6000,
                     project_id=project.id, user_id=user_id,
                     meta={"sections": [{"key": s.key, "title": s.title, "table": s.table} for s in agent.sections],
                           "evidence_codes": list(code_map.keys()), "stage": agent.stage, "stage_label": agent.label})
    out, resp = manager.generate_json(req, StageOutput)
    return postprocess(out, agent, code_map, resp.provider, resp.model, resp.is_mock), resp

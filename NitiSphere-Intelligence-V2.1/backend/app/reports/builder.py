"""Assemble the consolidated report content (13 sections) from saved project data.

Body markup (shared by preview, PDF and DOCX): blank line = paragraph break, "- " = bullet, "### " = sub-heading.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.constants import BASIS_LABELS, MOCK_NOTICE, ORCHESTRATOR_STAGE, STAGE_LABELS, STAGES, scrub_obj
from app.models import AgentOutput, Document, EvidenceItem, Project

DISCLAIMER = ("This report was prepared with AI assistance to support expert analysis. It does not replace human judgement "
              "and does not make policy or regulatory decisions. All content requires expert review and validation before finalisation.")


def _refs_text(f: dict, refmap: dict) -> str:
    labels = [refmap[c]["label"] for c in f.get("evidence", []) if c in refmap]
    return f" [Source: {'; '.join(labels)}]" if labels else ""


def _tag(f: dict) -> str:
    t = BASIS_LABELS.get(f.get("basis", "ai_analysis"), "AI-generated analysis")
    if f.get("needs_verification") and "verification" not in t:
        t += "; needs verification"
    return f" ({t})"


def stage_body(content: dict, only_sections: list[str] | None = None) -> tuple[str, list[dict]]:
    refmap = {r["code"]: r for r in content.get("references", [])}
    lines, tables = [], []
    if content.get("summary"):
        lines += [content["summary"], ""]
    for s in content.get("sections", []):
        if only_sections is not None and s["key"] not in only_sections:
            continue
        lines.append(f"### {s['title']}")
        if s.get("content"):
            lines += [s["content"], ""]
        for f in s.get("findings", []):
            lines.append(f"- {f['text']}{_refs_text(f, refmap)}{_tag(f)}")
        if s.get("findings"):
            lines.append("")
        t = s.get("table")
        if t and t.get("columns") and t.get("rows"):
            tables.append({"caption": s["title"], "columns": t["columns"], "rows": t["rows"]})
    return "\n".join(lines).strip(), tables


def _stage_section(sec_id: int, title: str, out: AgentOutput | None, stage: str, only: list[str] | None = None) -> dict:
    if not out:
        return {"id": f"s{sec_id}", "title": title, "tables": [],
                "body": f"The {STAGE_LABELS.get(stage, stage)} stage has not been run yet. Run the stage in the project workspace to populate this section."}
    body, tables = stage_body(out.content, only)
    extras = []
    c = out.content
    if c.get("recommendations") and only is None:
        extras += ["### Recommendations / next steps"] + [f"- {r}" for r in c["recommendations"]]
    review = f"Review status of this stage output: {out.review_status.replace('_', ' ').title()} (version {out.version})."
    return {"id": f"s{sec_id}", "title": title, "body": "\n".join([body, ""] + extras + ["", review]).strip(), "tables": tables}


def build_report(db: Session, project: Project) -> dict:
    outs = {st: db.query(AgentOutput).filter_by(project_id=project.id, stage=st, is_current=True).first() for st in STAGES}
    orch = db.query(AgentOutput).filter_by(project_id=project.id, stage=ORCHESTRATOR_STAGE, is_current=True).first()
    docs = db.query(Document).filter_by(project_id=project.id).all()
    ev = db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.kind.in_(["fact", "finding", "statistic"])).all()
    is_mock = any(o.is_mock for o in outs.values() if o) or bool(orch and orch.is_mock)
    secs = []

    analysed = [d for d in docs if d.analysis_status == "done"]
    failed = [d for d in docs if d.status == "failed"]
    ov = [f"- Project title: {project.title}", f"- Sector: {project.sector or 'Not specified'}",
          f"- Policy / regulatory issue: {project.issue or 'Not specified'}", f"- Owner: {project.owner.full_name or project.owner.email}",
          f"- Project status: {project.status.replace('_', ' ').title()}; review status: {project.review_status.replace('_', ' ').title()}",
          f"- Documents uploaded: {len(docs)} (analysed: {len(analysed)}; extraction failed: {len(failed)})",
          f"- External research: {'enabled' if project.external_research_enabled else 'not enabled (uploaded documents only)'}", "",
          project.description or "", "", DISCLAIMER]
    if orch and orch.content.get("narrative"):
        ov += ["", "### Cross-stage narrative", orch.content["narrative"]]
    secs.append({"id": "s1", "title": "Project overview", "body": "\n".join(ov).strip(), "tables": []})

    secs.append(_stage_section(2, "Problem statement and Rationale", outs["rationale"], "rationale"))
    secs.append(_stage_section(3, "Objectives and expected outcomes", outs["objective"], "objective"))
    secs.append(_stage_section(4, "Appraisal of options", outs["appraisal"], "appraisal"))
    secs.append(_stage_section(5, "Monitoring framework", outs["monitoring"], "monitoring"))
    secs.append(_stage_section(6, "Evaluation framework", outs["evaluation"], "evaluation"))
    secs.append(_stage_section(7, "Feedback and improvement recommendations", outs["feedback"], "feedback"))

    # 8 Stakeholder analysis
    st = _stage_section(8, "Stakeholder analysis", outs["rationale"], "rationale", ["stakeholders"])
    if outs["appraisal"]:
        b2, t2 = stage_body(outs["appraisal"].content, ["impacts"])
        st["body"] += "\n\n" + b2
        st["tables"] += t2
    secs.append(st)

    # 9 Research methodology
    meth = ["The assessment follows the six RIA stages in order: Rationale, Objective, Appraisal, Monitoring, Evaluation and Feedback.", "",
            "### Approach",
            "- Uploaded documents are the primary evidence base. Text was extracted, split into passages and analysed by a Document Intelligence Agent; every extracted item keeps its document and page/section reference where available.",
            "- Six specialised AI agents, coordinated by a central orchestrator, drafted each stage using retrieved evidence. Each statement is tagged with its basis (uploaded evidence, external source, methodological guidance, regulatory reference, AI analysis or assumption).",
            f"- External research: {'enabled for this project; externally sourced items are labelled and kept separate from uploaded evidence' if project.external_research_enabled else 'not used'}.",
            "- The Green Book (appraisal) and Magenta Book (evaluation) are used as general methodological references. They are not an India-specific RIA framework. Applicable Indian regulatory requirements depend on the sector and must be verified by experts.",
            "- Draft outputs are subject to human review, editing and approval before finalisation."]
    ev_out = outs["evaluation"]
    if ev_out:
        b, t = stage_body(ev_out.content, ["methodology"])
        meth += ["", b]
    secs.append({"id": "s9", "title": "Research methodology", "body": "\n".join(meth), "tables": []})

    # 10 Evidence & references
    doc_rows = [[d.filename, str(d.page_count) if d.page_count else "n/a", d.status.title(), d.analysis_status.title(),
                 (d.doc_metadata or {}).get("title") or (d.doc_metadata or {}).get("issuing_authority") or ""] for d in docs]
    ev_rows = []
    for e in ev[:200]:
        if e.source_type == "external":
            src = f"EXTERNAL: {e.source_title} ({e.source_org}, {e.source_date or 'date n/a'}) {e.source_url}"
        else:
            src = f"{e.document.filename if e.document else 'document'}, " + (f"p.{e.page_ref}" if e.page_ref else (e.section or "page not available"))
        ev_rows.append([STAGE_LABELS.get(e.stage, e.stage), e.text[:260], src])
    tabs = []
    if doc_rows:
        tabs.append({"caption": "Documents", "columns": ["Document", "Pages", "Extraction", "Analysis", "Metadata"], "rows": doc_rows})
    if ev_rows:
        tabs.append({"caption": "Evidence library (stage, finding, source)", "columns": ["Stage", "Finding", "Source"], "rows": ev_rows})
    body = ["Uploaded-document evidence and external evidence are listed separately by source label. Page references are shown only where the file format provides them.",
            "- Mock/sample items (if any) are marked in the project and are not genuine evidence." if is_mock else ""]
    secs.append({"id": "s10", "title": "Evidence and source references", "body": "\n".join(body).strip(), "tables": tabs})

    # 11 gaps & assumptions
    gl, al, ul = [], [], []
    for st_ in STAGES:
        o = outs[st_]
        if not o:
            continue
        gl += [f"- [{STAGE_LABELS[st_]}] {g}" for g in o.content.get("information_gaps", [])]
        al += [f"- [{STAGE_LABELS[st_]}] {a}" for a in o.content.get("assumptions", [])]
        ul += [f"- [{STAGE_LABELS[st_]}] {u}" for u in o.content.get("unsupported_statements", [])]
        for r in o.content.get("regulatory_references", []):
            gl.append(f"- [{STAGE_LABELS[st_]}] Regulatory reference requires expert verification: {r.get('title')} ({r.get('authority') or 'authority n/a'}, {r.get('date') or 'date n/a'}, {r.get('section') or 'section n/a'})")
    for e in db.query(EvidenceItem).filter(EvidenceItem.project_id == project.id, EvidenceItem.kind.in_(["gap", "conflict"])).all():
        (gl if e.kind == "gap" else ul).append(f"- {'Evidence gap' if e.kind == 'gap' else 'Conflicting evidence'}: {e.text}")
    if orch:
        ul += [f"- Cross-stage check: {i}" for i in orch.content.get("inconsistencies", [])]
    secs.append({"id": "s11", "title": "Information gaps and assumptions", "tables": [],
                 "body": "\n".join(["### Information gaps"] + (gl or ["- None recorded."]) + ["", "### Assumptions"] + (al or ["- None recorded."])
                                   + ["", "### Unsupported statements, conflicts and inconsistencies to review"] + (ul or ["- None recorded."]))})

    # 12 & 13 work plan
    plan = (orch.content.get("work_plan") if orch else None) or []
    if plan:
        t12 = {"caption": "RIA work plan", "columns": ["Activity", "Description", "Responsible (role)", "Deliverable", "Dependencies", "Required information"],
               "rows": [[p["activity"], p["description"], p["responsible_role"], p["deliverable"], p["dependencies"], p["required_information"]] for p in plan]}
        t13 = {"caption": "Indicative timeline", "columns": ["Activity", "Indicative timeline"], "rows": [[p["activity"], p["timeline"]] for p in plan]}
        b12 = "Roles and timelines are indicative labels, not commitments. No named individuals or fixed dates have been assumed."
        if orch.content.get("work_plan_source") == "template":
            b12 += " This work plan is a generic template, not derived from project evidence."
        secs.append({"id": "s12", "title": "Proposed activities and deliverables", "body": b12, "tables": [t12]})
        secs.append({"id": "s13", "title": "Indicative milestones and timelines", "body": "Timelines are indicative and depend on data availability, consultation and review.", "tables": [t13]})
    else:
        msg = "The work plan is produced by the orchestrator after stages have run. Run the assessment to generate it."
        secs.append({"id": "s12", "title": "Proposed activities and deliverables", "body": msg, "tables": []})
        secs.append({"id": "s13", "title": "Indicative milestones and timelines", "body": msg, "tables": []})

    return scrub_obj({"title": f"RIA Report: {project.title}", "subtitle": project.sector or "",
                      "generated_at": datetime.now(timezone.utc).isoformat(), "is_mock": is_mock,
                      "notice": MOCK_NOTICE if is_mock else "", "sections": secs})

"""Central Orchestrator Agent implemented as a LangGraph state machine.

prepare -> rationale -> objective -> appraisal -> monitoring -> evaluation -> feedback -> consolidate
Stages not requested are skipped. If AI providers become unavailable the run halts and goes straight to
consolidation of whatever exists; previously saved outputs are never deleted.
"""
import uuid
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.registry import AGENTS
from app.agents.base import run_agent
from app.agents.schemas import ConsolidationResult
from app.ai_providers.base import AllProvidersUnavailable, InvalidModelOutput, LLMRequest
from app.ai_providers.manager import manager
from app.core.constants import ORCHESTRATOR_STAGE, STAGES, STAGE_LABELS, scrub_obj
from app.database.session import SessionLocal
from app.models import AgentOutput, AgentRun, Project
from app.services.audit import audit
from app.models import Profile
from app.jobs.queue import touch as jobs_touch


class RunState(TypedDict, total=False):
    project_id: str
    group_id: str
    user_id: str
    stages: list
    instructions: str
    overwrite_approved: bool
    halted: bool
    completed: list


def _now():
    return datetime.now(timezone.utc)


def current_output(db: Session, project_id: str, stage: str) -> AgentOutput | None:
    return db.query(AgentOutput).filter_by(project_id=project_id, stage=stage, is_current=True).first()


def save_output(db: Session, project_id: str, stage: str, content: dict, run_id: str | None, user_id: str | None,
                is_mock: bool, source: str = "ai", review_status: str = "draft") -> AgentOutput:
    """Create a new version; the previous version is kept (history), never overwritten."""
    prev = db.query(AgentOutput).filter_by(project_id=project_id, stage=stage).order_by(AgentOutput.version.desc()).first()
    for o in db.query(AgentOutput).filter_by(project_id=project_id, stage=stage, is_current=True).all():
        o.is_current = False
    new = AgentOutput(project_id=project_id, stage=stage, version=(prev.version + 1) if prev else 1, content=content,
                      run_id=run_id, created_by=user_id, is_mock=is_mock, source=source, review_status=review_status)
    db.add(new); db.commit()
    return new


def _upstream_summary(db: Session, project_id: str, stage: str) -> str:
    parts = []
    for st in STAGES[:STAGES.index(stage)]:
        o = current_output(db, project_id, st)
        if not o:
            continue
        c = o.content
        bullets = []
        for s in c.get("sections", [])[:6]:
            for f in s.get("findings", [])[:2]:
                bullets.append(f"  - {f['text'][:200]}")
        parts.append(f"{STAGE_LABELS[st]}: {c.get('summary', '')[:500]}\n" + "\n".join(bullets[:8]))
    return "\n".join(parts)[:4000]


def _set_run(db: Session, run: AgentRun, **kw):
    for k, v in kw.items():
        setattr(run, k, v)
    db.commit()


def make_stage_node(stage: str):
    def node(state: RunState) -> RunState:
        if state.get("halted") or stage not in state["stages"]:
            return {}
        with SessionLocal() as db:
            run = db.query(AgentRun).filter_by(group_id=state["group_id"], stage=stage).first()
            project = db.get(Project, state["project_id"])
            if not run or not project or run.status in ("completed", "skipped", "failed"):
                return {}  # already finished (idempotent when a job is retried after a restart)
            existing = current_output(db, project.id, stage)
            if existing and existing.review_status == "approved" and not state.get("overwrite_approved"):
                _set_run(db, run, status="skipped", finished_at=_now(),
                         message="Skipped: this stage has an approved output. Confirm overwrite to re-run (the approved version is kept in history).")
                return {}
            _set_run(db, run, status="running", started_at=_now(), message="")
            jobs_touch()
            try:
                content, resp = run_agent(db, project, AGENTS[stage], _upstream_summary(db, project.id, stage),
                                          state.get("instructions", ""), state.get("user_id"))
                out = save_output(db, project.id, stage, content, run.id, state.get("user_id"), resp.is_mock)
                _set_run(db, run, status="completed", finished_at=_now(), provider=resp.provider, model=resp.model,
                         is_mock=resp.is_mock, message="Completed")
                project = db.get(Project, project.id)
                project.current_stage = stage
                project.status = "in_progress"
                if project.lifecycle == "draft":
                    project.lifecycle = "active"
                db.commit()
                return {"completed": state.get("completed", []) + [stage]}
            except AllProvidersUnavailable as e:
                _set_run(db, run, status="failed", finished_at=_now(), message=str(e)[:900])
                return {"halted": True}
            except InvalidModelOutput as e:
                _set_run(db, run, status="failed", finished_at=_now(), message=str(e)[:900])
                return {}
            except Exception as e:  # keep the workflow alive; never lose saved work
                db.rollback()
                run = db.get(AgentRun, run.id)
                _set_run(db, run, status="failed", finished_at=_now(), message=f"Unexpected error ({type(e).__name__}). Saved work is unaffected.")
                return {}
    return node


CONSOL_SYSTEM = """You are the Central Orchestrator Agent of an RIA platform. You receive the summaries of the six stage outputs.
1. List genuine inconsistencies between stages (e.g. an objective with no matching monitoring indicator, an option appraised against criteria not in the objectives).
2. Write a short coherent narrative linking the six stages.
3. Produce an RIA work plan. Rules: do not invent named people/organisations or fixed calendar dates; use role labels and indicative timeline labels such as "Indicative: Phase 1 (weeks 1-3)".
Never expand "RIA". JSON only: {"narrative": str, "inconsistencies": [str],
"work_plan": [{"activity": str, "description": str, "responsible_role": str, "deliverable": str, "timeline": str, "dependencies": str, "required_information": str}]}"""

DEFAULT_PLAN = [
    ("Scoping and evidence review", "Confirm scope, gather and review source documents and data.", "RIA team lead", "Scoping note and evidence library", "Indicative: Phase 1", "None", "Policy documents, data sets"),
    ("Problem definition and rationale", "Develop the problem statement and rationale for intervention.", "Policy analyst", "Rationale section", "Indicative: Phase 1", "Scoping and evidence review", "Evidence on scale, causes, stakeholders"),
    ("Objective setting", "Agree objectives, outcomes and indicators.", "RIA team lead with stakeholders", "Objectives and indicator list", "Indicative: Phase 2", "Rationale", "Baseline data for indicators"),
    ("Options appraisal", "Identify and compare options, including no intervention.", "Economist / policy analyst", "Options appraisal", "Indicative: Phase 2", "Objectives", "Cost and impact data"),
    ("Stakeholder consultation", "Consult affected groups on options and impacts.", "Consultation lead", "Consultation summary", "Indicative: Phase 2-3", "Draft appraisal", "Stakeholder list (to be confirmed)"),
    ("Monitoring framework design", "Specify indicators, sources, frequency, reporting.", "Monitoring specialist", "Monitoring framework", "Indicative: Phase 3", "Objectives, appraisal", "Data availability"),
    ("Evaluation design", "Define evaluation questions, methods and data needs.", "Evaluation specialist", "Evaluation framework", "Indicative: Phase 3", "Monitoring framework", "Baseline and comparison data"),
    ("Expert and legal review", "Verify regulatory references and methodology with sector experts.", "Legal / sector expert", "Review comments", "Indicative: Phase 4", "Draft report", "Applicable sector regulations"),
    ("Report finalisation", "Incorporate review feedback and finalise the report.", "RIA team lead", "Final report", "Indicative: Phase 4", "Expert review", "Review feedback"),
    ("Feedback and review plan", "Define how lessons feed back into future policy review.", "Policy lead", "Review and feedback plan", "Indicative: Phase 4", "Final report", "Implementation timeline (to be confirmed)"),
]


def staleness_checks(db: Session, project_id: str) -> list[str]:
    msgs, prev = [], None
    for st in STAGES:
        o = current_output(db, project_id, st)
        if not o:
            msgs.append(f"{STAGE_LABELS[st]} has no output yet.")
            prev = None
            continue
        if prev and prev.created_at and o.created_at and prev.created_at.replace(tzinfo=None) > o.created_at.replace(tzinfo=None):
            msgs.append(f"{STAGE_LABELS[st]} was generated before the latest {STAGE_LABELS[prev.stage]} output and may be out of date; consider re-running it.")
        prev = o
    return msgs


def consolidate_node(state: RunState) -> RunState:
    with SessionLocal() as db:
        run = db.query(AgentRun).filter_by(group_id=state["group_id"], stage=ORCHESTRATOR_STAGE).first()
        if not run or run.status in ("completed", "failed"):
            return {}
        project = db.get(Project, state["project_id"])
        outs = {st: current_output(db, project.id, st) for st in STAGES}
        if not any(outs.values()):
            _set_run(db, run, status="skipped", finished_at=_now(), message="No stage outputs exist yet.")
            return {}
        _set_run(db, run, status="running", started_at=_now())
        checks = staleness_checks(db, project.id)
        summaries = "\n".join(f"{STAGE_LABELS[s]}: {(o.content.get('summary') or '')[:600]}" for s, o in outs.items() if o)
        gaps = [g for o in outs.values() if o for g in o.content.get("information_gaps", [])][:15]
        content, is_mock, prov, model, note = None, False, "", "", ""
        try:
            req = LLMRequest(system=CONSOL_SYSTEM, task="consolidation", tier="heavy", max_tokens=4000, project_id=project.id,
                             user_id=state.get("user_id"), prompt=f"Project: {project.title} ({project.sector})\nIssue: {project.issue}\n\nSTAGE SUMMARIES:\n{summaries}\n\nKNOWN GAPS:\n" + "\n".join(gaps))
            res, resp = manager.generate_json(req, ConsolidationResult)
            content = res.model_dump(); is_mock, prov, model = resp.is_mock, resp.provider, resp.model
        except (AllProvidersUnavailable, InvalidModelOutput) as e:
            note = f"AI consolidation unavailable ({str(e)[:160]}); a template work plan is shown."
        if content is None or not content.get("work_plan"):
            content = {"narrative": content["narrative"] if content else "", "inconsistencies": content["inconsistencies"] if content else [],
                       "work_plan": [dict(zip(("activity", "description", "responsible_role", "deliverable", "timeline", "dependencies", "required_information"), r)) for r in DEFAULT_PLAN]}
            note = note or "Template work plan used."
            content["work_plan_source"] = "template"
        content["inconsistencies"] = checks + content.get("inconsistencies", [])
        content["note"] = note
        content["meta"] = {"is_mock": is_mock, "provider": prov, "model": model, "generated_at": _now().isoformat()}
        save_output(db, project.id, ORCHESTRATOR_STAGE, scrub_obj(content), run.id, state.get("user_id"), is_mock)
        _set_run(db, run, status="completed", finished_at=_now(), provider=prov, model=model, is_mock=is_mock,
                 message=note or "Completed")
        # project status
        done = sum(1 for o in outs.values() if o)
        project = db.get(Project, project.id)
        if done == 6:
            project.status = "completed" if all(o.review_status == "approved" for o in outs.values() if o) else "in_progress"
        db.commit()
    return {}


def build_graph():
    g = StateGraph(RunState)
    names = []
    for st in STAGES:
        g.add_node(st, make_stage_node(st)); names.append(st)
    g.add_node("consolidate", consolidate_node)
    g.add_edge(START, STAGES[0])
    for i, st in enumerate(STAGES):
        nxt = STAGES[i + 1] if i + 1 < len(STAGES) else "consolidate"
        g.add_conditional_edges(st, lambda s, nxt=nxt: "consolidate" if s.get("halted") else nxt,
                                {nxt: nxt, "consolidate": "consolidate"} if nxt != "consolidate" else {"consolidate": "consolidate"})
    g.add_edge("consolidate", END)
    return g.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def create_runs(db: Session, project: Project, stages: list[str], instructions: str, user: Profile) -> str:
    group = str(uuid.uuid4())
    for st in stages + [ORCHESTRATOR_STAGE]:
        db.add(AgentRun(project_id=project.id, group_id=group, stage=st, status="queued", instructions=instructions,
                        triggered_by=user.id))
    db.commit()
    return group


def execute_runs(project_id: str, group_id: str, user_id: str, stages: list[str], instructions: str, overwrite: bool) -> None:
    """Background entry point."""
    try:
        get_graph().invoke({"project_id": project_id, "group_id": group_id, "user_id": user_id, "stages": stages,
                            "instructions": instructions, "overwrite_approved": overwrite, "halted": False, "completed": []})
    except Exception as e:
        with SessionLocal() as db:
            for r in db.query(AgentRun).filter(AgentRun.group_id == group_id, AgentRun.status.in_(["queued", "running"])).all():
                r.status, r.message, r.finished_at = "failed", f"Workflow error ({type(e).__name__}). Saved work is unaffected.", _now()
            db.commit()
    else:
        with SessionLocal() as db:  # anything still pending after a halt is marked clearly
            for r in db.query(AgentRun).filter(AgentRun.group_id == group_id, AgentRun.status == "queued").all():
                r.status, r.finished_at = "skipped", _now()
                r.message = "Not run because the AI provider became unavailable earlier in this run. Retry later."
            db.commit()

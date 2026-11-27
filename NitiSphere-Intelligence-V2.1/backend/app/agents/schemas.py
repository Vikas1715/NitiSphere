"""Pydantic schemas validating every agent output."""
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

Basis = Literal["uploaded_evidence", "external_evidence", "methodological_guidance",
                "indian_regulatory_reference", "ai_analysis", "assumption"]


def _strs(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    out = []
    for x in v:
        if isinstance(x, dict):
            x = x.get("text") or x.get("description") or " - ".join(str(y) for y in x.values())
        out.append(str(x))
    return out


class Finding(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    basis: str = "ai_analysis"
    evidence: List[str] = []
    needs_verification: bool = False

    @field_validator("evidence", mode="before")
    @classmethod
    def _ev(cls, v):
        return _strs(v)

    @field_validator("basis", mode="before")
    @classmethod
    def _basis(cls, v):
        v = str(v or "ai_analysis").lower().strip().replace(" ", "_")
        return v if v in Basis.__args__ else "ai_analysis"


class Table(BaseModel):
    model_config = ConfigDict(extra="ignore")
    columns: List[str] = []
    rows: List[List[str]] = []

    @field_validator("rows", mode="before")
    @classmethod
    def _rows(cls, v):
        return [[str(c) for c in (r if isinstance(r, list) else list(r.values()) if isinstance(r, dict) else [r])] for r in (v or [])]


class Section(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str
    title: str = ""
    content: str = ""
    findings: List[Finding] = []
    table: Optional[Table] = None

    @field_validator("findings", mode="before")
    @classmethod
    def _f(cls, v):
        return [{"text": x} if isinstance(x, str) else x for x in (v or [])]


class RegRef(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    authority: str = ""
    date: str = ""
    section: str = ""
    source: str = ""
    verified: bool = False


class StageOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    summary: str = ""
    sections: List[Section] = []
    assumptions: List[str] = []
    information_gaps: List[str] = []
    unsupported_statements: List[str] = []
    recommendations: List[str] = []
    regulatory_references: List[RegRef] = []

    @field_validator("assumptions", "information_gaps", "unsupported_statements", "recommendations", mode="before")
    @classmethod
    def _l(cls, v):
        return _strs(v)


class IntelFinding(BaseModel):
    model_config = ConfigDict(extra="ignore")
    chunk: int
    text: str
    stage: str = "rationale"
    kind: str = "finding"


class IntelResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    metadata: dict = {}
    findings: List[IntelFinding] = []


class ConflictItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    a: str
    b: str
    description: str


class ConflictResult(BaseModel):
    conflicts: List[ConflictItem] = []


class WorkPlanItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    activity: str
    description: str = ""
    responsible_role: str = "To be confirmed"
    deliverable: str = ""
    timeline: str = "Indicative: to be confirmed"
    dependencies: str = ""
    required_information: str = ""

    @field_validator("*", mode="before")
    @classmethod
    def _s(cls, v):
        if isinstance(v, list):
            return "; ".join(str(x) for x in v)
        return "" if v is None else str(v)


class ConsolidationResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    narrative: str = ""
    inconsistencies: List[str] = []
    work_plan: List[WorkPlanItem] = []

    @field_validator("inconsistencies", mode="before")
    @classmethod
    def _i(cls, v):
        return _strs(v)

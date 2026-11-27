from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.constants import MEMBER_ROLES, REVIEW_STATUSES, STAGES


class _Strip(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class ProfileUpdate(_Strip):
    full_name: str = Field("", max_length=200)
    organisation: str = Field("", max_length=200)


class DevLogin(_Strip):
    email: str = Field(max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field("", max_length=200)


class ProjectCreate(_Strip):
    title: str = Field(min_length=3, max_length=300)
    sector: str = Field("", max_length=200)
    issue: str = Field(min_length=3, max_length=5000)
    description: str = Field("", max_length=10000)
    prompt: str = Field("", max_length=10000)
    context: str = Field("", max_length=10000)
    external_research_enabled: bool = False


class ProjectUpdate(_Strip):
    title: Optional[str] = Field(None, min_length=3, max_length=300)
    sector: Optional[str] = Field(None, max_length=200)
    issue: Optional[str] = Field(None, max_length=5000)
    description: Optional[str] = Field(None, max_length=10000)
    prompt: Optional[str] = Field(None, max_length=10000)
    context: Optional[str] = Field(None, max_length=10000)
    external_research_enabled: Optional[bool] = None
    current_stage: Optional[str] = None
    row_version: Optional[int] = None  # optimistic concurrency token

    @field_validator("current_stage")
    @classmethod
    def _stage(cls, v):
        if v is not None and v not in STAGES:
            raise ValueError("Invalid stage")
        return v


class ReviewStatusBody(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in REVIEW_STATUSES:
            raise ValueError(f"status must be one of {REVIEW_STATUSES}")
        return v


class MemberAdd(_Strip):
    email: str = Field(max_length=320)
    role: str = "viewer"

    @field_validator("role")
    @classmethod
    def _r(cls, v):
        if v not in MEMBER_ROLES:
            raise ValueError(f"role must be one of {MEMBER_ROLES}")
        return v


class MemberUpdate(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def _r(cls, v):
        if v not in MEMBER_ROLES:
            raise ValueError(f"role must be one of {MEMBER_ROLES}")
        return v


class CommentCreate(_Strip):
    body: str = Field(min_length=1, max_length=5000)
    target_type: str = "project"
    target_id: str = Field("", max_length=64)
    parent_id: Optional[str] = None

    @field_validator("target_type")
    @classmethod
    def _t(cls, v):
        if v not in ("project", "stage", "report", "evidence"):
            raise ValueError("Invalid target_type")
        return v


class RunRequest(_Strip):
    stages: Optional[List[str]] = None
    instructions: str = Field("", max_length=4000)
    overwrite_approved: bool = False

    @field_validator("stages")
    @classmethod
    def _st(cls, v):
        if v is not None:
            if not v or any(s not in STAGES for s in v):
                raise ValueError(f"stages must be a non-empty subset of {STAGES}")
            v = [s for s in STAGES if s in v]  # always canonical order
        return v


class OutputEdit(BaseModel):
    content: dict[str, Any]
    base_version: Optional[int] = None  # optimistic concurrency: the version the editor started from


class ExternalResearchRequest(_Strip):
    queries: Optional[List[str]] = None
    stages: Optional[List[str]] = None


class ReportEdit(BaseModel):
    base_version: Optional[int] = None
    title: Optional[str] = Field(None, max_length=400)
    sections: List[dict]
    note: str = Field("", max_length=300)


class ReportCreate(_Strip):
    note: str = Field("", max_length=300)


class UserAdminUpdate(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def _r(cls, v):
        if v is not None and v not in ("user", "admin"):
            raise ValueError("role must be 'user' or 'admin'")
        return v


class ProviderUpdate(BaseModel):
    enabled: Optional[bool] = None
    priority: Optional[int] = Field(None, ge=0, le=100)
    model_heavy: Optional[str] = Field(None, max_length=200)
    model_light: Optional[str] = Field(None, max_length=200)
    rpm_limit: Optional[int] = Field(None, ge=1, le=100000)
    daily_limit: Optional[int] = Field(None, ge=1, le=10000000)


# ---------------- V2 ----------------
LIFECYCLES = ["draft", "active", "in_review", "changes_requested", "approved", "completed", "archived"]


class LifecycleBody(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in LIFECYCLES:
            raise ValueError(f"status must be one of {LIFECYCLES}")
        return v


class ReviewActionBody(BaseModel):
    status: str
    note: str = Field("", max_length=2000)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in ("draft", "in_review", "approved", "changes_requested"):
            raise ValueError("Invalid review status")
        return v


class RequestReviewBody(BaseModel):
    reviewer_ids: List[str] = []
    message: str = Field("", max_length=2000)


class MentionRef(BaseModel):
    user_id: str
    display: str = Field("", max_length=200)


class CommentCreate2(_Strip):
    body: str = Field(min_length=1, max_length=5000)
    target_type: str = "project"
    target_id: str = Field("", max_length=64)
    parent_id: Optional[str] = None
    mentions: List[MentionRef] = []

    @field_validator("target_type")
    @classmethod
    def _t(cls, v):
        if v not in ("project", "stage", "report", "evidence"):
            raise ValueError("Invalid target_type")
        return v


class CommentEdit(_Strip):
    body: str = Field(min_length=1, max_length=5000)
    mentions: List[MentionRef] = []


class InviteCreate(_Strip):
    email: str = Field(max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: str = "viewer"

    @field_validator("role")
    @classmethod
    def _r(cls, v):
        if v not in MEMBER_ROLES:
            raise ValueError(f"role must be one of {MEMBER_ROLES}")
        return v


class TaskCreate(_Strip):
    title: str = Field(min_length=2, max_length=300)
    description: str = Field("", max_length=4000)
    assignee_id: Optional[str] = None
    due_date: Optional[str] = None
    stage: Optional[str] = None

    @field_validator("stage")
    @classmethod
    def _st(cls, v):
        if v and v not in STAGES:
            raise ValueError("Invalid stage")
        return v or None


class TaskUpdate(_Strip):
    title: Optional[str] = Field(None, min_length=2, max_length=300)
    description: Optional[str] = Field(None, max_length=4000)
    assignee_id: Optional[str] = None
    due_date: Optional[str] = None
    status: Optional[str] = None
    clear_assignee: bool = False
    clear_due: bool = False

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v is not None and v not in ("open", "in_progress", "done"):
            raise ValueError("status must be open, in_progress or done")
        return v


class ProfileUpdate2(_Strip):
    full_name: str = Field("", max_length=200)
    designation: str = Field("", max_length=200)
    organisation: str = Field("", max_length=200)
    phone: str = Field("", max_length=50)
    timezone_offset_minutes: int = Field(0, ge=-840, le=840)


class PrefsUpdate(BaseModel):
    in_app: dict[str, bool] = {}
    email: dict[str, bool] = {}
    email_frequency: str = "immediate"
    quiet_start_hour: Optional[int] = Field(None, ge=0, le=23)
    quiet_end_hour: Optional[int] = Field(None, ge=0, le=23)

    @field_validator("email_frequency")
    @classmethod
    def _f(cls, v):
        if v not in ("immediate", "daily", "off"):
            raise ValueError("email_frequency must be immediate, daily or off")
        return v


class AnnouncementBody(_Strip):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field("", max_length=2000)


class ReportReviewBody(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in ("draft", "in_review", "approved", "changes_requested"):
            raise ValueError("Invalid review status")
        return v

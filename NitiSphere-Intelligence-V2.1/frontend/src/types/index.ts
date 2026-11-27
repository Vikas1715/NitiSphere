export type Stage = "rationale" | "objective" | "appraisal" | "monitoring" | "evaluation" | "feedback";
export const STAGES: Stage[] = ["rationale", "objective", "appraisal", "monitoring", "evaluation", "feedback"];
export const STAGE_LABELS: Record<Stage, string> = {
  rationale: "Rationale", objective: "Objective", appraisal: "Appraisal",
  monitoring: "Monitoring", evaluation: "Evaluation", feedback: "Feedback",
};
export type Role = "viewer" | "reviewer" | "editor" | "owner" | "admin";
export const ROLE_RANK: Record<Role, number> = { viewer: 1, reviewer: 2, editor: 3, owner: 4, admin: 5 };
export const can = (role: Role | null | undefined, min: Role) => !!role && ROLE_RANK[role] >= ROLE_RANK[min];

export interface Person { id: string | null; name: string; email?: string; avatar_version: number | null; oauth_avatar_url?: string | null; designation?: string }
export interface Profile { avatar_version?: number | null; oauth_avatar_url?: string | null; designation?: string; phone?: string; timezone_offset_minutes?: number; id: string; email: string; full_name: string; organisation: string; role: "user" | "admin"; is_active: boolean; created_at: string; last_login_at: string | null; projects_owned?: number }
export type StageStatus = "not_started" | "queued" | "running" | "completed" | "failed" | "needs_review" | "approved";
export const STAGE_STATUS_LABELS: Record<StageStatus, string> = { not_started: "Not Started", queued: "Queued", running: "Running", completed: "Completed", failed: "Failed", needs_review: "Needs Review", approved: "Approved" };
export interface StageProgress { stage: Stage; status: StageStatus; label: string; review_status: string | null; version: number | null; is_mock: boolean; edited: boolean; has_output: boolean; last_message: string }
export interface ProgressSummary { total: number; produced: number; execution_percent: number; content_percent: number; review_percent: number; approval_percent: number; approved: number; running: number; failed: number; needs_review: number; overall_percent: number }
export type Lifecycle = "draft" | "active" | "in_review" | "changes_requested" | "approved" | "completed" | "archived";
export interface Project {
  id: string; title: string; sector: string; issue: string; description?: string; prompt?: string; context?: string;
  lifecycle: Lifecycle; execution_status: "idle" | "running" | "failed"; progress: ProgressSummary; row_version: number; owner?: Person; status?: string; review_status?: string; current_stage: Stage; owner_id: string; owner_name: string; owner_email: string;
  external_research_enabled: boolean; analysis_status: string; analysis_message: string; created_at: string; updated_at: string;
  my_role: Role | null; stages_completed: number; stages: StageProgress[]; document_count: number;
}
export interface Doc { id: string; filename: string; size_bytes: number; status: string; status_message: string; analysis_status: string; analysis_message: string; page_count: number | null; char_count: number; used_ocr: boolean; metadata: Record<string, string>; created_at: string }
export interface Evidence { id: string; stage: Stage; kind: string; text: string; source_type: "uploaded" | "external"; document_id: string | null; document_name: string | null; page_ref: string | null; section: string; source_title: string; source_url: string; source_org: string; source_date: string; related_ids: string[]; is_mock: boolean }
export interface Finding { text: string; basis: string; evidence: string[]; needs_verification: boolean }
export interface Section { key: string; title: string; content: string; findings: Finding[]; table: { columns: string[]; rows: string[][] } | null }
export interface StageContent {
  summary: string; sections: Section[]; assumptions: string[]; information_gaps: string[]; unsupported_statements: string[]; recommendations: string[];
  regulatory_references: { title: string; authority: string; date: string; section: string; source: string }[];
  references: { code: string; label: string; source_type: string; url: string }[];
  meta: { provider: string; model: string; is_mock: boolean; notice: string; generated_at: string; basis_labels: Record<string, string> };
}
export interface Output { id: string; stage: string; version: number; is_current: boolean; content: any; review_status: string; review_note?: string; is_mock: boolean; source: string; created_at: string }
export interface Run { instructions?: string; id: string; group_id: string; stage: string; status: string; message: string; provider: string; model: string; is_mock: boolean; started_at: string | null; finished_at: string | null }
export interface Comment { id: string; target_type: string; target_id: string; parent_id: string | null; body: string; resolved: boolean; created_at: string; edited_at: string | null; author_id: string; author_name: string; author: Person; mentions: { user_id: string; display: string }[] }
export interface Member extends Person { user_id: string; email: string; full_name: string; role: string; joined_at: string; organisation?: string }
export interface Invitation { id: string; email: string; role: string; status: string; email_status: string; email_error: string; expires_at: string; created_at: string; invited_by: Person; accept_link?: string; project_title?: string }
export interface Task { id: string; project_id: string; project_title: string | null; title: string; description: string; stage: string | null; status: "open" | "in_progress" | "done"; assignee: Person | null; created_by: Person | null; due_date: string | null; created_at: string; completed_at: string | null; overdue: boolean }
export interface AppNotification { id: string; type: string; category: string; title: string; body: string; link: string; project_id: string | null; is_read: boolean; created_at: string; actor: Person | null; email_status: string }
export interface ActivityItem { id: string; category: string; text: string; created_at: string; link: { tab: string; stage?: string }; actor: Person; action_code: string; project_id?: string; project_title?: string }
export interface SearchHit { type: "project" | "document" | "comment" | "task" | "person"; id: string; title: string; subtitle: string; link: string }
export interface ReportSection { id: string; title: string; body: string; tables: { caption: string; columns: string[]; rows: string[][] }[] }
export interface Report { id: string; project_id: string; project_title: string | null; version: number; title: string; note: string; is_mock: boolean; review_status: string; created_at: string; content?: { title: string; subtitle: string; notice: string; is_mock: boolean; generated_at: string; sections: ReportSection[] } }

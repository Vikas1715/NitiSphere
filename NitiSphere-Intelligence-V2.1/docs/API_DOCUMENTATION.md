# API documentation

Generated from the FastAPI OpenAPI schema (`python scripts/gen_docs.py`). Interactive docs are served at `/docs` when running the backend.

**Authentication:** every endpoint except `/health`, `/api/config` and the dev-only `/api/auth/dev-login` requires `Authorization: Bearer <Supabase access token>` (or the dev token when `AUTH_MODE=dev`).
**Authorisation:** project routes require a minimum role (viewer < reviewer < editor < owner < admin). Non-members receive `404`, not `403`, so private projects are not revealed.
**Errors:** JSON `{"detail": "..."}`. `409` = edit conflict or invalid state transition, `422` = validation, `429` = rate limit.

## admin

| Method | Path | Summary |
|---|---|---|
| GET | `/api/admin/audit` | Audit Log |
| GET | `/api/admin/providers` | Providers |
| PUT | `/api/admin/providers/{name}` | Update Provider |
| GET | `/api/admin/usage` | Usage |
| GET | `/api/admin/users` | Users |
| PATCH | `/api/admin/users/{user_id}` | Update User |

## agents

| Method | Path | Summary |
|---|---|---|
| GET | `/api/projects/{project_id}/agents` | Agent Catalogue |
| GET | `/api/projects/{project_id}/outputs` | Current Outputs |
| PUT | `/api/projects/{project_id}/outputs/{stage}` | Edit Output |
| POST | `/api/projects/{project_id}/outputs/{stage}/request-review` | Request Review |
| PATCH | `/api/projects/{project_id}/outputs/{stage}/review-status` | Output Review Status |
| GET | `/api/projects/{project_id}/outputs/{stage}/versions` | Output Versions |
| GET | `/api/projects/{project_id}/progress` | Progress |
| POST | `/api/projects/{project_id}/runs` | Start Run |
| GET | `/api/projects/{project_id}/runs` | List Runs |

## auth

| Method | Path | Summary |
|---|---|---|
| POST | `/api/auth/dev-login` | Dev Login |
| GET | `/api/config` | Public Config |

## comments

| Method | Path | Summary |
|---|---|---|
| GET | `/api/projects/{project_id}/comments` | List Comments |
| POST | `/api/projects/{project_id}/comments` | Add Comment |
| PATCH | `/api/projects/{project_id}/comments/{comment_id}` | Edit Comment |
| DELETE | `/api/projects/{project_id}/comments/{comment_id}` | Delete Comment |
| PATCH | `/api/projects/{project_id}/comments/{comment_id}/resolve` | Resolve Comment |

## documents

| Method | Path | Summary |
|---|---|---|
| POST | `/api/projects/{project_id}/analyse` | Start Analysis |
| POST | `/api/projects/{project_id}/documents` | Upload Documents |
| GET | `/api/projects/{project_id}/documents` | List Documents |
| DELETE | `/api/projects/{project_id}/documents/{doc_id}` | Delete Document |
| GET | `/api/projects/{project_id}/documents/{doc_id}/download` | Download Document |
| GET | `/api/projects/{project_id}/documents/{doc_id}/signed-url` | Signed Url |
| GET | `/api/projects/{project_id}/evidence` | List Evidence |
| POST | `/api/projects/{project_id}/external-research` | External Research |

## me

| Method | Path | Summary |
|---|---|---|
| POST | `/api/admin/announcements` | Announce |
| GET | `/api/me` | Me |
| PATCH | `/api/me` | Update Me |
| POST | `/api/me/avatar` | Upload Avatar |
| DELETE | `/api/me/avatar` | Remove Avatar |
| GET | `/api/notification-preferences` | Get Preferences |
| PUT | `/api/notification-preferences` | Put Preferences |
| POST | `/api/notification-preferences/reset` | Reset Preferences |
| GET | `/api/notifications` | List Notifications |
| POST | `/api/notifications/read-all` | Read All |
| GET | `/api/notifications/unread-count` | Unread Count |
| DELETE | `/api/notifications/{nid}` | Delete Notification |
| POST | `/api/notifications/{nid}/read` | Mark Read |
| GET | `/api/search` | Search |
| GET | `/api/users/{user_id}/avatar` | Get Avatar |

## other

| Method | Path | Summary |
|---|---|---|
| GET | `/health` | Health |

## projects

| Method | Path | Summary |
|---|---|---|
| GET | `/api/dashboard` | Dashboard |
| POST | `/api/projects` | Create Project |
| GET | `/api/projects` | List Projects |
| GET | `/api/projects/{project_id}` | Get Project |
| PATCH | `/api/projects/{project_id}` | Update Project |
| DELETE | `/api/projects/{project_id}` | Delete Project |
| GET | `/api/projects/{project_id}/activity` | Project Activity |
| GET | `/api/projects/{project_id}/history` | Project History |
| PATCH | `/api/projects/{project_id}/lifecycle` | Change Lifecycle |
| PATCH | `/api/projects/{project_id}/review-status` | Set Review Status |

## reports

| Method | Path | Summary |
|---|---|---|
| POST | `/api/projects/{project_id}/reports` | Generate Report |
| GET | `/api/projects/{project_id}/reports` | List Reports |
| GET | `/api/projects/{project_id}/reports/{report_id}` | Get Report |
| PUT | `/api/projects/{project_id}/reports/{report_id}` | Edit Report |
| GET | `/api/projects/{project_id}/reports/{report_id}/download` | Download Report |
| PATCH | `/api/projects/{project_id}/reports/{report_id}/review-status` | Report Review Status |
| GET | `/api/reports` | All Reports |

## team

| Method | Path | Summary |
|---|---|---|
| GET | `/api/invitations/pending` | My Pending Invitations |
| GET | `/api/invitations/{token}` | Invitation Details |
| POST | `/api/invitations/{token}/accept` | Accept Invitation |
| POST | `/api/invitations/{token}/decline` | Decline Invitation |
| POST | `/api/projects/{project_id}/invitations` | Create Invitation |
| GET | `/api/projects/{project_id}/invitations` | List Invitations |
| DELETE | `/api/projects/{project_id}/invitations/{iid}` | Revoke Invitation |
| POST | `/api/projects/{project_id}/invitations/{iid}/resend` | Resend Invitation |
| GET | `/api/projects/{project_id}/members` | List Members |
| POST | `/api/projects/{project_id}/members` | Add Member |
| PATCH | `/api/projects/{project_id}/members/{user_id}` | Update Member |
| DELETE | `/api/projects/{project_id}/members/{user_id}` | Remove Member |
| GET | `/api/projects/{project_id}/members/{user_id}/activity` | Member Activity |
| GET | `/api/projects/{project_id}/mentionable` | Mentionable |
| GET | `/api/projects/{project_id}/tasks` | List Tasks |
| POST | `/api/projects/{project_id}/tasks` | Create Task |
| PATCH | `/api/projects/{project_id}/tasks/{task_id}` | Update Task |
| DELETE | `/api/projects/{project_id}/tasks/{task_id}` | Delete Task |
| GET | `/api/tasks` | My Tasks |
| GET | `/api/team` | Team Directory |

# Database schema

Generated from the SQLAlchemy models (`python scripts/gen_docs.py`). Migrations: `backend/alembic/versions` (0001 initial schema, 0002 V2 features with backfill of existing rows).

PostgreSQL (Supabase) is the production database. SQLite is supported only for local development and tests.

## `audit_logs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| user_id | VARCHAR(36) | yes |  |
| user_email | VARCHAR(320) | no |  |
| action | VARCHAR(80) | no |  |
| entity_type | VARCHAR(50) | no |  |
| entity_id | VARCHAR(64) | no |  |
| project_id | VARCHAR(36) | yes |  |
| detail | JSON | no |  |
| created_at | DATETIME | no |  |

## `jobs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| kind | VARCHAR(40) | no |  |
| project_id | VARCHAR(36) | yes |  |
| payload | JSON | no |  |
| status | VARCHAR(20) | no |  |
| attempts | INTEGER | no |  |
| max_attempts | INTEGER | no |  |
| dedupe_key | VARCHAR(200) | yes | unique |
| locked_by | VARCHAR(80) | no |  |
| heartbeat_at | DATETIME | yes |  |
| run_after | DATETIME | no |  |
| error | TEXT | no |  |
| result | JSON | no |  |
| created_by | VARCHAR(36) | yes |  |
| created_at | DATETIME | no |  |
| started_at | DATETIME | yes |  |
| finished_at | DATETIME | yes |  |

Constraints: unique(dedupe_key)

## `profiles`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| email | VARCHAR(320) | no | unique |
| full_name | VARCHAR(200) | no |  |
| organisation | VARCHAR(200) | no |  |
| role | VARCHAR(20) | no |  |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| last_login_at | DATETIME | yes |  |
| designation | VARCHAR(200) | no |  |
| phone | VARCHAR(50) | no |  |
| avatar_path | VARCHAR(500) | yes |  |
| avatar_updated_at | DATETIME | yes |  |
| oauth_avatar_url | VARCHAR(1000) | yes |  |
| timezone_offset_minutes | INTEGER | no |  |

## `provider_configs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| name | VARCHAR(50) | no | PK |
| enabled | BOOLEAN | no |  |
| priority | INTEGER | no |  |
| model_heavy | VARCHAR(200) | no |  |
| model_light | VARCHAR(200) | no |  |
| rpm_limit | INTEGER | yes |  |
| daily_limit | INTEGER | yes |  |
| updated_at | DATETIME | no |  |

## `usage_records`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| provider | VARCHAR(50) | no |  |
| model | VARCHAR(200) | no |  |
| task | VARCHAR(80) | no |  |
| project_id | VARCHAR(36) | yes |  |
| user_id | VARCHAR(36) | yes |  |
| prompt_tokens | INTEGER | yes |  |
| completion_tokens | INTEGER | yes |  |
| success | BOOLEAN | no |  |
| error | TEXT | no |  |
| latency_ms | INTEGER | no |  |
| is_mock | BOOLEAN | no |  |
| created_at | DATETIME | no |  |

## `notification_preferences`

| Column | Type | Null | Default / key |
|---|---|---|---|
| user_id | VARCHAR(36) | no | PK, FK profiles.id |
| in_app | JSON | no |  |
| email | JSON | no |  |
| email_frequency | VARCHAR(20) | no |  |
| quiet_start_hour | INTEGER | yes |  |
| quiet_end_hour | INTEGER | yes |  |
| last_digest_at | DATETIME | yes |  |
| updated_at | DATETIME | no |  |

## `notifications`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| user_id | VARCHAR(36) | no | FK profiles.id |
| type | VARCHAR(40) | no |  |
| category | VARCHAR(30) | no |  |
| actor_id | VARCHAR(36) | yes |  |
| project_id | VARCHAR(36) | yes |  |
| title | VARCHAR(300) | no |  |
| body | TEXT | no |  |
| link | VARCHAR(500) | no |  |
| entity_type | VARCHAR(30) | no |  |
| entity_id | VARCHAR(64) | no |  |
| dedupe_key | VARCHAR(200) | no |  |
| is_read | BOOLEAN | no |  |
| read_at | DATETIME | yes |  |
| email_status | VARCHAR(20) | no |  |
| emailed_at | DATETIME | yes |  |
| email_error | VARCHAR(300) | no |  |
| created_at | DATETIME | no |  |

Constraints: unique(user_id, dedupe_key)

## `projects`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| owner_id | VARCHAR(36) | no | FK profiles.id |
| title | VARCHAR(300) | no |  |
| sector | VARCHAR(200) | no |  |
| issue | TEXT | no |  |
| description | TEXT | no |  |
| prompt | TEXT | no |  |
| context | TEXT | no |  |
| external_research_enabled | BOOLEAN | no |  |
| status | VARCHAR(30) | no |  |
| review_status | VARCHAR(20) | no |  |
| current_stage | VARCHAR(30) | no |  |
| analysis_status | VARCHAR(20) | no |  |
| analysis_message | TEXT | no |  |
| lifecycle | VARCHAR(30) | no |  |
| row_version | INTEGER | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## `agent_outputs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| run_id | VARCHAR(36) | yes |  |
| stage | VARCHAR(30) | no |  |
| version | INTEGER | no |  |
| is_current | BOOLEAN | no |  |
| content | JSON | no |  |
| review_status | VARCHAR(20) | no |  |
| is_mock | BOOLEAN | no |  |
| source | VARCHAR(20) | no |  |
| review_note | TEXT | no |  |
| reviewed_by | VARCHAR(36) | yes |  |
| reviewed_at | DATETIME | yes |  |
| created_by | VARCHAR(36) | yes |  |
| created_at | DATETIME | no |  |

## `agent_runs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| group_id | VARCHAR(36) | no |  |
| stage | VARCHAR(30) | no |  |
| status | VARCHAR(20) | no |  |
| message | TEXT | no |  |
| instructions | TEXT | no |  |
| provider | VARCHAR(50) | no |  |
| model | VARCHAR(100) | no |  |
| is_mock | BOOLEAN | no |  |
| triggered_by | VARCHAR(36) | yes |  |
| started_at | DATETIME | yes |  |
| finished_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |

## `comments`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| target_type | VARCHAR(20) | no |  |
| target_id | VARCHAR(64) | no |  |
| parent_id | VARCHAR(36) | yes | FK comments.id |
| author_id | VARCHAR(36) | no | FK profiles.id |
| body | TEXT | no |  |
| resolved | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| edited_at | DATETIME | yes |  |

## `documents`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| filename | VARCHAR(500) | no |  |
| content_type | VARCHAR(200) | no |  |
| size_bytes | INTEGER | no |  |
| storage_path | VARCHAR(800) | no |  |
| status | VARCHAR(20) | no |  |
| status_message | TEXT | no |  |
| analysis_status | VARCHAR(20) | no |  |
| analysis_message | TEXT | no |  |
| page_count | INTEGER | yes |  |
| char_count | INTEGER | no |  |
| used_ocr | BOOLEAN | no |  |
| doc_metadata | JSON | no |  |
| content_hash | VARCHAR(64) | no |  |
| uploaded_by | VARCHAR(36) | yes |  |
| created_at | DATETIME | no |  |

## `project_invitations`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| email | VARCHAR(320) | no |  |
| role | VARCHAR(20) | no |  |
| token_hash | VARCHAR(64) | no | unique |
| status | VARCHAR(20) | no |  |
| invited_by | VARCHAR(36) | no | FK profiles.id |
| accepted_by | VARCHAR(36) | yes |  |
| email_status | VARCHAR(20) | no |  |
| email_error | VARCHAR(300) | no |  |
| expires_at | DATETIME | no |  |
| created_at | DATETIME | no |  |
| responded_at | DATETIME | yes |  |
| last_sent_at | DATETIME | yes |  |

Constraints: unique(token_hash)

## `project_members`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| user_id | VARCHAR(36) | no | FK profiles.id |
| role | VARCHAR(20) | no |  |
| added_by | VARCHAR(36) | yes |  |
| created_at | DATETIME | no |  |

Constraints: unique(project_id, user_id)

## `report_versions`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| version | INTEGER | no |  |
| title | VARCHAR(400) | no |  |
| content | JSON | no |  |
| note | VARCHAR(300) | no |  |
| is_mock | BOOLEAN | no |  |
| review_status | VARCHAR(20) | no |  |
| created_by | VARCHAR(36) | yes |  |
| created_at | DATETIME | no |  |

## `tasks`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| title | VARCHAR(300) | no |  |
| description | TEXT | no |  |
| stage | VARCHAR(30) | yes |  |
| assignee_id | VARCHAR(36) | yes | FK profiles.id |
| created_by | VARCHAR(36) | no | FK profiles.id |
| due_date | DATETIME | yes |  |
| status | VARCHAR(20) | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |
| completed_at | DATETIME | yes |  |

## `comment_mentions`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| comment_id | VARCHAR(36) | no | FK comments.id |
| user_id | VARCHAR(36) | no | FK profiles.id |
| display | VARCHAR(200) | no |  |
| created_at | DATETIME | no |  |

Constraints: unique(comment_id, user_id)

## `document_chunks`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| document_id | VARCHAR(36) | no | FK documents.id |
| project_id | VARCHAR(36) | no | FK projects.id |
| chunk_index | INTEGER | no |  |
| page_number | INTEGER | yes |  |
| section | VARCHAR(300) | no |  |
| text | TEXT | no |  |

## `evidence_items`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| project_id | VARCHAR(36) | no | FK projects.id |
| document_id | VARCHAR(36) | yes | FK documents.id |
| chunk_id | VARCHAR(36) | yes |  |
| source_type | VARCHAR(20) | no |  |
| stage | VARCHAR(30) | no |  |
| kind | VARCHAR(20) | no |  |
| text | TEXT | no |  |
| page_ref | VARCHAR(50) | yes |  |
| section | VARCHAR(300) | no |  |
| source_title | VARCHAR(500) | no |  |
| source_url | VARCHAR(1000) | no |  |
| source_org | VARCHAR(300) | no |  |
| source_date | VARCHAR(50) | no |  |
| related_ids | JSON | no |  |
| is_mock | BOOLEAN | no |  |
| created_at | DATETIME | no |  |

## `extraction_jobs`

| Column | Type | Null | Default / key |
|---|---|---|---|
| id | VARCHAR(36) | no | PK |
| document_id | VARCHAR(36) | no | FK documents.id |
| status | VARCHAR(20) | no |  |
| method | VARCHAR(50) | no |  |
| error | TEXT | no |  |
| started_at | DATETIME | no |  |
| finished_at | DATETIME | yes |  |

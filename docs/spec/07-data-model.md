# 7. Μοντέλο δεδομένων

Βάση: PostgreSQL. Τα αναγνωριστικά είναι UUID. Οι χρονικές στιγμές είναι `timestamptz` σε UTC. Τα χρηματικά ποσά είναι `numeric(12,4)` σε EUR. Το κείμενο κατάστασης είναι αγγλικό enum στο επίπεδο εφαρμογής και `text` με check constraint στη βάση.

## 7.1 Σχέσεις

```mermaid
erDiagram
  users ||--o{ projects : owns
  projects ||--o{ project_profiles : selects
  stack_profiles ||--o{ project_profiles : used_by
  projects ||--o{ requirement_versions : has
  requirement_versions ||--o{ requirement_items : contains
  projects ||--o{ artifacts : stores
  projects ||--o{ workflow_runs : runs
  workflow_runs ||--o{ tasks : contains
  tasks ||--o{ task_dependencies : waits_on
  tasks ||--o{ tool_calls : records
  tasks ||--o{ checkpoints : saves
  tasks ||--o{ approvals : may_need
  projects ||--o{ cost_reservations : reserves
  tasks ||--o{ usage_records : spends
  projects ||--o{ repository_bindings : links
  agent_definitions ||--o{ agent_prompt_versions : versions
  tasks }o--|| agent_definitions : assigned
  projects ||--o{ audit_events : audits
  projects ||--o{ memory_items : remembers
  workflow_runs ||--o{ jobs : enqueues
  tasks ||--o{ jobs : may_enqueue
```

## 7.2 Πίνακες

### users

Ένας χρήστης. Πεδία: `id`, `email`, `display_name`, `password_hash`, `totp_enabled`, `totp_secret`, `totp_pending_secret`, `created_at`. Το email του ιδιοκτήτη είναι `douniash@gmail.com`. Το `password_hash` μένει κενό μέχρι την πρώτη ρύθμιση κωδικού. Δεν αποθηκεύεται ο κωδικός σε καθαρή μορφή. Το `totp_secret` μένει στην τοπική βάση και δεν επιστρέφεται μετά την ενεργοποίηση.

### api_tokens

`id`, `user_id`, `name`, `token_prefix`, `token_hash`, `created_at`, `last_used_at`, `revoked_at`. Το secret δεν αποθηκεύεται. Το prefix είναι τα πρώτα γράμματα για αναγνώριση στη λίστα.

### auth_sessions

`id`, `user_id`, `token_hash`, `expires_at`, `created_at`. Το cookie κρατά το token. Στη βάση μένει μόνο το SHA-256 του token.

### auth_challenges

`id`, `user_id`, `token_hash`, `expires_at`, `created_at`. Κρατά το εκκρεμές βήμα TOTP μετά από σωστό κωδικό.

### auth_recovery_codes

`id`, `user_id`, `code_hash`, `used_at`, `created_at`. Κάθε κωδικός ανάκτησης χρησιμοποιείται μία φορά.

### teams

`id`, `name`, `created_at`. Στο P8.3 υπάρχει μία προεπιλεγμένη ομάδα `AppForge`.

### notification_channels

`id`, `kind` (`webhook`, `slack`, `teams`, `telegram`), `name`, `target_url`, `enabled`, `last_status`, `last_error`, `created_at`. Το URL το δίνει ο χρήστης.

### billing_invoices

`id`, `period` (`YYYY-MM`), `status` (`draft`, `issued`, `paid`), `amount_eur`, `created_at`, `issued_at`, `paid_at`. Το ποσό βγαίνει από `usage_records`.

### billing_invoice_lines

`id`, `invoice_id`, `description`, `amount_eur`.

### marketplace_installs

`id`, `catalog_key`, `installed_by`, `created_at`.

### team_members

`id`, `team_id`, `user_id`, `role`, `created_at`. Ρόλοι: `owner`, `admin`, `member`, `viewer`.

### stack_profiles

Κατάλογος. Γραμμές σπόρου:

| key | status | targets |
|---|---|---|
| `web-next` | active | node |
| `rest-fastapi` | active | python |
| `mobile-flutter` | active | `android` |
| `fabric-powerbi` | deferred | κανένα |

Πεδία ακόμα: `test_command`, `build_command`, `sandbox_image`, `contract_artifact_type`.

Τιμές σπόρου εντολών (βλέπε κεφάλαιο 10):

| key | test_command | build_command | sandbox_image | contract_artifact_type |
|---|---|---|---|---|
| `web-next` | `npm test` | `npm run build` | `node:22` | `screen_contract` |
| `rest-fastapi` | `pytest` | `ruff check .` | `python:3.12-slim` | `openapi` |
| `mobile-flutter` | `flutter test` | `flutter build apk --debug` | `appforge-mobile-flutter` | `screen_contract` |
| `fabric-powerbi` | — | — | — | `semantic_model` |

### projects

`id`, `owner_id`, `team_id`, `name`, `category`, `status`, `autonomy`, `budget_eur`, `currency`, `created_at`, `updated_at`.

Στο P9 το `category` γίνεται `maintenance` όταν ο χρήστης μετατρέψει το project. Το `repository_bindings.origin` είναι `created`, `connected` ή `uploaded`. Για ZIP που μένει τοπικά, `github_owner` και `github_repo` μένουν κενά και το `remote_url` είναι κενό.

### maintenance_tickets

`id`, `project_id`, `title`, `body`, `kind` (`update`, `upgrade`, `extend`), `status`, `branch`, `plan_summary`, `created_at`, `approved_at`, `completed_at`, `archived_at`.

Καταστάσεις: `draft`, `awaiting_approval`, `running`, `blocked`, `completed`, `archived`. Στο P9 το Mark complete γράφει `completed` και αμέσως `archived`.

### ticket_messages

`id`, `ticket_id`, `role` (`user` ή `agent`), `content`, `created_at`. Προαιρετική συζήτηση με τον Ticket Agent.

`autonomy`: `manual`, `semi_autonomous`, `autonomous`.

### project_profiles

`project_id`, `profile_key`, `target` (nullable, για mobile μόνο `android`).

### requirement_versions

`id`, `project_id`, `number`, `status` (`open`, `awaiting_approval`, `approved`, `superseded`), `approved_at`.

### requirement_items

`id`, `version_id`, `type`, `title`, `body`, `severity` (`info`, `critical` για ανοιχτά σημεία), `sort_order`.

### artifacts

`id`, `project_id`, `version_id`, `task_id`, `type`, `title`, `body`, `uri`.

Τύποι: `prd`, `functional_spec`, `technical_spec`, `data_model`, `openapi`, `screen_contract`, `adr`, `test_report`, `review`, `implementation_plan`.

### agent_definitions και agent_prompt_versions

Όπως στο κεφάλαιο 4. Η έκδοση έχει `instructions`, `created_at`, `created_by`.

### workflow_templates

`key`, `name`, `profile_keys` (πίνακας κειμένου), `definition` (json με στάδια και εξαρτήσεις). Σπόροι: `new_web_api`, `new_mobile`, `existing_change`.

### workflow_runs

`id`, `project_id`, `template_key`, `requirement_version_id`, `status`, `started_at`, `finished_at`.

Καταστάσεις run: `pending`, `running`, `paused`, `blocked`, `succeeded`, `failed`, `cancelled`.

### tasks

`id`, `run_id`, `key`, `title`, `agent_key`, `status`, `ownership_globs` (json), `retry_count`, `max_retries`, `reserved_eur`, `actual_eur`, `checkpoint_id`, `last_error_signature`, `error_repeat_count`.

### task_dependencies

`task_id`, `depends_on_task_id`.

### tool_calls

`id`, `task_id`, `sequence`, `tool_name`, `request_redacted`, `result_redacted`, `exit_code`, `started_at`, `finished_at`.

### checkpoints

`id`, `task_id`, `sequence`, `git_sha`, `artifact_ids`.

### approvals

`id`, `project_id`, `task_id`, `type` (`plan`, `architecture`, `budget`, `merge`, `permission`), `status` (`open`, `approved`, `rejected`), `notes`, `decided_at`.

### cost_reservations

`id`, `project_id`, `task_id`, `amount_eur`, `status` (`held`, `committed`, `released`).

### usage_records

`id`, `project_id`, `task_id`, `provider`, `model`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `cost_eur`, `created_at`.

### model_prices

`provider`, `model`, `input_per_mtok_usd`, `output_per_mtok_usd`, `cache_read_per_mtok_usd`, `valid_from`.

### repository_bindings

`project_id`, `github_owner`, `github_repo`, `default_branch`, `develop_branch`, `remote_url`, `origin` (`created` ή `connected`).

### secret_refs

`id`, `name`, `scope` (`platform` ή project id), `backend` (`local_encrypted`). Δεν υπάρχει στήλη με την τιμή. Η τιμή μένει στο κρυπτογραφημένο αρχείο εκτός του schema που διαβάζουν οι agents.

### audit_events

`id`, `project_id`, `actor_type` (`user`, `engine`, `agent`), `actor_id`, `action`, `entity_type`, `entity_id`, `payload_redacted`, `created_at`.

### memory_items

`id`, `scope` (`global`, `project`, `agent`, `task`), `scope_id`, `kind`, `body`, `created_at`. Στο MVP γράφονται ADRs και αποφάσεις έγκρισης. Η επιλεκτική ανάκτηση για το context είναι φάση P5.

### notifications

`id`, `user_id`, `project_id`, `type`, `title`, `body`, `read_at`, `created_at`.

### eval_cases και eval_runs

`eval_cases`: `key`, `profile_key`, `fixture_ref`, `expected`.

`eval_runs`: `case_key`, `git_sha` της πλατφόρμας, `status`, `cost_eur`, `started_at`, `finished_at`.

### jobs

Ουρά εργασιών του worker. Αντικαθιστά εξωτερικό broker στο MVP.

`id`, `kind`, `payload` (json), `status` (`pending`, `running`, `completed`, `failed`, `cancelled`), `priority`, `run_id`, `task_id`, `attempts`, `max_attempts`, `locked_by`, `locked_at`, `available_at`, `last_error`, `created_at`, `finished_at`.

Τύποι `kind`:

- `execute_task` — τρέχει ένα task agent μέσω του gateway και των tools.
- `run_sandbox` — εκτέλεση εντολής στο container του project.
- `integrate_branches` — βήμα integrator του κεφαλαίου 5.
- `open_pull_request` — δημιουργία ή ενημέρωση PR στο GitHub.
- `evaluate_project` — τρέχει eval harness.

Η ανάκτηση γίνεται με `SELECT ... FOR UPDATE SKIP LOCKED` όπου `status = pending` και `available_at <= now()`. Το `locked_by` είναι id της διεργασίας worker. Αν το lock είναι παλιότερο από δύο φορές το `max_runtime_minutes` του task, το job επιστρέφει σε `pending` και αυξάνεται το `attempts`.

### requirement_sessions (προαιρετικός πίνακας)

Σύνδεση ανοιχτής συνέντευξης με `requirement_version` σε κατάσταση `open`. Πεδία: `id`, `project_id`, `version_id`, `created_at`, `closed_at`. Αν προτιμηθεί λιγότερος σχήματος, το ίδιο κάνει μια ανοιχτή `requirement_version` χωρίς ξεχωριστό πίνακα. Το API του κεφαλαίου 8 παραμένει το ίδιο.

## 7.3 Επέκταση μνήμης (φάση P5)

Στη φάση P5 η επιλεκτική ανάκτηση διαλέγει σχετικές εγγραφές `memory_items` για το context του μοντέλου. Η επέκταση `pgvector` και η στήλη `embedding` μπαίνουν όταν η τοπική PostgreSQL έχει το extension. Μέχρι τότε η επιλογή γίνεται με επικάλυψη λέξεων. Δεν απαιτείται στο schema της P1–P3.

## 7.4 Κανόνες ακεραιότητας

- Δεν διαγράφεται `requirement_version` που έχει run.
- Δεν υπάρχουν δύο `approved` εκδόσεις για το ίδιο project. Η προηγούμενη γίνεται `superseded`.
- Το άθροισμα `held + committed` δεσμεύσεων δεν ξεπερνά το `projects.budget_eur`. Ελέγχεται σε transaction.
- `stack_profiles.status = deferred` δεν μπαίνει σε νέο `project_profiles`.

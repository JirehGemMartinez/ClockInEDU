# OJT Manager — Backend API Handoff

**Document purpose:** Backend API reference, integration contract, security notes, and verified regression record.

**Project:** OJT Manager
**Backend:** Python 3.12.2 · Django 6.1.4 · MariaDB/MySQL
**Backend branch:** `backend`
**API root:** `/api/auth/`
**Status:** Backend 7.7 verification completed; frontend end-to-end verification is outside this backend-only test record.

---

## 1. Executive handoff summary

The backend dashboard/API integration work is complete for the scope verified in this handoff. The API route configuration contains **41 URL patterns** under `/api/auth/`, including authentication, placement, attendance, daily logs, progress, weekly reports, milestones, submissions, grading, workplace evaluations, academic evaluations, four role-specific dashboards, and shared chart data.

The four supported OJT roles are:

- `student`
- `industry_mentor`
- `faculty_adviser`
- `system_admin`

The backend uses authenticated Django users and their `UserProfile` role as the authority for identity and access scope. Dashboard/chart endpoints are read-only and return role-scoped data. Business actions such as attendance review, weekly-report review, milestone grading, evaluation submission, and academic grade release remain on their dedicated endpoints rather than being performed by dashboard reads.

### Verified result

| Verification | Result |
|---|---:|
| Focused dashboard API contract suite | 6 passed |
| Dashboard/API regression suite | 142 passed |
| Complete `app` test discovery | **413 passed, 0 failures** |
| Django system check | No issues |
| Migration dry-run check | No changes detected |
| `git diff --check` | Clean |

The complete app test suite ran in **2557.801 seconds** (approximately 42 minutes, 38 seconds). The test database was preserved with `--keepdb`.

---

## 2. Backend architecture and responsibilities

| Area | Main files | Responsibility |
|---|---|---|
| URL routing | `config/urls.py`, `app/urls.py` | Mount the API under `/api/auth/` and map paths to view functions. |
| Core API views | `app/views.py` | Authentication, placements, attendance, daily logs, progress, weekly reports, milestones, and milestone submissions. |
| Roles and permissions | `app/roles.py`, `app/permissions.py` | Define valid roles, role lookup, role declarations, and the permission registry. |
| Request authorization | `app/middleware.py` | Enforce role and permission metadata declared on protected views. |
| Record ownership | `app/ownership.py` | Restrict querysets and resource access to records the authenticated user is allowed to access. |
| Attendance and approvals | `app/services/attendance_service.py`, `app/services/approval_service.py` | Clock-in/clock-out business rules and attendance/daily-log decisions. |
| Daily logs and progress | `app/services/daily_log_service.py`, `app/services/progress_service.py`, `app/services/hours_service.py` | Daily-log submission, approved/pending progress, and rendered-hours calculations. |
| Weekly reports | `app/services/weekly_report_service.py` | Report submission, revision, review, file handling, and associated business rules. |
| Milestones | `app/services/milestone_service.py`, `app/services/milestone_submission_service.py`, `app/services/milestone_grading_service.py` | Milestone lifecycle, submission history, document handling, and Adviser grading. |
| Evaluations | `app/services/workplace_evaluation_service.py`, `app/services/academic_evaluation_service.py` | Workplace and academic rubric workflows, scoring, submission, and release validation. |
| Student dashboard | `app/dashboard_views.py`, `app/services/dashboard_service.py` | Aggregate data for the authenticated Student. |
| Mentor dashboard | `app/mentor_dashboard_views.py`, `app/services/mentor_dashboard_service.py` | Assigned-placement monitoring and review queues for the authenticated Mentor. |
| Staff dashboards | `app/staff_dashboard_views.py`, `app/services/staff_dashboard_service.py` | Adviser monitoring and System Administrator platform summaries. |
| Risk monitoring | `app/services/risk_service.py` | Progress-versus-schedule classification using institutional thresholds. |
| Chart data | `app/chart_data_views.py`, `app/services/chart_data_service.py` | Role-aware, Chart.js-compatible data aggregation. |

**Design boundary:** Views handle HTTP concerns and translate requests/responses. Services hold domain/business rules. Ownership and permission checks constrain which records a user can act on or see. Dashboard endpoints aggregate and present data; they do not replace the underlying workflow endpoints.

---

## 3. Authentication and frontend request lifecycle

The backend uses Django authentication sessions, with a CSRF-protected request flow.

### Recommended browser sequence

1. Request `GET /api/auth/csrf/` to obtain a CSRF token and establish the CSRF cookie.
2. Submit `POST /api/auth/login/` with the user's `username` and `password`.
3. Preserve the session cookie returned by Django.
4. For state-changing requests, send the CSRF token in the `X-CSRFToken` header and preserve the session cookie.
5. Use `GET /api/auth/me/` to check the currently authenticated account and its role.
6. Use `POST /api/auth/logout/` to end the session.

For browser `fetch` requests, the frontend should preserve cookies. When frontend and backend are cross-origin, the browser request must use the appropriate credentials mode and the backend deployment must be configured with matching trusted origins, CORS policy (if used), and cookie settings.

### Request body handling

The shared `read_request_data()` helper in `app/views.py` accepts JSON objects when `Content-Type: application/json` is used, and standard form-encoded request data otherwise. Invalid JSON or a non-object JSON body is rejected by the helper.

### Authentication/account endpoints

| Method | Endpoint | View | Purpose |
|---|---|---|---|
| `GET` | `/api/auth/csrf/` | `csrf_token` | Return a CSRF token and set the CSRF cookie. |
| `POST` | `/api/auth/login/` | `login_view` | Authenticate credentials, apply failed-login throttling, require an OJT profile, and establish a session. |
| `POST` | `/api/auth/logout/` | `logout_view` | End the current session. |
| `GET` | `/api/auth/me/` | `current_user` | Return the authenticated user's safe account/role details. |
| `POST` | `/api/auth/password/change/` | `change_password_view` | Validate the old password and new-password confirmation, then change the password. |

Login throttling is configured in `app/views.py` with a maximum of five failed attempts in a 15-minute window. The login implementation stores a hashed identifier in the cache rather than a raw username/IP combination.

---

## 4. API endpoint catalogue

All paths below are relative to the `/api/auth/` API root. Dynamic `{record_id}` path segments are integer record identifiers.

### 4.1 Placements

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET` | `/placements/` | `placement_list` | Returns placements visible under the role-specific placement permission and ownership filter. |
| `GET` | `/placements/{record_id}/` | `placement_detail` | Returns an individual placement only when the requester is authorized for that record. |

### 4.2 Attendance, daily logs, and progress

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET` | `/attendance/` | `attendance_list` | Role-scoped attendance records. |
| `GET` | `/attendance/{record_id}/` | `attendance_detail` | A single attendance record subject to ownership checks. |
| `GET`, `POST` | `/daily-logs/` | `daily_log_list` | List visible logs or submit a daily log according to the request method and user permissions. |
| `GET` | `/daily-logs/{record_id}/` | `daily_log_detail` | A single daily log subject to ownership checks. |
| `POST` | `/attendance/clock-in/` | `attendance_clock_in` | Student clock-in action. |
| `POST` | `/attendance/{record_id}/clock-out/` | `attendance_clock_out` | Student clock-out action for the referenced attendance record. |
| `POST` | `/attendance/{record_id}/review/` | `attendance_review_view` | Industry Mentor attendance review action. |
| `POST` | `/daily-logs/{record_id}/review/` | `daily_log_review_view` | Industry Mentor daily-log review action. |
| `GET` | `/progress/` | `placement_progress_view` | Progress data scoped to the authenticated Student, assigned Mentor, or assigned Adviser as permitted. |

### 4.3 Weekly reports

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET`, `POST` | `/weekly-reports/` | `weekly_report_list` | List visible reports or submit a report, subject to role and placement ownership. |
| `GET` | `/weekly-reports/{record_id}/` | `weekly_report_detail` | Read an authorized report. |
| `POST` | `/weekly-reports/{record_id}/review/` | `weekly_report_review_view` | Faculty Adviser review decision. |
| `GET` | `/weekly-reports/{record_id}/download/` | `weekly_report_download` | Download an authorized private report file. |

### 4.4 Milestone management and submissions

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET`, `POST` | `/milestones/` | `milestone_list` | List visible milestones or create a milestone under Adviser/placement permissions. |
| `GET`, `PATCH` | `/milestones/{record_id}/` | `milestone_detail` | Read or update an authorized milestone according to its lifecycle state and role. |
| `POST` | `/milestones/{record_id}/cancel/` | `milestone_cancel_view` | Faculty Adviser cancellation action, subject to milestone state rules. |
| `POST` | `/milestones/{record_id}/submissions/` | `milestone_submission_create_view` | Student submission for the referenced milestone. |
| `GET` | `/milestone-submissions/` | `milestone_submission_list` | List submissions visible to the requester. |
| `GET` | `/milestone-submissions/{record_id}/` | `milestone_submission_detail` | Read an authorized submission and its history/details. |
| `GET` | `/milestone-submissions/{record_id}/download/` | `milestone_submission_download` | Download the private submission document when authorized. |
| `POST` | `/milestone-submissions/{record_id}/grade/` | `milestone_submission_grade_view` | Faculty Adviser grading/review action. |

### 4.5 Workplace evaluations

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET` | `/workplace-evaluations/` | `workplace_evaluation_list_view` | List evaluations visible to the requester; draft/submitted visibility is role- and ownership-sensitive. |
| `POST` | `/placements/{record_id}/workplace-evaluations/` | `workplace_evaluation_create_view` | Assigned Industry Mentor creates an evaluation for the placement. |
| `GET`, `PATCH` | `/workplace-evaluations/{record_id}/` | `workplace_evaluation_detail_view` | Read or update the evaluation where role, ownership, and evaluation state allow it. |
| `POST` | `/workplace-evaluations/{record_id}/submit/` | `workplace_evaluation_submit_view` | Assigned Industry Mentor submits the completed workplace evaluation. |

### 4.6 Academic evaluations

| Method | Path | View | Access/data boundary |
|---|---|---|---|
| `GET` | `/academic-evaluations/` | `academic_evaluation_list_view` | List academic evaluations visible to the requester. |
| `POST` | `/placements/{record_id}/academic-evaluations/` | `academic_evaluation_create_view` | Assigned Faculty Adviser creates an academic evaluation draft. |
| `GET`, `PATCH` | `/academic-evaluations/{record_id}/` | `academic_evaluation_detail_view` | Read or update the evaluation subject to Adviser ownership and draft/finalization rules. |
| `POST` | `/academic-evaluations/{record_id}/release/` | `academic_evaluation_release_view` | Faculty Adviser grade-release action after release-readiness requirements are satisfied. |

### 4.7 Dashboards and chart data

These five endpoints are explicitly covered by the dashboard API contract tests. All are read-only `GET` endpoints.

| Method | Path | Required role / scope | Purpose |
|---|---|---|---|
| `GET` | `/dashboard/student/` | `student` | Student's own placement, attendance, progress, report, milestone, submission, and released-grade summary. |
| `GET` | `/dashboard/mentor/` | `industry_mentor` | Assigned placements, review queues, workplace evaluation workflow, progress, and risk monitoring. |
| `GET` | `/dashboard/adviser/` | `faculty_adviser` | Advised placements, report/milestone review information, Mentor evaluation visibility, academic draft information, and release-readiness blockers. |
| `GET` | `/dashboard/admin/` | `system_admin` | Platform-level account, organization, placement, setting metadata, and audit summaries. |
| `GET` | `/dashboard/charts/` | All four supported roles | Role-aware chart datasets; each role receives only its permitted data scope. |

**Dashboard boundary:** Dashboard reads do not approve attendance or reports, grade milestone submissions, submit evaluations, or release academic grades. Those actions use their dedicated workflow endpoints above.

---

## 5. Role and ownership model

| Role identifier | Typical data scope and responsibilities |
|---|---|
| `student` | Own placements, own attendance and daily logs, own weekly reports and milestone submissions, own progress, and own released academic evaluation. |
| `industry_mentor` | Assigned placements and Students, attendance/daily-log review, and workplace evaluation workflow. |
| `faculty_adviser` | Advised placements, weekly-report review, milestone management/grading, submitted workplace evaluation visibility, and academic evaluation/release. |
| `system_admin` | Platform-level administration, account/organization/placement management, system settings management, and audit-log access. Administrative role does not automatically confer access to operational attendance, Mentor, or Adviser functions. |

The permission registry is centralized in `app/permissions.py`. Record-level restrictions are enforced through the ownership helpers and service/view checks. The authenticated `request.user` is the source of identity. Client-supplied IDs or query parameters must not be treated as authority to impersonate another Student, Mentor, Adviser, or role.

---

## 6. Response and chart contracts

### 6.1 General response patterns

Many JSON endpoints use a success/error envelope:

```json
{
  "success": true,
  "result": {}
}
```

or:

```json
{
  "success": false,
  "detail": "A safe, user-facing explanation."
}
```

The exact fields inside `result` vary by endpoint. Authentication endpoints and file-download endpoints have some endpoint-specific response shapes, so frontend code should follow the relevant endpoint serializer/view rather than assuming every endpoint has the same envelope. File-download routes return a file response when authorized rather than a JSON data object.

### 6.2 Dashboard response

The dashboard endpoints return a JSON response with `success` and `result`. The dashboard `result` includes a `generated_at` value and role-specific data. The dashboard contract tests verify that the role-appropriate identity key is present and has the authenticated user's ID:

- Student dashboard: `result.student.id`
- Mentor dashboard: `result.mentor.id`
- Faculty Adviser dashboard: `result.faculty_adviser.id`
- System Administrator dashboard: `result.administrator.id`

### 6.3 Chart response

The chart endpoint returns a role-scoped `result` with the following contract fields:

```json
{
  "success": true,
  "result": {
    "role": "student",
    "chart_format": "chartjs_data_v1",
    "generated_at": "...",
    "charts": [
      {
        "id": "...",
        "title": "...",
        "type": "...",
        "data": {
          "labels": [],
          "datasets": [
            { "data": [] }
          ]
        }
      }
    ]
  }
}
```

The example is a structural illustration; actual chart IDs, titles, types, labels, and datasets are produced by `chart_data_service.py`. Every dataset must contain exactly one data value per chart label. The backend supplies data, not frontend colors or visual styling.

Role data scopes:

- Student: own placements, attendance, submissions, and progress.
- Industry Mentor: assigned placements and relevant workplace evaluation/risk information.
- Faculty Adviser: advised placements and academic/release-readiness monitoring.
- System Administrator: platform aggregate charts; not the operational Student/Mentor/Adviser chart sets.

---

## 7. Security and privacy notes

1. **Authentication:** Protected requests rely on Django's authenticated session and `request.user`.
2. **CSRF:** State-changing browser requests must supply a valid CSRF token. The login endpoint itself is CSRF-protected, as covered by the authentication security tests.
3. **Role authorization:** View declarations such as `role_required()` and `permission_required()` are enforced by `RBACMiddleware`.
4. **Access-denied response consistency:** The 7.7 middleware update standardizes RBAC denial responses as JSON `{success: false, detail: ...}` with `Cache-Control: private, no-store` for HTTP 401/403 decisions made by the middleware.
5. **Record ownership:** Access to placement, attendance, report, submission, and evaluation records is constrained by the authenticated user's ownership/assignment relationships.
6. **Private dashboards and charts:** Dashboard and chart success responses are marked `private, no-store`.
7. **Private files:** Weekly-report and milestone-submission download handlers check visibility/authorization and do not expose public storage URLs in dashboard data.
8. **Sensitive administrator data:** The System Administrator dashboard returns summaries and metadata; tests verify that raw audit details and arbitrary system-setting values are redacted.
9. **No client role override:** Dashboard/chart scope comes from the logged-in account, not a client-supplied role, user ID, or placement ID.
10. **Read/write separation:** Dashboards and charts are read-only. Workflow changes remain on dedicated POST/PATCH endpoints.

---

## 8. Business logic boundaries to preserve

- Approved hours are computed through the authoritative progress/hours services; pending or rejected records must not be counted as approved.
- Attendance and daily-log approval are distinct review records and must follow their established state rules.
- Incomplete attendance must not become an actionable completed daily-log review.
- Weekly-report file validation and private storage behavior must remain enforced on submission and download.
- Milestone submissions preserve attempt history; revision requests permit a subsequent attempt while completed/approved states prevent invalid resubmission or grading.
- Workplace and academic evaluations remain separate evaluation types with different role ownership and rubric rules.
- Academic grade release must validate required evidence, including approved hours, approved weekly reports, milestone completion/latest approved submission, submitted Mentor evaluation, completed placement, and required academic rubric/feedback data.
- Risk classification must use configured thresholds. Missing or invalid institutional thresholds should remain explicitly unconfigured/unavailable rather than silently inventing defaults.
- Chart calculations should reuse authoritative business services where applicable, not duplicate progress or risk formulas in the view layer.

---

## 9. Regression record and reproduction commands

### Environment recorded by the developer

- Python: `3.12.2`
- Django: `6.1.4`
- Active environment: repository virtual environment at `../venv/`
- Database: local MariaDB/MySQL test database, Django test alias `default`
- Test database name shown by Django: `test_ojt_manager`

### 9.1 Focused dashboard contract suite

```bash
python -m py_compile app/middleware.py app/test_dashboard_api_contract.py
python manage.py test app.test_dashboard_api_contract --keepdb --verbosity 2
```

Observed result: **6 tests passed** in 11.742 seconds.

### 9.2 Dashboard/API integration regression

```bash
python manage.py test app.test_progress_service app.test_api_integration app.test_risk_service app.test_student_dashboard app.test_mentor_dashboard app.test_staff_dashboards app.test_chart_data app.test_dashboard_api_contract --keepdb
```

Observed result: **142 tests passed** in 841.953 seconds.

### 9.3 Complete application test discovery

```bash
python manage.py test app --keepdb --verbosity 2
```

Observed result:

```text
Found 413 test(s).
Ran 413 tests in 2557.801s
OK
```

All 413 discovered app tests passed.

### 9.4 Project integrity checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
git diff --check
```

Observed results:

```text
System check identified no issues (0 silenced).
No changes detected
```

`git diff --check` returned no errors.

---

## 10. Local development and Git handoff notes

At the beginning of a fresh Git Bash session with the current directory set to `backend`, activate the virtual environment:

```bash
source ../venv/Scripts/activate
python --version
```

The 7.7 work was performed on the existing `backend` branch. At the time of the recorded status check, Git reported:

```text
## backend...origin/backend [ahead 5]
```

The working tree contained pre-existing modified and untracked implementation files, documentation, migrations, local archives, and other development assets. They were deliberately preserved. No reset, clean, stash, commit, or push was performed as part of 7.7 verification.

Before a future commit or shared ZIP handoff, review `git status` and `.gitignore`. Do not include `.env`, virtual environments, database files/backups, local MariaDB installation folders, Python cache directories, or other machine-specific binaries in a source archive.

Suggested documentation destination in the local project:

```text
ojt-manager/
└── Documentation/
    └── backend_api_handoff.md
```

---

## 11. Remaining integration boundary

The backend endpoint catalogue, role scoping, response structures, middleware behavior, and backend regression tests are verified by the recorded checks. This does **not** claim that the separate frontend has completed live browser integration or visual acceptance testing. The frontend team should consume the existing endpoints and chart contract, preserve the Django session/CSRF flow, and avoid duplicating backend business calculations or trusting client-supplied identity/role values.

---

## 12. Glossary

| Term | Meaning |
|---|---|
| API | Application Programming Interface; the HTTP endpoints through which the frontend communicates with the backend. |
| CSRF | Cross-Site Request Forgery; a browser security risk mitigated here with Django's CSRF token/cookie mechanism. |
| Endpoint | A specific HTTP method and URL handled by a backend view. |
| RBAC | Role-Based Access Control; authorization based on a user's assigned role and permissions. |
| Role | The OJT account category assigned through `UserProfile`. |
| Permission | A named capability registered for one or more roles in `app/permissions.py`. |
| Ownership scope | The rule restricting a user to records they own, supervise, or are assigned to advise. |
| Service layer | Backend modules containing reusable business rules separate from HTTP request handling. |
| Response envelope | The outer JSON structure indicating success or failure and carrying result/detail data. |
| `private, no-store` | HTTP cache policy used to prevent private response data from being stored by browser/shared caches. |
| Chart.js data | Labels and datasets in the structure expected by the frontend chart library; styling remains frontend-owned. |
| Regression test | A test that checks existing behavior still works after new changes. |
| Migration dry run | A check that detects whether Django model changes would require a new database migration without creating one. |

---

**Handoff status:** Backend 7.7 regression and verification completed based on the terminal output supplied on December 8, 2026. The complete app suite passed 413/413 tests. No new database migration was required.

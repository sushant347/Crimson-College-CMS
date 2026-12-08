# Crimson College CMS engineering review

## Architecture

The campus application has a React 18 single-page frontend built with Vite, a FastAPI service and a relational database managed by Alembic. FastAPI registers 122 feature operations in 13 routers under `/api`, alongside separate health endpoints. SQLAlchemy maps 18 tables at revision `0009`. The browser and API share a cookie session. The sidebar, route guards and API each use the signed-in role, and the API applies department or ownership constraints where a role alone is insufficient.

| Area | What happens in the application | Source |
| --- | --- | --- |
| Accounts and sessions | Public registration creates students. Staff provisioning is privileged. The server checks the active account and token version on each authenticated request. Browser access and refresh tokens use HttpOnly cookies. An Axios interceptor coordinates concurrent refreshes. | `routers/auth.py`, `dependencies.py`, `AuthContext.jsx`, `api/client.js` |
| Academics | Schedule creation checks timetable conflicts. Attendance and exam results attach to students and subjects. Mark entry and publication have separate privileges. Students retrieve their own published results. | `routers/academics.py`, `utils/attendance_math.py`, `StudentAcademics.jsx`, `TeacherAcademics.jsx` |
| Complaints | Filing links a student profile to a ticket, generates a tracking receipt and writes an audit entry. Staff visibility depends on assignment and department. Status changes follow explicit transitions. | `routers/complaints.py`, `ComplaintsPanel.jsx` |
| Events | Organizers set a venue, date and capacity. Registration allocates a seat backed by a uniqueness constraint. Staff can preview a ticket, check it in and inspect attendance. | `routers/events.py`, `EventsPanel.jsx`, migration `0003` |
| Lost and found | Listings carry type, category and status. The service ranks candidate matches, supports photographs and checks who can modify a listing. | `routers/lost_found.py`, `utils/matching.py`, `LostFoundPanel.jsx` |
| Notices and uploads | Notices use role and department targeting. Image and document uploads have distinct validation and serving paths. Document download requires authentication. | `routers/notices.py`, `routers/uploads.py`, `utils/storage.py` |
| Reporting | Role-specific dashboards aggregate academic and campus records. ReportLab generates downloadable attendance, results, complaint, event and system reports. | `routers/analytics.py`, `routers/reports.py`, `services/pdf_service.py` |
| Operations | Alembic owns schema upgrades. The async seeder supplies campus demo data. Audit middleware records request outcomes and the retention script handles selected historical records. | `alembic/`, `scripts/seed_db.py`, `core/audit.py`, `core/retention.py` |

Backend paths in the table are relative to `backend/app` except migrations and scripts, which are under `backend`. Frontend screens are under `frontend/src/pages`.

## Administrator workflow

Sign in as an Admin and open **Campus CMS** in the sidebar. The editor keeps local changes until **Save draft**. Other users continue to see the live release. **Preview menu** runs the same server-side filter used by that audience. **Publish draft** activates navigation, flags and automation rules together. The administration link remains available if a release hides every configurable link.

1. Under **Navigation**, expand a group to change labels, icons, ordering, destinations and audience. Groups can contain other groups. A destination must correspond to a registered page.
2. Under **Feature flags**, create a named flag, assign it to a menu item and preview the audience. Flags control menu visibility. Direct page visits still use the route guard and API permissions.
3. Under **Automations**, choose a campus event, an optional equality condition and an approved action. For example, match a filed complaint with category **Infrastructure** and open a facilities review task.
4. Under **Releases**, restore an earlier published version or the original campus defaults. The restore writes a new release and retains the previous versions. A version conflict returns HTTP 409 and keeps the local editor contents available until reload.
5. Under **Activity**, inspect the event, record identifier, rule, release and outcome. Complete an open review once the campus office has handled it.

## Appearance and navigation

In **Campus CMS → Appearance**, edit the site name, college name, brand initials, primary color, sign-in message and optional campus banner. Choose comfortable or compact spacing and a left sidebar, right sidebar or top navigation on desktop. Mobile retains its menu toggle. The preview shows the draft brand colors and text. The server checks contrast before saving. Banner and branding text appear on the sign-in page and are public.

Use **Navigation** to add or reorder groups and links, change their labels, choose a destination and limit visibility by role or feature flag. Page titles follow the published menu labels. Save the draft and publish it when ready. The open editor applies the release immediately. Other active sessions refresh on focus or within one minute. Restoring a release also restores its appearance. Older releases inherit the original college theme.

## Analytics loading

The summary, attendance, complaints and event panels load independently. A failed request displays a retry in the affected panel. The date selector reloads only attendance. The subject table requests totals while other API consumers can still request the complete daily series. Faculty see their scoped academic totals and campus event participation. The system-wide PDF remains an Admin action.

## Campus talent showcase

Students open **Talent showcase** from the campus menu or their profile. They submit a project title, primary skill, campus description and private evidence. Faculty can review pending entries belonging to their department. Admins can review across departments. A decision includes feedback visible to the student. A conditional database update lets only the first review of a pending entry succeed.

Approved projects become searchable by skill or title for signed-in campus members. The directory shows the student's name, department and project description. Evidence and reviewer feedback stay out of directory responses. An Admin can feature or unpublish an approved entry. Students can withdraw their own approved or pending entries. A database constraint requires featured entries to be approved.

To automate exhibition planning, add a **Talent project approved** rule under **Campus CMS → Automations**. Select **Open a review task**, optionally enter a primary skill and publish. Approval writes the project decision, audit record and any matching jobs in one transaction.

## Independent release approval

For campuses with at least two active Admin accounts, set `CMS_REQUIRE_PEER_APPROVAL=true` on every API instance and restart. The draft author saves a proposal. A second Admin opens **Releases**, examines the changed navigation, rules and flags alongside the live values, and publishes the reviewed version. Concurrent edits invalidate the version being approved. Restoring an earlier release also creates a draft for a second administrator. The policy defaults to off for existing installations with one administrator.

## What a publication changes

| Operation | Interface | Persistence |
| --- | --- | --- |
| Load or preview the menu | `GET /api/cms/navigation`, `POST /api/cms/preview/{role}` | Live reads require sign-in. Preview requires Admin. The server evaluates route eligibility, ancestor permissions and flags recursively. |
| Edit or release a configuration | `GET /api/cms/workspace`, `PUT /api/cms/draft`, `POST /api/cms/publish` | Each change inserts a complete JSON snapshot and an audit entry in one transaction. An expected version and a unique revision key resolve competing writes. |
| Restore a version | `POST /api/cms/rollback/{version}` | The selected snapshot becomes a new published row. The API accepts a prior published revision or version zero. |
| Process campus events | Complaint and event creation APIs | The business transaction enqueues one job per matching rule. Each job retains its release and action details so later edits leave scheduled work intact. |
| Inspect or complete work | `GET /api/cms/jobs`, `POST /api/cms/jobs/{id}/complete` | The job list supports cursor pagination. A conditional update allows only an open review to transition to done. |

The worker polls every five seconds while the API is running. A database uniqueness constraint reserves up to 20 action slots per calendar minute across workers. Excess work stays queued. Configuration validation limits each release to 16 rules, 100 navigation items and five levels. The built-in notification and review actions never emit a supported trigger.

## Delivery and operation

The three event types are `complaint.created`, `event.created` and `talent.approved`. Conditions compare the complaint category, event venue or primary skill. The approved actions are an admin-targeted notice, an internal review task and an HTTPS webhook. Admins choose the action and message. The deployment operator supplies the webhook destination in `CMS_WEBHOOK_URL`. External delivery includes a job-specific idempotency key and does not follow redirects.

Local actions and job completion commit together. Webhooks cross a network boundary. A failed HTTP attempt is visible in Activity. An interrupted in-flight attempt becomes uncertain after five minutes. Operators should reconcile such jobs against the receiver's idempotency log. A configuration rollback changes future matching and leaves previous deliveries and open tasks in their recorded state.

Apply `alembic upgrade head` from `backend` before starting the new API. The Windows launcher is `start.ps1`. For an existing deployment, apply the migration separately and start the API and frontend with the existing deployment process. The original launch notes refer to additional Docker and shell launcher files absent from the supplied snapshot.

## Review findings and remaining boundaries

- Document download authorizes signed-in users who know the stored filename. If a new CMS rule needs to send confidential records, it will require document-level ownership or audience checks. The implemented webhook sends a configured message, event type and record identifiers.
- Frontend route roles and the backend route catalogue both describe campus pages. Adding a page requires updating both declarations. Configuration can select or narrow the catalogue already shipped with the app.
- The API and uploaded files have different backup needs. A recovery procedure needs the relational database and the upload directory. The CMS tables are included in database backups. The built-in retention script currently covers audit records, login attempts and password reset tokens.
- The automated suite uses SQLite for isolation. The existing GitHub workflow separately exercises MySQL migrations. Local verification covered the Python suite, frontend component suite, production bundle, eight migrations and a demo-scale seed. Webhook handling was verified with a simulated receiver.
- Git history includes the original GitHub commit and 384 reconstructed source-import commits with assigned dates from November 13 through December 7, 2026. Each import records its reconstructed origin. The December 8 implementation commits record the current CMS work.

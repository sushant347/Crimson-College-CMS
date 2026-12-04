# Database schema — Campus Service Hub

Database: `campus_hub_db` (MySQL 8 by default; PostgreSQL deployments can set
`DATABASE_URL=postgresql+psycopg://...`)

## Entity relationship overview

```
                              ┌──────────────┐
                              │    USERS     │
                              │ user_id (PK) │
                              │ email (UQ)   │
                              │ password_hash│
                              │ role (ENUM)  │
                              │ is_active    │
                              └──────┬───────┘
        ┌────────────┬───────────────┼────────────────┬──────────────┐
        │ 1:1        │ 1:N           │ 1:N            │ 1:N          │ 1:N
        ▼            ▼               ▼                ▼              ▼
┌───────────────┐ ┌─────────┐ ┌────────────┐ ┌──────────────┐ ┌───────────┐
│STUDENT_PROFILE│ │ SUBJECTS│ │   EVENTS   │ │LOST_FOUND    │ │  NOTICES  │
│student_id (PK)│ │subject  │ │event_id PK │ │item_id PK    │ │notice_id  │
│user_id (FK,UQ)│ │_id (PK) │ │created_by  │ │reported_by   │ │posted_by  │
│roll_no (UQ)   │ │teacher  │ │  (FK,SETNL)│ │  (FK,CASCADE)│ │(FK,SETNL) │
│full_name      │ │_id (FK, │ └─────┬──────┘ └──────────────┘ └───────────┘
│semester       │ │  SETNULL)│      │ 1:N
│department     │ └────┬────┘       ▼
└───────┬───────┘      │      ┌────────────────────┐        ┌────────────┐
        │              │      │EVENT_REGISTRATIONS │        │ AUDIT_LOGS │
        │              │      │reg_id (PK)         │        │log_id (PK) │
        │              │      │event_id  (FK,CASC) │        │user_id     │
        │              │      │student_id(FK,CASC) │        │ (FK,SETNL) │
        │              │      │seat_no  (UQ w/evt) │        │action      │
        │              │      │qr_token (UQ)       │        │            │
        │              │      │checked_in          │        │entity      │
        │              │      └────────────────────┘        │timestamp   │
        │              │                                    └────────────┘
        │              ├──────────────┬──────────────┬───────────────┐
        │              ▼              ▼              ▼               ▼
        │      ┌───────────────┐ ┌──────────┐ ┌───────────┐ ┌──────────────┐
        │      │CLASS_SCHEDULES│ │ATTENDANCE│ │  RESULTS  │ │ ASSIGNMENTS  │
        │      │schedule_id PK │ │attendance│ │result_id  │ │assignment_id │
        │      │subject_id     │ │_id (PK)  │ │  (PK)     │ │  (PK)        │
        │      │  (FK,CASCADE) │ │student_id│ │student_id │ │subject_id    │
        │      │day_of_week    │ │subject_id│ │subject_id │ │  (FK,CASCADE)│
        │      │time_slot,room │ │date,statu│ │exam,marks │ │title,due_date│
        │      └───────────────┘ └────┬─────┘ └─────┬─────┘ └──────────────┘
        │                             │             │
        └─────────────────────────────┴─────────────┴──── 1:N from STUDENT_PROFILE
                                      │
                          ┌───────────┴────────────┐
                          │      COMPLAINTS        │
                          │ complaint_id (PK)      │
                          │ student_id (FK,CASCADE)│
                          │ assigned_to(FK,SETNULL)│
                          │ category, status       │
                          │ qr_token (UQ)          │
                          └────────────────────────┘
```

## Tables

### 1. `users`
| Column | Type | Notes |
|---|---|---|
| user_id | INT PK AI | |
| email | VARCHAR(255) | **UNIQUE**, indexed |
| password_hash | VARCHAR(255) | bcrypt digest |
| role | ENUM | Student / Teacher / Faculty / Admin — indexed |
| is_active | BOOL | indexed |
| department | VARCHAR(80) NULL | indexed. Department a staff member oversees; drives complaint visibility. NULL for students (theirs lives on `student_profiles`) and Admins (not scoped). Added in migration `0002`. |
| created_at / updated_at | DATETIME | `created_at` indexed |

Composite index: `(role, is_active)`.

### 2. `student_profiles`
`student_id` PK · `user_id` FK **UNIQUE** → `users` **CASCADE** ·
`roll_no` UNIQUE · `full_name` · `semester` · `department` · `phone` ·
`batch_year`. Composite index `(department, semester)`.

### 3. `subjects`
`subject_id` PK · `name` · `code` UNIQUE · `semester` · `department` ·
`credit_hours` · `teacher_id` FK → `users` **SET NULL**.
Composite index `(semester, department)`.

### 4. `class_schedules`
`schedule_id` PK · `subject_id` FK **CASCADE** · `day_of_week` ENUM ·
`time_slot` · `room`.
Unique `(subject_id, day_of_week, time_slot)`; index `(day_of_week, time_slot)`.

### 5. `attendance`
`attendance_id` PK · `student_id` FK **CASCADE** · `subject_id` FK **CASCADE** ·
`date` · `status` ENUM(Present, Absent) · `marked_by` FK **SET NULL**.
Unique `(student_id, subject_id, date)`.
Indexes: `(subject_id, date)`, `(student_id, subject_id)`, `(status, date)`.

### 6. `results`
`result_id` PK · `student_id` FK **CASCADE** · `subject_id` FK **CASCADE** ·
`exam_type` ENUM · `marks` · `max_marks` · `is_published` (indexed) ·
`published_at` · `published_by` FK → `users` **SET NULL**.
Unique `(student_id, subject_id, exam_type)`.
Indexes: `(subject_id, exam_type)`, `(student_id, exam_type)`,
`(is_published, created_at)`.

`is_published` gates student visibility: a Teacher enters marks (always
`False`), a Faculty member releases them. Editing marks resets the flag, so a
correction must be re-approved. Renamed from `published` in migration `0002`.

### 7. `assignments`
`assignment_id` PK · `subject_id` FK **CASCADE** · `title` · `description` ·
`due_date` (indexed) · `file_url`. Index `(subject_id, due_date)`.

### 8. `complaints`
`complaint_id` PK · `student_id` FK **CASCADE** · `assigned_to` FK **SET NULL** ·
`category` ENUM · `title` · `description` · `status` ENUM · `qr_token` UNIQUE ·
`resolution_note` · `created_at` / `updated_at` / `resolved_at`.
Indexes: `(status, created_at)`, `(category, status)`, `(assigned_to, status)`.

### 9. `events`
`event_id` PK · `title` · `description` · `event_date` · `venue` · `capacity` ·
`is_open` · `created_by` FK **SET NULL**. Index `(event_date, venue)`.

### 10. `event_registrations`
`reg_id` PK · `event_id` FK **CASCADE** · `student_id` FK **CASCADE** ·
`seat_no` · `qr_token` UNIQUE · `checked_in` · `checked_in_at` ·
`registered_at`.
Unique `(event_id, student_id)` and **`(event_id, seat_no)`**;
index `(event_id, checked_in)`.

`uq_registration_seat` is what actually enforces event capacity. Counting rows
and then inserting is a check-then-act race — a concurrency test proved it
oversells. Each registration instead claims an explicit 1-based `seat_no`, so a
duplicate claim is rejected by the database on any backend and the application
retries with a recomputed number. Added in migration `0003`.

### 11. `lost_found_items`
`item_id` PK · `reported_by` FK **CASCADE** · `type` ENUM(Lost, Found) ·
`title` · `category` · `description` · `location` · `image_url` ·
`status` ENUM · `reported_date`.
Indexes: `(type, status)`, `(category, reported_date)`.

### 12. `notices`
`notice_id` PK · `posted_by` FK **SET NULL** · `title` · `body` ·
`target_role` ENUM NULLABLE · `target_dept` NULLABLE · `is_pinned`.
NULL in a target column means "everyone".
Indexes: `(target_role, created_at)`, `(target_dept, created_at)`.

### 13. `audit_logs`
`log_id` PK · `user_id` FK **SET NULL** · `action` · `entity` · `entity_id` ·
`detail` · `ip_address` · `method` · `path` · `status_code` · `user_agent` ·
`timestamp`.
Indexes: `(entity, timestamp)`, `(user_id, timestamp)`,
`(action, timestamp)`, `method`, `status_code`.

The request-context columns were added in migration `0004`, when audit logging
became global. `status_code` is what lets the trail distinguish a delete that
**succeeded** from one the server **rejected** — the question an audit is
actually asked. All four are nullable, so rows written before the interceptor
existed remain valid.

## Cascade rationale

| Behaviour | Applied to | Why |
|---|---|---|
| `CASCADE` | student_profiles, attendance, results, assignments, class_schedules, complaints, event_registrations, lost_found_items | The child row has no meaning once the parent is gone. |
| `SET NULL` | subjects.teacher_id, complaints.assigned_to, events.created_by, notices.posted_by, attendance.marked_by, audit_logs.user_id | The record must outlive the person. Deleting a teacher must not delete the subject, and deleting an account must never erase its audit trail. |

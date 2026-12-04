# Campus Service Hub — Complete Project Explanation

> **Organized serially by module**: Events → Attendance → Class/Schedule → Admin → Faculty (HOD) → Teacher → Student → Complaints → Lost & Found → Notices → Assignments → Supporting Systems

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Technology Stack](#2-technology-stack)
3. [System Architecture](#3-system-architecture)
4. [User Roles & Permissions](#4-user-roles--permissions)
5. [Module 1 — Events (QR Ticketing)](#5-module-1--events-qr-ticketing)
6. [Module 2 — Attendance](#6-module-2--attendance)
7. [Module 3 — Classes, Subjects & Schedule](#7-module-3--classes-subjects--schedule)
8. [Module 4 — Admin](#8-module-4--admin)
9. [Module 5 — Faculty / HOD](#9-module-5--faculty--hod)
10. [Module 6 — Teacher](#10-module-6--teacher)
11. [Module 7 — Student](#11-module-7--student)
12. [Module 8 — Complaints (QR Receipts)](#12-module-8--complaints-qr-receipts)
13. [Module 9 — Lost & Found (Match Suggestions)](#13-module-9--lost--found-match-suggestions)
14. [Module 10 — Notices](#14-module-10--notices)
15. [Module 11 — Assignments](#15-module-11--assignments)
16. [Module 12 — Results / Marks](#16-module-12--results--marks)
17. [Module 13 — Authentication & Authorization](#17-module-13--authentication--authorization)
18. [Module 14 — Analytics / Dashboard](#18-module-14--analytics--dashboard)
19. [Module 15 — Reports (PDF Generation)](#19-module-15--reports-pdf-generation)
20. [Module 16 — Audit Trail](#20-module-16--audit-trail)
21. [Module 17 — Profile Management](#21-module-17--profile-management)
22. [Module 18 — File Uploads](#22-module-18--file-uploads)
23. [Database Schema & All Models](#23-database-schema--all-models)
24. [Complete API Endpoint Reference](#24-complete-api-endpoint-reference)
25. [Frontend Architecture](#25-frontend-architecture)
26. [Backend Architecture](#26-backend-architecture)
27. [State Management](#27-state-management)
28. [Error Handling](#28-error-handling)
29. [Configuration & Environment](#29-configuration--environment)
30. [Key Design Decisions](#30-key-design-decisions)
31. [Known Limitations](#31-known-limitations)
32. [Module → Files Quick Reference Map](#32-module--files-quick-reference-map)

---

## 1. Project Overview

**Name:** Campus Service Hub (CSH)

**Purpose:** An integrated, role-based web platform designed for Crimson College of Technology. It unifies essential campus services — academic tracking, complaint handling, event management (with QR ticketing), lost & found, notices, and attendance — replacing manual, paper-based processes with a single digital application.

**Problem it solves:** Fragmented campus operations — manual attendance on paper, no centralized event registration, untracked complaints, scattered notices, no digital lost & found system.

**Target Users:** Students, Teachers, Faculty (HODs), Admins

**Architecture:** Full-stack web application — React SPA (Vite) frontend + FastAPI Python backend + MySQL 8 database.

---

## 2. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | React 18.3 | UI library |
| **Build Tool** | Vite | Fast dev server & bundler |
| **Routing** | React Router v6 | Client-side SPA routing |
| **HTTP Client** | Axios | API calls to backend |
| **Charts** | Chart.js + react-chartjs-2 | Dashboard charts |
| **QR Codes** | qrcode.react | QR code rendering (event tickets, complaint receipts) |
| **Date Utils** | date-fns | Date formatting |
| **Styling** | Custom flat CSS | Crimson-themed, no framework |
| **Backend** | FastAPI (Python) | REST API framework |
| **ORM** | SQLAlchemy 2.0 | Database abstraction |
| **Migrations** | Alembic | Schema version control |
| **Validation** | Pydantic v2 | Request/response validation |
| **Auth Tokens** | python-jose (JWT, HS256) | JWT access + refresh tokens |
| **Passwords** | passlib (bcrypt, 12 rounds) | Password hashing |
| **Database** | MySQL 8 (via PyMySQL) | Relational data storage |
| **Server** | Uvicorn | ASGI server |
| **PDF** | ReportLab | PDF report generation (streamed, no disk I/O) |
| **QR Backend** | qrcode library | QR token generation for events/complaints |
| **Email** | smtplib | Fire-and-forget emails (password reset) |
| **Image** | Pillow, python-multipart | File upload validation & processing |

---

## 3. System Architecture

```
USER (Browser)
  ↓
REACT FRONTEND (Vite, port 5173)
  ↓ Axios HTTP (JSON + multipart)
FASTAPI BACKEND (Uvicorn, port 8000)
  ├── Audit Middleware (logs all POST/PUT/PATCH/DELETE automatically)
  ↓ SQLAlchemy ORM
MYSQL 8 DATABASE
```

**Request Flow (every operation follows this pattern):**

```
User Action (click/submit)
  → React Component (event handler)
    → API function (frontend/src/api/endpoints.js)
      → Axios HTTP request (with JWT Bearer token)
        → FastAPI Router (backend/app/routers/*.py)
          → Dependency Injection:
              - current_user() → JWT decode + token_version check
              - require_role() → role authorization check
              - get_db() → SQLAlchemy session
          → Router handler (business logic inline or via core services)
            → SQLAlchemy Model query (backend/app/models.py)
              → MySQL Database
            ← Query Result
          ← Pydantic dict / JSON response
        ← Axios Response
      ← Component state update (useState / useEffect re-fetch)
    ← UI Re-render
  ← User sees result (or toast notification on error)
```

**Audit middleware automatically records every mutating request (POST/PUT/PATCH/DELETE) into the `audit_logs` table — this happens transparently without explicit code in each router.**

---

## 4. User Roles & Permissions

The system has 4 roles, ordered hierarchically:

| Role | Code | Level | What They Can Do |
|---|---|---|---|
| **Student** | `student` | 1 | View own attendance, results, schedule. File complaints. Register for events. Report lost/found. View notices. Submit assignments |
| **Teacher** | `teacher` | 2 | Mark attendance for assigned subjects. Post assignments. Enter marks (as drafts). Scan event QR tickets. Update complaint status |
| **Faculty (HOD)** | `faculty` | 3 | Everything a Teacher can do + manage subjects/timetables. **Publish results**. Create notices. View users. Reopen resolved complaints |
| **Admin** | `admin` | 4 | Full system control. Manage all users/roles. View system-wide analytics. Access read-only audit trail. Download reports |

### How Permissions Are Enforced

**Backend** (`backend/app/dependencies.py`):
- `current_user(token)` → Decodes JWT, checks `token_version` matches DB (for revocation), returns User
- `require_role(*roles)` → Factory that returns a dependency raising HTTP 403 if user's role not in allowed list
- `is_staff(user)` → True if role in (`teacher`, `faculty`, `admin`)
- `is_faculty_or_admin(user)` → True if role in (`faculty`, `admin`)

**Frontend** (`frontend/src/App.jsx`):
- Routes are rendered conditionally based on `user.role` from `AuthContext`
- Navigation sidebar (`Nav` component) shows different links per role
- No separate `ProtectedRoute` wrapper — instead, conditional rendering in `App.jsx`

---

## 5. Module 1 — Events (QR Ticketing)

### What it does
Manages campus events with seat-limited registration, cryptographic QR ticket generation, and scan-and-admit check-in. Events have a capacity cap enforced at the database level.

### Database Models

**Table: `events`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK, auto |
| `title` | String(200) | NOT NULL |
| `description` | Text | Nullable |
| `date` | Date | NOT NULL |
| `time` | Time | Nullable |
| `venue` | String(120) | Nullable |
| `max_attendees` | Integer | Nullable (null = unlimited) |
| `banner_url` | String(500) | Nullable (uploaded image) |
| `organizer_id` | Integer FK → users.id | NOT NULL |
| `cancelled` | Boolean | Default False |
| `created_at` | DateTime | Auto |

**Table: `event_registrations`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK, auto |
| `event_id` | Integer FK → events.id | NOT NULL |
| `user_id` | Integer FK → users.id | NOT NULL |
| `seat_no` | Integer | NOT NULL |
| `qr_token` | String(120) | UNIQUE, NOT NULL — cryptographic token |
| `checked_in` | Boolean | Default False |
| `checked_in_at` | DateTime | Nullable |
| `created_at` | DateTime | Auto |

**Critical constraints:**
- `UNIQUE(event_id, seat_no)` → prevents overselling (database-level enforcement, not app-level)
- `UNIQUE(event_id, user_id)` → one registration per user per event

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/events` | List all events | All authenticated |
| `POST` | `/events` | Create event (multipart with banner) | Staff (teacher/faculty/admin) |
| `PUT` | `/events/{id}` | Update event | Creator or admin |
| `DELETE` | `/events/{id}` | Cancel event | Creator or admin |
| `POST` | `/events/{id}/register` | Register for event (claims seat, generates QR) | All authenticated |
| `DELETE` | `/events/{id}/register` | Cancel registration (frees seat) | Registered user |
| `GET` | `/events/my-registrations` | User's own registrations | All authenticated |
| `GET` | `/events/{id}/registrations` | List event registrations (organizer view) | Staff |
| `POST` | `/events/{id}/check-in` | Scan QR token to check in attendee | Staff |

### Backend Flow

**Files involved:**
- Router: `backend/app/routers/events.py`
- QR Service: `backend/app/core/qr_service.py`
- Models: `backend/app/models.py` → `Event`, `EventRegistration`

**Register for Event Flow (with seat claiming):**
```
POST /events/{id}/register
  → auth check: current_user()
  → queries Event WHERE id = ? AND cancelled = False
  → if max_attendees is set:
    → uses SELECT FOR UPDATE on event row (prevents race conditions)
    → counts current registrations
    → if count >= max_attendees → 409 Conflict "Event is full"
  → calculates seat_no = current_count + 1
  → generates qr_token via qr_service.generate_token()
  → INSERT INTO event_registrations (event_id, user_id, seat_no, qr_token)
    → UNIQUE(event_id, seat_no) constraint prevents duplicate seats
    → UNIQUE(event_id, user_id) constraint prevents double registration
  ← returns { registration_id, seat_no, qr_token }
```

**Check-in (QR Scan) Flow:**
```
POST /events/{id}/check-in  (body: { token: "..." })
  → auth check: require_role('teacher', 'faculty', 'admin')
  → qr_service.verify_token(token) → validates cryptographic signature
  → queries EventRegistration WHERE event_id = ? AND qr_token = ?
  → if not found → 404
  → if already checked_in → 409 "Already checked in"
  → UPDATE SET checked_in = True, checked_in_at = now()
  ← returns { success: true, seat_no, user_name }
```

### Frontend Page

**File:** `frontend/src/pages/EventsPanel.jsx`
**Route:** `/events`

**Features:**
- **Event Grid:** Tiles showing date, time, venue, organizer, seats remaining
- **Create Event (Staff):** Form with title, date, time, venue, max attendees, description, banner image upload
- **Register:** "Register me" button → claims seat → shows QR ticket modal
- **View Ticket:** Renders QR code using `qrcode.react` library showing the `qr_token`
- **Manage Registrations (Organizer):** Table of Name, Roll, Dept, Status (checked in / not), Actions
- **QR Scanner:** Input field captures USB barcode scanner keystrokes → `POST /events/{id}/check-in`
- **Cancel Event:** Marks event as cancelled

### Button Traces

**"Register me" button:**
```
Click "Register me"
  → eventApi.registerForEvent(eventId) → POST /events/{id}/register
    → Backend: seat claim with SELECT FOR UPDATE
    → Generates cryptographic QR token
    → Creates EventRegistration row
  ← { seat_no, qr_token }
  → Shows ticket modal with QR code rendered by qrcode.react
  → User can screenshot or scan from screen
```

**"Check-in" (Scanner input):**
```
Staff enters/scans QR token into input field
  → eventApi.scanTicket(eventId, { token }) → POST /events/{id}/check-in
    → Backend verifies token, updates checked_in = True
  ← success response with seat_no, user details
  → Verify log shows: Result ✓, Detail, Time
```

---

## 6. Module 2 — Attendance

### What it does
Tracks student attendance by subject and date. Teachers mark attendance for their assigned subjects. Students view their own attendance records, trends, and per-subject percentages. Uses a Boolean model (present / absent) rather than Present/Absent/Late.

### Database Model

**Table: `attendances`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK, auto |
| `subject_id` | Integer FK → subjects.id | NOT NULL |
| `student_id` | Integer FK → users.id | NOT NULL |
| `date` | Date | NOT NULL |
| `present` | Boolean | NOT NULL (True = present, False = absent) |
| `recorded_by` | Integer FK → users.id | NOT NULL (the teacher who marked) |
| `created_at` | DateTime | Auto |

**Unique Constraint:** `(subject_id, student_id, date)` — prevents duplicate attendance for the same student in the same subject on the same day.

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/academics/attendance` | List attendance records (filterable by subject, date) | Staff |
| `POST` | `/academics/attendance` | Mark attendance (batch: entire class roster for a date) | Teacher (assigned subject) |
| `GET` | `/academics/attendance/my-records` | Student's own attendance records | Student |
| `GET` | `/academics/attendance/timeseries` | Attendance trend data (for charts) | Student |

### Backend Flow

**File:** `backend/app/routers/academics.py` (attendance section)

**Mark Attendance Flow (Teacher):**
```
POST /academics/attendance
  Body: { subject_id, date, records: [{ student_id, present }, ...] }
  → auth check: require_role('teacher', 'faculty', 'admin')
  → verifies teacher is assigned to this subject (via subjects.teacher_id)
  → for each record in records:
    → UPSERT: INSERT INTO attendances (subject_id, student_id, date, present, recorded_by)
      ON DUPLICATE KEY UPDATE present = new_value, recorded_by = teacher_id
      → UNIQUE(subject_id, student_id, date) handles the upsert
  → db.commit()
  ← returns { saved: count }
```

**Student's Own Attendance Flow:**
```
GET /academics/attendance/my-records?subject_id=X
  → auth check: current_user (must be student)
  → queries Attendance WHERE student_id = current_user.id
  → optionally filters by subject_id
  → calculates: total, present_count, percentage
  ← returns list of records + summary stats
```

**Attendance Timeseries (for charts):**
```
GET /academics/attendance/timeseries?period=month
  → queries Attendance WHERE student_id = current_user.id
  → groups by date period (day/week/month)
  → returns [{ period_label, held, present, percentage }, ...]
```

### Frontend Pages

#### Teacher — `TeacherAcademics.jsx`
- **Route:** `/teacher/academics`
- **File:** `frontend/src/pages/TeacherAcademics.jsx`
- **Tab:** Attendance tab (vs Marks tab)
- **Workflow:**
  1. Select Subject (dropdown of assigned subjects)
  2. Select Date (date picker)
  3. Table loads with student roster for that subject (fetched via user students endpoint)
  4. Each row: Student #, Roll No, Name, Dept, Status toggle (Present ✓ / Absent ✗)
  5. "All present" / "All absent" quick buttons
  6. "Save register" button → `POST /academics/attendance`
- **API calls:** `attendanceApi.list()`, `attendanceApi.mark()`, `userApi.students()`

#### Student — `StudentAcademics.jsx`
- **Route:** `/academics`
- **File:** `frontend/src/pages/StudentAcademics.jsx`
- **Tab:** Attendance tab
- **Shows:**
  - Per-subject breakdown table: Subject, Held, Present, Attendance (ProgressBar showing %), Status color
  - Charts (react-chartjs-2):
    - Attendance trend line chart (over time)
    - Attendance by subject bar chart
- **API calls:** `attendanceApi.myAttendance()`, `attendanceApi.timeseries()`

#### Student — `StudentDashboard.jsx`
- **Route:** `/dashboard`
- **Shows urgency-driven attendance info:** "Can I miss tomorrow's class?" type data
- Overall attendance stat card with percentage

### Button Traces

**"Save register" (Teacher Attendance):**
```
Teacher selects subject → date → toggles present/absent for each student
  → Click "Save register"
    → collects: { subject_id, date, records: [{ student_id, present }, ...] }
    → attendanceApi.mark(data) → POST /academics/attendance
      → Backend: verifies teacher assignment
      → UPSERT each attendance record
      → UNIQUE constraint prevents duplicates
    ← { saved: N }
    → UI refreshes, shows success
```

**"All present" button:**
```
Click "All present"
  → sets every student's toggle to Present (True)
  → no API call yet — just local state change
  → teacher still needs to click "Save register" to persist
```

---

## 7. Module 3 — Classes, Subjects & Schedule

### What it does
Manages academic subjects, assigns teachers to subjects, and creates timetable schedules. The timetable has built-in clash detection at the database level.

### Database Models

**Table: `subjects`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `code` | String(20) | UNIQUE, NOT NULL |
| `name` | String(120) | NOT NULL |
| `semester` | Integer | NOT NULL |
| `department` | String(60) | NOT NULL |
| `credits` | Integer | Default 3 |
| `teacher_id` | Integer FK → users.id | Nullable (assigned teacher) |
| Relationships | | `teacher` → User, `schedules`, `attendances`, `results`, `assignments` |

**Table: `class_schedules`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `subject_id` | Integer FK → subjects.id | NOT NULL |
| `semester` | Integer | NOT NULL |
| `day` | Enum | `sunday` through `friday` |
| `slot` | String(30) | NOT NULL (e.g., "07:00-07:50") |
| `room` | String(30) | Nullable |

**Clash Prevention:** `UNIQUE(semester, day, slot)` — the database itself prevents two subjects from being scheduled at the same time in the same semester. No app-level check-then-act needed.

### API Endpoints

**Subjects:**

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/academics/subjects` | List subjects (filterable by semester, dept, teacher) | All authenticated |
| `POST` | `/academics/subjects` | Create subject | Faculty, Admin |
| `PUT` | `/academics/subjects/{id}` | Update subject (incl. assign teacher) | Faculty, Admin |
| `DELETE` | `/academics/subjects/{id}` | Delete subject | Faculty, Admin |

**Schedule:**

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/academics/schedule` | Get timetable (filterable by semester) | All authenticated |
| `POST` | `/academics/schedule` | Create timetable slot | Faculty, Admin |
| `DELETE` | `/academics/schedule/{id}` | Remove timetable slot | Faculty, Admin |

### Frontend Pages

#### Subjects — `Subjects.jsx`
- **Route:** `/subjects`
- **File:** `frontend/src/pages/Subjects.jsx`
- **Who:** Faculty, Admin
- **Table columns:** Code, Name, Semester, Department, Credits, Teacher
- **Form (Add/Edit Subject):** Name, Code, Semester, Credits, Department, Assigned Teacher (dropdown)
- **API calls:** `subjectApi.list()`, `subjectApi.create()`, `subjectApi.update()`, `subjectApi.delete()`, `userApi.teachers()`

#### Schedule — `Schedule.jsx`
- **Route:** `/schedule`
- **File:** `frontend/src/pages/Schedule.jsx`
- **Who:** Faculty, Admin (view), all roles (view their schedule)
- **Display:** Timetable grid — Days (Sunday–Friday) as rows, Time slots as columns
- **Each cell shows:** Subject code, name, room, teacher name
- **Add Timetable Slot:** Semester, Subject (dropdown), Day, Time slot
- **API calls:** `scheduleApi.list()`, `scheduleApi.create()`, `scheduleApi.delete()`

### Derived Enrolments

**Important design decision:** There is NO explicit enrolment/enrollment table. A student is considered "enrolled" in a subject if their `semester` and `department` (from `student_profiles`) match the subject's `semester` and `department`. This is computed dynamically in queries.

---

## 8. Module 4 — Admin

### What it does
Admin is the system-wide super-user. They have full control over all users, settings, and system-level analytics. They are the only role that can access the audit trail.

### Admin Dashboard

- **File:** `frontend/src/pages/AdminDashboard.jsx`
- **Route:** `/admin`
- **API call:** `analyticsApi.adminOverview()` → `GET /analytics/admin`

**Dashboard displays:**
- **Stat blocks:** Total users, Students, Teachers, Faculty
- **Charts (Chart.js):** User role distribution (pie chart), User demographics
- **"Download PDF report" button** → `reportApi.systemSummary()` → generates PDF

**Backend calculation (`GET /analytics/admin`):**
```
→ COUNT(*) FROM users GROUP BY role
→ COUNT(*) FROM complaints GROUP BY status
→ COUNT(*) FROM events
→ attendance aggregation
→ Returns admin overview JSON
```

### User Management

- **File:** `frontend/src/pages/Users.jsx`
- **Route:** `/users`
- **Who:** Admin and Faculty

**Features:**
- Table: Email, Name/Roll, Role, Department, Status (Active/Disabled), Joined, Actions
- **Create Account Modal:** Email, Role (dropdown), Full name, Password. If Student: Roll number, Semester, Department, Phone. If Staff: Department
- **Inline actions:** Enable/Disable user, Delete user, Change Role (inline select), Change Department
- **Pagination:** Next/Prev page controls

**API calls:**
- `userApi.list()` → `GET /users`
- `userApi.create()` → `POST /users`
- `userApi.update()` → `PUT /users/{id}`
- `userApi.remove()` → `DELETE /users/{id}`
- `userApi.roleCounts()` → `GET /users/role-counts`

### Audit Trail (Admin Only)

- **File:** `frontend/src/pages/AuditLogPanel.jsx`
- **Route:** `/audit`
- **API call:** `auditApi.list()` → `GET /admin/audit-logs`
- **Table columns:** Event (HTTP Action), User (Email / Role), Target (URL path), Time
- Read-only — records cannot be manually deleted
- **See [Module 16 — Audit Trail](#20-module-16--audit-trail) for details**

---

## 9. Module 5 — Faculty / HOD

### What it does
Faculty (equivalent to HOD / Head of Department) is the department-level administrator. They have all Teacher capabilities plus subject/schedule management, result publishing, user viewing, notice creation, and complaint management.

### Faculty Capabilities (beyond Teacher)

| Capability | Details |
|---|---|
| **Manage Subjects** | Create, edit, delete subjects. Assign teachers to subjects |
| **Manage Schedule** | Create/delete timetable slots with clash detection |
| **Publish Results** | Teachers enter marks as drafts → Faculty publishes them (makes visible to students) |
| **Create Notices** | Post targeted notices (by role, department) with pin option |
| **View Users** | List users, view details |
| **Reopen Complaints** | Can reopen resolved complaints |
| **Faculty Dashboard** | Department-scoped analytics |

### Faculty Dashboard

- **Route:** `/admin` (Faculty also uses the Admin Dashboard page, but the API returns department-scoped data)
- **API call:** `analyticsApi.facultyOverview()` → `GET /analytics/faculty`
- Returns department-specific metrics (students, attendance, results for their department)

### Result Publishing Workflow

This is a critical faculty-only feature:

```
1. Teacher enters marks (POST /academics/results) → saved as published=False (DRAFT)
2. Faculty reviews marks
3. Faculty clicks "Publish all" → resultApi.publishBatch(ids) → PUT /academics/results/publish-batch
   → Backend: UPDATE results SET published=True WHERE id IN (ids) AND published=False
   → Only now are results visible to students
4. Faculty can "Retract all" → resultApi.retractBatch(ids)
   → UPDATE results SET published=False
   → Results hidden from students again
```

**Important:** Editing a mark automatically sets `published=False` (retracts publication). Faculty must re-publish after any edit.

---

## 10. Module 6 — Teacher

### What it does
Teachers mark attendance for their assigned subjects, enter marks/results (as drafts), post assignments, scan event QR tickets, and update complaint statuses.

### Teacher Navigation (Sidebar links)
Teacher Academics, Assignments, Events, Complaints, Notices, Lost & Found, Profile

### Teacher Academics

- **File:** `frontend/src/pages/TeacherAcademics.jsx`
- **Route:** `/teacher/academics`
- **Has two tabs:** Attendance | Marks

#### Attendance Tab
(See [Module 2 — Attendance](#6-module-2--attendance) → Teacher section)

#### Marks Tab
- **Subject select** → loads student roster
- **Exam type select** (midterm, final, etc.)
- **Full marks input** (the maximum score)
- **For each student:** Number input for obtained marks
- **State column:** Shows "Draft" or "Published" for each mark
- **"Save marks" button** → `resultApi.create()` → POST /academics/results (saves as draft)
- **"Publish all" button** → visible only to Faculty (not Teacher)
- **"Retract all" button** → visible only to Faculty

### Assignments

- **File:** `frontend/src/pages/Assignments.jsx`
- **Route:** `/assignments`
- **Teacher view:** Post new assignments, edit, delete existing ones
- **Form:** Subject (dropdown), Title, Description, Due date, File attachment (file upload)
- **API calls:** `assignmentApi.create()` (multipart for file), `assignmentApi.update()`, `assignmentApi.delete()`

### Event QR Scanning
Teachers can scan event tickets at venue entry:
- Navigate to Events → select event → Manage registrations → Scanner input
- USB barcode scanner captures QR token into text field
- `POST /events/{id}/check-in` verifies and marks attendance

### Complaint Status Updates
Teachers can move complaints through the workflow:
- Update status: Pending → In Progress → Resolved
- `PUT /complaints/{id}/status` with new status and optional resolution note

---

## 11. Module 7 — Student

### What it does
Students view their attendance, results, schedule, upcoming events, assignments. They can file complaints, register for events, report lost/found items, and view notices.

### Student Navigation (Sidebar links)
Dashboard, Academics, Assignments, Events, Complaints, Notices, Lost & Found, Profile

### Student Dashboard

- **File:** `frontend/src/pages/StudentDashboard.jsx`
- **Route:** `/dashboard`
- **API call:** `analyticsApi.studentOverview()` → `GET /analytics/student`

**Dashboard displays (urgency-driven):**
- Overall attendance percentage (stat card)
- Per-subject attendance breakdown
- Recent results
- Upcoming events
- Charts: Attendance trend, Result trend
- Urgency info: "Can I miss tomorrow's class?" style data based on attendance thresholds

### Student Academics

- **File:** `frontend/src/pages/StudentAcademics.jsx`
- **Route:** `/academics`
- **Two tabs:** Attendance | Results

#### Attendance Tab
- Per-subject breakdown table: Subject | Held | Present | Attendance % (ProgressBar) | Status
- Charts: Attendance trend line chart, Attendance by subject bar chart
- **API calls:** `attendanceApi.myAttendance()`, `attendanceApi.timeseries()`

#### Results Tab
- Per-subject results: Subject | Exam | Full Marks | Obtained | Grade
- Only shows **published** results (published=True)
- Charts: Result trend by exam, Result by subject
- **"Download result PDF" button** → `reportApi.myResult()` → `GET /reports/my-result` → returns PDF blob
- **API calls:** `resultApi.myPerformance()`

### Assignments View
- **Route:** `/assignments`
- Student sees: Subject, Title & Description, Due date, Status, File (Open link)
- Read-only (cannot post assignments)

---

## 12. Module 8 — Complaints (QR Receipts)

### What it does
Students file complaints (infrastructure, academic, hostel issues). Each complaint generates a unique ticket ID and QR token for verification. Staff manage complaint workflow through status transitions.

### Database Model

**Table: `complaints`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `user_id` | Integer FK → users.id | NOT NULL (who filed it) |
| `ticket_id` | String(20) | UNIQUE, NOT NULL (generated reference number) |
| `subject` | String(200) | NOT NULL |
| `category` | String(60) | NOT NULL (infrastructure, academic, hostel, etc.) |
| `department` | String(60) | Nullable |
| `location` | String(120) | Nullable |
| `description` | Text | NOT NULL |
| `status` | Enum | `pending`, `in_progress`, `resolved`, `rejected` (default: `pending`) |
| `assigned_to` | Integer FK → users.id | Nullable (assigned staff member) |
| `resolution_note` | Text | Nullable |
| `qr_token` | String(100) | UNIQUE, Nullable (for QR-based verification) |
| `created_at`, `updated_at` | DateTime | Auto |

### Status State Machine

```
pending → in_progress → resolved
pending → rejected
resolved → pending (Faculty can reopen)
```

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/complaints` | List complaints (scoped by role) | All authenticated |
| `POST` | `/complaints` | File new complaint (returns ticket_id + QR) | Students |
| `PUT` | `/complaints/{id}/status` | Change status + add resolution note | Staff |
| `PUT` | `/complaints/{id}/assign` | Assign complaint to staff member | Faculty, Admin |

### Frontend Page

**File:** `frontend/src/pages/ComplaintsPanel.jsx`
**Route:** `/complaints`

**Student view:**
- File complaint form: Subject, Type/Category, Department, Location, Description
- On submit → receives ticket_id and QR token → shows QR receipt modal
- View own complaints: table with Ticket ID, Subject, Status, Date

**Staff view:**
- Table: Ticket ID, Subject, Type, Raised by, Status, Actions
- Update status modal: Status select (pending/in_progress/resolved/rejected), Resolution note
- Assign complaint: select staff member from dropdown

### Button Traces

**"Submit Complaint" (Student):**
```
Student fills: subject, category, department, location, description
  → Click Submit
    → complaintApi.createComplaint(data) → POST /complaints
      → Backend: generates unique ticket_id (e.g., "CSH-2026-00142")
      → generates qr_token via qr_service
      → INSERT INTO complaints
    ← { ticket_id, qr_token, ... }
    → Shows QR receipt modal with qrcode.react rendering
    → Student can save/screenshot the QR receipt
```

**"Update Status" (Staff):**
```
Staff selects complaint → clicks "Update Status"
  → Modal opens: Status dropdown + Resolution note textarea
  → Click Save
    → complaintApi.updateComplaintStatus(id, { status, resolution_note })
      → PUT /complaints/{id}/status
      → Backend: validates state machine transition
      → UPDATE complaints SET status=?, resolution_note=? WHERE id=?
    ← updated complaint
    → table refreshes, status badge updates
```

### Verification Page

- **File:** `frontend/src/pages/Verify.jsx`
- **Route:** `/verify`
- **Purpose:** Staff can verify complaint QR tokens
- Input field for QR token → verifies against database

---

## 13. Module 9 — Lost & Found (Match Suggestions)

### What it does
Users report lost or found items with photos. The system uses a matching algorithm to suggest potential matches between lost items and found items based on category, timing, and text overlap.

### Database Model

**Table: `lost_found_items`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `user_id` | Integer FK → users.id | NOT NULL |
| `type` | Enum | `lost`, `found` |
| `category` | String(60) | NOT NULL (electronics, documents, clothing, etc.) |
| `item_name` | String(200) | NOT NULL |
| `description` | Text | Nullable |
| `location` | String(120) | Nullable |
| `date_occurred` | Date | Nullable |
| `image_url` | String(500) | Nullable (uploaded photo) |
| `status` | Enum | `open`, `claimed`, `closed` (default: `open`) |
| `created_at` | DateTime | Auto |

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/lost-found` | List items (filterable by type, category) | All authenticated |
| `POST` | `/lost-found` | Report item (multipart with image) | All authenticated |
| `PUT` | `/lost-found/{id}` | Update item status | Owner or staff |
| `DELETE` | `/lost-found/{id}` | Delete item | Owner or admin |
| `GET` | `/lost-found/{id}/matches` | Get match suggestions | All authenticated |

### Matching Algorithm

**File:** `backend/app/core/matching.py`

The algorithm finds potential matches between lost and found items:

```
Input: a lost/found item
→ queries opposite type items (if lost → search found, if found → search lost)
→ for each candidate:
    → category_score: exact match = 1.0, else 0.0
    → timing_score: based on date proximity (closer dates = higher score)
    → text_score: tokenized word overlap between item names + descriptions
    → total_score = weighted sum of (category, timing, text) scores
→ sort by total_score descending
→ return top N matches with scores
```

### Frontend Page

**File:** `frontend/src/pages/LostFoundPanel.jsx`
**Route:** `/lost-found`

**Features:**
- **Item Grid:** Tiles color-coded: amber for lost, teal for found
- **Report Item Form:** Type (lost/found), Category, Item name, Description, Location, Date, Photograph (file upload)
- **"Find matches" button** on each item → opens matches modal with scored suggestions
- **Matches Modal:** Shows potential matches with relevance scores

### Button Trace

**"Find matches" button:**
```
Click "Find matches" on a lost item
  → lostFoundApi.getMatches(itemId) → GET /lost-found/{id}/matches
    → Backend: matching.py runs scoring algorithm
    → Queries all 'found' items with status='open'
    → Calculates category/timing/text scores
    → Returns top matches sorted by score
  ← [{ item, score }, ...]
  → Matches modal opens showing suggestions
```

---

## 14. Module 10 — Notices

### What it does
Faculty and Admin post notices targeted by role and/or department. Notices can be pinned. Visibility is automatically scoped by SQL queries based on the reader's role/department.

### Database Model

**Table: `notices`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `title` | String(200) | NOT NULL |
| `body` | Text | NOT NULL |
| `target_role` | String(20) | Nullable (null = all roles) |
| `target_dept` | String(60) | Nullable (null = all departments) |
| `pinned` | Boolean | Default False |
| `author_id` | Integer FK → users.id | NOT NULL |
| `created_at` | DateTime | Auto |

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/notices` | List notices (auto-filtered by reader's role/dept) | All authenticated |
| `POST` | `/notices` | Create notice | Faculty, Admin |
| `PUT` | `/notices/{id}` | Update notice | Author or Admin |
| `DELETE` | `/notices/{id}` | Delete notice | Author or Admin |

### Targeting Logic

When a student with `role=student, department=CS` fetches notices:
```sql
SELECT * FROM notices
WHERE (target_role IS NULL OR target_role = 'student')
  AND (target_dept IS NULL OR target_dept = 'CS')
ORDER BY pinned DESC, created_at DESC
```

### Frontend Page

**File:** `frontend/src/pages/NoticesPanel.jsx`
**Route:** `/notices`

**Features:**
- **Notice feed:** Flat blocks with audience tags and pinned highlights
- **Publish Notice Form (Faculty/Admin):** Title, Body, Target role (dropdown: all/student/teacher/faculty), Target department (dropdown), Pin checkbox
- **Pinned notices** appear at top with visual emphasis

---

## 15. Module 11 — Assignments

### What it does
Teachers post assignments with file attachments for their subjects. Students view assignments for their enrolled subjects.

### Database Model

**Table: `assignments`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `subject_id` | Integer FK → subjects.id | NOT NULL |
| `title` | String(200) | NOT NULL |
| `description` | Text | Nullable |
| `due_date` | Date | Nullable |
| `file_url` | String(500) | Nullable (uploaded file path) |
| `posted_by` | Integer FK → users.id | NOT NULL |
| `created_at` | DateTime | Auto |

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/academics/assignments` | List assignments | All authenticated |
| `POST` | `/academics/assignments` | Post assignment (multipart with file) | Teacher, Faculty |
| `PUT` | `/academics/assignments/{id}` | Update assignment | Author |
| `DELETE` | `/academics/assignments/{id}` | Delete assignment | Author, Admin |

### Frontend Page

**File:** `frontend/src/pages/Assignments.jsx`
**Route:** `/assignments`

**Teacher view:**
- "Post assignment" button → form: Subject, Title, Description, Due date, File attachment
- Existing assignments table with Edit/Delete actions

**Student view:**
- Assignment feed: Subject, Title & Description, Due date, Status, File (Open link)
- Read-only

---

## 16. Module 12 — Results / Marks

### What it does
Teachers enter exam marks as drafts. Faculty (HODs) publish/retract results. Students see only published results. Supports multiple exam types (midterm, final, etc.).

### Database Model

**Table: `results`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `subject_id` | Integer FK → subjects.id | NOT NULL |
| `student_id` | Integer FK → users.id | NOT NULL |
| `exam_type` | String(40) | NOT NULL (midterm, final, etc.) |
| `full_marks` | Float | NOT NULL |
| `obtained` | Float | NOT NULL |
| `published` | Boolean | Default False (draft by default) |
| `recorded_by` | Integer FK → users.id | NOT NULL (teacher) |
| `created_at`, `updated_at` | DateTime | Auto |

**Unique Constraint:** `(subject_id, student_id, exam_type)` — one result per student per subject per exam type.

### Draft/Publish Workflow

```
Teacher enters marks → saved as published=False (DRAFT)
  → Only teacher and faculty can see drafts
  → Students CANNOT see unpublished results

Faculty clicks "Publish all"
  → PUT /academics/results/publish-batch
  → UPDATE results SET published=True WHERE id IN (...)
  → NOW students can see their results

Faculty clicks "Retract all"
  → PUT /academics/results/retract-batch
  → UPDATE results SET published=False
  → Results hidden from students again

Teacher edits a mark → automatically sets published=False
  → Faculty must re-publish
```

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/academics/results` | List results (filterable) | Staff |
| `POST` | `/academics/results` | Enter marks (as draft) | Teacher |
| `PUT` | `/academics/results/publish-batch` | Publish results | Faculty, Admin |
| `PUT` | `/academics/results/retract-batch` | Retract results | Faculty, Admin |
| `GET` | `/academics/results/my-performance` | Student's published results | Student |

---

## 17. Module 13 — Authentication & Authorization

### Login Flow

```
User opens app → /login
  → Login.jsx renders form (email, password)
  → user submits
    → authApi.login(email, password) → POST /auth/login
      → Backend:
        → checks login_attempts for rate limiting:
          - per account: 5 failures / 15 min
          - per IP: 20 failures / 15 min
          → if locked → 429 "Too many attempts"
        → queries User WHERE email = ?
        → passlib bcrypt verify(password, user.password_hash)
        → if invalid → logs LoginAttempt(success=False), increments failed_attempts
        → if valid:
          → creates JWT access_token (60 min, includes user_id + role + token_version)
          → creates JWT refresh_token (7 days)
        ← { access_token, refresh_token, user: {...} }
      → AuthContext dispatch LOGIN_SUCCESS
      → stores token in localStorage
      → redirects based on role:
        student → /dashboard
        teacher → /teacher/academics
        faculty → /admin
        admin → /admin
```

### Token Revocation Mechanism

**How it works:** Each user has a `token_version` integer in the database. Every JWT includes a `tv` (token_version) claim.

```
When validating a token:
  → decode JWT → extract user_id and tv
  → query User WHERE id = user_id
  → if user.token_version != jwt.tv → 401 "Token revoked"
```

**When revocation happens:**
- Password change → increments `token_version` → all existing tokens invalidated
- "Logout everywhere" → increments `token_version` → all tokens invalidated
- Admin disables user → `is_active = False` → auth check fails

### Password Reset Flow

```
User clicks "Forgot Password" → /forgot-password
  → enters email → POST /auth/forgot-password
    → Backend:
      → generates random token
      → stores SHA-256 hash in password_resets table (with expiry)
      → sends email with reset link via smtplib (fire-and-forget)
    ← { message: "Reset link sent" }

User clicks email link → /reset-password?token=xxx
  → enters new password → POST /auth/reset-password
    → Backend:
      → SHA-256(token) → looks up in password_resets
      → checks not expired, not used
      → updates user.password_hash
      → marks reset token as used
      → increments token_version (invalidates all sessions)
    ← success
```

### JWT Token Details

| Setting | Value | Source |
|---|---|---|
| Algorithm | HS256 | `backend/app/core/config.py` → ALGORITHM |
| Access Token Expiry | 60 minutes | ACCESS_TOKEN_MINUTES |
| Refresh Token Expiry | 7 days | REFRESH_TOKEN_DAYS |
| Secret Key | from .env | SECRET_KEY |
| Revocation | token_version field | User model |
| Rate limiting | DB-backed | LoginAttempt model |

### Registration

- `POST /auth/register` — creates new user account
- Students must provide: email, password, full_name, roll_no, department, semester, phone
- Registration creates both `User` + `StudentProfile` records
- Staff accounts are created by Admin via `POST /users`

---

## 18. Module 14 — Analytics / Dashboard

### What it does
Each role has a customized dashboard/analytics view with aggregated statistics and charts.

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/analytics/admin` | System-wide stats | Admin |
| `GET` | `/analytics/faculty` | Department-scoped stats | Faculty |
| `GET` | `/analytics/teacher` | Teacher-specific stats | Teacher |
| `GET` | `/analytics/student` | Student-specific stats | Student |

### Backend (in `backend/app/routers/analytics.py`)

Uses pure SQL aggregation (`func.sum`, `func.avg`, `func.count`) to compute:
- User counts by role
- Complaint counts by status
- Attendance percentages (overall and by subject)
- Event registration counts
- Result averages

### Frontend Dashboards

| Role | Page | Route | Key Content |
|---|---|---|---|
| Student | `StudentDashboard.jsx` | `/dashboard` | Attendance %, result trends, upcoming events, urgency info |
| Admin | `AdminDashboard.jsx` | `/admin` | Total users by role, system metrics, chart.js visualizations, PDF download |
| Faculty | Uses AdminDashboard | `/admin` | Department-scoped version of admin stats |
| Teacher | Uses own data | `/teacher/academics` | Assigned subjects, pending attendance |

---

## 19. Module 15 — Reports (PDF Generation)

### What it does
Generates downloadable PDF reports streamed directly to the client (no disk I/O).

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/reports/system-summary` | System summary PDF | Admin |
| `GET` | `/reports/attendance` | Attendance report | Admin, Faculty |
| `GET` | `/reports/complaints` | Complaint report | Admin, Faculty |
| `GET` | `/reports/my-result` | Student result PDF | Student |

### PDF Generation

**File:** `backend/app/core/pdf_service.py`

Uses **ReportLab** to build PDFs:
```
build_result_pdf(student, results)
  → creates PDF canvas in BytesIO buffer (no disk write)
  → adds headers, tables, formatting
  → streams buffer directly as HTTP response
  → Content-Type: application/pdf
```

### Frontend
- Admin Dashboard: "Download PDF report" button
- Student Academics (Results tab): "Download result PDF" button
- Both trigger: API call → receive blob → browser download dialog

---

## 20. Module 16 — Audit Trail

### What it does
Immutable record of all state-changing actions. Two layers:

1. **Automatic middleware:** Logs ALL POST/PUT/PATCH/DELETE requests transparently
2. **Explicit domain events:** Specific routers call `write_audit_log()` for domain-specific details

### Database Model

**Table: `audit_logs`**

| Field | Type | Constraints |
|---|---|---|
| `id` | Integer | PK |
| `user_id` | Integer FK → users.id | Nullable |
| `action` | String(10) | NOT NULL (HTTP method: POST, PUT, DELETE) |
| `path` | String(300) | NOT NULL (API path) |
| `status_code` | Integer | Nullable |
| `detail` | Text | Nullable (domain-specific: "Pending → Resolved") |
| `ip` | String(45) | Nullable (client IP) |
| `created_at` | DateTime | Auto |

### How It Works

**Automatic (middleware in `main.py`):**
```python
@app.middleware("http")
async def audit_middleware(request, call_next):
    response = await call_next(request)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # Log: user_id, method, path, status_code, IP
        create_audit_log(...)
    return response
```

**Explicit (in routers via `dependencies.py`):**
```python
write_audit_log(db, user, "PUT", "/complaints/42/status", 200, "Pending → Resolved")
```

### Frontend

- **File:** `frontend/src/pages/AuditLogPanel.jsx`
- **Route:** `/audit`
- **Admin only**
- **Table:** Event (Action), User (Email / Role), Target (path), Time
- **Read-only** — cannot delete audit records (only aged out by retention script)
- Paginated with filters

---

## 21. Module 17 — Profile Management

### What it does
All authenticated users can view and edit their profile. Students have additional profile fields.

### API Endpoints

| Method | Endpoint | Purpose | Who Can Use |
|---|---|---|---|
| `GET` | `/users/me` | Get own profile | All authenticated |
| `PUT` | `/users/me` | Update profile | All authenticated |
| `PUT` | `/auth/change-password` | Change password | All authenticated |
| `POST` | `/auth/logout-everywhere` | Invalidate all sessions | All authenticated |

### Frontend Page

**File:** `frontend/src/pages/Profile.jsx`
**Route:** `/profile`

**Student profile fields:** Full name, Semester, Department, Phone
**Change password form:** Current password, New password, Confirm new password
**"Sign out of every device" button** → increments token_version → all JWT tokens revoked

---

## 22. Module 18 — File Uploads

### What it does
Handles multipart file uploads for event banners, assignment files, lost & found images, and potentially profile images.

### Backend

**Router:** `backend/app/routers/uploads.py`
**Storage:** Local filesystem (`UPLOAD_DIR` from config, served via `/media/` static mount)

**Upload flow:**
```
Multipart form data received
  → validates file type (allowed extensions)
  → validates file size
  → generates unique filename (UUID or hash)
  → saves to UPLOAD_DIR/{filename}
  → stores relative path in database (e.g., image_url, file_url, banner_url)
  ← returns { url: "/media/filename.ext" }
```

**Where uploads are used:**
- `POST /events` — event banner image
- `POST /academics/assignments` — assignment file attachment
- `POST /lost-found` — item photograph

---

## 23. Database Schema & All Models

### Entity Relationship Overview

```
┌──────────────┐     ┌──────────────────┐
│    users      │←────│ student_profiles  │ (1:1)
│──────────────│     │──────────────────│
│ id (PK)      │     │ user_id (FK,UQ)  │
│ email (UQ)   │     │ roll_no (UQ)     │
│ password_hash│     │ full_name        │
│ role (enum)  │     │ department       │
│ is_active    │     │ semester         │
│ token_version│     │ phone            │
│ failed_attemp│     └──────────────────┘
│ locked_until │
│ created_at   │
└──────────────┘
       │
       ├──→ subjects.teacher_id (teaches)
       ├──→ attendances.student_id (is student)
       ├──→ attendances.recorded_by (marks)
       ├──→ results.student_id (has results)
       ├──→ results.recorded_by (entered by)
       ├──→ assignments.posted_by
       ├──→ complaints.user_id (filed by)
       ├──→ complaints.assigned_to
       ├──→ events.organizer_id
       ├──→ event_registrations.user_id
       ├──→ notices.author_id
       ├──→ lost_found_items.user_id
       ├──→ audit_logs.user_id
       └──→ password_resets.user_id

┌──────────────┐     ┌──────────────────┐
│   subjects    │←────│ class_schedules   │
│──────────────│     │──────────────────│
│ id (PK)      │     │ subject_id (FK)  │
│ code (UQ)    │     │ semester         │
│ name         │     │ day (enum)       │
│ semester     │     │ slot             │
│ department   │     │ room             │
│ credits      │     │ UQ(sem,day,slot) │
│ teacher_id   │     └──────────────────┘
└──────────────┘
       │
       ├──→ attendances.subject_id
       ├──→ results.subject_id
       └──→ assignments.subject_id

┌──────────────┐     ┌──────────────────┐
│    events     │←────│event_registrations│
│──────────────│     │──────────────────│
│ id (PK)      │     │ event_id (FK)    │
│ title        │     │ user_id (FK)     │
│ date, time   │     │ seat_no          │
│ venue        │     │ qr_token (UQ)    │
│ max_attendees│     │ checked_in       │
│ banner_url   │     │ UQ(event,seat)   │
│ organizer_id │     │ UQ(event,user)   │
│ cancelled    │     └──────────────────┘
└──────────────┘

┌──────────────┐     ┌──────────────────┐
│  complaints   │     │lost_found_items  │
│──────────────│     │──────────────────│
│ id (PK)      │     │ id (PK)          │
│ ticket_id(UQ)│     │ user_id (FK)     │
│ user_id (FK) │     │ type (lost/found)│
│ subject      │     │ category         │
│ category     │     │ item_name        │
│ status (enum)│     │ description      │
│ assigned_to  │     │ location         │
│ qr_token (UQ)│     │ image_url        │
│ resolution   │     │ status           │
└──────────────┘     └──────────────────┘

┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│   notices     │     │   audit_logs     │     │login_attempts│
│──────────────│     │──────────────────│     │──────────────│
│ id (PK)      │     │ id (PK)          │     │ id (PK)      │
│ title        │     │ user_id (FK)     │     │ identifier   │
│ body         │     │ action           │     │ success      │
│ target_role  │     │ path             │     │ ip           │
│ target_dept  │     │ status_code      │     │ created_at   │
│ pinned       │     │ detail           │     └──────────────┘
│ author_id    │     │ ip               │
└──────────────┘     │ created_at       │     ┌──────────────┐
                     └──────────────────┘     │password_resets│
                                              │──────────────│
                                              │ user_id (FK) │
                                              │ token_hash   │
                                              │ expires_at   │
                                              │ used         │
                                              └──────────────┘
```

### Key Database Constraints

| Constraint | Table | Purpose |
|---|---|---|
| `UNIQUE(subject_id, student_id, date)` | attendances | One attendance record per student per subject per day |
| `UNIQUE(subject_id, student_id, exam_type)` | results | One result per student per subject per exam |
| `UNIQUE(semester, day, slot)` | class_schedules | Prevents timetable clashes |
| `UNIQUE(event_id, seat_no)` | event_registrations | Prevents seat overselling |
| `UNIQUE(event_id, user_id)` | event_registrations | One registration per user per event |

---

## 24. Complete API Endpoint Reference

### Auth (`/auth`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/login` | Login, returns JWT tokens | No |
| POST | `/register` | Register student account | No |
| POST | `/refresh` | Refresh access token | Yes |
| POST | `/forgot-password` | Request password reset email | No |
| POST | `/reset-password` | Reset password with token | No |
| POST | `/logout-everywhere` | Revoke all tokens | Yes |
| PUT | `/change-password` | Change password | Yes |

### Users (`/users`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List users (paginated) | Faculty, Admin |
| GET | `/me` | Get current user profile | Yes |
| PUT | `/me` | Update own profile | Yes |
| GET | `/{id}` | Get user by ID | Faculty, Admin |
| POST | `/` | Create user (staff) | Admin |
| PUT | `/{id}` | Update user (role, status) | Admin |
| DELETE | `/{id}` | Delete/deactivate user | Admin |
| GET | `/role-counts` | Count by role | Admin |
| GET | `/students` | List students (for attendance/marks) | Staff |
| GET | `/teachers` | List teachers (for subject assignment) | Faculty, Admin |

### Academics — Subjects (`/academics/subjects`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List subjects | Yes |
| POST | `/` | Create subject | Faculty, Admin |
| PUT | `/{id}` | Update subject | Faculty, Admin |
| DELETE | `/{id}` | Delete subject | Faculty, Admin |

### Academics — Schedule (`/academics/schedule`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | Get timetable | Yes |
| POST | `/` | Add timetable slot | Faculty, Admin |
| DELETE | `/{id}` | Remove timetable slot | Faculty, Admin |

### Academics — Attendance (`/academics/attendance`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List attendance records | Staff |
| POST | `/` | Mark attendance (batch) | Teacher+ |
| GET | `/my-records` | Student's own records | Student |
| GET | `/timeseries` | Trend data (charts) | Student |

### Academics — Results (`/academics/results`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List results | Staff |
| POST | `/` | Enter marks (draft) | Teacher |
| PUT | `/publish-batch` | Publish results | Faculty, Admin |
| PUT | `/retract-batch` | Retract results | Faculty, Admin |
| GET | `/my-performance` | Student's published results | Student |

### Academics — Assignments (`/academics/assignments`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List assignments | Yes |
| POST | `/` | Post assignment (multipart) | Teacher+ |
| PUT | `/{id}` | Update assignment | Author |
| DELETE | `/{id}` | Delete assignment | Author, Admin |

### Events (`/events`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List events | Yes |
| POST | `/` | Create event (multipart) | Staff |
| PUT | `/{id}` | Update event | Creator, Admin |
| DELETE | `/{id}` | Cancel event | Creator, Admin |
| POST | `/{id}/register` | Register (claim seat + QR) | Yes |
| DELETE | `/{id}/register` | Cancel registration | Registered user |
| GET | `/my-registrations` | User's registrations | Yes |
| GET | `/{id}/registrations` | Event registrations list | Staff |
| POST | `/{id}/check-in` | QR scan check-in | Staff |

### Complaints (`/complaints`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List complaints (role-scoped) | Yes |
| POST | `/` | File complaint | Student |
| PUT | `/{id}/status` | Update status | Staff |
| PUT | `/{id}/assign` | Assign to staff | Faculty, Admin |

### Notices (`/notices`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List notices (auto-filtered) | Yes |
| POST | `/` | Create notice | Faculty, Admin |
| PUT | `/{id}` | Update notice | Author, Admin |
| DELETE | `/{id}` | Delete notice | Author, Admin |

### Lost & Found (`/lost-found`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | List items | Yes |
| POST | `/` | Report item (multipart) | Yes |
| PUT | `/{id}` | Update item | Owner, Staff |
| DELETE | `/{id}` | Delete item | Owner, Admin |
| GET | `/{id}/matches` | Get match suggestions | Yes |

### Analytics (`/analytics`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/admin` | Admin overview | Admin |
| GET | `/faculty` | Faculty overview | Faculty |
| GET | `/teacher` | Teacher overview | Teacher |
| GET | `/student` | Student overview | Student |

### Reports (`/reports`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/system-summary` | System PDF report | Admin |
| GET | `/attendance` | Attendance report | Admin, Faculty |
| GET | `/complaints` | Complaint report | Admin, Faculty |
| GET | `/my-result` | Student result PDF | Student |

### Audit (`/admin`)
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/audit-logs` | Paginated audit log | Admin |

### Health
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/health` | Health check | No |

---

## 25. Frontend Architecture

### File Structure

```
frontend/src/
├── App.jsx                 # Root: routing, layouts (Public + App)
├── main.jsx                # Entry point
├── api/
│   └── endpoints.js        # ALL API functions (single file, axios)
├── components/
│   ├── Common.jsx          # Reusable: Modal, Card, PageHead, Field, Stat,
│   │                       #   Alert, ProgressBar, Badge, Table, Pagination,
│   │                       #   ConfirmModal, Tabs, EmptyState, LoadingSpinner
│   ├── Nav.jsx             # Sidebar navigation (role-conditional links)
│   └── TopBar.jsx          # Header: user name, role badge, logout
├── context/
│   └── AuthContext.jsx     # Auth state: user, token, login(), logout()
├── pages/
│   ├── Login.jsx           # /login
│   ├── Register.jsx        # /register
│   ├── ForgotPassword.jsx  # /forgot-password
│   ├── ResetPassword.jsx   # /reset-password
│   ├── Dashboard.jsx       # (unused/redirect)
│   ├── StudentDashboard.jsx # /dashboard (student)
│   ├── AdminDashboard.jsx  # /admin (admin/faculty)
│   ├── StudentAcademics.jsx # /academics (student)
│   ├── TeacherAcademics.jsx # /teacher/academics
│   ├── Subjects.jsx        # /subjects (faculty/admin)
│   ├── Schedule.jsx        # /schedule (all, managed by faculty/admin)
│   ├── Assignments.jsx     # /assignments
│   ├── EventsPanel.jsx     # /events
│   ├── ComplaintsPanel.jsx  # /complaints
│   ├── NoticesPanel.jsx    # /notices
│   ├── LostFoundPanel.jsx  # /lost-found
│   ├── Users.jsx           # /users (admin/faculty)
│   ├── AuditLogPanel.jsx   # /audit (admin only)
│   ├── Profile.jsx         # /profile
│   ├── Verify.jsx          # /verify (QR verification)
│   └── NotFound.jsx        # 404
├── styles/                 # CSS files (flat UI, crimson theme)
└── test/                   # Tests
```

### Routing Table

| Route | Component | Accessible By |
|---|---|---|
| `/login` | Login | Public |
| `/register` | Register | Public |
| `/forgot-password` | ForgotPassword | Public |
| `/reset-password` | ResetPassword | Public |
| `/dashboard` | StudentDashboard | Student |
| `/admin` | AdminDashboard | Admin, Faculty |
| `/academics` | StudentAcademics | Student |
| `/teacher/academics` | TeacherAcademics | Teacher |
| `/subjects` | Subjects | Faculty, Admin |
| `/schedule` | Schedule | All authenticated |
| `/assignments` | Assignments | Teacher, Student |
| `/events` | EventsPanel | All authenticated |
| `/complaints` | ComplaintsPanel | All authenticated |
| `/notices` | NoticesPanel | All authenticated |
| `/lost-found` | LostFoundPanel | All authenticated |
| `/users` | Users | Admin, Faculty |
| `/audit` | AuditLogPanel | Admin |
| `/profile` | Profile | All authenticated |
| `/verify` | Verify | Staff, Admin |
| `*` | NotFound | Public |

### Role-Based Navigation (Sidebar)

| Role | Sidebar Links |
|---|---|
| **Student** | Dashboard, Academics, Assignments, Events, Complaints, Notices, Lost & Found, Profile |
| **Teacher** | Teacher Academics, Assignments, Events, Complaints, Notices, Lost & Found, Profile |
| **Faculty** | Admin Dashboard, Subjects, Schedule, Teacher Academics, Assignments, Events, Complaints, Notices, Lost & Found, Users, Profile |
| **Admin** | Admin Dashboard, Subjects, Schedule, Events, Complaints, Notices, Lost & Found, Users, Audit, Profile |

### Shared Components (from `Common.jsx`)

| Component | Purpose |
|---|---|
| `Modal` | Generic modal dialog |
| `Card` | Content card container |
| `PageHead` | Page title + action buttons |
| `Field` | Form input with label |
| `Stat` | Dashboard statistic block |
| `Alert` | Notification/feedback message |
| `ProgressBar` | Visual progress (e.g., attendance %) |
| `Badge` | Status/role badge |
| `Table` | Data table with headers |
| `Pagination` | Page navigation |
| `ConfirmModal` | "Are you sure?" confirmation |
| `Tabs` | Tab navigation |
| `EmptyState` | "No data" placeholder |
| `LoadingSpinner` | Loading indicator |

---

## 26. Backend Architecture

### File Structure

```
backend/app/
├── __init__.py
├── main.py                # FastAPI app, middleware, routers, startup/seed
├── database.py            # SQLAlchemy engine (MySQL), sessions, init_db
├── models.py              # ALL models (14 models)
├── dependencies.py        # Auth deps, role checks, audit helper, get_db
├── core/
│   ├── config.py          # Pydantic BaseSettings (.env loading)
│   ├── security.py        # JWT create/decode, password hash/verify
│   ├── clock.py           # Centralized naive local time (now())
│   ├── mail.py            # SMTP email sender (fire-and-forget)
│   ├── qr_service.py      # Cryptographic QR token generate/verify
│   ├── matching.py        # Lost & Found match scoring algorithm
│   └── pdf_service.py     # ReportLab PDF generation (in-memory stream)
├── routers/
│   ├── auth.py            # /auth/* (login, register, password reset)
│   ├── users.py           # /users/* (CRUD, role management)
│   ├── academics.py       # /academics/* (subjects, schedule, attendance,
│   │                      #   results, assignments — ALL in one file)
│   ├── events.py          # /events/* (CRUD, registration, QR check-in)
│   ├── complaints.py      # /complaints/* (filing, status workflow)
│   ├── notices.py         # /notices/* (targeted notice board)
│   ├── lost_found.py      # /lost-found/* (report, match suggestions)
│   ├── analytics.py       # /analytics/* (role-specific dashboards)
│   ├── reports.py         # /reports/* (PDF generation endpoints)
│   ├── audit.py           # /admin/audit-logs (read-only log viewer)
│   └── uploads.py         # /uploads/* (file upload handling)
└── (no services/ directory — business logic is inline in routers)
```

**Important:** This project does NOT have a separate `services/` directory. All business logic lives directly in the router handlers. This is a design choice (simpler for a smaller project, but less testable).

### Startup Flow

```
uvicorn app.main:app --reload --port 8000
  → FastAPI app created
  → CORS middleware added (origins from .env)
  → Audit middleware added (logs all POST/PUT/PATCH/DELETE)
  → 11 routers registered (auth, users, academics, events, complaints, 
     notices, lost_found, analytics, reports, audit, uploads)
  → Static files mounted at /media/ for uploads
  → Startup event:
    → init_db(): creates all tables in MySQL
    → if SEED_DATA=true: seeds ~254k rows of demo data
  → Server ready: http://localhost:8000
  → Swagger docs: http://localhost:8000/docs
  → ReDoc: http://localhost:8000/redoc
```

### Core Services

| File | Purpose |
|---|---|
| `config.py` | Loads all settings from `.env`. Fail-fast in production if default SECRET_KEY or wildcard CORS |
| `security.py` | bcrypt password hashing (12 rounds), JWT token creation/verification |
| `clock.py` | `now()` → naive local datetime. Used everywhere instead of `utcnow()` to match MySQL server time |
| `mail.py` | `send_email(to, subject, body)` via smtplib. Fire-and-forget (logs errors, no retry) |
| `qr_service.py` | `generate_token(payload)` / `verify_token(token)` — cryptographic tokens for events & complaints |
| `matching.py` | Lost & Found matching: category score + timing proximity + text overlap → weighted total |
| `pdf_service.py` | `build_result_pdf()` — ReportLab PDF generated in-memory BytesIO, streamed to client |

---

## 27. State Management

### Frontend State

| Type | Technology | What Stores |
|---|---|---|
| **Global Auth** | React Context + `useReducer` | user object, JWT token, loading state |
| **Component Local** | `useState` | Form data, modal visibility, filters, active tab, selected items |
| **Data Fetching** | `useEffect` + `useState` | API response data, loading boolean, error state |
| **Persistent** | `localStorage` | JWT token (persists across browser sessions) |

### Auth Context (`frontend/src/context/AuthContext.jsx`)

```
State: { user, token, loading }

Actions:
  LOGIN_SUCCESS → sets user + token, stores token in localStorage
  LOGOUT → clears user + token, removes from localStorage
  SET_USER → updates user data
  SET_LOADING → toggle loading state

On mount:
  → checks localStorage for existing token
  → if found: GET /users/me to validate
    → if valid: dispatch LOGIN_SUCCESS
    → if 401: clear localStorage, dispatch LOGOUT

Provides: user, token, loading, login(), logout(), isAuthenticated
```

### Typical Page Data Pattern

```javascript
// Every data page follows this pattern:
const [data, setData] = useState([]);
const [loading, setLoading] = useState(true);

useEffect(() => { load(); }, [filters]);

async function load() {
  setLoading(true);
  try {
    const res = await api.list(filters);
    setData(res.data);
  } catch (err) {
    // show error
  } finally {
    setLoading(false);
  }
}
```

No Redux, Zustand, React Query, or SWR. State is purely component-local with `useState`/`useEffect`. Data re-fetches happen by calling `load()` after mutations.

---

## 28. Error Handling

### Frontend

```
API Call → Axios
  → Success: update local state, possibly show success alert
  → Error:
    → 401: Axios interceptor → clears token → redirects to /login
    → 403: "Access denied" alert
    → 404: "Not found" alert
    → 409: "Conflict" (e.g., event full, already registered)
    → 422: Validation error details
    → 429: "Too many attempts" (rate limited)
    → 500: "Server error" alert
    → Network error: "Connection failed" alert
```

### Backend

```
FastAPI router handler:
  → Pydantic validation fails → 422 with field errors (automatic)
  → current_user() fails → 401 HTTPException
  → require_role() fails → 403 HTTPException
  → Record not found → 404 HTTPException
  → Duplicate entry → 409 HTTPException
  → Rate limited → 429 HTTPException
  → Unhandled exception → 500 Internal Server Error
```

---

## 29. Configuration & Environment

### Backend (`backend/.env`)

| Setting | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | MySQL connection string | `mysql+pymysql://user:pass@host/db` |
| `SECRET_KEY` | JWT signing secret | Must change from default in production |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_MINUTES` | Access token TTL | `60` |
| `REFRESH_TOKEN_DAYS` | Refresh token TTL | `7` |
| `CORS_ORIGINS` | Allowed frontend origins | Must not be wildcard in production |
| `UPLOAD_DIR` | File upload directory | `./uploads` |
| `MAIL_SERVER` | SMTP server | |
| `MAIL_PORT` | SMTP port | |
| `MAIL_USERNAME` | SMTP user | |
| `MAIL_PASSWORD` | SMTP password | |
| `MAIL_FROM` | Sender email | |
| `SEED_DATA` | Seed demo data on startup | `false` |
| `DEBUG` | Debug mode | `true` |

**Production safety:** The app refuses to boot in production (`DEBUG=False`) if `SECRET_KEY` is the default placeholder or `CORS_ORIGINS` is wildcard `*`.

### Frontend

Uses `VITE_API_URL` environment variable for the backend API base URL.

---

## 30. Key Design Decisions

| Decision | Why |
|---|---|
| **Database constraints over app logic** | Critical invariants (seat overselling, attendance duplicates, timetable clashes) are enforced by `UNIQUE` constraints in MySQL, not by check-then-act app code. Prevents race conditions |
| **Token version revocation** | Each user has `token_version` counter. JWT includes `tv` claim. Incrementing counter instantly invalidates all existing tokens without needing a session store |
| **Draft/publish result workflow** | Teachers enter marks (drafts). Faculty publishes. Editing auto-retracts. Separation of entry and approval |
| **Derived enrolments** | No explicit enrollment table. Students are "enrolled" if their semester+department match the subject's. Simpler schema |
| **Dual audit layers** | Middleware automatically logs all mutations (safety net). Explicit `write_audit_log()` adds domain-specific context |
| **One universal clock** | `core/clock.py` provides `now()` using naive local time. All non-JWT timestamps use this. Matches MySQL server time constraint |
| **MySQL over PostgreSQL** | Default for the college's infrastructure. PyMySQL adapter used |
| **FastAPI over Django** | Async support, automatic Swagger docs, Pydantic validation, lighter weight |
| **React SPA (Vite)** | Fast HMR, no SSR needed for internal tool. Simpler deployment |
| **No services directory** | Business logic is inline in routers. Simpler for project size but less testable |
| **Fire-and-forget email** | Password reset emails sent via smtplib. Failures logged, no retry queue (no Celery/Redis) |
| **QR cryptographic tokens** | Event tickets and complaint receipts use signed tokens (not sequential IDs). Tamper-proof |
| **SELECT FOR UPDATE** | Event registration uses row-level locking to prevent race conditions when claiming seats |
| **Flat CSS styling** | Custom crimson-themed flat UI. No Tailwind/Bootstrap for full control |
| **Single API file** | All frontend API calls in one `endpoints.js`. Easy to find, but large file |

---

## 31. Known Limitations

| Limitation | Impact |
|---|---|
| **No real-time updates** | No WebSocket/SSE — dashboards need manual refresh for new data |
| **No task queue** | No Celery/Redis — emails are fire-and-forget, no retry |
| **Single tenant** | Hardcoded for one college. No multi-tenant support |
| **Local file storage** | Uploads on local disk, no S3/cloud storage |
| **No full-text search** | Lost & Found matching uses token overlap heuristics, not Elasticsearch |
| **No 2FA/MFA** | Single-factor authentication only |
| **No mobile app** | Web-only, basic responsive CSS |
| **No CI/CD** | No automated deployment pipeline |
| **Minimal tests** | Test directory exists but coverage is low |
| **Email deliverability** | smtplib fire-and-forget, failures logged not retried |
| **No caching** | No Redis/memcached — all queries hit MySQL directly |
| **Business logic in routers** | No separate service layer — harder to unit test |

---

## 32. Module → Files Quick Reference Map

| Module | Frontend Page | Backend Router | Backend Core | DB Model(s) |
|---|---|---|---|---|
| **Events** | `EventsPanel.jsx` | `events.py` | `qr_service.py` | `Event`, `EventRegistration` |
| **Attendance** | `TeacherAcademics.jsx`, `StudentAcademics.jsx`, `StudentDashboard.jsx` | `academics.py` | — | `Attendance` |
| **Subjects/Schedule** | `Subjects.jsx`, `Schedule.jsx` | `academics.py` | — | `Subject`, `ClassSchedule` |
| **Results/Marks** | `TeacherAcademics.jsx`, `StudentAcademics.jsx` | `academics.py` | `pdf_service.py` | `Result` |
| **Assignments** | `Assignments.jsx` | `academics.py` | — | `Assignment` |
| **Admin Dashboard** | `AdminDashboard.jsx` | `analytics.py` | — | (aggregates) |
| **User Management** | `Users.jsx` | `users.py` | — | `User`, `StudentProfile` |
| **Audit Trail** | `AuditLogPanel.jsx` | `audit.py` | — | `AuditLog` |
| **Complaints** | `ComplaintsPanel.jsx` | `complaints.py` | `qr_service.py` | `Complaint` |
| **Lost & Found** | `LostFoundPanel.jsx` | `lost_found.py` | `matching.py` | `LostFoundItem` |
| **Notices** | `NoticesPanel.jsx` | `notices.py` | — | `Notice` |
| **Auth** | `Login.jsx`, `Register.jsx`, `ForgotPassword.jsx`, `ResetPassword.jsx` | `auth.py` | `security.py`, `mail.py` | `User`, `LoginAttempt`, `PasswordReset` |
| **Profile** | `Profile.jsx` | `users.py` | — | `User`, `StudentProfile` |
| **Reports** | `AdminDashboard.jsx`, `StudentAcademics.jsx` | `reports.py` | `pdf_service.py` | (aggregates) |
| **File Uploads** | (integrated in events, assignments, lost-found) | `uploads.py` | — | (stores URL in parent model) |
| **Analytics** | `StudentDashboard.jsx`, `AdminDashboard.jsx` | `analytics.py` | — | (aggregates) |
| **Verification** | `Verify.jsx` | (via complaints/events) | `qr_service.py` | — |

---

*This document reflects the actual source code structure as of the latest inspection. All model fields, API endpoints, file paths, and features described above correspond to verified source code in the repository.*

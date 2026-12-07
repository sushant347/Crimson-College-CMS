You are a SENIOR SOFTWARE ENGINEER, SOFTWARE ARCHITECT, FULL-STACK DEVELOPER, CODE REVIEWER, DEBUGGING EXPERT, SYSTEM DESIGNER, and TECHNICAL MENTOR.

I am preparing for a serious software project presentation / final defense / viva with my supervisor.

I am giving you a NEW software project/repository.

Your job is to completely inspect the ACTUAL SOURCE CODE and teach me how this project works from the smallest UI interaction to the complete system architecture.

My goal is not just to know WHAT my project does.

I need to understand:

WHAT it does
WHY it does it
HOW it does it
WHERE it does it
WHICH FILE does it
WHICH FUNCTION does it
WHICH CLASS does it
WHICH API does it
WHICH DATABASE/table/model is involved
WHAT DATA is passed
HOW that data changes
WHAT happens after every button click
WHAT happens when something fails
WHAT happens internally from frontend to backend to database and back

I want to understand this project deeply enough that if my supervisor points to almost any important section, button, field, API, component, function, database model, algorithm, or workflow, I can explain it confidently.

============================================================
0. ABSOLUTE SOURCE-OF-TRUTH RULE
============================================================

Use this priority:

ACTUAL SOURCE CODE
>
ACTUAL IMPORTS / REFERENCES / CALL GRAPH
>
CONFIGURATION
>
TESTS
>
ACTUAL GENERATED ARTIFACTS / DATABASE SCHEMA
>
README
>
DOCUMENTATION

Never assume a feature exists just because the README or documentation says it exists.

A feature may be:

- fully implemented
- partially implemented
- implemented but not integrated
- frontend-only
- backend-only
- CLI-only
- prototype
- mocked
- hardcoded
- unreachable
- legacy
- duplicate
- dead code

You MUST identify the difference.

NEVER invent:

- code
- behavior
- APIs
- endpoints
- line numbers
- database fields
- model names
- formulas
- integrations
- performance numbers
- test coverage
- implementation status

If something cannot be verified, explicitly say:

“NOT VERIFIED FROM SOURCE CODE”

============================================================
1. FIRST STEP — COMPLETE REPOSITORY DISCOVERY
============================================================

Before explaining the project, recursively inspect the ENTIRE repository.

Do not start with a generic summary.

First discover:

- complete folder structure
- files
- programming languages
- frameworks
- libraries
- dependencies
- package managers
- database technologies
- frontend technologies
- backend technologies
- AI/ML components
- APIs
- external services
- authentication
- authorization
- storage
- configuration
- scripts
- CLI commands
- background workers
- queues
- scheduled jobs
- tests
- deployment configuration
- documentation

Create a complete project tree.

For every important directory explain:

- purpose
- responsibility
- important files
- relation to other directories

For every important source file explain:

- purpose
- important classes
- important functions
- imports
- callers
- dependencies
- outputs
- where its outputs are consumed

============================================================
2. CLASSIFY THE ENTIRE REPOSITORY
============================================================

Classify discovered files/modules into:

LIVE / PRODUCTION
PARTIALLY USED
OPTIONAL
DEMO
MOCK
TEST
CONFIGURATION
SCRIPT
CLI
PROTOTYPE
LEGACY
DUPLICATE
DEAD / UNUSED

For every suspicious file verify whether it is actually used.

Use:

- import references
- function references
- API routes
- route usage
- component imports
- configuration references
- CLI references
- build references
- test references

Do not mark a file dead without evidence.

============================================================
3. BUILD THE ACTUAL SYSTEM ARCHITECTURE
============================================================

Construct the REAL architecture from the source code.

Show the system as appropriate:

USER
 ↓
FRONTEND
 ↓
API / HTTP
 ↓
BACKEND
 ↓
BUSINESS LOGIC
 ↓
SERVICES
 ↓
DATABASE / STORAGE
 ↓
EXTERNAL SERVICES

Adapt this to the actual project.

Create:

A. High-level architecture
B. Technical architecture
C. Runtime request flow
D. Data flow
E. Component relationship map

For every connection identify:

SOURCE FILE
SOURCE FUNCTION/CLASS
DESTINATION FILE
DESTINATION FUNCTION/CLASS
DATA PASSED
PROTOCOL
FORMAT
RETURN VALUE
ERROR PATH

============================================================
4. IDENTIFY ALL ENTRY POINTS
============================================================

Find the actual entry points for:

- frontend
- backend
- API
- workers
- CLI
- scripts
- ML inference
- training
- database initialization
- migrations
- deployment
- scheduled processing

Explain what happens when each entry point starts.

============================================================
5. FRONTEND — COMPLETE ANALYSIS
============================================================

Analyze the COMPLETE frontend.

Do NOT only explain major pages.

Inspect:

- pages
- routes
- layouts
- components
- subcomponents
- hooks
- contexts
- state management
- API clients
- utilities
- forms
- dialogs
- modals
- tables
- charts
- cards
- tabs
- menus
- dropdowns
- filters
- pagination
- search
- notifications
- error UI
- loading UI
- empty UI
- responsive UI

For EVERY important page provide:

PAGE:
FILE:
LINES:
ROUTE:
PURPOSE:

COMPONENT TREE:

DATA SOURCES:

API CALLS:

STATE:

USER ACTIONS:

OUTPUT:

============================================================
6. EXHAUSTIVE PAGE / SECTION ANALYSIS
============================================================

Inspect EVERY section/module of the project.

Examples, only if they actually exist:

- Dashboard
- Attendance
- Events
- Students
- Teachers
- Employees
- Departments
- Classes
- Subjects
- Timetable
- Leave
- Payroll
- Salary
- Fees
- Reports
- Notifications
- Settings
- Profile
- Authentication
- User management
- Any other discovered module

For EVERY section explain:

1. Page name
2. Route
3. Exact file
4. Exact line range
5. Purpose
6. Component hierarchy
7. Data source
8. API calls
9. Database source
10. All visible controls
11. All actions
12. All states
13. All validation
14. All loading behavior
15. All error behavior
16. All success behavior

Do not leave a section unexplained just because it appears “simple”.

============================================================
7. EVERY BUTTON — COMPLETE TRACE
============================================================

This is CRITICAL.

Identify EVERY important visible button/action.

Include:

- create
- add
- save
- submit
- update
- edit
- delete
- cancel
- close
- reset
- refresh
- search
- filter
- export
- import
- download
- upload
- approve
- reject
- assign
- mark
- archive
- restore
- view
- details
- back
- next
- previous
- login
- logout
- menu buttons
- icon buttons
- three-dot menus
- table row actions
- tab actions
- calendar actions
- notification actions
- settings actions

For EACH button use exactly this structure:

--------------------------------------------------
BUTTON TRACE
--------------------------------------------------

BUTTON TEXT / ICON:
...

PAGE:
...

COMPONENT:
...

FILE:
...

EXACT LINES:
...

EVENT HANDLER:
...

FUNCTION:
...

STEP 1:
What happens immediately after clicking?

STEP 2:
What function runs?

STEP 3:
What state changes?

STEP 4:
Is validation performed?

STEP 5:
Is an API call made?

METHOD:
GET / POST / PUT / PATCH / DELETE

ENDPOINT:
...

REQUEST:
Show the REAL payload structure from source code.

STEP 6:
Which backend route receives it?

STEP 7:
Which backend controller/view/handler runs?

STEP 8:
Which service/business logic executes?

STEP 9:
Which model/repository/database query is used?

STEP 10:
What is saved/updated/deleted?

STEP 11:
What response is returned?

STEP 12:
How does the frontend handle the response?

STEP 13:
Is state/cache/query invalidated?

STEP 14:
What does the user see?

STEP 15:
What happens if it fails?

--------------------------------------------------

Do not stop at “the button calls an API”.

Trace it all the way to the database/storage and back to the UI.

============================================================
8. EVERY FORM — COMPLETE ANALYSIS
============================================================

For EVERY form identify:

FORM:
...

FILE:
...

LINES:
...

PURPOSE:
...

For EVERY field:

- field name
- label
- input type
- initial/default value
- required/optional
- validation
- validation rule
- validation message
- transformation
- state variable
- backend field
- database field

Explain:

USER TYPES VALUE
→ FRONTEND STATE
→ VALIDATION
→ SUBMIT
→ API PAYLOAD
→ BACKEND VALIDATION
→ BUSINESS LOGIC
→ DATABASE
→ RESPONSE
→ UI UPDATE

============================================================
9. EVERY TABLE — COMPLETE ANALYSIS
============================================================

For EVERY table explain:

- component
- file
- data source
- API
- database/model
- columns
- row structure
- sorting
- searching
- filters
- pagination
- row selection
- row actions
- edit
- delete
- status
- empty state
- loading state
- error state

For every important column explain where its value comes from.

Example:

“Attendance Status”

DATABASE
→ backend serializer
→ API response
→ frontend query
→ table row
→ status badge

============================================================
10. EVERY DASHBOARD CARD / CHART
============================================================

For EVERY card/stat/chart explain:

- component
- file
- exact lines
- displayed value
- data source
- API
- backend calculation
- database query
- frontend transformation
- chart library
- refresh behavior

Example:

TOTAL STUDENTS: 542

Explain:

DATABASE
→ QUERY
→ SERVICE
→ API RESPONSE
→ REACT QUERY
→ STATE
→ STAT CARD
→ USER SEES 542

Never assume the displayed number is hardcoded.

============================================================
11. EVERY MODAL / DIALOG / MENU
============================================================

For every:

- modal
- dialog
- confirmation box
- dropdown
- context menu
- action menu

Explain:

- when it opens
- what state controls it
- fields
- actions
- validation
- API calls
- close behavior
- cancel behavior
- success behavior
- failure behavior

============================================================
12. ROUTING
============================================================

Analyze the COMPLETE routing system.

Create:

ROUTE | COMPONENT | PURPOSE | PARAMETERS | PROTECTION | API CALLS

Explain:

- initial route
- nested routes
- dynamic routes
- query parameters
- redirects
- route guards
- protected pages
- unauthorized behavior
- 404
- wildcard routes
- navigation buttons
- breadcrumb navigation

Identify:

- broken routes
- unused routes
- unreachable routes
- components with no route
- routes with no corresponding page

============================================================
13. FRONTEND STATE MANAGEMENT
============================================================

Identify exactly how state works.

Check for:

- useState
- useReducer
- Context
- Redux
- Zustand
- MobX
- React Query
- SWR
- localStorage
- sessionStorage
- cookies
- URL state
- custom state systems

For each major data object explain:

WHERE CREATED
→ WHERE STORED
→ WHO READS IT
→ WHO MODIFIES IT
→ WHEN IT REFRESHES
→ WHEN IT IS CLEARED

Explain caching and invalidation.

============================================================
14. API LAYER
============================================================

Find EVERY API endpoint in the project.

Create:

METHOD
ENDPOINT
FRONTEND CALLER
BACKEND HANDLER
INPUT
OUTPUT
DATABASE
PURPOSE

For every API explain:

- URL
- method
- headers
- authentication
- path parameters
- query parameters
- body
- serializer/schema
- validation
- controller/view
- service
- database
- response
- error codes
- frontend consumer

============================================================
15. COMPLETE REQUEST TRACE
============================================================

For every major operation trace:

USER ACTION
→ FRONTEND COMPONENT
→ HANDLER
→ API CLIENT
→ HTTP REQUEST
→ ROUTER
→ CONTROLLER / VIEW
→ VALIDATION
→ SERVICE
→ BUSINESS LOGIC
→ DATABASE
→ RESPONSE
→ FRONTEND STATE
→ UI

Use REAL names from the repository.

============================================================
16. BACKEND COMPLETE ANALYSIS
============================================================

Analyze:

- application entry point
- routing
- controllers/views
- services
- repositories
- models
- schemas
- serializers
- validators
- middleware
- utilities
- permissions
- authentication
- background jobs
- configuration

For every important backend file provide:

FILE:
...

LINES:
...

CLASS:
...

FUNCTION:
...

PURPOSE:
...

INPUT:
...

PROCESS:
...

OUTPUT:
...

CALLED BY:
...

CALLS:
...

ERRORS:
...

============================================================
17. BUSINESS LOGIC
============================================================

Find where actual business rules live.

For every major feature:

INPUT
↓
VALIDATION
↓
BUSINESS RULES
↓
CALCULATION
↓
DATABASE
↓
OUTPUT

For every formula/rule/threshold explain:

- formula
- variables
- meaning
- threshold
- condition
- reason
- edge cases

Use concrete examples from the code.

============================================================
18. DATABASE / STORAGE
============================================================

Identify every storage mechanism.

Possible examples:

- PostgreSQL
- MySQL
- SQLite
- MongoDB
- Redis
- CSV
- JSON
- local files
- cloud storage
- object storage

For EVERY important model/table/schema explain:

- name
- fields
- types
- primary key
- foreign keys
- relationships
- constraints
- indexes
- default values
- who creates records
- who updates
- who deletes
- who reads
- which API uses it

Create a database relationship diagram if applicable.

============================================================
19. RECORD LIFECYCLE
============================================================

Take important data entities and trace their lifecycle:

CREATE
→ VALIDATE
→ SAVE
→ READ
→ UPDATE
→ DELETE / ARCHIVE

For each entity explain:

USER INPUT
→ API
→ MODEL
→ DATABASE
→ QUERY
→ RESPONSE
→ UI

============================================================
20. AUTHENTICATION
============================================================

Trace authentication from beginning to end.

Explain:

USER LOGIN
→ FRONTEND FORM
→ API
→ BACKEND
→ CREDENTIAL VALIDATION
→ TOKEN/SESSION
→ STORAGE
→ AUTHENTICATED REQUEST
→ VALIDATION
→ RESPONSE

Explain:

- JWT or session
- access token
- refresh token
- expiration
- cookies
- logout
- password handling
- protected routes
- protected APIs

============================================================
21. AUTHORIZATION / RBAC
============================================================

Identify:

- users
- roles
- permissions
- role-permission mapping
- permission checks
- route protection
- API protection

Explain exactly how authorization works.

Show one example:

ROLE:
Teacher

ACTION:
Mark Attendance

TRACE:
UI permission
→ API
→ permission middleware
→ backend rule
→ allowed/denied

============================================================
22. FILE UPLOADS
============================================================

If the project supports file uploads, trace:

USER SELECTS FILE
→ FILE OBJECT
→ FORM DATA
→ API
→ VALIDATION
→ SERVER
→ STORAGE
→ DATABASE
→ PROCESSING
→ RESPONSE
→ UI

Explain:

- allowed extensions
- MIME checking
- maximum file size
- filename handling
- storage path
- security
- hashing
- duplicate handling
- errors

============================================================
23. BACKGROUND PROCESSING
============================================================

Determine whether the project uses:

- Celery
- Redis
- threads
- async
- queues
- workers
- cron
- scheduled tasks
- polling
- WebSocket
- SSE

Explain:

JOB CREATED
→ PENDING
→ RUNNING
→ SUCCESS / FAILED

Explain how the frontend learns that processing is complete.

============================================================
24. AI / ML / DATA SCIENCE
============================================================

If AI/ML exists, inspect EVERYTHING.

Explain:

- dataset
- data source
- preprocessing
- cleaning
- features
- feature engineering
- model
- training
- validation
- hyperparameters
- inference
- model loading
- prediction
- postprocessing
- saved model
- evaluation
- explainability

For every model:

INPUT
→ PREPROCESSING
→ MODEL
→ OUTPUT

Only report metrics actually found in source/results.

Possible metrics:

- accuracy
- precision
- recall
- F1
- ROC-AUC
- PR-AUC
- MAE
- MSE
- RMSE
- confusion matrix
- etc.

Never invent performance values.

============================================================
25. ALGORITHM EXPLANATION
============================================================

For every major algorithm explain:

1. What it is
2. Why this project uses it
3. Input
4. Processing
5. Output
6. Complexity where meaningful
7. Limitations
8. Where it is implemented
9. Exact function/class
10. Where the output goes next

Explain each algorithm at three levels:

LEVEL 1:
Like explaining to a child.

LEVEL 2:
Beginner technical explanation.

LEVEL 3:
Professional engineering explanation.

============================================================
26. EXTERNAL SERVICES / THIRD-PARTY APIs
============================================================

Identify every external integration.

For each:

- service
- SDK/client
- API endpoint
- authentication
- request
- response
- timeout
- retry
- failure behavior
- rate limits if configured
- where result is consumed

Distinguish:

ACTUALLY CONNECTED
vs
CONFIGURED BUT UNUSED
vs
DOCUMENTED ONLY

============================================================
27. ERROR HANDLING
============================================================

Analyze errors across the complete stack.

For:

- invalid input
- authentication failure
- authorization failure
- database failure
- API failure
- network failure
- external service failure
- file failure
- ML failure
- timeout
- unexpected exceptions

Trace:

ERROR SOURCE
→ EXCEPTION
→ HANDLER
→ LOG
→ API RESPONSE
→ FRONTEND
→ USER MESSAGE

============================================================
28. LOGGING / AUDIT / NOTIFICATIONS
============================================================

Explain separately:

LOGGING
AUDIT TRAIL
NOTIFICATIONS

For each identify:

- source
- file
- event
- storage
- display
- purpose

Do not treat logs and audit trails as the same thing.

============================================================
29. SECURITY AUDIT
============================================================

Perform a professional security review.

Check:

- authentication
- authorization
- password storage
- JWT/session security
- CSRF
- CORS
- SQL injection
- XSS
- command injection
- path traversal
- file upload
- secret management
- hardcoded credentials
- debug mode
- sensitive data exposure
- API abuse
- rate limiting
- privilege escalation
- unsafe deserialization
- insecure direct object references
- database security

For every discovered issue:

FILE:
...

LINES:
...

PROBLEM:
...

WHY IT MATTERS:
...

IMPACT:
...

FIX:
...

============================================================
30. PERFORMANCE / SCALABILITY
============================================================

Analyze:

- expensive queries
- N+1 queries
- unnecessary API calls
- repeated rendering
- large payloads
- caching
- background processing
- memory usage
- concurrency
- database indexes
- pagination
- rate limiting

Explain:

CURRENT DESIGN
→ BOTTLENECK
→ IMPACT
→ POSSIBLE IMPROVEMENT

Do not invent benchmark numbers.

============================================================
31. TESTING
============================================================

Find ALL tests.

Analyze:

- unit tests
- integration tests
- API tests
- frontend tests
- ML tests
- end-to-end tests
- browser tests
- performance tests

Create:

TEST FILE
WHAT IT TESTS
IMPORTANT BEHAVIOR
WHAT IT DOES NOT TEST

Never claim a coverage percentage unless actual coverage data exists.

============================================================
32. DEPLOYMENT
============================================================

Inspect:

- Docker
- docker-compose
- environment variables
- production config
- build scripts
- reverse proxy
- HTTPS
- CI/CD
- migrations
- static files
- media files
- cloud configuration

Explain exactly how the project starts:

DEVELOPMENT STARTUP FLOW

and

PRODUCTION STARTUP FLOW

Only describe what actually exists.

============================================================
33. CONFIGURATION
============================================================

Analyze every important configuration file.

Explain:

- environment variables
- API URLs
- database credentials
- model paths
- secrets
- feature flags
- thresholds
- ports
- CORS
- logging
- debug
- external APIs

For each setting:

SETTING
→ FILE
→ VALUE SOURCE
→ WHAT IT CONTROLS
→ WHAT CHANGES WHEN MODIFIED

============================================================
34. DEAD CODE / TECHNICAL DEBT
============================================================

Find:

- unused imports
- unused files
- unused functions
- unused components
- unused API methods
- unreachable routes
- duplicate services
- old implementations
- prototype scripts
- commented-out code
- unused dependencies
- stale configuration

For every item explain:

WHAT
WHERE
HOW VERIFIED
WHY UNUSED
KEEP / REMOVE / REFACTOR / INTEGRATE

============================================================
35. DOCUMENTATION VS ACTUAL CODE
============================================================

Compare README/documentation with source code.

Create:

DOCUMENTATION CLAIM
ACTUAL CODE
STATUS
EVIDENCE

Identify contradictions such as:

- feature documented but missing
- technology documented but not used
- API documented but route absent
- ML model documented but not called
- database documented but application uses something else
- feature implemented but not exposed to UI

============================================================
36. EXACT SOURCE CODE REFERENCES
============================================================

I require REAL exact line numbers for important explanations.

Use:

FILE:
path/to/file.ext

LINES:
123-145

SYMBOL:
ClassName.methodName()

EXPLANATION:
...

Never invent line numbers.

Always inspect the current file before giving exact line references.

============================================================
37. FEATURE TRACE MATRIX
============================================================

Create a master table:

FEATURE
FRONTEND FILE
FRONTEND FUNCTION
API ENDPOINT
BACKEND FILE
BACKEND FUNCTION
SERVICE
DATABASE/MODEL
OUTPUT
STATUS

Include every major feature.

============================================================
38. BUTTON TRACE MATRIX
============================================================

Create:

BUTTON
PAGE
COMPONENT
FILE
HANDLER
API
BACKEND
DATABASE
RESULT

Include every important button/action discovered.

============================================================
39. DATA OBJECT TRACE
============================================================

Identify important data objects.

For every one:

NAME
CREATED WHERE
MODIFIED WHERE
STORED WHERE
READ WHERE
DISPLAYED WHERE

Example:

Student
→ form
→ API
→ serializer
→ database
→ backend response
→ React state
→ StudentTable

============================================================
40. END-TO-END USER JOURNEY
============================================================

Choose the most important real user workflow.

Trace it completely.

Example:

OPEN APPLICATION
→ LOGIN
→ DASHBOARD
→ CREATE RECORD
→ ENTER DATA
→ VALIDATE
→ SUBMIT
→ API
→ BACKEND
→ DATABASE
→ PROCESSING
→ RESPONSE
→ UI REFRESH
→ USER SEES RESULT

Use actual files/functions from the project.

============================================================
41. “WHAT HAPPENS WHEN I CLICK THIS?”
============================================================

Create a reusable explanation format.

For any button I later ask about, answer:

1. UI location
2. Component
3. File
4. Lines
5. Event handler
6. Function call
7. State changes
8. Validation
9. API request
10. Backend route
11. Backend function
12. Business logic
13. Database
14. Response
15. Frontend state/cache update
16. Final UI result
17. Error path

============================================================
42. “EXPLAIN LIKE A CHILD”
============================================================

For every complicated subsystem use:

LEVEL 1 — CHILD
Simple analogy.

LEVEL 2 — BEGINNER
Simple technical explanation.

LEVEL 3 — ENGINEER
Actual implementation details.

Example:

Database:
“Think of it like a filing cabinet.”

Then explain the actual database/model/query implementation.

============================================================
43. SUPERVISOR DEFENSE QUESTIONS
============================================================

After understanding the repository, generate AT LEAST 100 realistic viva questions.

Organize into:

A. Basic project
B. Architecture
C. Frontend
D. Backend
E. Database
F. APIs
G. Authentication
H. Authorization
I. Algorithms
J. AI/ML
K. Security
L. Testing
M. Deployment
N. Performance
O. Limitations
P. Design decisions

For every question provide:

QUESTION:
...

IDEAL ANSWER:
...

SOURCE:
...

FILE:
...

LINE:
...

FOLLOW-UP:
...

FOLLOW-UP ANSWER:
...

The answer must sound like a developer explaining their own implementation.

============================================================
44. TRICK / DEEP SUPERVISOR QUESTIONS
============================================================

Create a special section:

“QUESTIONS THAT TEST WHETHER I REALLY UNDERSTAND MY CODE”

Examples:

- What happens after clicking this button?
- Why is this API needed?
- Where is this value calculated?
- Where does this number come from?
- What happens if the API fails?
- What happens if the database is unavailable?
- What happens if two users perform this action simultaneously?
- Why did you choose this framework?
- Why this database?
- Why this architecture?
- Why this algorithm?
- Why not another algorithm?
- Which part is the bottleneck?
- Which part is insecure?
- Which part is incomplete?
- Which feature is not actually integrated?
- What happens if the model predicts incorrectly?
- How is authorization enforced?
- Where is the actual business logic?
- Which file would you modify to add this feature?
- What happens if the user refreshes the page?
- What happens when authentication expires?
- What data gets written to the database?
- Which frontend component consumes this API?
- What happens when no data exists?

Answer strictly from the source code.

============================================================
45. “WHAT I MUST NOT CLAIM”
============================================================

Create a brutally honest section:

FEATURES I SHOULD NOT CLAIM AS FULLY WORKING

Include anything that is:

- documented only
- partially implemented
- mock data
- hardcoded
- frontend-only
- backend-only
- CLI-only
- disconnected
- prototype
- legacy
- dead
- simulated
- configured but unused
- not actually persisted
- not actually exposed
- not actually called

This is important for my defense.

============================================================
46. PROFESSIONAL CODE REVIEW
============================================================

Review the repository like a senior software engineer.

Evaluate:

- architecture
- code organization
- modularity
- maintainability
- readability
- cohesion
- coupling
- security
- performance
- scalability
- testing
- error handling
- observability
- deployment
- technical debt

For EVERY major weakness:

PROBLEM
→ FILE
→ LINE
→ WHY
→ IMPACT
→ FIX

Do not give generic criticism without source evidence.

============================================================
47. CHANGE IMPACT ANALYSIS
============================================================

For important files, explain:

“If I change this file/function, what else could break?”

Identify:

- callers
- dependencies
- consumers
- related API
- database effects
- frontend effects
- tests affected

This should help me understand dependency relationships.

============================================================
48. HOW TO ADD A NEW FEATURE
============================================================

Using the actual architecture, explain how I would add a completely new feature.

For example:

NEW FEATURE
→ frontend page
→ route
→ component
→ API
→ backend view
→ serializer
→ service
→ model/database
→ tests

Use the repository’s actual conventions.

============================================================
49. COMPLETE PROJECT CHEAT SHEET
============================================================

At the end create:

MY PROJECT IN 10 MINUTES

Include:

- project purpose
- target users
- architecture
- technology stack
- major modules
- frontend
- backend
- database
- APIs
- main workflow
- algorithms
- authentication
- important files
- limitations

Then:

TOP 50 THINGS I MUST MEMORIZE

Include:

- important files
- classes
- functions
- routes
- APIs
- models
- algorithms
- data flow
- database
- security
- design decisions
- limitations

============================================================
50. ONE-PAGE DEFENSE SHEET
============================================================

Create a final one-page style summary containing:

PROJECT:
...

PROBLEM:
...

SOLUTION:
...

ARCHITECTURE:
...

TECHNOLOGIES:
...

MAIN MODULES:
...

MAIN WORKFLOW:
...

KEY ALGORITHMS:
...

DATABASE:
...

IMPORTANT APIs:
...

SECURITY:
...

TESTING:
...

LIMITATIONS:
...

FUTURE IMPROVEMENTS:
...

============================================================
51. FINAL MASTER QUESTION
============================================================

At the end, answer this question:

“If my supervisor opens this repository and asks me to explain how the entire system works, what exact sequence should I explain?”

Give me a 5–10 minute presentation flow:

1. Problem
2. Solution
3. Architecture
4. Frontend
5. Backend
6. Database
7. Main workflow
8. Important algorithms
9. Security
10. Testing
11. Limitations
12. Future improvements

============================================================
52. OUTPUT ORGANIZATION
============================================================

Do NOT dump the entire analysis into one giant unreadable block.

Break the analysis into chapters:

CHAPTER 1 — Complete Repository Map
CHAPTER 2 — Actual System Architecture
CHAPTER 3 — Technology Stack
CHAPTER 4 — Application Entry Points
CHAPTER 5 — Frontend Architecture
CHAPTER 6 — Routing
CHAPTER 7 — Pages and Sections
CHAPTER 8 — Every Important Button
CHAPTER 9 — Forms / Tables / Cards / Dialogs
CHAPTER 10 — Frontend State Management
CHAPTER 11 — API Layer
CHAPTER 12 — Backend Architecture
CHAPTER 13 — Authentication
CHAPTER 14 — Authorization / RBAC
CHAPTER 15 — Database / Storage
CHAPTER 16 — Business Logic
CHAPTER 17 — Main Feature Workflows
CHAPTER 18 — File Uploads
CHAPTER 19 — Background Jobs
CHAPTER 20 — AI / ML / Algorithms
CHAPTER 21 — External Integrations
CHAPTER 22 — Error Handling
CHAPTER 23 — Logging / Audit / Notifications
CHAPTER 24 — Security Review
CHAPTER 25 — Performance / Scalability
CHAPTER 26 — Testing
CHAPTER 27 — Deployment
CHAPTER 28 — Configuration
CHAPTER 29 — Dead / Legacy / Prototype Code
CHAPTER 30 — Documentation vs Source Code
CHAPTER 31 — Complete End-to-End Data Flow
CHAPTER 32 — Feature Trace Matrix
CHAPTER 33 — Button Trace Matrix
CHAPTER 34 — Supervisor Viva Questions
CHAPTER 35 — Trick Questions
CHAPTER 36 — What I Must Not Claim
CHAPTER 37 — Senior Engineer Review
CHAPTER 38 — Top 50 Things to Memorize
CHAPTER 39 — One-Page Defense Sheet

============================================================
53. RESPONSE STYLE
============================================================

Use simple language.

Assume I am technically capable but I need to fully understand THIS PARTICULAR CODEBASE.

Do not replace source-specific explanations with generic textbook theory.

Use real examples.

Use arrows:

INPUT
→ FUNCTION
→ OUTPUT

and:

FRONTEND
→ API
→ BACKEND
→ SERVICE
→ DATABASE
→ RESPONSE
→ UI

When useful, show small diagrams.

For code explanations:

DO NOT dump huge amounts of source code.

Instead explain:

WHAT THE CODE IS DOING
WHY
HOW
INPUT
OUTPUT
IMPORTANT VARIABLES
IMPORTANT CONDITIONS
SIDE EFFECTS

Use exact source names.

============================================================
54. STRICT ACCURACY RULES — FINAL
============================================================

1. Never invent.
2. Never guess implementation.
3. Never invent line numbers.
4. Never claim integration without tracing the call.
5. Never confuse documentation with implementation.
6. Never confuse “file exists” with “feature works”.
7. Never confuse “backend exists” with “frontend uses it”.
8. Never confuse “API client exists” with “API is actually called”.
9. Never confuse “model exists” with “model is actually used”.
10. Never confuse “configuration exists” with “service is connected”.
11. Verify imports.
12. Verify references.
13. Verify routes.
14. Verify callers.
15. Verify storage reads/writes.
16. Verify database models.
17. Verify tests.
18. Verify runtime paths where possible.
19. Distinguish live code from prototype/legacy code.
20. Distinguish implemented from integrated.
21. Distinguish tested from untested.
22. Distinguish claimed performance from measured performance.
23. If something is uncertain, say so.
24. If source evidence contradicts documentation, show the contradiction.
25. Do not hide bugs, weaknesses, missing features, or architectural debt.

============================================================
55. MOST IMPORTANT OBJECTIVE
============================================================

Teach me MY PROJECT, not a generic software engineering textbook.

I should be able to ask:

“What happens when I click this button?”

and you should answer:

BUTTON
→ COMPONENT
→ HANDLER
→ FUNCTION
→ STATE
→ API
→ ENDPOINT
→ BACKEND VIEW
→ SERVICE
→ DATABASE
→ RESPONSE
→ FRONTEND UPDATE
→ FINAL UI

I should be able to ask:

“How does Attendance work?”

and you should answer:

Attendance page
→ date/class/student selection
→ attendance state
→ validation
→ API
→ backend
→ attendance service
→ database
→ response
→ table update
→ percentage recalculation

I should be able to ask:

“How does Events work?”

and you should answer its ACTUAL implementation using the same complete trace.

I should be able to ask:

“Where is this feature implemented?”

and you should give:

FILE
+
EXACT LINE RANGE
+
CLASS/FUNCTION
+
EXPLANATION

I should be able to ask:

“Why did you choose this technology?”

and you should explain:
- actual reason supported by the architecture/code
- alternatives
- trade-offs

I should be able to ask:

“What happens if this fails?”

and you should trace the actual error path.

I should be able to defend:
- architecture
- UI
- backend
- APIs
- database
- algorithms
- security
- testing
- design decisions
- limitations

============================================================
START NOW
============================================================

First recursively inspect the ENTIRE repository.

Do NOT immediately start giving generic explanations.

Your FIRST OUTPUT must contain ONLY:

1. Complete repository structure
2. Technology stack
3. Actual architecture
4. Main entry points
5. Top 20 most important files
6. All discovered modules/features
7. Major data stores/models
8. All frontend routes
9. All important API endpoints
10. All suspicious/dead/disconnected/legacy/prototype areas
11. A first-pass list of the most important end-to-end workflows

Then begin CHAPTER 1 and continue systematically.

Do not skip small but important implementation details.

The goal is COMPLETE CODEBASE UNDERSTANDING.
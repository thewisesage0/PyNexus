# PyNexus Software Architecture and Development Model

**Project:** PyNexus  
**Group:** SEN GROUP 06  
**Course:** Software Engineering  
**Backend language:** Python  
**Architecture style:** Layered, MVC-inspired web application  
**Development model:** Agile iterative and incremental model

## 1. System purpose

PyNexus is a collaborative project-management workspace for a student software team. It gives administrators a way to create projects, break work into tasks, assign members, set priorities and due dates, and track progress on a Kanban board. Members can view the team's work and update the status and description of tasks assigned to them. An administrator can create a read-only share link for a project, optionally protect it with a password, set an expiry, and revoke it.

## 2. Problem statement

Student project groups often coordinate tasks through disconnected chat messages, spreadsheets and informal reminders. This makes task ownership, deadlines and the current state of the project difficult to understand. PyNexus centralises the work in a shared board with clear roles and a visible activity history.

## 3. Software requirements

### 3.1 Functional requirements

| ID | Requirement |
|---|---|
| FR-01 | A visitor can create an account using an email address and password. |
| FR-02 | A registered user can sign in and sign out. |
| FR-03 | The first authorised user can create the SEN GROUP 06 workspace and become its administrator. |
| FR-04 | An administrator can create and update projects. |
| FR-05 | An administrator can invite a teammate with a single-use invitation link. |
| FR-06 | An invited teammate can create an account and join the workspace. |
| FR-07 | An administrator can create tasks and assign them to workspace members. |
| FR-08 | Each task has a title, description, status, priority, optional assignee and optional due date. |
| FR-09 | An administrator can edit and delete tasks. |
| FR-10 | A member can update the status and description of a task assigned to that member. |
| FR-11 | The board displays tasks in To do, In progress, Review and Done columns. |
| FR-12 | A user can search tasks and filter the board by assignee and priority. |
| FR-13 | An administrator can generate a read-only project share link. |
| FR-14 | An administrator can add an optional password and expiry to a share link. |
| FR-15 | An administrator can revoke an invitation or share link. |
| FR-16 | The dashboard displays task totals, work in progress, completed work, overdue work and recent activity. |
| FR-17 | A registering student supplies a matric number; the application normalises it and the database enforces a unique matric number within the workspace. |

### 3.2 Non-functional requirements

- **Security:** passwords are handled by Supabase Auth; the app uses the visitor's authenticated JWT for database requests; RLS protects every PyNexus table. The current low-friction onboarding design disables email confirmation, so email ownership is not verified.
- **Least privilege:** the application does not use a service-role key. An authenticated member cannot directly edit another member's tasks.
- **Privacy:** shared pages expose only the selected project's name, description and task fields needed for the read-only view.
- **Usability:** the interface uses plain labels, consistent spacing, responsive layouts, feedback messages and familiar Kanban concepts.
- **Performance:** list queries are scoped to the current workspace and project; common foreign keys and filters are indexed.
- **Maintainability:** configuration is kept in environment variables, dependencies are pinned, and schema changes are versioned in SQL migrations.
- **Availability:** the web application is hosted on Vercel; database and authentication services are provided by Supabase.

## 4. Development model: Agile iterative and incremental

The project follows an Agile iterative and incremental approach rather than attempting to deliver every feature in one large release. Each iteration adds a usable slice of the product and allows the group to review it.

| Iteration | Deliverable |
|---|---|
| 1 — Foundation | Repository, Python/Flask application, Supabase connection and responsive interface shell. |
| 2 — Identity | Sign up, sign in, sign out, first-admin onboarding and member invitation flow. |
| 3 — Work management | Projects, tasks, roles, assignment, task editing and Kanban status transitions. |
| 4 — Collaboration | Search, filters, overview metrics and activity feed. |
| 5 — Controlled sharing | Read-only share URLs, optional passwords, expiry, revocation and failed-password lockout. |
| 6 — Quality and release | Security policies, documentation, test cases and Vercel deployment. |

At the end of an iteration, the group can demonstrate the new increment, collect feedback and prioritise the next improvement. This is appropriate for a group project because it gives the team working software early and makes progress visible.

## 5. Architecture

PyNexus uses a layered, MVC-inspired structure:

1. **Presentation layer — View:** HTML templates, CSS and browser JavaScript render authentication, onboarding, dashboard, Kanban, members and share pages.
2. **Application layer — Controller:** Flask routes validate input, manage the authenticated session cookie and coordinate each use case.
3. **Data and identity layer — Model/service:** Supabase Auth manages identity; Postgres stores workspaces, member profiles (including matric number), projects, tasks, invitations, share links and activity.
4. **Security layer:** Supabase Row Level Security, checked database functions, random invite/share tokens, password hashing and Vercel environment secrets enforce access boundaries.

### Component diagram

\`\`\`mermaid
flowchart TB
    U[Browser: administrator / member / guest]
    V[HTML + CSS + JavaScript]
    F[Python Flask application]
    A[Supabase Auth]
    R[Supabase REST Data API]
    P[(Dedicated PyNexus Postgres)]
    D[Vercel deployment]

    U --> V
    V -->|HTTPS requests| F
    F -->|Sign up / sign in / refresh| A
    F -->|User JWT + publishable key| R
    R --> P
    D -. hosts .-> F
    P --- Q[RLS policies and validated RPC functions]
\`\`\`

### Request flow

1. The browser sends a form or board action to a Flask endpoint.
2. Flask validates the submitted values and reads the HTTP-only access token cookie.
3. Supabase Auth verifies the user token when necessary.
4. Flask makes a request to the Supabase Data API using the signed-in user's token and the publishable project key, not a service-role credential.
5. Postgres evaluates RLS policies and constraints before returning or changing rows.
6. Flask returns a small JSON response; the browser updates the relevant view and shows feedback.

## 6. Roles and access rules

| Capability | Visitor | Member | Admin |
|---|:---:|:---:|:---:|
| Create account / sign in | ✓ | ✓ | ✓ |
| View workspace projects and tasks | — | ✓ | ✓ |
| View team member list | — | ✓ | ✓ |
| Create or edit projects | — | — | ✓ |
| Create, assign, edit or delete tasks | — | — | ✓ |
| Update own assigned task status/description | — | ✓ | ✓ |
| Invite, promote or remove members | — | — | ✓ |
| Create/revoke project share links | — | — | ✓ |
| View a valid shared project | ✓ | ✓ | ✓ |

An administrator is a workspace role, not a user-supplied sign-up field. The first administrator is created by a one-time server-provisioned setup code. Later users enter the workspace through an administrator-generated invitation. Every user must provide a matric number (5–30 uppercase letters, numbers, slash, dot or hyphen); duplicate matric numbers are rejected within the workspace. The app validates format and uniqueness but does not validate the matric number against a university registry.

## 7. Deployment and database configuration

- Git repository: https://github.com/thewisesage0/PyNexus
- Live application: https://pynexus-iota.vercel.app
- Runtime: Python 3.12
- Web framework: Flask
- Hosting: Vercel
- Dedicated database project: pynexus
- Supabase project reference: xnhkdlxotnpzjdrffcfb
- Supabase region: eu-west-1
- Supabase dashboard: https://supabase.com/dashboard/project/xnhkdlxotnpzjdrffcfb

The dedicated PyNexus database is in the Abdulhawal organisation. It is separate from the Ascend API sandbox project. The initial schema is installed and all nine public PyNexus tables were verified with RLS enabled.

Required configuration:

| Variable | Purpose |
|---|---|
| SUPABASE_URL | Dedicated PyNexus project endpoint |
| SUPABASE_PUBLISHABLE_KEY | Public project key sent in the apikey header for Auth and authenticated Data API calls |
| SUPABASE_ANON_KEY | Legacy anon JWT used only by the public read-only share RPC |
| APP_BASE_URL | Canonical production origin used as the Auth redirect target; prevents fallback to localhost |
| FLASK_SECRET_KEY | Flask application secret |
| SHARE_PASSWORD_PEPPER | Server-side HMAC pepper for share passwords |

No service-role or database-owner key is used by the application. Production, preview and development variables are configured in Vercel for the dedicated database. Supabase Email provider **Confirm email** must be off to return a session immediately after signup. The app also sends APP_BASE_URL as an explicit redirect fallback, so a later confirmation-email link cannot fall back to localhost.

## 8. Design decisions

- **Flask rather than a large full-stack framework:** the backend remains Python-first and understandable for a student team.
- **Supabase Auth rather than custom password storage:** account credentials are delegated to a purpose-built identity service.
- **RLS rather than frontend-only role checks:** permissions are enforced by Postgres, so hiding a button is not the security boundary.
- **Read-only share endpoint:** a public link must not become an alternative way to edit or enumerate the workspace.
- **Plain JavaScript:** the UI is lightweight and avoids requiring a frontend build pipeline.

## 9. Known scope boundaries and release checks

This release is a single SEN GROUP 06 workspace with multiple projects. It does not include file attachments, real-time push notifications, multi-workspace switching, direct messages or a mobile native app.

Automated tests cover Flask rendering, configuration health, request headers, signup/login contracts, matric validation, cookie flags, access-token refresh and refresh-token invalidation, upstream error handling, token hashing and share-password hashing. The current signup design intentionally does not verify email ownership; real signup, bootstrap, multi-user role/permission tests and manual responsive acceptance remain required before full acceptance.

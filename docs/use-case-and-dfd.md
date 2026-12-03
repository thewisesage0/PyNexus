# PyNexus Use Cases and Data Flow Diagrams

**System:** PyNexus — SEN GROUP 06

## 1. External actors

- **Visitor:** a person who has not signed into the workspace. A visitor can register or view a shared project link.
- **Member:** an authenticated person who has accepted a workspace invitation.
- **Administrator:** a member with workspace-level management permissions.
- **Supabase Auth:** the external identity service that registers users and verifies credentials.
- **Supabase Postgres:** the external persistent data store that applies RLS policies.

## 2. Use-case diagram

```mermaid
flowchart LR
    Visitor[Visitor / Guest]
    Member[Workspace Member]
    Admin[Workspace Administrator]

    subgraph PyNexus[PyNexus system]
      UC1((Create account))
      UC2((Sign in / Sign out))
      UC3((Accept invitation))
      UC4((View dashboard))
      UC5((View project board))
      UC6((Update assigned task))
      UC7((Search and filter tasks))
      UC8((Create project))
      UC9((Create / assign task))
      UC10((Edit or delete task))
      UC11((Manage members and roles))
      UC12((Create invitation))
      UC13((Create password-protected share))
      UC14((Revoke link))
      UC15((View shared project))
      UC16((Create first workspace))
    end

    Visitor --> UC1
    Visitor --> UC2
    Visitor --> UC15
    Member --> UC2
    Member --> UC3
    Member --> UC4
    Member --> UC5
    Member --> UC6
    Member --> UC7
    Admin --> UC2
    Admin --> UC4
    Admin --> UC5
    Admin --> UC7
    Admin --> UC8
    Admin --> UC9
    Admin --> UC10
    Admin --> UC11
    Admin --> UC12
    Admin --> UC13
    Admin --> UC14
    Admin --> UC16
```

## 3. Main use-case descriptions

### UC-01 — Create account and sign in

| Item | Description |
|---|---|
| Primary actor | Visitor |
| Preconditions | The visitor has a validly formatted matric number and an email address. The current low-friction setup disables email confirmation; email ownership is therefore not verified at registration. |
| Main flow | The visitor opens Create account, enters their full name, matric number, email and password, then submits the form. When Supabase Email confirmation is disabled, the account receives a session and the user is signed in immediately. |
| Alternative flow | If the email already exists or the password is invalid, the application displays an error and keeps the user on the form. |
| Postcondition | Supabase Auth has authenticated the user; the browser has HTTP-only access and refresh session cookies. |

### UC-02 — Create the first workspace

| Item | Description |
|---|---|
| Primary actor | First authenticated user |
| Preconditions | The user has signed in; the one-time bootstrap code is valid; no workspace has been created. |
| Main flow | The user enters the workspace name, their name, matric number and the bootstrap code. Flask hashes the code and calls the database bootstrap function. The function locks the setup row, checks the hash, creates the workspace, assigns the user the admin role, creates the first project and consumes the code. |
| Alternative flow | An invalid, expired or already-consumed code is rejected. A second workspace creation is rejected. |
| Postcondition | SEN GROUP 06 has one initial administrator and a starter project. |

### UC-03 — Invite a teammate

| Item | Description |
|---|---|
| Primary actor | Administrator |
| Preconditions | The administrator is signed in and is a workspace admin. |
| Main flow | The administrator optionally enters an email, generates an invite and shares the returned one-time URL. The invite expires after seven days. The recipient creates an account with a matric number, opens the invitation, reviews their name and matric number, then explicitly joins the workspace as a member. |
| Alternative flow | An expired, revoked, already-used or email-mismatched invitation is rejected. |
| Postcondition | The invited user has one member record in the workspace. |

### UC-04 — Manage tasks on the Kanban board

| Item | Description |
|---|---|
| Primary actor | Administrator |
| Preconditions | A workspace and project exist. |
| Main flow | The administrator creates a task, sets its details, chooses a priority and optional due date, assigns it to a member, then moves the task through To do, In progress, Review and Done. |
| Alternative flow | Invalid status, priority, due date or non-member assignee is rejected. |
| Postcondition | The task is stored and its activity is recorded. |

### UC-05 — Update an assigned task

| Item | Description |
|---|---|
| Primary actor | Assigned member |
| Preconditions | The member is authenticated, belongs to the workspace and is assigned to the task. |
| Main flow | The member opens the task, changes its status or description and saves. The database update function verifies that the caller is the assignee and limits the fields that can be changed. |
| Alternative flow | An unassigned member or user from another workspace receives a permission error. |
| Postcondition | The task has the updated status/description and a new activity event. |

### UC-06 — Share a project

| Item | Description |
|---|---|
| Primary actor | Administrator |
| Preconditions | The administrator has access to the project. |
| Main flow | The administrator creates a link, optionally sets a password and expiry, then copies the link. The recipient opens the URL and sees a read-only board. |
| Alternative flow | An incorrect password is rejected; after five failed attempts, access is locked for 15 minutes. Expired or revoked links are rejected. |
| Postcondition | A limited read-only project view is available to anyone with the valid share link and password. |

## 4. Context diagram / DFD Level 0

The Level 0 data-flow diagram treats PyNexus as one process and shows how people and external services interact with it.

```mermaid
flowchart LR
    V[Visitor / Guest]
    M[Workspace Member]
    A[Administrator]
    AUTH[(Supabase Auth)]
    DB[(Supabase Postgres)]

    P0([0. PyNexus Project Workspace])

    V -->|Registration details / share token and password| P0
    P0 -->|Registration result / shared project view| V

    M -->|Sign-in and task update requests| P0
    P0 -->|Dashboard, project board and task results| M

    A -->|Project, member, task and share-link commands| P0
    P0 -->|Management results and invitation / share URLs| A

    P0 <-->|Credentials, sessions and user identity| AUTH
    P0 <-->|Workspace, project, task, invite, activity and share data| DB
```

## 5. DFD Level 1 — Internal processes

```mermaid
flowchart TB
    U[Visitor / member / administrator]
    AUTH[(D1: Supabase Auth)]
    W[(D2: Workspace and member records)]
    P[(D3: Projects and tasks)]
    I[(D4: Invitations and share links)]
    ACT[(D5: Activity records)]

    P1([1. Authenticate user])
    P2([2. Check role and workspace])
    P3([3. Manage projects and tasks])
    P4([4. Manage invitations])
    P5([5. Validate public share])
    P6([6. Record activity])

    U -->|Email and password| P1
    P1 <-->|Account and session verification| AUTH
    P1 -->|Authenticated identity| P2
    P2 <-->|Membership and role lookup| W
    P2 -->|Authorised request| P3
    P3 <-->|Project and task records| P
    P3 -->|Task or project event| P6
    P3 -->|Board / dashboard response| U

    U -->|Invite creation / invite token| P4
    P4 <-->|Invite and member data| W
    P4 <-->|Single-use invite state| I
    P4 -->|Invite result| U
    P4 -->|Member joined event| P6

    U -->|Share token and optional password| P5
    P5 <-->|Token hash, password hash, expiry and lockout| I
    P5 <-->|Limited project/task records| P
    P5 -->|Read-only project view or access error| U

    P6 -->|Append-only activity record| ACT
```

## 6. DFD data stores

| Data store | Contents |
|---|---|
| D1 — Supabase Auth | User identity, email, password verification material, access and refresh sessions. |
| D2 — Workspace and members | Workspace metadata, member identity within the workspace, email, matric number and role. |
| D3 — Projects and tasks | Project descriptions, task details, assignments, status, priority and due date. |
| D4 — Invitations and share links | Hashed one-time invite/share tokens, optional email restriction, password hash, expiry, revocation and failed share-password attempts. |
| D5 — Activity | Actor, event type, related project/task, details and timestamp. |

## 7. Data validation and security boundaries

- Authentication is delegated to Supabase Auth.
- Every private data request carries the signed-in user's JWT.
- Postgres RLS applies workspace membership and role rules.
- Task updates pass through a database function that validates the assigned member and permitted fields.
- Invite and share tokens are random, high-entropy values. The database stores their SHA-256 hashes rather than the original tokens.
- Share passwords are HMAC-hashed with a server-side pepper. The public share function returns only the selected project's allowed fields.
- Public share access is read-only and password attempts are temporarily locked after repeated failures.

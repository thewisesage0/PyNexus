# PyNexus Database Design

## 1. Database platform

PyNexus uses PostgreSQL through Supabase. Identity is stored and verified by Supabase Auth. Application tables use the `pynexus_` prefix to isolate this coursework application from other tables in the same Supabase project.

## 2. Entity relationship diagram

```mermaid
erDiagram
  AUTH_USERS ||--o{ PYNEXUS_WORKSPACES : creates
  AUTH_USERS ||--o{ PYNEXUS_MEMBERS : joins
  PYNEXUS_WORKSPACES ||--o{ PYNEXUS_MEMBERS : contains
  PYNEXUS_WORKSPACES ||--o{ PYNEXUS_PROJECTS : owns
  PYNEXUS_PROJECTS ||--o{ PYNEXUS_TASKS : contains
  AUTH_USERS ||--o{ PYNEXUS_TASKS : creates
  AUTH_USERS o|--o{ PYNEXUS_TASKS : assigned_to
  PYNEXUS_WORKSPACES ||--o{ PYNEXUS_INVITES : issues
  AUTH_USERS ||--o{ PYNEXUS_INVITES : creates
  PYNEXUS_WORKSPACES ||--o{ PYNEXUS_SHARE_LINKS : scopes
  PYNEXUS_PROJECTS ||--o{ PYNEXUS_SHARE_LINKS : shares
  AUTH_USERS ||--o{ PYNEXUS_SHARE_LINKS : creates
  PYNEXUS_WORKSPACES ||--o{ PYNEXUS_ACTIVITY : records
  PYNEXUS_PROJECTS o|--o{ PYNEXUS_ACTIVITY : references
  PYNEXUS_TASKS o|--o{ PYNEXUS_ACTIVITY : references

  AUTH_USERS {
    uuid id PK
    text email
  }
  PYNEXUS_WORKSPACES {
    uuid id PK
    text name
    text slug UK
    uuid created_by FK
    timestamptz created_at
  }
  PYNEXUS_MEMBERS {
    uuid id PK
    uuid workspace_id FK
    uuid user_id FK
    text full_name
    text email
    text role
    timestamptz created_at
  }
  PYNEXUS_PROJECTS {
    uuid id PK
    uuid workspace_id FK
    text name
    text description
    text accent
    boolean is_archived
    uuid created_by FK
    timestamptz created_at
    timestamptz updated_at
  }
  PYNEXUS_TASKS {
    uuid id PK
    uuid workspace_id FK
    uuid project_id FK
    text title
    text description
    text status
    text priority
    uuid assignee_id FK
    date due_date
    uuid created_by FK
    timestamptz created_at
    timestamptz updated_at
  }
  PYNEXUS_INVITES {
    uuid id PK
    uuid workspace_id FK
    text token_hash UK
    text email
    text role
    timestamptz expires_at
    timestamptz accepted_at
    timestamptz revoked_at
    uuid created_by FK
  }
  PYNEXUS_SHARE_LINKS {
    uuid id PK
    uuid workspace_id FK
    uuid project_id FK
    text token_hash UK
    text password_hash
    timestamptz expires_at
    timestamptz revoked_at
    uuid created_by FK
    timestamptz last_accessed_at
  }
  PYNEXUS_ACTIVITY {
    uuid id PK
    uuid workspace_id FK
    uuid project_id FK
    uuid task_id FK
    uuid actor_id FK
    text event_type
    jsonb details
    timestamptz created_at
  }
```

## 3. Table descriptions

| Table | Purpose |
|---|---|
| `pynexus_workspaces` | The group workspace. One row is created for SEN GROUP 06. |
| `pynexus_members` | Maps Supabase Auth users to the workspace and stores their display name and role. |
| `pynexus_projects` | Stores each project, description, accent and archive state. |
| `pynexus_tasks` | Stores task descriptions, status, priority, assignee and due date. |
| `pynexus_invites` | Stores hashed one-time invitation tokens and their acceptance/revocation state. |
| `pynexus_share_links` | Stores hashed share tokens, optional password hash, expiry, revocation and last-access time. |
| `pynexus_activity` | Stores important workspace events for the activity feed. |
| `pynexus_system_config` | Private one-time bootstrap state. No public or authenticated table policy is defined. |
| `pynexus_share_attempts` | Private failed-password count and temporary lock time for password-protected links. |

## 4. Enumerated values and constraints

**Member role:** `admin` or `member`.

**Task status:**

- `todo` — not started.
- `in_progress` — currently being worked on.
- `review` — ready for review.
- `done` — completed.

**Task priority:** `low`, `medium`, `high` or `urgent`.

Important constraints:
- Names and titles have minimum and maximum lengths.
- Member identity is unique per workspace: `(workspace_id, user_id)`.
- Invitation and share token hashes are unique.
- Invitation role is constrained to `member`; administrators are created by the first-use bootstrap process or promoted by an existing administrator.
- Foreign keys prevent orphaned workspace, project and task records.
- Timestamp triggers automatically update project/task `updated_at`.

## 5. Authorization and Row Level Security

RLS is enabled on every PyNexus table.

| Data operation | Rule |
|---|---|
| Read workspace | Only workspace members. |
| Read member list | Workspace members; the user can also read their own membership row. |
| Change member role or remove a member | Workspace administrators only. |
| Read projects and tasks | Workspace members only. |
| Insert/update/archive/delete project | Workspace administrators only. |
| Create or delete tasks | Workspace administrators only. |
| Update task | Through `pynexus_update_task`: administrators can update task fields; the assigned member can update only `status` and `description`. |
| Manage invites | Workspace administrators only. |
| Manage share links | Workspace administrators only. |
| Read activity | Workspace members only. |
| Read bootstrap/lockout records | Not granted to public or authenticated API roles. |

The application sends the signed-in user's JWT to Supabase. The publishable/anon key identifies the project; it does not grant administrative database access. No service-role key is placed in the browser or the Flask runtime.

Membership and role helper functions live in the non-exposed `pynexus_private` schema, so they are not callable through the public Data API. Four narrowly scoped RPCs remain in `public` because the application needs them: first-workspace bootstrap, invitation acceptance, constrained task update and limited public share retrieval. They use a fixed search path and validate the caller, one-time token, membership, role or password before changing or returning data. Supabase's advisor flags these exposed `SECURITY DEFINER` RPCs for review by design; they should not be expanded into general-purpose data access functions.

## 6. Token and password handling

### Invitation tokens

1. Flask generates a cryptographically random token.
2. The raw token is returned once in the invitation URL.
3. Only its SHA-256 hash is stored in `pynexus_invites.token_hash`.
4. The database verifies the token, optional email restriction, expiry and unused/revoked state.
5. On successful acceptance, the invitation is marked as accepted and a member record is inserted.

### Project share tokens

The same hash-at-rest approach is used for share tokens. A share link can be revoked at any time and can expire after 1–90 days or remain without an expiry.

### Optional share passwords

The raw password is never stored. Flask creates an HMAC-SHA-256 hash using the `SHARE_PASSWORD_PEPPER` secret and compares that value with the stored hash. Five consecutive incorrect attempts lock that share link for 15 minutes. The public share function returns a limited, read-only project payload.

## 7. Data retention and deletion behaviour

- Deleting a project cascades to its tasks and share links.
- Deleting a workspace cascades to its members, projects, invitations, links and activity.
- Deleting a task leaves its activity record but clears the activity row's optional task reference.
- Supabase Auth controls identity deletion and session revocation.
- Revoke an invitation or link rather than deleting its audit history when practical.

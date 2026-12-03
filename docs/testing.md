# PyNexus Test Plan

**Project:** PyNexus — SEN GROUP 06  
**Testing approach:** functional, integration, access-control and responsive UI testing.

## 1. Test objectives

Verify that account access, workspace onboarding, task management, invitations, project sharing and role restrictions work correctly. Confirm that server-side authorization is enforced by Supabase rather than relying only on hidden buttons in the user interface.

## 2. Test cases

| ID | Test | Expected result |
|---|---|---|
| T-01 | Open the homepage without a session. | Login/create-account screen is displayed. |
| T-02 | Create an account with valid name, email and password. | Supabase Auth creates the account; verification instructions or an authenticated session are returned. |
| T-03 | Submit an invalid email or password shorter than 8 characters. | Form is rejected with a clear validation message. |
| T-04 | Sign in with a valid account. | The server issues HTTP-only session cookies and returns the authenticated user. |
| T-05 | Sign in with an incorrect password. | Access is denied and an error message is shown. |
| T-06 | Sign out. | Supabase session is ended and the session cookies are cleared. |
| T-07 | First authenticated user submits the valid bootstrap code. | Workspace, first admin membership and starter project are created. |
| T-08 | Reuse the bootstrap code after successful setup. | Database rejects the request. |
| T-09 | Another user attempts workspace bootstrap after a workspace exists. | Database rejects the request. |
| T-10 | Admin creates a project. | Project appears in the project list and activity feed. |
| T-11 | Admin creates a task and assigns it to a workspace member. | Task is saved with its title, priority, due date and assignee. |
| T-12 | Admin assigns a task to a user outside the workspace. | Request is rejected. |
| T-13 | Admin edits or deletes a task. | Task changes are persisted and the board refreshes. |
| T-14 | Assigned member changes task status or description. | Update succeeds and is reflected on the board. |
| T-15 | Unassigned member attempts to update the task. | Database rejects the update. |
| T-16 | Member attempts to change assignee, priority or title through the task RPC. | Database rejects the update. |
| T-17 | Drag a task between Kanban columns. | The new status is persisted and the card appears in the destination column. |
| T-18 | Search for a task title and apply assignee/priority filters. | Only matching tasks are displayed. |
| T-19 | Admin generates an invite link. | A one-time URL is returned and the invite expires after seven days. |
| T-20 | Invited user accepts a valid invite. | User becomes a workspace member with the member role. |
| T-21 | Use an expired, revoked or already accepted invite. | The request is rejected. |
| T-22 | Admin promotes a member to admin. | The new role is stored and admin controls become available. |
| T-23 | Create an unprotected project share link. | Link opens a limited read-only project board. |
| T-24 | Create a password-protected share link. | Link prompts for a password; a correct password unlocks the project. |
| T-25 | Enter an incorrect share password five times. | Further attempts are temporarily locked for 15 minutes. |
| T-26 | Revoke or expire a share link. | The public link returns an unavailable/expired response. |
| T-27 | Try to access private workspace data with an anonymous token. | RLS denies the request. |
| T-28 | Open the application on a narrow mobile viewport. | Navigation, forms, board and controls remain usable without horizontal page overflow. |

## 3. Security test checklist

- [ ] No Supabase service-role/secret key exists in GitHub files or browser source.
- [ ] Session access and refresh tokens are stored in HTTP-only cookies.
- [ ] Private APIs require a valid authenticated user.
- [ ] Every member/project/task query is scoped to the current workspace.
- [ ] Database RLS is enabled for every PyNexus table.
- [ ] Member update permissions are limited to assigned tasks and permitted fields.
- [ ] Invite and share tokens are stored only as hashes.
- [ ] Share passwords are never stored in plaintext.
- [ ] Shared pages do not expose member email addresses or workspace activity.
- [ ] Repeated failed share-password attempts trigger a temporary lock.
- [ ] Expired and revoked links are unusable.

## 4. Test execution record

Record each test during the group's acceptance test.

| Test ID | Result (Pass/Fail/Blocked) | Evidence / comments |
|---|---|---|
| T-01 to T-06 | Pending | Run with at least one test account. |
| T-07 to T-10 | Pending | Verify first-admin setup and project creation. |
| T-11 to T-18 | Pending | Run with one admin and two member accounts. |
| T-19 to T-22 | Pending | Verify invitation lifecycle and role controls. |
| T-23 to T-26 | Pending | Test password, expiry, failed attempts and revocation. |
| T-27 to T-28 | Pending | Test direct API permissions and mobile layout. |

## 5. Acceptance criteria

The first release is accepted when all critical tests for registration/login, workspace onboarding, task management, invitation acceptance, role enforcement, and share-link access pass. Any blocked test must be recorded with the reason; do not mark a feature as verified merely because its screen is visible.

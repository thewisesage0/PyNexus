# PyNexus — SEN GROUP 06

**A focused project space for student teams.** Create a project, invite collaborators with a reusable link, assign work, and track progress on a calm Kanban board.

> Software Engineering project · SEN GROUP 06 · Python + Flask

**Live app:** https://pynexus-iota.vercel.app  
**Source:** https://github.com/thewisesage0/PyNexus  
**Dedicated Supabase project:** https://supabase.com/dashboard/project/xnhkdlxotnpzjdrffcfb

## Data isolation

PyNexus now uses its own Supabase project named **pynexus** in the Abdulhawal organisation (eu-west-1). It is separate from the Ascend API sandbox; PyNexus does not read or write Ascend API tables. Its ten application tables use the pynexus_ prefix and have Row Level Security enabled.

## What it includes

- Email/password accounts with immediate sign-in (once Supabase Email confirmation is disabled); no workspace code or workspace setup step.
- Each account can create projects independently. The creator becomes that project's admin.
- Project-level membership, roles, task assignment, and permissions.
- Reusable project invitation links with no expiry; project admins can revoke them at any time.
- A four-stage Kanban board: To do, In progress, Review, and Done.
- Task creation, priority, due dates, assignment, drag-and-drop status changes, and task editing.
- Read-only project share links with optional password protection, expiry, and revocation.
- Activity feed, dashboard metrics, search, filters, and responsive layouts.
- Supabase Auth + Postgres with Row Level Security; Flask API deployed on Vercel.

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, Flask |
| Database | Dedicated Supabase Postgres project |
| Authentication | Supabase Auth |
| Data access | Supabase REST API using per-user JWTs |
| Frontend | HTML, CSS, vanilla JavaScript |
| Hosting | Vercel |
| Version control | GitHub |

## Getting started

1. Open the deployed PyNexus URL and create an account with your name, matric number, email address and password.
2. Sign in. There is no workspace code or team setup code.
3. Create a project. You become its project admin automatically.
4. Open **Project members → Invite member**, create a reusable invite link, and share it with teammates.
5. Teammates open the link, create an account or sign in, and are added to that project. Invite links stay active until revoked.
6. Create tasks, assign work, and move cards across the board.

Supabase Email confirmation must be disabled for immediate signup sessions; otherwise Supabase requires its normal email-verification step.

## Local development

Python 3.12 is recommended.

Create and activate a virtual environment, then install requirements from requirements.txt. Copy .env.example to .env and set the dedicated PyNexus Supabase URL, publishable key, legacy anon key, APP_BASE_URL, Flask secret, and share-password pepper. Then run:

    python app.py

Open http://127.0.0.1:5000.

## Documentation

- [Initial database migration](migrations/001_pynexus_schema.sql)
- [Matric-number migration](migrations/002_member_matric_no.sql)
- [Project collaboration migration](migrations/003_project_level_collaboration.sql)
- [Legacy invite migration](migrations/004_scope_existing_invites.sql)
- [Existing account profile backfill](migrations/005_backfill_preexisting_accounts.sql)
- [Project activity isolation](migrations/006_restrict_activity_to_project_members.sql)
- [Automated tests](tests/test_app.py)
- [GitHub Actions checks](.github/workflows/ci.yml)
- [Software architecture and development model](docs/architecture.md)
- [Use-case and data-flow diagrams](docs/use-case-and-dfd.md)
- [Database design and security](docs/database-design.md)
- [Test plan and execution record](docs/testing.md)

## Security notes

- Never place a Supabase service-role/secret key in this application.
- Data access uses the signed-in user's JWT; database RLS policies enforce project-level access.
- The publishable project key is sent in the apikey header; a user's JWT is sent separately as the bearer token.
- The legacy anon key is retained only for the public, read-only share RPC.
- Share tokens are random, only their SHA-256 hashes are stored, and shared views are read-only.
- Optional share passwords are HMAC-hashed with a server-side pepper; raw passwords are never stored.
- Use HTTPS in production and keep all environment secrets in Vercel, not in Git.
- Supabase Email confirmation must be disabled for immediate signup sessions. This trades verified email ownership for a simpler first-use flow; matric numbers are format-checked but are not proof of student status.

## Project scope

Projects are independent collaboration spaces. Each project has its own admin and member list; the creator controls invitations and access. Members can update the status and description of tasks assigned to them.

---

Made for SEN GROUP 06 · PyNexus

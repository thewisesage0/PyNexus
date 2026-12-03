# PyNexus — SEN GROUP 06

**A considered workspace for student teams.** Organise projects, give every task an owner, and make progress visible through a calm, focused Kanban experience.

> Software Engineering project · SEN GROUP 06 · Python + Flask

**Live app:** https://pynexus-iota.vercel.app  
**Source:** https://github.com/thewisesage0/PyNexus  
**Dedicated Supabase project:** https://supabase.com/dashboard/project/xnhkdlxotnpzjdrffcfb

## Data isolation

PyNexus now uses its own Supabase project named **pynexus** in the Abdulhawal organisation (eu-west-1). It is separate from the Ascend API sandbox; PyNexus does not read or write Ascend API tables. Its nine application tables use the pynexus_ prefix and have Row Level Security enabled.

## What it includes

- Email/password accounts with immediate sign-in (once Supabase Email confirmation is disabled), first-admin setup, and invite-only team joining.
- Required student matric numbers, normalised and unique within the workspace.
- Workspace onboarding and admin/member roles.
- Projects and a four-stage Kanban board: To do, In progress, Review, and Done.
- Task creation, priority, due dates, assignment, drag-and-drop status changes, and task editing.
- Member invitations with one-time links.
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

## First-time setup

1. Open the deployed PyNexus URL.
2. Create your account with your full name, matric number, email address and password.
3. Once the Supabase Email provider's **Confirm email** option is disabled, PyNexus signs you in immediately. No verification-email round trip is required.
4. The first account holder creates the **SEN GROUP 06** workspace using the one-time administrator setup code.
5. The first administrator generates invite links from **Members**. Teammates register, then confirm their name and matric number before joining.
6. Create projects, assign tasks, move cards across the board, and share read-only project links.

The bootstrap code is one-time. Do not paste it into GitHub or share it with the entire class.

## Local development

Python 3.12 is recommended.

Create and activate a virtual environment, then install requirements from requirements.txt. Copy .env.example to .env and set the dedicated PyNexus Supabase URL, publishable key, legacy anon key, APP_BASE_URL, Flask secret, and share-password pepper. Then run:

    python app.py

Open http://127.0.0.1:5000.

## Documentation

- [Initial database migration](migrations/001_pynexus_schema.sql)
- [Matric-number migration](migrations/002_member_matric_no.sql)
- [Automated tests](tests/test_app.py)
- [GitHub Actions checks](.github/workflows/ci.yml)
- [Software architecture and development model](docs/architecture.md)
- [Use-case and data-flow diagrams](docs/use-case-and-dfd.md)
- [Database design and security](docs/database-design.md)
- [Test plan and execution record](docs/testing.md)

## Security notes

- Never place a Supabase service-role/secret key in this application.
- Data access uses the signed-in user's JWT; database RLS policies enforce workspace boundaries.
- The publishable project key is sent in the apikey header; a user's JWT is sent separately as the bearer token.
- The legacy anon key is retained only for the public, read-only share RPC.
- Share tokens are random, only their SHA-256 hashes are stored, and shared views are read-only.
- Optional share passwords are HMAC-hashed with a server-side pepper; raw passwords are never stored.
- The initial administrator code is consumed during workspace creation.
- Use HTTPS in production and keep all environment secrets in Vercel, not in Git.
- Supabase Email confirmation must be disabled for immediate signup sessions. This trades verified email ownership for a simpler first-use flow; matric numbers are format-checked but are not proof of student status.

## Project scope

This version is designed for a single SEN GROUP 06 workspace with multiple projects. Admins manage members, tasks, and project sharing. Members can view the team's board and update the status/description of tasks assigned to them.

---

Made for SEN GROUP 06 · PyNexus

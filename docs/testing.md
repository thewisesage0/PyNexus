# PyNexus Software Test Plan and Execution Record

**Project:** PyNexus — SEN GROUP 06  
**Testing approach:** automated Flask unit/route tests, API-contract tests, database configuration checks, access-control review and manual acceptance testing.

## 1. Test objectives

Verify account access, workspace onboarding, task management, invitations, project sharing and role restrictions. Confirm that server-side authorization is enforced by Supabase rather than relying only on hidden buttons in the user interface.

## 2. Automated test coverage

The Python test suite uses Flask's test client and mocked upstream HTTP responses. It does not create real Supabase users or prove real mailbox delivery. It verifies the no-confirmation signup contract (a session must be returned) and that the app fails closed with an actionable error if Supabase still requires confirmation.

| Area | Coverage |
|---|---|
| Presentation routes | Homepage, invitation route and share-page shell render successfully. |
| Health/configuration | Health endpoint is public, reports whether required settings exist, and does not reveal key values. |
| Security headers | no-sniff, frame denial and no-store API headers are present. |
| Input validation | Invalid email, short passwords, missing/invalid matric numbers, empty required text and oversized values are rejected. |
| Supabase request contract | Publishable key is sent in apikey; a signed-in user's JWT is used separately as the bearer token; anonymous read-only sharing uses the legacy anon token. |
| Signup | Correct Auth endpoint, normalized email, name/matric metadata, production redirect target and required session response are verified. |
| Sessions | Access and refresh cookies are HTTP-only; expired access tokens refresh and rotate both cookies; invalid refresh tokens clear stale cookies. |
| Login | Key/header contract, session cookie handling and upstream authentication errors are verified. |
| Failure handling | Upstream network errors and mismatched API-key errors return safe HTTP 503 messages; login failures map to a safe 401; successful REST list responses remain arrays; unknown API routes return JSON 404. |
| Matric identity | Matric numbers are uppercased, whitespace is removed, format is validated, and the database enforces workspace-level uniqueness. |
| Cryptography | Invite/share token SHA-256 hashing and share-password HMAC-SHA-256 hashing are verified. |

## 3. Test cases

| ID | Test | Expected result |
|---|---|---|
| T-01 | Open homepage without a session. | Login/create-account screen is displayed. |
| T-02 | Open an invitation route. | Invitation page shell renders. |
| T-03 | Open a share route. | Share page shell renders without exposing data. |
| T-04 | Call the health endpoint. | JSON health response is returned and no credentials are exposed. |
| T-05 | Remove required Supabase configuration. | Health reports database_configured=false. |
| T-06 | Check security headers. | Required security and no-store headers are present. |
| T-07 | Submit empty or oversized text. | Input validation rejects the value. |
| T-08 | Submit invalid email, short password or invalid matric number. | Signup is rejected before any upstream request. |
| T-09 | Submit valid signup data. | Auth request uses the dedicated project URL, publishable key and production redirect target; name/matric metadata are included. |
| T-10 | Supabase returns a session. | Signup succeeds and HTTP-only access/refresh cookies are set. |
| T-11 | Supabase returns a user without a session. | API fails closed with a clear message that Confirm email must be disabled; no false success is shown. |
| T-12 | Sign in with valid upstream session data. | Publishable key and user session are handled in separate headers/cookies. |
| T-13 | Supabase rejects login credentials. | A safe 401 email/password error is returned. |
| T-14 | Supabase returns invalid API key. | A safe actionable project URL/key mismatch message is returned without exposing credentials. |
| T-15 | Supabase cannot be reached. | API returns HTTP 503 with a safe error message. |
| T-16 | Submit an unknown API route. | JSON 404 response is returned. |
| T-17 | Hash an invite/share token. | A SHA-256 digest is produced, not the raw token. |
| T-18 | Hash an optional share password. | HMAC-SHA-256 digest is produced using the configured pepper. |
| T-19 | Omit share-password pepper. | Password-protected sharing fails closed with HTTP 503. |
| T-20 | Expired access token with valid refresh token. | Flask refreshes the session and rotates both HTTP-only cookies. |
| T-21 | Expired/revoked refresh token. | Flask clears stale access and refresh cookies instead of retrying them on every request. |
| T-22 | A successful Supabase REST list request returns an array. | The response remains a Python list; normal list endpoints are not broken by error normalization. |

## 4. Live database verification

The separate Supabase project was created for PyNexus (project reference xnhkdlxotnpzjdrffcfb, eu-west-1). The initial SQL migration applied successfully. The production Vercel deployment using the dedicated project settings is READY (deployment dpl_RfEtSycKKuVttxRPeXPmKTPLjxr4).

| Check | Result |
|---|---|
| Nine PyNexus application tables exist. | PASS |
| RLS enabled on all nine public PyNexus tables. | PASS |
| Matric number is NOT NULL on pynexus_members. | PASS |
| Matric format constraint and workspace-level unique index exist. | PASS |
| Bootstrap and invitation RPCs require matric-number arguments. | PASS |
| Private configuration row exists. | PASS |
| One-time bootstrap hash provisioned without storing plaintext in Git. | PASS |
| Ascend API sandbox schema left untouched. | PASS |
| Supabase security/performance/health checks returned findings. | REVIEW |

The security advisor reports four SECURITY DEFINER RPC functions in the public API schema. These are deliberate, narrowly scoped functions used for bootstrap, invite acceptance, constrained task updates and public read-only sharing. Their presence is documented in database-design.md; the findings are not treated as a clean zero-warning security audit.

## 5. Execution record

### Automated and configuration checks

| Check | Result | Evidence |
|---|---|---|
| Supabase schema migration | PASS | Migration API returned success. |
| Table/RLS inspection | PASS | Nine tables listed; every table reported rls_enabled=true. |
| Bootstrap configuration | PASS | Live system-config row reports setup_ready=true. |
| Vercel environment settings | PASS | URL, publishable key and anon key replaced with credentials from the dedicated PyNexus project across production, preview and development. |
| Python unit/route suite | PASS — 31 tests | GitHub Actions run #21 (47005784453); all 31 unittest cases passed. |
| Python compile check | PASS | GitHub Actions: python -m compileall -q app.py. |
| Browser JavaScript syntax check | PASS | GitHub Actions: node --check static/app.js. |

### Manual/integration acceptance still required

These tests need real accounts or a human browser session and must not be marked as passed based only on mocked tests. Before the first signup, turn off **Confirm email** in Supabase Authentication → Sign In / Providers → Email. The app deliberately fails closed if Auth does not return an immediate session.

| Test | Status | Next evidence required |
|---|---|---|
| Disable Supabase Email provider confirmation | Action required | Turn off Confirm email in the dedicated PyNexus Supabase project and save the provider settings. |
| Create account and receive an immediate session | Pending | Sign up on the deployed app after the Auth setting is disabled; confirm the browser receives its session cookies. |
| First-admin workspace bootstrap | Pending | Workspace and admin membership rows created by the first user. |
| Invitation acceptance | Pending | A second real account joins through a single-use invite. |
| Admin/member permission boundaries | Pending | Use two or more authenticated accounts and direct API requests. |
| Task lifecycle and board persistence | Pending | Create, assign, update, move and delete tasks. |
| Share password, lockout, expiry and revocation | Pending | Validate real public share requests. |
| Responsive visual acceptance | Pending | Manual review at desktop and narrow mobile widths. |

GitHub Actions run #21 (47005784453) completed successfully on 3 December 2026. Dependency installation, Python compilation, JavaScript syntax validation and the complete 31-test Python suite passed. A later CI run #22 (47005802674) also completed successfully after the invitation-review UI change. The tests mock upstream Supabase HTTP responses; they verify the request contract but are not a live signup or multi-user Supabase integration test.

## 6. Security test checklist

- [x] No service-role/secret key is used by the application configuration.
- [x] Session access and refresh tokens are stored in HTTP-only cookies.
- [x] Supabase publishable key and user JWT are sent through separate headers.
- [x] RLS is enabled for every PyNexus public table.
- [x] Bootstrap and lockout tables have no grants for public/authenticated API roles.
- [x] Invite and share tokens are stored only as hashes.
- [x] Share passwords are HMAC-hashed with a server-side pepper.
- [x] Verify session rotation and stale-refresh-token invalidation with automated tests.
- [ ] Disable Supabase Confirm email and verify immediate signup with a real deployed account.
- [ ] Run two-user RLS/role tests with distinct real JWTs.
- [ ] Review the new project's Supabase Auth password-strength, leaked-password and rate-limit settings before inviting the wider class.
- [ ] Validate matric numbers against the group's official student roster; the application currently checks syntax and uniqueness, not university enrolment.

## 7. Acceptance criteria

The release is accepted when all critical tests for registration/login, workspace onboarding, task management, invitation acceptance, role enforcement and share-link access pass. Any blocked or pending test must be recorded with the reason; do not mark a feature as verified merely because its screen is visible.

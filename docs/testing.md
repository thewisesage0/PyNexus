# PyNexus Software Test Plan and Execution Record

**Project:** PyNexus — SEN GROUP 06  
**Testing approach:** automated Flask unit/route tests, API-contract tests, database configuration checks, access-control review and manual acceptance testing.

## 1. Test objectives

Verify account access, workspace onboarding, task management, invitations, project sharing and role restrictions. Confirm that server-side authorization is enforced by Supabase rather than relying only on hidden buttons in the user interface.

## 2. Automated test coverage

The Python test suite uses Flask's test client and mocked upstream HTTP responses. It does not create real Supabase users or send real confirmation emails.

| Area | Coverage |
|---|---|
| Presentation routes | Homepage, invitation route and share-page shell render successfully. |
| Health/configuration | Health endpoint is public, reports whether required settings exist, and does not reveal key values. |
| Security headers | no-sniff, frame denial and no-store API headers are present. |
| Input validation | Invalid email, short passwords, empty required text and oversized values are rejected. |
| Supabase request contract | Publishable key is sent in apikey; a signed-in user's JWT is used separately as the bearer token; anonymous read-only sharing uses the legacy anon token. |
| Signup | Correct Auth endpoint, normalized email, name metadata and confirmation-required response are verified. |
| Sessions | Access and refresh cookies are set as HTTP-only when Supabase returns a session. |
| Login | Key/header contract, session cookie handling and upstream authentication errors are verified. |
| Failure handling | Upstream network errors return HTTP 503 with a safe message; unknown API routes return JSON 404. |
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
| T-08 | Submit invalid email or short password. | Signup is rejected before any upstream request. |
| T-09 | Submit valid signup data. | Auth request uses the configured project URL and publishable key in apikey. |
| T-10 | Supabase returns no session because confirmation is required. | API returns verification instructions and does not set a false session. |
| T-11 | Supabase returns an authenticated session. | HTTP-only access and refresh cookies are set. |
| T-12 | Sign in with valid upstream session data. | Publishable key and user session are handled in separate headers/cookies. |
| T-13 | Supabase rejects login credentials. | The upstream authentication error is returned as a client error. |
| T-14 | Supabase cannot be reached. | API returns HTTP 503 with a safe error message. |
| T-15 | Submit an unknown API route. | JSON 404 response is returned. |
| T-16 | Hash an invite/share token. | A SHA-256 digest is produced, not the raw token. |
| T-17 | Hash an optional share password. | HMAC-SHA-256 digest is produced using the configured pepper. |
| T-18 | Omit share-password pepper. | Password-protected sharing fails closed with HTTP 503. |

## 4. Live database verification

The separate Supabase project was created for PyNexus (project reference xnhkdlxotnpzjdrffcfb, eu-west-1). The initial SQL migration applied successfully. The production Vercel deployment using the dedicated project settings is READY (deployment dpl_RfEtSycKKuVttxRPeXPmKTPLjxr4).

| Check | Result |
|---|---|
| Nine PyNexus application tables exist. | PASS |
| RLS enabled on all nine public PyNexus tables. | PASS |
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
| Python unit/route suite | PASS — 23 tests | GitHub Actions run #10 (47003959512); all 23 unittest cases passed. |
| Python compile check | PASS | GitHub Actions: python -m compileall -q app.py. |
| Browser JavaScript syntax check | PASS | GitHub Actions: node --check static/app.js. |

### Manual/integration acceptance still required

These tests need real accounts or a human browser session and must not be marked as passed based only on mocked tests.

| Test | Status | Next evidence required |
|---|---|---|
| Create account and receive email confirmation | Pending | Use a real mailbox on the deployed application. |
| Sign in after email verification | Pending | Successful session on the deployed application. |
| First-admin workspace bootstrap | Pending | Workspace and admin membership rows created by the first user. |
| Invitation acceptance | Pending | A second real account joins through a single-use invite. |
| Admin/member permission boundaries | Pending | Use two or more authenticated accounts and direct API requests. |
| Task lifecycle and board persistence | Pending | Create, assign, update, move and delete tasks. |
| Share password, lockout, expiry and revocation | Pending | Validate real public share requests. |
| Responsive visual acceptance | Pending | Manual review at desktop and narrow mobile widths. |

GitHub Actions run #10 (47003959512) completed successfully on 3 December 2026. Dependency installation, Python compilation, JavaScript syntax validation and the complete 23-test Python suite all passed. The tests mock upstream Supabase HTTP responses; they verify the request contract but are not a live mailbox or multi-user Supabase integration test.

## 6. Security test checklist

- [x] No service-role/secret key is used by the application configuration.
- [x] Session access and refresh tokens are stored in HTTP-only cookies.
- [x] Supabase publishable key and user JWT are sent through separate headers.
- [x] RLS is enabled for every PyNexus public table.
- [x] Bootstrap and lockout tables have no grants for public/authenticated API roles.
- [x] Invite and share tokens are stored only as hashes.
- [x] Share passwords are HMAC-hashed with a server-side pepper.
- [ ] Verify signup confirmation and session rotation in the deployed app.
- [ ] Run two-user RLS/role tests with distinct real JWTs.
- [ ] Review the new project's Supabase Auth email and leaked-password settings before inviting the wider class.

## 7. Acceptance criteria

The release is accepted when all critical tests for registration/login, workspace onboarding, task management, invitation acceptance, role enforcement and share-link access pass. Any blocked or pending test must be recorded with the reason; do not mark a feature as verified merely because its screen is visible.

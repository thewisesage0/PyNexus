import hashlib
import hmac
import unittest
from unittest.mock import Mock, patch

import requests
import app as server
from app import ApiError, app, hash_token, normalize_matric_number, safe_text


def mocked_response(payload, status=200):
    response = Mock()
    response.status_code = status
    response.json.return_value = payload
    response.text = ""
    return response


class PyNexusSmokeTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def configured_supabase(self):
        return patch.multiple(
            server,
            SUPABASE_URL="https://pynexus-test.supabase.co",
            SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
            SUPABASE_ANON_KEY="eyJ.test.anon",
        )

    def signup_payload(self, **overrides):
        payload = {
            "email": "test@example.com",
            "password": "password123",
            "full_name": "Test User",
            "matric_number": "2023/1/01234",
        }
        payload.update(overrides)
        return payload

    def test_homepage_renders_premium_auth_and_matric_field(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PyNexus", response.data)
        self.assertIn(b"SEN GROUP 06", response.data)
        self.assertIn(b'name="matric_number"', response.data)
        self.assertIn(b"Give good work", response.data)

    def test_invite_route_renders_account_auth_without_workspace_setup(self):
        response = self.client.get("/join/sample-token")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"inviteToken", response.data)
        self.assertIn(b'name="email"', response.data)
        self.assertIn(b'id="signup-form"', response.data)
        self.assertNotIn(b"setup_code", response.data)
        self.assertNotIn(b"onboarding-screen", response.data)

    def test_share_shell_renders(self):
        response = self.client.get("/s/sample-token")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"shareToken", response.data)

    def test_successful_supabase_list_responses_remain_lists(self):
        rows = [{"id": "member-1", "matric_number": "2023/1/00001"}]
        self.assertEqual(server.decode_response(mocked_response(rows)), rows)

    def test_health_endpoint_is_public_and_does_not_return_keys(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["service"], "PyNexus")
        self.assertNotIn("SUPABASE_PUBLISHABLE_KEY", body)
        self.assertNotIn("SUPABASE_ANON_KEY", body)

    def test_health_reports_configuration_state(self):
        with patch.multiple(
            server,
            SUPABASE_URL="https://pynexus-test.supabase.co",
            SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
            SUPABASE_ANON_KEY="eyJ.test.anon",
        ):
            response = self.client.get("/api/health")
        self.assertTrue(response.get_json()["database_configured"])

    def test_health_reports_missing_configuration(self):
        with patch.multiple(
            server,
            SUPABASE_URL="",
            SUPABASE_PUBLISHABLE_KEY="",
            SUPABASE_ANON_KEY="",
        ):
            response = self.client.get("/api/health")
        self.assertFalse(response.get_json()["database_configured"])

    def test_security_headers_are_set(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_token_hash_is_sha256(self):
        self.assertEqual(hash_token("sample"), hashlib.sha256(b"sample").hexdigest())

    def test_safe_text_trims_and_enforces_required(self):
        self.assertEqual(safe_text("  PyNexus  ", "Name", 20), "PyNexus")
        with self.assertRaises(ApiError):
            safe_text(" ", "Name", 20, required=True)

    def test_safe_text_rejects_oversized_values(self):
        with self.assertRaises(ApiError):
            safe_text("x" * 21, "Name", 20)

    def test_matric_number_is_normalized_to_uppercase_without_spaces(self):
        self.assertEqual(normalize_matric_number("  se  /  2023 / 00123 "), "SE/2023/00123")

    def test_matric_number_rejects_invalid_values(self):
        for value in ("", "123", "A B", "MAT#2023", "x" * 31):
            with self.subTest(value=value):
                with self.assertRaises(ApiError):
                    normalize_matric_number(value)

    def test_authenticated_request_uses_publishable_apikey_and_user_jwt(self):
        with patch.multiple(
            server,
            SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
            SUPABASE_ANON_KEY="eyJ.test.anon",
        ):
            headers = server.request_headers("user.access.jwt")
        self.assertEqual(headers["apikey"], "sb_publishable_test_key")
        self.assertEqual(headers["Authorization"], "Bearer user.access.jwt")
        self.assertNotEqual(headers["Authorization"], "Bearer sb_publishable_test_key")

    def test_public_share_request_uses_legacy_anon_token(self):
        with patch.multiple(
            server,
            SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
            SUPABASE_ANON_KEY="eyJ.test.anon",
        ):
            headers = server.request_headers(anon=True)
        self.assertEqual(headers["apikey"], "eyJ.test.anon")
        self.assertEqual(headers["Authorization"], "Bearer eyJ.test.anon")

    def test_signup_rejects_invalid_email_before_upstream_call(self):
        with self.configured_supabase(), patch("app.requests.request") as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json=self.signup_payload(email="not-an-email"),
            )
        self.assertEqual(response.status_code, 400)
        upstream.assert_not_called()

    def test_signup_rejects_short_password_before_upstream_call(self):
        with self.configured_supabase(), patch("app.requests.request") as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json=self.signup_payload(password="short"),
            )
        self.assertEqual(response.status_code, 400)
        upstream.assert_not_called()

    def test_signup_requires_matric_number_before_upstream_call(self):
        payload = self.signup_payload()
        payload.pop("matric_number")
        with self.configured_supabase(), patch("app.requests.request") as upstream:
            response = self.client.post("/api/auth/signup", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Matric number", response.get_json()["error"])
        upstream.assert_not_called()

    def test_signup_rejects_invalid_matric_before_upstream_call(self):
        with self.configured_supabase(), patch("app.requests.request") as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json=self.signup_payload(matric_number="MAT#2023"),
            )
        self.assertEqual(response.status_code, 400)
        upstream.assert_not_called()

    def test_signup_sends_key_profile_and_production_redirect(self):
        result = {
            "access_token": "signup-access-token",
            "refresh_token": "signup-refresh-token",
            "expires_in": 3600,
            "user": {"id": "user-test", "email": "test@example.com"},
        }
        with self.configured_supabase(), patch.object(
            server, "APP_BASE_URL", "https://pynexus-iota.vercel.app"
        ), patch("app.requests.request", return_value=mocked_response(result)) as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json=self.signup_payload(email="TEST@example.com", matric_number=" se / 2023 / 00123 "),
            )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.get_json()["signed_in"])
        args, kwargs = upstream.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(
            args[1],
            "https://pynexus-test.supabase.co/auth/v1/signup?redirect_to=https%3A%2F%2Fpynexus-iota.vercel.app",
        )
        self.assertEqual(kwargs["headers"]["apikey"], "sb_publishable_test_key")
        self.assertNotIn("Authorization", kwargs["headers"])
        self.assertEqual(kwargs["json"]["email"], "test@example.com")
        self.assertEqual(kwargs["json"]["data"]["full_name"], "Test User")
        self.assertEqual(kwargs["json"]["data"]["matric_number"], "SE/2023/00123")

    def test_signup_fails_closed_when_supabase_still_requires_confirmation(self):
        result = {"user": {"id": "user-test", "email": "test@example.com"}}
        with self.configured_supabase(), patch(
            "app.requests.request", return_value=mocked_response(result)
        ):
            response = self.client.post("/api/auth/signup", json=self.signup_payload())
        self.assertEqual(response.status_code, 503)
        self.assertIn("still asking for email confirmation", response.get_json()["error"])
        self.assertEqual(response.headers.getlist("Set-Cookie"), [])

    def test_signup_sets_http_only_session_cookies(self):
        result = {
            "session": {
                "access_token": "test-access-token",
                "refresh_token": "test-refresh-token",
                "expires_in": 3600,
                "user": {"id": "user-test"},
            }
        }
        with self.configured_supabase(), patch(
            "app.requests.request", return_value=mocked_response(result)
        ):
            response = self.client.post("/api/auth/signup", json=self.signup_payload())
        cookies = response.headers.getlist("Set-Cookie")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.get_json()["signed_in"])
        self.assertTrue(any("pynexus_access=test-access-token" in cookie and "HttpOnly" in cookie for cookie in cookies))
        self.assertTrue(any("pynexus_refresh=test-refresh-token" in cookie and "HttpOnly" in cookie for cookie in cookies))

    def test_login_uses_publishable_key_and_sets_session_cookies(self):
        result = {
            "access_token": "login-access-token",
            "refresh_token": "login-refresh-token",
            "expires_in": 3600,
            "user": {"id": "user-test", "email": "test@example.com"},
        }
        with self.configured_supabase(), patch(
            "app.requests.request", return_value=mocked_response(result)
        ) as upstream:
            response = self.client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "password123"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(upstream.call_args.kwargs["headers"]["apikey"], "sb_publishable_test_key")
        self.assertTrue(any("pynexus_access=login-access-token" in c and "HttpOnly" in c for c in response.headers.getlist("Set-Cookie")))
        self.assertTrue(any("pynexus_refresh=login-refresh-token" in c and "HttpOnly" in c for c in response.headers.getlist("Set-Cookie")))

    def test_login_returns_safe_auth_error(self):
        with self.configured_supabase(), patch(
            "app.requests.request",
            return_value=mocked_response({"msg": "Invalid login credentials"}, status=400),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "wrong-password"},
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "The email or password is incorrect.")


    def test_me_returns_account_without_workspace_setup_gate(self):
        profile = {
            "id": "member-1",
            "workspace_id": "workspace-1",
            "user_id": "user-1",
            "full_name": "Test User",
            "email": "test@example.com",
            "matric_number": "2023/1/01234",
            "role": "member",
        }

        def route_request(method, url, **kwargs):
            if url.endswith("/auth/v1/user"):
                return mocked_response({
                    "id": "user-1", "email": "test@example.com",
                    "user_metadata": {"full_name": "Test User"},
                })
            if "/rest/v1/pynexus_members" in url:
                return mocked_response([profile])
            raise AssertionError(f"Unexpected Supabase request: {method} {url}")

        with self.configured_supabase(), patch("app.requests.request", side_effect=route_request):
            self.client.set_cookie("pynexus_access", "valid-access")
            response = self.client.get("/api/me")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["authenticated"])
        self.assertFalse(body["needs_workspace"])
        self.assertEqual(body["user"]["id"], "user-1")
        self.assertEqual(body["member"]["workspace_id"], "workspace-1")

    def test_invite_accept_uses_authenticated_account_and_token_only(self):
        membership = {"ok": True, "project_id": "project-1"}
        with self.configured_supabase(), patch.object(
            server, "current_identity", return_value=({"id": "user-1"}, "user.jwt")
        ), patch.object(server, "sb_request", return_value=membership) as upstream:
            response = self.client.post(
                "/api/invites/accept",
                json={"invite_token": "raw-invite-token"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        args, kwargs = upstream.call_args
        self.assertEqual(args[:3], ("POST", "rpc/pynexus_accept_invite", "user.jwt"))
        self.assertEqual(
            kwargs["payload"],
            {"p_token_hash": hashlib.sha256(b"raw-invite-token").hexdigest()},
        )

    def test_project_invites_have_no_expiry_and_are_project_scoped(self):
        user = {"id": "user-1", "email": "owner@example.com"}
        profile = {
            "id": "member-1", "workspace_id": "workspace-1", "user_id": "user-1",
            "full_name": "Project Owner", "email": "owner@example.com",
            "matric_number": "2023/1/01234", "role": "member",
        }
        project = {"id": "project-1", "workspace_id": "workspace-1", "name": "PyNexus"}
        invite = {
            "id": "invite-1", "project_id": "project-1", "workspace_id": "workspace-1",
            "expires_at": None, "accepted_at": None, "revoked_at": None,
        }
        calls = []

        def fake_sb(method, path, token, **kwargs):
            calls.append((method, path, kwargs))
            if path == "pynexus_members":
                return [profile]
            if path == "pynexus_projects":
                return [project]
            if path == "pynexus_project_members":
                return [{"project_id": "project-1", "user_id": "user-1", "role": "admin"}]
            if path == "pynexus_invites":
                return [invite]
            raise AssertionError(f"Unexpected database request: {method} {path}")

        with self.configured_supabase(), patch.object(
            server, "current_identity", return_value=(user, "user.jwt")
        ), patch.object(server, "sb_request", side_effect=fake_sb), patch.object(
            server, "APP_BASE_URL", "https://pynexus-iota.vercel.app"
        ):
            response = self.client.post(
                "/api/invites",
                json={"project_id": "project-1"},
            )

        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["invite"]["expires_at"], None)
        self.assertFalse(body["expires"])
        self.assertTrue(body["invite_url"].startswith("https://pynexus-iota.vercel.app/join/"))
        insert = [call for call in calls if call[1] == "pynexus_invites"][0]
        self.assertEqual(insert[2]["payload"]["project_id"], "project-1")
        self.assertIsNone(insert[2]["payload"]["expires_at"])


    def test_invalid_project_key_error_is_explained_without_leaking_credentials(self):
        with self.configured_supabase(), patch(
            "app.requests.request",
            return_value=mocked_response({"code": "invalid_api_key", "message": "Invalid API key"}, status=401),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "password123"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("same project", response.get_json()["error"])

    def test_expired_access_token_refreshes_and_rotates_cookies(self):
        refreshed = mocked_response({
            "access_token": "rotated-access",
            "refresh_token": "rotated-refresh",
            "expires_in": 3600,
            "user": {"id": "user-test", "email": "test@example.com", "user_metadata": {}},
        })
        calls = []

        def route_request(method, url, **kwargs):
            calls.append((method, url))
            if url.endswith("/auth/v1/user"):
                return mocked_response({"message": "Invalid JWT"}, status=401)
            if "/auth/v1/token?grant_type=refresh_token" in url:
                return refreshed
            if "/rest/v1/pynexus_members" in url:
                return mocked_response([{
                    "id": "member-test",
                    "workspace_id": "workspace-test",
                    "user_id": "user-test",
                    "full_name": "Test Student",
                    "email": "test@example.com",
                    "matric_number": "2023/1/01234",
                    "role": "member",
                }])
            raise AssertionError(f"Unexpected Supabase request: {method} {url}")

        with self.configured_supabase(), patch("app.requests.request", side_effect=route_request):
            self.client.set_cookie("pynexus_access", "expired-access")
            self.client.set_cookie("pynexus_refresh", "valid-refresh")
            response = self.client.get("/api/me")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["authenticated"])
        self.assertFalse(response.get_json()["needs_workspace"])
        cookies = response.headers.getlist("Set-Cookie")
        self.assertTrue(any("pynexus_access=rotated-access" in cookie for cookie in cookies))
        self.assertTrue(any("pynexus_refresh=rotated-refresh" in cookie for cookie in cookies))
        self.assertEqual(len(calls), 3)

    def test_invalid_refresh_token_clears_stale_cookies(self):
        user_error = mocked_response({"message": "Invalid JWT"}, status=401)
        refresh_error = mocked_response({"message": "Invalid Refresh Token"}, status=400)
        with self.configured_supabase(), patch(
            "app.requests.request", side_effect=[user_error, refresh_error]
        ):
            self.client.set_cookie("pynexus_access", "expired-access")
            self.client.set_cookie("pynexus_refresh", "expired-refresh")
            response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(any("pynexus_access=;" in cookie and "Max-Age=0" in cookie for cookie in response.headers.getlist("Set-Cookie")))
        self.assertTrue(any("pynexus_refresh=;" in cookie and "Max-Age=0" in cookie for cookie in response.headers.getlist("Set-Cookie")))

    def test_network_failure_returns_service_unavailable(self):
        with self.configured_supabase(), patch(
            "app.requests.request", side_effect=requests.ConnectionError("offline")
        ):
            response = self.client.post("/api/auth/signup", json=self.signup_payload())
        self.assertEqual(response.status_code, 503)
        self.assertIn("Could not reach", response.get_json()["error"])

    def test_share_password_uses_hmac_sha256_pepper(self):
        with patch.object(server, "SHARE_PASSWORD_PEPPER", "test-pepper"):
            actual = server.hash_share_password("share-secret")
        expected = hmac.new(b"test-pepper", b"share-secret", hashlib.sha256).hexdigest()
        self.assertEqual(actual, expected)
        self.assertNotEqual(actual, "share-secret")

    def test_share_password_fails_closed_without_pepper(self):
        with patch.object(server, "SHARE_PASSWORD_PEPPER", ""):
            with self.assertRaises(ApiError) as raised:
                server.hash_share_password("share-secret")
        self.assertEqual(raised.exception.status, 503)

    def test_unknown_api_route_returns_json_404(self):
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "That API route does not exist.")


if __name__ == "__main__":
    unittest.main()

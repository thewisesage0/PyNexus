import hashlib
import hmac
import unittest
from unittest.mock import Mock, patch

import requests
import app as server
from app import ApiError, app, hash_token, safe_text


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

    def test_homepage_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PyNexus", response.data)
        self.assertIn(b"SEN GROUP 06", response.data)

    def test_invite_route_renders(self):
        response = self.client.get("/join/sample-token")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"inviteToken", response.data)

    def test_share_shell_renders(self):
        response = self.client.get("/s/sample-token")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"shareToken", response.data)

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
                json={"email": "not-an-email", "password": "password123", "full_name": "Test User"},
            )
        self.assertEqual(response.status_code, 400)
        upstream.assert_not_called()

    def test_signup_rejects_short_password_before_upstream_call(self):
        with self.configured_supabase(), patch("app.requests.request") as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "short", "full_name": "Test User"},
            )
        self.assertEqual(response.status_code, 400)
        upstream.assert_not_called()

    def test_signup_sends_publishable_key_in_apikey_header(self):
        result = {"user": {"id": "user-test", "email": "test@example.com"}}
        with self.configured_supabase(), patch(
            "app.requests.request", return_value=mocked_response(result)
        ) as upstream:
            response = self.client.post(
                "/api/auth/signup",
                json={"email": "TEST@example.com", "password": "password123", "full_name": "Test User"},
            )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.get_json()["confirmation_required"])
        args, kwargs = upstream.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(args[1], "https://pynexus-test.supabase.co/auth/v1/signup")
        self.assertEqual(kwargs["headers"]["apikey"], "sb_publishable_test_key")
        self.assertNotIn("Authorization", kwargs["headers"])
        self.assertEqual(kwargs["json"]["email"], "test@example.com")
        self.assertEqual(kwargs["json"]["data"]["full_name"], "Test User")

    def test_signup_returns_confirmation_instructions_without_session(self):
        result = {"user": {"id": "user-test", "email": "test@example.com"}}
        with self.configured_supabase(), patch(
            "app.requests.request", return_value=mocked_response(result)
        ):
            response = self.client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "password123", "full_name": "Test User"},
            )
        body = response.get_json()
        self.assertEqual(response.status_code, 201)
        self.assertFalse(body["signed_in"])
        self.assertTrue(body["confirmation_required"])
        self.assertIn("verification link", body["message"])

    def test_signup_sets_http_only_session_cookies_when_session_is_returned(self):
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
            response = self.client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "password123", "full_name": "Test User"},
            )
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
        self.assertTrue(any("pynexus_access=login-access-token" in c for c in response.headers.getlist("Set-Cookie")))
        self.assertTrue(any("pynexus_refresh=login-refresh-token" in c for c in response.headers.getlist("Set-Cookie")))

    def test_login_returns_upstream_auth_error(self):
        with self.configured_supabase(), patch(
            "app.requests.request",
            return_value=mocked_response({"msg": "Invalid login credentials"}, status=400),
        ):
            response = self.client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "wrong-password"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Invalid login credentials", response.get_json()["error"])

    def test_network_failure_returns_service_unavailable(self):
        with self.configured_supabase(), patch(
            "app.requests.request", side_effect=requests.ConnectionError("offline")
        ):
            response = self.client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "password123", "full_name": "Test User"},
            )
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

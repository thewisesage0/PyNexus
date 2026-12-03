import hashlib
import unittest

from app import app, hash_token, safe_text, ApiError


class PyNexusSmokeTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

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

    def test_health_endpoint(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(response.get_json()["service"], "PyNexus")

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


if __name__ == "__main__":
    unittest.main()

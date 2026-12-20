import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bfd.auth import check_request, is_loopback  # noqa: E402


class TestAuth(unittest.TestCase):
    T = "s3cret-token"

    def test_no_token_configured_allows(self):
        self.assertEqual(check_request(None, {}, "/")[0], "ok")

    def test_denied_without_credentials(self):
        self.assertEqual(check_request(self.T, {}, "/")[0], "denied")
        self.assertEqual(check_request(self.T, {}, "/?token=wrong")[0], "denied")

    def test_bearer_and_cookie(self):
        self.assertEqual(check_request(self.T, {"Authorization": f"Bearer {self.T}"}, "/api/state")[0], "ok")
        self.assertEqual(check_request(self.T, {"Cookie": f"bfd_token={self.T}"}, "/")[0], "ok")
        self.assertEqual(check_request(self.T, {"Cookie": "bfd_token=nope"}, "/")[0], "denied")

    def test_query_token_sets_cookie_and_strips(self):
        v, clean = check_request(self.T, {}, f"/?token={self.T}")
        self.assertEqual((v, clean), ("set_cookie", "/"))

    def test_loopback(self):
        self.assertTrue(is_loopback("127.0.0.1"))
        self.assertTrue(is_loopback("localhost"))
        self.assertFalse(is_loopback("0.0.0.0"))
        self.assertFalse(is_loopback("192.168.1.5"))


if __name__ == "__main__":
    unittest.main()

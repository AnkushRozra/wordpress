import json
import re
import unittest
from pathlib import Path
from unittest import mock

import requests
import wordpress


def reply(status, body):
    response = requests.Response()
    response.status_code = status
    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    return response


APACHE_404 = reply(404, "<html><title>404 Not Found</title></html>")
ME = reply(200, {"id": 1, "name": "admin"})


def connect(*replies):
    with mock.patch("requests.get", side_effect=replies) as get:
        return wordpress.Connect("http://localhost/wp/", "admin", "pw"), get


class ConnectTest(unittest.TestCase):
    def test_pretty_permalinks(self):
        wp, get = connect(ME)
        self.assertFalse(wp.plain_permalinks)
        self.assertEqual(get.call_args.args[0], "http://localhost/wp/wp-json/wp/v2/users/me")

    def test_falls_back_when_wp_json_is_missing(self):
        wp, _ = connect(APACHE_404, ME)
        with mock.patch("requests.request", return_value=reply(200, [])) as request:
            self.assertEqual(wp.page.fetch_all(), [])
        self.assertEqual(
            request.call_args.args[1], "http://localhost/wp/index.php?rest_route=/wp/v2/pages"
        )

    def test_falls_back_when_wp_json_returns_the_home_page(self):
        wp, _ = connect(reply(200, "<html>Home</html>"), ME)
        self.assertTrue(wp.plain_permalinks)

    def test_api_not_found(self):
        with self.assertRaisesRegex(wordpress.APINotFoundError, "HTTP 404"):
            connect(APACHE_404, APACHE_404)

    def test_login_rejected(self):
        for code, hint in (("rest_not_logged_in", "HTTPS"), ("incorrect_password", "username")):
            with self.subTest(code), self.assertRaisesRegex(wordpress.AuthenticationError, hint):
                connect(reply(401, {"code": code, "message": "No."}))


class MethodsTest(unittest.TestCase):
    def test_readme_examples_exist(self):
        wp, _ = connect(ME)
        readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf8")
        calls = re.findall(r"wp\.(\w+)\.(\w+)\(", readme)
        self.assertTrue(calls)
        for module, method in calls:
            with self.subTest(f"{module}.{method}"):
                self.assertTrue(callable(getattr(getattr(wp, module), method, None)))


if __name__ == "__main__":
    unittest.main()

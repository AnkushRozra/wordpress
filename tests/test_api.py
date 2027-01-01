import inspect
import io
import json
import re
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

import requests
from requests.adapters import HTTPAdapter

import wordpress
from wordpress.base import WPBase

HERE = Path(__file__).parent
SITE = "https://example.com/blog"
# The endpoints and arguments in the official WordPress REST API reference
API = json.loads((HERE / "wordpress_api.json").read_text(encoding="utf8"))
REASONS = {301: "Moved Permanently", 400: "Bad Request", 401: "Unauthorized", 404: "Not Found"}
ME = {"id": 1, "name": "admin"}


def reply(status=200, body=None, headers=None):
    response = requests.Response()
    response.status_code = status
    response.reason = REASONS.get(status, "OK")
    response.headers.update(headers or {})
    response._content = body if isinstance(body, bytes) else b"" if body is None else json.dumps(body).encode()
    return response


class Raw(io.BytesIO):
    """An empty network stream with the parts requests looks at."""

    _original_response = None

    def release_conn(self):
        pass


class Server:
    """Stands in for the network and keeps the requests that were really prepared."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.options = []

    def send(self, adapter, request, **options):
        self.requests.append(request)
        self.options.append(options)
        answer = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(answer, Exception):
            raise answer
        answer.request, answer.url, answer.raw, answer.connection = request, request.url, Raw(), adapter
        return answer

    def __enter__(self):
        self.patch = mock.patch.object(HTTPAdapter, "send", lambda *a, **k: self.send(*a, **k))
        self.patch.start()
        return self

    def __exit__(self, *_):
        self.patch.stop()


def connect(site=SITE, **options):
    with Server(reply(body=ME)):
        return wordpress.Connect(site, "admin", "app-password", **options)


def parts(wp):
    return {name: part for name, part in vars(wp).items() if isinstance(part, WPBase)}


def functions(part):
    """Public functions, without the names used before 1.2."""
    return {
        name: function
        for name, function in inspect.getmembers(part, inspect.ismethod)
        if not name.startswith("_") and function.__name__ == name
    }


def query(request):
    return parse_qsl(urlsplit(request.url).query, keep_blank_values=True)


def body(request):
    return json.loads(request.body) if request.body else None


class EndpointTest(unittest.TestCase):
    """Calls every function and compares the requests with the official reference."""

    IDS = {"item_id": "11", "page_id": "11", "post_id": "11", "media_id": "11", "category_id": "11", "user_id": "11",
           "comment_id": "11", "sidebar_id": "11", "widget_id": "11", "plugin": "11", "revision_id": "22",
           "autosave_id": "22", "uuid": "22", "namespace": "core"}

    def match(self, request):
        """The endpoint of the reference that a request went to."""
        path = urlsplit(request.url).path.replace("/blog/wp-json", "", 1)
        found = [
            endpoint for endpoint in API
            if re.fullmatch(f"{request.method} " + re.sub(r"<\w+>", "[^/]+", endpoint.split(" ")[1]),
                            f"{request.method} {path}") and endpoint.startswith(request.method + " ")
        ]
        # /users/me and /users/<id> both match /users/me
        return min(found, key=lambda endpoint: endpoint.count("<")) if found else None

    def call(self, name, function, extra=()):
        args, kwargs = [], {key: f"v-{key}" for key in extra}
        in_path = name.split(".")[1] not in ("create",) or name.startswith(("application", "rendered"))
        for parameter in inspect.signature(function).parameters.values():
            if parameter.kind is parameter.VAR_KEYWORD:
                continue
            if name == "rendered_block.create" and parameter.name == "name":
                args.append("core")
            elif name == "block_type.fetch" and parameter.name == "item_id":
                args.append("core/paragraph")
            elif parameter.name == "file_path":
                args.append(self.file)
            elif in_path and parameter.name in self.IDS and parameter.default is parameter.empty:
                args.append(self.IDS[parameter.name])
            elif parameter.default is parameter.empty:
                args.append(f"v-{parameter.name}")
            elif parameter.name == "force":
                kwargs["force"] = True
            else:
                kwargs[parameter.name] = f"v-{parameter.name}"
        with Server(reply(body={"id": 1})) as server:
            self.assertEqual(function(*args, **kwargs), {"id": 1})
        self.assertEqual(len(server.requests), 1)
        return server.requests[0]

    def test_every_function_and_every_endpoint(self):
        wp = connect()
        covered = {}
        with tempfile.TemporaryDirectory() as folder:
            self.file = Path(folder) / "photo.jpg"
            self.file.write_bytes(b"image")
            for part_name, part in parts(wp).items():
                for function_name, function in functions(part).items():
                    name = f"{part_name}.{function_name}"
                    if function_name == "fetch_every":
                        continue  # the same endpoint as fetch_all, see PagesTest
                    with self.subTest(name):
                        endpoint = self.match(self.call(name, function))
                        self.assertIsNotNone(endpoint, "not in the reference")
                        self.assertIsNone(covered.get(endpoint), endpoint)
                        covered[endpoint] = name
                        self.check(name, function, endpoint)
        self.assertEqual(set(API) - set(covered), set())

    def check(self, name, function, endpoint):
        """Calls it again with every argument of the reference, and looks at what was sent."""
        rules = API[endpoint]
        signature = inspect.signature(function).parameters
        takes_more = any(p.kind is p.VAR_KEYWORD for p in signature.values())
        known = set(signature) | self.in_address(endpoint)
        if name == "comment.create":
            known |= {"post"}
        extra = [a for a in rules["args"] if a not in known] if takes_more else []
        request = self.call(name, function, extra)
        self.assertEqual(self.match(request), endpoint)
        self.assertEqual(request.headers["Authorization"], "Basic YWRtaW46YXBwLXBhc3N3b3Jk")
        sent = dict(query(request))
        if name == "media.upload":
            fields = re.findall(r'form-data; name="(\w+)"', request.body.decode())
            self.assertEqual(set(fields), set(rules["args"]) | {"file"})
            return
        sent.update(body(request) or {})
        self.assertEqual(set(sent) - set(rules["args"]), set())
        self.assertEqual(set(rules["required"]) - set(sent), set())
        self.assertEqual(set(extra) - set(sent), set())
        for key, value in sent.items():
            # Everything arrives under its own name, besides what the library fills in itself
            if str(value).startswith("v-") and (name, key) != ("comment.create", "post"):
                self.assertEqual(value, f"v-{key}")
        if request.method == "POST":
            self.assertEqual(query(request), [])

    @staticmethod
    def in_address(endpoint):
        """Arguments of the reference that are part of the address."""
        names = set(re.findall(r"<(\w+)>", endpoint))
        if re.search("/(autosaves|revisions)", endpoint):
            return names | {"id", "parent"}
        return names

    def test_kind_of_request(self):
        wp = connect()
        kinds = {"fetch": "GET", "create": "POST", "update": "POST", "upload": "POST", "delete": "DELETE"}
        with tempfile.TemporaryDirectory() as folder:
            self.file = Path(folder) / "photo.jpg"
            self.file.write_bytes(b"image")
            for part_name, part in parts(wp).items():
                for function_name, function in functions(part).items():
                    if function_name != "fetch_every":
                        with self.subTest(f"{part_name}.{function_name}"):
                            request = self.call(f"{part_name}.{function_name}", function)
                            self.assertEqual(request.method, kinds[function_name.split("_")[0]])


class ExactRequestTest(unittest.TestCase):
    def check(self, call, method, path, expected_query=(), expected_body=None, **options):
        wp = connect(**options)
        with Server(reply(body={"id": 1})) as server:
            self.assertEqual(call(wp), {"id": 1})
        request = server.requests[0]
        self.assertEqual(
            (request.method, urlsplit(request.url).path, query(request), body(request)),
            (method, "/blog/wp-json/wp/v2" + path, list(expected_query), expected_body),
        )
        self.assertEqual(server.options[0]["timeout"], 30)
        self.assertIs(server.options[0]["verify"], True)

    def test_functions_of_1_3(self):
        text = {"title": "T", "content": "C", "status": "publish"}
        force = [("force", "true")]
        for part, plural, path in (("page", "pages", "/pages"), ("post", "posts", "/posts")):
            for names in ((f"fetch_all_{plural}", f"create_{part}", f"fetch_{part}", f"delete_{part}"),
                          ("fetch_all", "create", "fetch", "delete")):
                fetch_all, create, fetch, delete = (
                    lambda wp, part=part, name=name: getattr(getattr(wp, part), name) for name in names
                )
                with self.subTest(names):
                    self.check(lambda wp, f=fetch_all: f(wp)(), "GET", path)
                    self.check(lambda wp, f=create: f(wp)(title="T", content="C"), "POST", path, (), text)
                    key = f"{part}_id"
                    self.check(lambda wp, f=fetch, k=key: f(wp)(**{k: 5}), "GET", f"{path}/5")
                    self.check(lambda wp, f=delete, k=key: f(wp)(**{k: 5}), "DELETE", f"{path}/5")
        self.check(lambda wp: wp.category.create_category("N"), "POST", "/categories", (),
                   {"name": "N", "description": ""})
        self.check(lambda wp: wp.category.delete_category(category_id=5), "DELETE", "/categories/5", force)
        self.check(lambda wp: wp.category.fetch_all_categories(), "GET", "/categories")
        self.check(lambda wp: wp.category.fetch_category(category_id=5), "GET", "/categories/5")
        self.check(lambda wp: wp.media.delete_media(media_id=5, force=True), "DELETE", "/media/5", force)
        self.check(lambda wp: wp.media.delete_media(5), "DELETE", "/media/5")
        self.check(lambda wp: wp.media.fetch_all_media(), "GET", "/media")
        self.check(lambda wp: wp.media.fetch_media(media_id=5), "GET", "/media/5")
        self.check(lambda wp: wp.user.create_user("u", "e@x.y", "p"), "POST", "/users", (),
                   {"username": "u", "email": "e@x.y", "password": "p"})
        self.check(lambda wp: wp.user.delete_user(5, 1), "DELETE", "/users/5", [*force, ("reassign", "1")])
        self.check(lambda wp: wp.user.delete_user(5, False), "DELETE", "/users/5", [*force, ("reassign", "false")])
        self.check(lambda wp: wp.user.fetch_all_users(), "GET", "/users")
        self.check(lambda wp: wp.user.fetch_user(user_id=5), "GET", "/users/5")
        self.check(lambda wp: wp.comment.create_comment(5, "Hi"), "POST", "/comments", (), {"post": 5, "content": "Hi"})
        self.check(lambda wp: wp.comment.delete_comment(comment_id=5), "DELETE", "/comments/5")
        self.check(lambda wp: wp.comment.fetch_all_comments(), "GET", "/comments")
        self.check(lambda wp: wp.comment.fetch_comment(comment_id=5), "GET", "/comments/5")

    def test_lists_and_true_or_false(self):
        self.check(lambda wp: wp.post.fetch_all(tags=[1, 2], sticky=True, search=None), "GET", "/posts",
                   [("tags[]", "1"), ("tags[]", "2"), ("sticky", "true")])
        self.check(lambda wp: wp.post.update(5, tags=[1, 2], sticky=False, date=None), "POST", "/posts/5", (),
                   {"tags": [1, 2], "sticky": False, "date": None})

    def test_special_functions(self):
        self.check(lambda wp: wp.page.delete(5, force=True), "DELETE", "/pages/5", [("force", "true")])
        self.check(lambda wp: wp.page.delete_revision(5, 6), "DELETE", "/pages/5/revisions/6", [("force", "true")])
        self.check(lambda wp: wp.template.fetch("theme//home"), "GET", "/templates/theme//home")
        self.check(lambda wp: wp.plugin.update("akismet/akismet", "active"), "POST", "/plugins/akismet/akismet", (),
                   {"status": "active"})
        self.check(lambda wp: wp.block_type.fetch("core/paragraph"), "GET", "/block-types/core/paragraph")
        self.check(lambda wp: wp.rendered_block.create("core/archives", {"a": True}), "POST",
                   "/block-renderer/core/archives", (), {"context": "edit", "attributes": {"a": True}})
        self.check(lambda wp: wp.sidebar.update("sidebar-1", ["block-2"]), "POST", "/sidebars/sidebar-1", (),
                   {"widgets": ["block-2"]})
        self.check(lambda wp: wp.content("books").create("T"), "POST", "/books", (),
                   {"title": "T", "content": "", "status": "publish"})

    def test_own_endpoints(self):
        wp = connect()
        with Server(reply(body=[])) as server:
            wp.request("get", "wc/v3/products", params={"per_page": 5})
            wp.request("POST", "/wp-json/wc/v3/products", data={"name": "N"})
            wp.content("books", "shop/v1").fetch(5)
        self.assertEqual([(r.method, r.url.replace(SITE, "")) for r in server.requests], [
            ("GET", "/wp-json/wc/v3/products?per_page=5"), ("POST", "/wp-json/wc/v3/products"),
            ("GET", "/wp-json/shop/v1/books/5")])
        with self.assertRaises(ValueError):
            wp.request("GET", "/wc/v3/products?per_page=5")

    def test_plain_permalinks(self):
        with Server(reply(404, b"<html>"), reply(body=ME)):
            wp = wordpress.Connect(SITE, "admin", "pw")
        with Server(reply(body=[])) as server:
            wp.post.fetch_all(tags=[1], search="a&b")
            wp.template.fetch("my theme//home")
        self.assertEqual(urlsplit(server.requests[0].url).path, "/blog/index.php")
        self.assertEqual(query(server.requests[0]),
                         [("rest_route", "/wp/v2/posts"), ("tags[]", "1"), ("search", "a&b")])
        self.assertEqual(query(server.requests[1]), [("rest_route", "/wp/v2/templates/my theme//home")])

    def test_upload(self):
        wp = connect()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "foto é.jpg"
            path.write_bytes(b"image bytes")
            with Server(reply(201, {"id": 1})) as server:
                self.assertEqual(wp.media.upload_media(file_path=str(path)), {"id": 1})
                wp.media.upload(path, alt_text="A photo", post=5, meta={"color": "red"})
            with self.assertRaises(FileNotFoundError):
                wp.media.upload(Path(folder) / "missing.jpg")
        first, second = server.requests
        self.assertEqual((first.method, first.url), ("POST", f"{SITE}/wp-json/wp/v2/media"))
        self.assertIn("multipart/form-data", first.headers["Content-Type"])
        self.assertIn('name="file"; filename="foto é.jpg"'.encode(), first.body)
        self.assertIn(b"image bytes", first.body)
        # The folders on your computer are not sent
        self.assertNotIn(Path(folder).name.encode(), first.body + str(first.headers).encode())
        for field, value in (("alt_text", "A photo"), ("post", "5"), ("meta[color]", "red")):
            self.assertRegex(second.body.decode(), rf'name="{re.escape(field)}"\r\n\r\n{value}\r\n')

    def test_wrong_ids_are_not_sent(self):
        wp = connect()
        with Server(reply(body={})) as server:
            for value in ("", None, True, "..", "1/../../users/1", "5?force=true", "5#"):
                with self.subTest(value), self.assertRaises(ValueError):
                    wp.page.delete(value)
            for value in ("../users/1", "a/../b", "/home", "home/"):
                with self.subTest(value), self.assertRaises(ValueError):
                    wp.template.delete(value)
            with self.assertRaises(ValueError):
                wp.application_password.delete(1, None)
            with self.assertRaises(ValueError):
                wp.application_password.delete(1, "")
        self.assertEqual(server.requests, [])


class PagesTest(unittest.TestCase):
    def test_goes_through_all_pages(self):
        pages = [reply(body=[{"id": n}], headers={"X-WP-TotalPages": "3"}) for n in (1, 2, 3)]
        wp = connect()
        with Server(*pages) as server:
            self.assertEqual([post["id"] for post in wp.post.fetch_every(search="x")], [1, 2, 3])
        self.assertEqual([dict(query(r)) for r in server.requests],
                         [{"search": "x", "per_page": "100", "page": str(n)} for n in (1, 2, 3)])

    def test_without_the_header(self):
        with Server(reply(body=[1, 2]), reply(body=[3])) as server:
            self.assertEqual(list(connect_quietly().tag.fetch_every(per_page=2)), [1, 2, 3])
        self.assertEqual(len(server.requests), 2)
        with Server(reply(body=[])):
            self.assertEqual(list(connect_quietly().tag.fetch_every()), [])

    def test_failure_does_not_look_like_the_end(self):
        wp = connect()
        with Server(reply(body=[1], headers={"X-WP-TotalPages": "2"}), reply(500)):
            with self.assertRaises(wordpress.WordPressError):
                list(wp.post.fetch_every())
        with self.assertRaises(ValueError):
            list(wp.post.fetch_every(page=2))


def connect_quietly():
    """Connects without using up an answer of the surrounding Server."""
    with mock.patch.object(wordpress.Connect, "_authenticate", return_value=False):
        return wordpress.Connect(SITE, "admin", "pw")


class AnswerTest(unittest.TestCase):
    ERROR = {"code": "rest_invalid_param", "message": "Invalid parameter(s): status",
             "data": {"status": 400, "params": {"status": "status is not one of publish, draft."}}}

    def test_failure_is_logged_and_none(self):
        wp = connect()
        with Server(reply(400, self.ERROR)), self.assertLogs("wordpress", "ERROR") as logs:
            self.assertIsNone(wp.post.create("T", "C", status="x"))
        self.assertIn("status is not one of publish, draft.", logs.output[0])
        self.assertIn("rest_invalid_param, HTTP 400", logs.output[0])

    def test_failure_can_raise(self):
        wp = connect(raise_errors=True)
        with Server(reply(400, self.ERROR)), self.assertRaises(wordpress.WordPressError) as caught:
            wp.content("books").create("T", "C")
        self.assertEqual((caught.exception.status_code, caught.exception.code), (400, "rest_invalid_param"))
        with Server(reply(401, {"code": "rest_cannot_create", "message": "Sorry"})):
            with self.assertRaises(wordpress.AuthenticationError):
                wp.tag.create("T")

    def test_other_problems(self):
        wp = connect(raise_errors=True)
        for answer in (requests.ReadTimeout("x"), reply(200, b"<html>"), reply(500, b"<html>"),
                       reply(301, headers={"Location": "https://www.example.com/x"})):
            with self.subTest(answer), Server(answer) as server, self.assertRaises(wordpress.WordPressError):
                wp.post.create("T", "C")
            self.assertEqual(len(server.requests), 1)

    def test_passwords_stay_out_of_messages(self):
        wp = connect()
        for answer in (requests.ConnectionError("https://example.com/?password=secret"), reply(404, b"secret")):
            with Server(answer), self.assertLogs("wordpress") as logs:
                wp.post.fetch(5, password="secret")
                wp.user.create("u", "e@x.y", "secret")
            self.assertNotIn("secret", "".join(logs.output))

    def test_importing_does_not_change_logging(self):
        for path in Path(wordpress.__file__).parent.glob("*.py"):
            source = path.read_text(encoding="utf8")
            self.assertNotIn("basicConfig", source)
            self.assertNotIn("print(", source)

    def test_old_module(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            from wordpress.wordpress_old import Connect, Page
        self.assertTrue(any(w.category is DeprecationWarning for w in caught))
        self.assertIs(Connect, wordpress.Connect)
        with Server(reply(body=[])):
            self.assertEqual(Page(SITE, ("admin", "pw")).fetch_all_pages(), [])


class AddressTest(unittest.TestCase):
    def test_moves_to_https_with_the_site(self):
        moved = reply(301, headers={"Location": "https://example.com/blog/wp-json/wp/v2/users/me"})
        with Server(moved, reply(body=ME)) as server, self.assertWarnsRegex(UserWarning, "unprotected"):
            wp = wordpress.Connect("http://example.com/blog", "admin", "pw")
        self.assertEqual(len(server.requests), 2)
        self.assertEqual(wp.base_url, SITE)
        with Server(reply(201, {"id": 1})) as server:
            wp.post.create("T", "C")
        self.assertEqual(server.requests[0].url, f"{SITE}/wp-json/wp/v2/posts")

    def test_other_address(self):
        moved = reply(301, headers={"Location": "https://www.example.com/blog/wp-json/wp/v2/users/me"})
        refused = reply(401, {"code": "rest_not_logged_in", "message": "No."})
        with Server(moved, refused) as server:
            with self.assertRaisesRegex(wordpress.AuthenticationError, "https://www.example.com/blog"):
                wordpress.Connect(SITE, "admin", "pw")
        self.assertNotIn("Authorization", server.requests[1].headers)

    def test_http_and_missing_scheme(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            connect("http://localhost:8080/wp")
            self.assertEqual(connect("example.com/").base_url, "https://example.com")

    def test_unreachable(self):
        with Server(requests.ConnectTimeout("x")), self.assertRaises(wordpress.SiteUnreachableError) as caught:
            wordpress.Connect(SITE, "admin", "pw")
        # Earlier versions let the error of requests through
        self.assertIsInstance(caught.exception, requests.RequestException)
        self.assertIsNone(caught.exception.status_code)


class ReadmeTest(unittest.TestCase):
    README = (HERE.parent / "README.md").read_text(encoding="utf8")

    def test_lists_exactly_the_functions_that_exist(self):
        table = self.README.split("## Everything it covers", 1)[1].split("\n## ", 1)[0]
        groups = {name: set(re.findall(r"`(\w+)`", names))
                  for name, names in re.findall(r"^- \*\*(.+?)\*\*: (.*)$", table, re.M)}
        listed = {}
        for part, names in re.findall(r"^\| `wp\.(\w+)` \| .*? \| (.*) \|$", table, re.M):
            listed[part] = set(re.findall(r"`(\w+)`", names))
            for group in re.findall(r"\*\*(.+?)\*\*", names):
                listed[part] |= groups[group]
        exist = {name: set(functions(part)) for name, part in parts(connect()).items()}
        self.maxDiff = None
        self.assertEqual(listed, exist)

    def test_examples_run(self):
        blocks = re.findall(r"```python\n(.*?)```", self.README, re.S)
        self.assertGreater(len(blocks), 8)
        item = {"id": 1, "title": {"rendered": "x"}, "name": "x", "link": "x", "rest_base": "x", "url": "x"}

        class Any(Server):
            def send(self, adapter, request, **options):
                path = urlsplit(request.url).path
                single = request.method != "GET" or re.search(r"/(\d+|me|settings)$", path)
                self.replies = [reply(body=item if single else [item])]
                return super().send(adapter, request, **options)

        names = {}
        image = mock.patch("wordpress.wordpress.open_upload", return_value=("image.jpg", io.BytesIO(b"x")))
        with Any() as server, mock.patch("builtins.print"), image:
            for block in blocks:
                with self.subTest(block):
                    exec(compile(block, "README", "exec"), names)
        self.assertGreater(len(server.requests), 20)


if __name__ == "__main__":
    unittest.main()

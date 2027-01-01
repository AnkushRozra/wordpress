import warnings
from urllib.parse import urlsplit

import requests

from .base import (
    APINotFoundError,
    AuthenticationError,
    Deleted,
    Paged,
    Revised,
    SiteUnreachableError,
    WordPressError,
    WPBase,
    _build_url,
    open_upload,
)
from .resources import PARTS, Content

__all__ = [
    "APINotFoundError",
    "AuthenticationError",
    "Category",
    "Comment",
    "Connect",
    "Media",
    "Page",
    "Post",
    "SiteUnreachableError",
    "User",
    "WPBase",
    "WordPressError",
]


class Page(Paged, Revised):
    path = "/wp-json/wp/v2/pages"

    def create(self, title, content, status="publish", **fields):
        """Creates a page. Other fields such as parent, slug and template work too."""
        data = {"title": title, "content": content, "status": status, **fields}
        return self._make_request("POST", self.path, data=data)

    def update(self, page_id, **fields):
        """Changes only the fields you pass, such as title or content."""
        return self._make_request("POST", self._item(page_id), data=fields)

    def delete(self, page_id, force=False):
        """Moves a page to the trash, or deletes it permanently with force=True."""
        return self._make_request("DELETE", self._item(page_id), params={"force": True} if force else None)

    def fetch(self, page_id, **options):
        """Fetches a specific page by ID."""
        return self._make_request("GET", self._item(page_id), params=options)

    # Names used before 1.2
    fetch_all_pages = Paged.fetch_all
    fetch_page = fetch
    create_page = create
    delete_page = delete


class Post(Paged, Revised):
    path = "/wp-json/wp/v2/posts"

    def create(self, title, content, status="publish", **fields):
        """Creates a post. Other fields such as categories, tags and featured_media work too."""
        data = {"title": title, "content": content, "status": status, **fields}
        return self._make_request("POST", self.path, data=data)

    def update(self, post_id, **fields):
        """Changes only the fields you pass, such as title or content."""
        return self._make_request("POST", self._item(post_id), data=fields)

    def delete(self, post_id, force=False):
        """Moves a post to the trash, or deletes it permanently with force=True."""
        return self._make_request("DELETE", self._item(post_id), params={"force": True} if force else None)

    def fetch(self, post_id, **options):
        """Fetches a specific post by ID."""
        return self._make_request("GET", self._item(post_id), params=options)

    # Names used before 1.2
    fetch_all_posts = Paged.fetch_all
    fetch_post = fetch
    create_post = create
    delete_post = delete


class Media(Paged):
    path = "/wp-json/wp/v2/media"

    def upload(self, file_path, **fields):
        """Uploads a file. Fields such as title, alt_text, caption and post work too."""
        name, file = open_upload(file_path)
        with file:
            return self._make_request("POST", self.path, data=fields, files={"file": (name, file)})

    def update(self, media_id, **fields):
        """Changes only the fields you pass, such as alt_text."""
        return self._make_request("POST", self._item(media_id), data=fields)

    def delete(self, media_id, force=False):
        """Deletes a media item by ID.

        Most sites have no trash for media and refuse this unless force=True,
        which deletes the file permanently.
        """
        return self._make_request("DELETE", self._item(media_id), params={"force": True} if force else None)

    def fetch(self, media_id, **options):
        """Fetches a specific media item by ID."""
        return self._make_request("GET", self._item(media_id), params=options)

    # Names used before 1.2
    fetch_all_media = Paged.fetch_all
    fetch_media = fetch
    upload_media = upload
    delete_media = delete


class Category(Paged, Deleted):
    path = "/wp-json/wp/v2/categories"

    def create(self, name, description="", **fields):
        """Creates a category. Other fields: slug, parent, meta."""
        data = {"name": name, "description": description, **fields}
        return self._make_request("POST", self.path, data=data)

    def update(self, category_id, **fields):
        """Changes only the fields you pass, such as name."""
        return self._make_request("POST", self._item(category_id), data=fields)

    def delete(self, category_id):
        """Permanently deletes a category by ID. Categories have no trash."""
        return self._delete(category_id, True)

    def fetch(self, category_id, **options):
        """Fetches a specific category by ID."""
        return self._make_request("GET", self._item(category_id), params=options)

    # Names used before 1.2
    fetch_all_categories = Paged.fetch_all
    fetch_category = fetch
    create_category = create
    delete_category = delete


class User(Paged):
    path = "/wp-json/wp/v2/users"

    def create(self, username, email, password, **fields):
        """Creates a user. Other fields such as name and roles=["editor"] work too."""
        data = {"username": username, "email": email, "password": password, **fields}
        return self._make_request("POST", self.path, data=data)

    def update(self, user_id, **fields):
        """Changes only the fields you pass, such as name or roles."""
        return self._make_request("POST", self._item(user_id), data=fields)

    def delete(self, user_id, reassign):
        """Permanently deletes a user by ID.

        reassign is the ID of the user who takes over their posts. Pass False to
        delete the posts too.
        """
        return self._make_request("DELETE", self._item(user_id), params={"force": True, "reassign": reassign})

    def fetch(self, user_id, **options):
        """Fetches a specific user by ID."""
        return self._make_request("GET", self._item(user_id), params=options)

    def fetch_me(self, **options):
        """Fetches the user you are logged in as."""
        return self.fetch("me", **options)

    def update_me(self, **fields):
        return self.update("me", **fields)

    def delete_me(self, reassign):
        """Permanently deletes the user you are logged in as. reassign works as in delete."""
        return self.delete("me", reassign)

    # Names used before 1.2
    fetch_all_users = Paged.fetch_all
    fetch_user = fetch
    create_user = create
    delete_user = delete


class Comment(Paged):
    path = "/wp-json/wp/v2/comments"

    def create(self, post_id, content, **fields):
        """Creates a comment. Other fields such as parent and author_name work too."""
        return self._make_request("POST", self.path, data={"post": post_id, "content": content, **fields})

    def update(self, comment_id, **fields):
        """Changes only the fields you pass, such as content or status="approved"."""
        return self._make_request("POST", self._item(comment_id), data=fields)

    def delete(self, comment_id, force=False, **options):
        """Moves a comment to the trash, or deletes it permanently with force=True."""
        if force:
            options["force"] = True
        return self._make_request("DELETE", self._item(comment_id), params=options)

    def fetch(self, comment_id, **options):
        """Fetches a specific comment by ID."""
        return self._make_request("GET", self._item(comment_id), params=options)

    # Names used before 1.2
    fetch_all_comments = Paged.fetch_all
    fetch_comment = fetch
    create_comment = create
    delete_comment = delete


def _is_local(host):
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith((".localhost", ".local", ".test"))


class Connect:
    """A WordPress site.

    username and password: use an application password, not your normal password.
    timeout: seconds to wait for an answer.
    raise_errors: raise WordPressError when a request fails, instead of logging it.
    """

    def __init__(self, site_url, username, password, timeout=30, raise_errors=False):
        site_url = str(site_url).strip().rstrip("/")
        self.base_url = site_url if "://" in site_url else f"https://{site_url}"
        address = urlsplit(self.base_url)
        if address.scheme == "http" and not _is_local(address.hostname or ""):
            warnings.warn(
                "This site address starts with http://, so your password is sent unprotected. Use https://.",
                stacklevel=2,
            )
        self.auth = (username, password)
        self.timeout = timeout
        self.raise_errors = raise_errors
        self.plain_permalinks = self._authenticate()
        # Initialize modules
        args = (self.base_url, self.auth, self.plain_permalinks, timeout, raise_errors)
        self.page = Page(*args)
        self.post = Post(*args)
        self.media = Media(*args)
        self.category = Category(*args)
        self.user = User(*args)
        self.comment = Comment(*args)
        for name, part in PARTS.items():
            setattr(self, name, part(*args))

    def content(self, rest_base, namespace="wp/v2"):
        """A custom post type, with the same functions as wp.block.

        rest_base and rest_namespace are in wp.post_type.fetch_all().
        """
        part = Content(self.base_url, self.auth, self.plain_permalinks, self.timeout, self.raise_errors)
        part.path = f"/wp-json/{part._id(namespace, True)}/{part._id(rest_base)}"
        return part

    def request(self, method, endpoint, params=None, data=None):
        """Calls any other endpoint of the site, such as /wc/v3/products of a plugin."""
        if "?" in endpoint:
            raise ValueError("Pass what comes after the ? as params")
        endpoint = "/" + endpoint.lstrip("/")
        if not endpoint.startswith("/wp-json/"):
            endpoint = f"/wp-json{endpoint}"
        return self.page._make_request(method.upper(), endpoint, params=params, data=data)

    def _authenticate(self):
        """Checks the login. Returns True if the site needs index.php?rest_route= URLs."""
        tried = []
        for plain_permalinks in (False, True):
            url = _build_url(self.base_url, "/wp-json/wp/v2/users/me", plain_permalinks)
            try:
                response = requests.get(url, auth=self.auth, timeout=self.timeout)
            except requests.RequestException as e:
                raise SiteUnreachableError(
                    f"{self.base_url} did not answer: {type(e).__name__}"
                ) from e
            try:
                body = response.json()
            except ValueError:
                body = None
            moved_to = self._follow_move(url, response)
            if isinstance(body, dict) and response.status_code == 200 and "id" in body and not moved_to:
                return plain_permalinks
            if isinstance(body, dict) and ("code" in body or moved_to):
                if moved_to:
                    message = (
                        f"Authentication failed: the site redirects to {moved_to}, and your login is not "
                        "sent to another address. Use that address as site_url"
                    )
                else:
                    message = self._login_error(response.status_code, body)
                raise AuthenticationError(message, response.status_code, body.get("code"), response)
            # Not an answer from WordPress's REST API, e.g. the web server's own 404 page
            tried.append(f"{url} (HTTP {response.status_code})")
        raise APINotFoundError(
            "WordPress REST API not found. Check that site_url is the address of your "
            "WordPress site and that nothing is blocking its REST API. Tried: " + ", ".join(tried)
        )

    def _follow_move(self, url, response):
        """Uses the new address when the same site redirects, for example to https.

        Otherwise every create or update would be redirected and get lost. Returns
        the address if the site redirects to somewhere else.
        """
        ending = url[len(self.base_url):]
        if not response.history or not response.url.endswith(ending):
            return None
        new = response.url[: -len(ending)]
        if requests.Session().should_strip_auth(self.base_url, new):  # requests did not send the login along
            return new
        self.base_url = new
        return None

    @staticmethod
    def _login_error(status_code, body):
        message = f"Authentication failed: {body.get('message')} ({body['code']}, HTTP {status_code})"
        if body["code"] == "rest_not_logged_in":
            message += (
                ". Check the username, and use an application password "
                "(Users > Profile > Application Passwords), not your normal password. They only "
                "work over HTTPS, or on a local site with WP_ENVIRONMENT_TYPE set to 'local' in "
                "wp-config.php. If both are right, your web server may be removing the "
                "Authorization header"
            )
        elif body["code"] in ("incorrect_password", "invalid_username", "invalid_email"):
            message += (
                ". Check the username, and use an application password "
                "(Users > Profile > Application Passwords), not your normal password"
            )
        return message

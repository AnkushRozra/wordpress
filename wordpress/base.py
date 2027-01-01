import logging
import os
import re
from urllib.parse import quote, urlsplit

import requests

logger = logging.getLogger("wordpress")
logger.addHandler(logging.NullHandler())


class WordPressError(Exception):
    """A request to WordPress failed.

    status_code is the HTTP status, or None when there was no answer at all.
    code is WordPress's own error code, such as "rest_post_invalid_id".
    response is the requests.Response, or None.
    """

    def __init__(self, message, status_code=None, code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.response = response


class AuthenticationError(WordPressError):
    """WordPress answered, but did not accept the login."""


class APINotFoundError(WordPressError):
    """No WordPress REST API was found at the site URL."""


class SiteUnreachableError(WordPressError, requests.ConnectionError):
    """The site did not answer."""


def _build_url(base_url, endpoint, plain_permalinks=False):
    """Returns the full URL for an endpoint such as /wp-json/wp/v2/pages.

    /wp-json only works when the site uses pretty permalinks and the web server
    rewrites URLs. index.php?rest_route= works without either.
    """
    if plain_permalinks:
        return f"{base_url}/index.php?rest_route={endpoint[len('/wp-json'):]}"
    return f"{base_url}{endpoint}"


def flatten(values):
    """Writes lists and dicts the way PHP reads them: tags[]=1&tags[]=2&meta[color]=red."""
    pairs = []
    for key, value in (values or {}).items():
        if value is None:
            continue
        if isinstance(value, dict):
            pairs += flatten({f"{key}[{name}]": item for name, item in value.items()})
        elif isinstance(value, (list, tuple, set)):
            pairs += [(f"{key}[]", _text(item)) for item in value]
        else:
            pairs.append((key, _text(value)))
    return pairs


def _text(value):
    return str(value).lower() if isinstance(value, bool) else value


class WPBase:
    path = None  # such as /wp-json/wp/v2/pages
    slashes_in_id = False  # templates, plugins and block types have IDs such as core/paragraph

    def __init__(self, site_url, auth, plain_permalinks=False, timeout=30, raise_errors=False):
        self.base_url = site_url.rstrip("/")
        self.auth = auth
        self.plain_permalinks = plain_permalinks
        self.timeout = timeout
        self.raise_errors = raise_errors

    def _id(self, value, slashes=None):
        """Checks and escapes one ID, so that it can not point at something else."""
        text = str(value)
        parts = text.split("/") if (self.slashes_in_id if slashes is None else slashes) else [text]
        wrong = not parts[0] or not parts[-1] or value is None or isinstance(value, bool)
        if wrong or any(part in (".", "..") or re.search(r'[/\\?#:<>*"|\x00-\x1f]', part) for part in parts):
            raise ValueError(f"{value!r} is not a valid ID")
        return quote(text, safe="/")

    def _send(self, method, endpoint, data=None, files=None, headers=None, params=None):
        """Returns the response and its JSON, or raises WordPressError."""
        name = f"{method} {endpoint[len('/wp-json'):]}"
        body = {"data": flatten(data), "files": files} if files else {"json": data}
        try:
            response = requests.request(
                method,
                _build_url(self.base_url, endpoint, self.plain_permalinks),
                headers=headers,
                params=flatten(params) or None,
                auth=self.auth,
                timeout=self.timeout,
                allow_redirects=method == "GET",  # following one would turn a POST into a GET
                **body,
            )
        except requests.RequestException as e:
            # The original error can show the whole URL, so only its kind is kept
            raise SiteUnreachableError(f"{name} failed: {type(e).__name__}") from None
        status = response.status_code
        if 300 <= status < 400:
            target = urlsplit(response.headers.get("Location", ""))
            where = f"{target.scheme}://{target.netloc}" if target.netloc else "another page"
            raise WordPressError(f"{name} failed: the site redirects to {where} (HTTP {status})", status, None, response)
        try:
            answer = response.json()
        except ValueError:
            answer = None
            if status < 300:
                raise WordPressError(f"{name} did not return JSON (HTTP {status})", status, None, response) from None
        if status >= 400:
            details = answer if isinstance(answer, dict) else {}
            reason = details.get("message") or response.reason or "no details"
            extra = details.get("data")
            fields = extra.get("params") if isinstance(extra, dict) else None
            if isinstance(fields, dict):
                reason += f" {'; '.join(str(text) for text in fields.values())}"
            error = AuthenticationError if status == 401 else WordPressError
            code = details.get("code")
            raise error(f"{name} failed: {reason} ({f'{code}, ' if code else ''}HTTP {status})", status, code, response)
        return response, answer

    def _make_request(self, method, endpoint, data=None, files=None, headers=None, params=None):
        """Returns WordPress's answer. When the request failed, logs the reason and
        returns None, or raises WordPressError if raise_errors is on.
        """
        try:
            return self._send(method, endpoint, data, files, headers, params)[1]
        except WordPressError as e:
            if self.raise_errors:
                raise
            logger.error("%s", e)
            return None

    def _item(self, item_id, rest=""):
        return f"{self.path}/{self._id(item_id)}{rest}"


class Listed(WPBase):
    def fetch_all(self, **filters):
        """Fetches one list. Every filter of the WordPress REST API reference works."""
        return self._make_request("GET", self.path, params=filters)


class Paged(Listed):
    def fetch_all(self, **filters):
        """Fetches one page of the list: 10 items, unless you pass per_page (up to 100).

        Pass page=2 for the next ones, or use fetch_every. Every filter of the
        WordPress REST API reference works, such as search="news".
        """
        return super().fetch_all(**filters)

    def fetch_every(self, per_page=100, **filters):
        """Goes through all pages of the list, one item at a time.

        Raises WordPressError if a page fails, so a failure never looks like the end.
        """
        if "page" in filters or "offset" in filters:
            raise ValueError("fetch_every always starts at the beginning. Use fetch_all for page and offset")
        page = 1
        while True:
            response, items = self._send("GET", self.path, params={**filters, "per_page": per_page, "page": page})
            yield from items
            pages = response.headers.get("X-WP-TotalPages")
            if not items or (page >= int(pages) if pages else len(items) < per_page):
                return
            page += 1


class Fetched(WPBase):
    def fetch(self, item_id, **options):
        """Fetches one item. Options such as context="edit" work as in the reference."""
        return self._make_request("GET", self._item(item_id), params=options)


class Updated(WPBase):
    def update(self, item_id, **fields):
        """Changes only the fields you pass."""
        return self._make_request("POST", self._item(item_id), data=fields)


class Trashed(WPBase):
    def delete(self, item_id, force=False):
        """Moves an item to the trash, or deletes it permanently with force=True."""
        return self._delete(item_id, force)

    def _delete(self, item_id, force, **params):
        if force:
            params["force"] = True
        return self._make_request("DELETE", self._item(item_id), params=params)


class Deleted(Trashed):
    def delete(self, item_id):
        """Permanently deletes an item. WordPress has no trash for these."""
        return self._delete(item_id, True)


class Autosaved(WPBase):
    def fetch_autosaves(self, item_id, **options):
        return self._make_request("GET", self._item(item_id, "/autosaves"), params=options)

    def fetch_autosave(self, item_id, autosave_id, **options):
        return self._make_request(
            "GET", self._item(item_id, f"/autosaves/{self._id(autosave_id, False)}"), params=options
        )

    def create_autosave(self, item_id, **fields):
        """Saves changes without publishing them."""
        return self._make_request("POST", self._item(item_id, "/autosaves"), data=fields)


class Revised(Autosaved):
    def fetch_revisions(self, item_id, **filters):
        """Fetches the earlier versions of an item."""
        return self._make_request("GET", self._item(item_id, "/revisions"), params=filters)

    def fetch_revision(self, item_id, revision_id, **options):
        return self._make_request(
            "GET", self._item(item_id, f"/revisions/{self._id(revision_id, False)}"), params=options
        )

    def delete_revision(self, item_id, revision_id):
        """Permanently deletes one earlier version."""
        return self._make_request(
            "DELETE", self._item(item_id, f"/revisions/{self._id(revision_id, False)}"), params={"force": True}
        )


def open_upload(file_path):
    """The name and content of a file, without the folders on your computer."""
    return os.path.basename(os.fspath(file_path)), open(file_path, "rb")

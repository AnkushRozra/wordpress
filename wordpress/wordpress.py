import requests
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


class AuthenticationError(Exception):
    """WordPress answered, but did not accept the login."""


class APINotFoundError(Exception):
    """No WordPress REST API was found at the site URL."""


def _build_url(base_url, endpoint, plain_permalinks=False):
    """Returns the full URL for an endpoint such as /wp-json/wp/v2/pages.

    /wp-json only works when the site uses pretty permalinks and the web server
    rewrites URLs. index.php?rest_route= works without either.
    """
    if plain_permalinks:
        return f"{base_url}/index.php?rest_route={endpoint[len('/wp-json'):]}"
    return f"{base_url}{endpoint}"


class WPBase:
    def __init__(self, site_url, auth, plain_permalinks=False):
        self.base_url = site_url.rstrip("/")
        self.auth = auth
        self.plain_permalinks = plain_permalinks

    def _make_request(self, method, endpoint, data=None, files=None, headers=None, params=None):
        url = _build_url(self.base_url, endpoint, self.plain_permalinks)
        try:
            response = requests.request(
                method, url, json=data, files=files, headers=headers, params=params, auth=self.auth
            )
            if response.status_code in [200, 201]:
                return response.json()
            logging.error(f"Request failed: {response.status_code}, {response.text}")
            return None
        except Exception as e:
            logging.exception(f"Error during request to {url}: {e}")
            return None


class Page(WPBase):
    def fetch_all(self):
        """Fetches all pages."""
        return self._make_request("GET", "/wp-json/wp/v2/pages")

    def create(self, title, content, status="publish"):
        """Creates a new page."""
        data = {"title": title, "content": content, "status": status}
        return self._make_request("POST", "/wp-json/wp/v2/pages", data=data)

    def delete(self, page_id):
        """Deletes a page by ID."""
        return self._make_request("DELETE", f"/wp-json/wp/v2/pages/{page_id}")

    def fetch(self, page_id):
        """Fetches a specific page by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/pages/{page_id}")

    # Names used before 1.2
    fetch_all_pages = fetch_all
    fetch_page = fetch
    create_page = create
    delete_page = delete


class Post(WPBase):
    def fetch_all(self):
        """Fetches all posts."""
        return self._make_request("GET", "/wp-json/wp/v2/posts")

    def create(self, title, content, status="publish"):
        """Creates a new post."""
        data = {"title": title, "content": content, "status": status}
        return self._make_request("POST", "/wp-json/wp/v2/posts", data=data)

    def delete(self, post_id):
        """Deletes a post by ID."""
        return self._make_request("DELETE", f"/wp-json/wp/v2/posts/{post_id}")

    def fetch(self, post_id):
        """Fetches a specific post by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/posts/{post_id}")

    # Names used before 1.2
    fetch_all_posts = fetch_all
    fetch_post = fetch
    create_post = create
    delete_post = delete


class Media(WPBase):
    def fetch_all(self):
        """Fetches all media items."""
        return self._make_request("GET", "/wp-json/wp/v2/media")

    def upload(self, file_path):
        """Uploads media to WordPress."""
        headers = {"Content-Disposition": f"attachment; filename={file_path}"}
        with open(file_path, "rb") as file:
            files = {"file": file}
            return self._make_request("POST", "/wp-json/wp/v2/media", files=files, headers=headers)

    def delete(self, media_id, force=False):
        """Deletes a media item by ID.

        Most sites have no trash for media and refuse this unless force=True,
        which deletes the file permanently.
        """
        params = {"force": "true"} if force else None
        return self._make_request("DELETE", f"/wp-json/wp/v2/media/{media_id}", params=params)

    def fetch(self, media_id):
        """Fetches a specific media item by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/media/{media_id}")

    # Names used before 1.2
    fetch_all_media = fetch_all
    fetch_media = fetch
    upload_media = upload
    delete_media = delete


class Category(WPBase):
    def fetch_all(self):
        """Fetches all categories."""
        return self._make_request("GET", "/wp-json/wp/v2/categories")

    def create(self, name, description=""):
        """Creates a new category."""
        data = {"name": name, "description": description}
        return self._make_request("POST", "/wp-json/wp/v2/categories", data=data)

    def delete(self, category_id):
        """Deletes a category by ID."""
        # Categories have no trash, so WordPress requires force
        return self._make_request(
            "DELETE", f"/wp-json/wp/v2/categories/{category_id}", params={"force": "true"}
        )

    def fetch(self, category_id):
        """Fetches a specific category by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/categories/{category_id}")

    # Names used before 1.2
    fetch_all_categories = fetch_all
    fetch_category = fetch
    create_category = create
    delete_category = delete


class User(WPBase):
    def fetch_all(self):
        """Fetches all users."""
        return self._make_request("GET", "/wp-json/wp/v2/users")

    def create(self, username, email, password):
        """Creates a new user."""
        data = {"username": username, "email": email, "password": password}
        return self._make_request("POST", "/wp-json/wp/v2/users", data=data)

    def delete(self, user_id, reassign):
        """Permanently deletes a user by ID.

        reassign is the ID of the user who takes over their posts. Pass False to
        delete the posts too.
        """
        params = {"force": "true", "reassign": "false" if reassign is False else reassign}
        return self._make_request("DELETE", f"/wp-json/wp/v2/users/{user_id}", params=params)

    def fetch(self, user_id):
        """Fetches a specific user by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/users/{user_id}")

    # Names used before 1.2
    fetch_all_users = fetch_all
    fetch_user = fetch
    create_user = create
    delete_user = delete


class Comment(WPBase):
    def fetch_all(self):
        """Fetches all comments."""
        return self._make_request("GET", "/wp-json/wp/v2/comments")

    def create(self, post_id, content):
        """Creates a new comment."""
        data = {"post": post_id, "content": content}
        return self._make_request("POST", "/wp-json/wp/v2/comments", data=data)

    def delete(self, comment_id):
        """Deletes a comment by ID."""
        return self._make_request("DELETE", f"/wp-json/wp/v2/comments/{comment_id}")

    def fetch(self, comment_id):
        """Fetches a specific comment by ID."""
        return self._make_request("GET", f"/wp-json/wp/v2/comments/{comment_id}")

    # Names used before 1.2
    fetch_all_comments = fetch_all
    fetch_comment = fetch
    create_comment = create
    delete_comment = delete


class Connect:
    def __init__(self, site_url, username, password):
        self.base_url = site_url.rstrip("/")
        self.auth = (username, password)
        self.plain_permalinks = self._authenticate()
        # Initialize modules
        args = (self.base_url, self.auth, self.plain_permalinks)
        self.page = Page(*args)
        self.post = Post(*args)
        self.media = Media(*args)
        self.category = Category(*args)
        self.user = User(*args)
        self.comment = Comment(*args)

    def _authenticate(self):
        """Checks the login. Returns True if the site needs index.php?rest_route= URLs."""
        tried = []
        for plain_permalinks in (False, True):
            url = _build_url(self.base_url, "/wp-json/wp/v2/users/me", plain_permalinks)
            response = requests.get(url, auth=self.auth)
            try:
                body = response.json()
            except ValueError:
                body = None
            if isinstance(body, dict) and response.status_code == 200 and "id" in body:
                return plain_permalinks
            if isinstance(body, dict) and "code" in body:
                raise AuthenticationError(self._login_error(response.status_code, body))
            # Not an answer from WordPress's REST API, e.g. the web server's own 404 page
            tried.append(f"{url} (HTTP {response.status_code})")
        raise APINotFoundError(
            "WordPress REST API not found. Check that site_url is the address of your "
            "WordPress site and that nothing is blocking its REST API. Tried: " + ", ".join(tried)
        )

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

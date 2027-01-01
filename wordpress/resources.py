"""The parts of WordPress besides pages, posts, media, categories, users and comments."""
from .base import (
    Autosaved,
    Deleted,
    Fetched,
    Listed,
    Paged,
    Revised,
    Trashed,
    Updated,
    WPBase,
)

WP = "/wp-json/wp/v2"


class Content(Paged, Fetched, Updated, Trashed, Revised):
    """Anything that works like a post. Also used for custom post types."""

    def create(self, title, content="", status="publish", **fields):
        """Creates an item. Other fields of the WordPress REST API reference work too."""
        return self._make_request(
            "POST", self.path, data={"title": title, "content": content, "status": status, **fields}
        )


class Tag(Paged, Fetched, Updated, Deleted):
    path = f"{WP}/tags"

    def create(self, name, **fields):
        """Creates a tag. Other fields: description, slug, meta."""
        return self._make_request("POST", self.path, data={"name": name, **fields})


class Block(Content):
    """Reusable blocks, which WordPress now calls synced patterns."""

    path = f"{WP}/blocks"


class Navigation(Content):
    """Navigation menus of block themes."""

    path = f"{WP}/navigation"


class Menu(Paged, Fetched, Updated, Deleted):
    """Navigation menus of classic themes."""

    path = f"{WP}/menus"

    def create(self, name, **fields):
        """Creates a menu. Other fields: description, slug, meta, locations, auto_add."""
        return self._make_request("POST", self.path, data={"name": name, **fields})


class MenuItem(Paged, Fetched, Updated, Trashed, Autosaved):
    path = f"{WP}/menu-items"

    def create(self, title, menus, status="publish", **fields):
        """Adds an item to a menu. menus is the ID of the menu.

        Link it with url="https://...", or with type, object and object_id.
        """
        return self._make_request(
            "POST", self.path, data={"title": title, "menus": menus, "status": status, **fields}
        )


class MenuLocation(Listed, Fetched):
    path = f"{WP}/menu-locations"


class Template(Listed, Fetched, Updated, Trashed, Revised):
    """Templates of block themes. Their IDs look like "twentytwentyfour//home"."""

    path = f"{WP}/templates"
    slashes_in_id = True

    def create(self, slug, **fields):
        """Creates a template. Other fields: theme, type, content, title, description, status, author."""
        return self._make_request("POST", self.path, data={"slug": slug, **fields})


class TemplatePart(Template):
    """Parts of templates, such as a header. They have one more field: area."""

    path = f"{WP}/template-parts"


class GlobalStyle(Fetched, Updated):
    """The styles of a block theme. Fields to update: styles, settings, title."""

    path = f"{WP}/global-styles"


class Plugin(Listed, Fetched):
    """Installed plugins. Their IDs look like "akismet/akismet"."""

    path = f"{WP}/plugins"
    slashes_in_id = True

    def create(self, slug, status="inactive"):
        """Installs a plugin from the WordPress.org directory. status="active" also turns it on."""
        return self._make_request("POST", self.path, data={"slug": slug, "status": status})

    def update(self, plugin, status):
        """Turns a plugin on ("active") or off ("inactive")."""
        return self._make_request("POST", self._item(plugin), data={"status": status})

    def delete(self, plugin):
        """Deletes a plugin and its files. It must be inactive."""
        return self._make_request("DELETE", self._item(plugin))


class Theme(Listed, Fetched):
    path = f"{WP}/themes"
    slashes_in_id = True


class Sidebar(Listed, Fetched):
    path = f"{WP}/sidebars"

    def update(self, sidebar_id, widgets):
        """widgets is the list of widget IDs the sidebar should have, in order."""
        return self._make_request("POST", self._item(sidebar_id), data={"widgets": widgets})


class Widget(Listed, Fetched, Updated, Trashed):
    path = f"{WP}/widgets"

    def create(self, sidebar, **fields):
        """Adds a widget to a sidebar. Other fields: id, id_base, instance, form_data."""
        return self._make_request("POST", self.path, data={"sidebar": sidebar, **fields})

    def delete(self, widget_id, force=False):
        """Moves a widget to the inactive ones, or removes it permanently with force=True."""
        return self._delete(widget_id, force)


class WidgetType(Listed, Fetched):
    path = f"{WP}/widget-types"


class PostType(Listed, Fetched):
    path = f"{WP}/types"


class Status(Listed, Fetched):
    path = f"{WP}/statuses"


class Taxonomy(Listed, Fetched):
    path = f"{WP}/taxonomies"


class Search(Paged):
    """Searches posts, pages, categories and more at once: fetch_all(search="news")."""

    path = f"{WP}/search"


class Settings(WPBase):
    path = f"{WP}/settings"

    def fetch(self):
        """Fetches the settings of the site."""
        return self._make_request("GET", self.path)

    def update(self, **fields):
        """Changes only the settings you pass, such as title="My site"."""
        return self._make_request("POST", self.path, data=fields)


class BlockType(Listed, Fetched):
    """Kinds of blocks. Their names look like "core/paragraph"."""

    path = f"{WP}/block-types"
    slashes_in_id = True

    def fetch_namespace(self, namespace, **options):
        """Fetches the block types of one namespace, such as "core"."""
        return self._make_request("GET", f"{self.path}/{self._id(namespace, False)}", params=options)


class RenderedBlock(WPBase):
    path = f"{WP}/block-renderer"
    slashes_in_id = True

    def create(self, name, attributes=None, post_id=None):
        """Returns the HTML of a block that the server draws, such as "core/archives"."""
        data = {"context": "edit"}
        if attributes is not None:
            data["attributes"] = attributes
        if post_id is not None:
            data["post_id"] = post_id
        return self._make_request("POST", self._item(name), data=data)


class BlockPattern(WPBase):
    """Block patterns registered on the site."""

    path = f"{WP}/block-patterns"

    def fetch_all(self):
        return self._make_request("GET", f"{self.path}/patterns")

    def fetch_categories(self):
        return self._make_request("GET", f"{self.path}/categories")


class PatternDirectory(Listed):
    """Block patterns on WordPress.org."""

    path = f"{WP}/pattern-directory/patterns"


class BlockDirectory(WPBase):
    """Blocks on WordPress.org that can be installed."""

    path = f"{WP}/block-directory/search"

    def fetch_all(self, term, **filters):
        """Searches the directory for a word."""
        return self._make_request("GET", self.path, params={"term": term, **filters})


class ApplicationPassword(WPBase):
    """Application passwords of a user. Each one is a full login, so keep it secret."""

    path = f"{WP}/users"

    def _passwords(self, user_id, uuid=None):
        end = "" if uuid is None else f"/{self._id(uuid)}"
        return self._item(user_id, f"/application-passwords{end}")

    def fetch_all(self, user_id, **options):
        return self._make_request("GET", self._passwords(user_id), params=options)

    def create(self, user_id, name, **fields):
        """Creates a password. The answer is the only time WordPress shows it."""
        return self._make_request("POST", self._passwords(user_id), data={"name": name, **fields})

    def fetch(self, user_id, uuid, **options):
        return self._make_request("GET", self._passwords(user_id, uuid), params=options)

    def fetch_current(self, user_id, **options):
        """Fetches the password this connection uses."""
        return self._make_request("GET", self._passwords(user_id, "introspect"), params=options)

    def update(self, user_id, uuid, **fields):
        """Fields: name, app_id."""
        return self._make_request("POST", self._passwords(user_id, uuid), data=fields)

    def delete(self, user_id, uuid):
        """Ends the access of one password."""
        if uuid is None:
            raise ValueError("Pass the uuid of the password")
        return self._make_request("DELETE", self._passwords(user_id, uuid))

    def delete_all(self, user_id):
        """Ends the access of every application password of the user, maybe also your own."""
        return self._make_request("DELETE", self._passwords(user_id))


class SiteHealth(WPBase):
    """The checks behind Tools > Site Health."""

    path = "/wp-json/wp-site-health/v1/tests"

    def fetch_background_updates(self):
        return self._make_request("GET", f"{self.path}/background-updates")

    def fetch_loopback_requests(self):
        return self._make_request("GET", f"{self.path}/loopback-requests")

    def fetch_https_status(self):
        return self._make_request("GET", f"{self.path}/https-status")

    def fetch_dotorg_communication(self):
        return self._make_request("GET", f"{self.path}/dotorg-communication")

    def fetch_authorization_header(self):
        return self._make_request("GET", f"{self.path}/authorization-header")


PARTS = {
    "tag": Tag,
    "block": Block,
    "navigation": Navigation,
    "menu": Menu,
    "menu_item": MenuItem,
    "menu_location": MenuLocation,
    "template": Template,
    "template_part": TemplatePart,
    "global_style": GlobalStyle,
    "plugin": Plugin,
    "theme": Theme,
    "sidebar": Sidebar,
    "widget": Widget,
    "widget_type": WidgetType,
    "post_type": PostType,
    "status": Status,
    "taxonomy": Taxonomy,
    "search": Search,
    "settings": Settings,
    "block_type": BlockType,
    "rendered_block": RenderedBlock,
    "block_pattern": BlockPattern,
    "pattern_directory": PatternDirectory,
    "block_directory": BlockDirectory,
    "application_password": ApplicationPassword,
    "site_health": SiteHealth,
}

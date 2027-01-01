# Changelog

## 2.0

Fixed

- On a site that redirects, for example from `http://` to `https://`, creating something was turned into reading, and looked like it had worked. The library now uses the new address of the same site. If the site redirects somewhere else, the error says which address to use.
- Uploads no longer send the full path of the file on your computer, and file names with special characters work.
- Requests have a timeout.
- IDs are checked before they are put in an address, so a wrong one can not reach something else.
- Lists such as `tags=[1, 2]` are sent the way WordPress reads them.
- Log messages no longer contain whole pages or addresses, only the reason.
- Importing the library no longer changes your program's logging settings.

Added

- `update` for pages, posts, media, categories, users and comments.
- Every field and filter of the WordPress REST API reference, in all functions.
- `fetch_every` to go through all pages of a list. `fetch_all` still returns one page of 10 items, unless you pass `per_page`.
- `force=True` to delete pages, posts and comments permanently.
- Tags, revisions and autosaves, menus, navigation, synced patterns, templates, styles, plugins, themes, widgets, sidebars, settings, search, application passwords, post types, taxonomies, statuses, block types, patterns and Site Health.
- `wp.content` for custom post types, and `wp.request` for any other endpoint.
- `raise_errors=True` to get a `WordPressError` with WordPress's own code, and a `timeout` option.
- A warning when your password would be sent over `http://` to a site that is not local.
- Tests for every function.

Changed

- If the site can not be reached, `Connect` raises `SiteUnreachableError`. It is also a `ConnectionError` of the `requests` library, as before.

Deprecated

- The `wordpress.wordpress_old` module.

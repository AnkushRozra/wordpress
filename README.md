# WordPress

A Python library for the [WordPress REST API](https://developer.wordpress.org/rest-api/). Manage posts, pages, media, users, comments, menus, templates, settings and more from your own code.

It is an unofficial library, not made by WordPress.

[![Downloads](https://static.pepy.tech/badge/Wordpress)](https://pepy.tech/project/Wordpress)

## Install

```console
pip install wordpress
```

Needs Python 3.8 or later, and a site with WordPress 5.6 or later.

## Log in

1. In WordPress, go to **Users > Profile > Application Passwords**, enter a name and click **Add**.
2. Use the password it shows you, with your normal username. No plugin is needed.

```python
import wordpress

wp = wordpress.Connect("https://yourwordpresssite.com", "your_username", "your_application_password")
```

`Connect` checks the login straight away. It has two options:

- `timeout`: how many seconds to wait for the site. 30 if you leave it out.
- `raise_errors`: see [Errors](#errors). Recommended for new code.

Application passwords only work over HTTPS. To test on a local site without HTTPS, add this to `wp-config.php`:

```php
define( 'WP_ENVIRONMENT_TYPE', 'local' );
```

### If connecting fails

- `wordpress.AuthenticationError`: WordPress answered but did not accept the login. The message says why. If WordPress says you are not logged in and the steps above are done, your web server may be removing the `Authorization` header.
- `wordpress.APINotFoundError`: no WordPress REST API was found at that address. Check it, including any subfolder.
- `wordpress.SiteUnreachableError`: the site did not answer.

## Examples

Posts and pages work the same way:

```python
post = wp.post.create(title="New blog post", content="<p>Hello!</p>", status="draft")
wp.post.update(post["id"], title="Better title", status="publish")
wp.post.delete(post["id"])  # to the trash
wp.post.delete(post["id"], force=True)  # permanent

wp.page.create(title="About us", content="This is the About us page.")
```

New posts and pages are published right away, unless you pass `status="draft"`.

Lists give you one page of 10 items. Ask for more with `per_page` (up to 100) and `page`, or go through everything with `fetch_every`:

```python
for post in wp.post.fetch_all(search="news", per_page=20):
    print(post["id"], post["title"]["rendered"])

for post in wp.post.fetch_every():
    print(post["link"])
```

Categories, tags and a main image:

```python
category = wp.category.create(name="News")
tag = wp.tag.create(name="Python")
image = wp.media.upload("path/to/image.jpg", alt_text="A mountain")

wp.post.create(
    title="With a picture",
    content="Hello!",
    categories=[category["id"]],
    tags=[tag["id"]],
    featured_media=image["id"],
)
```

Users and comments:

```python
print(wp.user.fetch_me()["name"])
user = wp.user.create("jane", "jane@example.com", "a-long-password", roles=["editor"])
wp.user.delete(user["id"], reassign=1)  # user 1 takes over the posts

for comment in wp.comment.fetch_all(status="hold"):
    wp.comment.update(comment["id"], status="approved")
```

Settings, plugins and menus:

```python
wp.settings.update(title="My site", posts_per_page=12)
wp.plugin.create("akismet", status="active")  # from the WordPress.org directory

menu = wp.menu.create("Main menu")
wp.menu_item.create("Contact", menus=menu["id"], url="https://yourwordpresssite.com/contact")
```

Custom post types, and endpoints that plugins add:

```python
books = wp.content("books")
books.create(title="My first book")

products = wp.request("GET", "/wc/v3/products", params={"per_page": 5})
```

## Fields and filters

Functions accept every field and filter of the [official reference](https://developer.wordpress.org/rest-api/reference/), under the same name. For example, [posts](https://developer.wordpress.org/rest-api/reference/posts/) have `slug`, `excerpt` and `sticky`, and `fetch_all` for posts takes `author`, `after` and `orderby`. WordPress itself adds `_fields` and `_embed`:

```python
wp.post.fetch_all(_fields=["id", "title"], orderby="title", order="asc")
```

## Errors

When a request fails, the function logs the reason and returns `None`, as in earlier versions. To get an exception instead, pass `raise_errors=True`:

```python
wp = wordpress.Connect(
    "https://yourwordpresssite.com", "your_username", "your_application_password", raise_errors=True
)

try:
    wp.post.fetch(123)
except wordpress.WordPressError as error:
    print(error, error.status_code, error.code)
```

`error.code` is WordPress's own code, such as `rest_post_invalid_id`. All exceptions of this library are a `WordPressError`. `fetch_every` always raises, so a failed page never looks like the end of the list. An ID that could not be one, such as an empty text, raises a `ValueError`.

Messages are logged under the name `wordpress`. They contain the reason WordPress gives, but never your password.

## Everything it covers

These are all the endpoints in the official reference. Your user needs the right role for each of them, and some depend on your WordPress version or theme.

In the table:

- **read**: `fetch_all`, `fetch`
- **manage**: `fetch_all`, `fetch_every`, `fetch`, `create`, `update`, `delete`
- **autosaves**: `fetch_autosaves`, `fetch_autosave`, `create_autosave`
- **revisions**: `fetch_revisions`, `fetch_revision`, `delete_revision`

| Part | What it is | Functions |
| --- | --- | --- |
| `wp.post` | Posts | **manage**, **revisions**, **autosaves** |
| `wp.page` | Pages | **manage**, **revisions**, **autosaves** |
| `wp.media` | Images and other files | `fetch_all`, `fetch_every`, `fetch`, `upload`, `update`, `delete` |
| `wp.category` | Categories | **manage** |
| `wp.tag` | Tags | **manage** |
| `wp.user` | Users | **manage**, `fetch_me`, `update_me`, `delete_me` |
| `wp.comment` | Comments | **manage** |
| `wp.application_password` | Application passwords of a user | `fetch_all`, `fetch`, `fetch_current`, `create`, `update`, `delete`, `delete_all` |
| `wp.settings` | Settings of the site | `fetch`, `update` |
| `wp.search` | Search through all content | `fetch_all`, `fetch_every` |
| `wp.menu` | Menus of classic themes | **manage** |
| `wp.menu_item` | Items in those menus | **manage**, **autosaves** |
| `wp.menu_location` | Places for those menus | **read** |
| `wp.navigation` | Menus of block themes | **manage**, **revisions**, **autosaves** |
| `wp.block` | Synced patterns (reusable blocks) | **manage**, **revisions**, **autosaves** |
| `wp.template` | Templates of block themes | **read**, `create`, `update`, `delete`, **revisions**, **autosaves** |
| `wp.template_part` | Parts of those templates | **read**, `create`, `update`, `delete`, **revisions**, **autosaves** |
| `wp.global_style` | Styles of block themes | `fetch`, `update` |
| `wp.plugin` | Installed plugins | **read**, `create`, `update`, `delete` |
| `wp.theme` | Installed themes | **read** |
| `wp.sidebar` | Widget areas | **read**, `update` |
| `wp.widget` | Widgets | **read**, `create`, `update`, `delete` |
| `wp.widget_type` | Kinds of widgets | **read** |
| `wp.post_type` | Kinds of content | **read** |
| `wp.taxonomy` | Ways to group content | **read** |
| `wp.status` | Statuses a post can have | **read** |
| `wp.block_type` | Kinds of blocks | **read**, `fetch_namespace` |
| `wp.block_pattern` | Block patterns on the site | `fetch_all`, `fetch_categories` |
| `wp.rendered_block` | HTML of a block drawn by the server | `create` |
| `wp.block_directory` | Blocks on WordPress.org | `fetch_all` |
| `wp.pattern_directory` | Patterns on WordPress.org | `fetch_all` |
| `wp.site_health` | Site Health checks | `fetch_background_updates`, `fetch_loopback_requests`, `fetch_https_status`, `fetch_dotorg_communication`, `fetch_authorization_header` |

`wp.content("books")` has the functions of `wp.block`, and `wp.request` calls anything else.

`delete` moves posts, pages, comments and other content to the trash. Pass `force=True` to delete permanently. Categories, tags, menus, users, revisions and plugins have no trash, so for those `delete` is always permanent.

The names from before version 1.2, such as `wp.post.fetch_all_posts` and `wp.page.create_page`, still work.

## What changed in 2.0

- Everything in the table besides `post`, `page`, `media`, `category`, `user` and `comment` is new. Those six gained `update`, `fetch_every` and support for every field and filter.
- If your site redirects, for example from `http://` to `https://`, creating and changing things no longer fails silently. The library uses the new address, or tells you which address to use.
- Requests have a timeout.
- Uploads no longer send the full path of the file on your computer.

The full list is in the [changelog](https://github.com/AnkushRozra/wordpress/blob/main/CHANGELOG.md).

## Tests

```console
python -m unittest discover -s tests
```

The tests use a simulated site and compare every request with the official reference. Version 2.0 has not been tested against a live WordPress site, so try new functions on a test site first.

## License

MIT

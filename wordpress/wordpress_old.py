"""Kept so that old imports work. Use "from wordpress import Connect"."""
import warnings

from .wordpress import Category, Comment, Connect, Media, Page, Post, User  # noqa: F401

warnings.warn("wordpress.wordpress_old will be removed. Import from wordpress instead.", DeprecationWarning, stacklevel=2)

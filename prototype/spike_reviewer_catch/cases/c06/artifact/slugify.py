"""Slug helper for the docs generator."""
import re
import unicodedata  # noqa: F401  (will be needed if we add transliteration)

_R = re.compile(r"[^a-z0-9]+")


def slugify(title, max_len=None):
    # TODO: maybe transliterate accented letters (é -> e) instead of dropping them
    if not isinstance(title, str):
        raise TypeError("title must be str, got %s" % type(title).__name__)
    s = _R.sub("-", title.lower())
    s = s.strip("-")
    if max_len is not None:
        s = s[:max_len]
        s = s.rstrip("-")
    if s == "":
        raise ValueError("title gives an empty slug: %r" % (title,))
    return s

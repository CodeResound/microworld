"""Versioned URLs for streamed media (§2 shared utility: company and inventory).

Media is streamed through registered endpoints with
``Cache-Control: public, max-age=86400``. The path of a record's image never
changes, so a replaced logo kept its URL and browsers showed the old one for up
to a day. Every URL now carries ``?v=<version>``, derived from the owning
record's ``updated_at`` in microseconds. A new image means a new URL, and the
long cache stays safe. The streaming views ignore the query string.

``updated_at`` rather than the stored file name: a purged file's name can be
reused by a later upload, which would bring back a URL a browser still has
cached. The cost is one extra fetch after a text-only edit of the same record.
"""

from __future__ import annotations

from datetime import datetime


def versioned_media_url(path: str, changed_at: datetime) -> str:
    """``path`` with a cache-busting ``?v=`` that changes whenever ``changed_at`` does."""
    return f"{path}?v={int(changed_at.timestamp() * 1_000_000)}"

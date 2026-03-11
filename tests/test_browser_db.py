"""Tests for browser DB utilities.

These tests focus on the SQLite read logic and path discovery helpers.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest


def _create_firefox_places_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE moz_places (
                id INTEGER PRIMARY KEY,
                url TEXT,
                title TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE moz_historyvisits (
                id INTEGER PRIMARY KEY,
                place_id INTEGER,
                visit_date INTEGER
            )
            """
        )

        cur.execute(
            "INSERT INTO moz_places (id, url, title) VALUES (?, ?, ?)",
            (1, "https://example.com/a", "Example A"),
        )
        cur.execute(
            "INSERT INTO moz_places (id, url, title) VALUES (?, ?, ?)",
            (2, "https://example.com/b", "Example B"),
        )

        now_us = int(datetime.now().timestamp() * 1_000_000)
        earlier_us = now_us - 5_000_000

        # Two visits for place_id=1 and one for place_id=2
        cur.execute(
            "INSERT INTO moz_historyvisits (place_id, visit_date) VALUES (?, ?)",
            (1, earlier_us),
        )
        cur.execute(
            "INSERT INTO moz_historyvisits (place_id, visit_date) VALUES (?, ?)",
            (1, now_us),
        )
        cur.execute(
            "INSERT INTO moz_historyvisits (place_id, visit_date) VALUES (?, ?)",
            (2, earlier_us),
        )

        conn.commit()
    finally:
        conn.close()


def test_find_chrome_history_db_picks_latest(tmp_path: Path):
    from utils.browser_db import _find_chrome_history_db

    user_data_dir = tmp_path / "User Data"
    default_dir = user_data_dir / "Default"
    profile1_dir = user_data_dir / "Profile 1"

    default_dir.mkdir(parents=True)
    profile1_dir.mkdir(parents=True)

    default_history = default_dir / "History"
    profile1_history = profile1_dir / "History"

    default_history.write_bytes(b"dummy")
    profile1_history.write_bytes(b"dummy")

    # Make Profile 1 look newer
    default_mtime = default_history.stat().st_mtime
    newer = default_mtime + 10
    import os

    os.utime(profile1_history, (newer, newer))

    chosen = _find_chrome_history_db(user_data_dir)
    assert chosen is not None
    assert chosen.name == "History"
    assert chosen.parent.name == "Profile 1"


def test_get_firefox_history_reads_urls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from utils import browser_db

    db_path = tmp_path / "places.sqlite"
    _create_firefox_places_db(db_path)

    monkeypatch.setattr(browser_db, "get_firefox_history_path", lambda: db_path)

    entries = browser_db._get_firefox_history(limit=10, days_back=None)
    assert len(entries) == 2

    urls = {e.url for e in entries}
    assert "https://example.com/a" in urls
    assert "https://example.com/b" in urls

    # place_id=1 should have visit_count=2
    entry_a = next(e for e in entries if e.url.endswith("/a"))
    assert entry_a.visit_count == 2

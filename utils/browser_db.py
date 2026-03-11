"""Browser database utilities for Chrome and Firefox."""

import sqlite3
import shutil
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Tuple
import os
import sys

from models.history_models import HistoryEntry


def _find_chrome_history_db(user_data_dir: Path) -> Optional[Path]:
    """Find the most recently modified Chrome History DB under a User Data directory."""
    if not user_data_dir.exists():
        return None

    history_dbs: List[Path] = []

    # Prefer common profile names first
    common_profiles = ["Default"] + [f"Profile {i}" for i in range(1, 11)]
    for profile_name in common_profiles:
        candidate = user_data_dir / profile_name / "History"
        if candidate.exists():
            history_dbs.append(candidate)

    # Fallback: scan all profile-like directories
    if not history_dbs:
        for profile_dir in user_data_dir.iterdir():
            if not profile_dir.is_dir():
                continue
            if profile_dir.name != "Default" and not profile_dir.name.startswith("Profile"):
                continue
            candidate = profile_dir / "History"
            if candidate.exists():
                history_dbs.append(candidate)

    if not history_dbs:
        return None

    # Pick the latest modified DB (usually the active profile)
    return max(history_dbs, key=lambda p: p.stat().st_mtime)


def _find_firefox_places_db(profiles_dir: Path) -> Optional[Path]:
    """Find the most recently modified Firefox places.sqlite under a profiles directory."""
    if not profiles_dir.exists():
        return None

    places_dbs: List[Path] = []
    for profile_dir in profiles_dir.iterdir():
        if not profile_dir.is_dir():
            continue
        candidate = profile_dir / "places.sqlite"
        if candidate.exists():
            places_dbs.append(candidate)

    if not places_dbs:
        return None

    return max(places_dbs, key=lambda p: p.stat().st_mtime)


def get_chrome_history_path() -> Optional[Path]:
    """Get path to Chrome history database."""
    # Try to locate Chrome's "User Data" directory per OS, then pick the newest profile DB.
    if os.name == "nt":  # Windows
        local_app_data = os.environ.get("LOCALAPPDATA")
        base_dir = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        user_data_dir = base_dir / "Google" / "Chrome" / "User Data"
    elif sys.platform == "darwin":  # macOS
        user_data_dir = Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    else:  # Linux
        user_data_dir = Path.home() / ".config" / "google-chrome"

    return _find_chrome_history_db(user_data_dir)


def get_firefox_history_path() -> Optional[Path]:
    """Get path to Firefox history database."""
    if os.name == "nt":  # Windows
        profiles_dir = Path.home() / "AppData" / "Roaming" / "Mozilla" / "Firefox" / "Profiles"
    else:  # macOS/Linux
        profiles_dir = Path.home() / ".mozilla" / "firefox"

    return _find_firefox_places_db(profiles_dir)


def _get_chrome_history(limit: Optional[int] = 100, days_back: Optional[int] = None) -> List[HistoryEntry]:
    """Read Chrome history from database.
    
    Args:
        limit: Maximum number of entries to retrieve (None = all)
        days_back: Only get entries from last N days (None = all)
    
    Returns:
        List of HistoryEntry objects
    """
    history_path = get_chrome_history_path()
    if not history_path:
        return []
    
    # Chrome locks the database, so we need to make a temp copy
    with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp:
        temp_path = tmp.name
        shutil.copy(history_path, temp_path)
    
    try:
        conn = sqlite3.connect(temp_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Chrome stores timestamps in microseconds since 1601-01-01
        # Convert to Unix timestamp
        if limit is None:
            query = """
                SELECT url, title, last_visit_time, visit_count
                FROM urls
                ORDER BY last_visit_time DESC
            """
            cursor.execute(query)
        else:
            query = """
                SELECT url, title, last_visit_time, visit_count
                FROM urls
                ORDER BY last_visit_time DESC
                LIMIT ?
            """
            cursor.execute(query, (limit,))
        
        entries = []
        for row in cursor.fetchall():
            try:
                # Chrome timestamps are in microseconds since Windows epoch (1601-01-01)
                # Convert to Unix timestamp (seconds since 1970-01-01)
                chrome_epoch = datetime(1601, 1, 1)
                unix_epoch = datetime(1970, 1, 1)
                epoch_diff = (unix_epoch - chrome_epoch).total_seconds()
                
                visit_timestamp = (row["last_visit_time"] / 1_000_000) - epoch_diff
                visit_time = datetime.fromtimestamp(visit_timestamp)
                
                # Filter by days_back if specified
                if days_back:
                    cutoff = datetime.now() - timedelta(days=days_back)
                    if visit_time < cutoff:
                        continue
                
                entry = HistoryEntry(
                    url=row["url"],
                    title=row["title"] or "Untitled",
                    visit_time=visit_time,
                    visit_count=row["visit_count"],
                    browser="chrome",
                )
                entries.append(entry)
            except Exception:
                continue
        
        conn.close()
        return entries
    finally:
        os.unlink(temp_path)


def _get_firefox_history(limit: Optional[int] = 100, days_back: Optional[int] = None) -> List[HistoryEntry]:
    """Read Firefox history from database.
    
    Args:
        limit: Maximum number of entries to retrieve (None = all)
        days_back: Only get entries from last N days (None = all)
    
    Returns:
        List of HistoryEntry objects
    """
    history_path = get_firefox_history_path()
    if not history_path:
        return []
    
    # Firefox also locks the database, so make a temp copy
    with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp:
        temp_path = tmp.name
        shutil.copy(history_path, temp_path)
    
    try:
        conn = sqlite3.connect(temp_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Firefox stores timestamps in microseconds since Unix epoch
        if limit is None:
            query = """
                SELECT p.url, p.title, MAX(h.visit_date) as last_visit_date, COUNT(*) as visit_count
                FROM moz_historyvisits h
                JOIN moz_places p ON h.place_id = p.id
                GROUP BY h.place_id
                ORDER BY last_visit_date DESC
            """
            cursor.execute(query)
        else:
            query = """
                SELECT p.url, p.title, MAX(h.visit_date) as last_visit_date, COUNT(*) as visit_count
                FROM moz_historyvisits h
                JOIN moz_places p ON h.place_id = p.id
                GROUP BY h.place_id
                ORDER BY last_visit_date DESC
                LIMIT ?
            """
            cursor.execute(query, (limit,))
        
        entries = []
        
        for row in cursor.fetchall():
            try:
                # Firefox timestamps are in microseconds since epoch
                visit_time = datetime.fromtimestamp(row["last_visit_date"] / 1_000_000)
                
                # Filter by days_back if specified
                if days_back:
                    cutoff = datetime.now() - timedelta(days=days_back)
                    if visit_time < cutoff:
                        continue
                
                entry = HistoryEntry(
                    url=row["url"],
                    title=row["title"] or "Untitled",
                    visit_time=visit_time,
                    visit_count=row["visit_count"],
                    browser="firefox",
                )
                entries.append(entry)
            except Exception:
                continue
        
        conn.close()
        return entries
    finally:
        os.unlink(temp_path)


def get_browser_history(
    browser: str = "both",
    limit: Optional[int] = 100,
    days_back: Optional[int] = None,
) -> Tuple[List[HistoryEntry], str]:
    """Get browser history from Chrome, Firefox, or both.
    
    Args:
        browser: 'chrome', 'firefox', or 'both'
        limit: Maximum entries per browser (None = all)
        days_back: Only entries from last N days
    
    Returns:
        Tuple of (entries list, error message or empty string)
    """
    entries = []
    
    if browser in ("chrome", "both"):
        try:
            chrome_entries = _get_chrome_history(limit, days_back)
            entries.extend(chrome_entries)
        except Exception as e:
            if browser == "chrome":
                return [], f"Failed to read Chrome history: {str(e)}"
    
    if browser in ("firefox", "both"):
        try:
            firefox_entries = _get_firefox_history(limit, days_back)
            entries.extend(firefox_entries)
        except Exception as e:
            if browser == "firefox":
                return [], f"Failed to read Firefox history: {str(e)}"
    
    # Sort by visit time descending
    entries.sort(key=lambda e: e.visit_time, reverse=True)
    
    # Keep only top limit entries (when limit is specified)
    if limit is None:
        return entries, ""
    return entries[:limit], ""

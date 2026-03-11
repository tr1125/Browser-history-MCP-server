"""Page content caching and scraping service."""

import sqlite3
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse

from models.page_cache_models import (
    PageCacheEntry,
    PageRelevanceCheck,
    PageCacheQuery,
)
from utils.semantic_search import calculate_text_similarity, extract_keywords
from models.result import ToolResult, ErrorInfo
from utils import errors


class PageCacheService:
    """Service for caching and scraping web page content."""

    def __init__(self):
        """Initialize page cache database."""
        self.cache_dir = Path.home() / ".browser_history_cache"
        self.cache_dir.mkdir(exist_ok=True)
        self.db_path = self.cache_dir / "page_cache.db"

        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        """Return a cached DB connection, creating it if needed."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        return self._conn

    def _init_db(self) -> None:
        """Initialize SQLite database for page cache."""
        try:
            conn = self._get_conn()
            cursor = conn.cursor()

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS page_cache (
                    url TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    scraped_at TIMESTAMP NOT NULL,
                    browser TEXT DEFAULT 'unknown',
                    error TEXT
                )
            """
            )
            cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_scraped_at ON page_cache(scraped_at)
            """
            )
            conn.commit()
        except Exception as e:
            print(f"Error initializing cache DB: {e}")

    def close(self) -> None:
        """Explicitly close the DB connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _scrape_page(self, url: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
        """Scrape page content and title using requests + BeautifulSoup.

        Returns:
            (content, title, error_message) tuple
        """
        try:
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                return None, None, "Invalid URL format"

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, "html.parser")

            # Extract title from the HTML
            title = ""
            if soup.title and soup.title.string:
                title = soup.title.string.strip()
            if not title:
                title = parsed.netloc or url

            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()

            text = soup.get_text(separator="\n", strip=True)
            text = "\n".join(line.strip() for line in text.split("\n") if line.strip())

            if not text:
                return None, title, "No content extracted from page"

            # Limit to 50 KB
            text = text[:50000]

            return text, title, None

        except requests.Timeout:
            return None, None, "Request timeout (10s)"
        except requests.RequestException as e:
            return None, None, f"Network error: {str(e)[:100]}"
        except Exception as e:
            return None, None, f"Parsing error: {str(e)[:100]}"

    def get_page_content(self, query: PageCacheQuery) -> ToolResult:
        """Get page content, using cache if available.

        Args:
            query: PageCacheQuery with URL and optional search query

        Returns:
            ToolResult with PageCacheEntry
        """
        try:
            conn = self._get_conn()
            cursor = conn.cursor()

            # Check cache (within 24 hours, unless force_refresh)
            if not query.force_refresh:
                cursor.execute(
                    """
                    SELECT content, title, description, scraped_at, error
                    FROM page_cache
                    WHERE url = ?
                    """,
                    (query.url,),
                )
                row = cursor.fetchone()

                if row:
                    content, title, desc, scraped_at, error = row
                    scraped_dt = datetime.fromisoformat(scraped_at)

                    if datetime.now() - scraped_dt < timedelta(hours=24):
                        return ToolResult(
                            ok=True,
                            data={
                                "cache": PageCacheEntry(
                                    url=query.url,
                                    content=content or "",
                                    title=title or "",
                                    description=desc,
                                    scraped_at=scraped_dt,
                                    error=error,
                                ).model_dump()
                            },
                        )

            content, title, error = self._scrape_page(query.url)
            title = title or query.url

            cursor.execute(
                """
                INSERT OR REPLACE INTO page_cache
                (url, content, title, description, scraped_at, error)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    query.url,
                    content or "",
                    title,
                    None,
                    datetime.now().isoformat(),
                    error,
                ),
            )
            conn.commit()

            if error:
                if error == "Invalid URL format":
                    return ToolResult(
                        ok=True,
                        data={
                            "cache": PageCacheEntry(
                                url=query.url,
                                content=content or "",
                                title=title,
                                description=None,
                                scraped_at=datetime.now(),
                                error=error,
                            ).model_dump()
                        },
                    )
                return ToolResult(
                    ok=False,
                    error=ErrorInfo(
                        code=errors.BROWSER_HISTORY_ERROR,
                        message=f"Failed to scrape page: {error}",
                    ),
                )

            return ToolResult(
                ok=True,
                data={
                    "cache": PageCacheEntry(
                        url=query.url,
                        content=content or "",
                        title=title,
                        description=None,
                        scraped_at=datetime.now(),
                        error=None,
                    ).model_dump()
                },
            )

        except Exception as e:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Database error: {str(e)}",
                ),
            )

    def verify_relevance(
        self, url: str, query: str, content: Optional[str] = None
    ) -> ToolResult:
        """Check if page content matches search query.

        Args:
            url: Page URL
            query: Search query
            content: Pre-fetched content (optional)

        Returns:
            ToolResult with PageRelevanceCheck
        """
        try:
            if not content:
                cache_result = self.get_page_content(PageCacheQuery(url=url))
                if not cache_result.ok:
                    return cache_result
                content = cache_result.data["cache"]["content"]

            if not content:
                return ToolResult(
                    ok=True,
                    data={
                        "relevance": PageRelevanceCheck(
                            url=url,
                            is_relevant=False,
                            relevance_score=0.0,
                            matched_phrases=[],
                            content_preview="No content available",
                        ).model_dump()
                    },
                )

            query_keywords = extract_keywords(query)
            content_lower = content.lower()

            matched_phrases = [kw for kw in query_keywords if kw.lower() in content_lower]

            # Sample multiple windows across the full content for a more
            # representative relevance score (first, middle, and last 1000 chars).
            def _sample(text: str, start: int, length: int = 1000) -> str:
                return text[start: start + length]

            mid_start = max(0, len(content) // 2 - 500)
            end_start = max(0, len(content) - 1000)

            scores = [
                calculate_text_similarity(query, _sample(content, 0)),
                calculate_text_similarity(query, _sample(content, mid_start)),
                calculate_text_similarity(query, _sample(content, end_start)),
            ]
            similarity = max(scores)

            keyword_bonus = len(matched_phrases) / max(len(query_keywords), 1) * 0.3
            relevance_score = min(1.0, similarity + keyword_bonus)
            is_relevant = relevance_score > 0.3 or len(matched_phrases) > 0

            preview = content[:200]
            if matched_phrases:
                for phrase in matched_phrases:
                    idx = content_lower.find(phrase.lower())
                    if idx >= 0:
                        start = max(0, idx - 50)
                        end = min(len(content), idx + len(phrase) + 100)
                        preview = content[start:end]
                        break

            return ToolResult(
                ok=True,
                data={
                    "relevance": PageRelevanceCheck(
                        url=url,
                        is_relevant=is_relevant,
                        relevance_score=relevance_score,
                        matched_phrases=matched_phrases,
                        content_preview=preview,
                    ).model_dump()
                },
            )

        except Exception as e:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Relevance check error: {str(e)}",
                ),
            )

    def clear_old_cache(self, days: int = 7) -> int:
        """Clear cache entries older than N days.

        Returns:
            Number of entries deleted
        """
        try:
            conn = self._get_conn()
            cursor = conn.cursor()
            cutoff = (datetime.now() - timedelta(days=days)).isoformat()
            cursor.execute(
                "DELETE FROM page_cache WHERE scraped_at < ?",
                (cutoff,),
            )
            deleted = cursor.rowcount
            conn.commit()
            return deleted
        except Exception:
            return 0
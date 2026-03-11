"""Browser history service with search capabilities."""

from datetime import datetime, timedelta
from typing import Optional

from utils.browser_db import get_browser_history
from utils import errors
from utils.logging import log_error
from utils.semantic_search import rank_by_recency_and_relevance
from models.history_models import (
    HistoryEntry,
    HistorySearchResult,
    BrowserHistoryQuery,
    TimePeriodSummary,
)
from models.page_cache_models import PageCacheQuery
from models.result import ToolResult, ErrorInfo


class BrowserHistoryService:
    """Service for searching and analyzing browser history."""

    def __init__(self, page_cache_service=None):
        """Initialize with optional page cache service for content verification."""
        self.page_cache_service = page_cache_service

    @staticmethod
    def _matches_query(entry: HistoryEntry, query: str) -> bool:
        """Return True if all query tokens appear in entry url or title."""
        if not query or not query.strip():
            return True
        text = (entry.url + " " + entry.title).lower()
        tokens = query.lower().split()
        return all(token in text for token in tokens)

    def search_by_keyword(self, query: BrowserHistoryQuery, verify_content: bool = False) -> ToolResult:
        """Search browser history by keyword.

        Args:
            query: BrowserHistoryQuery with search parameters
            verify_content: If True, verify top results by scraping page content.

        Returns:
            Result with HistorySearchResult or error
        """
        unlimited = query.max_results == 0
        if unlimited and verify_content and self.page_cache_service:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.INVALID_INPUT,
                    message="When max_results=0 (unlimited), set verify_content=false to avoid scraping the entire web history.",
                ),
            )

        days_back = self._get_days_back(query.time_period)
        entries, error = get_browser_history(
            browser=query.browser,
            limit=None,
            days_back=days_back,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=error,
                ),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "result": HistorySearchResult(
                        entries=[],
                        query=query.query,
                        total_found=0,
                        search_type="keyword",
                    ).model_dump()
                },
            )

        filtered_entries = [e for e in entries if self._matches_query(e, query.query)]
        total_found = len(filtered_entries)

        # Verify content if requested and we have page cache service
        if verify_content and self.page_cache_service:
            verified_entries = []
            for entry in filtered_entries[:query.max_results]:
                try:
                    relevance_result = self.page_cache_service.verify_relevance(
                        entry.url, query.query
                    )
                    if (
                        relevance_result.ok
                        and relevance_result.data["relevance"]["is_relevant"]
                    ):
                        entry.relevance_score = (
                            relevance_result.data["relevance"]["relevance_score"]
                        )
                        verified_entries.append(entry)
                except Exception as exc:
                    log_error("VERIFY_CONTENT", str(exc))
                    verified_entries.append(entry)

            filtered_entries = verified_entries
            total_found = len(filtered_entries)  # re-count after verification

        # Limit results
        if not unlimited:
            filtered_entries = filtered_entries[:query.max_results]

        result = HistorySearchResult(
            entries=filtered_entries,
            query=query.query,
            total_found=total_found,
            search_type="keyword",
        )

        return ToolResult(ok=True, data={"result": result.model_dump()})

    def search_by_semantic(self, query: BrowserHistoryQuery) -> ToolResult:
        """Search browser history using token-overlap similarity with recency weighting.

        Uses Jaccard token similarity, keyword matching, and recency decay.

        Args:
            query: BrowserHistoryQuery with search parameters

        Returns:
            Result with HistorySearchResult or error
        """
        unlimited = query.max_results == 0

        days_back = self._get_days_back(query.time_period)
        entries, error = get_browser_history(
            browser=query.browser,
            limit=None,
            days_back=days_back,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=error,
                ),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "result": HistorySearchResult(
                        entries=[],
                        query=query.query,
                        total_found=0,
                        search_type="semantic",
                    ).model_dump()
                },
            )

        # Rank entries by semantic relevance and recency
        scored_entries = rank_by_recency_and_relevance(entries, query.query)

        all_relevant = [
            (entry, score) for entry, score in scored_entries if score > 0.1
        ]
        total_found = len(all_relevant)

        top_entries = []
        for entry, score in all_relevant:
            entry.relevance_score = score
            top_entries.append(entry)
            if not unlimited and len(top_entries) >= query.max_results:
                break

        result = HistorySearchResult(
            entries=top_entries,
            query=query.query,
            total_found=total_found,
            search_type="semantic",
        )

        return ToolResult(ok=True, data={"result": result.model_dump()})

    def get_summary_by_period(
        self,
        browser: str = "both",
        period: str = "week",
        query: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> ToolResult:
        """Get browsing summary for a time period.

        Args:
            browser: 'chrome', 'firefox', or 'both'
            period: 'today', 'week', 'month', or 'year' — ignored when
                    start_date/end_date are provided
            query: Optional keyword filter — only count entries matching this
                   topic, e.g. "youtube"
            start_date: Optional start date YYYY-MM-DD
            end_date:   Optional end date   YYYY-MM-DD

        Returns:
            Result with TimePeriodSummary or error
        """
        if start_date or end_date:
            try:
                start = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None
                end   = datetime.strptime(end_date,   "%Y-%m-%d").date() if end_date   else datetime.now().date()
            except ValueError:
                return ToolResult(
                    ok=False,
                    error=ErrorInfo(
                        code=errors.BROWSER_HISTORY_ERROR,
                        message="Invalid date format. Use YYYY-MM-DD",
                    ),
                )
            today = datetime.now().date()
            days_back = (today - start).days if start else None
        else:
            days_back = self._get_days_back(period)
            start = None
            end   = datetime.now().date()

        entries, error = get_browser_history(
            browser=browser,
            limit=None,
            days_back=days_back,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=error,
                ),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "summary": TimePeriodSummary(
                        period=period,
                        total_visits=0,
                        unique_domains=0,
                        top_domains=[],
                        most_visited_entries=[],
                    ).model_dump()
                },
            )

        if start:
            entries = [e for e in entries if start <= e.visit_time.date() <= end]

        if query and query.strip():
            entries = [e for e in entries if self._matches_query(e, query)]

        # Analyse entries
        domain_visits: dict[str, int] = {}
        for entry in entries:
            try:
                domain = self._extract_domain(entry.url)
                domain_visits[domain] = domain_visits.get(domain, 0) + 1
            except Exception:
                continue

        top_domains = sorted(domain_visits.items(), key=lambda x: x[1], reverse=True)
        top_domain_names = [d[0] for d in top_domains[:5]]

        entries_by_visits = sorted(
            entries, key=lambda e: (e.visit_count, e.visit_time), reverse=True
        )
        most_visited = entries_by_visits[:10]

        period_label = f"{start_date} – {end_date}" if start_date or end_date else f"last {period}"
        summary = TimePeriodSummary(
            period=period_label,
            total_visits=len(entries),
            unique_domains=len(domain_visits),
            top_domains=top_domain_names,
            most_visited_entries=most_visited,
        )

        return ToolResult(ok=True, data={"summary": summary.model_dump()})

    def search_by_exact_date(
        self,
        date: str,
        query: str = "",
        browser: str = "both",
        max_results: int = 10,
    ) -> ToolResult:
        """Search browser history for a specific date.

        Args:
            date: Date in format YYYY-MM-DD
            query: Optional search query; empty string returns all entries for that date
            browser: 'chrome', 'firefox', or 'both'
            max_results: Maximum results to return (0 = unlimited)

        Returns:
            Result with HistorySearchResult or error
        """
        try:
            target_date = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Invalid date format. Use YYYY-MM-DD (got: {date})",
                ),
            )

        today = datetime.now().date()
        days_diff = (today - target_date).days

        if days_diff < 0:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Date cannot be in the future ({date})",
                ),
            )

        # +1 ensures the target date itself is included in the fetch window
        entries, error = get_browser_history(
            browser=browser,
            limit=None,
            days_back=days_diff + 1,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=error,
                ),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "result": HistorySearchResult(
                        entries=[],
                        query=query,
                        total_found=0,
                        search_type="exact_date",
                    ).model_dump()
                },
            )

        unlimited = max_results == 0

        filtered = [
            e for e in entries
            if e.visit_time.date() == target_date and self._matches_query(e, query)
        ]
        total_found = len(filtered)

        if not unlimited:
            filtered = filtered[:max_results]

        result = HistorySearchResult(
            entries=filtered,
            query=query,
            total_found=total_found,
            search_type="exact_date",
        )

        return ToolResult(ok=True, data={"result": result.model_dump()})

    def search_by_date_range(
        self,
        start_date: str,
        end_date: str,
        query: str = "",
        browser: str = "both",
        max_results: int = 50,
    ) -> ToolResult:
        """Search browser history for a date range.

        Args:
            start_date: Start date in format YYYY-MM-DD
            end_date: End date in format YYYY-MM-DD
            query: Optional keyword filter; empty string returns all entries in range
            browser: 'chrome', 'firefox', or 'both'
            max_results: Maximum results to return (0 = unlimited).

        Returns:
            Result with HistorySearchResult or error
        """
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end   = datetime.strptime(end_date,   "%Y-%m-%d").date()
        except ValueError:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message="Invalid date format. Use YYYY-MM-DD",
                ),
            )

        if start > end:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Start date cannot be after end date ({start_date} > {end_date})",
                ),
            )

        today = datetime.now().date()
        if start > today:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=f"Start date cannot be in the future ({start_date})",
                ),
            )

        days_back = (today - start).days + 1  # +1 to include start_date itself

        entries, error = get_browser_history(
            browser=browser,
            limit=None,
            days_back=max(1, days_back),
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(
                    code=errors.BROWSER_HISTORY_ERROR,
                    message=error,
                ),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "result": HistorySearchResult(
                        entries=[],
                        query=query,
                        total_found=0,
                        search_type="date_range",
                    ).model_dump()
                },
            )

        unlimited = max_results == 0

        filtered = [
            e for e in entries
            if start <= e.visit_time.date() <= end and self._matches_query(e, query)
        ]
        total_found = len(filtered)

        if not unlimited:
            filtered = filtered[:max_results]

        result = HistorySearchResult(
            entries=filtered,
            query=query,
            total_found=total_found,
            search_type="date_range",
        )

        return ToolResult(ok=True, data={"result": result.model_dump()})

    def search_by_visit_count(
        self,
        query: str = "",
        browser: str = "both",
        time_period: str = "any",
        min_visits: int = 2,
        max_results: int = 20,
    ) -> ToolResult:
        """Return entries sorted by visit_count, optionally filtered by topic.

        Args:
            query: Optional keyword filter (empty = all entries)
            browser: 'chrome', 'firefox', or 'both'
            time_period: 'today', 'week', 'month', 'year', or 'any'
            min_visits: Only include entries visited at least this many times
            max_results: Maximum entries to return (0 = unlimited)

        Returns:
            Result with HistorySearchResult sorted by visit_count descending
        """
        days_back = self._get_days_back(time_period)
        entries, error = get_browser_history(
            browser=browser,
            limit=None,
            days_back=days_back,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(code=errors.BROWSER_HISTORY_ERROR, message=error),
            )

        if not entries:
            return ToolResult(
                ok=True,
                data={
                    "result": HistorySearchResult(
                        entries=[],
                        query=query,
                        total_found=0,
                        search_type="visit_count",
                    ).model_dump()
                },
            )

        filtered = [
            e for e in entries
            if e.visit_count >= min_visits and self._matches_query(e, query)
        ]
        filtered.sort(key=lambda e: e.visit_count, reverse=True)

        total_found = len(filtered)
        unlimited = max_results == 0
        if not unlimited:
            filtered = filtered[:max_results]

        return ToolResult(
            ok=True,
            data={
                "result": HistorySearchResult(
                    entries=filtered,
                    query=query,
                    total_found=total_found,
                    search_type="visit_count",
                ).model_dump()
            },
        )

    def search_by_domain(
        self,
        domain: str,
        query: str = "",
        browser: str = "both",
        time_period: str = "any",
        max_results: int = 50,
    ) -> ToolResult:
        """Return entries from a specific domain, optionally filtered by keyword.

        Args:
            domain: Domain to filter by, e.g. 'youtube.com' or 'www.youtube.com'
            query: Optional additional keyword filter
            browser: 'chrome', 'firefox', or 'both'
            time_period: 'today', 'week', 'month', 'year', or 'any'
            max_results: Maximum entries to return (0 = unlimited)

        Returns:
            Result with HistorySearchResult
        """
        days_back = self._get_days_back(time_period)
        entries, error = get_browser_history(
            browser=browser,
            limit=None,
            days_back=days_back,
        )

        if error:
            return ToolResult(
                ok=False,
                error=ErrorInfo(code=errors.BROWSER_HISTORY_ERROR, message=error),
            )

        domain_lower = domain.lower().lstrip("www.")
        filtered = [
            e for e in (entries or [])
            if domain_lower in self._extract_domain(e.url).lower()
            and self._matches_query(e, query)
        ]
        filtered.sort(key=lambda e: e.visit_time, reverse=True)

        total_found = len(filtered)
        unlimited = max_results == 0
        if not unlimited:
            filtered = filtered[:max_results]

        return ToolResult(
            ok=True,
            data={
                "result": HistorySearchResult(
                    entries=filtered,
                    query=f"domain:{domain} {query}".strip(),
                    total_found=total_found,
                    search_type="domain",
                ).model_dump()
            },
        )

    def search_history(self, query: BrowserHistoryQuery, verify_content: bool = False) -> ToolResult:
        """Main search method - delegates to keyword or similarity-based search.

        Use semantic_search=True for natural-language questions
        (e.g. "where did I read about machine learning?").
        Use semantic_search=False (default) for exact terms, names, URLs
        (e.g. "Miami Boys Choir", "youtube.com/watch").

        Args:
            query: BrowserHistoryQuery with search parameters
            verify_content: If True, verify results by scraping content.
                            Default should be False to avoid unnecessary network requests.

        Returns:
            Result with HistorySearchResult or error
        """
        if query.semantic_search:
            return self.search_by_semantic(query)
        else:
            return self.search_by_keyword(query, verify_content=verify_content)

    @staticmethod
    def _get_days_back(time_period: str) -> Optional[int]:
        """Convert time period string to number of days.

        Raises ValueError for unrecognised time_period values.
        """
        period_map = {
            "today": 1,
            "week": 7,
            "month": 30,
            "year": 365,
            "any": None,
        }
        if time_period not in period_map:
            raise ValueError(
                f"Unknown time_period '{time_period}'. "
                f"Valid values: {list(period_map.keys())}"
            )
        return period_map[time_period]

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL."""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc or url
        except Exception:
            return url
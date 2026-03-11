"""Tests for browser history service."""

from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
import pytest

from services.browser_history_service import BrowserHistoryService
from models.history_models import (
    BrowserHistoryQuery,
    HistoryEntry,
    HistorySearchResult,
)


@pytest.fixture
def browser_history_service():
    """Create a BrowserHistoryService instance."""
    return BrowserHistoryService()


@pytest.fixture
def sample_history_entries():
    """Create sample history entries for testing."""
    now = datetime.now()
    return [
        HistoryEntry(
            url="https://www.example.com/css-guide",
            title="Complete CSS Guide - CSS Tricks",
            visit_time=now - timedelta(days=5),
            visit_count=3,
            browser="chrome",
        ),
        HistoryEntry(
            url="https://developer.mozilla.org/css",
            title="CSS: Cascading Style Sheets - MDN",
            visit_time=now - timedelta(days=10),
            visit_count=1,
            browser="chrome",
        ),
        HistoryEntry(
            url="https://stackoverflow.com/questions/css",
            title="CSS Questions - Stack Overflow",
            visit_time=now - timedelta(days=15),
            visit_count=5,
            browser="firefox",
        ),
        HistoryEntry(
            url="https://github.com/styled-components/styled-components",
            title="styled-components - GitHub",
            visit_time=now - timedelta(days=20),
            visit_count=2,
            browser="chrome",
        ),
        HistoryEntry(
            url="https://www.python.org/docs",
            title="Python Documentation",
            visit_time=now - timedelta(days=3),
            visit_count=10,
            browser="chrome",
        ),
    ]


def test_search_by_keyword_basic(browser_history_service, sample_history_entries):
    """Test basic keyword search."""
    query = BrowserHistoryQuery(query="CSS", max_results=5, semantic_search=False)
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_keyword(query)
    
    assert result.ok is True
    assert "result" in result.data
    
    search_result = result.data["result"]
    assert search_result["search_type"] == "keyword"
    assert len(search_result["entries"]) > 0
    assert search_result["total_found"] > 0
    assert search_result["query"] == "CSS"


def test_search_by_keyword_no_results(browser_history_service):
    """Test keyword search with no results."""
    query = BrowserHistoryQuery(
        query="nonexistent-keyword-xyz",
        max_results=10,
        semantic_search=False,
    )
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = ([], "")
        result = browser_history_service.search_by_keyword(query)
    
    assert result.ok is True
    assert result.data["result"]["total_found"] == 0
    assert len(result.data["result"]["entries"]) == 0


def test_search_by_keyword_with_error(browser_history_service):
    """Test keyword search when browser history is unavailable."""
    query = BrowserHistoryQuery(query="CSS", max_results=10)
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = ([], "Failed to read Chrome history")
        result = browser_history_service.search_by_keyword(query)
    
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == "browser_history_error"


def test_search_by_semantic_basic(browser_history_service, sample_history_entries):
    """Test basic semantic search."""
    query = BrowserHistoryQuery(
        query="where did I read about CSS",
        max_results=5,
        semantic_search=True,
    )
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_semantic(query)
    
    assert result.ok is True
    assert "result" in result.data
    
    search_result = result.data["result"]
    assert search_result["search_type"] == "semantic"
    # Should find CSS-related pages
    assert len(search_result["entries"]) > 0


def test_search_by_semantic_with_relevance_scores(
    browser_history_service, sample_history_entries
):
    """Test that semantic search assigns relevance scores."""
    query = BrowserHistoryQuery(
        query="CSS styling",
        max_results=10,
        semantic_search=True,
    )
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_semantic(query)
    
    assert result.ok is True
    entries = result.data["result"]["entries"]
    
    # All entries should have relevance scores
    for entry in entries:
        assert entry.get("relevance_score") is not None
        assert 0 <= entry["relevance_score"] <= 1


def test_search_history_delegates_to_keyword(browser_history_service):
    """Test that search_history delegates to keyword search when semantic_search=False."""
    query = BrowserHistoryQuery(query="test", semantic_search=False)
    
    with patch.object(
        browser_history_service, "search_by_keyword"
    ) as mock_keyword:
        mock_keyword.return_value = Mock(ok=True)
        browser_history_service.search_history(query)
        mock_keyword.assert_called_once_with(query, verify_content=False)


def test_search_history_delegates_to_semantic(browser_history_service):
    """Test that search_history delegates to semantic search when semantic_search=True."""
    query = BrowserHistoryQuery(query="test", semantic_search=True)
    
    with patch.object(
        browser_history_service, "search_by_semantic"
    ) as mock_semantic:
        mock_semantic.return_value = Mock(ok=True)
        browser_history_service.search_history(query)
        mock_semantic.assert_called_once_with(query)


def test_get_summary_by_period_week(browser_history_service, sample_history_entries):
    """Test getting browsing summary for a week."""
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.get_summary_by_period(period="week")
    
    assert result.ok is True
    assert "summary" in result.data
    
    summary = result.data["summary"]
    assert summary["period"] == "last week"
    assert summary["total_visits"] > 0
    assert summary["unique_domains"] > 0
    assert len(summary["top_domains"]) > 0
    assert len(summary["most_visited_entries"]) > 0


def test_get_summary_by_period_different_periods(
    browser_history_service, sample_history_entries
):
    """Test summary for different time periods."""
    periods = ["today", "week", "month", "year"]
    
    for period in periods:
        with patch("services.browser_history_service.get_browser_history") as mock_get:
            mock_get.return_value = (sample_history_entries, "")
            result = browser_history_service.get_summary_by_period(period=period)
        
        assert result.ok is True
        assert f"last {period}" in result.data["summary"]["period"]


def test_get_summary_by_period_empty(browser_history_service):
    """Test summary with no history."""
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = ([], "")
        result = browser_history_service.get_summary_by_period()
    
    assert result.ok is True
    summary = result.data["summary"]
    assert summary["total_visits"] == 0
    assert summary["unique_domains"] == 0
    assert len(summary["top_domains"]) == 0


def test_get_days_back():
    """Test conversion of time periods to days."""
    assert BrowserHistoryService._get_days_back("today") == 1
    assert BrowserHistoryService._get_days_back("week") == 7
    assert BrowserHistoryService._get_days_back("month") == 30
    assert BrowserHistoryService._get_days_back("year") == 365
    assert BrowserHistoryService._get_days_back("any") is None
    with pytest.raises(ValueError):
        BrowserHistoryService._get_days_back("invalid")


def test_extract_domain():
    """Test domain extraction from URLs."""
    assert (
        BrowserHistoryService._extract_domain("https://www.example.com/path")
        == "www.example.com"
    )
    assert (
        BrowserHistoryService._extract_domain("https://github.com/user/repo")
        == "github.com"
    )
    assert (
        BrowserHistoryService._extract_domain("http://localhost:8000/page")
        == "localhost:8000"
    )


def test_search_respects_max_results(browser_history_service, sample_history_entries):
    """Test that search respects max_results parameter."""
    query = BrowserHistoryQuery(
        query="CSS",
        max_results=2,
        semantic_search=False,
    )
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_keyword(query)
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) <= 2


def test_search_unlimited_max_results_zero_returns_all_matches(browser_history_service, sample_history_entries):
    """max_results=0 should return all matches (no slicing)."""
    query = BrowserHistoryQuery(query="css", max_results=0, semantic_search=False)

    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_keyword(query, verify_content=False)

    assert result.ok is True
    entries = result.data["result"]["entries"]
    # In sample data there are 3 CSS-related entries
    assert len(entries) == 3


def test_search_unlimited_with_verify_content_is_invalid_input(sample_history_entries):
    """To avoid scraping everything, unlimited + verify_content should be rejected."""
    mock_cache = Mock()
    service = BrowserHistoryService(page_cache_service=mock_cache)
    query = BrowserHistoryQuery(query="css", max_results=0, semantic_search=False)

    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = service.search_by_keyword(query, verify_content=True)

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == "invalid_input"


def test_search_respects_browser_filter(browser_history_service):
    """Test that search passes browser filter to get_browser_history."""
    query = BrowserHistoryQuery(query="test", browser="firefox", max_results=10)
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = ([], "")
        browser_history_service.search_by_keyword(query)
        
        # Check that browser parameter was passed
        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args[1]
        assert call_kwargs["browser"] == "firefox"


def test_search_respects_time_period(browser_history_service):
    """Test that search respects time_period filter."""
    query = BrowserHistoryQuery(
        query="test",
        time_period="week",
        max_results=10,
    )
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = ([], "")
        browser_history_service.search_by_keyword(query)
        
        # Check that days_back was calculated correctly
        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args[1]
        assert call_kwargs["days_back"] == 7


def test_case_insensitive_keyword_search(browser_history_service):
    """Test that keyword search is case-insensitive."""
    now = datetime.now()
    entries = [
        HistoryEntry(
            url="https://example.com",
            title="CSS Guide",
            visit_time=now,
            visit_count=1,
            browser="chrome",
        ),
    ]
    
    for query_text in ["CSS", "css", "Css", "cSs"]:
        query = BrowserHistoryQuery(query=query_text, semantic_search=False)
        
        with patch("services.browser_history_service.get_browser_history") as mock_get:
            mock_get.return_value = (entries, "")
            result = browser_history_service.search_by_keyword(query)
        
        assert result.ok is True
        assert len(result.data["result"]["entries"]) == 1


def test_search_by_exact_date_valid(browser_history_service, sample_history_entries):
    """Test search by exact date with valid date."""
    target_date = sample_history_entries[0].visit_time.date()
    date_str = target_date.strftime("%Y-%m-%d")
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_exact_date(
            query="CSS", date=date_str, browser="chrome", max_results=10
        )

        # Should not pre-limit by count (can miss the target date)
        call_kwargs = mock_get.call_args[1]
        assert call_kwargs["limit"] is None
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) == 1  # Only first entry matches date
    assert result.data["result"]["search_type"] == "exact_date"


def test_search_by_exact_date_invalid_format(browser_history_service):
    """Test search by exact date with invalid date format."""
    result = browser_history_service.search_by_exact_date(
        query="CSS", date="2025/02/18", browser="chrome"
    )
    
    assert result.ok is False
    assert "Invalid date format" in result.error.message


def test_search_by_exact_date_future_date(browser_history_service):
    """Test search by exact date with future date."""
    future_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    
    result = browser_history_service.search_by_exact_date(
        query="CSS", date=future_date, browser="chrome"
    )
    
    assert result.ok is False
    assert "cannot be in the future" in result.error.message


def test_search_by_exact_date_no_results(browser_history_service, sample_history_entries):
    """Test search by exact date with no matching results."""
    # Use a date that won't match any entries
    old_date = (datetime.now() - timedelta(days=100)).strftime("%Y-%m-%d")
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_exact_date(
            query="CSS", date=old_date, browser="chrome"
        )
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) == 0


def test_search_by_date_range_valid(browser_history_service, sample_history_entries):
    """Test search by date range with valid dates."""
    start_date = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
    end_date = (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d")
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_date_range(
            query="CSS",
            start_date=start_date,
            end_date=end_date,
            browser="chrome",
            max_results=10,
        )

        # Should not pre-limit by count (can miss the range)
        call_kwargs = mock_get.call_args[1]
        assert call_kwargs["limit"] is None
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) >= 1
    assert result.data["result"]["search_type"] == "date_range"


def test_search_by_date_range_invalid_format(browser_history_service):
    """Test search by date range with invalid date format."""
    result = browser_history_service.search_by_date_range(
        query="CSS",
        start_date="02-18-2025",
        end_date="2025-02-20",
        browser="chrome",
    )
    
    assert result.ok is False
    assert "Invalid date format" in result.error.message


def test_search_by_date_range_start_after_end(browser_history_service):
    """Test search by date range where start is after end."""
    result = browser_history_service.search_by_date_range(
        query="CSS",
        start_date="2025-02-20",
        end_date="2025-02-10",
        browser="chrome",
    )
    
    assert result.ok is False
    assert "Start date cannot be after end date" in result.error.message


def test_search_by_date_range_future_start(browser_history_service):
    """Test search by date range with future start date."""
    future_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    end_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    
    result = browser_history_service.search_by_date_range(
        query="CSS",
        start_date=future_date,
        end_date=end_date,
        browser="chrome",
    )
    
    assert result.ok is False
    assert "cannot be in the future" in result.error.message


def test_search_by_date_range_no_results(browser_history_service, sample_history_entries):
    """Test search by date range with no matching results."""
    # Use dates that won't match any entries
    start_date = (datetime.now() - timedelta(days=200)).strftime("%Y-%m-%d")
    end_date = (datetime.now() - timedelta(days=100)).strftime("%Y-%m-%d")
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (sample_history_entries, "")
        result = browser_history_service.search_by_date_range(
            query="CSS",
            start_date=start_date,
            end_date=end_date,
            browser="chrome",
        )
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) == 0


def test_search_by_exact_date_query_filtering(browser_history_service):
    """Test that search by exact date filters by query correctly."""
    now = datetime.now()
    target_date = now.date()
    
    entries = [
        HistoryEntry(
            url="https://example.com/css",
            title="CSS Tutorial",
            visit_time=now,
            visit_count=1,
            browser="chrome",
        ),
        HistoryEntry(
            url="https://example.com/python",
            title="Python Guide",
            visit_time=now,
            visit_count=1,
            browser="chrome",
        ),
    ]
    
    date_str = target_date.strftime("%Y-%m-%d")
    
    with patch("services.browser_history_service.get_browser_history") as mock_get:
        mock_get.return_value = (entries, "")
        result = browser_history_service.search_by_exact_date(
            query="CSS", date=date_str, browser="chrome"
        )
    
    assert result.ok is True
    assert len(result.data["result"]["entries"]) == 1
    assert "CSS" in result.data["result"]["entries"][0]["title"]


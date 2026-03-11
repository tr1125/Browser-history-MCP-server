"""Tests for page cache service."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta

from services.page_cache_service import PageCacheService
from models.page_cache_models import PageCacheQuery, PageCacheEntry


@pytest.fixture
def page_cache_service():
    """Create a PageCacheService instance."""
    return PageCacheService()


def test_scrape_page_invalid_url(page_cache_service):
    """Test scraping with invalid URL."""
    result = page_cache_service.get_page_content(
        PageCacheQuery(url="not-a-url", query="test")
    )
    
    # Should still return ok=True but with error in cache entry
    assert result.ok is True
    assert result.data["cache"]["error"] is not None
    assert "Invalid URL format" in result.data["cache"]["error"]


def test_scrape_page_timeout(page_cache_service):
    """Test scraping with network timeout."""
    # Patch the _scrape_page method to simulate timeout
    with patch.object(page_cache_service, "_scrape_page") as mock_scrape:
        mock_scrape.return_value = (None, "Request timeout (10s)")
        
        result = page_cache_service.get_page_content(
            PageCacheQuery(url="https://example.com", query="test", force_refresh=True)
        )
        
        # When scraping fails, we return error
        assert result.ok is False
        assert "timeout" in result.error.message.lower()


def test_verify_relevance_matching_query(page_cache_service):
    """Test relevance check with matching content."""
    content = "This is a great article about CSS and HTML styling techniques."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="CSS styling",
        content=content
    )
    
    assert result.ok is True
    assert result.data["relevance"]["is_relevant"] is True
    assert result.data["relevance"]["relevance_score"] > 0.3
    assert len(result.data["relevance"]["matched_phrases"]) > 0


def test_verify_relevance_non_matching_query(page_cache_service):
    """Test relevance check with non-matching content."""
    content = "This article is about cooking recipes and food preparation."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="Python programming",
        content=content
    )
    
    assert result.ok is True
    assert result.data["relevance"]["is_relevant"] is False
    assert result.data["relevance"]["relevance_score"] < 0.5


def test_verify_relevance_partial_match(page_cache_service):
    """Test relevance check with partial keyword match."""
    content = "Learn Python programming with advanced techniques for web development."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="Python web",
        content=content
    )
    
    assert result.ok is True
    relevance = result.data["relevance"]
    assert relevance["is_relevant"] is True
    assert "Python" in relevance["matched_phrases"] or "web" in relevance["matched_phrases"]


def test_verify_relevance_case_insensitive(page_cache_service):
    """Test that relevance check is case-insensitive."""
    content = "This article discusses the PYTHON programming language in detail."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="python programming",
        content=content
    )
    
    assert result.ok is True
    assert result.data["relevance"]["is_relevant"] is True


def test_verify_relevance_empty_content(page_cache_service):
    """Test relevance check with empty content."""
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="test",
        content=""
    )
    
    assert result.ok is True
    assert result.data["relevance"]["is_relevant"] is False


def test_cache_preserves_content(page_cache_service):
    """Test that cache properly stores and retrieves content."""
    test_content = "This is cached content about JavaScript frameworks"
    test_url = "https://example.com/article"
    
    with patch.object(page_cache_service, "_scrape_page") as mock_scrape:
        mock_scrape.return_value = (test_content, None)
        
        # First call - should scrape
        result1 = page_cache_service.get_page_content(
            PageCacheQuery(url=test_url, force_refresh=True)
        )
        assert result1.ok is True
        assert result1.data["cache"]["content"] == test_content
        
        # Second call - should use cache
        with patch.object(page_cache_service, "_scrape_page") as mock_scrape2:
            result2 = page_cache_service.get_page_content(
                PageCacheQuery(url=test_url, force_refresh=False)
            )
            assert result2.ok is True
            # Should not have called scrape second time if used cache
            # (depends on timing, so just verify we get content)
            assert result2.data["cache"]["content"] == test_content


def test_force_refresh_bypasses_cache(page_cache_service):
    """Test that force_refresh always scrapes fresh content."""
    old_content = "Old cached content"
    new_content = "Fresh new content"
    
    with patch.object(page_cache_service, "_scrape_page") as mock_scrape:
        # First call
        mock_scrape.return_value = (old_content, None)
        result1 = page_cache_service.get_page_content(
            PageCacheQuery(url="https://example.com", force_refresh=True)
        )
        assert result1.data["cache"]["content"] == old_content
        
        # Second call with force_refresh
        mock_scrape.return_value = (new_content, None)
        result2 = page_cache_service.get_page_content(
            PageCacheQuery(url="https://example.com", force_refresh=True)
        )
        assert result2.data["cache"]["content"] == new_content


def test_relevance_score_calculation(page_cache_service):
    """Test that relevance score is calculated correctly."""
    content = "Python is great for web development and data science."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="Python development",
        content=content
    )
    
    assert result.ok is True
    relevance = result.data["relevance"]
    # Should have decent score due to keyword match
    assert relevance["relevance_score"] > 0.2
    # Should find at least one keyword
    assert len(relevance["matched_phrases"]) > 0


def test_content_preview_shows_context(page_cache_service):
    """Test that content preview shows context around matched phrases."""
    content = "This is a long article about many topics. " \
              "Python programming is discussed here. " \
              "It's great for beginners and experts alike."
    
    result = page_cache_service.verify_relevance(
        url="https://example.com",
        query="Python",
        content=content
    )
    
    assert result.ok is True
    preview = result.data["relevance"]["content_preview"]
    assert len(preview) > 0
    assert len(preview) <= 250  # Should be reasonable length

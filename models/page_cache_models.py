"""Models for page content caching."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class PageCacheEntry(BaseModel):
    """Cached page content."""

    model_config = ConfigDict(json_schema_extra={
        "example": {
            "url": "https://example.com/article",
            "content": "Article text here...",
            "title": "Example Article",
            "description": "A great article about...",
            "scraped_at": "2025-02-18T10:30:00",
            "browser": "chrome",
        }
    })

    url: str = Field(..., description="URL of the page")
    content: str = Field(..., description="Extracted text content")
    title: str = Field(..., description="Page title")
    description: Optional[str] = Field(None, description="Meta description if available")
    scraped_at: datetime = Field(default_factory=datetime.now, description="When scraped")
    browser: str = Field(default="chrome", description="Which browser this came from")
    error: Optional[str] = Field(None, description="Error message if scraped")


class PageRelevanceCheck(BaseModel):
    """Result of checking if page content matches query."""

    url: str = Field(..., description="URL checked")
    is_relevant: bool = Field(..., description="Does content match query?")
    relevance_score: float = Field(
        ..., description="Score 0.0-1.0 based on keyword/phrase matches"
    )
    matched_phrases: list[str] = Field(
        default_factory=list, description="Phrases from query found in content"
    )
    content_preview: str = Field(
        ..., description="Preview of matching content (first 200 chars)"
    )


class PageCacheQuery(BaseModel):
    """Query for cached page content."""

    url: str = Field(..., description="URL to scrape")
    query: Optional[str] = Field(
        None, description="Search query to verify against content"
    )
    force_refresh: bool = Field(
        default=False, description="Skip cache, always scrape fresh"
    )

"""Browser history data models."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class BrowserHistoryQuery(BaseModel):
    """Query parameters for browser history search."""

    query: str = Field(
        ...,
        description="Search query - can be keyword or natural language question",
        min_length=1,
        max_length=500,
    )
    time_period: Optional[str] = Field(
        default="any",
        description="Time period: 'today', 'week', 'month', 'year', or 'any'",
        pattern="^(today|week|month|year|any)$",
    )
    max_results: int = Field(
        default=10,
        description="Maximum number of results to return (0 = unlimited)",
        ge=0,
        le=10000,
    )
    browser: str = Field(
        default="chrome",
        description="Browser to search: 'chrome', 'firefox', or 'both'",
        pattern="^(chrome|firefox|both)$",
    )
    semantic_search: bool = Field(
        default=False,
        description="Use semantic/NLP-based search instead of keyword search",
    )


class HistoryEntry(BaseModel):
    """Single browser history entry."""

    url: str = Field(..., description="Website URL")
    title: str = Field(..., description="Page title")
    visit_time: datetime = Field(..., description="When the page was visited")
    visit_count: int = Field(default=1, description="Number of visits to this URL")
    browser: str = Field(..., description="Which browser (chrome or firefox)")
    relevance_score: Optional[float] = Field(
        default=None, description="Relevance score for search results (0-1)"
    )


class HistorySearchResult(BaseModel):
    """Result of a history search."""

    entries: list[HistoryEntry] = Field(..., description="Matching history entries")
    query: str = Field(..., description="The search query used")
    total_found: int = Field(..., description="Total number of matching entries")
    search_type: str = Field(..., description="Type of search: 'keyword' or 'semantic'")


class TimePeriodSummary(BaseModel):
    """Summary of browsing activity for a time period."""

    period: str = Field(..., description="The time period (e.g., 'last 7 days')")
    total_visits: int = Field(..., description="Total page visits in this period")
    unique_domains: int = Field(..., description="Number of unique domains visited")
    top_domains: list[str] = Field(
        ..., description="Top 5 most visited domains", max_length=5
    )
    most_visited_entries: list[HistoryEntry] = Field(
        ..., description="Most visited pages", max_length=10
    )

from __future__ import annotations

import asyncio
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv

from services.browser_history_service import BrowserHistoryService
from services.page_cache_service import PageCacheService
from models.history_models import BrowserHistoryQuery
from utils.logging import log_search, log_summary, log_error

env_path = "."
load_dotenv(dotenv_path=env_path, override=False)

mcp = FastMCP("browser-history-mcp-server")

page_cache = PageCacheService()
browser_history = BrowserHistoryService(page_cache_service=page_cache)


@mcp.tool(description="""
Search browser history by keyword or semantic search.

Use when:
- Looking for pages visited with specific keywords, names, or URLs.
- Answering questions like "where did I read about CSS?"

Inputs:
- query: search term or natural language question (required)
- time_period: 'today', 'week', 'month', 'year', or 'any' (default: any)
- max_results: maximum entries to return (0 = unlimited; default: 10)
- browser: 'chrome', 'firefox', or 'both' (default: chrome)
- semantic_search:
    false (default) — fast token match; best for names, titles, URLs
                      e.g. "Miami Boys Choir", "youtube.com/watch"
    true            — token-overlap similarity with recency weighting; best for natural-language questions
                      e.g. "where did I read about machine learning?"
- verify_content: scrape pages to confirm content matches query (default: false).
                  Set true only when precision matters more than speed.
                  Must be false when max_results=0.

Returns (ToolResult):
- ok=true: data.result with HistoryEntry list; total_found = true count before truncation
- ok=false: error.code and message if browser history unavailable
LANGUAGE NOTE: If the user's query is in Hebrew, call this tool TWICE —
once with the Hebrew term and once with its English translation — then
combine and deduplicate results before answering.
Example: 'פרחי מיאמי' → call with 'פרחי מיאמי', then call with 'Miami Boys Choir'.
""")
async def search_browser_history(
    query: str,
    time_period: str = "any",
    max_results: int = 10,
    browser: str = "chrome",
    semantic_search: bool = False,
    verify_content: bool = False,
) -> dict:
    search_query = BrowserHistoryQuery(
        query=query,
        time_period=time_period,
        max_results=max_results,
        browser=browser,
        semantic_search=semantic_search,
    )
    res = await asyncio.to_thread(
        browser_history.search_history, search_query, verify_content
    )

    results_count = len(res.data.get("result", {}).get("entries", [])) if res.ok else 0
    log_search(
        f"{query} (verified={verify_content})",
        browser,
        semantic_search,
        results_count,
    )

    return res.model_dump()


@mcp.tool(description="""
Get browsing activity summary for a time period.

Use when:
- Analysing browsing patterns or most-visited domains.
- Getting an overview of recent activity.
- Summarising activity for a specific topic (e.g. "YouTube this month").
- Summarising a custom date range (e.g. "February 2026").

Inputs:
- browser: 'chrome', 'firefox', or 'both' (default: both)
- period: 'today', 'week', 'month', or 'year' (default: week)
          Ignored when start_date/end_date are provided.
- start_date: optional start of custom range YYYY-MM-DD
- end_date:   optional end   of custom range YYYY-MM-DD
- query:      optional keyword to restrict summary to a topic
              e.g. query="youtube" for YouTube-only activity

Returns (ToolResult):
- ok=true: data.summary with total_visits, unique_domains, top_domains, most_visited_entries
- ok=false: error if browser history unavailable
""")
async def get_browsing_summary(
    browser: str = "both",
    period: str = "week",
    start_date: str = "",
    end_date: str = "",
    query: str = "",
) -> dict:
    res = await asyncio.to_thread(
        browser_history.get_summary_by_period,
        browser,
        period,
        query or None,
        start_date or None,
        end_date or None,
    )

    if res.ok:
        summary = res.data.get("summary", {})
        log_summary(browser, period, summary.get("unique_domains", 0))
    else:
        log_error("SUMMARY", res.error.message if res.error else "Unknown error")

    return res.model_dump()


@mcp.tool(description="""
Search browser history for a specific date.

Use when:
- Finding what you visited on a specific day.
- Answering "what did I look at on 2026-02-20?"

Inputs:
- date:        specific date YYYY-MM-DD (required)
- query:       optional keyword filter; omit or pass "" to return ALL entries for that date
- browser:     'chrome', 'firefox', or 'both' (default: chrome)
- max_results: 0 = unlimited (default: 10)

Returns (ToolResult):
- ok=true: data.result with HistoryEntry objects; total_found = true count before truncation
- ok=false: error for invalid or future date
""")
async def search_by_exact_date(
    date: str,
    query: str = "",
    browser: str = "chrome",
    max_results: int = 10,
) -> dict:
    res = await asyncio.to_thread(
        browser_history.search_by_exact_date, date, query, browser, max_results
    )

    results_count = len(res.data.get("result", {}).get("entries", [])) if res.ok else 0
    log_search(f"{query} (date: {date})", browser, False, results_count)

    return res.model_dump()


@mcp.tool(description="""
Search browser history for a date range.

Use when:
- Finding pages visited during a specific period.
- Answering "what did I read between 2026-02-10 and 2026-02-20?"

Inputs:
- start_date:  start of range YYYY-MM-DD (required)
- end_date:    end   of range YYYY-MM-DD (required)
- query:       optional keyword filter; omit or pass "" to return ALL entries in range
- browser:     'chrome', 'firefox', or 'both' (default: chrome)
- max_results: 0 = unlimited (default: 50 — raised from 10 to avoid silent truncation)

Returns (ToolResult):
- ok=true: data.result with HistoryEntry objects; total_found = true count before truncation
- ok=false: error for invalid dates or start > end
""")
async def search_by_date_range(
    start_date: str,
    end_date: str,
    query: str = "",
    browser: str = "chrome",
    max_results: int = 50,
) -> dict:
    res = await asyncio.to_thread(
        browser_history.search_by_date_range,
        start_date,
        end_date,
        query,
        browser,
        max_results,
    )

    results_count = len(res.data.get("result", {}).get("entries", [])) if res.ok else 0
    log_search(
        f"{query} (dates: {start_date} to {end_date})", browser, False, results_count
    )

    return res.model_dump()


@mcp.tool(description="""
Return pages sorted by visit count — most-visited first.

Use when:
- Answering "which YouTube video did I watch the most?"
- Finding frequently-revisited pages on a topic.
- Identifying habitual browsing patterns.

Inputs:
- query:       optional keyword / topic filter (default: "" = all pages)
- browser:     'chrome', 'firefox', or 'both' (default: both)
- time_period: 'today', 'week', 'month', 'year', or 'any' (default: any)
- min_visits:  only include pages visited at least this many times (default: 2)
- max_results: 0 = unlimited (default: 20)

Returns (ToolResult):
- ok=true: data.result with HistoryEntry list sorted by visit_count descending;
           total_found = count before truncation
- ok=false: error if history unavailable
LANGUAGE NOTE: If the user's query is in Hebrew, call this tool TWICE —
once with the Hebrew term and once with its English translation — then
combine and deduplicate results before answering.
Example: 'פרחי מיאמי' → call with 'פרחי מיאמי', then call with 'Miami Boys Choir'.
""")
async def search_by_visit_count(
    query: str = "",
    browser: str = "both",
    time_period: str = "any",
    min_visits: int = 2,
    max_results: int = 20,
) -> dict:
    res = await asyncio.to_thread(
        browser_history.search_by_visit_count,
        query,
        browser,
        time_period,
        min_visits,
        max_results,
    )

    results_count = len(res.data.get("result", {}).get("entries", [])) if res.ok else 0
    log_search(f"visit_count: {query}", browser, False, results_count)

    return res.model_dump()


@mcp.tool(description="""
Return all history entries from a specific domain, optionally filtered by keyword.

Use when:
- Answering "what did I watch on YouTube this month?"
- Listing all pages visited on a specific site.
- Combining domain + topic, e.g. domain="reddit.com" query="python"

Inputs:
- domain:      domain to filter by, e.g. 'youtube.com' (required; 'www.' is optional)
- query:       optional additional keyword filter (default: "" = all pages on domain)
- browser:     'chrome', 'firefox', or 'both' (default: both)
- time_period: 'today', 'week', 'month', 'year', or 'any' (default: any)
- max_results: 0 = unlimited (default: 50)

Returns (ToolResult):
- ok=true: data.result with HistoryEntry list sorted by visit_time descending;
           total_found = count before truncation
- ok=false: error if history unavailable
LANGUAGE NOTE: If the user's query is in Hebrew, call this tool TWICE —
once with the Hebrew term and once with its English translation — then
combine and deduplicate results before answering.
Example: 'פרחי מיאמי' → call with 'פרחי מיאמי', then call with 'Miami Boys Choir'.

""")
async def search_by_domain(
    domain: str,
    query: str = "",
    browser: str = "both",
    time_period: str = "any",
    max_results: int = 50,
) -> dict:
    res = await asyncio.to_thread(
        browser_history.search_by_domain,
        domain,
        query,
        browser,
        time_period,
        max_results,
    )

    results_count = len(res.data.get("result", {}).get("entries", [])) if res.ok else 0
    log_search(f"domain:{domain} {query}", browser, False, results_count)

    return res.model_dump()


if __name__ == "__main__":
    mcp.run()
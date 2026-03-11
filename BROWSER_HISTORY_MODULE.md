# Browser History MCP Module

This module extends the git-mcp-server with browser history search and analysis capabilities. It allows querying Chrome and Firefox browsing history with keyword and semantic search, plus activity summaries by time period.

## Features

### 1. **Keyword Search** (`search_browser_history`)
Search browser history for specific keywords or phrases.

**Parameters:**
- `query` (required): The search term or phrase
- `time_period`: Filter by time - `'today'`, `'week'`, `'month'`, `'year'`, or `'any'` (default: `any`)
- `max_results`: Maximum entries to return, 1-100 (default: 10)
- `browser`: Which browser(s) to search - `'chrome'`, `'firefox'`, or `'both'` (default: `chrome`)
- `semantic_search`: Use NLP-based matching instead of exact keywords (default: `false`)

**Example Usage:**
```python
# Simple keyword search
search_browser_history(
    query="CSS",
    time_period="week",
    max_results=5,
    browser="chrome"
)

# Search across all browsers
search_browser_history(
    query="Python documentation",
    browser="both",
    max_results=10
)
```

### 2. **Semantic Search** (NLP-Based)
Use natural language questions to find relevant pages. The search engine uses:
- Text similarity matching via `SequenceMatcher`
- Keyword extraction and matching
- Recency-based weighting (more recent pages score higher)

**Example Usage:**
```python
# Natural language question
search_browser_history(
    query="where did I read about CSS styling",
    semantic_search=True,
    max_results=10
)
```

The semantic search algorithm:
1. Extracts keywords from the query (filtering stop words)
2. Scores each history entry based on:
   - Exact keyword matches in title (70% weight)
   - Text similarity between query and page content (30% weight)
   - Recency of visit (more recent = higher score)
3. Returns entries with scores > 0.1

### 3. **Browsing Summary** (`get_browsing_summary`)
Get high-level statistics about browsing activity for a time period.

**Parameters:**
- `browser`: `'chrome'`, `'firefox'`, or `'both'` (default: `both`)
- `period`: `'today'`, `'week'`, `'month'`, or `'year'` (default: `week`)

**Returns:**
- `total_visits`: Total pages visited
- `unique_domains`: Number of unique websites
- `top_domains`: List of 5 most-visited domain names
- `most_visited_entries`: Top 10 most-visited pages with details

**Example Usage:**
```python
# Get summary for last month
get_browsing_summary(browser="both", period="month")
```

## Architecture

### File Structure

```
models/
  ├── history_models.py      # Data models for history entities
  ├── result.py              # ToolResult, ErrorInfo (shared)
  
services/
  ├── browser_history_service.py  # Main service with search logic
  
utils/
  ├── browser_db.py          # Database access (Chrome/Firefox)
  ├── semantic_search.py     # NLP and similarity algorithms
  ├── errors.py              # Error codes (shared)
  
tests/
  ├── test_browser_history_service.py  # Comprehensive test suite (16 tests)
  
main.py                       # MCP tool registration
```

### Key Components

#### 1. **BrowserHistoryService** (`services/browser_history_service.py`)
Main service class with three public methods:
- `search_by_keyword(query)` - Exact/keyword matching
- `search_by_semantic(query)` - NLP-based similarity search
- `search_history(query)` - Delegates to above based on `semantic_search` flag
- `get_summary_by_period(browser, period)` - Activity analysis

#### 2. **Browser Database Access** (`utils/browser_db.py`)
Handles reading from browser history databases:

**Chrome:**
- Path: `%LOCALAPPDATA%\Google\Chrome\User Data\Default\History`
- Database: SQLite with `urls` and `visits` tables
- Timestamps: Microseconds since Windows epoch (1601-01-01)

**Firefox:**
- Path: `%APPDATA%\Mozilla\Firefox\Profiles\*/places.sqlite`
- Database: SQLite with `moz_historyvisits` and `moz_places` tables
- Timestamps: Microseconds since Unix epoch (1970-01-01)

**Note:** Both browsers lock their history databases, so the service creates temporary copies for reading.

#### 3. **Semantic Search** (`utils/semantic_search.py`)
Implements lightweight NLP features without heavy dependencies:
- `extract_keywords()` - Extracts meaningful words (filters stop words)
- `calculate_text_similarity()` - Uses `difflib.SequenceMatcher`
- `calculate_semantic_relevance()` - Combines keyword matching + text similarity
- `rank_by_recency_and_relevance()` - Scores by relevance + recency

#### 4. **Data Models** (`models/history_models.py`)
Pydantic models for type validation:
- `BrowserHistoryQuery` - Input validation
- `HistoryEntry` - Single history record
- `HistorySearchResult` - Search results with metadata
- `TimePeriodSummary` - Activity summary

## Usage Examples

### Example 1: Find CSS Articles from Last Month
```python
from models.history_models import BrowserHistoryQuery
from services.browser_history_service import BrowserHistoryService

service = BrowserHistoryService()
query = BrowserHistoryQuery(
    query="CSS styling guide",
    time_period="month",
    max_results=10,
    semantic_search=True
)
result = service.search_history(query)

if result.ok:
    entries = result.data["result"]["entries"]
    for entry in entries:
        print(f"{entry['title']} - {entry['url']}")
        print(f"  Relevance: {entry.get('relevance_score', 'N/A')}")
```

### Example 2: Get Weekly Browsing Stats
```python
result = service.get_summary_by_period(browser="both", period="week")

if result.ok:
    summary = result.data["summary"]
    print(f"Total visits: {summary['total_visits']}")
    print(f"Unique domains: {summary['unique_domains']}")
    print(f"Top domains: {', '.join(summary['top_domains'])}")
```

### Example 3: Search Across Both Browsers
```python
query = BrowserHistoryQuery(
    query="JavaScript performance optimization",
    browser="both",
    time_period="month",
    max_results=20
)
result = service.search_history(query)
```

## MCP Tool Registration

The service is exposed to MCP clients via two tool definitions in `main.py`:

### Tool 1: `search_browser_history`
```
Inputs:
  - query: str (required)
  - time_period: str (default: "any")
  - max_results: int (default: 10)
  - browser: str (default: "chrome")
  - semantic_search: bool (default: false)

Returns:
  - ok: bool
  - data.result: HistorySearchResult with matching entries
  - error: ErrorInfo (if ok=false)
```

### Tool 2: `get_browsing_summary`
```
Inputs:
  - browser: str (default: "both")
  - period: str (default: "week")

Returns:
  - ok: bool
  - data.summary: TimePeriodSummary with statistics
  - error: ErrorInfo (if ok=false)
```

## Error Handling

**Error Code:** `browser_history_error`

Possible error conditions:
- Browser database not found (browser not installed or history disabled)
- Database is locked (browser is open)
- Insufficient permissions to read database
- Invalid database format

**Example:**
```python
result = service.search_history(query)
if not result.ok:
    print(f"Error: {result.error.message}")
    print(f"Code: {result.error.code}")
```

## Testing

Comprehensive test suite with 16 tests covering:

1. **Basic Functionality:**
   - Keyword search with results
   - Keyword search with no results
   - Semantic search with relevance scoring
   - Summary generation for various periods

2. **Error Handling:**
   - Missing/unavailable browser history
   - Error propagation

3. **Edge Cases:**
   - Empty history
   - Case-insensitive search
   - Max results limit enforcement
   - Browser filter application
   - Time period filtering

4. **Utility Functions:**
   - Domain extraction from URLs
   - Days calculation from time periods
   - Delegation between search modes

**Run Tests:**
```bash
python -m pytest tests/test_browser_history_service.py -v
```

All 16 tests pass (as of implementation).

## Dependencies

- `pydantic>=2.5` - Data validation and serialization
- `mcp>=0.3.0` - Model Context Protocol framework
- Python 3.8+ (uses `difflib` from standard library for similarity)

## Browser Support

### Chrome ✅
- Supports all Windows installations
- Reads from default profile
- Converts Windows epoch timestamps to standard datetime

### Firefox ✅
- Supports all Windows installations
- Reads from first profile with `places.sqlite`
- Handles Firefox's microsecond timestamps

### Other Browsers
Current implementation supports Chrome and Firefox. Extension to Edge, Safari, or Opera would require:
1. Locating the browser's history database
2. Understanding the schema (likely similar to Chrome)
3. Handling timestamp conversion

## Limitations & Future Improvements

### Current Limitations:
1. **Semantic search** uses simple text similarity (no ML models loaded by default)
2. **Timestamp conversion** assumes standard Windows/Unix epochs
3. **No caching** of history data
4. **No indexing** for faster search on large histories

### Potential Improvements:
1. **Advanced NLP:** Optional integration with `sentence-transformers` for embeddings
2. **Caching:** SQLite cache of parsed history with incremental updates
3. **Full-text search:** SQLite FTS (Full-Text Search) for faster keyword matching
4. **Browser Extensions:** Native plugins to capture more context (visited duration, interaction data)
5. **Multi-device sync:** Support for synced browser history across devices
6. **Content caching:** Optional caching of page titles/metadata for faster search

## Security & Privacy

- **Local Access Only:** Reads from local browser databases only
- **No Data Collection:** Does not upload history anywhere
- **Database Locking:** Creates temporary copies to avoid interfering with browser
- **Read-Only:** Never modifies browser history or databases

## License

Same as git-mcp-server parent project.

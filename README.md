# Browser History MCP Server

An MCP (Model Context Protocol) server that exposes your Chrome and Firefox browser history as AI-accessible tools. Connect it to any MCP-compatible client (e.g. Claude Desktop) and ask questions about your browsing history in natural language.

## Features

- Search history by keyword or token-similarity ranking
- Browse activity summaries for custom time periods
- Look up pages visited on a specific date or date range
- Find most-visited pages by topic or domain
- Cross-platform: Windows, macOS, Linux
- Supports Chrome and Firefox

## Requirements

- Python 3.12+
- Google Chrome and/or Mozilla Firefox installed

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd browser-history-mcp-server

# Create a virtual environment and install dependencies
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
```

## Running the server

```bash
python main.py
```

## MCP Client Configuration

Add the server to your MCP client configuration. Using the provided example as a template:

```json
{
  "mcpServers": {
    "browser-history": {
      "command": "python",
      "args": ["main.py"],
      "cwd": "<path-to-this-repo>"
    }
  }
}
```

See [mcp.example.json](mcp.example.json) for the minimal configuration snippet.

## Available Tools

| Tool | Description |
|------|-------------|
| `search_browser_history` | Search by keyword or token-similarity. Supports time period and content verification. |
| `get_browsing_summary` | Summarise browsing activity — top domains, visit counts — for a period or custom date range. |
| `search_by_exact_date` | Return all (or filtered) pages visited on a specific date. |
| `search_by_date_range` | Return all (or filtered) pages visited between two dates. |
| `search_by_visit_count` | Return pages sorted by visit count; useful for "what did I watch the most?" |
| `search_by_domain` | Return all pages from a specific domain, optionally filtered by keyword. |

### Search modes

`search_browser_history` has two modes controlled by the `semantic_search` flag:

- **`false` (default)** — token match: all query words must appear in the URL or page title. Fast and precise for names, URLs, or exact terms.
- **`true`** — token-overlap similarity with recency weighting: ranks results by how many query words appear in title/URL, boosted by how recently the page was visited. Better for natural-language questions like *"where did I read about machine learning?"*

### Content verification

Set `verify_content=true` to scrape the top-matching pages and confirm the query is actually present in their content. Use only when precision matters more than speed, and only with `max_results > 0`.

## Project Structure

```
main.py                  # MCP server entry point — tool definitions
models/
  history_models.py      # Pydantic models for queries and results
  page_cache_models.py   # Models for page cache / content verification
  result.py              # ToolResult wrapper (ok / data / error)
services/
  browser_history_service.py  # Search, summary, and analysis logic
  page_cache_service.py       # Page scraping and content verification
utils/
  browser_db.py          # SQLite access for Chrome and Firefox databases
  semantic_search.py     # Token-similarity and recency scoring utilities
  logging.py             # Structured logging helpers
  errors.py              # Error code constants
tests/                   # Pytest test suite
```

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest tests/
```

## Notes

- Browser history databases are read-only (copied to a temp file before querying). No data is modified.
- Chrome and Firefox lock their databases while the browser is running. The server copies the DB to a temporary file to work around this.
- For Hebrew queries, the AI client is instructed to call the search tool twice — once with the original Hebrew term and once with its English translation — then deduplicate results.

"""Logging configuration for browser history MCP server."""

import logging
import sys
from datetime import datetime

# Create logger
logger = logging.getLogger("browser-history-mcp")
logger.setLevel(logging.DEBUG)

# Console handler
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.DEBUG)

# Formatter
formatter = logging.Formatter(
    "[%(asctime)s] %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
console_handler.setFormatter(formatter)

# Add handler to logger
logger.addHandler(console_handler)


def log_search(query: str, browser: str, semantic: bool, results_count: int):
    """Log a search request."""
    logger.info(
        f"SEARCH | query='{query[:50]}...' | browser={browser} | "
        f"semantic={semantic} | results={results_count}"
    )


def log_summary(browser: str, period: str, unique_domains: int):
    """Log a summary request."""
    logger.info(
        f"SUMMARY | browser={browser} | period={period} | "
        f"unique_domains={unique_domains}"
    )


def log_error(operation: str, error: str):
    """Log an error."""
    logger.error(f"{operation} | error: {error}")


def log_debug(message: str):
    """Log debug information."""
    logger.debug(message)

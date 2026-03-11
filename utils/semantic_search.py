"""Semantic search utilities for browser history."""

from typing import List, Tuple


def calculate_text_similarity(query: str, text: str) -> float:
    """Calculate similarity between query and text.

    Uses token-based Jaccard similarity: fraction of query words found in the
    text.  This scores well even when the text is much longer than the query
    (e.g. "Miami Boys" vs "The Miami Boys Choir").

    Args:
        query: The search query
        text: The text to compare against

    Returns:
        Similarity score between 0 and 1
    """
    query_tokens = set(query.lower().split())
    text_tokens  = set(text.lower().split())

    if not query_tokens:
        return 0.0

    intersection = query_tokens & text_tokens
    # Fraction of query words found in text (query-recall Jaccard)
    return len(intersection) / len(query_tokens)


def extract_keywords(text: str, min_length: int = 3) -> set[str]:
    """Extract keywords from text (words longer than min_length).

    Args:
        text: The text to extract keywords from
        min_length: Minimum keyword length

    Returns:
        Set of keywords
    """
    words = text.lower().split()
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "am", "was", "were", "be",
        "been", "being", "have", "has", "had", "do", "does", "did",
    }

    keywords = set()
    for word in words:
        word = word.strip(".,!?;:\"-()[]{}").strip()
        if len(word) >= min_length and word not in stop_words:
            keywords.add(word)

    return keywords


def calculate_semantic_relevance(
    query: str, title: str, url: str
) -> Tuple[float, str]:
    """Calculate semantic relevance score for a page.

    Considers:
    - Title keyword overlap
    - URL path keywords
    - Fuzzy title/URL similarity (now via Jaccard — see calculate_text_similarity)

    Args:
        query: The search query
        title: Page title
        url: Page URL

    Returns:
        Tuple of (score [0-1], reasoning)
    """
    query_words = extract_keywords(query)
    title_words = extract_keywords(title)
    url_words   = extract_keywords(url)

    if not query_words:
        return 0.0, "Empty query"

    title_overlap = len(query_words & title_words)
    url_overlap   = len(query_words & url_words)

    title_sim = calculate_text_similarity(query, title)
    url_sim   = calculate_text_similarity(query, url) * 0.3  # lower weight for URL

    exact_match_score = (title_overlap / len(query_words)) * 0.6
    fuzzy_match_score = ((title_sim + url_sim) / 2) * 0.4

    total_score = min(1.0, exact_match_score + fuzzy_match_score)

    if title_overlap > 0:
        reasoning = f"Found {title_overlap} query keyword(s) in title"
    elif url_overlap > 0:
        reasoning = f"Found {url_overlap} query keyword(s) in URL"
    else:
        reasoning = "Fuzzy text match"

    return total_score, reasoning


def rank_by_recency_and_relevance(
    entries: List, query: str, time_decay: float = 0.95
) -> List[Tuple]:
    """Rank entries by both relevance and recency.

    More recent entries get a boost to the score.

    Args:
        entries: List of HistoryEntry objects
        query: Search query
        time_decay: How much weight to give to recency (0-1)

    Returns:
        List of (entry, combined_score) tuples sorted by score descending
    """
    from datetime import datetime

    now = datetime.now()
    scored_entries = []

    for entry in entries:
        rel_score, _ = calculate_semantic_relevance(query, entry.title, entry.url)

        time_diff     = (now - entry.visit_time).days
        recency_boost = time_decay ** (time_diff / 30)  # half-life ~30 days

        # 70% relevance, 30% recency
        combined = (rel_score * 0.7) + (recency_boost * 0.3)
        scored_entries.append((entry, combined))

    return sorted(scored_entries, key=lambda x: x[1], reverse=True)

"""Optional Tavily web retrieval for SmartDestinationApp.

Uses Tavily keyless mode when TAVILY_API_KEY is absent. Keyless requests are
rate-limited; set TAVILY_API_KEY in the environment for a steadier demo.
"""
from __future__ import annotations

import os
from typing import Any

try:
    from tavily import TavilyClient
except ImportError:  # Keep the core app usable without the optional package.
    TavilyClient = None


def search_web(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
) -> dict[str, Any]:
    """Search the web and return normalized evidence records.

    This function never treats search snippets as verified facts. Callers
    should store them as unverified evidence until independently checked.
    """
    cleaned_query = " ".join(str(query or "").split())
    if not cleaned_query:
        return {"ok": False, "mode": "disabled", "results": [], "error": "Empty query."}

    if TavilyClient is None:
        return {
            "ok": False,
            "mode": "unavailable",
            "results": [],
            "error": "Optional dependency missing. Install tavily-python.",
        }

    api_key = (
        os.getenv("TAVILY_API_KEY", "").strip()
        or os.getenv("TAVILY_SEARCH_API_KEY", "").strip()
    )
    mode = "api_key" if api_key else "keyless"

    try:
        client = TavilyClient(api_key=api_key) if api_key else TavilyClient()
        response = client.search(
            cleaned_query,
            search_depth=search_depth,
            max_results=max(1, min(int(max_results), 8)),
            include_answer=False,
            include_raw_content=False,
        )
        normalized = []
        for item in response.get("results", []):
            url = str(item.get("url", "")).strip()
            title = str(item.get("title", "")).strip()
            content = str(item.get("content", "")).strip()
            if not url or not content:
                continue
            try:
                relevance = float(item.get("score", 0) or 0)
            except (TypeError, ValueError):
                relevance = 0.0
            normalized.append({
                "title": title[:500],
                "url": url[:2000],
                "content": content[:5000],
                "relevance_score": max(0.0, min(relevance, 1.0)),
                "published_date": str(item.get("published_date", "") or "")[:40],
            })
        return {"ok": True, "mode": mode, "results": normalized, "error": ""}
    except Exception as exc:
        return {
            "ok": False,
            "mode": mode,
            "results": [],
            "error": f"{type(exc).__name__}: {exc}",
        }

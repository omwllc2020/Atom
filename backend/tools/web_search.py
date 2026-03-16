import html
import re
from typing import Any, Dict, List
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests


_DDG_SEARCH_URL = "https://duckduckgo.com/html/?q={query}"


def _clean_text(value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    return html.unescape(text)


def _resolve_duckduckgo_redirect(url: str) -> str:
    # DuckDuckGo often wraps outbound links in /l/?uddg=<url>
    if "duckduckgo.com/l/?" not in url:
        return url
    parsed = urlparse(url)
    uddg = parse_qs(parsed.query).get("uddg")
    if uddg:
        return unquote(uddg[0])
    return url


def web_search(query: str, max_results: int = 5, timeout_seconds: int = 15) -> Dict[str, Any]:
    """Search the public web and return lightweight structured results."""
    if not query or not query.strip():
        return {"query": query, "results": [], "error": "empty query"}

    search_url = _DDG_SEARCH_URL.format(query=quote_plus(query.strip()))
    try:
        response = requests.get(
            search_url,
            headers={"User-Agent": "AtomResearchBot/1.0"},
            timeout=timeout_seconds,
        )
        response.raise_for_status()
    except Exception as exc:
        return {"query": query, "results": [], "error": str(exc)}

    html_body = response.text
    pattern = re.compile(
        r'<a[^>]*class="result__a"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    snippet_pattern = re.compile(
        r'<a[^>]*class="result__snippet"[^>]*>(?P<snippet>.*?)</a>|'
        r'<div[^>]*class="result__snippet"[^>]*>(?P<snippet_div>.*?)</div>',
        re.IGNORECASE | re.DOTALL,
    )

    snippets = [
        _clean_text(match.group("snippet") or match.group("snippet_div") or "")
        for match in snippet_pattern.finditer(html_body)
    ]

    results: List[Dict[str, Any]] = []
    for idx, match in enumerate(pattern.finditer(html_body)):
        href = _resolve_duckduckgo_redirect(match.group("href"))
        title = _clean_text(re.sub(r"<[^>]+>", "", match.group("title")))
        snippet = snippets[idx] if idx < len(snippets) else ""

        if not href or not title:
            continue

        results.append(
            {
                "rank": idx + 1,
                "title": title,
                "url": href,
                "snippet": snippet,
                "source": "duckduckgo",
            }
        )
        if len(results) >= max_results:
            break

    return {"query": query, "results": results, "error": None}

import re
from typing import Any, Dict

import requests

from backend.tools.page_summarizer import summarize_page


_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


def _to_text(html: str) -> str:
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", html or "")
    text = _TAG_RE.sub(" ", no_scripts)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_documentation(url: str, timeout_seconds: int = 20, summarize: bool = True) -> Dict[str, Any]:
    """Fetch documentation page content and optional summary."""
    if not url or not url.strip():
        return {"url": url, "ok": False, "error": "empty url"}

    try:
        response = requests.get(
            url,
            headers={"User-Agent": "AtomResearchBot/1.0"},
            timeout=timeout_seconds,
        )
        response.raise_for_status()
    except Exception as exc:
        return {"url": url, "ok": False, "error": str(exc)}

    content_type = response.headers.get("content-type", "")
    body = response.text

    if "html" in content_type.lower():
        text = _to_text(body)
    else:
        text = body

    payload: Dict[str, Any] = {
        "url": url,
        "ok": True,
        "status_code": response.status_code,
        "content_type": content_type,
        "content": body,
        "text": text,
        "error": None,
    }

    if summarize:
        payload["summary"] = summarize_page(text)

    return payload

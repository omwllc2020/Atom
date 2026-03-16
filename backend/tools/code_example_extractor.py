import html
import re
from typing import Any, Dict, List


_FENCED_BLOCK_RE = re.compile(r"```(?P<lang>[A-Za-z0-9_+-]*)\n(?P<code>.*?)```", re.DOTALL)
_HTML_PRE_RE = re.compile(r"<pre[^>]*>(?P<code>.*?)</pre>", re.IGNORECASE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"<code[^>]*>(?P<code>.*?)</code>", re.IGNORECASE | re.DOTALL)


def _clean_code(raw: str) -> str:
    code = html.unescape(raw or "")
    code = re.sub(r"<[^>]+>", "", code)
    code = code.replace("\r\n", "\n").strip("\n")
    return code


def extract_code_examples(content: str, max_examples: int = 5, min_chars: int = 30) -> Dict[str, Any]:
    """Extract code examples from markdown/html content."""
    examples: List[Dict[str, Any]] = []

    for match in _FENCED_BLOCK_RE.finditer(content or ""):
        code = _clean_code(match.group("code"))
        if len(code) < min_chars:
            continue
        examples.append(
            {
                "language": (match.group("lang") or "text").lower(),
                "code": code,
                "format": "markdown_fence",
            }
        )
        if len(examples) >= max_examples:
            return {"examples": examples, "count": len(examples)}

    for pattern, fmt in ((_HTML_PRE_RE, "html_pre"), (_INLINE_CODE_RE, "html_code")):
        for match in pattern.finditer(content or ""):
            code = _clean_code(match.group("code"))
            if len(code) < min_chars:
                continue
            examples.append(
                {
                    "language": "text",
                    "code": code,
                    "format": fmt,
                }
            )
            if len(examples) >= max_examples:
                return {"examples": examples, "count": len(examples)}

    return {"examples": examples, "count": len(examples)}

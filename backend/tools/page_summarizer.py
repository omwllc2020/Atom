import re
from collections import Counter
from typing import Any, Dict, List


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "this", "these", "those", "you", "your", "we", "our", "they", "their",
}


def _normalize_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def summarize_page(text: str, max_sentences: int = 4, max_bullets: int = 5) -> Dict[str, Any]:
    """Create a simple extractive summary from page text."""
    normalized = _normalize_text(text)
    if not normalized:
        return {"summary": "", "bullets": [], "word_count": 0}

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(normalized) if s.strip()]
    if not sentences:
        return {"summary": "", "bullets": [], "word_count": 0}

    words = [w.lower() for w in re.findall(r"[A-Za-z0-9_]+", normalized)]
    weighted = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    frequencies = Counter(weighted)

    ranked: List[tuple[float, str]] = []
    for sentence in sentences:
        sentence_words = [w.lower() for w in re.findall(r"[A-Za-z0-9_]+", sentence)]
        if not sentence_words:
            continue
        score = sum(frequencies.get(w, 0) for w in sentence_words) / max(1, len(sentence_words))
        ranked.append((score, sentence))

    ranked.sort(key=lambda pair: pair[0], reverse=True)
    top_sentences = [sentence for _, sentence in ranked[:max_sentences]]

    ordered_top = [s for s in sentences if s in top_sentences]
    summary = " ".join(ordered_top)

    bullets = ordered_top[:max_bullets]
    return {
        "summary": summary,
        "bullets": bullets,
        "word_count": len(words),
    }

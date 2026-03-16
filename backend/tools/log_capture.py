from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class LogEntry:
    timestamp: str
    stream: str
    line: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "timestamp": self.timestamp,
            "stream": self.stream,
            "line": self.line,
        }


class LogCapture:
    """Collects stdout/stderr lines in arrival order with a bounded buffer."""

    def __init__(self, max_entries: int = 2000, max_line_length: int = 4000):
        self.max_entries = max_entries
        self.max_line_length = max_line_length
        self._entries: List[LogEntry] = []

    def add(self, stream: str, line: str) -> LogEntry:
        normalized = (line or "").rstrip("\n")
        if len(normalized) > self.max_line_length:
            normalized = normalized[: self.max_line_length] + "..."

        entry = LogEntry(timestamp=_utc_now_iso(), stream=stream, line=normalized)
        self._entries.append(entry)

        if len(self._entries) > self.max_entries:
            overflow = len(self._entries) - self.max_entries
            self._entries = self._entries[overflow:]

        return entry

    def entries(self, stream: Optional[str] = None) -> List[LogEntry]:
        if stream is None:
            return list(self._entries)
        return [entry for entry in self._entries if entry.stream == stream]

    def as_text(self, stream: Optional[str] = None, tail: Optional[int] = None) -> str:
        items = self.entries(stream=stream)
        if tail is not None and tail >= 0:
            items = items[-tail:]
        return "\n".join(entry.line for entry in items)

    def to_dict_list(self, tail: Optional[int] = None) -> List[Dict[str, str]]:
        items = self._entries
        if tail is not None and tail >= 0:
            items = items[-tail:]
        return [entry.to_dict() for entry in items]

    @property
    def size(self) -> int:
        return len(self._entries)

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ParsedError:
    category: str
    message: str
    confidence: float
    location: Optional[str] = None
    excerpt: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "category": self.category,
            "message": self.message,
            "confidence": self.confidence,
            "location": self.location,
            "excerpt": self.excerpt,
        }


@dataclass
class ParsedErrorReport:
    command: str
    return_code: int
    primary_category: str
    summary: str
    errors: List[ParsedError] = field(default_factory=list)
    possible_causes: List[str] = field(default_factory=list)
    recommended_fixes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "command": self.command,
            "return_code": self.return_code,
            "primary_category": self.primary_category,
            "summary": self.summary,
            "errors": [error.to_dict() for error in self.errors],
            "possible_causes": self.possible_causes,
            "recommended_fixes": self.recommended_fixes,
        }


class ErrorParser:
    """Parses stderr/stdout into structured, actionable error categories."""

    TRACEBACK_FILE_RE = re.compile(r"File \"([^\"]+)\", line (\d+)")

    def parse(self, command: str, stdout: str, stderr: str, return_code: int) -> ParsedErrorReport:
        text = "\n".join(part for part in [stderr or "", stdout or ""] if part).strip()
        lower = text.lower()

        parsed: List[ParsedError] = []

        if "no module named" in lower or "module not found" in lower:
            parsed.append(self._make_error("missing_dependency", text, 0.95))

        if "permission denied" in lower:
            parsed.append(self._make_error("permission", text, 0.9))

        if "syntaxerror" in lower or "syntax error" in lower:
            parsed.append(self._make_error("syntax", text, 0.9))

        if "assertionerror" in lower or "failed" in lower and "test" in lower:
            parsed.append(self._make_error("test_failure", text, 0.75))

        if "traceback (most recent call last)" in lower:
            location = self._extract_location(text)
            parsed.append(
                ParsedError(
                    category="runtime_exception",
                    message="Python traceback detected.",
                    confidence=0.85,
                    location=location,
                    excerpt=self._tail_line(text),
                )
            )

        if not parsed:
            parsed.append(
                ParsedError(
                    category="unknown_failure",
                    message="Execution failed with an unclassified error.",
                    confidence=0.5,
                    excerpt=self._tail_line(text) if text else None,
                )
            )

        primary = parsed[0].category
        causes, fixes = self._suggestions_for(primary)

        return ParsedErrorReport(
            command=command,
            return_code=return_code,
            primary_category=primary,
            summary=f"{primary.replace('_', ' ').title()} while running command.",
            errors=parsed,
            possible_causes=causes,
            recommended_fixes=fixes,
        )

    def _make_error(self, category: str, text: str, confidence: float) -> ParsedError:
        return ParsedError(
            category=category,
            message=category.replace("_", " ").title(),
            confidence=confidence,
            location=self._extract_location(text),
            excerpt=self._tail_line(text),
        )

    def _extract_location(self, text: str) -> Optional[str]:
        match = self.TRACEBACK_FILE_RE.search(text)
        if not match:
            return None
        return f"{match.group(1)}:{match.group(2)}"

    def _tail_line(self, text: str) -> Optional[str]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines[-1] if lines else None

    def _suggestions_for(self, category: str) -> tuple[List[str], List[str]]:
        mapping = {
            "missing_dependency": (
                ["The required package is not installed or import path is incorrect."],
                ["Install the missing dependency and validate module import paths."],
            ),
            "permission": (
                ["The process lacks filesystem or execution permissions."],
                ["Adjust permissions and confirm the runtime user can access the target path."],
            ),
            "syntax": (
                ["There is a syntax issue in source code or command arguments."],
                ["Fix the referenced line and rerun static checks or tests."],
            ),
            "test_failure": (
                ["A test assertion failed due to behavioral regression or incorrect expectation."],
                ["Inspect failing assertions and update implementation or fixtures accordingly."],
            ),
            "runtime_exception": (
                ["Code raised an exception at runtime."],
                ["Inspect the traceback location and add validation around failing inputs."],
            ),
            "unknown_failure": (
                ["The failure pattern is not currently recognized."],
                ["Review stderr/stdout output and add a targeted parser rule if recurring."],
            ),
        }
        return mapping.get(category, mapping["unknown_failure"])

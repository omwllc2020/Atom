from __future__ import annotations

from typing import Any, Dict, Optional

from atom_platform.models import DebugSuggestion
from backend.tools.error_parser import ErrorParser


class DebuggerAgent:
    """Analyzes execution failures and returns both structured and user-facing guidance."""

    def __init__(self):
        self.error_parser = ErrorParser()

    def analyze_failure(
        self,
        *,
        command: str,
        stderr: str,
        stdout: str = "",
        return_code: int = 1,
    ) -> Dict[str, Any]:
        parsed = self.error_parser.parse(
            command=command,
            stdout=stdout,
            stderr=stderr,
            return_code=return_code,
        )

        suggestion = DebugSuggestion(
            summary=f"Command failed: {command}",
            possible_causes=parsed.possible_causes,
            recommended_fixes=parsed.recommended_fixes,
        )

        return {
            "parsed_error": parsed.to_dict(),
            "debug_suggestion": suggestion,
            "retry_recommended": parsed.primary_category not in {"permission", "syntax"},
        }

    def suggest_fix(self, command: str, stderr: str, stdout: str = "") -> DebugSuggestion:
        analysis = self.analyze_failure(
            command=command,
            stderr=stderr,
            stdout=stdout,
            return_code=1,
        )
        return analysis["debug_suggestion"]

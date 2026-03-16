from dataclasses import dataclass
from typing import Optional


@dataclass
class ResearchDecision:
    should_research: bool
    reason: str
    priority: str = "normal"


class ResearchPolicy:
    """Policy layer to decide when web/document research is worthwhile."""

    _DOC_KEYWORDS = (
        "documentation",
        "docs",
        "readme",
        "api reference",
        "how to use",
        "example",
        "sdk",
        "library",
    )
    _DEPENDENCY_KEYWORDS = (
        "module not found",
        "cannot import",
        "importerror",
        "modulenotfounderror",
        "dependency",
        "package",
        "pip",
        "npm",
    )
    _UNFAMILIAR_API_KEYWORDS = (
        "unfamiliar",
        "unknown api",
        "new api",
        "sdk",
        "framework",
        "integration",
    )
    _VERIFY_FAILURE_KEYWORDS = (
        "traceback",
        "assert",
        "failed",
        "error",
        "exception",
        "non-zero",
    )

    def should_research(
        self,
        prompt: str,
        phase: str,
        step_title: str = "",
        verification_error: Optional[str] = None,
        explicit_request: bool = False,
    ) -> ResearchDecision:
        text = " ".join([prompt or "", step_title or "", verification_error or ""]).lower()

        if explicit_request:
            return ResearchDecision(True, "explicit_documentation_task", "high")

        if any(keyword in text for keyword in self._DOC_KEYWORDS):
            return ResearchDecision(True, "documentation_task", "high")

        if any(keyword in text for keyword in self._DEPENDENCY_KEYWORDS):
            return ResearchDecision(True, "dependency_or_import_error", "high")

        if phase == "debug" and verification_error:
            return ResearchDecision(True, "failed_verification", "high")

        if any(keyword in text for keyword in self._VERIFY_FAILURE_KEYWORDS) and phase in {"debug", "verify"}:
            return ResearchDecision(True, "verification_error_signal", "normal")

        if any(keyword in text for keyword in self._UNFAMILIAR_API_KEYWORDS):
            return ResearchDecision(True, "possible_unfamiliar_api", "normal")

        return ResearchDecision(False, "not_helpful_for_current_step", "low")

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class RetryDecision:
    should_retry: bool
    reason: str
    attempt: int
    max_retries: int
    duplicate_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "should_retry": self.should_retry,
            "reason": self.reason,
            "attempt": self.attempt,
            "max_retries": self.max_retries,
            "duplicate_count": self.duplicate_count,
        }


class RetryController:
    """Controls retry behavior with max-retry and duplicate-failure stop conditions."""

    def __init__(self, *, max_retries: int, duplicate_failure_limit: int = 2):
        self.max_retries = max(0, int(max_retries))
        self.duplicate_failure_limit = max(2, int(duplicate_failure_limit))
        self._failure_signatures: List[str] = []

    def evaluate_retry(
        self,
        *,
        attempt: int,
        parsed_error: Optional[Dict[str, Any]],
        stderr: str,
        return_code: int,
    ) -> RetryDecision:
        signature = self._signature(parsed_error=parsed_error, stderr=stderr, return_code=return_code)
        self._failure_signatures.append(signature)
        duplicate_count = self._failure_signatures.count(signature)

        if duplicate_count >= self.duplicate_failure_limit:
            return RetryDecision(
                should_retry=False,
                reason="duplicate_failure_detected",
                attempt=attempt,
                max_retries=self.max_retries,
                duplicate_count=duplicate_count,
            )

        if attempt >= self.max_retries:
            return RetryDecision(
                should_retry=False,
                reason="max_retries_reached",
                attempt=attempt,
                max_retries=self.max_retries,
                duplicate_count=duplicate_count,
            )

        return RetryDecision(
            should_retry=True,
            reason="retry_allowed",
            attempt=attempt,
            max_retries=self.max_retries,
            duplicate_count=duplicate_count,
        )

    def _signature(self, *, parsed_error: Optional[Dict[str, Any]], stderr: str, return_code: int) -> str:
        if isinstance(parsed_error, dict):
            key_parts = [
                str(parsed_error.get("primary_category") or ""),
                str(parsed_error.get("summary") or ""),
            ]
            errors = parsed_error.get("errors") or []
            if isinstance(errors, list) and errors:
                first = errors[0] if isinstance(errors[0], dict) else {}
                key_parts.append(str(first.get("location") or ""))
                key_parts.append(str(first.get("excerpt") or ""))
            payload = "|".join(key_parts)
        else:
            tail = "\n".join((stderr or "").splitlines()[-4:])
            payload = f"{return_code}|{tail}"

        return hashlib.sha1(payload.encode("utf-8", errors="ignore")).hexdigest()

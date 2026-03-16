from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.tools.code_example_extractor import extract_code_examples
from backend.tools.docs_fetch import fetch_documentation
from backend.tools.page_summarizer import summarize_page
from backend.tools.research_policy import ResearchDecision, ResearchPolicy
from backend.tools.web_search import web_search


class ResearchManager:
    """Coordinates policy-gated research operations and normalized history records."""

    def __init__(self, policy: ResearchPolicy | None = None):
        self.policy = policy or ResearchPolicy()

    def evaluate(
        self,
        prompt: str,
        phase: str,
        step_title: str = "",
        verification_error: str | None = None,
        explicit_request: bool = False,
    ) -> ResearchDecision:
        return self.policy.should_research(
            prompt=prompt,
            phase=phase,
            step_title=step_title,
            verification_error=verification_error,
            explicit_request=explicit_request,
        )

    def run(self, query: str, max_results: int = 3) -> Dict[str, Any]:
        search = web_search(query, max_results=max_results)
        sources: List[Dict[str, Any]] = []
        docs: List[Dict[str, Any]] = []
        examples: List[Dict[str, Any]] = []

        for result in (search.get("results") or [])[:max_results]:
            url = result.get("url")
            if not url:
                continue

            doc = fetch_documentation(url)
            if not doc.get("ok"):
                continue

            summary_payload = doc.get("summary") or summarize_page(doc.get("text", ""))
            code_payload = extract_code_examples(doc.get("content", ""), max_examples=2)

            source = {
                "title": result.get("title", ""),
                "url": url,
                "snippet": result.get("snippet", ""),
            }
            sources.append(source)
            docs.append(
                {
                    "url": url,
                    "summary": summary_payload,
                }
            )
            for code in code_payload.get("examples", []):
                examples.append({"url": url, **code})

        aggregate_summary = self._merge_summaries([d.get("summary", {}) for d in docs])
        return {
            "query": query,
            "sources": sources,
            "docs": docs,
            "code_examples": examples,
            "summary": aggregate_summary,
        }

    def history_entry(
        self,
        task_id: str,
        step: int,
        phase: str,
        decision: ResearchDecision,
        result: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "task_id": task_id,
            "step": step,
            "phase": phase,
            "reason": decision.reason,
            "priority": decision.priority,
            "query": result.get("query", ""),
            "sources": result.get("sources", []),
            "summary": result.get("summary", {}),
            "code_examples": result.get("code_examples", []),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def _merge_summaries(self, summaries: List[Dict[str, Any]]) -> Dict[str, Any]:
        bullets: List[str] = []
        for summary in summaries:
            for bullet in summary.get("bullets", [])[:2]:
                if bullet not in bullets:
                    bullets.append(bullet)
        return {
            "summary": " ".join(bullets[:4]).strip(),
            "bullets": bullets[:5],
        }

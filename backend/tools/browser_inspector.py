from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.request import urlopen


try:
    from playwright.async_api import async_playwright  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional dependency
    async_playwright = None


class BrowserInspector:
    """Collect runtime diagnostics for a frontend URL."""

    def __init__(self, artifacts_root: Path):
        self.artifacts_root = Path(artifacts_root)
        self.artifacts_root.mkdir(parents=True, exist_ok=True)

    def _utc_timestamp(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    def _strip_html_text(self, html: str, max_chars: int) -> str:
        without_script = re.sub(r"<script[\\s\\S]*?</script>", " ", html, flags=re.IGNORECASE)
        without_style = re.sub(r"<style[\\s\\S]*?</style>", " ", without_script, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", without_style)
        text = re.sub(r"\\s+", " ", text).strip()
        return text[:max_chars]

    def _is_blank_screen(self, visible_text: str, min_visible_chars: int = 10) -> bool:
        return len((visible_text or "").strip()) < min_visible_chars

    def _base_report(self, url: str, context_label: str) -> Dict[str, Any]:
        return {
            "url": url,
            "context": context_label,
            "success": True,
            "has_failures": False,
            "summary": "Browser inspection completed.",
            "status_code": None,
            "console_errors": [],
            "network_failures": [],
            "page_errors": [],
            "visible_text": "",
            "blank_screen_detected": False,
            "screenshot_path": None,
            "diagnostics_path": None,
            "inspector": "playwright" if async_playwright is not None else "http_fallback",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _persist_report(self, report: Dict[str, Any], context_label: str) -> Dict[str, Any]:
        diagnostics_dir = self.artifacts_root / "browser_debug"
        diagnostics_dir.mkdir(parents=True, exist_ok=True)
        diagnostics_path = diagnostics_dir / f"{context_label}_{self._utc_timestamp()}.json"
        diagnostics_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
        report["diagnostics_path"] = str(diagnostics_path)
        return report

    async def inspect(
        self,
        *,
        url: str,
        context_label: str,
        wait_ms: int = 1500,
        navigation_timeout_ms: int = 15000,
        capture_screenshot: bool = True,
        max_dom_chars: int = 4000,
    ) -> Dict[str, Any]:
        """Open URL and gather console, network, DOM, blank-screen, and screenshot diagnostics."""
        report = self._base_report(url=url, context_label=context_label)

        if async_playwright is None:
            try:
                with urlopen(url, timeout=10) as response:
                    status_code = int(getattr(response, "status", 200))
                    html = response.read().decode("utf-8", errors="replace")

                report["status_code"] = status_code
                report["visible_text"] = self._strip_html_text(html, max_dom_chars)
                report["blank_screen_detected"] = self._is_blank_screen(report["visible_text"])

                if status_code >= 400:
                    report["has_failures"] = True
                    report["summary"] = f"HTTP {status_code} while loading page."
                elif report["blank_screen_detected"]:
                    report["has_failures"] = True
                    report["summary"] = "Page loaded but appears blank (insufficient visible DOM text)."
                else:
                    report["summary"] = "HTTP fallback inspection completed (console/network capture unavailable)."
            except Exception as exc:
                report["success"] = False
                report["has_failures"] = True
                report["summary"] = f"Failed to inspect URL: {exc}"
                report["inspector_error"] = str(exc)

            return self._persist_report(report, context_label)

        console_errors: List[Dict[str, Any]] = []
        network_failures: List[Dict[str, Any]] = []
        page_errors: List[Dict[str, Any]] = []

        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                context = await browser.new_context(ignore_https_errors=True)
                page = await context.new_page()

                def _on_console(message):
                    if message.type == "error":
                        console_errors.append({"type": message.type, "text": message.text})

                def _on_page_error(exc):
                    page_errors.append({"message": str(exc)})

                def _on_request_failed(request):
                    failure = request.failure
                    network_failures.append(
                        {
                            "url": request.url,
                            "method": request.method,
                            "error_text": failure["errorText"] if failure else "unknown",
                        }
                    )

                page.on("console", _on_console)
                page.on("pageerror", _on_page_error)
                page.on("requestfailed", _on_request_failed)

                response = await page.goto(url, wait_until="networkidle", timeout=navigation_timeout_ms)
                if response is not None:
                    report["status_code"] = response.status

                if wait_ms > 0:
                    await page.wait_for_timeout(wait_ms)

                try:
                    report["visible_text"] = (await page.inner_text("body"))[:max_dom_chars]
                except Exception:
                    report["visible_text"] = ""

                report["blank_screen_detected"] = self._is_blank_screen(report["visible_text"])

                if capture_screenshot:
                    screenshot_dir = self.artifacts_root / "browser_debug"
                    screenshot_dir.mkdir(parents=True, exist_ok=True)
                    screenshot_path = screenshot_dir / f"{context_label}_{self._utc_timestamp()}.png"
                    await page.screenshot(path=str(screenshot_path), full_page=True)
                    report["screenshot_path"] = str(screenshot_path)

                await context.close()
                await browser.close()

        except Exception as exc:
            report["success"] = False
            report["has_failures"] = True
            report["summary"] = f"Browser inspection failed: {exc}"
            report["inspector_error"] = str(exc)
            return self._persist_report(report, context_label)

        report["console_errors"] = console_errors
        report["network_failures"] = network_failures
        report["page_errors"] = page_errors

        status_code = report.get("status_code")
        has_status_failure = isinstance(status_code, int) and status_code >= 400
        report["has_failures"] = bool(
            console_errors
            or network_failures
            or page_errors
            or has_status_failure
            or report["blank_screen_detected"]
        )

        if report["has_failures"]:
            if report["blank_screen_detected"] and not (console_errors or network_failures or page_errors):
                report["summary"] = "Page rendered a likely blank-screen state (very low visible DOM text)."
            else:
                report["summary"] = (
                    f"Runtime issues detected: {len(console_errors)} console errors, "
                    f"{len(page_errors)} page errors, {len(network_failures)} network failures, "
                    f"blank_screen={report['blank_screen_detected']}."
                )

        return self._persist_report(report, context_label)

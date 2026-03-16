from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from backend.tools.browser_inspector import BrowserInspector


async def open_frontend_url(url: str, artifacts_root: str | Path, context_label: str = "manual_open") -> Dict[str, Any]:
    """Open a frontend URL and return lightweight status diagnostics."""
    inspector = BrowserInspector(Path(artifacts_root))
    return await inspector.inspect(
        url=url,
        context_label=context_label,
        capture_screenshot=False,
    )


async def inspect_frontend_runtime(
    url: str,
    artifacts_root: str | Path,
    context_label: str,
) -> Dict[str, Any]:
    """Capture full browser runtime diagnostics for a frontend URL."""
    inspector = BrowserInspector(Path(artifacts_root))
    return await inspector.inspect(
        url=url,
        context_label=context_label,
        capture_screenshot=True,
    )

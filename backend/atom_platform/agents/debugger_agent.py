from atom_platform.models import DebugSuggestion


class DebuggerAgent:
    """Provides simple failure analysis for command executions."""

    def suggest_fix(self, command: str, stderr: str, stdout: str = "") -> DebugSuggestion:
        stderr_lower = (stderr or "").lower()
        causes = []
        fixes = []

        if "module not found" in stderr_lower or "no module named" in stderr_lower:
            causes.append("Missing dependency or incorrect import path.")
            fixes.append("Install missing package and verify import/module path.")
        if "permission denied" in stderr_lower:
            causes.append("Insufficient file or command permissions.")
            fixes.append("Check file permissions and runtime user privileges.")
        if "syntax error" in stderr_lower:
            causes.append("Syntax issue in source code or command.")
            fixes.append("Inspect the referenced line and correct syntax.")

        if not causes:
            causes.append("Execution failed with a non-classified error.")
            fixes.append("Review stderr output, reproduce locally, and add targeted checks.")

        return DebugSuggestion(
            summary=f"Command failed: {command}",
            possible_causes=causes,
            recommended_fixes=fixes,
        )


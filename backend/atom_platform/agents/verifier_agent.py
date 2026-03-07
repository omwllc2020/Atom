from atom_platform.models import ExecutionResult

class VerifierAgent:
    """Verifies the correctness of code or command execution results."""

    def verify(self, result: ExecutionResult) -> bool:
        # Simple heuristic: success and no stderr
        return result.success and not result.stderr.strip()

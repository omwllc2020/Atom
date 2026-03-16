#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -x "$ROOT_DIR/backend/venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT_DIR/backend/venv/bin/python"
elif [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
else
  PYTHON_BIN="python"
fi

PYTEST_ARGS=("$@")

chunks=(
  "backend/tests/test_atom_api.py backend/tests/test_stripe_checkout.py backend/tests/test_subscription_admin.py"
  "backend/tests/test_debug_loop_recovery.py backend/tests/test_project_planning.py backend/tests/test_research_integration.py backend/tests/test_retry_controller.py backend/tests/test_task_evaluation.py"
  "backend/tests/test_task_modes.py backend/tests/test_task_queue.py backend/tests/test_visual_debug_loop.py backend/tests/test_workspace_cleanup.py backend/tests/test_worktree.py backend/tests/test_worktree_simple.py"
)

echo "Using Python: $PYTHON_BIN"
echo "Running backend tests in ${#chunks[@]} chunks"

chunk_index=1
for chunk in "${chunks[@]}"; do
  echo
  echo "==> Chunk ${chunk_index}/${#chunks[@]}"
  echo "    $chunk"
  "$PYTHON_BIN" -m pytest $chunk --no-header "${PYTEST_ARGS[@]}"
  chunk_index=$((chunk_index + 1))
done

echo
echo "All backend test chunks completed successfully."
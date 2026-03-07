# ATOM Development Platform Backend

This package provides a clean starter architecture for AI-driven app development workflows.

## Modules

- `agents/planner_agent.py`: task-to-plan generation.
- `agents/executor_agent.py`: executes steps/commands.
- `agents/debugger_agent.py`: failure analysis + fix suggestions.
- `tools/filesystem_tool.py`: scoped file read/write/list operations.
- `tools/terminal_tool.py`: async command execution with timeout.
- `memory/session_memory.py`: in-memory session + event store.
- `services/orchestrator.py`: coordinates agents/tools/memory.
- `api.py`: FastAPI router mounted at `/api/dev`.

## Endpoints

- `POST /api/dev/tasks/submit`
- `POST /api/dev/tasks/{session_id}/plan`
- `POST /api/dev/tasks/{session_id}/execute`
- `GET /api/dev/tasks/{session_id}/progress`
- `POST /api/dev/tasks/{session_id}/filesystem/write`
- `POST /api/dev/tasks/{session_id}/filesystem/read`
- `POST /api/dev/debug/suggest`

These endpoints are isolated from existing API routes to avoid breaking the frontend.

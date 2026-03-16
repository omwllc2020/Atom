# Atom Enhanced API Documentation

## Overview

The Enhanced API provides a modern multi-agent coding architecture with:

- **Server-Sent Events (SSE)** for live task updates
- **Phase-based execution** with proper retrieval → plan → edit → verify → checkpoint flow
- **Git worktree isolation** for safe concurrent sessions
- **Unified tool registry** for consistent agent operations
- **Intelligent context retrieval** using vector embeddings
- **Approval gates** for suggested changes

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Enhanced API Layer                       │
│                   /api/v2/dev/* endpoints                    │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                 EnhancedAtomOrchestrator                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ EventStream  │  │  Worktree    │  │    Tool      │      │
│  │              │  │   Manager    │  │   Registry   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└────────────────────────────┬────────────────────────────────┘
                             │
                   ┌─────────┴──────────┐
                   ▼                    ▼
         ┌──────────────────┐  ┌──────────────────┐
         │ RepoIntelligence │  │  Agent System    │
         │  - VectorStore   │  │  - CoderAgent    │
         │  - Summarizer    │  │  - PlannerAgent  │
         │  - Indexer       │  │  - VerifierAgent │
         │  - Retriever     │  │  - DebuggerAgent │
         └──────────────────┘  └──────────────────┘
```

## API Endpoints

Base URL: `/api/v2/dev`

### Health & Stats

#### `GET /health`
Health check with feature flags.

**Response:**
```json
{
  "status": "healthy",
  "service": "atom-enhanced",
  "version": "2.0",
  "features": {
    "streaming": true,
    "worktrees": false,
    "intelligence": true
  }
}
```

#### `GET /stats`
Get orchestrator statistics.

**Response:**
```json
{
  "total_sessions": 5,
  "active_sessions": 2,
  "total_tasks": 47,
  "completed_tasks": 43,
  "failed_tasks": 2,
  "tool_executions": 234
}
```

---

### Session Management

#### `POST /sessions`
Create a new development session.

**Body:**
```json
{
  "title": "Fix authentication bug",
  "user_id": "user-123",
  "use_sandbox": true
}
```

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Fix authentication bug",
  "status": "created",
  "stream_url": "/api/v2/dev/sessions/550e8400.../stream"
}
```

#### `GET /sessions/{session_id}`
Get session details.

**Response:**
```json
{
  "session_id": "550e8400...",
  "title": "Fix authentication bug",
  "created_at": "2024-01-15T10:30:00Z",
  "plan": {
    "title": "Authentication fix plan",
    "tasks": [...]
  },
  "event_count": 15
}
```

#### `GET /sessions/{session_id}/stream`
Stream live events using Server-Sent Events (SSE).

**Usage (JavaScript):**
```javascript
const eventSource = new EventSource('/api/v2/dev/sessions/550e8400.../stream');

eventSource.addEventListener('phase', (e) => {
  const data = JSON.parse(e.data);
  console.log(`Phase: ${data.phase} - ${data.status}`);
});

eventSource.addEventListener('tool', (e) => {
  const data = JSON.parse(e.data);
  console.log(`Tool: ${data.tool} - ${data.action}`);
});

eventSource.addEventListener('error', (e) => {
  const data = JSON.parse(e.data);
  console.error('Error:', data.message);
});
```

**Event Types:**
- `phase`: Phase transitions (retrieve, plan, edit, verify, checkpoint)
- `tool`: Tool executions
- `error`: Errors and failures
- `status`: Task status updates
- `keepalive`: Connection maintenance (every 30s)

#### `DELETE /sessions/{session_id}`
Clean up session resources (worktree, temp files).

---

### Task Execution (Phase-Based)

#### Phase 1: `POST /sessions/{session_id}/retrieve`
Retrieve relevant context for a task.

**Query Params:**
- `task` (required): Task description
- `max_files` (optional, default: 5): Maximum files to retrieve

**Response:**
```json
{
  "session_id": "550e8400...",
  "context": {
    "relevant_files": 5,
    "bug_fixes": 3,
    "past_tasks": 2,
    "total_items": 10
  }
}
```

#### Phase 2: `POST /sessions/{session_id}/plan`
Generate execution plan.

**Body:**
```json
{
  "task": "Fix authentication bug in login flow",
  "mode": "suggest"
}
```

**Modes:**
- `auto`: Automatic execution (no approval gates)
- `suggest`: Manual approval required per step

**Response:**
```json
{
  "session_id": "550e8400...",
  "plan": {
    "title": "Authentication fix plan",
    "tasks": [
      {
        "description": "Read login handler",
        "type": "read",
        "status": "pending"
      },
      {
        "description": "Update token validation",
        "type": "edit",
        "status": "pending",
        "requires_approval": true
      }
    ]
  },
  "task_count": 2
}
```

#### Phase 3-6: `POST /sessions/{session_id}/execute`
Execute the full plan through all phases:
1. **Edit**: Apply code changes
2. **Verify**: Run tests and checks
3. **Debug/Retry**: Fix errors (up to max_retries)
4. **Checkpoint**: Record results

**Query Params:**
- `max_retries` (optional, default: 3): Maximum retry attempts per step

**Response:**
```json
{
  "session_id": "550e8400...",
  "status": "success",
  "completed": 5,
  "failed": 0,
  "total": 5
}
```

#### `POST /sessions/{session_id}/steps/{step_idx}/approve`
Approve a step in suggest mode.

**Response:**
```json
{
  "status": "approved",
  "step": 1
}
```

---

### Tool Registry

#### `GET /tools`
List available tools.

**Query Params:**
- `category` (optional): Filter by category

**Response:**
```json
{
  "tools": [
    {
      "name": "read_file",
      "category": "filesystem",
      "description": "Read file contents"
    },
    {
      "name": "run_command",
      "category": "terminal",
      "description": "Execute shell commands"
    }
  ],
  "categories": ["filesystem", "terminal", "git", "search"]
}
```

#### `GET /tools/stats`
Get tool usage statistics.

**Response:**
```json
{
  "read_file": {"count": 234, "errors": 2},
  "write_file": {"count": 87, "errors": 1},
  "run_command": {"count": 45, "errors": 0}
}
```

---

### Intelligence System

#### `POST /intelligence/initialize`
Initialize or rebuild the repo intelligence system.

**Query Params:**
- `force_rebuild` (optional, default: false): Rebuild from scratch

**Response:**
```json
{
  "status": "initialized",
  "files_indexed": 234,
  "total_chunks": 1247,
  "index_time_seconds": 12.5
}
```

#### `GET /intelligence/search`
Semantic code search using vector embeddings.

**Query Params:**
- `q` (required): Search query
- `max_results` (optional, default: 10): Maximum results

**Response:**
```json
{
  "query": "authentication token validation",
  "results": [
    {
      "file_path": "backend/auth/token.py",
      "content": "def validate_token(token: str) -> bool:\n    ...",
      "score": 0.87,
      "metadata": {
        "type": "file",
        "language": "python"
      }
    }
  ]
}
```

---

### Worktree Management

**Note:** Only available when `use_worktrees=True`

#### `GET /worktrees`
List active worktrees.

**Response:**
```json
{
  "worktrees": {
    "550e8400...": "/workspaces/Atom/.atom_worktrees/550e8400...",
    "660e9500...": "/workspaces/Atom/.atom_worktrees/660e9500..."
  }
}
```

#### `POST /worktrees/cleanup`
Clean up stale worktrees.

**Response:**
```json
{
  "cleaned": 3
}
```

---

## Event Streaming Protocol

The Enhanced API uses **Server-Sent Events (SSE)** for live updates.

### SSE Format

Each event follows this structure:
```
event: <event_type>
data: <JSON payload>
id: <optional_message_id>

```

### Event Types

#### `phase`
Phase transitions in task execution.

**Payload:**
```json
{
  "session_id": "550e8400...",
  "phase": "retrieve|plan|edit|verify|checkpoint",
  "status": "started|completed|failed",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### `tool`
Tool execution events.

**Payload:**
```json
{
  "session_id": "550e8400...",
  "tool": "read_file",
  "action": "start|success|error",
  "args": {"file_path": "src/auth.py"},
  "result": "...",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### `status`
Task status updates.

**Payload:**
```json
{
  "session_id": "550e8400...",
  "task_idx": 2,
  "status": "pending|in_progress|completed|failed",
  "message": "Updated authentication logic"
}
```

#### `error`
Error notifications.

**Payload:**
```json
{
  "session_id": "550e8400...",
  "error_type": "ToolExecutionError",
  "message": "Failed to write file: Permission denied",
  "recoverable": true
}
```

#### `keepalive`
Connection maintenance (sent every 30 seconds).

**Payload:**
```json
{
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

## Usage Examples

### Complete Task Flow

```python
import requests
import json
from sseclient import SSEClient

BASE_URL = "http://localhost:8000/api/v2/dev"

# 1. Create session
response = requests.post(f"{BASE_URL}/sessions", json={
    "title": "Fix authentication bug",
    "use_sandbox": True
})
session_id = response.json()["session_id"]

# 2. Connect to event stream
stream_url = f"{BASE_URL}/sessions/{session_id}/stream"
messages = SSEClient(stream_url)

def handle_events():
    for msg in messages:
        if msg.event == "phase":
            data = json.loads(msg.data)
            print(f"Phase: {data['phase']} - {data['status']}")
        elif msg.event == "error":
            data = json.loads(msg.data)
            print(f"Error: {data['message']}")

# Start event handler in background
import threading
threading.Thread(target=handle_events, daemon=True).start()

# 3. Retrieve context
requests.post(f"{BASE_URL}/sessions/{session_id}/retrieve", params={
    "task": "Fix authentication bug in login flow",
    "max_files": 5
})

# 4. Generate plan
requests.post(f"{BASE_URL}/sessions/{session_id}/plan", json={
    "task": "Fix authentication bug in login flow",
    "mode": "auto"
})

# 5. Execute plan
response = requests.post(f"{BASE_URL}/sessions/{session_id}/execute", params={
    "max_retries": 3
})

print(f"Execution result: {response.json()}")

# 6. Cleanup
requests.delete(f"{BASE_URL}/sessions/{session_id}")
```

### JavaScript Client

```javascript
class AtomClient {
  constructor(baseUrl = 'http://localhost:8000/api/v2/dev') {
    this.baseUrl = baseUrl;
  }

  async createSession(title, useSandbox = false) {
    const response = await fetch(`${this.baseUrl}/sessions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, use_sandbox: useSandbox })
    });
    return await response.json();
  }

  streamEvents(sessionId, handlers = {}) {
    const eventSource = new EventSource(
      `${this.baseUrl}/sessions/${sessionId}/stream`
    );

    eventSource.addEventListener('phase', (e) => {
      const data = JSON.parse(e.data);
      handlers.onPhase?.(data);
    });

    eventSource.addEventListener('tool', (e) => {
      const data = JSON.parse(e.data);
      handlers.onTool?.(data);
    });

    eventSource.addEventListener('error', (e) => {
      const data = JSON.parse(e.data);
      handlers.onError?.(data);
    });

    return eventSource;
  }

  async executeTask(sessionId, task, mode = 'auto') {
    // Retrieve
    await fetch(`${this.baseUrl}/sessions/${sessionId}/retrieve?` +
      new URLSearchParams({ task, max_files: 5 }), { method: 'POST' });

    // Plan
    await fetch(`${this.baseUrl}/sessions/${sessionId}/plan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task, mode })
    });

    // Execute
    const response = await fetch(
      `${this.baseUrl}/sessions/${sessionId}/execute`,
      { method: 'POST' }
    );
    return await response.json();
  }
}

// Usage
const client = new AtomClient();
const session = await client.createSession('Fix bug');

const eventSource = client.streamEvents(session.session_id, {
  onPhase: (data) => console.log('Phase:', data.phase),
  onTool: (data) => console.log('Tool:', data.tool),
  onError: (data) => console.error('Error:', data.message)
});

await client.executeTask(session.session_id, 'Fix authentication');
```

---

## Integration with Existing API

The Enhanced API (`/api/v2/dev/*`) runs alongside the legacy API (`/api/dev/*`):

| Feature | Legacy API | Enhanced API |
|---------|-----------|--------------|
| Base Path | `/api/dev` | `/api/v2/dev` |
| Orchestrator | `AtomDevelopmentOrchestrator` | `EnhancedAtomOrchestrator` |
| Execution | Step-based | Phase-based |
| Streaming | ❌ No | ✅ SSE |
| Worktrees | ❌ No | ✅ Optional |
| Intelligence | ✅ Basic | ✅ Full retrieval |
| Tool Registry | ❌ No | ✅ Unified |
| Approval Gates | ❌ No | ✅ Suggest mode |

Both APIs can run concurrently. Choose based on your needs:
- **Use legacy API** for backward compatibility, simple tasks
- **Use enhanced API** for streaming, sandboxing, modern architecture

---

## Configuration

### Server Setup

```python
from fastapi import FastAPI
from pathlib import Path
from atom_platform.enhanced_api import create_enhanced_dev_router

app = FastAPI()

# Add enhanced API
workspace_root = Path("/workspaces/Atom")
enhanced_router = create_enhanced_dev_router(
    workspace_root=workspace_root,
    use_worktrees=True  # Enable git worktree isolation
)
app.include_router(enhanced_router)
```

### Environment Variables

```bash
# Intelligence system
ATOM_INTELLIGENCE_PATH=.atom_intelligence

# Worktrees
ATOM_WORKTREES_PATH=.atom_worktrees
ATOM_WORKTREES_MAX_AGE=3600  # 1 hour

# Event streaming
ATOM_STREAM_KEEPALIVE=30  # 30 seconds
ATOM_STREAM_TIMEOUT=300    # 5 minutes
```

---

## Error Handling

All endpoints return standard HTTP status codes:

- `200 OK`: Success
- `400 Bad Request`: Invalid request parameters
- `404 Not Found`: Resource not found
- `503 Service Unavailable`: Service not ready (e.g., intelligence not initialized)
- `500 Internal Server Error`: Unexpected error

Error response format:
```json
{
  "detail": "Session not found",
  "error_code": "SESSION_NOT_FOUND",
  "session_id": "550e8400..."
}
```

---

## Performance Considerations

### Connection Limits

SSE connections are long-lived. Configure your reverse proxy:

**Nginx:**
```nginx
location /api/v2/dev/ {
    proxy_pass http://backend;
    proxy_read_timeout 5m;
    proxy_buffering off;
}
```

**Apache:**
```apache
<Location /api/v2/dev/>
    ProxyPass http://backend
    ProxyPassReverse http://backend
    SetEnv proxy-nokeepalive 1
</Location>
```

### Scalability

- **Worktrees**: Each session creates a git worktree (~100MB). Limit concurrent sessions or use cleanup endpoint.
- **Intelligence**: Initial indexing takes 10-60s depending on repo size. Run `POST /intelligence/initialize` on startup.
- **Event Streams**: Each stream uses 1 connection. Close inactive streams promptly.

---

## Security

### Authentication

Add authentication middleware before the router:

```python
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer

security = HTTPBearer()

async def verify_token(credentials = Security(security)):
    if not validate_jwt(credentials.credentials):
        raise HTTPException(status_code=401, detail="Invalid token")
    return credentials.credentials

enhanced_router = create_enhanced_dev_router(
    workspace_root=workspace_root,
    dependencies=[Depends(verify_token)]
)
```

### Sandboxing

Always use `use_sandbox=True` in production to isolate sessions in git worktrees.

---

## Troubleshooting

### Intelligence Not Initialized

**Error:** `Intelligence system not initialized`

**Solution:**
```bash
curl -X POST http://localhost:8000/api/v2/dev/intelligence/initialize
```

### SSE Connection Drops

**Symptoms:** Client disconnects after 60s

**Solution:** Check proxy timeouts and buffering settings.

### Worktree Cleanup

**Symptoms:** Disk space fills up

**Solution:**
```bash
curl -X POST http://localhost:8000/api/v2/dev/worktrees/cleanup
```

---

## Next Steps

- See [MIGRATION_GUIDE.md](./MIGRATION_GUIDE.md) for migrating from legacy API
- See [ARCHITECTURE.md](./ARCHITECTURE.md) for system design details
- See [REPO_INTELLIGENCE_README.md](../memory/REPO_INTELLIGENCE_README.md) for intelligence system docs

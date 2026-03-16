# Migration Guide: Legacy to Enhanced API

## Overview

This guide helps you migrate from Atom's legacy API (`/api/dev`) to the enhanced API (`/api/v2/dev`) with minimal disruption.

**Key Changes:**
- Step-based → Phase-based execution
- No streaming → SSE streaming
- Single workspace → Optional worktree isolation
- Basic context → Intelligent retrieval
- Direct tool calls → Unified tool registry

**Migration Strategy:**
1. **Run both APIs in parallel** (backward compatible)
2. **Migrate endpoints incrementally** (one feature at a time)
3. **Test thoroughly** before deprecating legacy
4. **Update clients gradually** (feature flags)

---

## Quick Comparison

### Endpoint Mapping

| Legacy API | Enhanced API | Changes |
|-----------|-------------|---------|
| `POST /api/dev/tasks` | `POST /api/v2/dev/sessions` | New session model |
| `GET /api/dev/tasks/{id}` | `GET /api/v2/dev/sessions/{id}` | Renamed resource |
| ❌ N/A | `GET /api/v2/dev/sessions/{id}/stream` | New SSE endpoint |
| `POST /api/dev/tasks/{id}/execute` | `POST /api/v2/dev/sessions/{id}/retrieve`<br>`POST /api/v2/dev/sessions/{id}/plan`<br>`POST /api/v2/dev/sessions/{id}/execute` | Split into phases |
| `GET /api/dev/intelligence/*` | `GET /api/v2/dev/intelligence/*` | Same interface |

### Request/Response Format

#### Legacy: Create Task
```http
POST /api/dev/tasks
Content-Type: application/json

{
  "title": "Fix authentication",
  "prompt": "Fix the login bug",
  "user_id": "user-123"
}
```

Response:
```json
{
  "task_id": "task-abc",
  "status": "created"
}
```

#### Enhanced: Create Session
```http
POST /api/v2/dev/sessions
Content-Type: application/json

{
  "title": "Fix authentication",
  "user_id": "user-123",
  "use_sandbox": true
}
```

Response:
```json
{
  "session_id": "550e8400-...",
  "title": "Fix authentication",
  "status": "created",
  "stream_url": "/api/v2/dev/sessions/550e8400.../stream"
}
```

**Key Differences:**
- `task_id` → `session_id` (UUIDs)
- Added `use_sandbox` flag
- Includes `stream_url` for SSE

---

## Migration Scenarios

### Scenario 1: Basic Task Execution

#### Before (Legacy)
```python
import requests

# Create and execute task in one call
response = requests.post("http://localhost:8000/api/dev/tasks", json={
    "title": "Fix bug",
    "prompt": "Fix authentication bug in login flow"
})

task_id = response.json()["task_id"]

# Poll for completion
while True:
    response = requests.get(f"http://localhost:8000/api/dev/tasks/{task_id}")
    status = response.json()["status"]
    if status in ["completed", "failed"]:
        break
    time.sleep(1)

print(f"Task {status}")
```

#### After (Enhanced)
```python
import requests
from sseclient import SSEClient

# Create session
response = requests.post("http://localhost:8000/api/v2/dev/sessions", json={
    "title": "Fix bug",
    "user_id": "user-123"
})
session_id = response.json()["session_id"]

# Connect to event stream
stream_url = f"http://localhost:8000/api/v2/dev/sessions/{session_id}/stream"
messages = SSEClient(stream_url)

def handle_events():
    for msg in messages:
        if msg.event == "status":
            data = json.loads(msg.data)
            print(f"Status: {data['status']}")
            if data['status'] in ["completed", "failed"]:
                break

# Start event handler
import threading
threading.Thread(target=handle_events, daemon=True).start()

# Execute task with phases
task = "Fix authentication bug in login flow"

# Phase 1: Retrieve
requests.post(f"http://localhost:8000/api/v2/dev/sessions/{session_id}/retrieve",
              params={"task": task})

# Phase 2: Plan
requests.post(f"http://localhost:8000/api/v2/dev/sessions/{session_id}/plan",
              json={"task": task, "mode": "auto"})

# Phase 3-6: Execute
response = requests.post(f"http://localhost:8000/api/v2/dev/sessions/{session_id}/execute")
print(response.json())
```

**Benefits of Enhanced:**
- Real-time updates (no polling)
- Explicit phases (better observability)
- Retrieval step (better context)

---

### Scenario 2: Suggested Changes (Manual Approval)

#### Before (Legacy)
```python
# Legacy doesn't support approval gates
# Must handle externally
```

#### After (Enhanced)
```python
# Create session with suggest mode
response = requests.post("http://localhost:8000/api/v2/dev/sessions", json={
    "title": "Refactor auth",
    "user_id": "user-123"
})
session_id = response.json()["session_id"]

# Generate plan in suggest mode
response = requests.post(
    f"http://localhost:8000/api/v2/dev/sessions/{session_id}/plan",
    json={"task": "Refactor authentication", "mode": "suggest"}
)
plan = response.json()["plan"]

# Review and approve each step
for idx, task in enumerate(plan["tasks"]):
    if task["requires_approval"]:
        print(f"Step {idx}: {task['description']}")
        approval = input("Approve? (y/n): ")
        
        if approval.lower() == 'y':
            requests.post(
                f"http://localhost:8000/api/v2/dev/sessions/{session_id}/steps/{idx}/approve"
            )

# Execute approved steps
requests.post(f"http://localhost:8000/api/v2/dev/sessions/{session_id}/execute")
```

**Benefits:**
- Built-in approval workflow
- Step-by-step review
- Safer for sensitive changes

---

### Scenario 3: Concurrent Sessions

#### Before (Legacy)
```python
# Legacy shares workspace - risky for concurrent tasks
task1 = requests.post("/api/dev/tasks", json={"title": "Task 1", "prompt": "..."})
task2 = requests.post("/api/dev/tasks", json={"title": "Task 2", "prompt": "..."})

# Both tasks modify same files - potential conflicts!
```

#### After (Enhanced)
```python
# Enhanced uses worktrees for isolation
session1 = requests.post("/api/v2/dev/sessions", json={
    "title": "Task 1",
    "use_sandbox": True  # Creates worktree
})

session2 = requests.post("/api/v2/dev/sessions", json={
    "title": "Task 2",
    "use_sandbox": True  # Creates separate worktree
})

# Both sessions work independently
# No conflicts, safe concurrency
```

**Benefits:**
- True isolation
- Safe parallelism
- Independent rollback

---

### Scenario 4: Intelligence Integration

#### Before (Legacy)
```python
# Initialize intelligence
requests.post("/api/dev/intelligence/initialize")

# Execute task (uses intelligence internally)
requests.post("/api/dev/tasks", json={
    "title": "Task",
    "prompt": "Add authentication"
})

# Manual search
response = requests.get("/api/dev/intelligence/search", params={"q": "auth"})
```

#### After (Enhanced)
```python
# Initialize intelligence (same)
requests.post("/api/v2/dev/intelligence/initialize")

# Execute task with explicit retrieval phase
session = requests.post("/api/v2/dev/sessions", json={"title": "Task"})
session_id = session.json()["session_id"]

# Retrieve context explicitly
response = requests.post(
    f"/api/v2/dev/sessions/{session_id}/retrieve",
    params={"task": "Add authentication", "max_files": 10}
)
context = response.json()["context"]
print(f"Retrieved {context['total_items']} relevant items")

# Generate plan with context
requests.post(f"/api/v2/dev/sessions/{session_id}/plan",
              json={"task": "Add authentication"})

# Execute
requests.post(f"/api/v2/dev/sessions/{session_id}/execute")

# Search (same interface)
response = requests.get("/api/v2/dev/intelligence/search", params={"q": "auth"})
```

**Benefits:**
- Explicit retrieval step
- Visible context size
- Same search interface

---

## Client Updates

### JavaScript/TypeScript

#### Legacy Client
```javascript
class AtomClient {
  async createTask(title, prompt) {
    const response = await fetch('/api/dev/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, prompt })
    });
    return await response.json();
  }

  async pollTask(taskId) {
    const response = await fetch(`/api/dev/tasks/${taskId}`);
    return await response.json();
  }
}
```

#### Enhanced Client
```javascript
class EnhancedAtomClient {
  async createSession(title, useSandbox = false) {
    const response = await fetch('/api/v2/dev/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, use_sandbox: useSandbox })
    });
    return await response.json();
  }

  streamEvents(sessionId, handlers = {}) {
    const eventSource = new EventSource(
      `/api/v2/dev/sessions/${sessionId}/stream`
    );

    eventSource.addEventListener('phase', (e) => {
      handlers.onPhase?.(JSON.parse(e.data));
    });

    eventSource.addEventListener('status', (e) => {
      handlers.onStatus?.(JSON.parse(e.data));
    });

    eventSource.addEventListener('error', (e) => {
      handlers.onError?.(JSON.parse(e.data));
    });

    return eventSource;
  }

  async executeTask(sessionId, task, mode = 'auto') {
    // Retrieve
    await fetch(
      `/api/v2/dev/sessions/${sessionId}/retrieve?task=${encodeURIComponent(task)}`,
      { method: 'POST' }
    );

    // Plan
    await fetch(`/api/v2/dev/sessions/${sessionId}/plan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task, mode })
    });

    // Execute
    const response = await fetch(
      `/api/v2/dev/sessions/${sessionId}/execute`,
      { method: 'POST' }
    );
    return await response.json();
  }
}
```

### Python

#### Legacy Client
```python
class AtomClient:
    def __init__(self, base_url):
        self.base_url = base_url
    
    def create_task(self, title, prompt):
        response = requests.post(f"{self.base_url}/api/dev/tasks", json={
            "title": title,
            "prompt": prompt
        })
        return response.json()
    
    def wait_for_completion(self, task_id):
        while True:
            response = requests.get(f"{self.base_url}/api/dev/tasks/{task_id}")
            status = response.json()["status"]
            if status in ["completed", "failed"]:
                return status
            time.sleep(1)
```

#### Enhanced Client
```python
from sseclient import SSEClient
import threading

class EnhancedAtomClient:
    def __init__(self, base_url):
        self.base_url = base_url
    
    def create_session(self, title, use_sandbox=False):
        response = requests.post(f"{self.base_url}/api/v2/dev/sessions", json={
            "title": title,
            "use_sandbox": use_sandbox
        })
        return response.json()
    
    def stream_events(self, session_id, handlers=None):
        """Stream events with custom handlers."""
        handlers = handlers or {}
        url = f"{self.base_url}/api/v2/dev/sessions/{session_id}/stream"
        
        messages = SSEClient(url)
        for msg in messages:
            handler = handlers.get(msg.event)
            if handler:
                data = json.loads(msg.data)
                handler(data)
    
    def execute_task(self, session_id, task, mode="auto"):
        """Execute task with all phases."""
        # Retrieve
        requests.post(
            f"{self.base_url}/api/v2/dev/sessions/{session_id}/retrieve",
            params={"task": task}
        )
        
        # Plan
        requests.post(
            f"{self.base_url}/api/v2/dev/sessions/{session_id}/plan",
            json={"task": task, "mode": mode}
        )
        
        # Execute
        response = requests.post(
            f"{self.base_url}/api/v2/dev/sessions/{session_id}/execute"
        )
        return response.json()
```

---

## Database Migration

### Legacy Session Structure
```python
{
    "_id": "task-abc",
    "title": "Fix bug",
    "status": "in_progress",
    "created_at": "2024-01-15T10:00:00Z",
    "steps": [
        {"action": "read", "file": "auth.py", "status": "completed"},
        {"action": "write", "file": "auth.py", "status": "pending"}
    ]
}
```

### Enhanced Session Structure
```python
{
    "_id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Fix bug",
    "user_id": "user-123",
    "created_at": "2024-01-15T10:00:00Z",
    "latest_plan": {
        "title": "Authentication fix plan",
        "mode": "auto",
        "tasks": [
            {
                "description": "Read auth.py",
                "type": "read",
                "status": "completed",
                "approved": True
            }
        ]
    },
    "events": [
        {"type": "phase", "data": {"phase": "retrieve", "status": "started"}},
        {"type": "tool", "data": {"tool": "read_file", "action": "success"}}
    ],
    "worktree_path": "/workspaces/Atom/.atom_worktrees/550e8400...",
    "context": {
        "relevant_files": [...],
        "bug_fixes": [...],
        "past_tasks": [...]
    }
}
```

### Migration Script
```python
from pymongo import MongoClient
from datetime import datetime
import uuid

def migrate_sessions():
    """Migrate legacy tasks to enhanced sessions."""
    client = MongoClient()
    legacy_db = client.atom
    enhanced_db = client.atom_v2
    
    for task in legacy_db.tasks.find():
        session = {
            "_id": str(uuid.uuid4()),
            "legacy_id": task["_id"],
            "title": task["title"],
            "user_id": task.get("user_id"),
            "created_at": task["created_at"],
            "latest_plan": {
                "title": task["title"],
                "mode": "auto",
                "tasks": [
                    {
                        "description": step.get("action", "Unknown"),
                        "type": step.get("action", "unknown"),
                        "status": step.get("status", "pending"),
                        "approved": step.get("status") == "completed"
                    }
                    for step in task.get("steps", [])
                ]
            },
            "events": [],
            "context": {}
        }
        
        enhanced_db.sessions.insert_one(session)
        print(f"Migrated {task['_id']} -> {session['_id']}")

if __name__ == "__main__":
    migrate_sessions()
```

---

## Feature Flag Strategy

### Gradual Rollout

```python
# config.py
FEATURE_FLAGS = {
    "use_enhanced_api": False,        # Master switch
    "enable_streaming": False,        # SSE streaming
    "enable_worktrees": False,        # Git isolation
    "enable_phase_execution": False,  # Phase-based flow
    "enable_approval_gates": False    # Suggest mode
}

# server.py
from config import FEATURE_FLAGS

app = FastAPI()

# Always include legacy API
app.include_router(legacy_router)

# Conditionally include enhanced API
if FEATURE_FLAGS["use_enhanced_api"]:
    enhanced_router = create_enhanced_dev_router(
        workspace_root=workspace_root,
        use_worktrees=FEATURE_FLAGS["enable_worktrees"]
    )
    app.include_router(enhanced_router)
```

### Client-Side Feature Detection

```javascript
class AtomClient {
  constructor(baseUrl) {
    this.baseUrl = baseUrl;
    this.enhancedAvailable = null;
  }

  async detectFeatures() {
    try {
      const response = await fetch(`${this.baseUrl}/api/v2/dev/health`);
      if (response.ok) {
        const data = await response.json();
        this.enhancedAvailable = true;
        this.features = data.features;
        return true;
      }
    } catch (e) {
      this.enhancedAvailable = false;
    }
    return false;
  }

  async createTask(title, prompt) {
    if (this.enhancedAvailable) {
      // Use enhanced API
      const session = await this.createSession(title);
      await this.executeTask(session.session_id, prompt);
      return session;
    } else {
      // Fallback to legacy API
      return await this.createLegacyTask(title, prompt);
    }
  }
}
```

---

## Testing Strategy

### Parallel Testing

```python
import pytest

@pytest.fixture
def legacy_client():
    return LegacyAtomClient("http://localhost:8000")

@pytest.fixture
def enhanced_client():
    return EnhancedAtomClient("http://localhost:8000")

def test_task_execution_compatibility(legacy_client, enhanced_client):
    """Ensure both APIs produce same results."""
    task = "Fix authentication bug"
    
    # Run on legacy
    legacy_result = legacy_client.create_and_execute(task)
    
    # Run on enhanced
    session = enhanced_client.create_session("Test")
    enhanced_result = enhanced_client.execute_task(session["session_id"], task)
    
    # Compare outcomes
    assert legacy_result["status"] == enhanced_result["status"]
    # Add more assertions as needed
```

### Load Testing

```python
import asyncio
import time

async def test_concurrent_sessions():
    """Test multiple concurrent sessions with worktrees."""
    client = EnhancedAtomClient()
    
    async def run_session(idx):
        session = await client.create_session(
            title=f"Session {idx}",
            use_sandbox=True
        )
        result = await client.execute_task(
            session["session_id"],
            f"Task {idx}"
        )
        return result
    
    start = time.time()
    results = await asyncio.gather(*[run_session(i) for i in range(10)])
    duration = time.time() - start
    
    print(f"10 concurrent sessions: {duration:.2f}s")
    assert all(r["status"] == "success" for r in results)
```

---

## Rollback Plan

### If Issues Arise

1. **Immediate Rollback:**
   ```python
   # Set feature flag to False
   FEATURE_FLAGS["use_enhanced_api"] = False
   
   # Restart server
   # Legacy API still works
   ```

2. **Data Preservation:**
   ```python
   # Enhanced sessions are separate
   # No risk to legacy data
   
   # Optionally export enhanced sessions
   python scripts/export_sessions.py --output backup.json
   ```

3. **Client Fallback:**
   ```javascript
   // Clients detect enhanced unavailable
   // Automatically fall back to legacy
   const enhancedAvailable = await client.detectFeatures();
   if (!enhancedAvailable) {
     console.warn("Enhanced API unavailable, using legacy");
   }
   ```

---

## Deprecation Timeline

### Recommended Schedule

| Phase | Duration | Actions |
|-------|----------|---------|
| **Phase 1: Deployment** | Week 1-2 | Deploy enhanced API alongside legacy |
| **Phase 2: Beta Testing** | Week 3-4 | Internal testing, collect feedback |
| **Phase 3: Gradual Rollout** | Week 5-8 | Enable for 10% → 50% → 100% of users |
| **Phase 4: Legacy Deprecation** | Week 9-12 | Announce deprecation, migrate remaining users |
| **Phase 5: Legacy Removal** | Week 13+ | Remove legacy API endpoints |

### Communication

**Week 1 (Deployment):**
- Announce new enhanced API availability
- Share documentation links
- Highlight key features

**Week 5 (Rollout Start):**
- Email users about gradual migration
- Provide migration guide
- Offer support for issues

**Week 9 (Deprecation Notice):**
- Announce legacy API deprecation date
- Final migration deadline
- Support for stragglers

**Week 13 (Removal):**
- Remove legacy endpoints
- Update documentation
- Monitor for issues

---

## Common Issues & Solutions

### Issue: SSE Connections Drop

**Symptom:** Event stream disconnects after 60 seconds

**Solution:**
```nginx
# nginx.conf
location /api/v2/dev/ {
    proxy_pass http://backend;
    proxy_read_timeout 5m;
    proxy_buffering off;
    proxy_set_header Connection '';
}
```

### Issue: Worktree Disk Usage

**Symptom:** `.atom_worktrees/` directory grows large

**Solution:**
```bash
# Setup cron job to cleanup
0 * * * * curl -X POST http://localhost:8000/api/v2/dev/worktrees/cleanup

# Or cleanup manually
curl -X POST http://localhost:8000/api/v2/dev/worktrees/cleanup
```

### Issue: Intelligence Not Initialized

**Symptom:** Context retrieval fails with 503 error

**Solution:**
```python
# Initialize on server startup
@app.on_event("startup")
async def startup():
    orchestrator = EnhancedAtomOrchestrator(workspace_root)
    await orchestrator.initialize_intelligence()

# Or manually
curl -X POST http://localhost:8000/api/v2/dev/intelligence/initialize
```

### Issue: Old Clients Don't Support Enhanced

**Symptom:** Clients break when enhanced API deployed

**Solution:**
```python
# Keep legacy API active
# Enhanced is additive, not replacement (yet)
app.include_router(legacy_router)  # Keep this
app.include_router(enhanced_router)  # Add this

# Both work simultaneously
```

---

## Resources

- [Enhanced API Documentation](./ENHANCED_API_README.md)
- [Architecture Overview](./ARCHITECTURE.md)
- [Repo Intelligence Guide](../memory/REPO_INTELLIGENCE_README.md)
- [Tool Development](../tools/TOOL_GUIDE.md)

## Support

- GitHub Issues: [github.com/your-org/atom/issues](https://github.com/your-org/atom/issues)
- Documentation: [docs.atom.dev](https://docs.atom.dev)
- Discord: [discord.gg/atom](https://discord.gg/atom)

---

## Checklist

Use this checklist to track your migration:

- [ ] Deploy enhanced API alongside legacy
- [ ] Initialize repo intelligence system
- [ ] Test basic task execution with enhanced API
- [ ] Test SSE streaming from client
- [ ] Test worktree isolation (if using)
- [ ] Update client libraries
- [ ] Run parallel tests (legacy vs enhanced)
- [ ] Enable feature flag for beta users
- [ ] Collect feedback and fix issues
- [ ] Gradually increase rollout percentage
- [ ] Announce legacy deprecation
- [ ] Complete full migration
- [ ] Remove legacy API endpoints
- [ ] Celebrate! 🎉

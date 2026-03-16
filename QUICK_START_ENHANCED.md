# Atom Enhanced Architecture - Quick Start

## Installation

### 1. Install Dependencies

```bash
# Navigate to backend directory
cd /workspaces/Atom/backend

# Install Python dependencies (includes sse-starlette, chromadb, etc.)
pip install -r requirements.txt
```

### 2. Initialize Repository Intelligence

```bash
# From workspace root
cd /workspaces/Atom

# Run initialization script
python backend/initialize_intelligence.py
```

This will:
- Index all files in the repository
- Generate code summaries
- Build vector embeddings
- Create `.atom_intelligence/` directory

**Expected Time:** 10-60 seconds depending on repo size

### 3. Update Server Configuration

Edit `backend/server.py` to include the enhanced API:

```python
from fastapi import FastAPI
from pathlib import Path
from atom_platform.enhanced_api import create_enhanced_dev_router

app = FastAPI()

# Add enhanced API router
workspace_root = Path("/workspaces/Atom")
enhanced_router = create_enhanced_dev_router(
    workspace_root=workspace_root,
    use_worktrees=True  # Enable git worktree isolation
)
app.include_router(enhanced_router)

# Initialize intelligence on startup
@app.on_event("startup")
async def startup():
    from atom_platform.services.enhanced_orchestrator import EnhancedAtomOrchestrator
    orchestrator = EnhancedAtomOrchestrator(workspace_root)
    await orchestrator.initialize_intelligence()
    print("✅ Enhanced Atom orchestrator initialized")
```

### 4. Start the Server

```bash
# Development mode (with auto-reload)
uvicorn backend.server:app --reload --port 8000

# Production mode
uvicorn backend.server:app --host 0.0.0.0 --port 8000 --workers 4
```

### 5. Test the API

**Health Check:**
```bash
curl http://localhost:8000/api/v2/dev/health
```

**Create a Session:**
```bash
curl -X POST http://localhost:8000/api/v2/dev/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Test Task",
    "use_sandbox": true
  }'
```

**Stream Events (in browser or with SSE client):**
```bash
curl -N http://localhost:8000/api/v2/dev/sessions/{session_id}/stream
```

**Execute a Task:**
```bash
# Get session_id from create session response
SESSION_ID="your-session-id"

# Phase 1: Retrieve context
curl -X POST "http://localhost:8000/api/v2/dev/sessions/$SESSION_ID/retrieve?task=Fix+authentication&max_files=5"

# Phase 2: Generate plan
curl -X POST "http://localhost:8000/api/v2/dev/sessions/$SESSION_ID/plan" \
  -H "Content-Type: application/json" \
  -d '{"task": "Fix authentication bug", "mode": "auto"}'

# Phase 3-6: Execute
curl -X POST "http://localhost:8000/api/v2/dev/sessions/$SESSION_ID/execute"
```

---

## Testing

### Run Unit Tests

```bash
cd /workspaces/Atom

# Run all tests
pytest backend/tests/

# Run specific test file
pytest backend/tests/test_enhanced_orchestrator.py

# With coverage
pytest --cov=atom_platform backend/tests/
```

### Manual Testing with Python

```python
import requests
import json
from sseclient import SSEClient
import threading

BASE_URL = "http://localhost:8000/api/v2/dev"

# Create session
response = requests.post(f"{BASE_URL}/sessions", json={
    "title": "Fix authentication",
    "use_sandbox": True
})
session = response.json()
session_id = session["session_id"]
print(f"Created session: {session_id}")

# Stream events in background
def stream_events():
    messages = SSEClient(f"{BASE_URL}/sessions/{session_id}/stream")
    for msg in messages:
        if msg.event != 'keepalive':
            print(f"[{msg.event}] {msg.data}")

threading.Thread(target=stream_events, daemon=True).start()

# Execute task
task = "Fix authentication bug in login flow"

# Retrieve
print("Phase 1: Retrieving context...")
requests.post(f"{BASE_URL}/sessions/{session_id}/retrieve", params={
    "task": task,
    "max_files": 5
})

# Plan
print("Phase 2: Generating plan...")
requests.post(f"{BASE_URL}/sessions/{session_id}/plan", json={
    "task": task,
    "mode": "auto"
})

# Execute
print("Phase 3-6: Executing...")
result = requests.post(f"{BASE_URL}/sessions/{session_id}/execute")
print(f"Result: {result.json()}")
```

---

## Environment Variables (Optional)

Create `.env` file in workspace root:

```bash
# Intelligence System
ATOM_INTELLIGENCE_PATH=.atom_intelligence
ATOM_INTELLIGENCE_MODEL=all-MiniLM-L6-v2
ATOM_INTELLIGENCE_MAX_FILES=1000

# Worktrees
ATOM_WORKTREES_PATH=.atom_worktrees
ATOM_WORKTREES_MAX_AGE=3600  # 1 hour
ATOM_WORKTREES_CLEANUP_INTERVAL=300  # 5 minutes

# Event Streaming
ATOM_STREAM_KEEPALIVE=30  # 30 seconds
ATOM_STREAM_TIMEOUT=300  # 5 minutes
ATOM_STREAM_MAX_SUBSCRIBERS=100

# Tool Registry
ATOM_TOOL_TIMEOUT=60  # 60 seconds
ATOM_TOOL_MAX_RETRIES=3

# LLM (Required for summarization)
OPENAI_API_KEY=sk-...
# Or for Anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Troubleshooting

### Issue: Intelligence Not Initialized

**Error:**
```
503 Service Unavailable: Intelligence system not initialized
```

**Solution:**
```bash
# Manually initialize
curl -X POST http://localhost:8000/api/v2/dev/intelligence/initialize

# Or force rebuild
curl -X POST "http://localhost:8000/api/v2/dev/intelligence/initialize?force_rebuild=true"
```

### Issue: SSE Connection Drops

**Error:** Event stream disconnects after 60 seconds

**Solution:** Configure reverse proxy (Nginx example):
```nginx
location /api/v2/dev/ {
    proxy_pass http://backend;
    proxy_read_timeout 5m;
    proxy_buffering off;
    proxy_set_header Connection '';
}
```

### Issue: Worktree Creation Fails

**Error:**
```
GitCommandError: fatal: cannot create worktree
```

**Solution:**
```bash
# Check if .atom_worktrees exists
mkdir -p /workspaces/Atom/.atom_worktrees

# Clean up stale worktrees
curl -X POST http://localhost:8000/api/v2/dev/worktrees/cleanup
```

### Issue: Import Errors

**Error:**
```
ImportError: No module named 'sse_starlette'
```

**Solution:**
```bash
# Reinstall dependencies
pip install -r backend/requirements.txt

# Verify installation
pip list | grep sse-starlette
```

---

## Next Steps

1. ✅ **Read Documentation:**
   - [Enhanced API Docs](backend/atom_platform/ENHANCED_API_README.md)
   - [Architecture Overview](backend/atom_platform/ARCHITECTURE.md)
   - [Migration Guide](backend/atom_platform/MIGRATION_GUIDE.md)

2. ✅ **Test Basic Functionality:**
   - Create a session
   - Stream events
   - Execute a simple task

3. ✅ **Enable Features:**
   - Try with worktrees (`use_sandbox=true`)
   - Test suggest mode (`mode="suggest"`)
   - Use semantic search

4. ✅ **Monitor Performance:**
   - Check `/api/v2/dev/stats`
   - Review tool usage (`/api/v2/dev/tools/stats`)
   - Monitor worktree cleanup

5. ✅ **Integrate with Frontend:**
   - Update client to use `/api/v2/dev`
   - Implement SSE event handling
   - Add approval UI for suggest mode

---

## Support

- **Documentation:** [backend/atom_platform/](backend/atom_platform/)
- **Issues:** GitHub Issues
- **Examples:** See documentation files for code samples

---

## Summary

You've successfully set up Atom's enhanced multi-agent architecture! 🎉

**What You Got:**
- ✅ Intelligent context retrieval with vector search
- ✅ Phase-based execution (retrieve → plan → edit → verify → checkpoint)
- ✅ Real-time event streaming via SSE
- ✅ Optional git worktree isolation
- ✅ Unified tool registry
- ✅ Approval gates for sensitive changes

**API Endpoints Available:**
- `POST /api/v2/dev/sessions` - Create session
- `GET /api/v2/dev/sessions/{id}/stream` - Stream events
- `POST /api/v2/dev/sessions/{id}/retrieve` - Get context
- `POST /api/v2/dev/sessions/{id}/plan` - Generate plan
- `POST /api/v2/dev/sessions/{id}/execute` - Execute task

**Start Building!** 🚀

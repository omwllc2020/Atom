# Atom Development Platform

Atom is a modern multi-agent coding platform with intelligent context retrieval, phase-based execution, and real-time streaming capabilities.

## Features

### 🧠 Intelligent Context Retrieval
- Vector-based semantic search using ChromaDB
- Automatic code summarization with LLMs
- Repository-wide file indexing
- Bug fix and task history memory

### 🔄 Phase-Based Execution
Clear execution flow: **Retrieve → Plan → Edit → Verify → Debug → Checkpoint**

### 📡 Real-Time Streaming
- Server-Sent Events (SSE) for live updates
- Phase transitions, tool executions, status updates
- 30-second keepalive for connection stability

### 🔒 Sandboxed Execution
- Git worktree isolation per session
- Safe concurrent operations
- Independent rollback and merge strategies

### 🛠️ Unified Tool System
- Consistent interface across all agents
- Categories: filesystem, terminal, git, search, analysis
- Usage tracking and error reporting

### ✅ Approval Gates
- Manual approval mode for sensitive changes
- Step-by-step review workflow
- Automatic execution for trusted operations

---

## Architecture

```
┌─────────────────────────────────────────────┐
│         Enhanced API (/api/v2/dev)          │
│         Legacy API (/api/dev)               │
└──────────────────┬──────────────────────────┘
                   │
          ┌────────┴────────┐
          ▼                 ▼
  ┌──────────────┐  ┌──────────────┐
  │   Legacy     │  │  Enhanced    │
  │ Orchestrator │  │ Orchestrator │
  └──────────────┘  └───────┬──────┘
                            │
                ┌───────────┼───────────┐
                ▼           ▼           ▼
          EventStream  Worktrees  ToolRegistry
                            │
                      ┌─────┴─────┐
                      ▼           ▼
           RepoIntelligence   Agents
```

See [ARCHITECTURE.md](./ARCHITECTURE.md) for detailed system design.

---

## Quick Start

### Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Initialize repo intelligence
python backend/initialize_intelligence.py
```

### Basic Usage

```python
from fastapi import FastAPI
from pathlib import Path
from atom_platform.enhanced_api import create_enhanced_dev_router

app = FastAPI()

# Add enhanced API
router = create_enhanced_dev_router(
    workspace_root=Path("/workspaces/Atom"),
    use_worktrees=True
)
app.include_router(router)
```

### API Examples

**Create a session:**
```bash
curl -X POST http://localhost:8000/api/v2/dev/sessions \
  -H "Content-Type: application/json" \
  -d '{"title": "Fix authentication", "use_sandbox": true}'
```

**Stream live events:**
```javascript
const eventSource = new EventSource('/api/v2/dev/sessions/{id}/stream');
eventSource.addEventListener('phase', (e) => {
  console.log('Phase:', JSON.parse(e.data));
});
```

**Execute a task:**
```bash
# Retrieve context
curl -X POST "http://localhost:8000/api/v2/dev/sessions/{id}/retrieve?task=Fix+auth"

# Generate plan
curl -X POST http://localhost:8000/api/v2/dev/sessions/{id}/plan \
  -H "Content-Type: application/json" \
  -d '{"task": "Fix auth", "mode": "auto"}'

# Execute
curl -X POST http://localhost:8000/api/v2/dev/sessions/{id}/execute
```

---

## Documentation

- **[Enhanced API Documentation](./ENHANCED_API_README.md)** - Complete API reference with examples
- **[Architecture Overview](./ARCHITECTURE.md)** - System design and component details
- **[Migration Guide](./MIGRATION_GUIDE.md)** - Migrate from legacy to enhanced API
- **[Repo Intelligence](../memory/REPO_INTELLIGENCE_README.md)** - Vector search and context retrieval

---

## Core Components

### Agents
- **PlannerAgent**: Break down tasks into execution steps
- **CoderAgent**: Read/write files with retrieval awareness
- **VerifierAgent**: Validate changes and run tests
- **DebuggerAgent**: Analyze errors and generate fixes
- **ExecutorAgent**: Execute terminal commands

### Services
- **EnhancedAtomOrchestrator**: Phase-based task coordination
- **EventStream**: SSE publishing for real-time updates
- **WorktreeManager**: Git worktree isolation
- **ToolRegistry**: Unified tool interface

### Memory & Intelligence
- **RepoIntelligence**: Repository knowledge system
- **VectorStore**: ChromaDB for embeddings
- **CodeSummarizer**: LLM-based code summarization
- **FileIndexer**: Repository scanning and parsing
- **ContextRetriever**: Semantic search and retrieval

---

## API Endpoints

### Enhanced API (`/api/v2/dev`)

**Session Management:**
- `POST /sessions` - Create session
- `GET /sessions/{id}` - Get session details
- `GET /sessions/{id}/stream` - Stream events (SSE)
- `DELETE /sessions/{id}` - Cleanup session

**Task Execution:**
- `POST /sessions/{id}/retrieve` - Retrieve context (Phase 1)
- `POST /sessions/{id}/plan` - Generate plan (Phase 2)
- `POST /sessions/{id}/execute` - Execute plan (Phase 3-6)
- `POST /sessions/{id}/steps/{idx}/approve` - Approve step

**Intelligence:**
- `POST /intelligence/initialize` - Initialize repo intelligence
- `GET /intelligence/search` - Semantic code search
- `GET /intelligence/stats` - System statistics

**Tools & Worktrees:**
- `GET /tools` - List available tools
- `GET /tools/stats` - Tool usage stats
- `GET /worktrees` - List active worktrees
- `POST /worktrees/cleanup` - Cleanup stale worktrees

### Legacy API (`/api/dev`)

Legacy endpoints remain available for backward compatibility:
- `POST /tasks/submit`
- `POST /tasks/{session_id}/plan`
- `POST /tasks/{session_id}/execute`
- `GET /tasks/{session_id}/progress`

---

## Configuration

### Environment Variables

```bash
# Intelligence
ATOM_INTELLIGENCE_PATH=.atom_intelligence
ATOM_INTELLIGENCE_MODEL=all-MiniLM-L6-v2

# Worktrees
ATOM_WORKTREES_PATH=.atom_worktrees
ATOM_WORKTREES_MAX_AGE=3600

# Streaming
ATOM_STREAM_KEEPALIVE=30
ATOM_STREAM_TIMEOUT=300

# LLM
OPENAI_API_KEY=sk-...
```

---

## Development

### Running Tests

```bash
# Unit tests
pytest tests/

# Integration tests
pytest tests/integration/

# With coverage
pytest --cov=atom_platform tests/
```

### Running Server

```bash
# Development
uvicorn backend.server:app --reload --port 8000

# Production
uvicorn backend.server:app --host 0.0.0.0 --port 8000 --workers 4
```

---

## Migration from Legacy

Both APIs run simultaneously. Choose based on needs:

| Feature | Legacy | Enhanced |
|---------|--------|----------|
| Base Path | `/api/dev` | `/api/v2/dev` |
| Streaming | ❌ | ✅ SSE |
| Worktrees | ❌ | ✅ Optional |
| Phases | Step-based | Phase-based |
| Approval | ❌ | ✅ Suggest mode |

See [MIGRATION_GUIDE.md](./MIGRATION_GUIDE.md) for detailed migration instructions.

---

## Performance

| Operation | Latency | Notes |
|-----------|---------|-------|
| Context Retrieval | 100-500ms | Depends on repo size |
| Plan Generation | 1-3s | LLM call |
| File Operations | 10-200ms | Cached after first read |
| Worktree Create | 500ms-2s | Git operation |

**Scalability:**
- Recommended: 10-20 concurrent sessions
- With worktrees: 10-20 sessions (disk limited)
- Without worktrees: 50-100 sessions

---

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

---

## License

MIT License - see LICENSE file for details

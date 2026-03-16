# Atom Enhanced Architecture

## Overview

Atom's enhanced architecture provides a modern multi-agent coding platform with intelligent context retrieval, phase-based execution, and real-time streaming. This document describes the system design, components, and execution flow.

## Design Principles

1. **Retrieval-First**: Always gather relevant context before planning
2. **Phase-Based Execution**: Clear phases (retrieve → plan → edit → verify → checkpoint)
3. **Sandboxed Operations**: Git worktrees for safe concurrent sessions
4. **Event-Driven**: Real-time SSE streaming for live updates
5. **Tool Abstraction**: Unified tool interface across all agents
6. **Memory-Augmented**: Vector search for intelligent context

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                          Client Layer                             │
│  (JavaScript, Python, CLI - connects via HTTP/SSE)               │
└───────────────────────────────┬──────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│                        API Layer (FastAPI)                        │
│  ┌────────────────────┐           ┌────────────────────┐        │
│  │   Legacy API       │           │   Enhanced API     │        │
│  │  /api/dev/*        │           │  /api/v2/dev/*     │        │
│  │                    │           │  + SSE Streaming   │        │
│  └────────────────────┘           └────────────────────┘        │
└───────────────────────────────────────────────────────────────────┘
                                │
                ┌───────────────┴───────────────┐
                ▼                               ▼
┌──────────────────────────┐     ┌──────────────────────────┐
│ AtomDevelopmentOrchestrator│   │ EnhancedAtomOrchestrator │
│  (Legacy - step-based)   │     │  (New - phase-based)     │
│                          │     │  ┌────────────────────┐  │
│  - Basic task execution  │     │  │  EventStream       │  │
│  - No streaming          │     │  │  - SSE pub/sub     │  │
│  - No worktrees          │     │  └────────────────────┘  │
│                          │     │  ┌────────────────────┐  │
│                          │     │  │  WorktreeManager   │  │
│                          │     │  │  - Git isolation   │  │
│                          │     │  └────────────────────┘  │
│                          │     │  ┌────────────────────┐  │
│                          │     │  │  ToolRegistry      │  │
│                          │     │  │  - Unified tools   │  │
│                          │     │  └────────────────────┘  │
└────────────┬─────────────┘     └───────────┬──────────────┘
             │                               │
             └───────────────┬───────────────┘
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                      Intelligence Layer                           │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                   RepoIntelligence                          │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │ │
│  │  │ FileIndexer  │  │ VectorStore  │  │  Retriever   │    │ │
│  │  │ - Scan repo  │  │ - ChromaDB   │  │ - Context    │    │ │
│  │  │ - Parse code │  │ - Embeddings │  │ - Search     │    │ │
│  │  └──────────────┘  └──────────────┘  └──────────────┘    │ │
│  │  ┌──────────────┐                                         │ │
│  │  │ Summarizer   │  LongTermMemory  ProjectMemory          │ │
│  │  │ - LLM-based  │  - Bug fixes     - Structure            │ │
│  │  └──────────────┘  - Task results  - Conventions          │ │
│  └─────────────────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│                         Agent Layer                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │PlannerAgent  │  │  CoderAgent  │  │VerifierAgent │          │
│  │- Task plans  │  │- File ops    │  │- Validation  │          │
│  │- Context-    │  │- Retrieval-  │  │- Testing     │          │
│  │  aware       │  │  aware       │  │              │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
│  ┌──────────────┐  ┌──────────────┐                            │
│  │ExecutorAgent │  │DebuggerAgent │                            │
│  │- Terminal    │  │- Error fix   │                            │
│  │- Commands    │  │- Retry logic │                            │
│  └──────────────┘  └──────────────┘                            │
└───────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│                         Tool Layer                                │
│  Filesystem   Terminal   Git   Search   Research   Analysis      │
│  - read_file  - run_cmd  - commit - grep - web_search - lint     │
│  - write_file - exec     - diff   - find - docs_search - test    │
│  - delete     - watch    - log    - ast  - code_search - prof    │
└───────────────────────────────────────────────────────────────────┘
```

---

## Core Components

### 1. EnhancedAtomOrchestrator

**Purpose:** Central coordinator for phase-based task execution.

**Responsibilities:**
- Session lifecycle management
- Phase orchestration (retrieve → plan → edit → verify → checkpoint)
- Agent coordination
- Event publishing
- Worktree management
- Context injection

**Key Methods:**
```python
class EnhancedAtomOrchestrator:
    async def create_session(title, user_id, use_sandbox) -> Session
    async def retrieve_context(session_id, prompt, max_files) -> Dict
    async def generate_plan(session_id, prompt, mode) -> ExecutionPlan
    async def execute_plan(session_id, max_retries) -> str
    async def cleanup_session(session_id)
```

**Execution Flow:**
1. **Retrieve**: Query RepoIntelligence for relevant context
2. **Plan**: Generate step-by-step execution plan with PlannerAgent
3. **Edit**: Execute code changes with CoderAgent
4. **Verify**: Validate changes with VerifierAgent
5. **Debug**: Fix errors with DebuggerAgent (if needed)
6. **Checkpoint**: Record results to memory

**Event Publishing:**
- Phase transitions (`phase` events)
- Tool executions (`tool` events)
- Status updates (`status` events)
- Errors (`error` events)

---

### 2. EventStream

**Purpose:** Real-time event broadcasting using Server-Sent Events (SSE).

**Architecture:**
```python
class EventStream:
    _subscribers: Dict[str, List[asyncio.Queue]]  # session_id -> queues
    
    async def subscribe(session_id: str) -> AsyncGenerator
    async def publish(session_id: str, event: Event)
    async def _keepalive_loop()  # Every 30s
```

**Features:**
- Per-session event channels
- Automatic keepalive (30s interval)
- Queue-based async delivery
- Graceful disconnection handling
- Multi-subscriber support

**Event Types:**
```python
Event = {
    "type": "phase|tool|status|error|keepalive",
    "session_id": str,
    "timestamp": str,
    "data": Dict[str, Any]
}
```

**SSE Format:**
```
event: phase
data: {"phase": "retrieve", "status": "started"}

event: tool
data: {"tool": "read_file", "action": "success"}

event: keepalive
data: {}

```

---

### 3. WorktreeManager

**Purpose:** Git worktree isolation for safe concurrent sessions.

**Architecture:**
```python
class WorktreeManager:
    def create_worktree(session_id: str) -> Path
    def remove_worktree(session_id: str)
    def merge_to_main(session_id: str, strategy: str)
    def cleanup_stale_worktrees(max_age_seconds: int) -> int
```

**Directory Structure:**
```
.atom_worktrees/
├── session-550e8400.../  # Isolated worktree for session 1
│   ├── backend/
│   ├── frontend/
│   └── .git -> ../.git/worktrees/session-550e8400...
├── session-660e9500.../  # Isolated worktree for session 2
└── ...
```

**Benefits:**
- **Isolation**: Each session has its own workspace
- **Concurrency**: Multiple sessions can run in parallel
- **Safety**: Changes don't affect main branch until merged
- **Rollback**: Easy to discard failed changes

**Lifecycle:**
1. `create_worktree()`: Create isolated workspace from main branch
2. Task execution happens in worktree
3. `merge_to_main()`: Merge successful changes back
4. `remove_worktree()`: Clean up after session ends

**Merge Strategies:**
- `merge`: Standard git merge (creates merge commit)
- `rebase`: Rebase changes onto main (linear history)
- `squash`: Squash all changes into one commit

---

### 4. ToolRegistry

**Purpose:** Unified tool interface for all agents.

**Architecture:**
```python
class ToolRegistry:
    categories: Dict[str, List[Tool]]  # Category -> tools
    usage_stats: Dict[str, ToolStats]  # Tool name -> stats
    
    def register(name, category, description, handler)
    async def execute_tool(name, **kwargs) -> ToolResult
    def list_tools(category=None) -> List[ToolInfo]
    def get_usage_stats() -> Dict
```

**Tool Categories:**

| Category | Tools | Description |
|----------|-------|-------------|
| `filesystem` | read_file, write_file, delete_file, list_dir | File operations |
| `terminal` | run_command, execute_script, watch_process | Shell execution |
| `git` | commit, diff, log, status, blame | Git operations |
| `search` | grep, find, ast_search, regex_search | Code search |
| `research` | web_search, docs_search, api_docs | External research |
| `analysis` | lint, test, profile, coverage | Code analysis |

**Tool Registration:**
```python
registry = ToolRegistry()

@registry.register("read_file", "filesystem", "Read file contents")
async def read_file(file_path: str, start_line: int = None) -> str:
    # Implementation
    pass
```

**Tool Execution:**
```python
result = await registry.execute_tool(
    "read_file",
    file_path="src/auth.py",
    start_line=10
)

# ToolResult(
#     success=True,
#     output="def authenticate(...):\n    ...",
#     error=None,
#     execution_time=0.05
# )
```

**Usage Tracking:**
```python
stats = registry.get_usage_stats()
# {
#   "read_file": {"count": 234, "errors": 2, "avg_time": 0.05},
#   "write_file": {"count": 87, "errors": 1, "avg_time": 0.12}
# }
```

---

### 5. RepoIntelligence

**Purpose:** Persistent repository knowledge with vector search.

**Components:**

#### VectorStore (ChromaDB)
- **Storage**: DuckDB + Parquet (`.atom_intelligence/vectors/`)
- **Embeddings**: Sentence-Transformers (all-MiniLM-L6-v2, 384 dims)
- **Index**: HNSW (Hierarchical Navigable Small World)
- **Collections**: `files`, `bug_fixes`, `task_results`

#### FileIndexer
- Scans repository for code files
- Filters by `.gitignore` rules
- Chunks large files (max 500 lines)
- Extracts metadata (language, size, modified time)

#### CodeSummarizer
- LLM-based summarization (GPT-3.5/GPT-4)
- Identifies key functions, classes, dependencies
- Generates natural language descriptions
- Token-aware chunking (tiktoken)

#### ContextRetriever
- Semantic search across files
- Bug fix history lookup
- Past task result retrieval
- Relevance scoring (cosine similarity)

**Data Flow:**
```
1. Initialization:
   FileIndexer → scan repo → extract code
   CodeSummarizer → summarize chunks → metadata
   VectorStore → embed + store → ChromaDB

2. Context Retrieval:
   Query → VectorStore.search() → top-k results
   Expand → full file contents + metadata
   Format → context dict for agents

3. Memory Recording:
   Task complete → extract lessons learned
   Bug fixed → record solution
   VectorStore.add() → persist for future
```

---

## Execution Flow

### Phase-Based Execution

```
┌─────────────────────────────────────────────────────────────┐
│                   Task Execution Flow                        │
└─────────────────────────────────────────────────────────────┘

1. RETRIEVE CONTEXT (RepoIntelligence)
   │
   ├─► Semantic search for relevant files
   ├─► Lookup similar bug fixes
   ├─► Find past task results
   └─► Format context for agents
   │
   ▼

2. GENERATE PLAN (PlannerAgent)
   │
   ├─► Analyze task requirements
   ├─► Break down into steps
   ├─► Inject retrieved context
   └─► Create ExecutionPlan
   │
   ▼

3. EXECUTE STEPS (CoderAgent + Others)
   │
   ├─► For each step in plan:
   │   │
   │   ├─► [EDIT] Apply code changes
   │   │   └─► Use ToolRegistry for operations
   │   │
   │   ├─► [VERIFY] Run validation
   │   │   ├─► Execute tests
   │   │   └─► Check syntax/linting
   │   │
   │   └─► [DEBUG] Fix errors (if any)
   │       ├─► Analyze error messages
   │       ├─► Generate fix
   │       └─► Retry (up to max_retries)
   │
   ▼

4. CHECKPOINT (Memory)
   │
   ├─► Record task results
   ├─► Store bug fix solutions
   ├─► Update vector store
   └─► Commit to git (if worktree)
   │
   ▼

5. CLEANUP
   │
   ├─► Merge worktree (if sandbox)
   ├─► Remove temp files
   └─► Close event stream
```

### Event Timeline Example

```
T+0.0s   [phase:retrieve:started]
T+0.5s   [tool:search_code:success] "Found 5 relevant files"
T+1.2s   [phase:retrieve:completed]

T+1.2s   [phase:plan:started]
T+2.0s   [tool:analyze_task:success] "Generated 3-step plan"
T+2.1s   [phase:plan:completed]

T+2.1s   [phase:edit:started]
T+2.1s   [status:task_0:in_progress] "Reading auth.py"
T+2.2s   [tool:read_file:success]
T+2.5s   [status:task_1:in_progress] "Updating token validation"
T+3.0s   [tool:write_file:success]

T+3.0s   [phase:verify:started]
T+5.5s   [tool:run_tests:success] "All tests passed"
T+5.5s   [phase:verify:completed]

T+5.5s   [phase:checkpoint:started]
T+5.7s   [tool:git_commit:success]
T+5.8s   [phase:checkpoint:completed]

T+5.8s   [status:task:completed] "Task finished successfully"
```

---

## Agent System

### Agent Responsibilities

| Agent | Phase | Responsibilities | Tools Used |
|-------|-------|-----------------|------------|
| **PlannerAgent** | Plan | Break down tasks, create execution steps, schedule | search, analysis |
| **CoderAgent** | Edit | Read/write files, apply changes, refactor | filesystem, git |
| **VerifierAgent** | Verify | Run tests, check syntax, validate changes | terminal, analysis |
| **DebuggerAgent** | Debug | Analyze errors, generate fixes, retry | search, terminal |
| **ExecutorAgent** | All | Execute shell commands, run scripts | terminal |

### Enhanced CoderAgent

The CoderAgent is enhanced with retrieval capabilities:

```python
class EnhancedCoderAgent:
    def __init__(self, repo_intelligence: RepoIntelligence):
        self.repo_intelligence = repo_intelligence
    
    async def read_file(self, path: str):
        # Before: Simple file read
        # After: Also fetch related context
        content = await self._read_file_impl(path)
        context = self.repo_intelligence.get_file_context(path)
        return content, context
    
    async def write_file(self, path: str, content: str):
        # Before: Simple file write
        # After: Also record change patterns
        await self._write_file_impl(path, content)
        await self.repo_intelligence.record_file_change(path, diff)
```

**Retrieval-Aware Operations:**
- `get_relevant_files()`: Find related files before editing
- `analyze_file_structure()`: Understand codebase organization
- `search_code()`: Semantic search for reference implementations

---

## Memory Architecture

### Memory Types

```
┌──────────────────────────────────────────────────────────┐
│                     Memory Hierarchy                      │
└──────────────────────────────────────────────────────────┘

Session Memory (in-memory)
├─► Current task context
├─► Active plan
├─► Event history
└─► Temporary state

Project Memory (file-based)
├─► Codebase structure
├─► Coding conventions
├─► Build configurations
└─► API contracts

Long-Term Memory (vector store)
├─► File embeddings
├─► Bug fix history
├─► Task results
└─► Learned patterns
```

### Vector Storage

**ChromaDB Configuration:**
```python
{
    "collection": "atom_intelligence",
    "embedding_function": "all-MiniLM-L6-v2",
    "distance": "cosine",
    "index": "hnsw",
    "persist_directory": ".atom_intelligence/vectors/"
}
```

**Document Structure:**
```python
{
    "id": "file:backend/auth.py:0-100",
    "content": "def authenticate(token: str):\n    ...",
    "embedding": [0.123, -0.456, ...],  # 384 dims
    "metadata": {
        "type": "file",
        "file_path": "backend/auth.py",
        "language": "python",
        "chunk_index": 0,
        "summary": "Token authentication logic"
    }
}
```

---

## Configuration

### Environment Variables

```bash
# Workspace
ATOM_WORKSPACE_ROOT=/workspaces/Atom

# Intelligence
ATOM_INTELLIGENCE_PATH=.atom_intelligence
ATOM_INTELLIGENCE_MODEL=all-MiniLM-L6-v2
ATOM_INTELLIGENCE_MAX_FILES=1000

# Worktrees
ATOM_WORKTREES_PATH=.atom_worktrees
ATOM_WORKTREES_MAX_AGE=3600
ATOM_WORKTREES_CLEANUP_INTERVAL=300

# Event Streaming
ATOM_STREAM_KEEPALIVE=30
ATOM_STREAM_TIMEOUT=300
ATOM_STREAM_MAX_SUBSCRIBERS=100

# Tool Registry
ATOM_TOOL_TIMEOUT=60
ATOM_TOOL_MAX_RETRIES=3

# LLM
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
```

### Initialization

```python
# server.py
from fastapi import FastAPI
from pathlib import Path
from atom_platform.enhanced_api import create_enhanced_dev_router
from atom_platform.event_stream import init_event_stream
from atom_platform.worktree_manager import init_worktree_manager
from atom_platform.tool_registry import init_tool_registry

app = FastAPI()
workspace_root = Path("/workspaces/Atom")

# Initialize global systems
init_event_stream()
init_worktree_manager(workspace_root)
init_tool_registry()

# Add API router
enhanced_router = create_enhanced_dev_router(
    workspace_root=workspace_root,
    use_worktrees=True
)
app.include_router(enhanced_router)

# Initialize intelligence on startup
@app.on_event("startup")
async def startup():
    from atom_platform.services.enhanced_orchestrator import EnhancedAtomOrchestrator
    orchestrator = EnhancedAtomOrchestrator(workspace_root)
    await orchestrator.initialize_intelligence()
```

---

## Performance Characteristics

### Latency

| Operation | Typical Latency | Notes |
|-----------|----------------|-------|
| Context Retrieval | 100-500ms | Depends on repo size |
| Plan Generation | 1-3s | LLM call |
| File Read | 10-50ms | Cached after first read |
| File Write | 50-200ms | Includes validation |
| Worktree Create | 500ms-2s | Git operation |
| Vector Search | 50-200ms | HNSW index |

### Memory Usage

| Component | Memory | Notes |
|-----------|--------|-------|
| VectorStore | ~50MB per 1000 files | Embeddings in memory |
| EventStream | ~1KB per subscriber | Queue overhead |
| WorktreeManager | ~100MB per worktree | Git objects |
| Session State | ~10KB per session | In-memory |

### Scalability

**Concurrent Sessions:**
- Recommended: 10-20 active sessions
- Max without worktrees: 50-100 sessions
- Max with worktrees: 10-20 sessions (disk limited)

**Repository Size:**
- Small (<100 files): <1s context retrieval
- Medium (100-1000 files): 1-5s context retrieval
- Large (1000-10000 files): 5-30s context retrieval
- Very Large (>10000 files): Consider chunked indexing

---

## Security Considerations

### Sandboxing

**Worktrees provide isolation:**
- Each session has its own workspace
- Changes don't affect other sessions
- Failed sessions can be discarded

**Still need:**
- Resource limits (CPU, memory, disk)
- Command whitelisting (for terminal tools)
- Path validation (prevent directory traversal)

### Authentication

**API Layer:**
```python
from fastapi import Depends
from .auth import verify_token

enhanced_router = create_enhanced_dev_router(
    workspace_root=workspace_root,
    dependencies=[Depends(verify_token)]
)
```

**Session Isolation:**
- Each user gets their own sessions
- No cross-session data leakage
- Audit trail in event logs

---

## Monitoring & Observability

### Metrics

```python
# /api/v2/dev/stats
{
    "total_sessions": 150,
    "active_sessions": 5,
    "total_tasks": 1234,
    "completed_tasks": 1180,
    "failed_tasks": 54,
    "tool_executions": 8765,
    "avg_task_duration": 12.5,
    "worktrees_active": 3,
    "intelligence_files_indexed": 850
}
```

### Logging

```python
import logging

logger = logging.getLogger("atom.orchestrator")
logger.info("Phase started", extra={
    "session_id": session_id,
    "phase": "retrieve",
    "context_items": len(context)
})
```

### Events

All operations generate events for:
- Real-time monitoring
- Post-execution analysis
- Debugging
- Audit trails

---

## Testing Strategy

### Unit Tests

```python
# Test individual components
test_vector_store.py
test_tool_registry.py
test_worktree_manager.py
test_event_stream.py
```

### Integration Tests

```python
# Test component interactions
test_orchestrator_flow.py
test_agent_coordination.py
test_intelligence_retrieval.py
```

### End-to-End Tests

```python
# Test full API workflows
test_api_task_execution.py
test_api_streaming.py
test_api_worktree_isolation.py
```

---

## Future Enhancements

### Planned Features

1. **Multi-LLM Support**: Use different models for different agents
2. **Semantic Caching**: Cache frequently accessed code patterns
3. **Collaborative Sessions**: Multiple users working on same session
4. **Advanced Rollback**: Restore to any previous checkpoint
5. **Performance Profiling**: Built-in profiler for task execution
6. **Custom Tool Plugins**: User-defined tools via plugin system

### Experimental

- **Speculative Execution**: Pre-generate likely next steps
- **Reinforcement Learning**: Learn from successful task patterns
- **Graph-Based Context**: Build knowledge graph of codebase
- **Live Collaboration**: Real-time co-editing with AI

---

## References

- [Enhanced API Documentation](./ENHANCED_API_README.md)
- [Migration Guide](./MIGRATION_GUIDE.md)
- [Repo Intelligence](../memory/REPO_INTELLIGENCE_README.md)
- [Tool Development Guide](../tools/TOOL_GUIDE.md)

# Repo Intelligence System

## Overview

The Repo Intelligence System is a persistent, intelligent code understanding and context retrieval system for Atom. It provides:

- **File Scanning & Indexing**: Automatically scans the repository and builds a comprehensive file index
- **Code Summarization**: Uses LLM to generate meaningful summaries of code files
- **Vector Embeddings**: Creates semantic embeddings for files enabling similarity search
- **Context Retrieval**: Finds relevant files, past bug fixes, and task results for each new task
- **Persistent Storage**: Stores all data locally in ChromaDB for fast retrieval
- **Task Memory**: Records past task results and bug fixes as searchable knowledge

## Architecture

### Components

```
backend/memory/
├── file_indexer.py       # Scans repository and tracks file changes
├── code_summarizer.py    # Generates LLM summaries of code files
├── vector_store.py       # Manages embeddings and vector search with ChromaDB
├── context_retriever.py  # Retrieves relevant context for tasks
└── repo_intelligence.py  # Main orchestrator module
```

### Data Flow

1. **Initialization Phase**:
   - `FileIndexer` scans repository files
   - `CodeSummarizer` generates summaries for each file
   - `VectorStore` creates embeddings and stores in ChromaDB
   - Index saved to `.atom_intelligence/`

2. **Task Execution Phase**:
   - Task description received
   - `ContextRetriever` searches for relevant files
   - Context injected into `PlannerAgent`
   - Task executed with relevant context

3. **Learning Phase**:
   - Task results recorded in `VectorStore`
   - Bug fixes stored as searchable memories
   - Future tasks benefit from past learnings

## Integration with Atom

### Orchestrator Integration

The `AtomDevelopmentOrchestrator` now includes:

```python
# Initialize repo intelligence
self.repo_intelligence = RepoIntelligence(
    repo_root=self.workspace_root,
    api_key=api_key
)

# Initialize the system
await orchestrator.initialize_repo_intelligence(force_rebuild=False)

# Get context for planning
context = self.repo_intelligence.format_context_for_planner(
    task_description=prompt,
    max_files=5
)
```

### Planner Agent Integration

The `PlannerAgent` now accepts context:

```python
plan = self.planner_agent.generate_plan(
    session_id=session_id, 
    prompt=prompt,
    context=context_str  # Injected relevant files and memories
)
```

### Automatic Learning

After task execution:

```python
# Record task result
self.repo_intelligence.record_task_result(
    task_id=session_id,
    description=plan.prompt,
    result=f"Task {task_status}",
    files_modified=files_modified,
    success=(task_status == "completed")
)

# Record bug fixes
self.repo_intelligence.record_bug_fix(
    bug_id=f"{session_id}_{timestamp}",
    description=error_description,
    solution=fix_suggestion,
    files_changed=affected_files
)
```

## API Endpoints

### Initialize Intelligence System

```http
POST /api/dev/intelligence/initialize?force_rebuild=false
```

Scans repository and builds the intelligence system. Returns:

```json
{
  "success": true,
  "scanned_files": 150,
  "summarized_files": 120,
  "indexed_files": 120,
  "duration_seconds": 45.2,
  "errors": []
}
```

### Get Statistics

```http
GET /api/dev/intelligence/stats
```

Returns statistics about the indexed repository:

```json
{
  "initialized": true,
  "file_index": {
    "total_files": 120,
    "total_lines": 15000,
    "total_size_mb": 2.5
  },
  "vector_store": {
    "total_documents": 125
  }
}
```

### Search Code

```http
GET /api/dev/intelligence/search?q=authentication&max_results=10
```

Semantic search across codebase:

```json
{
  "query": "authentication",
  "results": [
    {
      "file_path": "backend/server.py",
      "content": "...",
      "relevance_score": 0.85
    }
  ]
}
```

### Get Context for Task

```http
GET /api/dev/intelligence/context?task=add user login&max_files=5
```

Retrieves relevant context for a task:

```json
{
  "relevant_files": [
    {
      "file_path": "backend/auth.py",
      "content": "...",
      "relevance_score": 0.92
    }
  ],
  "bug_fixes": [...],
  "past_tasks": [...]
}
```

## Storage

### File Index

Stored in `.atom_intelligence/file_index.json`:

```json
{
  "repo_root": "/workspace",
  "scan_time": "2026-03-07T...",
  "total_files": 150,
  "files": {
    "backend/server.py": {
      "size_bytes": 5420,
      "modified_time": "...",
      "line_count": 245,
      "hash": "abc123...",
      "needs_processing": false
    }
  }
}
```

### Vector Store

Stored in `.atom_intelligence/vectors/` using ChromaDB with DuckDB backend:

- **Embeddings**: 384-dimensional vectors (all-MiniLM-L6-v2 model)
- **Metadata**: File paths, languages, line counts, etc.
- **Search**: Cosine similarity with HNSW index
- **Persistence**: Parquet format for fast loading

## Configuration

### Environment Variables

```bash
# Required for code summarization (optional - falls back to basic summaries)
EMERGENT_LLM_KEY=your_api_key_here
```

### Customization

Edit `backend/memory/file_indexer.py` to customize:

- `ignore_patterns`: Directories/files to skip
- `indexable_extensions`: File types to index

## Performance

### Initialization Time

- Small repo (~100 files): 10-20 seconds
- Medium repo (~500 files): 1-2 minutes
- Large repo (~2000 files): 5-10 minutes

### Query Performance

- Semantic search: ~50-200ms
- Context retrieval: ~100-300ms
- File lookup: <10ms

### Storage Requirements

- Vector embeddings: ~2KB per file
- File index: ~1KB per file
- Total: ~3KB per file indexed

Example for 500 files: ~1.5MB storage

## Usage Examples

### Initialize the System

```python
from memory.repo_intelligence import RepoIntelligence

intelligence = RepoIntelligence(
    repo_root=Path("/workspace"),
    api_key="your_key"
)

# First-time initialization
result = await intelligence.initialize(force_rebuild=False)

# Rebuild from scratch
result = await intelligence.initialize(force_rebuild=True)
```

### Get Context for Task

```python
context = intelligence.get_context_for_task(
    task_description="Add user authentication to API",
    max_files=10
)

# Access results
for file in context['relevant_files']:
    print(f"{file['file_path']}: {file['relevance_score']}")
```

### Search Code

```python
results = intelligence.search_code(
    query="FastAPI authentication middleware",
    max_results=5
)

for result in results:
    print(f"Found in: {result['metadata']['file_path']}")
```

### Record Task Results

```python
intelligence.record_task_result(
    task_id="task_123",
    description="Implemented user login",
    result="Successfully added login endpoint",
    files_modified=["backend/auth.py", "backend/routes.py"],
    success=True
)
```

### Record Bug Fixes

```python
intelligence.record_bug_fix(
    bug_id="bug_456",
    description="Fixed CORS issue in API",
    solution="Added CORS middleware configuration",
    files_changed=["backend/server.py"]
)
```

## Maintenance

### Update Index

After significant code changes:

```bash
# Via API
curl -X POST http://localhost:8000/api/dev/intelligence/initialize

# Or programmatically
await intelligence.initialize(force_rebuild=False)
```

### Clear Intelligence Data

```bash
rm -rf .atom_intelligence/
```

Then reinitialize the system.

### Monitor Performance

Check statistics regularly:

```python
stats = intelligence.get_statistics()
print(f"Indexed files: {stats['file_index']['total_files']}")
print(f"Vector documents: {stats['vector_store']['total_documents']}")
```

## Troubleshooting

### Issue: "Import errors" for chromadb/sentence-transformers

**Solution**: Install dependencies:
```bash
pip install chromadb sentence-transformers langchain tiktoken
```

### Issue: Slow initialization

**Solution**: The first run downloads the embedding model (~80MB). Subsequent runs are faster.

### Issue: High memory usage

**Solution**: The embedding model uses ~200MB RAM. For large repos, process files in batches by modifying `repo_intelligence.py`.

### Issue: Inaccurate search results

**Solution**: 
1. Rebuild the index: `intelligence.initialize(force_rebuild=True)`
2. Check if files are being summarized (requires API key)
3. Adjust relevance thresholds in `context_retriever.py`

## Future Enhancements

- [ ] Incremental updates (only process changed files)
- [ ] Support for multiple embedding models
- [ ] Code relationship graphs (imports, dependencies)
- [ ] Automatic context size optimization
- [ ] Multi-language support beyond English
- [ ] Integration with external knowledge bases
- [ ] Feedback loop for improving relevance
- [ ] Cache frequently accessed contexts

## Dependencies

```
chromadb>=0.4.22          # Vector database
sentence-transformers>=2.2.2  # Embedding model
langchain>=0.1.0          # LLM utilities
tiktoken>=0.5.0           # Token counting
```

## License

Part of the Atom development platform.

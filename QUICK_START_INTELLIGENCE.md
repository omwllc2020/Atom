# Repo Intelligence Quick Start Guide

## Installation

```bash
# 1. Install dependencies
pip install -r backend/requirements.txt

# 2. (Optional) Set API key for better summaries
export EMERGENT_LLM_KEY="your_api_key_here"

# 3. Initialize the system
cd backend
python initialize_intelligence.py
```

## API Usage Examples

### Initialize/Rebuild Intelligence

```bash
# First-time setup or after major code changes
curl -X POST http://localhost:8000/api/dev/intelligence/initialize

# Force complete rebuild
curl -X POST "http://localhost:8000/api/dev/intelligence/initialize?force_rebuild=true"
```

### Get System Statistics

```bash
curl http://localhost:8000/api/dev/intelligence/stats
```

Response:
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

### Search Code Semantically

```bash
curl "http://localhost:8000/api/dev/intelligence/search?q=authentication+middleware&max_results=5"
```

Response:
```json
{
  "query": "authentication middleware",
  "results": [
    {
      "id": "abc123",
      "metadata": {
        "file_path": "backend/server.py",
        "language": "Python",
        "line_count": 245
      },
      "document": "FastAPI authentication...",
      "distance": 0.15,
      "content": "..."
    }
  ]
}
```

### Get Context for Task

```bash
curl "http://localhost:8000/api/dev/intelligence/context?task=add+user+login&max_files=5"
```

Response:
```json
{
  "task_description": "add user login",
  "relevant_files": [
    {
      "file_path": "backend/auth.py",
      "content": "...",
      "relevance_score": 0.92,
      "summary": "Authentication module...",
      "metadata": {...}
    }
  ],
  "bug_fixes": [
    {
      "bug_id": "bug_456",
      "description": "Fixed token expiration...",
      "relevance_score": 0.78
    }
  ],
  "past_tasks": [
    {
      "task_id": "task_123",
      "description": "Implemented OAuth...",
      "success": true,
      "relevance_score": 0.85
    }
  ],
  "total_items": 8
}
```

## Python Usage Examples

### Initialize System

```python
from pathlib import Path
from memory.repo_intelligence import RepoIntelligence

# Create instance
intelligence = RepoIntelligence(
    repo_root=Path("/workspace"),
    api_key="your_key"  # Optional
)

# Initialize (first time or updates)
result = await intelligence.initialize(force_rebuild=False)

print(f"Indexed {result['indexed_files']} files in {result['duration_seconds']:.2f}s")
```

### Search Code

```python
# Semantic search
results = intelligence.search_code(
    query="FastAPI authentication middleware",
    max_results=10
)

for result in results:
    file_path = result['metadata']['file_path']
    score = 1 - result['distance']
    print(f"{file_path}: {score:.2f}")
```

### Get Context for Task

```python
# Get relevant context
context = intelligence.get_context_for_task(
    task_description="Add user authentication to API endpoints",
    max_files=5
)

# Access relevant files
for file_info in context['relevant_files']:
    print(f"File: {file_info['file_path']}")
    print(f"Relevance: {file_info['relevance_score']:.2f}")
    print(f"Summary: {file_info['summary']}")

# Access past bug fixes
for bug in context['bug_fixes']:
    print(f"Bug: {bug['description']}")
    print(f"Solution: {bug['solution']}")

# Access past task results
for task in context['past_tasks']:
    status = "✓" if task['success'] else "✗"
    print(f"{status} {task['description']}")
```

### Format Context for LLM

```python
# Get formatted context string for planner
formatted_context = intelligence.format_context_for_planner(
    task_description="Implement user login",
    max_files=5
)

# Use in planner
plan = planner.generate_plan(
    session_id=session_id,
    prompt="Implement user login",
    context=formatted_context  # Injected context
)
```

### Record Task Results

```python
# After task completion
intelligence.record_task_result(
    task_id="task_123",
    description="Implemented user authentication",
    result="Successfully added login endpoints",
    files_modified=[
        "backend/auth.py",
        "backend/routes.py"
    ],
    success=True,
    metadata={"duration": 120}
)
```

### Record Bug Fixes

```python
# When a bug is fixed
intelligence.record_bug_fix(
    bug_id="bug_456",
    description="CORS error when calling API from frontend",
    solution="Added CORS middleware with correct origins",
    files_changed=["backend/server.py"],
    metadata={"severity": "high"}
)
```

## Integration with Orchestrator

The system automatically integrates with the orchestrator:

```python
# In generate_plan
async def generate_plan(self, session_id: str, prompt: str):
    # Context automatically retrieved
    context_str = self.repo_intelligence.format_context_for_planner(
        task_description=prompt,
        max_files=5
    )
    
    # Passed to planner
    plan = self.planner_agent.generate_plan(
        session_id=session_id,
        prompt=prompt,
        context=context_str  # Relevant files, bug fixes, past tasks
    )
    
    return plan

# After task execution
async def execute_task_plan(self, session_id: str):
    # ... execute tasks ...
    
    # Automatically recorded
    self.repo_intelligence.record_task_result(
        task_id=session_id,
        description=plan.prompt,
        result=f"Task {task_status}",
        files_modified=files_modified,
        success=(task_status == "completed")
    )
```

## Common Patterns

### Check if Initialized

```python
if intelligence.is_initialized():
    print("Ready to use!")
else:
    print("Need to initialize first")
    await intelligence.initialize()
```

### Update After Code Changes

```python
# Update specific files
await intelligence.update_index(
    file_paths=["backend/auth.py", "backend/routes.py"]
)

# Or scan for all changes
await intelligence.update_index()
```

### Get Statistics

```python
stats = intelligence.get_statistics()

print(f"Files indexed: {stats['file_index']['total_files']}")
print(f"Total lines: {stats['file_index']['total_lines']:,}")
print(f"Storage size: {stats['file_index']['total_size_mb']:.2f} MB")
print(f"Vector docs: {stats['vector_store']['total_documents']}")
```

### Find Related Files

```python
# Find files similar to a specific file
related = intelligence.context_retriever.retrieve_related_files(
    file_path="backend/auth.py",
    max_results=5
)

for file in related:
    print(f"{file['file_path']}: {file['similarity_score']:.2f}")
```

## Tips & Best Practices

1. **Initialize once**: Run initialization after cloning or major refactoring
2. **Incremental updates**: The system auto-detects changes, no need to rebuild
3. **Use context intelligently**: More files ≠ better, aim for 3-5 most relevant
4. **Record everything**: The more task results and bug fixes recorded, the smarter it gets
5. **Monitor storage**: Check `.atom_intelligence/` size periodically
6. **API key optional**: Works without LLM, but summaries are more basic

## Troubleshooting

### Slow queries?
- Check vector store size: `stats['vector_store']['total_documents']`
- Consider pruning old task results

### Out of date results?
- Force rebuild: `await intelligence.initialize(force_rebuild=True)`

### Import errors?
- Install dependencies: `pip install -r backend/requirements.txt`

### Memory issues?
- The embedding model uses ~200MB RAM (first load downloads ~80MB)
- This is normal and only happens once

## What Gets Indexed?

✅ **Indexed**:
- Python (.py)
- JavaScript/TypeScript (.js, .jsx, .ts, .tsx)
- Configuration files (.json, .yaml, .toml)
- Documentation (.md)
- Shell scripts (.sh)

❌ **Skipped**:
- Build artifacts (build/, dist/)
- Dependencies (node_modules/, __pycache__/)
- Binary files
- Very small files (< 10 lines)
- Very large files (> 10000 lines)

## Performance Tips

1. **First run**: Slower due to model download and all files processing
2. **Subsequent runs**: Only processes changed files (10x faster)
3. **Queries**: Cached embeddings make searches very fast (50-200ms)
4. **Storage**: ~3KB per file (500 files ≈ 1.5MB)

---

For complete documentation, see [REPO_INTELLIGENCE_README.md](backend/memory/REPO_INTELLIGENCE_README.md)

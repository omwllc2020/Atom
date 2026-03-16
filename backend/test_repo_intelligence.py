#!/usr/bin/env python3
"""
Test script for the repo intelligence system.
"""
import asyncio
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from memory.repo_intelligence import RepoIntelligence


async def test_repo_intelligence():
    """Test the repo intelligence system."""
    print("=" * 60)
    print("Testing Repo Intelligence System")
    print("=" * 60)
    
    # Initialize
    repo_root = Path(__file__).parent
    print(f"\n1. Initializing RepoIntelligence for: {repo_root}")
    
    intelligence = RepoIntelligence(
        repo_root=repo_root,
        api_key=None  # Will use env var
    )
    
    # Initialize the system (scan and index)
    print("\n2. Scanning and indexing repository...")
    result = await intelligence.initialize(force_rebuild=False)
    
    print(f"\n   Results:")
    print(f"   - Success: {result['success']}")
    print(f"   - Files scanned: {result['scanned_files']}")
    print(f"   - Files summarized: {result['summarized_files']}")
    print(f"   - Files indexed: {result['indexed_files']}")
    print(f"   - Duration: {result['duration_seconds']:.2f}s")
    
    if result['errors']:
        print(f"   - Errors: {len(result['errors'])}")
        for err in result['errors'][:3]:
            print(f"     - {err}")
    
    # Get statistics
    print("\n3. Getting statistics...")
    stats = intelligence.get_statistics()
    
    print(f"\n   File Index:")
    print(f"   - Total files: {stats['file_index'].get('total_files', 0)}")
    print(f"   - Total lines: {stats['file_index'].get('total_lines', 0)}")
    print(f"   - Total size: {stats['file_index'].get('total_size_mb', 0)} MB")
    
    print(f"\n   Vector Store:")
    print(f"   - Total documents: {stats['vector_store'].get('total_documents', 0)}")
    
    # Test context retrieval
    print("\n4. Testing context retrieval...")
    test_task = "Add authentication to the API endpoints"
    
    context = intelligence.get_context_for_task(
        task_description=test_task,
        max_files=3
    )
    
    print(f"\n   Task: {test_task}")
    print(f"   - Relevant files: {len(context['relevant_files'])}")
    for i, file_info in enumerate(context['relevant_files'][:3], 1):
        print(f"     {i}. {file_info['file_path']} (score: {file_info['relevance_score']:.2f})")
    
    print(f"   - Bug fixes: {len(context['bug_fixes'])}")
    print(f"   - Past tasks: {len(context['past_tasks'])}")
    
    # Test code search
    print("\n5. Testing semantic code search...")
    search_query = "FastAPI router endpoints"
    
    results = intelligence.search_code(search_query, max_results=3)
    
    print(f"\n   Query: {search_query}")
    print(f"   - Results: {len(results)}")
    for i, result in enumerate(results[:3], 1):
        metadata = result.get('metadata', {})
        file_path = metadata.get('file_path', 'unknown')
        distance = result.get('distance', 0)
        print(f"     {i}. {file_path} (distance: {distance:.3f})")
    
    # Record a test task result
    print("\n6. Recording test task result...")
    intelligence.record_task_result(
        task_id="test_task_001",
        description="Test task for repo intelligence",
        result="Successfully completed test",
        files_modified=["backend/memory/repo_intelligence.py"],
        success=True,
        metadata={"test": True}
    )
    print("   ✓ Task result recorded")
    
    # Record a test bug fix
    print("\n7. Recording test bug fix...")
    intelligence.record_bug_fix(
        bug_id="test_bug_001",
        description="Fixed import error in repo intelligence",
        solution="Added missing import statement",
        files_changed=["backend/memory/repo_intelligence.py"],
        metadata={"test": True}
    )
    print("   ✓ Bug fix recorded")
    
    # Format context for planner
    print("\n8. Formatting context for planner...")
    formatted = intelligence.format_context_for_planner(
        task_description="Implement user authentication",
        max_files=2
    )
    
    print(f"   - Formatted context length: {len(formatted)} characters")
    print(f"   - Preview:")
    print("   " + "\n   ".join(formatted[:500].split('\n')))
    
    print("\n" + "=" * 60)
    print("✓ All tests completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_repo_intelligence())

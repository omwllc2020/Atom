"""
Test worktree-aware task execution.

This test validates that tasks can be executed in isolated git worktrees.
"""
import asyncio
import sys
from pathlib import Path

# Add both backend and workspace to path (to resolve both atom_platform and backend.tools imports)
backend_path = Path(__file__).parent.parent
workspace_path = backend_path.parent
sys.path.insert(0, str(backend_path))
sys.path.insert(0, str(workspace_path))

from atom_platform.services.orchestrator import AtomDevelopmentOrchestrator
from atom_platform.models import CreateSessionRequest


async def test_worktree_session():
    """Test creating a session with worktree isolation."""
    print("=" * 60)
    print("Testing Worktree-Aware Task Execution")
    print("=" * 60)
    
    # Initialize orchestrator
    workspace_root = Path("/workspaces/Atom")
    orchestrator = AtomDevelopmentOrchestrator(workspace_root)
    
    print("\n1. Creating session WITHOUT worktree...")
    session1 = await orchestrator.create_session(
        title="Test Session Without Worktree",
        use_worktree=False
    )
    print(f"   ✓ Session created: {session1.id}")
    print(f"   - Worktree enabled: {session1.worktree_enabled}")
    print(f"   - Working directory: {orchestrator._get_working_directory(session1)}")
    
    print("\n2. Creating session WITH worktree...")
    session2 = await orchestrator.create_session(
        title="Test Session With Worktree",
        use_worktree=True
    )
    print(f"   ✓ Session created: {session2.id}")
    print(f"   - Worktree enabled: {session2.worktree_enabled}")
    print(f"   - Worktree path: {session2.worktree_path}")
    print(f"   - Worktree branch: {session2.worktree_branch}")
    print(f"   - Worktree status: {session2.worktree_status}")
    print(f"   - Working directory: {orchestrator._get_working_directory(session2)}")
    
    if session2.worktree_enabled and session2.worktree_path:
        worktree_path = Path(session2.worktree_path)
        print(f"\n3. Verifying worktree exists on filesystem...")
        if worktree_path.exists():
            print(f"   ✓ Worktree directory exists: {worktree_path}")
            print(f"   - Is directory: {worktree_path.is_dir()}")
            
            # Check if it's a git worktree
            git_dir = worktree_path / '.git'
            if git_dir.exists():
                print(f"   ✓ Git directory found: {git_dir}")
            else:
                print(f"   ⚠ Git directory not found: {git_dir}")
        else:
            print(f"   ✗ Worktree directory does not exist: {worktree_path}")
        
        print(f"\n4. Getting worktree diff...")
        diff = orchestrator.worktree_manager.get_diff(session2.id)
        if diff is not None:
            print(f"   ✓ Diff retrieved (length: {len(diff)} chars)")
            if diff.strip():
                print(f"   - Has changes: Yes")
            else:
                print(f"   - Has changes: No (clean worktree)")
        else:
            print(f"   ✗ Failed to get diff")
        
        print(f"\n5. Cleaning up worktree...")
        cleanup_result = await orchestrator.cleanup_worktree(session2.id, force=True)
        if cleanup_result.get('success'):
            print(f"   ✓ Worktree cleaned up successfully")
        else:
            print(f"   ✗ Cleanup failed: {cleanup_result.get('error')}")
    else:
        print(f"\n   ⚠ Worktree was not created (may not be a git repo)")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)


async def test_worktree_operations():
    """Test worktree operations: commit, diff, merge, cleanup."""
    print("\n" + "=" * 60)
    print("Testing Worktree Operations")
    print("=" * 60)
    
    workspace_root = Path("/workspaces/Atom")
    orchestrator = AtomDevelopmentOrchestrator(workspace_root)
    
    print("\n1. Creating session with worktree...")
    session = await orchestrator.create_session(
        title="Test Worktree Operations",
        use_worktree=True
    )
    
    if not session.worktree_enabled:
        print("   ✗ Worktree not enabled, skipping operations test")
        return
    
    print(f"   ✓ Session created: {session.id}")
    print(f"   - Worktree path: {session.worktree_path}")
    
    print("\n2. Listing active worktrees...")
    worktrees = orchestrator.worktree_manager.list_worktrees()
    print(f"   ✓ Active worktrees: {len(worktrees)}")
    for task_id, info in worktrees.items():
        print(f"   - {task_id}: {info['branch']}")
    
    print("\n3. Getting worktree info...")
    info = orchestrator.worktree_manager.get_worktree_info(session.id)
    if info:
        print(f"   ✓ Worktree info:")
        print(f"   - Branch: {info['branch']}")
        print(f"   - Created: {info['created_at']}")
        print(f"   - Path: {info['path']}")
    
    print("\n4. Attempting to commit (should report no changes)...")
    commit_result = await orchestrator.commit_worktree_changes(
        session.id,
        "Test commit"
    )
    print(f"   - Result: {commit_result}")
    
    print("\n5. Cleaning up...")
    cleanup_result = await orchestrator.cleanup_worktree(session.id, force=True)
    if cleanup_result.get('success'):
        print(f"   ✓ Cleanup successful")
    else:
        print(f"   ✗ Cleanup failed: {cleanup_result.get('error')}")
    
    print("\n" + "=" * 60)
    print("Operations test completed!")
    print("=" * 60)


if __name__ == "__main__":
    print("\n🔬 Running Worktree Tests\n")
    
    # Run tests
    asyncio.run(test_worktree_session())
    asyncio.run(test_worktree_operations())
    
    print("\n✅ All tests completed!\n")

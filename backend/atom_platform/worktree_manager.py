"""
Git worktree manager for safe sandbox execution.

Provides isolated execution environments using git worktrees,
allowing multiple concurrent tasks without conflicts.
"""
import subprocess
import tempfile
import shutil
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)


class WorktreeManager:
    """
    Manages git worktrees for isolated task execution.
    
    Each task can run in its own worktree, providing:
    - Isolation from main workspace
    - Safe parallel execution
    - Easy cleanup and rollback
    - Automatic branch management
    """
    
    def __init__(self, repo_root: Path, worktrees_dir: Optional[Path] = None):
        """
        Initialize worktree manager.
        
        Args:
            repo_root: Root of the git repository
            worktrees_dir: Directory to store worktrees (default: repo/.atom_worktrees)
        """
        self.repo_root = Path(repo_root).resolve()
        self.worktrees_dir = worktrees_dir or (self.repo_root / '.atom_worktrees')
        self.worktrees_dir.mkdir(parents=True, exist_ok=True)
        
        # Track active worktrees
        self.active_worktrees: Dict[str, Path] = {}
    
    def create_worktree(
        self, 
        session_id: str, 
        branch_name: Optional[str] = None,
        base_branch: str = 'HEAD'
    ) -> Path:
        """
        Create a new worktree for a session.
        
        Args:
            session_id: Unique session identifier
            branch_name: Name for the new branch (auto-generated if None)
            base_branch: Branch to base the worktree on
            
        Returns:
            Path to the worktree directory
        """
        if session_id in self.active_worktrees:
            logger.warning(f"Worktree already exists for session {session_id}")
            return self.active_worktrees[session_id]
        
        # Generate branch name if not provided
        if not branch_name:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            short_id = str(uuid.uuid4())[:8]
            branch_name = f"atom/task_{timestamp}_{short_id}"
        
        # Create worktree directory
        worktree_path = self.worktrees_dir / session_id
        
        try:
            # Create worktree with new branch
            cmd = [
                'git', 'worktree', 'add',
                '-b', branch_name,
                str(worktree_path),
                base_branch
            ]
            
            result = subprocess.run(
                cmd,
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode != 0:
                raise Exception(f"Failed to create worktree: {result.stderr}")
            
            self.active_worktrees[session_id] = worktree_path
            logger.info(f"Created worktree for {session_id} at {worktree_path}")
            
            return worktree_path
        
        except Exception as e:
            logger.error(f"Failed to create worktree: {e}")
            # Clean up if partially created
            if worktree_path.exists():
                shutil.rmtree(worktree_path, ignore_errors=True)
            raise
    
    def remove_worktree(self, session_id: str, force: bool = False) -> bool:
        """
        Remove a worktree.
        
        Args:
            session_id: Session identifier
            force: Force removal even if dirty
            
        Returns:
            True if successful
        """
        if session_id not in self.active_worktrees:
            logger.warning(f"No worktree found for session {session_id}")
            return False
        
        worktree_path = self.active_worktrees[session_id]
        
        try:
            # Remove worktree
            cmd = ['git', 'worktree', 'remove', str(worktree_path)]
            if force:
                cmd.append('--force')
            
            result = subprocess.run(
                cmd,
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode != 0:
                logger.warning(f"Git worktree remove failed: {result.stderr}")
                # Try manual cleanup
                if worktree_path.exists():
                    shutil.rmtree(worktree_path, ignore_errors=True)
            
            del self.active_worktrees[session_id]
            logger.info(f"Removed worktree for {session_id}")
            
            return True
        
        except Exception as e:
            logger.error(f"Failed to remove worktree: {e}")
            return False
    
    def get_worktree_path(self, session_id: str) -> Optional[Path]:
        """Get the path to a session's worktree."""
        return self.active_worktrees.get(session_id)
    
    def list_worktrees(self) -> Dict[str, Path]:
        """List all active worktrees."""
        return dict(self.active_worktrees)
    
    def cleanup_stale_worktrees(self) -> int:
        """
        Clean up worktrees that are no longer in git's worktree list.
        
        Returns:
            Number of worktrees cleaned up
        """
        try:
            # Get list of worktrees from git
            result = subprocess.run(
                ['git', 'worktree', 'list', '--porcelain'],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=True
            )
            
            # Parse worktree list
            git_worktrees = set()
            for line in result.stdout.split('\n'):
                if line.startswith('worktree '):
                    path = line.replace('worktree ', '').strip()
                    git_worktrees.add(Path(path))
            
            # Find stale entries in our tracking
            cleaned = 0
            for session_id in list(self.active_worktrees.keys()):
                path = self.active_worktrees[session_id]
                if path not in git_worktrees:
                    logger.info(f"Cleaning up stale worktree: {session_id}")
                    del self.active_worktrees[session_id]
                    cleaned += 1
            
            # Clean up orphaned directories
            if self.worktrees_dir.exists():
                for item in self.worktrees_dir.iterdir():
                    if item.is_dir() and item not in self.active_worktrees.values():
                        logger.info(f"Removing orphaned directory: {item}")
                        shutil.rmtree(item, ignore_errors=True)
                        cleaned += 1
            
            return cleaned
        
        except Exception as e:
            logger.error(f"Failed to cleanup worktrees: {e}")
            return 0
    
    def is_git_repo(self) -> bool:
        """Check if the directory is a git repository."""
        git_dir = self.repo_root / '.git'
        return git_dir.exists()
    
    def merge_to_main(
        self, 
        session_id: str, 
        target_branch: str = 'main',
        message: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Merge a worktree's branch back to main.
        
        Args:
            session_id: Session identifier
            target_branch: Branch to merge into
            message: Optional merge message
            
        Returns:
            Dictionary with merge result
        """
        if session_id not in self.active_worktrees:
            return {'success': False, 'error': 'Worktree not found'}
        
        worktree_path = self.active_worktrees[session_id]
        
        try:
            # Get current branch name in worktree
            result = subprocess.run(
                ['git', 'branch', '--show-current'],
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
                check=True
            )
            source_branch = result.stdout.strip()
            
            # Switch to target branch in main repo
            subprocess.run(
                ['git', 'checkout', target_branch],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=True
            )
            
            # Merge the worktree branch
            merge_msg = message or f"Merge changes from Atom task {session_id}"
            subprocess.run(
                ['git', 'merge', source_branch, '-m', merge_msg],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=True
            )
            
            logger.info(f"Merged {source_branch} to {target_branch}")
            
            return {
                'success': True,
                'source_branch': source_branch,
                'target_branch': target_branch,
                'message': merge_msg
            }
        
        except subprocess.CalledProcessError as e:
            logger.error(f"Merge failed: {e.stderr}")
            return {
                'success': False,
                'error': e.stderr
            }
        
        except Exception as e:
            logger.error(f"Merge failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# Global instance
_worktree_manager: Optional[WorktreeManager] = None


def get_worktree_manager(repo_root: Optional[Path] = None) -> Optional[WorktreeManager]:
    """Get or create the global worktree manager."""
    global _worktree_manager
    if _worktree_manager is None and repo_root:
        _worktree_manager = WorktreeManager(repo_root)
    return _worktree_manager


def set_worktree_manager(manager: WorktreeManager):
    """Set the global worktree manager."""
    global _worktree_manager
    _worktree_manager = manager

"""
Task-aware git worktree manager.

Provides isolated execution environments for each task using git worktrees.
This module wraps the core WorktreeManager with task-specific functionality.
"""
import logging
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskWorktreeManager:
    """
    Manages git worktrees for isolated task execution.
    
    Each task execution can run in its own worktree, providing:
    - Complete isolation from the main workspace
    - Safe parallel task execution
    - Automatic cleanup and rollback on failure
    - Clean merge paths on success
    """
    
    def __init__(self, repo_root: Path, worktrees_dir: Optional[Path] = None):
        """
        Initialize task worktree manager.
        
        Args:
            repo_root: Root of the git repository
            worktrees_dir: Directory to store worktrees (default: repo/.atom_worktrees)
        """
        self.repo_root = Path(repo_root).resolve()
        self.worktrees_dir = worktrees_dir or (self.repo_root / '.atom_worktrees')
        self.worktrees_dir.mkdir(parents=True, exist_ok=True)
        
        # Track active worktrees by task/session ID
        self.active_worktrees: Dict[str, Dict[str, Any]] = {}
        
        # Ensure we're in a git repo
        if not self._is_git_repo():
            logger.warning(f"Directory {repo_root} is not a git repository. Worktree features disabled.")
    
    def _is_git_repo(self) -> bool:
        """Check if the directory is a git repository."""
        git_dir = self.repo_root / '.git'
        return git_dir.exists()
    
    def create_worktree(
        self, 
        task_id: str,
        branch_name: Optional[str] = None,
        base_branch: str = 'HEAD'
    ) -> Dict[str, Any]:
        """
        Create a new worktree for a task.
        
        Args:
            task_id: Unique task/session identifier
            branch_name: Name for the new branch (auto-generated if None)
            base_branch: Branch to base the worktree on (default: HEAD)
            
        Returns:
            Dictionary with:
                - success: bool
                - worktree_path: Path to the worktree
                - branch_name: Name of the created branch
                - error: Error message if failed
        """
        if not self._is_git_repo():
            return {
                'success': False,
                'error': 'Not a git repository'
            }
        
        if task_id in self.active_worktrees:
            logger.warning(f"Worktree already exists for task {task_id}")
            return {
                'success': True,
                'worktree_path': str(self.active_worktrees[task_id]['path']),
                'branch_name': self.active_worktrees[task_id]['branch']
            }
        
        # Generate branch name if not provided
        if not branch_name:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            # Use first 8 chars of task_id instead of generating new UUID
            short_id = task_id[:8] if len(task_id) >= 8 else task_id
            branch_name = f"atom/task_{timestamp}_{short_id}"
        
        # Create worktree directory
        worktree_path = self.worktrees_dir / task_id
        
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
                error_msg = f"Failed to create worktree: {result.stderr}"
                logger.error(error_msg)
                return {
                    'success': False,
                    'error': error_msg
                }
            
            # Track the worktree
            self.active_worktrees[task_id] = {
                'path': worktree_path,
                'branch': branch_name,
                'created_at': datetime.now().isoformat(),
                'base_branch': base_branch
            }
            
            logger.info(f"Created worktree for task {task_id} at {worktree_path} (branch: {branch_name})")
            
            return {
                'success': True,
                'worktree_path': str(worktree_path),
                'branch_name': branch_name
            }
        
        except Exception as e:
            error_msg = f"Exception creating worktree: {str(e)}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
    
    def get_worktree_path(self, task_id: str) -> Optional[str]:
        """
        Get the filesystem path for a task's worktree.
        
        Args:
            task_id: Task/session identifier
            
        Returns:
            Path string or None if no worktree exists
        """
        if task_id in self.active_worktrees:
            return str(self.active_worktrees[task_id]['path'])
        return None
    
    def get_worktree_info(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        Get full information about a task's worktree.
        
        Args:
            task_id: Task/session identifier
            
        Returns:
            Dictionary with worktree metadata or None
        """
        return self.active_worktrees.get(task_id)
    
    def commit_changes(
        self, 
        task_id: str,
        message: str,
        author: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Commit all changes in a task's worktree.
        
        Args:
            task_id: Task/session identifier
            message: Commit message
            author: Optional author string (e.g., "Name <email>")
            
        Returns:
            Dictionary with success status and commit hash or error
        """
        if task_id not in self.active_worktrees:
            return {
                'success': False,
                'error': 'Worktree not found'
            }
        
        worktree_path = self.active_worktrees[task_id]['path']
        
        try:
            # Stage all changes
            subprocess.run(
                ['git', 'add', '-A'],
                cwd=str(worktree_path),
                check=True,
                capture_output=True
            )
            
            # Check if there are changes to commit
            status_result = subprocess.run(
                ['git', 'status', '--porcelain'],
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
                check=True
            )
            
            if not status_result.stdout.strip():
                return {
                    'success': True,
                    'no_changes': True,
                    'message': 'No changes to commit'
                }
            
            # Commit changes
            commit_cmd = ['git', 'commit', '-m', message]
            if author:
                commit_cmd.extend(['--author', author])
            
            commit_result = subprocess.run(
                commit_cmd,
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
                check=True
            )
            
            # Get commit hash
            hash_result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
                check=True
            )
            
            commit_hash = hash_result.stdout.strip()
            
            logger.info(f"Committed changes for task {task_id}: {commit_hash}")
            
            return {
                'success': True,
                'commit_hash': commit_hash,
                'message': message
            }
        
        except subprocess.CalledProcessError as e:
            error_msg = f"Failed to commit: {e.stderr if hasattr(e, 'stderr') else str(e)}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
        except Exception as e:
            error_msg = f"Exception during commit: {str(e)}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
    
    def get_diff(self, task_id: str, staged: bool = False) -> Optional[str]:
        """
        Get the diff of changes in a task's worktree.
        
        Args:
            task_id: Task/session identifier
            staged: If True, show staged changes only
            
        Returns:
            Diff string or None if worktree not found
        """
        if task_id not in self.active_worktrees:
            return None
        
        worktree_path = self.active_worktrees[task_id]['path']
        
        try:
            cmd = ['git', 'diff']
            if staged:
                cmd.append('--staged')
            
            result = subprocess.run(
                cmd,
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
                check=True
            )
            
            return result.stdout
        
        except Exception as e:
            logger.error(f"Failed to get diff: {e}")
            return None
    
    def remove_worktree(self, task_id: str, force: bool = False) -> Dict[str, Any]:
        """
        Remove a task's worktree and clean up.
        
        Args:
            task_id: Task/session identifier
            force: Force removal even if there are uncommitted changes
            
        Returns:
            Dictionary with success status
        """
        if task_id not in self.active_worktrees:
            return {
                'success': False,
                'error': 'Worktree not found'
            }
        
        worktree_path = self.active_worktrees[task_id]['path']
        branch_name = self.active_worktrees[task_id]['branch']
        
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
                logger.warning(f"Git worktree remove returned error: {result.stderr}")
                # Continue with cleanup anyway
            
            # Try to delete the branch (may fail if not merged)
            try:
                subprocess.run(
                    ['git', 'branch', '-D', branch_name],
                    cwd=str(self.repo_root),
                    capture_output=True,
                    check=False
                )
            except Exception:
                pass  # Branch deletion is optional
            
            # Remove from tracking
            del self.active_worktrees[task_id]
            
            logger.info(f"Removed worktree for task {task_id}")
            
            return {
                'success': True
            }
        
        except Exception as e:
            error_msg = f"Failed to remove worktree: {str(e)}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
    
    def merge_to_branch(
        self,
        task_id: str,
        target_branch: str = 'main',
        strategy: str = 'merge'
    ) -> Dict[str, Any]:
        """
        Merge or rebase a task's branch into a target branch.
        
        Args:
            task_id: Task/session identifier
            target_branch: Branch to merge into (default: 'main')
            strategy: 'merge' or 'rebase'
            
        Returns:
            Dictionary with success status and any conflicts
        """
        if task_id not in self.active_worktrees:
            return {
                'success': False,
                'error': 'Worktree not found'
            }
        
        source_branch = self.active_worktrees[task_id]['branch']
        
        try:
            # Checkout target branch in main repo
            subprocess.run(
                ['git', 'checkout', target_branch],
                cwd=str(self.repo_root),
                capture_output=True,
                check=True
            )
            
            # Merge or rebase
            if strategy == 'rebase':
                cmd = ['git', 'rebase', source_branch]
            else:
                cmd = ['git', 'merge', '--no-ff', source_branch,
                       '-m', f"Merge task {task_id} from {source_branch}"]
            
            result = subprocess.run(
                cmd,
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode != 0:
                # Check for conflicts
                conflicts_result = subprocess.run(
                    ['git', 'diff', '--name-only', '--diff-filter=U'],
                    cwd=str(self.repo_root),
                    capture_output=True,
                    text=True,
                    check=False
                )
                
                conflicts = conflicts_result.stdout.strip().split('\n') if conflicts_result.stdout.strip() else []
                
                return {
                    'success': False,
                    'error': result.stderr,
                    'conflicts': conflicts,
                    'strategy': strategy
                }
            
            logger.info(f"Successfully merged task {task_id} into {target_branch}")
            
            return {
                'success': True,
                'target_branch': target_branch,
                'strategy': strategy
            }
        
        except Exception as e:
            error_msg = f"Failed to merge: {str(e)}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
    
    def list_worktrees(self) -> Dict[str, Dict[str, Any]]:
        """
        List all active worktrees.
        
        Returns:
            Dictionary mapping task_id to worktree metadata
        """
        return dict(self.active_worktrees)
    
    def cleanup_stale_worktrees(self) -> int:
        """
        Clean up worktrees that no longer exist in git.
        
        Returns:
            Number of stale worktrees cleaned up
        """
        if not self._is_git_repo():
            return 0
        
        try:
            # Get git's worktree list
            result = subprocess.run(
                ['git', 'worktree', 'list', '--porcelain'],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=True
            )
            
            # Parse worktree paths
            git_worktrees = set()
            for line in result.stdout.split('\n'):
                if line.startswith('worktree '):
                    path = line.replace('worktree ', '').strip()
                    git_worktrees.add(Path(path))
            
            # Find stale entries
            cleaned = 0
            for task_id in list(self.active_worktrees.keys()):
                path = self.active_worktrees[task_id]['path']
                if path not in git_worktrees:
                    logger.info(f"Cleaning up stale worktree: {task_id}")
                    del self.active_worktrees[task_id]
                    cleaned += 1
            
            return cleaned
        
        except Exception as e:
            logger.error(f"Failed to cleanup worktrees: {e}")
            return 0

"""
Enhanced CoderAgent for multi-agent architecture.

The CoderAgent is responsible for code modifications in the ATOM system.
It uses a retrieval-first approach and has access to:
- Filesystem operations (read, write, create, delete)
- Code search and analysis
- Repo intelligence for context
"""
from pathlib import Path
from typing import Any, Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class CoderAgent:
    """
    Enhanced coder agent with retrieval-aware code modifications.
    
    Follows the pattern:
    1. Retrieve context (relevant files, past fixes)
    2. Analyze code structure
    3. Make targeted modifications
    4. Return changes with metadata
    """
    
    def __init__(self, workspace_root: Path, repo_intelligence=None):
        """
        Initialize coder agent.
        
        Args:
            workspace_root: Root directory of the workspace
            repo_intelligence: Optional RepoIntelligence instance for context retrieval
        """
        self.workspace_root = Path(workspace_root)
        self.repo_intelligence = repo_intelligence
        self.files_modified = []
        self.files_read = []
    
    def read_file(self, relative_path: str) -> str:
        """
        Read a file from the workspace.
        
        Args:
            relative_path: Path relative to workspace root
            
        Returns:
            File content as string
        """
        try:
            file_path = self.workspace_root / relative_path
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {relative_path}")
            
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            self.files_read.append(relative_path)
            logger.debug(f"CoderAgent read: {relative_path}")
            return content
        
        except Exception as e:
            logger.error(f"Failed to read {relative_path}: {e}")
            raise
    
    def write_file(self, relative_path: str, content: str, create_dirs: bool = True) -> Dict[str, Any]:
        """
        Write content to a file.
        
        Args:
            relative_path: Path relative to workspace root
            content: Content to write
            create_dirs: Whether to create parent directories
            
        Returns:
            Dictionary with operation metadata
        """
        try:
            file_path = self.workspace_root / relative_path
            
            # Create parent directories if needed
            if create_dirs:
                file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Check if file exists (new vs modified)
            is_new = not file_path.exists()
            
            # Write content
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            self.files_modified.append(relative_path)
            logger.info(f"CoderAgent {'created' if is_new else 'modified'}: {relative_path}")
            
            return {
                'file_path': relative_path,
                'action': 'created' if is_new else 'modified',
                'size': len(content),
                'lines': len(content.split('\n'))
            }
        
        except Exception as e:
            logger.error(f"Failed to write {relative_path}: {e}")
            raise
    
    def delete_file(self, relative_path: str) -> Dict[str, Any]:
        """
        Delete a file from the workspace.
        
        Args:
            relative_path: Path relative to workspace root
            
        Returns:
            Dictionary with operation metadata
        """
        try:
            file_path = self.workspace_root / relative_path
            
            if not file_path.exists():
                logger.warning(f"Cannot delete non-existent file: {relative_path}")
                return {'file_path': relative_path, 'action': 'not_found'}
            
            file_path.unlink()
            self.files_modified.append(relative_path)
            logger.info(f"CoderAgent deleted: {relative_path}")
            
            return {
                'file_path': relative_path,
                'action': 'deleted'
            }
        
        except Exception as e:
            logger.error(f"Failed to delete {relative_path}: {e}")
            raise
    
    def list_files(self, directory: str = '.', pattern: str = '*') -> List[str]:
        """
        List files in a directory.
        
        Args:
            directory: Directory relative to workspace root
            pattern: Glob pattern for filtering
            
        Returns:
            List of relative file paths
        """
        try:
            dir_path = self.workspace_root / directory
            
            if not dir_path.exists():
                return []
            
            files = []
            for file_path in dir_path.rglob(pattern):
                if file_path.is_file():
                    rel_path = file_path.relative_to(self.workspace_root)
                    files.append(str(rel_path))
            
            return files
        
        except Exception as e:
            logger.error(f"Failed to list files in {directory}: {e}")
            return []
    
    def search_code(self, query: str, file_pattern: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Search for code using repo intelligence if available.
        
        Args:
            query: Search query
            file_pattern: Optional file pattern filter
            
        Returns:
            List of matching results with metadata
        """
        if self.repo_intelligence and self.repo_intelligence.is_initialized():
            try:
                results = self.repo_intelligence.search_code(query, max_results=10)
                
                # Filter by pattern if provided
                if file_pattern:
                    results = [
                        r for r in results
                        if file_pattern in r.get('metadata', {}).get('file_path', '')
                    ]
                
                return results
            
            except Exception as e:
                logger.error(f"Repo intelligence search failed: {e}")
                # Fall back to simple search
        
        # Simple grep-like search as fallback
        return self._simple_search(query, file_pattern)
    
    def _simple_search(self, query: str, file_pattern: Optional[str] = None) -> List[Dict[str, Any]]:
        """Simple file content search fallback."""
        results = []
        
        pattern = file_pattern or '**/*.py'
        for file_path in self.workspace_root.rglob(pattern):
            if not file_path.is_file():
                continue
            
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                if query.lower() in content.lower():
                    rel_path = file_path.relative_to(self.workspace_root)
                    results.append({
                        'file_path': str(rel_path),
                        'match_type': 'content',
                        'query': query
                    })
            
            except Exception:
                continue
        
        return results
    
    def get_relevant_files(self, task_description: str, max_files: int = 5) -> List[Dict[str, Any]]:
        """
        Get relevant files for a task using repo intelligence.
        
        Args:
            task_description: Description of the task
            max_files: Maximum number of files to return
            
        Returns:
            List of relevant files with content and metadata
        """
        if not self.repo_intelligence or not self.repo_intelligence.is_initialized():
            logger.warning("Repo intelligence not available for context retrieval")
            return []
        
        try:
            context = self.repo_intelligence.get_context_for_task(
                task_description=task_description,
                max_files=max_files
            )
            
            return context.get('relevant_files', [])
        
        except Exception as e:
            logger.error(f"Failed to get relevant files: {e}")
            return []
    
    def analyze_file_structure(self, relative_path: str) -> Dict[str, Any]:
        """
        Analyze the structure of a code file.
        
        Args:
            relative_path: Path to the file
            
        Returns:
            Dictionary with structure information
        """
        try:
            content = self.read_file(relative_path)
            lines = content.split('\n')
            
            analysis = {
                'file_path': relative_path,
                'lines': len(lines),
                'size': len(content),
                'imports': [],
                'classes': [],
                'functions': [],
                'language': self._detect_language(relative_path)
            }
            
            # Basic parsing for Python files
            if relative_path.endswith('.py'):
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith('import ') or stripped.startswith('from '):
                        analysis['imports'].append(stripped)
                    elif stripped.startswith('class '):
                        class_name = stripped.split('(')[0].replace('class ', '').strip(':')
                        analysis['classes'].append(class_name)
                    elif stripped.startswith('def '):
                        func_name = stripped.split('(')[0].replace('def ', '')
                        analysis['functions'].append(func_name)
            
            return analysis
        
        except Exception as e:
            logger.error(f"Failed to analyze {relative_path}: {e}")
            return {'error': str(e)}
    
    def _detect_language(self, file_path: str) -> str:
        """Detect programming language from file extension."""
        ext_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.jsx': 'javascript',
            '.ts': 'typescript',
            '.tsx': 'typescript',
            '.java': 'java',
            '.cpp': 'cpp',
            '.c': 'c',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
        }
        ext = Path(file_path).suffix.lower()
        return ext_map.get(ext, 'unknown')
    
    def get_modification_summary(self) -> Dict[str, Any]:
        """
        Get summary of all modifications made by this agent.
        
        Returns:
            Dictionary with modification statistics
        """
        return {
            'files_read': list(set(self.files_read)),
            'files_modified': list(set(self.files_modified)),
            'total_read': len(set(self.files_read)),
            'total_modified': len(set(self.files_modified))
        }
    
    def reset_tracking(self):
        """Reset file tracking."""
        self.files_modified = []
        self.files_read = []

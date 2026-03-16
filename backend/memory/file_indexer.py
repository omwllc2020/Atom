"""
File indexer for scanning and cataloging repository files.
"""
import logging
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from datetime import datetime
import hashlib

logger = logging.getLogger(__name__)


class FileIndexer:
    """Scans repository and builds file index."""
    
    def __init__(self, repo_root: Path, index_file: Optional[Path] = None):
        self.repo_root = Path(repo_root).resolve()
        self.index_file = index_file or (self.repo_root / '.atom_intelligence' / 'file_index.json')
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Default ignore patterns
        self.ignore_patterns = {
            '__pycache__', 'node_modules', '.git', '.venv', 'venv',
            'build', 'dist', '.egg-info', '.pyc', '.pyo', '.so',
            '.class', '.o', '.a', '.dylib', '.dll', '.exe',
            'package-lock.json', 'yarn.lock', 'poetry.lock'
        }
        
        # File extensions to index
        self.indexable_extensions = {
            '.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.cpp', '.c', '.h',
            '.go', '.rs', '.rb', '.php', '.html', '.css', '.scss', '.sass',
            '.json', '.yaml', '.yml', '.toml', '.xml', '.sql', '.sh', '.bash',
            '.md', '.txt', '.env.example', '.gitignore', '.dockerignore',
            'Dockerfile', 'Makefile', 'README'
        }
    
    def _should_index(self, file_path: Path) -> bool:
        """Determine if a file should be indexed."""
        # Check if path contains ignore patterns
        for pattern in self.ignore_patterns:
            if pattern in str(file_path):
                return False
        
        # Check file extension or name
        if file_path.suffix in self.indexable_extensions:
            return True
        
        # Check if filename matches (for files without extension)
        if file_path.name in self.indexable_extensions:
            return True
        
        return False
    
    def _compute_file_hash(self, file_path: Path) -> str:
        """Compute MD5 hash of file content."""
        try:
            with open(file_path, 'rb') as f:
                return hashlib.md5(f.read()).hexdigest()
        except Exception as e:
            logger.error(f"Failed to hash {file_path}: {e}")
            return ""
    
    def _get_file_metadata(self, file_path: Path) -> Dict[str, Any]:
        """Extract metadata from a file."""
        try:
            stats = file_path.stat()
            
            # Try to read content
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    line_count = len(content.split('\n'))
                    char_count = len(content)
            except Exception:
                content = ""
                line_count = 0
                char_count = 0
            
            return {
                'size_bytes': stats.st_size,
                'modified_time': datetime.fromtimestamp(stats.st_mtime).isoformat(),
                'line_count': line_count,
                'char_count': char_count,
                'extension': file_path.suffix,
                'hash': self._compute_file_hash(file_path)
            }
        except Exception as e:
            logger.error(f"Failed to get metadata for {file_path}: {e}")
            return {}
    
    def scan_repository(
        self, 
        force_rescan: bool = False,
        callback: Optional[callable] = None
    ) -> Dict[str, Any]:
        """
        Scan repository and build file index.
        
        Args:
            force_rescan: If True, rescan all files even if unchanged
            callback: Optional callback function called for each file (for progress)
        
        Returns:
            Dictionary with scan results
        """
        logger.info(f"Starting repository scan: {self.repo_root}")
        
        # Load existing index if available
        existing_index = {}
        if not force_rescan and self.index_file.exists():
            try:
                with open(self.index_file, 'r') as f:
                    existing_index = json.load(f).get('files', {})
                logger.info(f"Loaded existing index with {len(existing_index)} files")
            except Exception as e:
                logger.error(f"Failed to load existing index: {e}")
        
        # Scan files
        files_index = {}
        new_files = []
        modified_files = []
        unchanged_files = []
        skipped_files = 0
        
        for file_path in self.repo_root.rglob('*'):
            if not file_path.is_file():
                continue
            
            if not self._should_index(file_path):
                skipped_files += 1
                continue
            
            rel_path = str(file_path.relative_to(self.repo_root))
            
            # Get file metadata
            metadata = self._get_file_metadata(file_path)
            
            # Check if file is new or modified
            if rel_path in existing_index:
                old_hash = existing_index[rel_path].get('hash', '')
                if old_hash == metadata.get('hash', ''):
                    unchanged_files.append(rel_path)
                    files_index[rel_path] = existing_index[rel_path]
                else:
                    modified_files.append(rel_path)
                    metadata['status'] = 'modified'
                    metadata['needs_processing'] = True
                    files_index[rel_path] = metadata
            else:
                new_files.append(rel_path)
                metadata['status'] = 'new'
                metadata['needs_processing'] = True
                files_index[rel_path] = metadata
            
            # Call callback if provided
            if callback:
                try:
                    callback(rel_path, metadata)
                except Exception as e:
                    logger.error(f"Callback error for {rel_path}: {e}")
        
        # Build index structure
        index = {
            'repo_root': str(self.repo_root),
            'scan_time': datetime.now().isoformat(),
            'total_files': len(files_index),
            'new_files': len(new_files),
            'modified_files': len(modified_files),
            'unchanged_files': len(unchanged_files),
            'skipped_files': skipped_files,
            'files': files_index
        }
        
        # Save index
        try:
            with open(self.index_file, 'w') as f:
                json.dump(index, f, indent=2)
            logger.info(f"Saved file index: {len(files_index)} files")
        except Exception as e:
            logger.error(f"Failed to save index: {e}")
        
        logger.info(
            f"Scan complete: {len(new_files)} new, "
            f"{len(modified_files)} modified, "
            f"{len(unchanged_files)} unchanged, "
            f"{skipped_files} skipped"
        )
        
        return index
    
    def get_files_needing_processing(self) -> List[str]:
        """Get list of files that need to be processed (new or modified)."""
        if not self.index_file.exists():
            return []
        
        try:
            with open(self.index_file, 'r') as f:
                index = json.load(f)
                files = index.get('files', {})
                return [
                    path for path, meta in files.items()
                    if meta.get('needs_processing', False)
                ]
        except Exception as e:
            logger.error(f"Failed to get files needing processing: {e}")
            return []
    
    def mark_file_processed(self, file_path: str):
        """Mark a file as processed."""
        if not self.index_file.exists():
            return
        
        try:
            with open(self.index_file, 'r') as f:
                index = json.load(f)
            
            if file_path in index.get('files', {}):
                index['files'][file_path]['needs_processing'] = False
                index['files'][file_path]['processed_time'] = datetime.now().isoformat()
                
                with open(self.index_file, 'w') as f:
                    json.dump(index, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to mark file processed: {e}")
    
    def get_index_stats(self) -> Dict[str, Any]:
        """Get statistics about the file index."""
        if not self.index_file.exists():
            return {"indexed": False}
        
        try:
            with open(self.index_file, 'r') as f:
                index = json.load(f)
                
                files = index.get('files', {})
                extensions: Dict[str, int] = {}
                total_lines = 0
                total_size = 0
                
                for meta in files.values():
                    ext = meta.get('extension', 'unknown')
                    extensions[ext] = extensions.get(ext, 0) + 1
                    total_lines += meta.get('line_count', 0)
                    total_size += meta.get('size_bytes', 0)
                
                return {
                    'indexed': True,
                    'total_files': len(files),
                    'total_lines': total_lines,
                    'total_size_bytes': total_size,
                    'total_size_mb': round(total_size / (1024 * 1024), 2),
                    'extensions': extensions,
                    'last_scan': index.get('scan_time'),
                    'new_files': index.get('new_files', 0),
                    'modified_files': index.get('modified_files', 0),
                    'unchanged_files': index.get('unchanged_files', 0)
                }
        except Exception as e:
            logger.error(f"Failed to get index stats: {e}")
            return {"indexed": False, "error": str(e)}
    
    def get_file_content(self, file_path: str) -> Optional[str]:
        """Read and return file content."""
        try:
            full_path = self.repo_root / file_path
            with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Failed to read file {file_path}: {e}")
            return None
    
    def get_files_by_extension(self, extension: str) -> List[str]:
        """Get all files with a specific extension."""
        if not self.index_file.exists():
            return []
        
        try:
            with open(self.index_file, 'r') as f:
                index = json.load(f)
                files = index.get('files', {})
                return [
                    path for path, meta in files.items()
                    if meta.get('extension', '') == extension
                ]
        except Exception as e:
            logger.error(f"Failed to get files by extension: {e}")
            return []
    
    def search_files(self, query: str) -> List[str]:
        """Simple text search in file paths."""
        if not self.index_file.exists():
            return []
        
        try:
            with open(self.index_file, 'r') as f:
                index = json.load(f)
                files = index.get('files', {})
                query_lower = query.lower()
                return [
                    path for path in files.keys()
                    if query_lower in path.lower()
                ]
        except Exception as e:
            logger.error(f"Failed to search files: {e}")
            return []

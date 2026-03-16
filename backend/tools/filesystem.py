from pathlib import Path
from typing import List, Dict, Any, Optional
import os


def _resolve_path(path: str, working_dir: Optional[str] = None) -> Path:
    """
    Resolve a path relative to a working directory.
    
    Args:
        path: File or directory path (absolute or relative)
        working_dir: Optional working directory to resolve relative paths against
        
    Returns:
        Resolved Path object
    """
    p = Path(path)
    
    # If absolute, use as-is
    if p.is_absolute():
        return p
    
    # If relative and working_dir provided, resolve against it
    if working_dir:
        base = Path(working_dir).resolve()
        return (base / p).resolve()
    
    # Otherwise resolve against current directory
    return p.resolve()


def read_file(path: str, working_dir: Optional[str] = None) -> str:
    """
    Read file contents.
    
    Args:
        path: File path (absolute or relative)
        working_dir: Optional working directory for resolving relative paths
        
    Returns:
        File contents as string
    """
    resolved = _resolve_path(path, working_dir)
    with open(resolved, 'r', encoding='utf-8') as f:
        return f.read()


def write_file(path: str, content: str, working_dir: Optional[str] = None) -> None:
    """
    Write content to a file.
    
    Args:
        path: File path (absolute or relative)
        content: Content to write
        working_dir: Optional working directory for resolving relative paths
    """
    resolved = _resolve_path(path, working_dir)
    
    # Create parent directories if they don't exist
    resolved.parent.mkdir(parents=True, exist_ok=True)
    
    with open(resolved, 'w', encoding='utf-8') as f:
        f.write(content)


def list_files(directory: str = '.', working_dir: Optional[str] = None) -> List[str]:
    """
    List all files in a directory recursively.
    
    Args:
        directory: Directory path to list
        working_dir: Optional working directory for resolving relative paths
        
    Returns:
        List of file paths
    """
    resolved = _resolve_path(directory, working_dir)
    return [str(p) for p in resolved.rglob('*') if p.is_file()]


def search_code(query: str, directory: str = '.', working_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Search for a query string in all files within a directory.
    
    Args:
        query: String to search for
        directory: Directory to search in
        working_dir: Optional working directory for resolving relative paths
        
    Returns:
        List of matches with file, line number, and content
    """
    resolved = _resolve_path(directory, working_dir)
    results = []
    
    for p in resolved.rglob('*'):
        if p.is_file():
            try:
                with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                    for i, line in enumerate(f, 1):
                        if query in line:
                            results.append({'file': str(p), 'line': i, 'content': line.strip()})
            except Exception:
                continue
    
    return results

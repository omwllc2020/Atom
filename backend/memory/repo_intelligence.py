"""
Main repository intelligence system that coordinates all components.

This module provides the high-level interface for:
- Repository scanning and indexing
- Code summarization
- Embeddings generation and storage
- Context retrieval for tasks
- Bug fixes and task results storage
"""
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

from memory.file_indexer import FileIndexer
from memory.code_summarizer import CodeSummarizer
from memory.vector_store import VectorStore
from memory.context_retriever import ContextRetriever

logger = logging.getLogger(__name__)


class RepoIntelligence:
    """
    Central repository intelligence system.
    
    Provides intelligent context retrieval, code understanding, and memory management
    for the Atom development platform.
    """
    
    def __init__(
        self, 
        repo_root: Path,
        storage_dir: Optional[Path] = None,
        api_key: Optional[str] = None
    ):
        """
        Initialize the repo intelligence system.
        
        Args:
            repo_root: Root directory of the repository
            storage_dir: Directory for storing intelligence data
            api_key: API key for LLM (for summarization)
        """
        self.repo_root = Path(repo_root).resolve()
        self.storage_dir = storage_dir or (self.repo_root / '.atom_intelligence')
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Initializing RepoIntelligence for {self.repo_root}")
        
        # Initialize components
        self.file_indexer = FileIndexer(self.repo_root)
        self.code_summarizer = CodeSummarizer(api_key=api_key)
        self.vector_store = VectorStore(self.storage_dir / 'vectors')
        self.context_retriever = ContextRetriever(self.vector_store, self.file_indexer)
        
        # State tracking
        self._initialized = False
        self._last_scan_time = None
    
    async def initialize(self, force_rebuild: bool = False) -> Dict[str, Any]:
        """
        Initialize the intelligence system by scanning and indexing the repository.
        
        Args:
            force_rebuild: If True, rebuild everything from scratch
        
        Returns:
            Dictionary with initialization results
        """
        logger.info("Starting RepoIntelligence initialization...")
        start_time = datetime.now()
        
        results = {
            'success': False,
            'scanned_files': 0,
            'summarized_files': 0,
            'indexed_files': 0,
            'errors': [],
            'duration_seconds': 0
        }
        
        try:
            # Step 1: Scan repository
            logger.info("Step 1: Scanning repository...")
            scan_result = self.file_indexer.scan_repository(force_rescan=force_rebuild)
            results['scanned_files'] = scan_result.get('total_files', 0)
            self._last_scan_time = datetime.now()
            
            # Step 2: Process new/modified files
            files_to_process = self.file_indexer.get_files_needing_processing()
            logger.info(f"Step 2: Processing {len(files_to_process)} files...")
            
            processed_count = 0
            for file_path in files_to_process:
                try:
                    await self._process_file(file_path)
                    processed_count += 1
                    
                    # Log progress every 10 files
                    if processed_count % 10 == 0:
                        logger.info(f"Processed {processed_count}/{len(files_to_process)} files")
                
                except Exception as e:
                    logger.error(f"Failed to process {file_path}: {e}")
                    results['errors'].append({'file': file_path, 'error': str(e)})
            
            results['summarized_files'] = processed_count
            results['indexed_files'] = processed_count
            
            self._initialized = True
            results['success'] = True
            
        except Exception as e:
            logger.error(f"Initialization failed: {e}")
            results['errors'].append({'stage': 'initialization', 'error': str(e)})
        
        results['duration_seconds'] = (datetime.now() - start_time).total_seconds()
        logger.info(f"Initialization complete in {results['duration_seconds']:.2f}s")
        
        return results
    
    async def _process_file(self, file_path: str):
        """
        Process a single file: summarize and add to vector store.
        
        Args:
            file_path: Relative path to the file
        """
        # Get file content
        content = self.file_indexer.get_file_content(file_path)
        if not content:
            logger.warning(f"Could not read file: {file_path}")
            return
        
        # Check if we should summarize
        if not self.code_summarizer.should_summarize_file(file_path, content):
            logger.debug(f"Skipping summarization for {file_path}")
            self.file_indexer.mark_file_processed(file_path)
            return
        
        # Summarize the file
        summary_result = await self.code_summarizer.summarize_file(
            file_path, 
            content,
            use_llm=True  # Use LLM if available
        )
        
        summary = summary_result.get('summary', '')
        language = summary_result.get('language', 'Unknown')
        
        # Add to vector store
        self.vector_store.add_file(
            file_path=file_path,
            content=content,
            summary=summary,
            metadata={
                'language': language,
                'line_count': summary_result.get('line_count', 0),
                'llm_used': summary_result.get('llm_used', False)
            }
        )
        
        # Mark as processed
        self.file_indexer.mark_file_processed(file_path)
        logger.debug(f"Processed file: {file_path}")
    
    async def update_index(self, file_paths: Optional[List[str]] = None):
        """
        Update the index for specific files or scan for changes.
        
        Args:
            file_paths: Optional list of specific files to update. If None, scans for changes.
        """
        if file_paths:
            # Update specific files
            for file_path in file_paths:
                try:
                    await self._process_file(file_path)
                except Exception as e:
                    logger.error(f"Failed to update {file_path}: {e}")
        else:
            # Scan for changes and update
            scan_result = self.file_indexer.scan_repository(force_rescan=False)
            files_to_process = self.file_indexer.get_files_needing_processing()
            
            for file_path in files_to_process:
                try:
                    await self._process_file(file_path)
                except Exception as e:
                    logger.error(f"Failed to update {file_path}: {e}")
    
    def get_context_for_task(
        self, 
        task_description: str,
        max_files: int = 10
    ) -> Dict[str, Any]:
        """
        Retrieve relevant context for a task.
        
        Args:
            task_description: Description of the task
            max_files: Maximum number of files to retrieve
        
        Returns:
            Dictionary with relevant files and context
        """
        if not self._initialized:
            logger.warning("System not initialized. Limited context available.")
        
        return self.context_retriever.retrieve_for_task(
            task_description=task_description,
            max_files=max_files,
            include_bug_fixes=True,
            include_past_tasks=True
        )
    
    def format_context_for_planner(
        self, 
        task_description: str,
        max_files: int = 5
    ) -> str:
        """
        Get formatted context suitable for injecting into planner prompt.
        
        Args:
            task_description: Description of the task
            max_files: Maximum number of files to include
        
        Returns:
            Formatted context string
        """
        context = self.get_context_for_task(task_description, max_files=max_files)
        return self.context_retriever.format_context_for_llm(context, max_file_content_chars=1500)
    
    def record_bug_fix(
        self,
        bug_id: str,
        description: str,
        solution: str,
        files_changed: List[str],
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Record a bug fix for future reference.
        
        Args:
            bug_id: Unique identifier for the bug
            description: Description of the bug
            solution: How it was fixed
            files_changed: List of files that were modified
            metadata: Additional metadata
        """
        self.vector_store.add_bug_fix(
            bug_id=bug_id,
            description=description,
            solution=solution,
            files_changed=files_changed,
            metadata=metadata
        )
        logger.info(f"Recorded bug fix: {bug_id}")
    
    def record_task_result(
        self,
        task_id: str,
        description: str,
        result: str,
        files_modified: List[str],
        success: bool,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Record a task result for future reference.
        
        Args:
            task_id: Unique identifier for the task
            description: Task description
            result: Outcome description
            files_modified: Files that were created/modified
            success: Whether task succeeded
            metadata: Additional metadata
        """
        self.vector_store.add_task_result(
            task_id=task_id,
            description=description,
            result=result,
            files_modified=files_modified,
            success=success,
            metadata=metadata
        )
        logger.info(f"Recorded task result: {task_id} (success={success})")
    
    def search_code(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Search for code using semantic similarity.
        
        Args:
            query: Search query
            max_results: Maximum number of results
        
        Returns:
            List of matching files with metadata
        """
        results = self.vector_store.search(query, n_results=max_results)
        
        # Enrich with file content
        enriched = []
        for result in results:
            metadata = result.get('metadata', {})
            if metadata.get('type') in ['bug_fix', 'task_result']:
                # Don't include full content for bug fixes and tasks
                enriched.append(result)
            else:
                file_path = metadata.get('file_path')
                if file_path:
                    content = self.file_indexer.get_file_content(file_path)
                    result['content'] = content
                    enriched.append(result)
        
        return enriched
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about the intelligence system."""
        stats = self.context_retriever.get_statistics()
        stats['initialized'] = self._initialized
        stats['last_scan_time'] = self._last_scan_time.isoformat() if self._last_scan_time else None
        return stats
    
    def is_initialized(self) -> bool:
        """Check if the system is initialized."""
        return self._initialized


# Global instance (initialized by orchestrator)
_repo_intelligence_instance: Optional[RepoIntelligence] = None


def get_repo_intelligence() -> Optional[RepoIntelligence]:
    """Get the global repo intelligence instance."""
    return _repo_intelligence_instance


def set_repo_intelligence(instance: RepoIntelligence):
    """Set the global repo intelligence instance."""
    global _repo_intelligence_instance
    _repo_intelligence_instance = instance

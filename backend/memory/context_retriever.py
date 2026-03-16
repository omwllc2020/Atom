"""
Context retrieval system for finding relevant files and memories for tasks.
"""
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class ContextRetriever:
    """Retrieves relevant context for task execution."""
    
    def __init__(self, vector_store, file_indexer):
        """
        Initialize context retriever.
        
        Args:
            vector_store: VectorStore instance for semantic search
            file_indexer: FileIndexer instance for file operations
        """
        self.vector_store = vector_store
        self.file_indexer = file_indexer
    
    def retrieve_for_task(
        self, 
        task_description: str,
        max_files: int = 10,
        include_bug_fixes: bool = True,
        include_past_tasks: bool = True
    ) -> Dict[str, Any]:
        """
        Retrieve relevant context for a task.
        
        Args:
            task_description: Description of the task
            max_files: Maximum number of files to retrieve
            include_bug_fixes: Whether to include past bug fixes
            include_past_tasks: Whether to include past task results
        
        Returns:
            Dictionary with relevant files, bug fixes, and task results
        """
        logger.info(f"Retrieving context for task: {task_description[:100]}")
        
        context = {
            'task_description': task_description,
            'relevant_files': [],
            'bug_fixes': [],
            'past_tasks': [],
            'total_items': 0
        }
        
        # Search for relevant files
        try:
            file_results = self.vector_store.search(
                query=task_description,
                n_results=max_files,
                filter_metadata={'type': {'$ne': 'bug_fix'}} if include_bug_fixes else None
            )
            
            for result in file_results:
                metadata = result.get('metadata', {})
                
                # Skip bug fixes and task results for file section
                if metadata.get('type') in ['bug_fix', 'task_result']:
                    continue
                
                file_path = metadata.get('file_path')
                if file_path:
                    # Get full file content
                    content = self.file_indexer.get_file_content(file_path)
                    
                    context['relevant_files'].append({
                        'file_path': file_path,
                        'content': content,
                        'relevance_score': 1 - result.get('distance', 1.0),
                        'summary': result.get('document', ''),
                        'metadata': metadata
                    })
            
            logger.info(f"Found {len(context['relevant_files'])} relevant files")
        
        except Exception as e:
            logger.error(f"Failed to retrieve files: {e}")
        
        # Search for relevant bug fixes
        if include_bug_fixes:
            try:
                bug_fix_results = self.vector_store.search(
                    query=task_description,
                    n_results=5,
                    filter_metadata={'type': 'bug_fix'}
                )
                
                for result in bug_fix_results:
                    metadata = result.get('metadata', {})
                    context['bug_fixes'].append({
                        'bug_id': metadata.get('bug_id'),
                        'description': result.get('document', ''),
                        'relevance_score': 1 - result.get('distance', 1.0),
                        'files_changed': metadata.get('files_changed', [])
                    })
                
                logger.info(f"Found {len(context['bug_fixes'])} relevant bug fixes")
            
            except Exception as e:
                logger.error(f"Failed to retrieve bug fixes: {e}")
        
        # Search for relevant past tasks
        if include_past_tasks:
            try:
                task_results = self.vector_store.search(
                    query=task_description,
                    n_results=5,
                    filter_metadata={'type': 'task_result'}
                )
                
                for result in task_results:
                    metadata = result.get('metadata', {})
                    context['past_tasks'].append({
                        'task_id': metadata.get('task_id'),
                        'description': result.get('document', ''),
                        'success': metadata.get('success', False),
                        'relevance_score': 1 - result.get('distance', 1.0),
                        'files_modified': metadata.get('files_modified', [])
                    })
                
                logger.info(f"Found {len(context['past_tasks'])} relevant past tasks")
            
            except Exception as e:
                logger.error(f"Failed to retrieve past tasks: {e}")
        
        context['total_items'] = (
            len(context['relevant_files']) + 
            len(context['bug_fixes']) + 
            len(context['past_tasks'])
        )
        
        return context
    
    def retrieve_files_by_keyword(
        self, 
        keyword: str, 
        max_results: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Retrieve files by keyword search.
        
        Args:
            keyword: Keyword to search for
            max_results: Maximum number of results
        
        Returns:
            List of matching files with metadata
        """
        # Use file indexer for simple keyword search
        matching_paths = self.file_indexer.search_files(keyword)
        
        results = []
        for path in matching_paths[:max_results]:
            content = self.file_indexer.get_file_content(path)
            if content:
                results.append({
                    'file_path': path,
                    'content': content,
                    'match_type': 'keyword'
                })
        
        return results
    
    def retrieve_related_files(
        self, 
        file_path: str, 
        max_results: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Find files related to a given file.
        
        Args:
            file_path: Path to the reference file
            max_results: Maximum number of related files
        
        Returns:
            List of related files
        """
        # Get the file from vector store
        file_data = self.vector_store.get_file_by_path(file_path)
        if not file_data:
            logger.warning(f"File not found in vector store: {file_path}")
            return []
        
        # Use the file's document content as query
        query = file_data.get('document', '')
        
        # Search for similar files
        results = self.vector_store.search(
            query=query,
            n_results=max_results + 1  # +1 because the file itself will be in results
        )
        
        related = []
        for result in results:
            metadata = result.get('metadata', {})
            result_path = metadata.get('file_path')
            
            # Skip the original file
            if result_path == file_path:
                continue
            
            # Skip bug fixes and task results
            if metadata.get('type') in ['bug_fix', 'task_result']:
                continue
            
            content = self.file_indexer.get_file_content(result_path)
            if content:
                related.append({
                    'file_path': result_path,
                    'content': content,
                    'similarity_score': 1 - result.get('distance', 1.0),
                    'metadata': metadata
                })
        
        return related[:max_results]
    
    def format_context_for_llm(
        self, 
        context: Dict[str, Any],
        max_file_content_chars: int = 2000
    ) -> str:
        """
        Format retrieved context as a string for LLM consumption.
        
        Args:
            context: Context dictionary from retrieve_for_task
            max_file_content_chars: Max characters per file content
        
        Returns:
            Formatted context string
        """
        formatted = "# Relevant Context\n\n"
        
        # Format relevant files
        if context['relevant_files']:
            formatted += "## Relevant Files\n\n"
            for i, file_info in enumerate(context['relevant_files'], 1):
                file_path = file_info['file_path']
                content = file_info.get('content', '')
                summary = file_info.get('summary', '')
                score = file_info.get('relevance_score', 0)
                
                formatted += f"### {i}. {file_path} (relevance: {score:.2f})\n\n"
                
                if summary:
                    formatted += f"**Summary:** {summary}\n\n"
                
                # Truncate content if needed
                if len(content) > max_file_content_chars:
                    content = content[:max_file_content_chars] + "\n... [truncated]"
                
                formatted += f"```\n{content}\n```\n\n"
        
        # Format bug fixes
        if context['bug_fixes']:
            formatted += "## Related Bug Fixes\n\n"
            for i, bug in enumerate(context['bug_fixes'], 1):
                formatted += f"### Bug Fix {i} (relevance: {bug.get('relevance_score', 0):.2f})\n"
                formatted += f"{bug['description']}\n\n"
        
        # Format past tasks
        if context['past_tasks']:
            formatted += "## Similar Past Tasks\n\n"
            for i, task in enumerate(context['past_tasks'], 1):
                status = "✓ Success" if task.get('success') else "✗ Failed"
                formatted += f"### Task {i} [{status}] (relevance: {task.get('relevance_score', 0):.2f})\n"
                formatted += f"{task['description']}\n\n"
        
        return formatted
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about indexed content."""
        stats = {
            'file_index': self.file_indexer.get_index_stats(),
            'vector_store': self.vector_store.get_stats()
        }
        return stats

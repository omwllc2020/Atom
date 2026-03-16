"""
Vector storage and embeddings management for repo intelligence.
Uses ChromaDB for persistent vector storage with sentence-transformers for embeddings.
"""
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from pathlib import Path
from typing import List, Dict, Any, Optional
import hashlib
import json
import logging

logger = logging.getLogger(__name__)


class VectorStore:
    """Manages embeddings and vector similarity search for code files."""
    
    def __init__(self, storage_dir: Path, collection_name: str = "repo_files"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB with persistent storage
        self.client = chromadb.Client(Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=str(self.storage_dir)
        ))
        
        # Get or create collection
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        
        # Initialize embedding model (using a lightweight but effective model)
        logger.info("Loading embedding model...")
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        logger.info("Embedding model loaded successfully")
    
    def _generate_id(self, file_path: str) -> str:
        """Generate a unique ID for a file path."""
        return hashlib.md5(file_path.encode()).hexdigest()
    
    def _create_embedding(self, text: str) -> List[float]:
        """Create embedding vector for text."""
        return self.embedding_model.encode(text).tolist()
    
    def add_file(
        self, 
        file_path: str, 
        content: str,
        summary: Optional[str] = None, 
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Add or update a file in the vector store.
        
        Args:
            file_path: Relative path to the file
            content: Full content of the file
            summary: Optional summary of the file
            metadata: Additional metadata (language, size, etc.)
        """
        doc_id = self._generate_id(file_path)
        
        # Create text for embedding (combine summary and content snippet)
        embedding_text = f"{file_path}\n\n"
        if summary:
            embedding_text += f"{summary}\n\n"
        # Add first 500 chars of content
        embedding_text += content[:500]
        
        # Generate embedding
        embedding = self._create_embedding(embedding_text)
        
        # Prepare metadata
        meta = metadata or {}
        meta.update({
            "file_path": file_path,
            "has_summary": summary is not None,
            "content_length": len(content)
        })
        
        # Store in ChromaDB
        try:
            self.collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[embedding_text],
                metadatas=[meta]
            )
            logger.debug(f"Added file to vector store: {file_path}")
        except Exception as e:
            logger.error(f"Failed to add file {file_path}: {e}")
    
    def add_bug_fix(
        self,
        bug_id: str,
        description: str,
        solution: str,
        files_changed: List[str],
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Store a bug fix for future reference.
        
        Args:
            bug_id: Unique identifier for the bug
            description: Description of the bug
            solution: How it was fixed
            files_changed: List of files that were modified
            metadata: Additional metadata
        """
        doc_id = f"bugfix_{bug_id}"
        
        # Create searchable text
        text = f"Bug Fix: {description}\n\nSolution: {solution}\n\nFiles: {', '.join(files_changed)}"
        
        # Generate embedding
        embedding = self._create_embedding(text)
        
        # Prepare metadata
        meta = metadata or {}
        meta.update({
            "type": "bug_fix",
            "bug_id": bug_id,
            "files_changed": json.dumps(files_changed)
        })
        
        # Store in ChromaDB
        try:
            self.collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[text],
                metadatas=[meta]
            )
            logger.info(f"Added bug fix to vector store: {bug_id}")
        except Exception as e:
            logger.error(f"Failed to add bug fix {bug_id}: {e}")
    
    def add_task_result(
        self,
        task_id: str,
        description: str,
        result: str,
        files_modified: List[str],
        success: bool,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Store a task result for future reference.
        
        Args:
            task_id: Unique identifier for the task
            description: Task description
            result: Outcome description
            files_modified: Files that were created/modified
            success: Whether task succeeded
            metadata: Additional metadata
        """
        doc_id = f"task_{task_id}"
        
        # Create searchable text
        status = "Success" if success else "Failed"
        text = f"Task ({status}): {description}\n\nResult: {result}\n\nFiles: {', '.join(files_modified)}"
        
        # Generate embedding
        embedding = self._create_embedding(text)
        
        # Prepare metadata
        meta = metadata or {}
        meta.update({
            "type": "task_result",
            "task_id": task_id,
            "success": success,
            "files_modified": json.dumps(files_modified)
        })
        
        # Store in ChromaDB
        try:
            self.collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[text],
                metadatas=[meta]
            )
            logger.info(f"Added task result to vector store: {task_id}")
        except Exception as e:
            logger.error(f"Failed to add task result {task_id}: {e}")
    
    def search(
        self, 
        query: str, 
        n_results: int = 10,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant files/memories using semantic similarity.
        
        Args:
            query: Search query
            n_results: Number of results to return
            filter_metadata: Optional metadata filters
        
        Returns:
            List of results with metadata and relevance scores
        """
        # Generate query embedding
        query_embedding = self._create_embedding(query)
        
        # Search in ChromaDB
        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=filter_metadata
            )
            
            # Format results
            formatted_results = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    formatted_results.append({
                        'id': results['ids'][0][i],
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'document': results['documents'][0][i] if results['documents'] else "",
                        'distance': results['distances'][0][i] if results['distances'] else 0.0
                    })
            
            return formatted_results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    def get_file_by_path(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Get a specific file's data from the vector store."""
        doc_id = self._generate_id(file_path)
        try:
            result = self.collection.get(
                ids=[doc_id],
                include=["metadatas", "documents"]
            )
            if result['ids']:
                return {
                    'id': result['ids'][0],
                    'metadata': result['metadatas'][0] if result['metadatas'] else {},
                    'document': result['documents'][0] if result['documents'] else ""
                }
        except Exception as e:
            logger.error(f"Failed to get file {file_path}: {e}")
        return None
    
    def delete_file(self, file_path: str):
        """Remove a file from the vector store."""
        doc_id = self._generate_id(file_path)
        try:
            self.collection.delete(ids=[doc_id])
            logger.debug(f"Deleted file from vector store: {file_path}")
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the vector store."""
        try:
            count = self.collection.count()
            return {
                "total_documents": count,
                "collection_name": self.collection.name,
                "storage_dir": str(self.storage_dir)
            }
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {"error": str(e)}
    
    def clear(self):
        """Clear all data from the vector store."""
        try:
            # Delete and recreate collection
            self.client.delete_collection(self.collection.name)
            self.collection = self.client.create_collection(
                name=self.collection.name,
                metadata={"hnsw:space": "cosine"}
            )
            logger.info("Vector store cleared")
        except Exception as e:
            logger.error(f"Failed to clear vector store: {e}")

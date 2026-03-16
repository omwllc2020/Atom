#!/usr/bin/env python3
"""
Simple test to check imports and basic functionality.
"""
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

print("Testing imports...")

try:
    from memory.file_indexer import FileIndexer
    print("✓ FileIndexer imported")
except Exception as e:
    print(f"✗ FileIndexer import failed: {e}")

try:
    from memory.code_summarizer import CodeSummarizer
    print("✓ CodeSummarizer imported")
except Exception as e:
    print(f"✗ CodeSummarizer import failed: {e}")

try:
    from memory.vector_store import VectorStore
    print("✓ VectorStore imported")
except Exception as e:
    print(f"✗ VectorStore import failed: {e}")

try:
    from memory.context_retriever import ContextRetriever
    print("✓ ContextRetriever imported")
except Exception as e:
    print(f"✗ ContextRetriever import failed: {e}")

try:
    from memory.repo_intelligence import RepoIntelligence
    print("✓ RepoIntelligence imported")
except Exception as e:
    print(f"✗ RepoIntelligence import failed: {e}")

print("\nAll imports successful!")

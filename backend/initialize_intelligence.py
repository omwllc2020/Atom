#!/usr/bin/env python3
"""
Initialize the Repo Intelligence system for Atom.
Run this script to set up the intelligence system after installation.
"""
import asyncio
import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

async def main():
    print("=" * 70)
    print("Atom Repo Intelligence System - Initialization")
    print("=" * 70)
    
    try:
        from memory.repo_intelligence import RepoIntelligence
        import os
        
        # Get repo root
        repo_root = backend_path
        print(f"\nRepository root: {repo_root}")
        
        # Check for API key
        api_key = os.getenv("EMERGENT_LLM_KEY")
        if api_key:
            print("✓ EMERGENT_LLM_KEY found - will use LLM for summaries")
        else:
            print("⚠ EMERGENT_LLM_KEY not found - will use basic summaries")
        
        # Initialize system
        print("\nInitializing Repo Intelligence...")
        intelligence = RepoIntelligence(
            repo_root=repo_root,
            api_key=api_key
        )
        
        # Check if forcing rebuild
        force = "--force" in sys.argv or "-f" in sys.argv
        if force:
            print("⚠ Force rebuild requested - will reindex all files")
        
        # Run initialization
        print("\nScanning repository (this may take a few minutes)...")
        result = await intelligence.initialize(force_rebuild=force)
        
        # Display results
        print("\n" + "=" * 70)
        if result['success']:
            print("✓ Initialization completed successfully!")
        else:
            print("✗ Initialization completed with errors")
        print("=" * 70)
        
        print(f"\nStatistics:")
        print(f"  Files scanned:       {result['scanned_files']}")
        print(f"  Files summarized:    {result['summarized_files']}")
        print(f"  Files indexed:       {result['indexed_files']}")
        print(f"  Duration:            {result['duration_seconds']:.2f} seconds")
        
        if result['errors']:
            print(f"\n⚠ Errors encountered: {len(result['errors'])}")
            print("\nFirst few errors:")
            for err in result['errors'][:5]:
                print(f"  - {err.get('file', 'unknown')}: {err.get('error', 'unknown error')}")
        
        # Get final stats
        print("\nFinal statistics:")
        stats = intelligence.get_statistics()
        
        file_stats = stats.get('file_index', {})
        print(f"  Total files:         {file_stats.get('total_files', 0)}")
        print(f"  Total lines of code: {file_stats.get('total_lines', 0):,}")
        print(f"  Total size:          {file_stats.get('total_size_mb', 0):.2f} MB")
        
        vector_stats = stats.get('vector_store', {})
        print(f"  Vector documents:    {vector_stats.get('total_documents', 0)}")
        
        print("\n" + "=" * 70)
        print("✓ Repo Intelligence is ready to use!")
        print("=" * 70)
        
        print("\nNext steps:")
        print("  1. Start the Atom server: python server.py")
        print("  2. Use API endpoints: /api/dev/intelligence/*")
        print("  3. The planner will automatically use context from the intelligence system")
        
        print("\nFor more information, see:")
        print("  backend/memory/REPO_INTELLIGENCE_README.md")
        
        return 0
        
    except ImportError as e:
        print("\n✗ Import Error!")
        print(f"   {e}")
        print("\nPlease install required dependencies:")
        print("   pip install -r backend/requirements.txt")
        return 1
    
    except Exception as e:
        print(f"\n✗ Error during initialization:")
        print(f"   {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

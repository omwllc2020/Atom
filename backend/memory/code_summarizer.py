"""
Code summarization module using LLM for intelligent code understanding.
"""
import os
import logging
import httpx
from typing import Optional, Dict, Any
from pathlib import Path
import tiktoken

logger = logging.getLogger(__name__)


class CodeSummarizer:
    """Summarizes code files using LLM API."""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("EMERGENT_LLM_KEY")
        if not self.api_key:
            logger.warning("No EMERGENT_LLM_KEY found. Summaries will be basic.")
            self.enabled = False
        else:
            self.enabled = True
        
        # Initialize tokenizer for context management
        try:
            self.encoding = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self.encoding = None
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        if self.encoding:
            return len(self.encoding.encode(text))
        # Rough estimate: 1 token ~= 4 chars
        return len(text) // 4
    
    def _truncate_content(self, content: str, max_tokens: int = 3000) -> str:
        """Truncate content to fit within token limit."""
        if self._count_tokens(content) <= max_tokens:
            return content
        
        # Take beginning and end
        lines = content.split('\n')
        half_tokens = max_tokens // 2
        
        # Take from beginning
        beginning = []
        token_count = 0
        for line in lines:
            line_tokens = self._count_tokens(line)
            if token_count + line_tokens > half_tokens:
                break
            beginning.append(line)
            token_count += line_tokens
        
        # Take from end
        ending = []
        token_count = 0
        for line in reversed(lines):
            line_tokens = self._count_tokens(line)
            if token_count + line_tokens > half_tokens:
                break
            ending.insert(0, line)
            token_count += line_tokens
        
        truncated = '\n'.join(beginning) + '\n\n... [middle content truncated] ...\n\n' + '\n'.join(ending)
        return truncated
    
    def _get_language(self, file_path: str) -> str:
        """Detect programming language from file extension."""
        ext_map = {
            '.py': 'Python',
            '.js': 'JavaScript',
            '.jsx': 'JavaScript/React',
            '.ts': 'TypeScript',
            '.tsx': 'TypeScript/React',
            '.java': 'Java',
            '.cpp': 'C++',
            '.c': 'C',
            '.go': 'Go',
            '.rs': 'Rust',
            '.rb': 'Ruby',
            '.php': 'PHP',
            '.html': 'HTML',
            '.css': 'CSS',
            '.json': 'JSON',
            '.yaml': 'YAML',
            '.yml': 'YAML',
            '.md': 'Markdown',
            '.sh': 'Shell',
            '.sql': 'SQL',
        }
        ext = Path(file_path).suffix.lower()
        return ext_map.get(ext, 'Unknown')
    
    def _create_basic_summary(self, file_path: str, content: str) -> str:
        """Create a basic summary without LLM."""
        language = self._get_language(file_path)
        lines = content.split('\n')
        line_count = len(lines)
        
        # Extract key information
        classes = []
        functions = []
        imports = []
        
        for line in lines[:100]:  # Check first 100 lines
            stripped = line.strip()
            if stripped.startswith('class '):
                classes.append(stripped.split('(')[0].replace('class ', '').strip(':'))
            elif stripped.startswith('def '):
                func_name = stripped.split('(')[0].replace('def ', '')
                functions.append(func_name)
            elif stripped.startswith(('import ', 'from ')):
                imports.append(stripped)
        
        summary = f"{language} file with {line_count} lines."
        if classes:
            summary += f" Classes: {', '.join(classes[:5])}."
        if functions:
            summary += f" Functions: {', '.join(functions[:5])}."
        
        return summary
    
    async def summarize_file(
        self, 
        file_path: str, 
        content: str,
        use_llm: bool = True
    ) -> Dict[str, Any]:
        """
        Summarize a code file.
        
        Args:
            file_path: Path to the file
            content: File content
            use_llm: Whether to use LLM for summarization
        
        Returns:
            Dictionary with summary and metadata
        """
        language = self._get_language(file_path)
        
        # Always have a basic summary
        basic_summary = self._create_basic_summary(file_path, content)
        
        # If LLM is disabled or not requested, return basic summary
        if not use_llm or not self.enabled:
            return {
                "file_path": file_path,
                "language": language,
                "summary": basic_summary,
                "llm_used": False,
                "line_count": len(content.split('\n'))
            }
        
        # Use LLM for detailed summary
        try:
            truncated_content = self._truncate_content(content)
            
            prompt = f"""Analyze this {language} code file and provide a concise summary.

File: {file_path}

Code:
```
{truncated_content}
```

Provide a 2-3 sentence summary covering:
1. Main purpose/functionality
2. Key classes/functions/components
3. Dependencies or important patterns

Summary:"""
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    "https://api.emergentmethods.ai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [
                            {"role": "user", "content": prompt}
                        ],
                        "max_tokens": 200,
                        "temperature": 0.3
                    }
                )
                
                if response.status_code == 200:
                    result = response.json()
                    llm_summary = result['choices'][0]['message']['content'].strip()
                    
                    return {
                        "file_path": file_path,
                        "language": language,
                        "summary": llm_summary,
                        "basic_summary": basic_summary,
                        "llm_used": True,
                        "line_count": len(content.split('\n'))
                    }
                else:
                    logger.error(f"LLM API error: {response.status_code}")
                    return {
                        "file_path": file_path,
                        "language": language,
                        "summary": basic_summary,
                        "llm_used": False,
                        "line_count": len(content.split('\n')),
                        "error": f"API error: {response.status_code}"
                    }
        
        except Exception as e:
            logger.error(f"Failed to summarize with LLM: {e}")
            return {
                "file_path": file_path,
                "language": language,
                "summary": basic_summary,
                "llm_used": False,
                "line_count": len(content.split('\n')),
                "error": str(e)
            }
    
    def should_summarize_file(self, file_path: str, content: str) -> bool:
        """
        Determine if a file should be summarized.
        
        Skip binary files, generated files, and very small/large files.
        """
        path = Path(file_path)
        
        # Skip non-code files
        code_extensions = {
            '.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.cpp', '.c', 
            '.go', '.rs', '.rb', '.php', '.html', '.css', '.sql', '.sh'
        }
        if path.suffix.lower() not in code_extensions:
            return False
        
        # Skip generated/build files
        skip_patterns = [
            '__pycache__', 'node_modules', '.git', 'build', 'dist',
            '.min.', 'bundle.', 'vendor', '.egg-info'
        ]
        if any(pattern in str(path) for pattern in skip_patterns):
            return False
        
        # Skip very small files (< 10 lines)
        line_count = len(content.split('\n'))
        if line_count < 10:
            return False
        
        # Skip very large files (> 10000 lines) - too expensive
        if line_count > 10000:
            return False
        
        return True

"""
Unified tool registry for multi-agent architecture.

Provides a centralized interface for all tools available to agents:
- Filesystem operations
- Terminal/command execution
- Git operations
- Code search and analysis
- Research and documentation
"""
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable
import logging

logger = logging.getLogger(__name__)


class Tool:
    """Base tool interface."""
    
    def __init__(self, name: str, description: str, function: Callable):
        self.name = name
        self.description = description
        self.function = function
        self.usage_count = 0
    
    async def execute(self, **kwargs) -> Any:
        """Execute the tool with given parameters."""
        self.usage_count += 1
        try:
            result = self.function(**kwargs)
            # Handle both sync and async functions
            if hasattr(result, '__await__'):
                result = await result
            return result
        except Exception as e:
            logger.error(f"Tool {self.name} failed: {e}")
            raise


class ToolRegistry:
    """
    Central registry for all agent tools.
    
    Provides:
    - Tool registration and discovery
    - Usage tracking
    - Permission management
    - Tool categories
    """
    
    def __init__(self):
        self.tools: Dict[str, Tool] = {}
        self.categories: Dict[str, List[str]] = {
            'filesystem': [],
            'terminal': [],
            'git': [],
            'search': [],
            'research': [],
            'analysis': []
        }
    
    def register(
        self, 
        name: str, 
        function: Callable, 
        description: str,
        category: str = 'general'
    ):
        """
        Register a new tool.
        
        Args:
            name: Unique tool name
            function: Tool function (sync or async)
            description: Tool description
            category: Tool category
        """
        if name in self.tools:
            logger.warning(f"Overwriting existing tool: {name}")
        
        tool = Tool(name, description, function)
        self.tools[name] = tool
        
        if category in self.categories:
            self.categories[category].append(name)
        else:
            self.categories[category] = [name]
        
        logger.debug(f"Registered tool: {name} ({category})")
    
    def get_tool(self, name: str) -> Optional[Tool]:
        """Get a tool by name."""
        return self.tools.get(name)
    
    def list_tools(self, category: Optional[str] = None) -> List[Dict[str, str]]:
        """
        List available tools.
        
        Args:
            category: Optional category filter
            
        Returns:
            List of tool information dictionaries
        """
        if category:
            tool_names = self.categories.get(category, [])
        else:
            tool_names = list(self.tools.keys())
        
        return [
            {
                'name': name,
                'description': self.tools[name].description,
                'usage_count': self.tools[name].usage_count
            }
            for name in tool_names
            if name in self.tools
        ]
    
    def get_tool_names(self, category: Optional[str] = None) -> List[str]:
        """Get list of tool names, optionally filtered by category."""
        if category:
            return self.categories.get(category, [])
        return list(self.tools.keys())
    
    async def execute_tool(self, name: str, **kwargs) -> Any:
        """
        Execute a tool by name.
        
        Args:
            name: Tool name
            **kwargs: Tool parameters
            
        Returns:
            Tool execution result
        """
        tool = self.get_tool(name)
        if not tool:
            raise ValueError(f"Tool not found: {name}")
        
        return await tool.execute(**kwargs)
    
    def get_usage_stats(self) -> Dict[str, Any]:
        """Get tool usage statistics."""
        return {
            'total_tools': len(self.tools),
            'categories': {
                cat: len(tools) for cat, tools in self.categories.items()
            },
            'most_used': sorted(
                [
                    {'name': name, 'count': tool.usage_count}
                    for name, tool in self.tools.items()
                ],
                key=lambda x: x['count'],
                reverse=True
            )[:10]
        }


def create_standard_registry(workspace_root: Path, **components) -> ToolRegistry:
    """
    Create a tool registry with standard tools.
    
    Args:
        workspace_root: Workspace root directory
        **components: Optional component instances (filesystem_tool, terminal_tool, etc.)
        
    Returns:
        Configured ToolRegistry
    """
    registry = ToolRegistry()
    
    # Get or create components
    from atom_platform.tools.filesystem_tool import FilesystemTool
    from atom_platform.tools.terminal_tool import TerminalTool
    from atom_platform.tools.browser_tool import BrowserInspector
    from backend.tools import git as git_tools
    from backend.tools.web_search import web_search
    from backend.tools.docs_fetch import fetch_documentation
    from backend.tools.page_summarizer import summarize_page
    from backend.tools.code_example_extractor import extract_code_examples
    
    filesystem = components.get('filesystem_tool') or FilesystemTool(workspace_root)
    terminal = components.get('terminal_tool') or TerminalTool()
    browser_inspector = components.get('browser_inspector') or BrowserInspector(
        Path(workspace_root) / 'dev_workspace' / 'media'
    )
    repo_intelligence = components.get('repo_intelligence')
    
    # Filesystem tools
    registry.register(
        'read_file',
        filesystem.read_text,
        'Read a file from the workspace',
        'filesystem'
    )
    
    registry.register(
        'write_file',
        filesystem.write_text,
        'Write content to a file',
        'filesystem'
    )
    
    registry.register(
        'list_files',
        lambda dir='.': [str(p.relative_to(workspace_root)) 
                        for p in Path(workspace_root / dir).rglob('*') 
                        if p.is_file()],
        'List files in a directory',
        'filesystem'
    )
    
    # Terminal tools
    async def execute_command(command: str, cwd: str = '.', timeout: int = 30):
        from atom_platform.agents.executor_agent import ExecutorAgent
        executor = ExecutorAgent(terminal)
        full_cwd = str(Path(workspace_root) / cwd)
        return await executor.execute_command(command, full_cwd, timeout)
    
    registry.register(
        'run_command',
        execute_command,
        'Execute a shell command',
        'terminal'
    )

    registry.register(
        'inspect_browser',
        lambda url, context_label='manual', wait_ms=1500: browser_inspector.inspect(
            url=url,
            context_label=context_label,
            wait_ms=wait_ms,
        ),
        'Inspect a frontend URL and capture console/network/runtime issues',
        'analysis'
    )
    
    # Git tools
    registry.register(
        'git_status',
        lambda cwd=str(workspace_root): git_tools.git_status(cwd=cwd),
        'Get git status',
        'git'
    )
    
    registry.register(
        'git_diff',
        lambda cwd=str(workspace_root): git_tools.git_diff(cwd=cwd),
        'Get git diff',
        'git'
    )
    
    registry.register(
        'git_commit',
        lambda msg, cwd=str(workspace_root): git_tools.git_commit(msg, cwd=cwd),
        'Create a git commit',
        'git'
    )
    
    registry.register(
        'git_checkpoint',
        lambda cwd=str(workspace_root): git_tools.git_checkpoint(cwd=cwd),
        'Create a git checkpoint (stash)',
        'git'
    )
    
    registry.register(
        'git_rollback',
        lambda cwd=str(workspace_root): git_tools.git_rollback(cwd=cwd),
        'Rollback to last checkpoint',
        'git'
    )
    
    # Search tools
    if repo_intelligence:
        registry.register(
            'semantic_search',
            lambda query, max_results=10: repo_intelligence.search_code(query, max_results),
            'Search code using semantic similarity',
            'search'
        )
        
        registry.register(
            'get_context',
            lambda task, max_files=5: repo_intelligence.get_context_for_task(task, max_files),
            'Get relevant context for a task',
            'search'
        )

    # Research tools
    registry.register(
        'web_search',
        web_search,
        'Search the web for supporting references and troubleshooting resources',
        'research'
    )

    registry.register(
        'fetch_documentation',
        fetch_documentation,
        'Fetch and parse documentation page content',
        'research'
    )

    registry.register(
        'summarize_page',
        summarize_page,
        'Summarize page text into concise bullets',
        'research'
    )

    registry.register(
        'extract_code_examples',
        extract_code_examples,
        'Extract code snippets from markdown or HTML content',
        'research'
    )
    
    logger.info(f"Created tool registry with {len(registry.tools)} tools")
    
    return registry


# Global registry instance
_tool_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> Optional[ToolRegistry]:
    """Get the global tool registry."""
    return _tool_registry


def set_tool_registry(registry: ToolRegistry):
    """Set the global tool registry."""
    global _tool_registry
    _tool_registry = registry

from pathlib import Path
from typing import Dict, List, Any
import json

class ProjectMemory:
    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root).resolve()
        self.index = {}
        self.summary = {}

    def index_repository(self):
        """Index the repository and build a file map and summaries."""
        file_map = []
        frontend_entrypoints = []
        backend_entrypoints = []
        config_files = []
        build_commands = []
        test_commands = []
        dependencies = set()
        file_summaries: Dict[str, str] = {}
        imports: Dict[str, List[str]] = {}
        exports: Dict[str, List[str]] = {}

        # temporary collections for route detection and risk profiling
        key_routes: List[str] = []
        risky_files = []

        for p in self.repo_root.rglob('*'):
            if p.is_file():
                rel_path = str(p.relative_to(self.repo_root))
                file_map.append(rel_path)

                # heuristics for entrypoints and config
                if rel_path.startswith('frontend/') and rel_path.endswith(('index.js', 'main.js', 'app.js', 'index.jsx')):
                    frontend_entrypoints.append(rel_path)
                if rel_path.startswith('backend/') and rel_path.endswith(('server.py', 'main.py', 'app.py')):
                    backend_entrypoints.append(rel_path)
                if rel_path.endswith(('package.json', 'requirements.txt', 'pyproject.toml', 'Dockerfile', 'craco.config.js', 'tailwind.config.js')):
                    config_files.append(rel_path)

                # risk profiling based on file names or extensions
                lower = rel_path.lower()
                if any(tok in lower for tok in ['secret', 'password', '.env', 'credentials', 'key']):
                    risky_files.append(rel_path)

                # gather summaries and imports/exports
                try:
                    with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                        lines = [next(f) for _ in range(5)]
                        file_summaries[rel_path] = ''.join(lines).strip()
                        f.seek(0)
                        imports[rel_path] = []
                        exports[rel_path] = []
                        for line in f:
                            line_stripped = line.strip()
                            if line_stripped.startswith('import ') or line_stripped.startswith('from '):
                                imports[rel_path].append(line_stripped)
                            if line_stripped.startswith('export ') or line_stripped.startswith('def ') or line_stripped.startswith('class '):
                                exports[rel_path].append(line_stripped)
                            # simple route decorator recognition
                            if '@app.' in line_stripped or '@router.' in line_stripped:
                                # attempt to pull path string
                                import re
                                m = re.search(r"@(?:app|router)\.(?:get|post|put|delete|patch)\([\'\"]([^\'\"]+)", line_stripped)
                                if m:
                                    key_routes.append(m.group(1))
                except Exception:
                    pass

                if rel_path.endswith(('package.json',)):
                    try:
                        with open(p, 'r', encoding='utf-8') as f:
                            pkg = json.load(f)
                            if 'scripts' in pkg:
                                for k, v in pkg['scripts'].items():
                                    if 'build' in k:
                                        build_commands.append(v)
                                    if 'test' in k:
                                        test_commands.append(v)
                            if 'dependencies' in pkg:
                                dependencies.update(pkg['dependencies'].keys())
                    except Exception:
                        pass
                if rel_path.endswith(('requirements.txt',)):
                    try:
                        with open(p, 'r', encoding='utf-8') as f:
                            for line in f:
                                dep = line.strip().split('==')[0]
                                if dep:
                                    dependencies.add(dep)
                    except Exception:
                        pass
        self.index = {
            'file_map': file_map,
            'file_summaries': file_summaries,
            'imports': imports,
            'exports': exports,
            'frontend_entrypoints': frontend_entrypoints,
            'backend_entrypoints': backend_entrypoints,
            'config_files': config_files,
            'build_commands': build_commands,
            'test_commands': test_commands,
            'dependencies': sorted(list(dependencies)),
        }
        return self.index

    def get_summary(self) -> Dict[str, Any]:
        if not self.index:
            self.index_repository()
        return self.index

    def search(self, query: str) -> List[Dict[str, Any]]:
        """Perform basic semantic search over the indexed files."""
        if not self.index:
            self.index_repository()
        results = []
        qlower = query.lower()
        for path in self.index.get('file_map', []):
            entry = {'file': path, 'score': 0, 'matches': []}
            if qlower in path.lower():
                entry['score'] += 5
                entry['matches'].append('filename')
            summary = self.index.get('file_summaries', {}).get(path, '').lower()
            if qlower in summary:
                entry['score'] += 3
                entry['matches'].append('summary')
            for imp in self.index.get('imports', {}).get(path, []):
                if qlower in imp.lower():
                    entry['score'] += 2
                    entry['matches'].append('import')
            for exp in self.index.get('exports', {}).get(path, []):
                if qlower in exp.lower():
                    entry['score'] += 2
                    entry['matches'].append('export')
            if entry['score'] > 0:
                results.append(entry)
        results.sort(key=lambda x: x['score'], reverse=True)
        return results

    def architecture_map(self) -> Dict[str, Any]:
        if not self.index:
            self.index_repository()
        return {
            'frontend_entrypoint': self.index.get('frontend_entrypoints', []),
            'backend_entrypoint': self.index.get('backend_entrypoints', []),
            'config_files': self.index.get('config_files', []),
            'dependencies': self.index.get('dependencies', []),
            'build_commands': self.index.get('build_commands', []),
            'test_commands': self.index.get('test_commands', []),
        }

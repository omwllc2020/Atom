import importlib.util
import inspect
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


class PluginManager:
    """Loads and runs ATOM backend plugins from a directory."""

    def __init__(self, plugins_dir: Path, logger):
        self.plugins_dir = Path(plugins_dir)
        self.logger = logger
        self.plugins: List[Any] = []
        self._plugin_files: Dict[str, str] = {}
        self._plugin_errors: List[Dict[str, str]] = []

    def _module_name_for(self, plugin_file: Path) -> str:
        return f"atom_plugin_{plugin_file.stem}"

    def _get_plugin_instance(self, module: Any) -> Any:
        if hasattr(module, "plugin"):
            return getattr(module, "plugin")
        if hasattr(module, "Plugin"):
            return module.Plugin()
        if hasattr(module, "create_plugin"):
            return module.create_plugin()
        return None

    def _plugin_metadata(self, plugin: Any) -> Dict[str, Any]:
        return {
            "name": getattr(plugin, "name", plugin.__class__.__name__),
            "version": getattr(plugin, "version", "0.0.0"),
            "description": getattr(plugin, "description", ""),
        }

    def _import_plugin_module(self, plugin_file: Path) -> Any:
        module_name = self._module_name_for(plugin_file)
        if module_name in sys.modules:
            del sys.modules[module_name]

        spec = importlib.util.spec_from_file_location(module_name, str(plugin_file))
        if not spec or not spec.loader:
            raise RuntimeError(f"Could not create import spec for {plugin_file.name}")

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def load_plugins(self, router: Optional[Any] = None) -> Dict[str, Any]:
        self.plugins = []
        self._plugin_files = {}
        self._plugin_errors = []

        self.plugins_dir.mkdir(exist_ok=True)
        plugin_files = sorted(
            file for file in self.plugins_dir.glob("*.py")
            if not file.name.startswith("_")
        )

        for plugin_file in plugin_files:
            try:
                module = self._import_plugin_module(plugin_file)
                plugin = self._get_plugin_instance(module)
                if plugin is None:
                    raise RuntimeError(
                        "Plugin file must expose `plugin`, `Plugin`, or `create_plugin()`"
                    )

                metadata = self._plugin_metadata(plugin)
                self.plugins.append(plugin)
                self._plugin_files[metadata["name"]] = str(plugin_file)
                self.logger.info(
                    "Loaded plugin '%s' v%s from %s",
                    metadata["name"],
                    metadata["version"],
                    plugin_file.name,
                )

                # Optional route registration hook (for startup load only).
                if router and hasattr(plugin, "register_routes"):
                    plugin.register_routes(router)
            except Exception as exc:
                error = {"file": plugin_file.name, "error": str(exc)}
                self._plugin_errors.append(error)
                self.logger.exception("Failed to load plugin %s: %s", plugin_file.name, exc)

        return {
            "loaded_count": len(self.plugins),
            "plugins": self.list_plugins(),
            "errors": self._plugin_errors,
        }

    def reload_plugins(self, router: Optional[Any] = None) -> Dict[str, Any]:
        return self.load_plugins(router=router)

    def list_plugins(self) -> List[Dict[str, Any]]:
        plugins = []
        for plugin in self.plugins:
            metadata = self._plugin_metadata(plugin)
            metadata["file"] = self._plugin_files.get(metadata["name"])
            plugins.append(metadata)
        return plugins

    async def run_hook(self, hook_name: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(payload)
        for plugin in self.plugins:
            hook = getattr(plugin, hook_name, None)
            if not callable(hook):
                continue

            try:
                hook_result = hook(result)
                if inspect.isawaitable(hook_result):
                    hook_result = await hook_result

                if isinstance(hook_result, dict):
                    result = hook_result
            except Exception as exc:
                plugin_name = getattr(plugin, "name", plugin.__class__.__name__)
                self.logger.exception(
                    "Plugin hook '%s' failed for '%s': %s",
                    hook_name,
                    plugin_name,
                    exc,
                )

        return result


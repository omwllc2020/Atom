# ATOM Plugins

ATOM loads backend plugins from this `/plugins` directory.

## Plugin file requirements

Each plugin is a Python file that exposes one of:
- `plugin` (an instance)
- `Plugin` (a class to instantiate)
- `create_plugin()` (factory function)

## Optional metadata fields

- `name` (string)
- `version` (string)
- `description` (string)

## Optional hooks

- `before_chat(payload: dict) -> dict`
- `after_chat(payload: dict) -> dict`

Hooks receive a mutable payload dictionary and can return a replacement payload.

## Reloading

Plugins are loaded at backend startup and can be reloaded via:
- `POST /api/plugins/reload` (super admin only)

View loaded plugins via:
- `GET /api/plugins`

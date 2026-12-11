# feeluown Role Design

## Overview

Install feeluown (a Qt-based music player) on Ubuntu 24.04 LTS via pipx, with all plugin dependencies and a dbus mainloop patch for PyQt6 compatibility.

## Steps

1. **Install pipx** — `pip install pipx`
2. **Install feeluown with plugins** — `pipx install feeluown[battery,ai,cookies,webengine,qt]`
3. **Inject dbus-python** — `pipx inject feeluown dbus-python`
4. **Patch dbus mainloop for PyQt6** — locate the system PyQt6 dbus file and symlink it into the pipx venv so `from dbus.mainloop.pyqt6 import DBusQtMainLoop` works

## Idempotency

Each step is conditional:
- pipx install → skip if `pipx` command exists
- feeluown install → skip if venv exists at `~/.local/share/pipx/venvs/feeluown`
- dbus-python inject → skip if already injected
- symlink → skip if already present

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `feeluown_version` | `""` (latest) | Pin a specific version; empty = latest |
| `configure_proxy` | `false` | Enable proxy via `proxy_env` (from all.yml) |

## Platform

- Ubuntu 24.04 LTS only (Python 3.12+, Qt6 packages)
- `ansible_system == "Linux"` and `ansible_os_family == "Debian"`

## File Structure

```
roles/feeluown/
├── defaults/main.yml
└── tasks/main.yml
```

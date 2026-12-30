"""CronoMuse: self-hostable Remote MCP server for Cronometer."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

from cronomuse.config import ConfigurationError, Settings, load_settings
from cronomuse.server import create_app, main

try:
    __version__ = _pkg_version("cronomuse")
except PackageNotFoundError:
    __version__ = "0.1.0"

__all__ = [
    "ConfigurationError",
    "Settings",
    "__version__",
    "create_app",
    "load_settings",
    "main",
]

"""API providers. To add one, drop a module in this folder that defines `provider = YourProvider()`
(see `base.py` for what it has to do and `videorouter.py` for a complete example)."""

from __future__ import annotations

import importlib
import os
import pkgutil

from .base import Provider, ProviderError

DEFAULT = os.environ.get("OH_DEFAULT_PROVIDER", "muapi")
PROVIDERS: dict[str, Provider] = {}

for _module in pkgutil.iter_modules(__path__):
    if _module.name != "base":
        _found = importlib.import_module(f"{__name__}.{_module.name}").provider
        PROVIDERS[_found.id] = _found

__all__ = ["DEFAULT", "PROVIDERS", "Provider", "ProviderError"]

"""API providers. RITA Engine is the single platform-managed engine guaranteeing 1-to-1 live model parity."""

from __future__ import annotations

import os

from .base import Provider, ProviderError
from .muapi import provider as rita_provider

_raw_default = (os.environ.get("OH_DEFAULT_PROVIDER") or "rita").strip().lower()
DEFAULT = "rita" if _raw_default in ("", "muapi", "rita") else _raw_default

PROVIDERS: dict[str, Provider] = {
    rita_provider.id: rita_provider,
}

# Normalize default if an unrecognized env value was passed.
if DEFAULT not in PROVIDERS:
    DEFAULT = rita_provider.id

__all__ = ["DEFAULT", "PROVIDERS", "Provider", "ProviderError"]

"""Bounded model concurrency shared by bots, groups and missions.

The governor is deliberately conservative: a local provider is serialized by
default (one loaded model at a time on small GPUs), while remote providers use
the configured profile limit. It is process-local because NEXUS runs a single
API worker; multi-worker deployments need a distributed lease, not this class.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

LOCAL_PROVIDERS = frozenset({"lmstudio", "ollama", "bionic", "airllm", "llamacpp", "local"})
_PROFILE_LIMITS = {"eco": 1, "balanced": 2, "performance": 4, "local_only": 1}
_LOCAL_LIMITS = {"eco": 1, "balanced": 1, "performance": 2, "local_only": 1}


def _env_limits() -> dict[str, int]:
    raw = os.environ.get("NEXUS_PROVIDER_CONCURRENCY", "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    limits: dict[str, int] = {}
    for provider, value in data.items():
        if isinstance(provider, str) and isinstance(value, int) and 1 <= value <= 8:
            limits[provider.strip().lower()] = value
    return limits


class ResourceGovernor:
    """Per-provider and global inference slots with observable state."""

    def __init__(self, profile: str | None = None) -> None:
        self.profile = (profile or os.environ.get("NEXUS_CONCURRENCY_PROFILE", "balanced")).strip().lower()
        if self.profile not in _PROFILE_LIMITS:
            self.profile = "balanced"
        self._overrides = _env_limits()
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._global: asyncio.Semaphore | None = None
        self._active: dict[str, int] = defaultdict(int)
        self._waiting: dict[str, int] = defaultdict(int)
        self._total_active = 0
        self._total_waiting = 0
        self._loop: asyncio.AbstractEventLoop | None = None

    def _bind_loop(self) -> None:
        """Rebind semaphores when pytest or a restart supplies a new loop."""
        loop = asyncio.get_running_loop()
        if self._loop is loop:
            return
        self._loop = loop
        self._semaphores = {}
        self._global = None
        self._active.clear()
        self._waiting.clear()
        self._total_active = 0
        self._total_waiting = 0

    @property
    def local_only(self) -> bool:
        return self.profile == "local_only" or os.environ.get("NEXUS_LOCAL_ONLY", "").strip().lower() in {
            "1", "true", "yes", "on",
        }

    def provider_limit(self, provider: str) -> int:
        name = (provider or "").strip().lower()
        if name in self._overrides:
            return self._overrides[name]
        if name in LOCAL_PROVIDERS:
            return _LOCAL_LIMITS[self.profile]
        return _PROFILE_LIMITS[self.profile]

    def global_limit(self) -> int:
        return _PROFILE_LIMITS[self.profile]

    def is_local(self, provider: str) -> bool:
        return (provider or "").strip().lower() in LOCAL_PROVIDERS

    def _provider_semaphore(self, provider: str) -> asyncio.Semaphore:
        if provider not in self._semaphores:
            self._semaphores[provider] = asyncio.Semaphore(self.provider_limit(provider))
        return self._semaphores[provider]

    def _global_semaphore(self) -> asyncio.Semaphore:
        if self._global is None:
            self._global = asyncio.Semaphore(self.global_limit())
        return self._global

    @asynccontextmanager
    async def slot(self, provider: str) -> AsyncIterator[None]:
        """Reserve one inference slot; waiting is visible in ``snapshot()``."""
        self._bind_loop()
        name = (provider or "").strip().lower()
        per_provider = self._provider_semaphore(name)
        global_semaphore = self._global_semaphore()
        self._waiting[name] += 1
        self._total_waiting += 1
        acquired_global = acquired_provider = False
        try:
            await global_semaphore.acquire()
            acquired_global = True
            await per_provider.acquire()
            acquired_provider = True
            self._waiting[name] -= 1
            self._total_waiting -= 1
            if self._waiting[name] <= 0:
                self._waiting.pop(name, None)
            self._active[name] += 1
            self._total_active += 1
            try:
                yield
            finally:
                self._active[name] -= 1
                self._total_active -= 1
                if self._active[name] <= 0:
                    self._active.pop(name, None)
        finally:
            if acquired_provider:
                per_provider.release()
            if acquired_global:
                global_semaphore.release()
            if not acquired_provider:
                # Cancelled while waiting: release the reservation counters.
                self._waiting[name] -= 1
                self._total_waiting -= 1
                if self._waiting[name] <= 0:
                    self._waiting.pop(name, None)

    def snapshot(self) -> dict[str, Any]:
        providers = set(self._active) | set(self._waiting) | set(self._semaphores)
        return {
            "profile": self.profile,
            "local_only": self.local_only,
            "global_limit": self.global_limit(),
            "active": self._total_active,
            "waiting": self._total_waiting,
            "providers": {
                name: {
                    "limit": self.provider_limit(name),
                    "active": self._active.get(name, 0),
                    "waiting": self._waiting.get(name, 0),
                    "local": self.is_local(name),
                }
                for name in sorted(providers)
            },
        }


_governor: ResourceGovernor | None = None


def get_governor() -> ResourceGovernor:
    global _governor
    if _governor is None:
        _governor = ResourceGovernor()
    return _governor


def reset_governor(profile: str | None = None) -> ResourceGovernor:
    """Test helper: rebuild the process governor with a fresh profile."""
    global _governor
    _governor = ResourceGovernor(profile)
    return _governor

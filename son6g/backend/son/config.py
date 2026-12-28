"""Settings, all from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _list(name: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, "").split(",") if x.strip()]


@dataclass(frozen=True)
class Config:
    scenario: str = field(default_factory=lambda: os.getenv("SON_SCENARIO", "badconfig"))
    mode: str = field(default_factory=lambda: os.getenv("SON_MODE", "guarded"))
    seed: int = field(default_factory=lambda: int(os.getenv("SON_SEED", "7")))
    tick_seconds: float = field(default_factory=lambda: float(os.getenv("SON_TICK_SECONDS", "0.75")))
    # People send this key with approvals, goals and settings. Agents must never be given it.
    operator_key: str = field(default_factory=lambda: os.getenv("SON_OPERATOR_KEY", "local"))
    allowed_hosts: list[str] = field(default_factory=lambda: ["localhost", "127.0.0.1", *_list("SON_ALLOWED_HOSTS")])
    claude_model: str = field(default_factory=lambda: os.getenv("SON_CLAUDE_MODEL", "claude-opus-5-6"))
    claude_ready: bool = field(default_factory=lambda: bool(os.getenv("ANTHROPIC_API_KEY")))

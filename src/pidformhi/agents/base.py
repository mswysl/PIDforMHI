"""Shared agent utilities."""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger("pidformhi")


@dataclass
class AgentError(Exception):
    agent: str
    competitor: str
    message: str

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"[{self.agent}] {self.competitor}: {self.message}"

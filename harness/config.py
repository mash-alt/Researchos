"""Configuration loading for ResearchOS.

Loads YAML config files from the ``config/`` directory and exposes them as
typed, validated configuration objects.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from . import __version__

# The config directory is config/ relative to the repo root (two levels above this file).
_HERE = Path(__file__).resolve().parent
ROOT = _HERE.parent


def _env_optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default) or default


class ConfigError(RuntimeError):
    """Raised when a config file is missing or invalid."""


def _load_yaml(filename: str) -> dict[str, Any]:
    path = ROOT / "config" / filename
    if not path.exists():
        raise ConfigError(f"Missing config file: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"Config file must contain a mapping: {path}")
    return data


class Settings:
    """Eagerly loaded, validated configuration."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root
        self._models_data = _load_yaml("models.yaml")
        self.routing = _load_yaml("routing.yaml")
        self.budgets = _load_yaml("budgets.yaml")
        self.evaluation = _load_yaml("evaluation.yaml")
        self.project = _load_yaml("project.yaml")

        # Command Code Provider API credentials
        self.cmd_api_key = _env_optional("CMD_API_KEY")
        self.api_base_url = _env_optional(
            "CMD_API_BASE_URL", "https://api.commandcode.ai/provider/v1"
        )

        # budget overrides from env
        b = self.budgets.get("budgets", {})
        self.paid_budget_routine = float(
            _env_optional("RESEARCHOS_BUDGET_ROUTINE", str(b.get("paid_budget_routine_usd", 0.10)))
        )
        self.paid_budget_defense = float(
            _env_optional("RESEARCHOS_BUDGET_DEFENSE", str(b.get("paid_budget_defense_usd", 0.50)))
        )
        self.max_parallel = int(_env_optional("RESEARCHOS_MAX_PARALLEL", str(b.get("max_parallel_requests", 2))))
        self.max_review_cycles = int(
            _env_optional("RESEARCHOS_MAX_REVIEW_CYCLES", str(b.get("max_review_revision_cycles", 2)))
        )

        self.log_level = _env_optional("RESEARCHOS_LOG_LEVEL", "INFO")
        self.zero_retention = _env_optional("RESEARCHOS_ZERO_RETENTION", "false").lower() == "true"

    # ── convenience accessors ────────────────────────────────────────────────
    @property
    def plans(self) -> dict[str, Any]:
        return self._models_data.get("plan", {})

    @property
    def models(self) -> list[dict[str, Any]]:
        return self._models_data.get("models", [])

    def find_model(self, model_id: str) -> dict[str, Any] | None:
        for m in self.models:
            if m.get("id") == model_id or m.get("id", "").endswith("/" + model_id.lstrip("/")):
                return m
        return None

    def default_model(self) -> str | None:
        for m in self.models:
            if m.get("default"):
                return m.get("id")
        return None


_default: Settings | None = None


def get_settings() -> Settings:
    global _default
    if _default is None:
        _default = Settings()
    return _default
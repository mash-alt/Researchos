"""Model router.

Chooses a model for a given research task, honoring free-model-first policy and
requiring approval before any paid fallback where configured.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..config import Settings


@dataclass
class RouteDecision:
    task: str
    model: str
    classification: str = "free"        # free | paid
    requires_approval: bool = False
    reason: str = ""
    fallback: list[str] = None

    def __post_init__(self) -> None:
        if self.fallback is None:
            self.fallback = []


class Router:
    def __init__(self, settings: Settings):
        self.settings = settings
        router_cfg = settings.routing.get("router", {}) or {}
        # Tasks are nested under `router.tasks`.
        self._tasks = router_cfg.get("tasks", {}) or {}
        self._router_cfg = router_cfg

    def route(self, task: str, *, force_approval_ok: bool = False) -> RouteDecision:
        """Resolve a task to a model and whether paid approval is required."""
        free_first = self._router_cfg.get("free_first", True)
        cfg = self._tasks.get(task, {})
        pool = cfg.get("pool") or []
        fallback = cfg.get("fallback") or []
        cost = cfg.get("cost", "free")

        requires_approval = cfg.get("approval_required", False)
        if task in self._router_cfg.get("require_approval_for", []):
            requires_approval = True

        if not pool:
            return RouteDecision(
                task=task,
                model=self.settings.default_model() or "deepseek/deepseek-v4.1-flash",
                classification="paid",
                requires_approval=requires_approval,
                reason="no explicit pool; default model",
                fallback=fallback,
            )

        chosen = pool[0]
        m = self.settings.find_model(chosen)
        cls = (m or {}).get("classification", "free")
        reason = "routed"

        # Free-model-first: never silently escalate to paid.
        if cost == "paid":
            if free_first and not force_approval_ok:
                requires_approval = True
                reason = "paid model selected; approval required"
            else:
                reason = "paid model flagged for approval path"
        elif cost == "free":
            # prefer a free model in the pool
            for cand in pool:
                cm = self.settings.find_model(cand)
                if cm and cm.get("classification") == "free":
                    chosen = cand
                    break
            else:
                if free_first:
                    requires_approval = True
                    reason = "no free model in pool; escalation requires approval"
                else:
                    reason = "cost=free but pool has no free model"

        return RouteDecision(
            task=task,
            model=chosen,
            classification=cls,
            requires_approval=requires_approval,
            reason=reason,
            fallback=fallback,
        )

    def benchmark_score_delta(self, task: str, candidate: str) -> float:
        """Optionally re-rank pool by benchmark score (stub; refined by benchmarks)."""
        return 0.0
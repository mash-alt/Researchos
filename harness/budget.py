"""Cost/token budget enforcement and estimation.

Bounds how much a run may spend using the plan's shared credit pool. These are LOCAL
SAFETY BUDGETS, not guarantees of provider billing. If a cost cannot be estimated
reliably, or exceeds the configured threshold, expensive execution is gated on approval.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .models import BudgetEstimate


@dataclass
class BudgetDecision:
    allowed: bool
    requires_approval: bool
    estimated_cost_usd: float
    reason: str = ""


class BudgetController:
    def __init__(self, settings: Settings):
        self.settings = settings
        b = settings.budgets.get("budgets", {})
        self.budget_routine = settings.paid_budget_routine
        self.budget_defense = settings.paid_budget_defense
        self.over_factor = float(b.get("require_approval_over_budget_factor", 1.5))
        self.require_approval_when_unestimable = b.get("require_approval_when_unestimable", True)
        self.plan_remaining = None  # populated by `research usage` from a live source

    def budget_for(self, mode: str) -> float:
        return self.budget_defense if mode == "defense" else self.budget_routine

    def estimate(self, task: str, model: str, in_tokens: int, out_tokens: int) -> BudgetEstimate:
        cost = self.settings_default_cost(model, in_tokens, out_tokens)
        reliable = cost > 0 or self.settings.find_model(model) is not None
        return BudgetEstimate(
            task=task, model=model,
            estimated_input_tokens=in_tokens, estimated_output_tokens=out_tokens,
            estimated_cost_usd=cost, reliable=reliable,
            plan_remaining_credits_usd=self.plan_remaining,
        )

    def settings_default_cost(self, model: str, in_tokens: int, out_tokens: int) -> float:
        m = self.settings.find_model(model)
        if not m or m.get("classification") == "free":
            return 0.0
        inp = float(m.get("input_price_per_1m") or 0.0)
        out = float(m.get("output_price_per_1m") or 0.0)
        return (in_tokens * inp + out_tokens * out) / 1_000_000.0

    def check(self, *, mode: str, estimated_cost_usd: float, reliable: bool = True) -> BudgetDecision:
        limit = self.budget_for(mode)
        if estimated_cost_usd == 0 and not reliable:
            return BudgetDecision(
                allowed=False, requires_approval=True, estimated_cost_usd=0.0,
                reason="Cost cannot be estimated reliably; approval required.",
            )
        if estimated_cost_usd > limit * self.over_factor:
            return BudgetDecision(
                allowed=False, requires_approval=True, estimated_cost_usd=estimated_cost_usd,
                reason=f"Estimated cost ${estimated_cost_usd:.4f} exceeds the {mode} budget threshold.",
            )
        return BudgetDecision(allowed=True, requires_approval=False, estimated_cost_usd=estimated_cost_usd)
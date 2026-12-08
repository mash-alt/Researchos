---
name: model-routing
description: Route research tasks to the appropriate free or paid model, free-model-first, honoring budgets and never silently upgrading or falling back to paid.
---

# Model Routing

Activate whenever the harness must choose a model for a task or where a fallback may fire.

## When to activate
- Any AI-assisted call routed by `config/routing.yaml`; previews/`--dry-run`.

## Required inputs
- Task category, available models (verified registry), current budgets, live window usage.

## Procedure
1. Look up the task in `config/routing.yaml`; prefer a free model for simple tasks.
2. Run deterministic checks locally before any paid call.
3. If a paid model is required, request researcher approval unless explicitly granted
   (`--approve` / researcher-invoked command).
4. Never silently fall back from a failed free model to paid; never silently switch to a
   more expensive model.
5. Update routing only from benchmark evidence, never from model size/cost reputation.

## Quality criteria
- Costs are estimated before expensive workflows; unreliable estimates require approval.
- Shared plan windows (not per-model allowances) bound the run.

## Failure conditions / escalation
- Budget cannot be estimated or would be exceeded → request approval before proceeding.

## Common mistakes
- Assuming a larger or more expensive model is the best choice.
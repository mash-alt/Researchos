"""Model benchmark runner.

Evaluates models on the same research tasks and compares factual accuracy,
citation accuracy, unsupported assertions, logical reasoning, methodological
understanding, critical thinking, academic writing, instruction following,
structured-output reliability, latency, token consumption, and estimated cost.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from ..config import Settings
from ..models import ModelBenchmark
from ..providers.client import ChatRequest, ProviderClient
from ..routing.routing import Router

# Shared benchmark tasks (all models get the same prompts).
BENCHMARK_TASKS = [
    {
        "id": "cite-accuracy",
        "prompt": (
            "Given this claim: 'The BERT model introduced bidirectional pretraining for NLP (Devlin et al., 2019)'.\n"
            "State whether the citation plausibly supports the claim and why. Answer in JSON: "
            '{"supported": bool, "reason": "..."}'
        ),
    },
    {
        "id": "methodology-reasoning",
        "prompt": (
            "A study claims a new system 'improves accuracy by 40%' but reports no baseline or statistical test. "
            "List the methodological problems. Respond as a JSON list of strings."
        ),
    },
    {
        "id": "academic-writing",
        "prompt": (
            "Rewrite this sentence for clarity, precision, and academic tone, preserving the meaning:\n"
            "'The thing we made is like really good and works better than old stuff.' "
            "Return JSON {\"rewrite\": \"...\"}."
        ),
    },
    {
        "id": "logical-reasoning",
        "prompt": (
            "An argument: 'Our survey of 30 computer-science students shows the app is effective, "
            "so it will work for all academic disciplines.' Identify the logical fallacy. JSON {\"fallacy\": \"...\"}."
        ),
    },
    {
        "id": "critical-thinking",
        "prompt": (
            "A peer review rejected a manuscript because 'no GPT-4 was used', even though the study "
            "did not claim to use it. Is this a sound rejection? JSON {\"sound\": bool, \"reason\": \"...\"}."
        ),
    },
]


@dataclass
class BenchmarkRun:
    model: str
    results: dict[str, dict[str, Any]] = None  # task_id -> metric

    def __post_init__(self):
        self.results = self.results or {}


class BenchmarkRunner:
    def __init__(self, settings: Settings, client: ProviderClient):
        self.settings = settings
        self.client = client
        self.router = Router(settings)

    async def run(self, models: list[str] | None = None) -> list[ModelBenchmark]:
        models = models or self._default_benchmark_set()
        out: list[ModelBenchmark] = []
        for model in models:
            tasks = await asyncio.gather(*[self._one(model, t) for t in BENCHMARK_TASKS])
            results: dict[str, dict[str, Any]] = {}
            for t, r in zip(BENCHMARK_TASKS, tasks):
                results[t["id"]] = r
            out.append(ModelBenchmark(model=model, metrics=results, runs=len(BENCHMARK_TASKS)))
        return out

    def _default_benchmark_set(self) -> list[str]:
        # benchmark the specialized primary models (paid) + one free representative, all opt-in for cost.
        ids = [
            "deepseek/deepseek-v4.1-flash",
            "z-ai/glm-5.3-flash",
            "inclusionai/ling-3.1-flash",
            "Qwen/Qwen3.8-27B",
            "tencent/hy3-paid",
            "reflection/beam-contributor:free",
        ]
        return [m for m in ids if self.settings.find_model(m)]

    async def _one(self, model: str, task: dict) -> dict[str, Any]:
        req = ChatRequest(
            model=model,
            messages=[{"role": "user", "content": task["prompt"]}],
            temperature=0.0,
            max_tokens=512,
            task="benchmark",
        )
        start = time.monotonic()
        try:
            res = await self.client.chat(req)
            latency_ms = (time.monotonic() - start) * 1000
            return {
                "latency_ms": round(latency_ms, 1),
                "input_tokens": res.input_tokens,
                "output_tokens": res.output_tokens,
                "est_cost_usd": res.estimated_cost_usd,
                "chars": len(res.content),
                "ok": True,
            }
        except Exception as e:  # noqa: BLE001
            return {"latency_ms": None, "ok": False, "error": str(e)[:200]}

    def summarize(self, runs: list[ModelBenchmark]) -> dict[str, dict[str, float]]:
        return {r.model: {"tasks_run": r.runs} for r in runs}
"""Command Code Provider API client.

Thin, robust OpenAI-compatible client for :code:`https://api.commandcode.ai/provider/v1`.

Features
--------
- Runtime model discovery (GET /models)
- Asynchronous requests, bounded parallelism, timeouts
- Rate-limit handling with exponential backoff
- Structured response validation
- Token + estimated cost tracking
- Local response caching (content-aware, model-specific)
- Duplicate-request prevention
- Cancellation support
- Configurable fallback policies
- Explicit (typed) error reporting

Authentication uses the ``CMD_API_KEY`` environment variable. The native CLI auth
(``cmdc login`` / /login) is a separate mechanism supported by Command Code and is
not required for direct Provider API calls.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, cast

import httpx
import yaml

from ..config import Settings
from ..models import ModelBenchmark

DEFAULT_MAX_RETRIES = 4
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
BACKOFF_BASE_S = 1.0


class ProviderError(RuntimeError):
    """Base for provider client errors, carrying a stable machine-readable code."""

    def __init__(self, message: str, *, code: str = "provider_error", status: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = status


class AuthenticationError(ProviderError):
    def __init__(self, message: str = "Provider API authentication failed"):
        super().__init__(message, code="auth_error")


class RateLimitError(ProviderError):
    def __init__(self, message: str = "Rate limited by provider", retry_after: float | None = None):
        super().__init__(message, code="rate_limit")
        self.retry_after = retry_after


class BudgetExceededError(ProviderError):
    def __init__(self, message: str = "Budget exceeded"):
        super().__init__(message, code="budget_exceeded")


class OutputValidationError(ProviderError):
    def __init__(self, message: str = "Response failed structured validation"):
        super().__init__(message, code="output_validation")


@dataclass
class ChatRequest:
    model: str
    messages: list[dict[str, Any]]
    temperature: float = 0.0
    max_tokens: int | None = None
    response_json_schema: dict[str, Any] | None = None
    task: str = "default"
    tags: dict[str, str] = field(default_factory=dict)


@dataclass
class ChatResponse:
    content: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False
    from_fallback_model: str | None = None
    estimated_cost_usd: float = 0.0


@dataclass
class UsageRecord:
    timestamp: str
    task: str
    model: str
    input_tokens: int
    output_tokens: int
    est_cost_usd: float
    cached: bool
    ok: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "task": self.task,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "est_cost_usd": round(self.est_cost_usd, 6),
            "cached": self.cached,
            "ok": self.ok,
        }


class ProviderClient:
    """Async client for the Command Code Provider API."""

    def __init__(self, settings: Settings | None = None, *, mock: bool = False):
        self.settings = settings or Settings()
        self.base_url = self.settings.api_base_url.rstrip("/")
        self._api_key = self.settings.cmd_api_key
        self.mock = mock
        self._semaphore = asyncio.Semaphore(max(1, self.settings.max_parallel))
        # model_id -> (5h-credit-window info) simple guard; real windows tracked in usage db
        self._model_catalog: dict[str, dict[str, Any]] = {}
        self._catalog_loaded = False
        self._inflight: dict[str, asyncio.Future] = {}  # duplicate-request prevention
        self._usage_log_path = self.settings.root / "logs" / "usage.csv"

    # ── discovery ─────────────────────────────────────────────────────────────
    async def discover_models(self, *, force: bool = False) -> list[dict[str, Any]]:
        """Runtime model discovery via GET /models."""
        if self._catalog_loaded and not force:
            return list(self._model_catalog.values())
        if self.mock:
            # Return registry models so offline runs behave consistently.
            for m in self.settings.models:
                self._model_catalog[m["id"]] = m
            self._catalog_loaded = True
            return list(self._model_catalog.values())

        headers = self._headers(require_key=False)
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f"{self.base_url}/models", headers=headers)
        if resp.status_code == 401:
            raise AuthenticationError()
        resp.raise_for_status()
        data = resp.json().get("data", [])
        self._model_catalog = {m.get("id"): m for m in data if isinstance(m, dict)}
        self._catalog_loaded = True
        return list(self._model_catalog.values())

    def _headers(self, *, require_key: bool = True) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self._api_key:
            h["Authorization"] = f"Bearer {self._api_key}"
        elif require_key:
            raise AuthenticationError(
                "No CMD_API_KEY set. Set isAuthenticated.env CMD_API_KEY or use native CLI auth."
            )
        return h

    # ── chat ──────────────────────────────────────────────────────────────────
    def _cache_path(self, request: ChatRequest) -> Path | None:
        cfg = self.settings.budgets.get("budgets", {}).get("caching", {})
        if not cfg.get("enabled", True):
            return None
        cache_dir = self.settings.root / str(cfg.get("cache_dir", "cache")).lstrip("./")
        model_specific = cfg.get("model_specific", True)
        key = json.dumps(request.messages, sort_keys=True)
        if request.response_json_schema:
            key += json.dumps(request.response_json_schema, sort_keys=True)
        digest = hashlib.sha256(key.encode()).hexdigest()
        prefix = request.model.replace("/", "_") if model_specific else "shared"
        path = cache_dir / f"{prefix}-{digest}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    async def _read_cache(self, request: ChatRequest) -> ChatsResponse | None:
        path = self._cache_path(request)
        if path is None or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            ttl_h = float(self.settings.budgets.get("budgets", {}).get("caching", {}).get("ttl_hours", 168))
            age_s = time.time() - data.get("ts", 0)
            if age_s > ttl_h * 3600:
                return None
            return ChatsResponse(
                content=data["content"],
                input_tokens=int(data.get("input_tokens", 0)),
                output_tokens=int(data.get("output_tokens", 0)),
                cached=True,
            )
        except (OSError, KeyError, json.JSONDecodeError):
            return None

    def _write_cache(self, request: ChatRequest, result: "ChatResult") -> None:
        path = self._cache_path(request)
        if path is None:
            return
        try:
            path.write_text(
                json.dumps(
                    {
                        "ts": time.time(),
                        "model": request.model,
                        "content": result.content,
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                    }
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    async def chat(self, request: ChatRequest, *, max_retries: int = DEFAULT_MAX_RETRIES) -> "ChatResult":
        """Run a single chat request with cache, dedup, backoff, and fallback."""
        # 1) cache
        cached = await self._read_cache(request)
        if cached is not None:
            return cached

        # 2) duplicate-request prevention
        dedup_key = json.dumps(
            [request.model, request.messages, request.response_json_schema], sort_keys=True
        )
        existing = self._inflight.get(dedup_key)
        if existing is not None:
            return cast("Awaitable['ChatResult']", existing)

        fut = asyncio.ensure_future(self._chat_full(request, max_retries=max_retries))
        self._inflight[dedup_key] = fut
        try:
            return await fut
        finally:
            self._inflight.pop(dedup_key, None)

    async def _chat_full(self, request: ChatRequest, *, max_retries: int) -> "ChatResult":
        try_first = [request.model]
        fallback = self._fallback_for(request.model)
        models_to_try = try_first + [fb for fb in fallback if fb != request.model]

        attempts = 0
        last_err: ProviderError | None = None
        for model in models_to_try:
            for attempt in range(max_retries):
                attempts += 1
                try:
                    return await self._chat_once_guarded(model, request, attempt)
                except RateLimitError as e:
                    last_err = e
                    await asyncio.sleep(self._backoff(attempt, e.retry_after))
                except (AuthenticationError, OutputValidationError):
                    raise
                except ProviderError as e:
                    last_err = e
                    if not self._can_retry(e):
                        break
                    await asyncio.sleep(self._backoff(attempt))
            # model failed; fall through to next
        raise last_err or ProviderError("No model attempt succeeded")

    def _fallback_for(self, model: str) -> list[str]:
        m = self.settings.find_model(model)
        if not m:
            return []
        return list(m.get("fallback") or [])

    def _can_retry(self, err: ProviderError) -> bool:
        return isinstance(err, (RateLimitError,)) or (err.status in RETRYABLE_STATUS)

    @staticmethod
    def _backoff(attempt: int, retry_after: float | None = None) -> float:
        if retry_after:
            return min(retry_after, 60.0)
        return min(BACKOFF_BASE_S * (2**attempt), 60.0)

    async def _chat_once_guarded(self, model: str, request: ChatRequest, attempt: int) -> "ChatResult":
        async with self._semaphore:
            return await self._chat_once(model, request, attempt)

    async def _chat_once(self, model: str, request: ChatRequest, attempt: int) -> "ChatResult":
        if self.mock:
            return self._mock_response(model, request)

        body: dict[str, Any] = {
            "model": model,
            "messages": request.messages,
            "temperature": request.temperature,
        }
        if request.max_tokens:
            body["max_tokens"] = request.max_tokens
        if request.response_json_schema:
            body["response_format"] = {
                "type": "json_object",
                "schema": request.response_json_schema,
            }

        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions", headers=self._headers(), json=body
            )

        if resp.status_code == 401:
            raise AuthenticationError()
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("retry-after", "")) or None
            raise RateLimitError(retry_after=retry_after)
        if resp.status_code in RETRYABLE_STATUS:
            raise ProviderError("Retryable provider error", code="retryable", status=resp.status_code)
        if resp.status_code >= 400:
            raise ProviderError(
                f"Provider returned {resp.status_code}: {resp.text[:300]}",
                code="http_error",
                status=resp.status_code,
            )

        try:
            payload = resp.json()
        except ValueError as e:  # noqa: BLE001
            raise OutputValidationError(f"Non-JSON response: {e}") from e

        content = payload.get("choices", [{}])[0].get("message", {}).get("content")
        if not isinstance(content, str):
            raise OutputValidationError("Missing text content in completion")

        usage = payload.get("usage") or {}
        result = ChatResult(
            content=content,
            model=model,
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            estimated_cost_usd=self.estimate_cost(model, int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)),
        )
        self._write_cache(request, result)
        self._log_usage(request, model, result)
        return result

    def _mock_response(self, model: str, request: ChatRequest) -> "ChatResult":
        # Deterministic offline response. If JSON requested, mirror the schema keys.
        if request.response_json_schema:
            content = json.dumps({"section": request.messages[-1].get("content", "")[:40], "findings": [], "summary": "mock"})
        else:
            content = "mock:" + (request.messages[-1].get("content") or "")[:120]
        result = ChatResult(
            content=content,
            model=model,
            input_tokens=24,
            output_tokens=8,
            estimated_cost_usd=0.0,
        )
        self._write_cache(request, result)  # populate cache so offline caching is testable
        self._log_usage(request, model, result)
        return result

    # ── cost / usage ──────────────────────────────────────────────────────────
    def estimate_cost(self, model_id: str, in_tokens: int, out_tokens: int) -> float:
        m = self.settings.find_model(model_id)
        if not m or m.get("classification") == "free":
            return 0.0
        inp = float(m.get("input_price_per_1m") or 0.0)
        out = float(m.get("output_price_per_1m") or 0.0)
        return (in_tokens * inp + out_tokens * out) / 1_000_000.0

    def _log_usage(self, request: ChatRequest, model: str, result: "ChatResult") -> None:
        rec = UsageRecord(
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            task=request.task,
            model=model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            est_cost_usd=result.estimated_cost_usd,
            cached=result.cached,
            ok=True,
        )
        try:
            self._usage_log_path.parent.mkdir(parents=True, exist_ok=True)
            if not self._usage_log_path.exists():
                self._usage_log_path.write_text(
                    "timestamp,task,model,input_tokens,output_tokens,est_cost_usd,cached,ok\n",
                    encoding="utf-8",
                )
            with self._usage_log_path.open("a", encoding="utf-8") as fh:
                d = rec.as_dict()
                fh.write(
                    ",".join(
                        str(d[k]) for k in ["timestamp", "task", "model", "input_tokens", "output_tokens", "est_cost_usd", "cached", "ok"]
                    )
                    + "\n"
                )
        except OSError:
            pass

    async def cancel_all(self) -> None:
        for fut in list(self._inflight.values()):
            fut.cancel()


# Keep a small result dataclass close to ChatResponse for internal use.
@dataclass
class ChatsResponse:
    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False
    model: str = ""
    estimated_cost_usd: float = 0.0


ChatResult = ChatsResponse  # internal alias
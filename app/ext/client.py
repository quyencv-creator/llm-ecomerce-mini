"""Client for external payment gateway + carrier APIs (ARCHITECTURE §7.4, PS-04).

- 2 s timeout per attempt; up to 3 attempts with exponential backoff (0.2 s, 0.4 s) + jitter;
- retry ONLY on timeouts, connection errors and 5xx — never on 4xx (a 404 will not fix itself);
- POSTs carry an idempotency key, so retrying a refund cannot pay twice;
- after the last attempt raises UpstreamUnavailable; the tool turns that into an honest message.
Worst case per call ≈ 3 × 2 s + 0.6 s ≈ 6.6 s.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

import app.db.settings  # noqa: F401  (loads .env)

log = logging.getLogger("ext")

TIMEOUT_S = 2.0
ATTEMPTS = 3


class UpstreamUnavailable(Exception):
    def __init__(self, service: str, detail: str, attempts: int) -> None:
        super().__init__(f"{service}: {detail}")
        self.service, self.detail, self.attempts = service, detail, attempts


class UpstreamNotFound(Exception):
    pass


def _retryable(e: BaseException) -> bool:
    if isinstance(e, httpx.TimeoutException | httpx.TransportError):
        return True
    return isinstance(e, httpx.HTTPStatusError) and e.response.status_code >= 500


class ExtClient:
    def __init__(self, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 timeout_s: float = TIMEOUT_S, attempts: int = ATTEMPTS, backoff_s: float = 0.2) -> None:
        self._http = httpx.AsyncClient(base_url=base_url or os.getenv("MOCK_EXT_URL", "http://localhost:8090"),
                                       timeout=timeout_s, transport=transport)
        self.attempts, self.backoff_s = attempts, backoff_s
        self.calls = 0                                    # total HTTP attempts, for tests/metrics

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, service: str, method: str, path: str, **kw: Any) -> dict:
        async def once() -> dict:
            self.calls += 1
            r = await self._http.request(method, path, **kw)
            if r.status_code == 404:
                raise UpstreamNotFound(path)
            r.raise_for_status()
            return r.json()

        try:
            async for attempt in AsyncRetrying(
                    stop=stop_after_attempt(self.attempts),
                    wait=wait_exponential_jitter(multiplier=self.backoff_s, max=2, jitter=self.backoff_s / 2),
                    retry=retry_if_exception(_retryable), reraise=False):
                with attempt:
                    return await once()
        except RetryError as e:
            last = e.last_attempt.exception()
            log.warning("upstream_failed", extra={"service": service, "path": path, "error": repr(last)})
            raise UpstreamUnavailable(service, type(last).__name__, self.attempts) from None
        except httpx.HTTPStatusError as e:                # non-retryable 4xx other than 404
            raise UpstreamUnavailable(service, f"HTTP {e.response.status_code}", 1) from None
        raise AssertionError("unreachable")

    async def payment(self, order_id: str) -> dict:
        return await self._request("payment_gateway", "GET", f"/payments/{order_id}")

    async def refund(self, order_id: str, amount_vnd: int, reason: str, idempotency_key: str) -> dict:
        return await self._request("payment_gateway", "POST", f"/payments/{order_id}/refund",
                                   json={"amount_vnd": amount_vnd, "reason": reason,
                                         "idempotency_key": idempotency_key})

    async def tracking(self, order_id: str) -> dict:
        return await self._request("carrier", "GET", f"/shipments/{order_id}/tracking")

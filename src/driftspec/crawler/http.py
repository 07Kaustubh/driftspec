"""Async HTTP crawler for API endpoint testing."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class CrawlerConfig:
    """Configuration for the HTTP crawler."""

    def __init__(
        self,
        base_url: str,
        timeout: int = 10,
        concurrency: int = 5,
        auth_header: str = "",
        auth_query: str = "",
        verbose: bool = False,
        max_retries: int = 3,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.concurrency = concurrency
        self.auth_header = auth_header
        self.auth_query = auth_query
        self.verbose = verbose
        self.max_retries = max_retries


class CrawlResult:
    """Result of crawling a single endpoint."""

    def __init__(
        self,
        method: str,
        path: str,
        status_code: int,
        body: Any = None,
        headers: dict[str, str] | None = None,
        error: str | None = None,
        duration_ms: float = 0,
    ):
        self.method = method
        self.path = path
        self.status_code = status_code
        self.body = body
        self.headers = headers or {}
        self.error = error
        self.duration_ms = duration_ms

    @property
    def is_success(self) -> bool:
        return self.error is None


class AsyncCrawler:
    """Async HTTP client for crawling API endpoints with concurrency control."""

    def __init__(self, config: CrawlerConfig):
        self.config = config
        self._semaphore = asyncio.Semaphore(config.concurrency)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> AsyncCrawler:
        headers: dict[str, str] = {
            "User-Agent": "DriftSpec/0.1.0",
            "Accept": "application/json",
        }
        if self.config.auth_header:
            headers["Authorization"] = self.config.auth_header

        self._client = httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=httpx.Timeout(self.config.timeout),
            headers=headers,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args: Any) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def crawl_endpoint(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        expected_status: int = 200,
    ) -> CrawlResult:
        """Crawl a single endpoint with retry logic."""
        async with self._semaphore:
            return await self._execute_with_retry(
                method, path, params, body, expected_status
            )

    async def _execute_with_retry(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        body: dict[str, Any] | None,
        expected_status: int,
    ) -> CrawlResult:
        """Execute request with exponential backoff retry."""
        assert self._client is not None

        last_error: str | None = None
        for attempt in range(self.config.max_retries):
            try:
                # Add auth query param if configured
                query_params = dict(params or {})
                if self.config.auth_query:
                    key, _, value = self.config.auth_query.partition("=")
                    query_params[key] = value

                if self.config.verbose:
                    logger.info(f"[Attempt {attempt + 1}] {method} {path}")
                    if body:
                        logger.info(f"  Body: {body}")

                import time

                start = time.perf_counter()

                response = await self._client.request(
                    method=method,
                    url=path,
                    params=query_params if query_params else None,
                    json=body,
                )

                duration_ms = (time.perf_counter() - start) * 1000

                # Parse response body
                response_body: Any = None
                try:
                    response_body = response.json()
                except Exception:
                    response_body = response.text

                if self.config.verbose:
                    logger.info(f"  Status: {response.status_code} ({duration_ms:.0f}ms)")

                return CrawlResult(
                    method=method,
                    path=path,
                    status_code=response.status_code,
                    body=response_body,
                    headers=dict(response.headers),
                    duration_ms=duration_ms,
                )

            except httpx.TimeoutException:
                last_error = f"Request timed out after {self.config.timeout}s"
            except httpx.ConnectError as e:
                last_error = f"Connection error: {e}"
            except Exception as e:
                last_error = f"Request failed: {e}"

            # Exponential backoff
            if attempt < self.config.max_retries - 1:
                wait = 2**attempt * 0.5
                if self.config.verbose:
                    logger.warning(f"  Retry in {wait}s: {last_error}")
                await asyncio.sleep(wait)

        return CrawlResult(
            method=method,
            path=path,
            status_code=0,
            error=last_error,
        )

    async def crawl_batch(
        self,
        requests: list[dict[str, Any]],
    ) -> list[CrawlResult]:
        """Crawl multiple endpoints concurrently.

        Args:
            requests: List of dicts with keys: method, path, params, body, expected_status
        """
        tasks = [
            self.crawl_endpoint(
                method=req["method"],
                path=req["path"],
                params=req.get("params"),
                body=req.get("body"),
                expected_status=req.get("expected_status", 200),
            )
            for req in requests
        ]
        return await asyncio.gather(*tasks)

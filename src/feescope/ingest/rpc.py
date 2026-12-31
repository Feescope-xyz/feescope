"""A small JSON-RPC client for the Stellar RPC methods Feescope uses.

Only what ingest needs: getLatestLedger and paged getTransactions, with
retries on rate limits, server errors and timeouts.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RpcError(Exception):
    """The RPC server returned an error we can't recover from by retrying."""

    def __init__(self, message: str, code: int | None = None, data: Any = None):
        super().__init__(message)
        self.code = code
        self.data = data


class LedgerOutOfRange(RpcError):
    """The requested start ledger is outside what the server keeps."""

    def __init__(self, message: str, oldest: int | None, latest: int | None):
        super().__init__(message)
        self.oldest = oldest
        self.latest = latest


@dataclass
class TransactionsPage:
    transactions: list[dict[str, Any]]
    cursor: str | None
    latest_ledger: int
    oldest_ledger: int


class RpcClient:
    def __init__(
        self,
        url: str,
        *,
        timeout: float = 30.0,
        max_retries: int = 5,
        backoff: float = 1.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.url = url
        self.max_retries = max_retries
        self.backoff = backoff
        self._sleep = sleep
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._next_id = 1

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> RpcClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call one JSON-RPC method and return its result, retrying transient failures."""
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        self._next_id += 1

        attempt = 0
        while True:
            try:
                response = self._http.post(self.url, json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    raise RpcError(f"{method}: giving up after {attempt + 1} tries: {exc}") from exc
                self._wait(attempt)
                attempt += 1
                continue

            if response.status_code in RETRYABLE_STATUS:
                if attempt >= self.max_retries:
                    raise RpcError(
                        f"{method}: giving up after {attempt + 1} tries, "
                        f"last HTTP status {response.status_code}"
                    )
                self._wait(attempt, response.headers.get("retry-after"))
                attempt += 1
                continue

            if response.is_error:
                raise RpcError(
                    f"{method}: the server answered HTTP {response.status_code}; check the RPC URL",
                    code=response.status_code,
                )
            try:
                body = response.json()
            except ValueError as exc:
                raise RpcError(
                    f"{method}: the server's reply isn't JSON; check the RPC URL"
                ) from exc
            if not isinstance(body, dict) or ("result" not in body and "error" not in body):
                raise RpcError(f"{method}: the server's reply isn't a JSON-RPC response")
            if "error" in body:
                err = body["error"]
                raise RpcError(
                    f"{method}: {err.get('message', 'unknown error')}",
                    code=err.get("code"),
                    data=err.get("data"),
                )
            return body["result"]

    def _wait(self, attempt: int, retry_after: str | None = None) -> None:
        delay = self.backoff * (2**attempt)
        if retry_after is not None:
            try:
                delay = max(delay, float(retry_after))
            except ValueError:
                pass
        self._sleep(delay)

    def latest_ledger(self) -> int:
        return int(self.call("getLatestLedger")["sequence"])

    def get_transactions(
        self,
        *,
        start_ledger: int | None = None,
        cursor: str | None = None,
        limit: int = 200,
    ) -> TransactionsPage:
        """Fetch one page of transactions.

        Give either start_ledger (first page) or cursor (later pages), not both.
        """
        if (start_ledger is None) == (cursor is None):
            raise ValueError("pass exactly one of start_ledger or cursor")

        pagination: dict[str, Any] = {"limit": limit}
        params: dict[str, Any] = {"pagination": pagination}
        if cursor is not None:
            pagination["cursor"] = cursor
        else:
            params["startLedger"] = start_ledger

        try:
            result = self.call("getTransactions", params)
        except RpcError as exc:
            if start_ledger is not None and _looks_out_of_range(exc):
                oldest, latest = _ledger_bounds(exc)
                raise LedgerOutOfRange(
                    f"start ledger {start_ledger} is outside the range this server keeps"
                    + (f" ({oldest} to {latest})" if oldest and latest else ""),
                    oldest,
                    latest,
                ) from exc
            raise

        return TransactionsPage(
            transactions=result.get("transactions") or [],
            cursor=result.get("cursor"),
            latest_ledger=int(result["latestLedger"]),
            oldest_ledger=int(result["oldestLedger"]),
        )

    def iter_pages(
        self, start_ledger: int, *, cursor: str | None = None, limit: int = 200
    ) -> Iterator[TransactionsPage]:
        """Yield pages from a ledger, or from a saved cursor, until caught up.

        Stops after a page that is shorter than ``limit``, which means the
        server had nothing newer, or when the server returns no cursor.
        Callers that only want a ledger range stop earlier themselves.
        """
        if cursor is None:
            page = self.get_transactions(start_ledger=start_ledger, limit=limit)
        else:
            page = self.get_transactions(cursor=cursor, limit=limit)
        while True:
            yield page
            if not page.cursor or len(page.transactions) < limit:
                return
            page = self.get_transactions(cursor=page.cursor, limit=limit)


def _looks_out_of_range(exc: RpcError) -> bool:
    text = str(exc).lower()
    return "range" in text or ("ledger" in text and ("must be" in text or "between" in text))


def _ledger_bounds(exc: RpcError) -> tuple[int | None, int | None]:
    """Pull the two ledger numbers after 'between' out of an RPC error message.

    Servers word this message differently between versions, so this only
    relies on 'between' followed by two numbers.
    """
    match = re.search(r"between\D*?(\d+)\D+?(\d+)", str(exc))
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))

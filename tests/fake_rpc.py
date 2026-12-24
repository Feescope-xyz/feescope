"""An in-memory stand-in for a Stellar RPC server, for tests.

It serves getLatestLedger and getTransactions over an httpx MockTransport,
with a made-up chain of ledgers and transactions. Transactions carry dummy
XDR strings: ingest only stores them, decoding is tested separately.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx


@dataclass
class FakeChain:
    oldest: int
    latest: int
    txs_per_ledger: int = 3
    fail_first: int = 0
    fail_status: int = 429
    requests: list[dict] = field(default_factory=list)

    def transactions(self) -> list[dict]:
        txs = []
        for ledger in range(self.oldest, self.latest + 1):
            for order in range(1, self.txs_per_ledger + 1):
                txs.append(
                    {
                        "status": "SUCCESS" if order % 5 else "FAILED",
                        "txHash": f"{ledger:010d}{order:04d}".ljust(64, "0"),
                        "applicationOrder": order,
                        "feeBump": order == 2,
                        "envelopeXdr": f"env-{ledger}-{order}",
                        "resultXdr": f"res-{ledger}-{order}",
                        "resultMetaXdr": f"meta-{ledger}-{order}",
                        "ledger": ledger,
                        "createdAt": str(1_700_000_000 + ledger * 5),
                    }
                )
        return txs

    @staticmethod
    def cursor_for(tx: dict) -> str:
        return f"{tx['ledger']}:{tx['applicationOrder']}"

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.fail_first > 0:
            self.fail_first -= 1
            return httpx.Response(self.fail_status)

        method = body["method"]
        if method == "getLatestLedger":
            return self._ok(body, {"sequence": self.latest, "protocolVersion": 23})
        if method == "getTransactions":
            return self._get_transactions(body)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": body["id"],
                "error": {"code": -32601, "message": "no method"},
            },
        )

    def _get_transactions(self, body: dict) -> httpx.Response:
        params = body["params"]
        limit = params["pagination"].get("limit", 100)
        txs = self.transactions()

        if "cursor" in params["pagination"]:
            ledger, order = map(int, params["pagination"]["cursor"].split(":"))
            start = next(
                (
                    i
                    for i, t in enumerate(txs)
                    if (t["ledger"], t["applicationOrder"]) > (ledger, order)
                ),
                len(txs),
            )
        else:
            start_ledger = params["startLedger"]
            if not self.oldest <= start_ledger <= self.latest:
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": body["id"],
                        "error": {
                            "code": -32600,
                            "message": f"startLedger must be between the oldest ledger: "
                            f"{self.oldest} and the latest ledger: {self.latest} for this "
                            "rpc instance",
                        },
                    },
                )
            start = next(i for i, t in enumerate(txs) if t["ledger"] >= start_ledger)

        page = txs[start : start + limit]
        cursor = self.cursor_for(page[-1]) if page else params["pagination"].get("cursor", "")
        return self._ok(
            body,
            {
                "transactions": page,
                "latestLedger": self.latest,
                "latestLedgerCloseTimestamp": 0,
                "oldestLedger": self.oldest,
                "oldestLedgerCloseTimestamp": 0,
                "cursor": cursor,
            },
        )

    @staticmethod
    def _ok(body: dict, result: dict) -> httpx.Response:
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

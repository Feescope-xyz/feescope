"""Pull raw transactions for a ledger range and write them as Parquet.

Output layout::

    <out>/network=<name>/part-00001.parquet
    <out>/network=<name>/_state.json

The state file records the RPC cursor after the last page that was written,
so an interrupted run picks up where it stopped without writing a ledger twice.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import polars as pl

from feescope.ingest.rpc import RpcClient
from feescope.schema import RAW_TRANSACTIONS, polars_schema, validate

STATE_FILE = "_state.json"


@dataclass
class IngestState:
    network: str
    from_ledger: int
    to_ledger: int
    cursor: str | None = None
    rows_written: int = 0
    last_ledger: int | None = None
    files: list[str] = field(default_factory=list)
    complete: bool = False


@dataclass
class IngestResult:
    state: IngestState
    reason: str


def raw_row(tx: dict[str, Any], network: str) -> dict[str, Any]:
    """Map one getTransactions entry to a raw_transactions row."""
    return {
        "network": network,
        "ledger": int(tx["ledger"]),
        "created_at": int(tx["createdAt"]),
        "application_order": int(tx["applicationOrder"]),
        "tx_hash": tx["txHash"],
        "status": tx["status"],
        "fee_bump": bool(tx.get("feeBump", False)),
        "envelope_xdr": tx["envelopeXdr"],
        "result_xdr": tx["resultXdr"],
        "result_meta_xdr": tx.get("resultMetaXdr"),
    }


def _load_state(path: Path) -> IngestState | None:
    if not path.exists():
        return None
    return IngestState(**json.loads(path.read_text()))


def _save_state(path: Path, state: IngestState) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(state), indent=2))
    tmp.replace(path)


def _write_part(rows: list[dict[str, Any]], directory: Path, index: int) -> str:
    df = pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS))
    problems = validate(df, RAW_TRANSACTIONS)
    if problems:
        raise ValueError("raw rows don't match the schema: " + "; ".join(problems))
    name = f"part-{index:05d}.parquet"
    df.write_parquet(directory / name)
    return name


def run_ingest(
    client: RpcClient,
    *,
    network: str,
    from_ledger: int,
    to_ledger: int,
    out: Path,
    page_limit: int = 200,
    rows_per_file: int = 50_000,
) -> IngestResult:
    """Fetch every transaction in [from_ledger, to_ledger] and write Parquet parts.

    Resumes automatically if a state file for the same range exists in the
    output folder. Returns why it stopped: the range is done, or the server
    has no newer ledgers yet.
    """
    if from_ledger > to_ledger:
        raise ValueError("from_ledger must not be after to_ledger")

    directory = Path(out) / f"network={network}"
    directory.mkdir(parents=True, exist_ok=True)
    state_path = directory / STATE_FILE

    state = _load_state(state_path)
    if state is not None:
        if (state.from_ledger, state.to_ledger, state.network) != (from_ledger, to_ledger, network):
            raise ValueError(
                f"{state_path} belongs to a different run "
                f"({state.network} {state.from_ledger} to {state.to_ledger}); "
                "use another output folder or delete it"
            )
        if state.complete:
            return IngestResult(state, "already complete")
    else:
        state = IngestState(network=network, from_ledger=from_ledger, to_ledger=to_ledger)

    buffer: list[dict[str, Any]] = []
    pending_cursor = state.cursor

    def flush() -> None:
        nonlocal buffer
        if buffer:
            name = _write_part(buffer, directory, len(state.files) + 1)
            state.files.append(name)
            state.rows_written += len(buffer)
            state.last_ledger = buffer[-1]["ledger"]
            buffer = []
        state.cursor = pending_cursor
        _save_state(state_path, state)

    reason = ""
    for page in client.iter_pages(from_ledger, cursor=state.cursor, limit=page_limit):
        past_end = False
        for tx in page.transactions:
            ledger = int(tx["ledger"])
            if ledger < from_ledger:
                continue
            if ledger > to_ledger:
                past_end = True
                break
            buffer.append(raw_row(tx, network))

        pending_cursor = page.cursor

        if past_end:
            reason = "reached the end of the range"
            break
        if len(page.transactions) < page_limit:
            if page.latest_ledger >= to_ledger:
                reason = "reached the end of the range"
            else:
                reason = (
                    f"caught up with the server at ledger {page.latest_ledger}; "
                    "run again later to continue"
                )
            break
        if len(buffer) >= rows_per_file:
            flush()

    state.complete = reason == "reached the end of the range"
    flush()
    return IngestResult(state, reason or "server returned no cursor")

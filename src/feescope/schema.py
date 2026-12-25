"""Column definitions for every table Feescope writes.

Each table is a list of ``Column`` entries. Keeping names, types and
descriptions together means the docs and the validation helpers can't drift
apart from the code that writes the data.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl


@dataclass(frozen=True)
class Column:
    name: str
    dtype: pl.DataType
    description: str
    nullable: bool = False


# One row per transaction as returned by Stellar RPC's getTransactions.
# Kept close to the wire format so decoding can be re-run without re-fetching.
RAW_TRANSACTIONS: list[Column] = [
    Column("network", pl.Utf8(), "Network name, for example testnet or mainnet."),
    Column("ledger", pl.UInt32(), "Sequence number of the ledger that included the transaction."),
    Column("created_at", pl.Int64(), "Ledger close time, Unix seconds."),
    Column("application_order", pl.UInt32(), "1-based position of the transaction in its ledger."),
    Column("tx_hash", pl.Utf8(), "Transaction hash, hex."),
    Column("status", pl.Utf8(), "SUCCESS or FAILED, as reported by RPC."),
    Column("fee_bump", pl.Boolean(), "True if the transaction was wrapped in a fee bump."),
    Column("envelope_xdr", pl.Utf8(), "TransactionEnvelope, base64 XDR."),
    Column("result_xdr", pl.Utf8(), "TransactionResult, base64 XDR."),
    Column("result_meta_xdr", pl.Utf8(), "TransactionMeta, base64 XDR.", nullable=True),
]


# One row per Soroban transaction after decoding. Filled in by feescope.decode.
SOROBAN_TRANSACTIONS: list[Column] = [
    Column("network", pl.Utf8(), "Network name."),
    Column("ledger", pl.UInt32(), "Ledger sequence."),
    Column("created_at", pl.Int64(), "Ledger close time, Unix seconds."),
    Column("tx_hash", pl.Utf8(), "Transaction hash, hex."),
    Column("successful", pl.Boolean(), "True if the transaction succeeded."),
    Column("fee_bump", pl.Boolean(), "True if the transaction was wrapped in a fee bump."),
    Column("kind", pl.Utf8(), "invoke, upload, create, extend or restore."),
    Column("contract_id", pl.Utf8(), "Contract address (C...) for invoke calls.", nullable=True),
    Column("function", pl.Utf8(), "Contract function name for invoke calls.", nullable=True),
    Column("fee_charged", pl.Int64(), "Total fee charged, stroops."),
    Column("max_fee", pl.Int64(), "Fee ceiling set by the submitter, stroops."),
    Column(
        "declared_resource_fee", pl.Int64(), "Resource fee declared in the transaction, stroops."
    ),
    Column("instructions", pl.UInt32(), "Declared CPU instructions."),
    Column("read_bytes", pl.UInt32(), "Declared bytes read from the ledger."),
    Column("write_bytes", pl.UInt32(), "Declared bytes written to the ledger."),
    Column("footprint_read_entries", pl.UInt32(), "Ledger entries in the read-only footprint."),
    Column("footprint_write_entries", pl.UInt32(), "Ledger entries in the read-write footprint."),
    Column("tx_size_bytes", pl.UInt32(), "Size of the transaction envelope in bytes."),
    Column(
        "non_refundable_fee_charged",
        pl.Int64(),
        "Non-refundable resource fee charged (CPU, reads, writes, bandwidth), stroops.",
        nullable=True,
    ),
    Column(
        "refundable_fee_charged",
        pl.Int64(),
        "Refundable resource fee charged (rent, events, return value), stroops.",
        nullable=True,
    ),
    Column(
        "rent_fee_charged", pl.Int64(), "Part of the refundable fee spent on rent.", nullable=True
    ),
]


TABLES: dict[str, list[Column]] = {
    "raw_transactions": RAW_TRANSACTIONS,
    "soroban_transactions": SOROBAN_TRANSACTIONS,
}


def polars_schema(columns: list[Column]) -> pl.Schema:
    """Return a polars schema for a table definition."""
    return pl.Schema({c.name: c.dtype for c in columns})


def empty_frame(columns: list[Column]) -> pl.DataFrame:
    """An empty DataFrame with the right columns and types."""
    return pl.DataFrame(schema=polars_schema(columns))


def validate(df: pl.DataFrame, columns: list[Column]) -> list[str]:
    """Check a DataFrame against a table definition.

    Returns a list of human readable problems. An empty list means the frame
    matches: every column is present with the right type, there are no extra
    columns, and non-nullable columns hold no nulls.
    """
    problems: list[str] = []
    expected = {c.name: c for c in columns}

    for name, col in expected.items():
        if name not in df.columns:
            problems.append(f"missing column: {name}")
            continue
        actual = df.schema[name]
        if actual != col.dtype:
            problems.append(f"wrong type for {name}: expected {col.dtype}, got {actual}")
        if not col.nullable and df[name].null_count() > 0:
            problems.append(f"nulls in non-nullable column: {name}")

    for name in df.columns:
        if name not in expected:
            problems.append(f"unexpected column: {name}")

    return problems


TABLE_NOTES = {
    "raw_transactions": "Written by `feescope ingest`. One row per transaction as Stellar RPC "
    "returned it, Soroban or not.",
    "soroban_transactions": "Written by `feescope decode`. One row per Soroban transaction. "
    "Partitioned by `network` and `date` (UTC day of the ledger close).",
}


def render_markdown() -> str:
    """The text of docs/schema.md, generated from the table definitions above."""
    lines = [
        "# Dataset schema",
        "",
        "Generated from `src/feescope/schema.py` by `python scripts/gen_schema_docs.py`. "
        "Don't edit by hand.",
        "",
        "Fee amounts are in stroops (1 XLM = 10,000,000 stroops).",
    ]
    for table, columns in TABLES.items():
        lines += ["", f"## `{table}`", "", TABLE_NOTES[table], ""]
        lines += ["| Column | Type | Can be empty | Description |", "|---|---|---|---|"]
        for c in columns:
            lines.append(
                f"| `{c.name}` | {c.dtype} | {'yes' if c.nullable else 'no'} | {c.description} |"
            )
    return "\n".join(lines) + "\n"

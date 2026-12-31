"""Decode a folder of raw Parquet files into the soroban_transactions table.

Output layout::

    <out>/network=<name>/date=<YYYY-MM-DD>/part-00001.parquet

Decoding is idempotent: each partition holds every transaction once, so running
decode again over the same or overlapping raw data doesn't double anything.

Rows that fail to decode are collected, not fatal, unless ``strict`` is set:
one odd transaction shouldn't stop a day of data. Their hashes and reasons go
to ``<out>/_errors.parquet``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from feescope.decode.transaction import DecodeError, decode_transaction
from feescope.schema import SOROBAN_TRANSACTIONS, polars_schema, validate


@dataclass
class DecodeSummary:
    raw_rows: int = 0
    soroban_rows: int = 0
    skipped_classic: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)


def decode_frame(raw: pl.DataFrame, *, strict: bool = False) -> tuple[pl.DataFrame, DecodeSummary]:
    """Decode a raw_transactions DataFrame. Returns the decoded rows and a summary."""
    summary = DecodeSummary(raw_rows=raw.height)
    rows = []
    for record in raw.iter_rows(named=True):
        try:
            decoded = decode_transaction(record)
        except DecodeError as exc:
            if strict:
                raise
            summary.errors.append((record["tx_hash"], str(exc)))
            continue
        if decoded is None:
            summary.skipped_classic += 1
        else:
            rows.append(decoded)

    df = pl.DataFrame(rows, schema=polars_schema(SOROBAN_TRANSACTIONS))
    problems = validate(df, SOROBAN_TRANSACTIONS)
    if problems:
        raise ValueError("decoded rows don't match the schema: " + "; ".join(problems))
    summary.soroban_rows = df.height
    return df, summary


def _merge_partition(directory: Path, new_rows: pl.DataFrame) -> Path:
    """Merge new rows into one partition folder and return the file written.

    Rows already in the folder are kept, and a transaction that appears more
    than once (from decoding the same raw data twice, or from overlapping raw
    folders) is kept once, using the newest decode. The partition ends up as a
    single part file, so running decode again never doubles the data.
    """
    directory.mkdir(parents=True, exist_ok=True)
    existing = sorted(directory.glob("part-*.parquet"))
    frames = [pl.read_parquet(f) for f in existing] + [new_rows]
    merged = (
        pl.concat(frames, how="vertical")
        .unique(subset=["tx_hash"], keep="last", maintain_order=True)
        .sort("ledger", "tx_hash")
    )

    tmp = directory / "part-00001.parquet.tmp"
    merged.write_parquet(tmp)
    for f in existing:
        f.unlink()
    target = directory / "part-00001.parquet"
    tmp.replace(target)
    return target


def decode_directory(raw_dir: Path, out: Path, *, strict: bool = False) -> DecodeSummary:
    """Decode every raw Parquet file under raw_dir and write partitioned output."""
    raw_dir, out = Path(raw_dir), Path(out)
    files = sorted(raw_dir.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"no Parquet files under {raw_dir}")

    raw = pl.concat([pl.read_parquet(f) for f in files], how="vertical")
    df, summary = decode_frame(raw, strict=strict)

    df = df.with_columns(
        pl.from_epoch("created_at", time_unit="s").dt.date().cast(pl.Utf8).alias("_date")
    ).sort("ledger", "tx_hash")

    for (network, date), part in df.group_by("network", "_date", maintain_order=True):
        directory = out / f"network={network}" / f"date={date}"
        summary.files.append(_merge_partition(directory, part.drop("_date")))

    if summary.errors:
        out.mkdir(parents=True, exist_ok=True)
        pl.DataFrame(summary.errors, schema=["tx_hash", "reason"], orient="row").write_parquet(
            out / "_errors.parquet"
        )
    return summary

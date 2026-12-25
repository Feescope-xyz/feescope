"""Load the decoded soroban_transactions table with polars or DuckDB.

The table lives in Parquet files written by ``feescope decode``::

    <root>/network=<name>/date=<YYYY-MM-DD>/part-*.parquet

Both loaders read the network and date from the folder names, filter on them
before reading any file, and return the columns from ``schema.py`` plus
``date``.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import polars as pl

from feescope.schema import SOROBAN_TRANSACTIONS


def _check_root(root: Path) -> Path:
    root = Path(root)
    if not any(root.glob("network=*/date=*/*.parquet")):
        raise FileNotFoundError(
            f"no decoded data under {root}; run `feescope decode` first "
            "(expected network=<name>/date=<YYYY-MM-DD>/*.parquet)"
        )
    return root


def _as_date(value: str | dt.date | None) -> dt.date | None:
    if value is None or isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(value)


def load(
    root: str | Path = "data/tx",
    *,
    network: str | None = None,
    start: str | dt.date | None = None,
    end: str | dt.date | None = None,
    contract_id: str | None = None,
    function: str | None = None,
) -> pl.LazyFrame:
    """Return the decoded transactions as a polars LazyFrame.

    ``start`` and ``end`` are inclusive dates. Filters on network and date
    skip whole folders, so a narrow query stays fast as the dataset grows.
    """
    root = _check_root(Path(root))
    lf = pl.scan_parquet(
        root / "network=*" / "date=*" / "*.parquet",
        hive_partitioning=True,
        hive_schema={"network": pl.Utf8, "date": pl.Date},
    )
    start, end = _as_date(start), _as_date(end)
    if network is not None:
        lf = lf.filter(pl.col("network") == network)
    if start is not None:
        lf = lf.filter(pl.col("date") >= start)
    if end is not None:
        lf = lf.filter(pl.col("date") <= end)
    if contract_id is not None:
        lf = lf.filter(pl.col("contract_id") == contract_id)
    if function is not None:
        lf = lf.filter(pl.col("function") == function)

    columns = [c.name for c in SOROBAN_TRANSACTIONS] + ["date"]
    return lf.select(columns)


def connect(
    root: str | Path = "data/tx", *, connection: duckdb.DuckDBPyConnection | None = None
) -> duckdb.DuckDBPyConnection:
    """Return a DuckDB connection with a ``transactions`` view over the dataset.

    Example::

        con = feescope.connect("data/tx")
        con.sql("select function, median(fee_charged) from transactions group by 1")
    """
    root = _check_root(Path(root))
    con = connection or duckdb.connect()
    pattern = str(root / "network=*" / "date=*" / "*.parquet").replace("'", "''")
    con.execute(
        "create or replace view transactions as "
        f"select * from read_parquet('{pattern}', hive_partitioning = true, "
        "hive_types = {'network': VARCHAR, 'date': DATE})"
    )
    return con

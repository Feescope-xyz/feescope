"""Per contract function summaries of what calls cost.

This is the base the fee estimator builds on: for each contract function,
how many calls there were and the median and 90th percentile of the fee
charged, the resource fee and the main resources.
"""

from __future__ import annotations

import polars as pl

from feescope.checks import with_derived

GROUP_KEYS = ["network", "contract_id", "function"]


def summarize_functions(
    frame: pl.LazyFrame | pl.DataFrame,
    *,
    min_calls: int = 1,
    successful_only: bool = True,
) -> pl.DataFrame:
    """Return one row per (network, contract, function) with call counts and fee stats.

    Only ``invoke`` transactions count, since uploads and TTL extensions have
    no function. Failed calls are left out by default because they stop early
    and cost less, which would pull the medians down.
    """
    lf = with_derived(frame).filter(pl.col("kind") == "invoke")
    if successful_only:
        lf = lf.filter(pl.col("successful"))

    def stats(column: str) -> list[pl.Expr]:
        col = pl.col(column)
        return [
            col.median().alias(f"{column}_p50"),
            col.quantile(0.9, interpolation="nearest").alias(f"{column}_p90"),
        ]

    return (
        lf.group_by(GROUP_KEYS)
        .agg(
            pl.len().alias("calls"),
            *stats("fee_charged"),
            *stats("resource_fee_charged"),
            *stats("instructions"),
            *stats("read_bytes"),
            *stats("write_bytes"),
            pl.col("rent_fee_charged").sum().alias("rent_fee_total"),
            (pl.col("resource_fee_refund").sum() / pl.col("declared_resource_fee").sum()).alias(
                "refund_share"
            ),
        )
        .filter(pl.col("calls") >= min_calls)
        .sort(["calls", "contract_id", "function"], descending=[True, False, False])
        .collect()
    )

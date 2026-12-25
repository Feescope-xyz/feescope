"""Fee rules every decoded row should meet, and the columns derived from them.

These catch decoding bugs and odd data before it reaches a report. The rules
are explained in plain words in docs/fees.md.
"""

from __future__ import annotations

import polars as pl

RESOURCE_CHARGED = pl.col("non_refundable_fee_charged") + pl.col("refundable_fee_charged")

RULES: dict[str, pl.Expr] = {
    "fees are not negative": pl.min_horizontal(
        "fee_charged",
        "declared_resource_fee",
        "non_refundable_fee_charged",
        "refundable_fee_charged",
        "rent_fee_charged",
    )
    >= 0,
    "fee charged is within the fee ceiling": pl.col("fee_charged") <= pl.col("max_fee"),
    "resource fee charged is within what was declared": RESOURCE_CHARGED
    <= pl.col("declared_resource_fee"),
    "fee charged covers the resource fee charged": pl.col("fee_charged") >= RESOURCE_CHARGED,
    "rent is part of the refundable fee": pl.col("rent_fee_charged")
    <= pl.col("refundable_fee_charged"),
}


def with_derived(frame: pl.LazyFrame | pl.DataFrame) -> pl.LazyFrame:
    """Add the fee columns that follow from the stored ones.

    - ``resource_fee_charged``: non-refundable plus refundable.
    - ``inclusion_fee_charged``: what's left of the fee once resources are paid.
    - ``resource_fee_refund``: declared resource fee minus what was charged.
    """
    return frame.lazy().with_columns(
        RESOURCE_CHARGED.alias("resource_fee_charged"),
        (pl.col("fee_charged") - RESOURCE_CHARGED).alias("inclusion_fee_charged"),
        (pl.col("declared_resource_fee") - RESOURCE_CHARGED).alias("resource_fee_refund"),
    )


def check_fee_rules(frame: pl.LazyFrame | pl.DataFrame) -> pl.DataFrame:
    """Return one row per broken rule per transaction: tx_hash and rule.

    Rows without a fee split (no meta) are only checked against the rules
    that don't need it. An empty result means every row passes.
    """
    lf = frame.lazy()
    broken = [
        lf.filter(expr.not_()).select("tx_hash", pl.lit(name).alias("rule"))
        for name, expr in RULES.items()
    ]
    return pl.concat(broken).collect()

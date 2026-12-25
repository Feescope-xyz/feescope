import polars as pl
import pytest

from feescope.checks import RULES, check_fee_rules, with_derived
from feescope.decode import decode_frame
from feescope.schema import RAW_TRANSACTIONS, polars_schema
from tests import xdr_fixtures as fx


def decoded(*rows) -> pl.DataFrame:
    df, _ = decode_frame(pl.DataFrame(list(rows), schema=polars_schema(RAW_TRANSACTIONS)))
    return df


ALL_FIXTURES = [
    fx.invoke_call(),
    fx.invoke_call(success=False),
    fx.invoke_call(meta_version=3),
    fx.fee_bumped_call(),
    fx.upload_wasm(),
    fx.extend_ttl(),
]


def test_every_fixture_meets_every_rule():
    assert check_fee_rules(decoded(*ALL_FIXTURES)).height == 0


def test_derived_columns():
    fees = fx.Fees()
    row = with_derived(decoded(fx.invoke_call(fees))).collect().row(0, named=True)
    assert row["resource_fee_charged"] == fees.non_refundable + fees.refundable
    assert row["inclusion_fee_charged"] == fees.inclusion_bid
    assert row["resource_fee_refund"] == fees.declared_resource_fee - row["resource_fee_charged"]


@pytest.mark.parametrize(
    ("fees", "rule"),
    [
        (fx.Fees(rent=25_000), "rent is part of the refundable fee"),
        (fx.Fees(fee_charged=60_000), "fee charged covers the resource fee charged"),
        (
            fx.Fees(non_refundable=80_000, fee_charged=100_100),
            "resource fee charged is within what was declared",
        ),
        (fx.Fees(fee_charged=200_000), "fee charged is within the fee ceiling"),
    ],
)
def test_broken_rules_are_reported(fees, rule):
    raw = fx.invoke_call(fees)
    result = check_fee_rules(decoded(raw))
    assert result.filter(pl.col("rule") == rule)["tx_hash"].to_list() == [raw["tx_hash"]]


def test_rows_without_meta_are_not_flagged():
    raw = fx.invoke_call()
    raw["result_meta_xdr"] = None
    assert check_fee_rules(decoded(raw)).height == 0


def test_rule_names_are_documented():
    text = open("docs/fees.md").read()
    for name in RULES:
        assert name in text, f"docs/fees.md should explain: {name}"

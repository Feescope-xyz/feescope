import polars as pl
import pytest

from feescope.decode import decode_frame
from feescope.schema import RAW_TRANSACTIONS, polars_schema
from feescope.summary import summarize_functions
from tests import xdr_fixtures as fx


def decoded(rows) -> pl.DataFrame:
    df, _ = decode_frame(pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS)))
    return df


@pytest.fixture
def calls() -> pl.DataFrame:
    rows = []
    for i, fee in enumerate([70_100, 72_100, 74_100, 76_100, 200_100]):
        f = fx.Fees(fee_charged=fee, non_refundable=fee - 20_100, declared_resource_fee=210_000)
        rows.append(fx.invoke_call(f, function="transfer", ledger=1000 + i))
    rows.append(fx.invoke_call(function="mint", ledger=1010))
    rows.append(fx.invoke_call(function="mint", ledger=1011, success=False))
    rows.append(fx.extend_ttl(ledger=1012))
    return decoded(rows)


def test_one_row_per_function_sorted_by_calls(calls):
    out = summarize_functions(calls)
    assert out.select("function", "calls").rows() == [("transfer", 5), ("mint", 1)]


def test_median_and_p90(calls):
    row = summarize_functions(calls).row(0, named=True)
    assert row["fee_charged_p50"] == 74_100
    assert row["fee_charged_p90"] == 200_100
    assert row["resource_fee_charged_p50"] == 74_000


def test_failed_calls_only_when_asked(calls):
    with_failed = summarize_functions(calls, successful_only=False)
    mint = with_failed.filter(pl.col("function") == "mint").row(0, named=True)
    assert mint["calls"] == 2


def test_min_calls_drops_rare_functions(calls):
    assert summarize_functions(calls, min_calls=2)["function"].to_list() == ["transfer"]


def test_rent_and_refund_share(calls):
    mint = summarize_functions(calls).filter(pl.col("function") == "mint").row(0, named=True)
    fees = fx.Fees()
    assert mint["rent_fee_total"] == fees.rent
    expected = (fees.declared_resource_fee - fees.non_refundable - fees.refundable) / (
        fees.declared_resource_fee
    )
    assert mint["refund_share"] == pytest.approx(expected)

import polars as pl
import pytest

from feescope.decode import DecodeError, decode_transaction
from feescope.schema import SOROBAN_TRANSACTIONS, validate
from tests import xdr_fixtures as fx


def test_plain_call():
    fees = fx.Fees()
    row = decode_transaction(fx.invoke_call(fees))

    assert row["kind"] == "invoke"
    assert row["contract_id"] == fx.CONTRACT_ID
    assert row["function"] == "transfer"
    assert row["successful"] is True
    assert row["fee_bump"] is False
    assert row["fee_charged"] == fees.fee_charged
    assert row["declared_resource_fee"] == fees.declared_resource_fee
    assert row["max_fee"] == fees.declared_resource_fee + fees.inclusion_bid
    assert row["instructions"] == fees.instructions
    assert row["read_bytes"] == fees.read_bytes
    assert row["write_bytes"] == fees.write_bytes
    assert row["footprint_read_entries"] == 1
    assert row["footprint_write_entries"] == 1
    assert row["non_refundable_fee_charged"] == fees.non_refundable
    assert row["refundable_fee_charged"] == fees.refundable
    assert row["rent_fee_charged"] == fees.rent
    assert row["tx_size_bytes"] > 0


def test_fee_bump_uses_outer_fee_ceiling():
    row = decode_transaction(fx.fee_bumped_call(outer_base_fee=1_000))

    assert row["fee_bump"] is True
    assert row["function"] == "swap"
    # The outer fee covers the inner fee plus one extra operation's worth of
    # inclusion fee, so it must be above what the inner transaction declared.
    assert row["max_fee"] > fx.Fees().declared_resource_fee + fx.Fees().inclusion_bid


def test_failed_call_still_reports_fees():
    row = decode_transaction(fx.invoke_call(success=False))
    assert row["successful"] is False
    assert row["fee_charged"] == fx.Fees().fee_charged


@pytest.mark.parametrize("version", [3, 4])
def test_meta_versions_3_and_4(version):
    row = decode_transaction(fx.invoke_call(meta_version=version))
    assert row["rent_fee_charged"] == fx.Fees().rent


def test_missing_meta_leaves_fee_split_empty():
    raw = fx.invoke_call()
    raw["result_meta_xdr"] = None
    row = decode_transaction(raw)
    assert row["non_refundable_fee_charged"] is None
    assert row["refundable_fee_charged"] is None
    assert row["rent_fee_charged"] is None
    assert row["fee_charged"] == fx.Fees().fee_charged


@pytest.mark.parametrize(
    ("builder", "kind"), [(fx.upload_wasm, "upload"), (fx.extend_ttl, "extend")]
)
def test_non_invoke_kinds_have_no_function(builder, kind):
    row = decode_transaction(builder())
    assert row["kind"] == kind
    assert row["contract_id"] is None
    assert row["function"] is None


def test_classic_transactions_are_skipped():
    assert decode_transaction(fx.classic_payment()) is None


def test_bad_envelope_names_the_transaction():
    raw = fx.invoke_call()
    raw["envelope_xdr"] = "bm90IHhkcg=="
    with pytest.raises(DecodeError, match=raw["tx_hash"]):
        decode_transaction(raw)


def test_decoded_rows_match_the_schema():
    rows = [
        decode_transaction(r)
        for r in (fx.invoke_call(), fx.fee_bumped_call(), fx.upload_wasm(), fx.extend_ttl())
    ]
    df = pl.DataFrame(rows, schema={c.name: c.dtype for c in SOROBAN_TRANSACTIONS})
    assert validate(df, SOROBAN_TRANSACTIONS) == []

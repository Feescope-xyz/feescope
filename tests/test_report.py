import datetime as dt

import polars as pl

from feescope.decode import decode_directory
from feescope.report import build_report
from feescope.schema import RAW_TRANSACTIONS, polars_schema
from tests import xdr_fixtures as fx


def make_data(tmp_path, rows):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS)).write_parquet(
        raw_dir / "part-00001.parquet"
    )
    decode_directory(raw_dir, tmp_path / "tx")
    return tmp_path / "tx"


def test_report_lists_functions_with_fees_in_xlm(tmp_path):
    data = make_data(
        tmp_path,
        [fx.invoke_call(ledger=1000), fx.invoke_call(ledger=1001), fx.extend_ttl(ledger=1002)],
    )
    index = build_report(data, tmp_path / "site", now=dt.datetime(2026, 12, 26, 8, 0))
    page = index.read_text()

    assert "<code>transfer</code>" in page
    assert fx.CONTRACT_ID in page
    assert "0.00701" in page  # 70,100 stroops
    assert "3 Soroban transactions" in page
    assert "up to ledger 1,002" in page
    assert "Built 2026-12-26 08:00 UTC" in page


def test_report_escapes_function_names(tmp_path):
    data = make_data(tmp_path, [fx.invoke_call(function="<b>x</b>")])
    page = build_report(data, tmp_path / "site").read_text()
    assert "<b>x</b>" not in page
    assert "&lt;b&gt;x&lt;/b&gt;" in page


def test_report_with_no_contract_calls(tmp_path):
    data = make_data(tmp_path, [fx.extend_ttl()])
    page = build_report(data, tmp_path / "site").read_text()
    assert "No successful contract calls" in page

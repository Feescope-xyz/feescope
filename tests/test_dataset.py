import datetime as dt

import polars as pl
import pytest

import feescope
from feescope.decode import decode_directory
from feescope.schema import RAW_TRANSACTIONS, polars_schema
from tests import xdr_fixtures as fx

DAY = 86_400


@pytest.fixture
def dataset(tmp_path):
    """Two days of testnet data and one day of mainnet data, decoded."""
    rows = [
        fx.invoke_call(function="transfer", ledger=1000),
        fx.invoke_call(function="transfer", ledger=1001, fees=fx.Fees(fee_charged=80_100)),
        fx.invoke_call(function="mint", ledger=1002),
        fx.extend_ttl(ledger=1003),
    ]
    rows[3]["created_at"] += DAY
    mainnet = fx.fee_bumped_call(ledger=2000)
    mainnet["network"] = "mainnet"

    for network, group in (("testnet", rows), ("mainnet", [mainnet])):
        raw_dir = tmp_path / "raw" / f"network={network}"
        raw_dir.mkdir(parents=True)
        pl.DataFrame(group, schema=polars_schema(RAW_TRANSACTIONS)).write_parquet(
            raw_dir / "part-00001.parquet"
        )
    decode_directory(tmp_path / "raw", tmp_path / "tx")
    return tmp_path / "tx"


def first_date(root):
    return min(dt.date.fromisoformat(p.name[5:]) for p in root.glob("network=*/date=*"))


def test_load_returns_every_row_with_network_and_date(dataset):
    df = feescope.load(dataset).collect()
    assert df.height == 5
    assert set(df["network"]) == {"testnet", "mainnet"}
    assert df.schema["date"] == pl.Date


def test_load_filters(dataset):
    day1 = first_date(dataset)
    assert feescope.load(dataset, network="mainnet").collect().height == 1
    assert feescope.load(dataset, network="testnet", start=day1, end=day1).collect().height == 3
    # the mainnet row falls on day 1 too
    assert feescope.load(dataset, end=day1.isoformat()).collect().height == 4
    assert feescope.load(dataset, function="transfer").collect().height == 2
    assert feescope.load(dataset, contract_id=fx.CONTRACT_ID).collect().height == 4


def test_duckdb_view_matches_polars(dataset):
    con = feescope.connect(dataset)
    rows = con.sql(
        "select function, count(*) as calls, median(fee_charged) as median_fee "
        "from transactions where kind = 'invoke' and network = 'testnet' "
        "group by function order by function"
    ).fetchall()
    assert rows == [("mint", 1, 70_100.0), ("transfer", 2, 75_100.0)]


def test_missing_dataset_has_a_helpful_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="feescope decode"):
        feescope.load(tmp_path)
    with pytest.raises(FileNotFoundError):
        feescope.connect(tmp_path)

import polars as pl
import pytest

from feescope.decode import DecodeError, decode_directory, decode_frame
from feescope.schema import RAW_TRANSACTIONS, SOROBAN_TRANSACTIONS, polars_schema, validate
from tests import xdr_fixtures as fx

DAY = 86_400


def raw_frame(rows: list[dict]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS))


def sample_rows() -> list[dict]:
    rows = [fx.invoke_call(), fx.fee_bumped_call(), fx.extend_ttl(), fx.classic_payment()]
    rows[2]["created_at"] += DAY  # put one row on the next day
    return rows


def test_decode_frame_skips_classic_and_counts():
    df, summary = decode_frame(raw_frame(sample_rows()))
    assert summary.raw_rows == 4
    assert summary.soroban_rows == df.height == 3
    assert summary.skipped_classic == 1
    assert summary.errors == []


def test_bad_rows_are_collected_unless_strict():
    rows = sample_rows()
    rows[0]["envelope_xdr"] = "bm90IHhkcg=="

    df, summary = decode_frame(raw_frame(rows))
    assert df.height == 2
    assert [h for h, _ in summary.errors] == [rows[0]["tx_hash"]]

    with pytest.raises(DecodeError):
        decode_frame(raw_frame(rows), strict=True)


def test_decode_directory_partitions_by_network_and_date(tmp_path):
    raw_dir = tmp_path / "raw" / "network=testnet"
    raw_dir.mkdir(parents=True)
    raw_frame(sample_rows()).write_parquet(raw_dir / "part-00001.parquet")

    summary = decode_directory(tmp_path / "raw", tmp_path / "tx")

    dates = sorted(p.parent.name for p in summary.files)
    assert len(dates) == 2 and dates[0] < dates[1]
    assert all(p.parent.parent.name == "network=testnet" for p in summary.files)

    df = pl.read_parquet(tmp_path / "tx" / "**" / "*.parquet", hive_partitioning=False)
    assert df.height == 3
    assert validate(df, SOROBAN_TRANSACTIONS) == []
    assert not (tmp_path / "tx" / "_errors.parquet").exists()


def test_decode_directory_writes_errors_file(tmp_path):
    rows = sample_rows()
    rows[1]["result_xdr"] = "bm90IHhkcg=="
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw_frame(rows).write_parquet(raw_dir / "part-00001.parquet")

    decode_directory(raw_dir, tmp_path / "tx")
    errors = pl.read_parquet(tmp_path / "tx" / "_errors.parquet")
    assert errors["tx_hash"].to_list() == [rows[1]["tx_hash"]]


def test_empty_input_folder_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        decode_directory(tmp_path, tmp_path / "tx")


def test_decoding_twice_does_not_duplicate_rows(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw_frame(sample_rows()).write_parquet(raw_dir / "part-00001.parquet")

    decode_directory(raw_dir, tmp_path / "tx")
    decode_directory(raw_dir, tmp_path / "tx")

    df = pl.read_parquet(tmp_path / "tx" / "**" / "*.parquet", hive_partitioning=False)
    assert df.height == 3
    assert df["tx_hash"].n_unique() == 3
    assert all(len(list(d.glob("*.parquet"))) == 1 for d in (tmp_path / "tx").glob("*/*"))


def test_overlapping_raw_folders_keep_each_transaction_once(tmp_path):
    shared = fx.invoke_call(ledger=1000)
    for name, rows in (("a", [shared, fx.invoke_call(ledger=1001)]), ("b", [shared])):
        folder = tmp_path / "raw" / name
        folder.mkdir(parents=True)
        raw_frame(rows).write_parquet(folder / "part-00001.parquet")

    decode_directory(tmp_path / "raw", tmp_path / "tx")

    df = pl.read_parquet(tmp_path / "tx" / "**" / "*.parquet", hive_partitioning=False)
    assert df["tx_hash"].n_unique() == df.height == 2


def test_a_later_decode_adds_new_rows_to_the_same_day(tmp_path):
    first, second = tmp_path / "raw1", tmp_path / "raw2"
    first.mkdir()
    second.mkdir()
    raw_frame([fx.invoke_call(ledger=1000)]).write_parquet(first / "part-00001.parquet")
    raw_frame([fx.invoke_call(ledger=1001)]).write_parquet(second / "part-00001.parquet")

    decode_directory(first, tmp_path / "tx")
    decode_directory(second, tmp_path / "tx")

    df = pl.read_parquet(tmp_path / "tx" / "**" / "*.parquet", hive_partitioning=False)
    assert sorted(df["ledger"].to_list()) == [1000, 1001]

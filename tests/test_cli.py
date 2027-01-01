import polars as pl
from typer.testing import CliRunner

import feescope.cli as cli
from feescope.ingest import RpcClient
from tests.fake_rpc import FakeChain

runner = CliRunner()


def patch_client(monkeypatch, chain: FakeChain) -> None:
    def fake_client(url: str, **kwargs) -> RpcClient:
        return RpcClient(url, transport=chain.transport(), sleep=lambda s: None)

    monkeypatch.setattr(cli, "RpcClient", fake_client)


def test_version():
    result = runner.invoke(cli.app, ["version"])
    assert result.exit_code == 0
    assert result.output.strip() == cli.__version__


def test_ingest_defaults_to_latest_ledger(monkeypatch, tmp_path):
    chain = FakeChain(oldest=10, latest=20, txs_per_ledger=2)
    patch_client(monkeypatch, chain)

    result = runner.invoke(
        cli.app,
        [
            "ingest",
            "--rpc-url",
            "https://rpc.invalid",
            "--from-ledger",
            "15",
            "--out",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    assert "12 transactions" in result.output
    df = pl.read_parquet(tmp_path / "network=testnet" / "*.parquet")
    assert df["ledger"].max() == 20


def test_ingest_out_of_range_suggests_oldest_ledger(monkeypatch, tmp_path):
    patch_client(monkeypatch, FakeChain(oldest=500, latest=600))

    result = runner.invoke(
        cli.app,
        [
            "ingest",
            "--rpc-url",
            "https://rpc.invalid",
            "--from-ledger",
            "1",
            "--to-ledger",
            "550",
            "--out",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 2
    assert "--from-ledger 500" in result.output


def test_decode_command(tmp_path):
    from feescope.schema import RAW_TRANSACTIONS, polars_schema
    from tests import xdr_fixtures as fx

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    rows = [fx.invoke_call(), fx.classic_payment()]
    pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS)).write_parquet(
        raw_dir / "part-00001.parquet"
    )

    result = runner.invoke(cli.app, ["decode", str(raw_dir), "--out", str(tmp_path / "tx")])

    assert result.exit_code == 0, result.output
    assert "1 Soroban transactions from 2 raw rows (1 classic skipped)" in result.output


def test_decode_command_with_no_input(tmp_path):
    result = runner.invoke(cli.app, ["decode", str(tmp_path)])
    assert result.exit_code == 1
    assert "no Parquet files" in result.output


def decoded_folder(tmp_path):
    from feescope.decode import decode_directory
    from feescope.schema import RAW_TRANSACTIONS, polars_schema
    from tests import xdr_fixtures as fx

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    rows = [fx.invoke_call(ledger=1000), fx.invoke_call(ledger=1001), fx.extend_ttl()]
    pl.DataFrame(rows, schema=polars_schema(RAW_TRANSACTIONS)).write_parquet(
        raw_dir / "part-00001.parquet"
    )
    decode_directory(raw_dir, tmp_path / "tx")
    return tmp_path / "tx"


def test_summarize_command_prints_and_writes(tmp_path):
    data = decoded_folder(tmp_path)
    out = tmp_path / "summary.csv"

    result = runner.invoke(cli.app, ["summarize", str(data), "--out", str(out)])

    assert result.exit_code == 0, result.output
    assert "transfer" in result.output
    assert "1 functions" in result.output
    assert pl.read_csv(out)["calls"].to_list() == [2]


def test_summarize_command_empty_selection(tmp_path):
    data = decoded_folder(tmp_path)
    result = runner.invoke(cli.app, ["summarize", str(data), "--network", "mainnet"])
    assert result.exit_code == 0
    assert "No successful contract calls" in result.output


def test_report_command(tmp_path):
    data = decoded_folder(tmp_path)
    result = runner.invoke(cli.app, ["report", str(data), "--out", str(tmp_path / "site")])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "site" / "index.html").exists()


def test_ingest_with_a_wrong_url_prints_an_error_not_a_traceback(monkeypatch, tmp_path):
    import httpx

    def wrong_url_client(url: str, **kwargs) -> RpcClient:
        return RpcClient(url, transport=httpx.MockTransport(lambda r: httpx.Response(404)))

    monkeypatch.setattr(cli, "RpcClient", wrong_url_client)
    result = runner.invoke(
        cli.app,
        [
            "ingest",
            "--rpc-url",
            "https://rpc.invalid",
            "--from-ledger",
            "1",
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "HTTP 404" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)

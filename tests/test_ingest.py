import json

import polars as pl
import pytest

from feescope.ingest import RpcClient, run_ingest
from feescope.schema import RAW_TRANSACTIONS, validate
from tests.fake_rpc import FakeChain


def client_for(chain: FakeChain) -> RpcClient:
    return RpcClient("https://rpc.invalid", transport=chain.transport(), sleep=lambda s: None)


def read_all(out, network="testnet") -> pl.DataFrame:
    return pl.read_parquet(out / f"network={network}" / "*.parquet")


def test_ingests_exactly_the_requested_range(tmp_path):
    chain = FakeChain(oldest=100, latest=200, txs_per_ledger=3)
    result = run_ingest(
        client_for(chain),
        network="testnet",
        from_ledger=120,
        to_ledger=140,
        out=tmp_path,
        page_limit=7,
        rows_per_file=20,
    )

    df = read_all(tmp_path)
    assert result.state.complete
    assert df["ledger"].min() == 120 and df["ledger"].max() == 140
    assert df.height == 21 * 3 == result.state.rows_written
    assert df["tx_hash"].n_unique() == df.height
    assert validate(df, RAW_TRANSACTIONS) == []
    assert len(result.state.files) > 1


def test_stops_and_resumes_when_server_is_behind(tmp_path):
    chain = FakeChain(oldest=100, latest=130, txs_per_ledger=2)
    first = run_ingest(
        client_for(chain),
        network="testnet",
        from_ledger=110,
        to_ledger=150,
        out=tmp_path,
        page_limit=5,
    )
    assert not first.state.complete
    assert "caught up with the server at ledger 130" in first.reason
    assert read_all(tmp_path)["ledger"].max() == 130

    chain.latest = 160
    second = run_ingest(
        client_for(chain),
        network="testnet",
        from_ledger=110,
        to_ledger=150,
        out=tmp_path,
        page_limit=5,
    )
    df = read_all(tmp_path)
    assert second.state.complete
    assert df["tx_hash"].n_unique() == df.height == 41 * 2
    assert df["ledger"].max() == 150


def test_resume_after_interruption_does_not_duplicate(tmp_path):
    chain = FakeChain(oldest=1, latest=100, txs_per_ledger=2)

    class Interrupt(Exception):
        pass

    pages_seen = {"n": 0}
    real_handle = chain.handle

    def handle_then_crash(request):
        pages_seen["n"] += 1
        if pages_seen["n"] == 6:
            raise Interrupt()
        return real_handle(request)

    crashing = RpcClient(
        "https://rpc.invalid",
        transport=__import__("httpx").MockTransport(handle_then_crash),
        sleep=lambda s: None,
    )
    with pytest.raises(Interrupt):
        run_ingest(
            crashing,
            network="testnet",
            from_ledger=10,
            to_ledger=60,
            out=tmp_path,
            page_limit=10,
            rows_per_file=10,
        )

    state = json.loads((tmp_path / "network=testnet" / "_state.json").read_text())
    assert state["rows_written"] > 0 and not state["complete"]

    result = run_ingest(
        client_for(chain),
        network="testnet",
        from_ledger=10,
        to_ledger=60,
        out=tmp_path,
        page_limit=10,
        rows_per_file=10,
    )
    df = read_all(tmp_path)
    assert result.state.complete
    assert df["tx_hash"].n_unique() == df.height == 51 * 2


def test_refuses_a_state_file_from_another_run(tmp_path):
    chain = FakeChain(oldest=1, latest=50)
    run_ingest(client_for(chain), network="testnet", from_ledger=1, to_ledger=10, out=tmp_path)
    with pytest.raises(ValueError, match="different run"):
        run_ingest(client_for(chain), network="testnet", from_ledger=5, to_ledger=10, out=tmp_path)


def test_a_finished_run_is_not_fetched_again(tmp_path):
    chain = FakeChain(oldest=1, latest=50)
    run_ingest(client_for(chain), network="testnet", from_ledger=1, to_ledger=10, out=tmp_path)
    before = len(chain.requests)
    result = run_ingest(
        client_for(chain), network="testnet", from_ledger=1, to_ledger=10, out=tmp_path
    )
    assert result.reason == "already complete"
    assert len(chain.requests) == before


def test_rejects_backwards_range(tmp_path):
    with pytest.raises(ValueError):
        run_ingest(
            client_for(FakeChain(oldest=1, latest=5)),
            network="testnet",
            from_ledger=5,
            to_ledger=1,
            out=tmp_path,
        )

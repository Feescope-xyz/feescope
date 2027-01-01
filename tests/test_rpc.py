import httpx
import pytest

from feescope.ingest.rpc import LedgerOutOfRange, RpcClient, RpcError
from tests.fake_rpc import FakeChain


def make_client(chain: FakeChain, **kwargs) -> tuple[RpcClient, list[float]]:
    sleeps: list[float] = []
    client = RpcClient(
        "https://rpc.invalid", transport=chain.transport(), sleep=sleeps.append, **kwargs
    )
    return client, sleeps


def test_latest_ledger():
    client, _ = make_client(FakeChain(oldest=100, latest=150))
    assert client.latest_ledger() == 150


def test_first_page_uses_start_ledger_and_later_pages_use_cursor():
    chain = FakeChain(oldest=100, latest=110, txs_per_ledger=3)
    client, _ = make_client(chain)

    pages = list(client.iter_pages(105, limit=4))
    hashes = [t["txHash"] for p in pages for t in p.transactions]

    assert chain.requests[0]["params"]["startLedger"] == 105
    assert "startLedger" not in chain.requests[1]["params"]
    assert "cursor" in chain.requests[1]["params"]["pagination"]
    assert len(hashes) == len(set(hashes)) == 6 * 3
    assert pages[0].oldest_ledger == 100 and pages[0].latest_ledger == 110


def test_retries_rate_limits_with_backoff():
    chain = FakeChain(oldest=1, latest=2, fail_first=3)
    client, sleeps = make_client(chain, backoff=0.5)

    assert client.latest_ledger() == 2
    assert sleeps == [0.5, 1.0, 2.0]


def test_gives_up_after_max_retries():
    chain = FakeChain(oldest=1, latest=2, fail_first=10, fail_status=503)
    client, sleeps = make_client(chain, max_retries=2)

    with pytest.raises(RpcError, match="giving up after 3 tries"):
        client.latest_ledger()
    assert len(sleeps) == 2


def test_retries_timeouts():
    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"sequence": 7}})

    client = RpcClient(
        "https://rpc.invalid", transport=httpx.MockTransport(flaky), sleep=lambda s: None
    )
    assert client.latest_ledger() == 7


def test_start_ledger_out_of_range_reports_bounds():
    client, _ = make_client(FakeChain(oldest=100, latest=150))

    with pytest.raises(LedgerOutOfRange) as err:
        client.get_transactions(start_ledger=10)
    assert (err.value.oldest, err.value.latest) == (100, 150)


def test_json_rpc_errors_are_raised():
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "boom"}}
        )

    client = RpcClient("https://rpc.invalid", transport=httpx.MockTransport(broken))
    with pytest.raises(RpcError, match="boom") as err:
        client.latest_ledger()
    assert err.value.code == -32603


def test_start_ledger_and_cursor_are_exclusive():
    client, _ = make_client(FakeChain(oldest=1, latest=2))
    with pytest.raises(ValueError):
        client.get_transactions()
    with pytest.raises(ValueError):
        client.get_transactions(start_ledger=1, cursor="1:1")


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_http_errors_become_rpc_errors(status):
    client = RpcClient(
        "https://rpc.invalid",
        transport=httpx.MockTransport(lambda r: httpx.Response(status, text="nope")),
    )
    with pytest.raises(RpcError, match=f"HTTP {status}") as err:
        client.latest_ledger()
    assert err.value.code == status


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, text="<html>not an RPC server</html>"),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, json={"jsonrpc": "2.0", "id": 1}),
    ],
)
def test_replies_that_are_not_json_rpc_become_rpc_errors(reply):
    client = RpcClient("https://rpc.invalid", transport=httpx.MockTransport(lambda r: reply))
    with pytest.raises(RpcError):
        client.latest_ledger()

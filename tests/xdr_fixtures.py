"""Build realistic Soroban transactions as XDR, for decoder tests.

Everything here is generated with stellar-sdk from fixed keys, so the
fixtures are deterministic and need no network. The ledger number doubles as
the source account's sequence number, so fixtures on different ledgers have
different transaction hashes, as real transactions do. Each builder returns a dict
shaped like a ``raw_transactions`` row.
"""

from __future__ import annotations

from dataclasses import dataclass

from stellar_sdk import (
    Account,
    Asset,
    Keypair,
    Network,
    SorobanDataBuilder,
    TransactionBuilder,
    scval,
    xdr,
)

PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE
SOURCE = Keypair.from_raw_ed25519_seed(bytes(range(32)))
FEE_PAYER = Keypair.from_raw_ed25519_seed(bytes(range(1, 33)))
CONTRACT_ID = "CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC"
TOKEN_HOLDER = Keypair.from_raw_ed25519_seed(bytes(range(2, 34))).public_key


@dataclass(frozen=True)
class Fees:
    """The fee numbers a fixture is built with, so tests can assert on them."""

    inclusion_bid: int = 100
    declared_resource_fee: int = 90_000
    fee_charged: int = 70_100
    non_refundable: int = 50_000
    refundable: int = 20_000
    rent: int = 15_000
    instructions: int = 2_500_000
    read_bytes: int = 3_000
    write_bytes: int = 400


DEFAULT_FEES = Fees()


def _soroban_data(fees: Fees) -> xdr.SorobanTransactionData:
    contract_key = xdr.LedgerKey(
        type=xdr.LedgerEntryType.CONTRACT_DATA,
        contract_data=xdr.LedgerKeyContractData(
            contract=scval.to_address(CONTRACT_ID).address,
            key=scval.to_symbol("Balance"),
            durability=xdr.ContractDataDurability.PERSISTENT,
        ),
    )
    instance_key = xdr.LedgerKey(
        type=xdr.LedgerEntryType.CONTRACT_DATA,
        contract_data=xdr.LedgerKeyContractData(
            contract=scval.to_address(CONTRACT_ID).address,
            key=xdr.SCVal(type=xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
            durability=xdr.ContractDataDurability.PERSISTENT,
        ),
    )
    return (
        SorobanDataBuilder()
        .set_resources(fees.instructions, fees.read_bytes, fees.write_bytes)
        .set_resource_fee(fees.declared_resource_fee)
        .set_read_only([instance_key])
        .set_read_write([contract_key])
        .build()
    )


def _builder(fees: Fees, sequence: int = 1) -> TransactionBuilder:
    return TransactionBuilder(
        Account(SOURCE.public_key, sequence), PASSPHRASE, base_fee=fees.inclusion_bid
    ).set_timeout(300)


def _meta(fees: Fees, version: int = 4) -> str:
    ext = xdr.SorobanTransactionMetaExt(
        v=1,
        v1=xdr.SorobanTransactionMetaExtV1(
            ext=xdr.ExtensionPoint(0),
            total_non_refundable_resource_fee_charged=xdr.Int64(fees.non_refundable),
            total_refundable_resource_fee_charged=xdr.Int64(fees.refundable),
            rent_fee_charged=xdr.Int64(fees.rent),
        ),
    )
    empty = xdr.LedgerEntryChanges([])
    if version == 4:
        body = xdr.TransactionMetaV4(
            ext=xdr.ExtensionPoint(0),
            tx_changes_before=empty,
            operations=[],
            tx_changes_after=empty,
            soroban_meta=xdr.SorobanTransactionMetaV2(ext=ext, return_value=scval.to_void()),
            events=[],
            diagnostic_events=[],
        )
        return xdr.TransactionMeta(v=4, v4=body).to_xdr()
    body = xdr.TransactionMetaV3(
        ext=xdr.ExtensionPoint(0),
        tx_changes_before=empty,
        operations=[],
        tx_changes_after=empty,
        soroban_meta=xdr.SorobanTransactionMeta(
            ext=ext, events=[], return_value=scval.to_void(), diagnostic_events=[]
        ),
    )
    return xdr.TransactionMeta(v=3, v3=body).to_xdr()


def _op_result(op_type: xdr.OperationType) -> xdr.OperationResult:
    if op_type == xdr.OperationType.INVOKE_HOST_FUNCTION:
        tr = xdr.OperationResultTr(
            type=op_type,
            invoke_host_function_result=xdr.InvokeHostFunctionResult(
                code=xdr.InvokeHostFunctionResultCode.INVOKE_HOST_FUNCTION_SUCCESS,
                success=xdr.Hash(bytes(32)),
            ),
        )
    elif op_type == xdr.OperationType.EXTEND_FOOTPRINT_TTL:
        tr = xdr.OperationResultTr(
            type=op_type,
            extend_footprint_ttl_result=xdr.ExtendFootprintTTLResult(
                code=xdr.ExtendFootprintTTLResultCode.EXTEND_FOOTPRINT_TTL_SUCCESS
            ),
        )
    else:
        raise ValueError(op_type)
    return xdr.OperationResult(code=xdr.OperationResultCode.opINNER, tr=tr)


def _result(fees: Fees, op_type: xdr.OperationType, *, success: bool, fee_bump: bool) -> str:
    code = xdr.TransactionResultCode.txSUCCESS if success else xdr.TransactionResultCode.txFAILED
    if success:
        results = [_op_result(op_type)]
    else:
        results = [
            xdr.OperationResult(
                code=xdr.OperationResultCode.opINNER,
                tr=xdr.OperationResultTr(
                    type=op_type,
                    invoke_host_function_result=xdr.InvokeHostFunctionResult(
                        code=xdr.InvokeHostFunctionResultCode.INVOKE_HOST_FUNCTION_TRAPPED
                    ),
                ),
            )
        ]
    if not fee_bump:
        return xdr.TransactionResult(
            fee_charged=xdr.Int64(fees.fee_charged),
            result=xdr.TransactionResultResult(code=code, results=results),
            ext=xdr.TransactionResultExt(0),
        ).to_xdr()

    inner_code = code
    inner = xdr.InnerTransactionResult(
        fee_charged=xdr.Int64(0),
        result=xdr.InnerTransactionResultResult(code=inner_code, results=results),
        ext=xdr.InnerTransactionResultExt(0),
    )
    outer_code = (
        xdr.TransactionResultCode.txFEE_BUMP_INNER_SUCCESS
        if success
        else xdr.TransactionResultCode.txFEE_BUMP_INNER_FAILED
    )
    return xdr.TransactionResult(
        fee_charged=xdr.Int64(fees.fee_charged),
        result=xdr.TransactionResultResult(
            code=outer_code,
            inner_result_pair=xdr.InnerTransactionResultPair(
                transaction_hash=xdr.Hash(bytes(32)), result=inner
            ),
        ),
        ext=xdr.TransactionResultExt(0),
    ).to_xdr()


def _row(envelope, result: str, meta: str | None, *, success: bool, ledger: int) -> dict:
    return {
        "network": "testnet",
        "ledger": ledger,
        "created_at": 1_766_000_000 + ledger * 5,
        "application_order": 1,
        "tx_hash": envelope.hash_hex(),
        "status": "SUCCESS" if success else "FAILED",
        "fee_bump": False,
        "envelope_xdr": envelope.to_xdr(),
        "result_xdr": result,
        "result_meta_xdr": meta,
    }


def invoke_call(
    fees: Fees = DEFAULT_FEES,
    *,
    function: str = "transfer",
    success: bool = True,
    meta_version: int = 4,
    ledger: int = 1000,
) -> dict:
    """A plain contract call, signed by SOURCE."""
    tx = (
        _builder(fees, sequence=ledger)
        .append_invoke_contract_function_op(
            CONTRACT_ID,
            function,
            [
                scval.to_address(SOURCE.public_key),
                scval.to_address(TOKEN_HOLDER),
                scval.to_int128(1_000),
            ],
        )
        .set_soroban_data(_soroban_data(fees))
        .build()
    )
    tx.sign(SOURCE)
    result = _result(fees, xdr.OperationType.INVOKE_HOST_FUNCTION, success=success, fee_bump=False)
    return _row(tx, result, _meta(fees, meta_version), success=success, ledger=ledger)


def fee_bumped_call(
    fees: Fees = DEFAULT_FEES, *, outer_base_fee: int = 1_000, ledger: int = 1001
) -> dict:
    """A contract call wrapped in a fee bump paid by FEE_PAYER."""
    inner = (
        _builder(fees, sequence=ledger)
        .append_invoke_contract_function_op(CONTRACT_ID, "swap", [scval.to_uint32(7)])
        .set_soroban_data(_soroban_data(fees))
        .build()
    )
    inner.sign(SOURCE)
    bump = TransactionBuilder.build_fee_bump_transaction(
        FEE_PAYER.public_key, outer_base_fee, inner, PASSPHRASE
    )
    bump.sign(FEE_PAYER)
    result = _result(fees, xdr.OperationType.INVOKE_HOST_FUNCTION, success=True, fee_bump=True)
    row = _row(bump, result, _meta(fees), success=True, ledger=ledger)
    row["fee_bump"] = True
    return row


def upload_wasm(fees: Fees = DEFAULT_FEES, *, ledger: int = 1002) -> dict:
    """Uploading contract code: a host function call with no contract or function name."""
    tx = (
        _builder(fees, sequence=ledger)
        .append_upload_contract_wasm_op(b"\x00asm\x01\x00\x00\x00")
        .set_soroban_data(_soroban_data(fees))
        .build()
    )
    tx.sign(SOURCE)
    result = _result(fees, xdr.OperationType.INVOKE_HOST_FUNCTION, success=True, fee_bump=False)
    return _row(tx, result, _meta(fees), success=True, ledger=ledger)


def extend_ttl(fees: Fees = DEFAULT_FEES, *, ledger: int = 1003) -> dict:
    """Extending the lifetime of storage entries, which pays rent."""
    tx = (
        _builder(fees, sequence=ledger)
        .append_extend_footprint_ttl_op(extend_to=500_000)
        .set_soroban_data(_soroban_data(fees))
        .build()
    )
    tx.sign(SOURCE)
    result = _result(fees, xdr.OperationType.EXTEND_FOOTPRINT_TTL, success=True, fee_bump=False)
    return _row(tx, result, _meta(fees), success=True, ledger=ledger)


def classic_payment(*, ledger: int = 1004) -> dict:
    """A plain XLM payment, which Feescope skips."""
    tx = (
        _builder(DEFAULT_FEES, sequence=ledger)
        .append_payment_op(TOKEN_HOLDER, Asset.native(), "10")
        .build()
    )
    tx.sign(SOURCE)
    result = xdr.TransactionResult(
        fee_charged=xdr.Int64(100),
        result=xdr.TransactionResultResult(
            code=xdr.TransactionResultCode.txSUCCESS,
            results=[
                xdr.OperationResult(
                    code=xdr.OperationResultCode.opINNER,
                    tr=xdr.OperationResultTr(
                        type=xdr.OperationType.PAYMENT,
                        payment_result=xdr.PaymentResult(
                            code=xdr.PaymentResultCode.PAYMENT_SUCCESS
                        ),
                    ),
                )
            ],
        ),
        ext=xdr.TransactionResultExt(0),
    ).to_xdr()
    return _row(tx, result, None, success=True, ledger=ledger)

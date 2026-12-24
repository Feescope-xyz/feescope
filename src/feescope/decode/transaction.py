"""Turn one raw transaction row into one ``soroban_transactions`` row.

Reads three pieces of XDR:

- the envelope, for what the submitter declared: the fee ceiling, the
  resource fee and the resources (instructions, bytes, footprint);
- the result, for the fee actually charged;
- the meta, for how the resource fee split into non-refundable, refundable
  and rent parts.

Classic (non-Soroban) transactions return ``None``.
"""

from __future__ import annotations

import base64
from typing import Any

from stellar_sdk import Address, xdr

INVOKE = xdr.OperationType.INVOKE_HOST_FUNCTION
EXTEND = xdr.OperationType.EXTEND_FOOTPRINT_TTL
RESTORE = xdr.OperationType.RESTORE_FOOTPRINT

HOST_FUNCTION_KINDS = {
    xdr.HostFunctionType.HOST_FUNCTION_TYPE_INVOKE_CONTRACT: "invoke",
    xdr.HostFunctionType.HOST_FUNCTION_TYPE_UPLOAD_CONTRACT_WASM: "upload",
    xdr.HostFunctionType.HOST_FUNCTION_TYPE_CREATE_CONTRACT: "create",
    xdr.HostFunctionType.HOST_FUNCTION_TYPE_CREATE_CONTRACT_V2: "create",
}

# Meta versions that carry Soroban fee details. Versions 0 to 2 predate
# Soroban, so a Soroban transaction never has them.
SUPPORTED_META_VERSIONS = {3, 4}


class DecodeError(ValueError):
    """A transaction couldn't be decoded. The message says which and why."""


def _inner_transaction(envelope: xdr.TransactionEnvelope) -> tuple[xdr.Transaction | None, int]:
    """Return the transaction that holds the operations, and the fee ceiling.

    For a fee bump, the ceiling is the outer fee, since that's what the fee
    payer agreed to pay.
    """
    env_type = envelope.type
    if env_type == xdr.EnvelopeType.ENVELOPE_TYPE_TX:
        tx = envelope.v1.tx
        return tx, tx.fee.uint32
    if env_type == xdr.EnvelopeType.ENVELOPE_TYPE_TX_FEE_BUMP:
        outer = envelope.fee_bump.tx
        return outer.inner_tx.v1.tx, outer.fee.int64
    # ENVELOPE_TYPE_TX_V0 is the pre-protocol-13 format and can't hold Soroban data.
    return None, 0


def _operation_details(op_body: xdr.OperationBody) -> tuple[str, str | None, str | None]:
    """Return (kind, contract_id, function) for a Soroban operation."""
    if op_body.type == EXTEND:
        return "extend", None, None
    if op_body.type == RESTORE:
        return "restore", None, None
    if op_body.type != INVOKE:
        raise DecodeError(f"unexpected operation type in a Soroban transaction: {op_body.type}")

    host_function = op_body.invoke_host_function_op.host_function
    kind = HOST_FUNCTION_KINDS.get(host_function.type)
    if kind is None:
        raise DecodeError(f"unknown host function type: {host_function.type}")
    if kind != "invoke":
        return kind, None, None

    args = host_function.invoke_contract
    contract_id = Address.from_xdr_sc_address(args.contract_address).address
    function = args.function_name.sc_symbol.decode("utf-8")
    return kind, contract_id, function


def _fee_split(meta_b64: str | None, tx_hash: str) -> tuple[int | None, int | None, int | None]:
    """Return (non_refundable, refundable, rent) charged, from the meta.

    Any of them can be None when the meta doesn't carry them (no meta, or a
    meta written before the fee details were added).
    """
    if not meta_b64:
        return None, None, None
    meta = xdr.TransactionMeta.from_xdr(meta_b64)
    if meta.v not in SUPPORTED_META_VERSIONS:
        raise DecodeError(
            f"{tx_hash}: transaction meta version {meta.v} isn't supported "
            f"(supported: {sorted(SUPPORTED_META_VERSIONS)})"
        )
    body = meta.v3 if meta.v == 3 else meta.v4
    soroban_meta = body.soroban_meta
    if soroban_meta is None or soroban_meta.ext.v != 1:
        return None, None, None
    ext = soroban_meta.ext.v1
    return (
        ext.total_non_refundable_resource_fee_charged.int64,
        ext.total_refundable_resource_fee_charged.int64,
        ext.rent_fee_charged.int64,
    )


def decode_transaction(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Decode one ``raw_transactions`` row. Returns None for classic transactions."""
    tx_hash = raw["tx_hash"]
    try:
        envelope = xdr.TransactionEnvelope.from_xdr(raw["envelope_xdr"])
    except Exception as exc:  # the XDR library raises several types
        raise DecodeError(f"{tx_hash}: envelope XDR doesn't parse: {exc}") from exc

    tx, max_fee = _inner_transaction(envelope)
    if tx is None or tx.ext.v != 1 or tx.ext.soroban_data is None:
        return None
    if len(tx.operations) != 1:
        raise DecodeError(f"{tx_hash}: Soroban transaction with {len(tx.operations)} operations")

    soroban_data = tx.ext.soroban_data
    resources = soroban_data.resources
    footprint = resources.footprint
    kind, contract_id, function = _operation_details(tx.operations[0].body)

    try:
        result = xdr.TransactionResult.from_xdr(raw["result_xdr"])
    except Exception as exc:
        raise DecodeError(f"{tx_hash}: result XDR doesn't parse: {exc}") from exc

    non_refundable, refundable, rent = _fee_split(raw.get("result_meta_xdr"), tx_hash)

    return {
        "network": raw["network"],
        "ledger": raw["ledger"],
        "created_at": raw["created_at"],
        "tx_hash": tx_hash,
        "successful": raw["status"] == "SUCCESS",
        "fee_bump": envelope.type == xdr.EnvelopeType.ENVELOPE_TYPE_TX_FEE_BUMP,
        "kind": kind,
        "contract_id": contract_id,
        "function": function,
        "fee_charged": result.fee_charged.int64,
        "max_fee": max_fee,
        "declared_resource_fee": soroban_data.resource_fee.int64,
        "instructions": resources.instructions.uint32,
        "read_bytes": resources.disk_read_bytes.uint32,
        "write_bytes": resources.write_bytes.uint32,
        "footprint_read_entries": len(footprint.read_only),
        "footprint_write_entries": len(footprint.read_write),
        "tx_size_bytes": len(base64.b64decode(raw["envelope_xdr"])),
        "non_refundable_fee_charged": non_refundable,
        "refundable_fee_charged": refundable,
        "rent_fee_charged": rent,
    }

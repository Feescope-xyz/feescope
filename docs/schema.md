# Dataset schema

Generated from `src/feescope/schema.py` by `python scripts/gen_schema_docs.py`. Don't edit by hand.

Fee amounts are in stroops (1 XLM = 10,000,000 stroops).

## `raw_transactions`

Written by `feescope ingest`. One row per transaction as Stellar RPC returned it, Soroban or not.

| Column | Type | Can be empty | Description |
|---|---|---|---|
| `network` | String | no | Network name, for example testnet or mainnet. |
| `ledger` | UInt32 | no | Sequence number of the ledger that included the transaction. |
| `created_at` | Int64 | no | Ledger close time, Unix seconds. |
| `application_order` | UInt32 | no | 1-based position of the transaction in its ledger. |
| `tx_hash` | String | no | Transaction hash, hex. |
| `status` | String | no | SUCCESS or FAILED, as reported by RPC. |
| `fee_bump` | Boolean | no | True if the transaction was wrapped in a fee bump. |
| `envelope_xdr` | String | no | TransactionEnvelope, base64 XDR. |
| `result_xdr` | String | no | TransactionResult, base64 XDR. |
| `result_meta_xdr` | String | yes | TransactionMeta, base64 XDR. |

## `soroban_transactions`

Written by `feescope decode`. One row per Soroban transaction. Partitioned by `network` and `date` (UTC day of the ledger close).

| Column | Type | Can be empty | Description |
|---|---|---|---|
| `network` | String | no | Network name. |
| `ledger` | UInt32 | no | Ledger sequence. |
| `created_at` | Int64 | no | Ledger close time, Unix seconds. |
| `tx_hash` | String | no | Transaction hash, hex. |
| `successful` | Boolean | no | True if the transaction succeeded. |
| `fee_bump` | Boolean | no | True if the transaction was wrapped in a fee bump. |
| `kind` | String | no | invoke, upload, create, extend or restore. |
| `contract_id` | String | yes | Contract address (C...) for invoke calls. |
| `function` | String | yes | Contract function name for invoke calls. |
| `fee_charged` | Int64 | no | Total fee charged, stroops. |
| `max_fee` | Int64 | no | Fee ceiling set by the submitter, stroops. |
| `declared_resource_fee` | Int64 | no | Resource fee declared in the transaction, stroops. |
| `instructions` | UInt32 | no | Declared CPU instructions. |
| `read_bytes` | UInt32 | no | Declared bytes read from the ledger. |
| `write_bytes` | UInt32 | no | Declared bytes written to the ledger. |
| `footprint_read_entries` | UInt32 | no | Ledger entries in the read-only footprint. |
| `footprint_write_entries` | UInt32 | no | Ledger entries in the read-write footprint. |
| `tx_size_bytes` | UInt32 | no | Size of the transaction envelope in bytes. |
| `non_refundable_fee_charged` | Int64 | yes | Non-refundable resource fee charged (CPU, reads, writes, bandwidth), stroops. |
| `refundable_fee_charged` | Int64 | yes | Refundable resource fee charged (rent, events, return value), stroops. |
| `rent_fee_charged` | Int64 | yes | Part of the refundable fee spent on rent. |

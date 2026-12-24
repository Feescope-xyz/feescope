# How Soroban fees are split

A short guide to the numbers in Feescope's tables. Amounts are in stroops
(1 XLM = 10,000,000 stroops).

## Two parts: inclusion and resources

Every Soroban transaction sets one fee ceiling, which covers two things:

- **Inclusion fee:** the bid to get into a ledger. Without surge pricing every
  transaction pays the network minimum, whatever it bid.
- **Resource fee:** the cost of what the call uses, declared up front in the
  transaction's Soroban data.

## What the resource fee pays for

| Part | Refundable? | Driven by |
|---|---|---|
| CPU instructions | No | `instructions` |
| Ledger reads and writes | No | `read_bytes`, `write_bytes`, footprint entries |
| Bandwidth and history | No | `tx_size_bytes` |
| Events and return value | Yes | size of events and the return value |
| Rent | Yes | TTL extensions and growth in stored data |

The refundable part is charged up front and settled after execution: unused
refundable fee comes back to the fee payer. If it doesn't cover the actual
rent, events and return value, the transaction fails. Declared but unused
non-refundable resources are not refunded.

## Rules Feescope checks

These hold for every successful row and are tested in the decoder:

- inclusion fee + resource fee charged = `fee_charged`
- `non_refundable_fee_charged` + `refundable_fee_charged` = resource fee charged
- `rent_fee_charged` is at most `refundable_fee_charged`
- refund = `declared_resource_fee` − resource fee charged

For a fee-bumped transaction, `fee_charged` comes from the outer fee bump,
since that's what the fee payer paid.

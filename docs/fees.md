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

`feescope.checks.check_fee_rules()` tests every decoded row against these.
Rows without a fee split (no meta) skip the rules that need it.

- **fees are not negative**: no fee column is below zero.
- **fee charged is within the fee ceiling**: `fee_charged` is at most `max_fee`.
- **resource fee charged is within what was declared**: non-refundable plus
  refundable charged is at most `declared_resource_fee`.
- **fee charged covers the resource fee charged**: `fee_charged` is at least
  non-refundable plus refundable; the rest is the inclusion fee.
- **rent is part of the refundable fee**: `rent_fee_charged` is at most
  `refundable_fee_charged`.

## Derived columns

`feescope.checks.with_derived()` adds three columns:

- `resource_fee_charged` = non-refundable + refundable charged
- `inclusion_fee_charged` = `fee_charged` − `resource_fee_charged`
- `resource_fee_refund` = `declared_resource_fee` − `resource_fee_charged`

For a fee-bumped transaction, `fee_charged` and `max_fee` come from the outer
fee bump, since that's what the fee payer paid.

## A worked example

A call declares a resource fee of 90,000 stroops and bids the minimum
inclusion fee of 100 stroops, so its ceiling is 90,100. It's charged
50,000 non-refundable and 20,000 refundable, of which 15,000 is rent.

- Resource fee charged: 50,000 + 20,000 = 70,000 stroops
- Inclusion fee charged: 70,100 − 70,000 = 100 stroops
- Refund: 90,000 − 70,000 = 20,000 stroops back to the fee payer
- Total paid: 70,100 stroops, or 0.00701 XLM

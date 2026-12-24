# Security policy

## Reporting a problem

Please report security problems privately, not in a public issue. Use
GitHub's private vulnerability reporting: open the repository's **Security**
tab and choose **Report a vulnerability**.

Include what you found, how to reproduce it, and what you think the impact is.
We aim to reply within 5 working days and to agree a fix and disclosure date
with you.

## Scope

In scope:

- The `feescope` Python package: ingest, decode, dataset and CLI code.
- The published datasets and report site, where a problem could mislead users
  about fees (for example, a decoding bug that misstates charged fees).
- The CI workflows in `.github/workflows`.

Out of scope:

- Stellar RPC servers, Stellar Core and the Soroban host. Report those to the
  Stellar Development Foundation.
- Problems in third-party dependencies, unless Feescope uses them in an unsafe
  way.

## Audit status

Feescope has not been audited. It only reads public ledger data and holds no
keys or funds, but treat its fee figures as estimates and check anything you
rely on against the network.

## Supported versions

Feescope is pre-1.0. Only the latest release and `main` get fixes.

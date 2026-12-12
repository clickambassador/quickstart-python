# Changelog

## 0.1.0 - 2026-12-12

First release, written against version 1.0.0 of the Click Ambassador API document and the Python SDK 0.1.0.

- `public_marketplace.py`: the public marketplace, no token.
- `business.py`: list campaigns, create a draft clipping campaign, dry-run publishing it, read analytics.
- `creator.py`: search the marketplace, join as a dry run, balance and ledger.
- `tool_calling.py`: the operations as tools for a model, read-only by default, never money or destructive operations.
- A mock API built from the OpenAPI document, and tests that check the requests each script sends.

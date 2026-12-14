# Click Ambassador quickstart: Python

[![CI](https://github.com/clickambassador/quickstart-python/actions/workflows/ci.yml/badge.svg)](https://github.com/clickambassador/quickstart-python/actions/workflows/ci.yml)

[Click Ambassador](https://clickambassador.com) is a creator-distribution marketplace: businesses run clipping campaigns
(paid per verified view) and ambassador campaigns (paid per referral outcome); creators join, publish, earn and get
paid. This repository is the shortest path to the API from Python with the
[official SDK](https://github.com/clickambassador/clickambassador-python): clone, set one variable, run.

| Script | Who | What it does |
| --- | --- | --- |
| [`public_marketplace.py`](public_marketplace.py) | anyone, no token | Reads the public marketplace. |
| [`business.py`](business.py) | a business | Lists campaigns, creates a draft clipping campaign and checks it with a dry run, reads analytics. |
| [`creator.py`](creator.py) | a creator | Searches the marketplace, joins a campaign as a dry run, lists earnings. |
| [`tool_calling.py`](tool_calling.py) | either | Hands the operations to a model as tools and lets it work a task. No notebook, no framework. |

## What you need

- Python 3.10 or later. (The SDK itself supports 3.9; the model client used by `tool_calling.py` needs 3.10.)
- For `business.py`, an organization token (`ca_org_...`) with `campaigns:write` and `analytics:read`. For
  `creator.py`, a personal creator token (`ca_cre_...`) with `discovery:read`, `applications:write` and
  `earnings:read`. Create them at <https://clickambassador.com/developers>. Neither needs `money:write`.
- For `tool_calling.py` with a real model: `pip install -e ".[agent]"` and Anthropic credentials in
  `ANTHROPIC_API_KEY`. `python tool_calling.py --list` needs nothing.
- Nothing for `public_marketplace.py`. The tests also need Node 20+ on the PATH, for the mock API.

## Install

```sh
git clone https://github.com/clickambassador/quickstart-python && cd quickstart-python
python -m venv .venv && . .venv/bin/activate
pip install -e .
python public_marketplace.py     # works right away, no token
```

In your own project the only dependency is the SDK, installed from GitHub today:

```sh
pip install git+https://github.com/clickambassador/clickambassador-python@v0.1.1
pip install clickambassador      # once published to PyPI
```

## 60 seconds as a business

```sh
export CLICKAMBASSADOR_API_KEY=ca_org_...
python business.py            # reads only; prints the draft it would create
python business.py --write    # creates the draft, dry-runs publishing it, archives it
```

```python
from clickambassador import ClickAmbassador

client = ClickAmbassador()  # token from CLICKAMBASSADOR_API_KEY
for campaign in client.campaigns.list():  # every page
    print(campaign.name, campaign.status)
draft = client.campaigns.create(name="Summer clips", type="clipping", budget_cents=50_000)
client.campaigns.publish(draft.id, dry_run=True)  # validates, changes nothing
```

A draft is invisible to creators and moves no money. The script creates nothing without `--write`; `campaigns.create`
has a dry run too, and the one on `campaigns.publish` tells you what is still missing.

## 60 seconds as a creator

```sh
export CLICKAMBASSADOR_API_KEY=ca_cre_...
python creator.py                    # search, a dry-run join, your balance and ledger
python creator.py --query fitness    # another search
python creator.py --write            # really joins the first match
```

```python
client = ClickAmbassador()
found = client.marketplace.campaigns.search(type="clipping", sort="highest_cpm").data
client.creator.campaigns.join(found[0].id, dry_run=True)  # checks eligibility, changes nothing
print(client.creator.balance.get().available_cents)
```

## Tool calling: the operations as tools for a model

`clickambassador.tools` turns operations into tool definitions (the same names as the hosted MCP server), and
`tools.call_tool` runs what the model calls. [`tool_calling.py`](tool_calling.py) is the whole loop in one file:

```sh
python tool_calling.py --list                                             # what the model would get
python tool_calling.py "Which clipping campaigns pay best right now?"     # creator token, read only
python tool_calling.py --audience business "Summarise my active campaigns and their spend"
python tool_calling.py --write "Apply to the best fitness campaign for me"
```

```python
from clickambassador import ClickAmbassador, tools

definitions = tools.anthropic_tools(audience="creator", read_only=True, allow_money_movement=False)
# ... the model answers with a tool call ...
answer = tools.call_tool(ClickAmbassador(), "marketplace_campaigns_search", {"type": "clipping"})
```

What the flags mean:

| Run | The model gets |
| --- | --- |
| default | Read-only tools of one side (`--audience creator` or `business`). |
| `--write` | Also the operations that change things, each with `dry_run` where the API has it. |
| always | Nothing that moves money and nothing destructive. A call to a tool that was not offered is refused before it reaches the API. |

The example uses `claude-opus-5-5` (`--model` changes it) and turns on the API's server-side fallback, so a request
the model declines on policy grounds is retried on a fallback model. For OpenAI-style APIs the SDK has
`tools.openai_tools()` and `tools.openai_responses_tools()` with the same filters. Use a token without `money:write`:
then the API refuses money movement whatever the model does.

## Errors in code

```python
from clickambassador import APIError, InvalidRequestError

try:
    client.campaigns.publish(campaign_id, dry_run=True)
except InvalidRequestError as error:
    for detail in error.details:
        print(detail.path, detail.message)
except APIError as error:
    print(error.status, error.code, error.message, error.request_id)
```

## What is tested, and what is not

CI runs on every push with no token: it lints, type-checks (ruff, mypy --strict) and runs everything here against a mock API built from the
OpenAPI document ([`mock/server.mjs`](mock/server.mjs)), checking the requests each step sends (the operation, the
`dry_run` flag, the Idempotency-Key, that nothing moving money is called). Reads that need no token run against the live
API. The model loop in `tool_calling.py` is tested with a scripted stand-in for the model, not a real one.
**No authenticated call has been run against production**: the code is written from the SDK's types and the API
document, so your first run with a real token is the real end-to-end check. If something does not match, please open
an issue.

## How the API behaves

- **Auth.** A Bearer token in `CLICKAMBASSADOR_API_KEY`. An organization token (`ca_org_...`) acts as one member inside
  one organization and reaches the business operations; a personal creator token (`ca_cre_...`) acts as one creator.
  Create one at <https://clickambassador.com/developers>, or with `ca login` (device login, nothing to paste). Each
  operation needs a scope; give a token only the scopes the job needs. `CLICKAMBASSADOR_BASE_URL` points the client
  somewhere else (the mock in this repo, for one).
- **Errors.** `{ "error": { "code", "message", "details"? } }` with the codes `unauthorized` (401), `forbidden` (403),
  `not_found` (404), `conflict` (409), `invalid` (422, with a `details` entry per field), `rate_limited` (429),
  `unsupported` (501) and `internal` (5xx). The SDKs raise one typed error per code.
- **Pagination.** Lists answer `{ data, pagination }`. The SDK helpers walk every page; the CLI does with `--all`.
- **Idempotency.** Every mutating call carries an `Idempotency-Key` (the SDKs, the CLI and the MCP server generate one
  unless you pass yours). The first answer is replayed for 24 hours; the same key with a different request is a 409.
  Only reads and calls with a key are retried automatically.
- **Dry run.** Most business operations that change something take `dry_run` (`campaigns.create`, `campaigns.update`,
  `campaigns.publish`, `campaigns.fund`, `orders.place`, ...), and four creator ones: `creator.campaigns.join`,
  `creator.invitations.accept`, `creator.publications.submit`, `creator.payouts.request`.
  A dry run validates and answers as the real call would (HTTP 200, `X-Dry-Run: true`) and changes nothing.
- **Money safety.** Money is integer cents next to a currency, never a float. Operations that move money also need the
  `money:write` scope, which no token has unless you ask for it, and count against the token's optional daily spending
  cap. Nothing in this repository moves money unless you pass a flag that says so.
- **Rate limit.** 600 requests a minute per token, with `RateLimit-*` headers and a 429 with `Retry-After`.

## Versioning

This quickstart follows semver and is at 0.1.0. It was written against version 1.0.0 of the API document (206
operations); the snapshot is in [`openapi/openapi.json`](openapi/openapi.json), and a daily workflow opens a pull
request when the live document changes. Releases carry a source archive with a build-provenance attestation:

```sh
gh attestation verify quickstart-python-0.1.0.tar.gz --repo clickambassador/quickstart-python
```

## Links

- Developer docs: <https://clickambassador.com/developers> · API reference: <https://clickambassador.com/developers/api>
- OpenAPI document: <https://clickambassador.com/api/v1/openapi.json> · for agents: <https://clickambassador.com/llms.txt>
- SDKs, CLI and MCP server: <https://github.com/clickambassador>
- Security reports: security@clickambassador.com ([SECURITY.md](SECURITY.md)) · License: [MIT](LICENSE)

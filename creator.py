"""A creator: search the marketplace, join a campaign with a dry run, list earnings.

CLICKAMBASSADOR_API_KEY=ca_cre_... python creator.py                    reads and a dry run only
CLICKAMBASSADOR_API_KEY=ca_cre_... python creator.py --write            really joins the first match
CLICKAMBASSADOR_API_KEY=ca_cre_... python creator.py --query fitness    another search

Nothing here requests a payout.
"""

from __future__ import annotations

import sys

from clickambassador import NOT_GIVEN, APIError, ClickAmbassador, ClickAmbassadorError


def run(client: ClickAmbassador, write: bool = False, query: str | None = None) -> None:
    me = client.me.get()
    if me.creator is None:
        raise SystemExit("This script needs a personal creator token (ca_cre_...)")
    print(f"Acting as @{me.creator.username}")

    # 1. Search the marketplace.
    found = client.marketplace.campaigns.search(
        q=query if query else NOT_GIVEN, type="clipping", available_only=True, sort="highest_cpm", limit=5
    ).data
    print(f"\n{len(found)} matching campaigns")
    for c in found:
        print(f"  {c.name} ({c.org_name}): {', '.join(c.platforms)}")

    # 2. Join the first one you are not in yet. With dry_run the API checks eligibility and changes nothing.
    pick = next((c for c in found if c.participation_status is None), None)
    if pick is not None:
        try:
            participation = client.creator.campaigns.join(pick.id, dry_run=not write)
            print(f"\n{'Joined' if write else 'Dry run: could join'} {pick.name} (status {participation.status})")
            if not write:
                print("Run again with --write to really join")
        except APIError as error:
            print(f"\nCannot join {pick.name}. {error.code}: {error.message}")

    # 3. Earnings: the balance and the latest ledger entries. Integer cents.
    balance = client.creator.balance.get()
    print(f"\nAvailable {balance.available_cents} cents, pending {balance.pending_cents}, paid {balance.paid_cents}")
    for entry in client.creator.ledger.list(limit=10).data:
        print(
            f"  {str(entry.created_at)[:10]} {entry.status:<9} {entry.net_cents} {entry.currency} {entry.campaign_name}"
        )


if __name__ == "__main__":
    q = sys.argv[sys.argv.index("--query") + 1] if "--query" in sys.argv[:-1] else None
    with ClickAmbassador() as ca:
        try:
            run(ca, write="--write" in sys.argv, query=q)
        except ClickAmbassadorError as error:  # an API error, no token, or no connection
            sys.exit(f"{type(error).__name__}: {error}")

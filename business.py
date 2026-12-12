"""A business: list campaigns, create a draft clipping campaign and check it with a dry run, read analytics.

CLICKAMBASSADOR_API_KEY=ca_org_... python business.py            reads only; shows the draft it would create
CLICKAMBASSADOR_API_KEY=ca_org_... python business.py --write    creates the draft, dry-runs publishing, archives it

A draft is invisible to creators and moves no money. Nothing here publishes or funds a campaign.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from clickambassador import ClickAmbassador, ClickAmbassadorError, InvalidRequestError

DRAFT: dict[str, Any] = {
    "name": "Quickstart clips (draft)",
    "type": "clipping",
    "platforms": ["tiktok", "youtube"],
    "budget_cents": 50_000,  # 500.00: money is always integer cents
    "currency": "USD",
    "config": {"cpmCents": 300, "holdDays": 7},  # 3.00 per thousand verified views, paid after a 7-day hold
}


def money(cents: int, currency: str) -> str:
    """For display only: the API and this code keep money as integer cents."""
    return f"{cents // 100}.{cents % 100:02d} {currency}"


def run(client: ClickAmbassador, write: bool = False) -> None:
    me = client.me.get()
    if me.organization is None:
        raise SystemExit("This script needs an organization token (ca_org_...)")
    print(f"Acting in {me.organization.name} as {me.organization.role}")

    # 1. List campaigns. Iterating the page walks every page.
    campaigns = list(client.campaigns.list())
    print(f"\n{len(campaigns)} campaigns")
    for c in campaigns[:10]:
        print(f"  {c.status:<10} {c.name}: {money(c.spend_cents, c.currency)} of {money(c.budget_cents, c.currency)}")

    # 2. A draft, then a dry run of publishing it: the API validates and answers as the real call would.
    if not write:
        print("\nWould create this draft (run again with --write to create it and dry-run publishing):")
        print(json.dumps(DRAFT, indent=2))
    else:
        draft = client.campaigns.create(**DRAFT)  # an Idempotency-Key is generated for you
        print(f"\nCreated draft {draft.id}")
        try:
            client.campaigns.publish(draft.id, dry_run=True)
            print("Dry run: this draft could be published")
        except InvalidRequestError as error:
            print(f"Dry run: not ready to publish. {error.message}")
            for detail in error.details:
                print(f"    {detail.path}: {detail.message}")
        finally:
            client.campaigns.archive(draft.id)
            print("Archived the draft")

    # 3. Analytics of the first campaign (as JSON, whichever campaign type it is).
    if campaigns:
        report = client.request("analytics.campaign.get", {"id": campaigns[0].id})["data"]
        print(f"\nAnalytics for {report['name']}")
        if "views" in report:
            print(f"  {report['views']} views, {money(report['spendCents'], report['currency'])} spent")
        else:
            print(f"  {report['clicks']} clicks, {report['conversions']} conversions")


if __name__ == "__main__":
    with ClickAmbassador() as ca:
        try:
            run(ca, write="--write" in sys.argv)
        except ClickAmbassadorError as error:  # an API error, no token, or no connection
            sys.exit(f"{type(error).__name__}: {error}")

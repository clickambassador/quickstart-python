"""No token needed: the public marketplace.

python public_marketplace.py
"""

from __future__ import annotations

from clickambassador import ClickAmbassador


def run(client: ClickAmbassador) -> int:
    campaigns = client.public.campaigns.list().data  # the first page
    print(f"{len(campaigns)} campaigns on the first page of the public marketplace")
    for campaign in campaigns[:5]:
        print(f"  {campaign.type:<10} {campaign.name} ({campaign.org_name})")
    print(f"{len(client.public.categories.list())} categories")
    return len(campaigns)


if __name__ == "__main__":
    with ClickAmbassador() as ca:
        run(ca)

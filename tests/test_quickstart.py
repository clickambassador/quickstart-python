"""The scripts, run against the mock API. No token and no production call (except the one live public read)."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

import pytest
from clickambassador import ClickAmbassador, operations

import business
import creator
import public_marketplace
import tool_calling
from tests.conftest import Mock

MONEY_OR_DESTRUCTIVE = {
    op["id"].replace(".", "_")
    for op in operations().values()
    if op["flags"]["moneyMovement"] or op["flags"]["destructive"]
}


def client(mock: Mock, token: str) -> ClickAmbassador:
    return ClickAmbassador(token, base_url=mock.url, max_retries=0)


def test_business_read_only_sends_no_mutation(mock: Mock) -> None:
    before = len(mock.calls())
    business.run(client(mock, "ca_org_test"))
    calls = mock.calls()[before:]
    assert {c["id"] for c in calls} == {"me.get", "campaigns.list", "analytics.campaign.get"}
    assert all(c["method"] == "GET" and c["status"] == 200 for c in calls)


def test_business_write_creates_a_draft_and_publishes_only_as_a_dry_run(mock: Mock) -> None:
    before = len(mock.calls())
    business.run(client(mock, "ca_org_test"), write=True)
    calls = {c["id"]: c for c in mock.calls()[before:]}
    create = calls["campaigns.create"]
    assert create["body"]["budgetCents"] == 50_000 and isinstance(create["body"]["budgetCents"], int)
    assert len(create["headers"]["idempotency-key"]) >= 8
    assert calls["campaigns.publish"]["query"] == {"dry_run": "true"}
    assert "campaigns.archive" in calls
    assert not {"campaigns.fund", "orders.place", "orders.pay"} & set(calls)


def test_creator_joins_only_as_a_dry_run_unless_write(mock: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    ca = client(mock, "ca_cre_test")
    # The sampled search result is a campaign the creator is already in: make it one they are not in yet.
    search = ca.marketplace.campaigns.search

    def not_joined(**kwargs: Any) -> Any:
        page = search(**kwargs)
        for campaign in page.data:
            campaign.participation_status = None
        return page

    monkeypatch.setattr(ca.marketplace.campaigns, "search", not_joined)

    before = len(mock.calls())
    creator.run(ca, query="fitness")
    calls = {c["id"]: c for c in mock.calls()[before:]}
    assert calls["marketplace.campaigns.search"]["query"]["q"] == "fitness"
    assert calls["creator.campaigns.join"]["query"] == {"dry_run": "true"}
    assert "creator.payouts.request" not in calls
    assert "creator.ledger.list" in calls and "creator.balance.get" in calls

    before = len(mock.calls())
    creator.run(ca, write=True)
    calls = {c["id"]: c for c in mock.calls()[before:]}
    assert calls["creator.campaigns.join"]["query"] == {}


def test_a_business_token_is_refused_on_the_creator_script(mock: Mock) -> None:
    with pytest.raises(SystemExit, match="creator token"):
        creator.run(client(mock, "ca_org_test"))


def test_tools_never_include_money_or_destructive_operations() -> None:
    audiences: list[tool_calling.Audience] = ["business", "creator"]
    for audience in audiences:
        read = {t["name"] for t in tool_calling.build_tools(audience)}
        write = {t["name"] for t in tool_calling.build_tools(audience, write=True)}
        assert read < write
        assert not write & MONEY_OR_DESTRUCTIVE
    creator_read = {t["name"] for t in tool_calling.build_tools("creator")}
    assert "marketplace_campaigns_search" in creator_read and "creator_campaigns_join" not in creator_read
    assert "creator_campaigns_join" in {t["name"] for t in tool_calling.build_tools("creator", write=True)}


class ScriptedModel:
    """Stands in for the Anthropic client: answers with the scripted turns, in order, and records what it was sent."""

    def __init__(self, turns: list[list[Any]]) -> None:
        self.turns = iter(turns)
        self.requests: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request: Any) -> Any:
        self.requests.append({**request, "messages": list(request["messages"])})
        content = next(self.turns)
        tool_use = any(block.type == "tool_use" for block in content)
        return SimpleNamespace(content=content, stop_reason="tool_use" if tool_use else "end_turn")


def tool_use(id: str, name: str, input: dict[str, Any]) -> Any:
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def test_tool_calling_loop_runs_offered_tools_and_refuses_the_rest(mock: Mock) -> None:
    model = ScriptedModel(
        [
            [
                tool_use("t1", "marketplace_campaigns_search", {"type": "clipping", "limit": 3}),
                tool_use("t2", "creator_payouts_request", {"amountCents": 100}),  # never offered
                tool_use("t3", "creator_campaigns_join", {"id": "x"}),  # not offered without --write
            ],
            [SimpleNamespace(type="text", text="Found one campaign.")],
        ]
    )
    before = len(mock.calls())
    answer = tool_calling.run(client(mock, "ca_cre_test"), model, "Which campaigns pay best?")
    assert answer == "Found one campaign."
    assert [c["id"] for c in mock.calls()[before:]] == ["marketplace.campaigns.search"]
    results = model.requests[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2", "t3"]
    assert [r["is_error"] for r in results] == [False, True, True]
    assert model.requests[0]["model"] == "claude-opus-5-5"


def test_tool_calling_reports_api_errors_to_the_model(mock: Mock) -> None:
    model = ScriptedModel(
        [[tool_use("t1", "campaigns_list", {})], [SimpleNamespace(type="text", text="That is a business operation.")]]
    )
    # A creator token on a business tool: the tool is not offered to a creator, so it never reaches the API.
    tool_calling.run(client(mock, "ca_cre_test"), model, "List campaigns")
    assert model.requests[1]["messages"][-1]["content"][0]["is_error"] is True


def test_public_marketplace_against_the_mock(mock: Mock) -> None:
    before = len(mock.calls())
    assert public_marketplace.run(client(mock, "ca_org_test")) == 1
    assert all("authorization" not in c["headers"] for c in mock.calls()[before:])


@pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="set LIVE=1 to read the live public marketplace")
def test_public_marketplace_live() -> None:
    with ClickAmbassador("") as ca:
        assert public_marketplace.run(ca) >= 0

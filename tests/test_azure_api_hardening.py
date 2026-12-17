"""Azure docs-audit fixes: retry policy, Advisor generate, Cost groupBy limit, Monitor timespan."""

from __future__ import annotations

import httpx
import pytest

from app import http_client
from app.azure_resources import monitor_timespan

SUB = "11111111-1111-4111-8111-111111111111"
H = {"Authorization": "Bearer mock"}


@pytest.fixture()
def mock_mode(monkeypatch):
    monkeypatch.setenv("AZURE_MOCK_MODE", "true")
    http_client.reset_http_client()
    yield
    http_client.reset_http_client()


def test_404_is_not_retried(monkeypatch):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(404, json={"error": {"code": "ResourceNotFound", "message": "x"}})

    http_client.reset_http_client()
    monkeypatch.setattr(http_client, "_get_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(http_client.AzureAPIError) as exc:
        http_client._request("GET", "https://management.azure.com/x", H)
    assert exc.value.status == 404 and len(calls) == 1


def test_retry_after_ignores_non_numeric_and_takes_max():
    resp = httpx.Response(429, headers={
        "Retry-After": "7",
        "x-ms-ratelimit-microsoft.costmanagement-qpu-retry-after": "30",
        "x-ms-ratelimit-microsoft.costmanagement-entity-retry-after": "none",
    })
    assert http_client._retry_after_seconds(resp) == 30.0


def test_monitor_timespan_is_start_end_and_capped():
    start, end = monitor_timespan("P7D").split("/")
    assert start < end and start.endswith("Z")
    s180, e180 = monitor_timespan("P180D").split("/")
    from datetime import datetime
    assert (datetime.fromisoformat(e180[:-1]) - datetime.fromisoformat(s180[:-1])).days == 93
    assert monitor_timespan("a/b") == "a/b"


def test_advisor_generate_uses_documented_path_and_location(mock_mode):
    from app.azure_advisor import AdvisorClient

    out = AdvisorClient(H).generate_and_wait(SUB, poll_seconds=0)
    assert out["status"] == "completed" and out["recommendation_count"] == 2


def test_cost_by_resource_respects_two_groupby_limit(mock_mode):
    from app.azure_cost import AzureCostClient

    res = AzureCostClient(token="mock").query_cost_by_resource(SUB)
    cols = [c["name"] for c in res["properties"]["columns"]]
    assert {"ResourceId", "ServiceName", "ResourceType", "ResourceGroup"} <= set(cols)
    row = res["properties"]["rows"][0]
    assert row[cols.index("ResourceType")].startswith("microsoft.")
    assert res["properties"]["rows"]


def test_mock_rejects_three_groupby(mock_mode):
    from app.azure_cost import CostExportReadError, AzureCostClient

    body = {"type": "ActualCost", "timeframe": "MonthToDate", "dataset": {"granularity": "None", "grouping": [
        {"type": "Dimension", "name": n} for n in ("ResourceId", "ServiceName", "ResourceType")]}}
    with pytest.raises(CostExportReadError):
        AzureCostClient(token="mock")._query(f"/subscriptions/{SUB}", body)

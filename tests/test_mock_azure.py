"""AZURE_MOCK_MODE: flag off keeps the real Azure client; flag on serves fixtures end to end."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import http_client
from app.models import Base, OptimizationFinding, ResourceSnapshot

SUB = "11111111-1111-4111-8111-111111111111"


@pytest.fixture()
def fresh_http_client():
    http_client.reset_http_client()
    yield
    http_client.reset_http_client()


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def test_flag_off_uses_real_transport_and_credential(monkeypatch, fresh_http_client):
    monkeypatch.delenv("AZURE_MOCK_MODE", raising=False)
    from app.auth import build_credential
    from app.mock_azure import MockCredential

    transport = http_client._get_http_client()._transport
    assert not isinstance(transport, httpx.MockTransport)
    assert not isinstance(build_credential({"auth_mode": "default"}), MockCredential)


def test_flag_off_retail_prices_hit_requests(monkeypatch):
    monkeypatch.delenv("AZURE_MOCK_MODE", raising=False)
    from app import azure_retail_pricing as retail

    calls = []

    class _Resp:
        status_code = 200

    monkeypatch.setattr(retail.requests, "get", lambda *a, **k: calls.append(a) or _Resp())
    monkeypatch.setattr(retail, "_pause_between_retail_requests", lambda *_: None)
    retail._get_retail_page(retail.RETAIL_PRICES_BASE, params=None, label="t")
    assert calls


def test_flag_on_serves_fixtures(monkeypatch, fresh_http_client):
    monkeypatch.setenv("AZURE_MOCK_MODE", "true")
    from app.auth import build_credential
    from app.azure_resources import AzureResourcesClient
    from app.mock_azure import MockCredential

    assert isinstance(http_client._get_http_client()._transport, httpx.MockTransport)
    assert isinstance(build_credential({"auth_mode": "managed_identity"}), MockCredential)
    client = AzureResourcesClient()
    client._headers = lambda db=None: {"Authorization": "Bearer mock"}
    assert len(client.list_subscriptions()) == 2
    assert len(client.list_vms(SUB, include_instance_view=False)) == 6
    assert any((d.get("properties") or {}).get("diskState") == "Unattached" for d in client.list_disks(SUB))


def test_flag_on_sync_produces_resources_costs_and_recommendations(monkeypatch, fresh_http_client, db_session):
    monkeypatch.setenv("AZURE_MOCK_MODE", "true")
    monkeypatch.setattr(http_client, "_CACHE_TTL", 0)
    # Worker threads must not share the single sqlite session just to fetch a token.
    monkeypatch.setattr("app.azure_resources.auth_headers", lambda db=None: {"Authorization": "Bearer mock"})
    from app.auth import arm_auth_context
    from app.cost_explorer_sync import sync_cost_explorer
    from app.db_analyze import run_db_analysis
    from app.db_sync import sync_resources
    from app.models import CostByResourceSnapshot

    with arm_auth_context(db=db_session, token="mock-azure-token"):
        counts = sync_resources(SUB, db_session, "mock-azure-token")
        sync_cost_explorer(SUB, db_session, "mock-azure-token")
    assert counts["compute/vm"] == 6 and counts["compute/disk"] == 9
    assert db_session.query(ResourceSnapshot).filter_by(subscription_id=SUB).count() >= 25
    assert db_session.query(CostByResourceSnapshot).filter_by(subscription_id=SUB).count() > 0

    run_db_analysis(db_session, subscription_id=SUB, fetch_monitor_metrics=False)
    rules = {f.rule_id for f in db_session.query(OptimizationFinding).filter_by(subscription_id=SUB, status="open")}
    assert {"DISK_UNUSED_EXTENDED", "PUBLIC_IP_IDLE_EXTENDED"} <= rules

"""HTTP 契约：FastAPI 路由把变量原样吐出，错误码可区分。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(builder):
    app.state.builder = builder
    with TestClient(app) as test_client:
        yield test_client
    app.state.builder = None


def test_healthz_does_not_depend_on_upstream(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_context_endpoint_returns_template_variables(client):
    response = client.get("/api/v1/events/evt_1001/context")

    assert response.status_code == 200
    payload = response.json()
    assert payload["event_title"] == "2026 春季会员沙龙：AI 落地与产业协同"
    assert payload["fee_text"] == "标准票 ¥199/人 · 会员票免费"
    assert payload["signup_link_placeholder"] == "{{signup_link}}"
    assert payload["missing_fields"] == []


def test_missing_fields_surface_through_api(client):
    payload = client.get("/api/v1/events/evt_1002/context").json()

    assert payload["venue_name"] == "待确认"
    assert payload["speakers"] == "待确认"
    assert payload["missing_fields"] == ["venue_name", "speakers"]


def test_unknown_event_returns_404_with_error_code(client):
    response = client.get("/api/v1/events/evt_does_not_exist/context")

    assert response.status_code == 404
    assert response.json()["detail"]["error_code"] == "EVENT_NOT_FOUND"


def test_api_response_contains_no_company_names(client, crm_company_names):
    for event_id in ("evt_1001", "evt_1002", "evt_1003"):
        body = client.get(f"/api/v1/events/{event_id}/context").text
        for name in crm_company_names:
            assert name not in body

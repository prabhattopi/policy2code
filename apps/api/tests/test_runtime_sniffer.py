import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.audit import ObligationCategory, RuntimeFinding
from app.services.runtime_sniffer import (
    PlaywrightRuntimeSniffer,
    RuntimeInspectError,
    RuntimeSnapshot,
    classify_cookie,
    classify_network_request,
    classify_storage_key,
    validate_app_url,
)


def test_validate_app_url_rejects_non_http():
    assert validate_app_url("https://example.com") == "https://example.com"
    with pytest.raises(RuntimeInspectError):
        validate_app_url("file:///C:/Windows/System32")


def test_classify_network_request_detects_trackers_and_ignores_first_party():
    # First-party call should be ignored
    assert classify_network_request("novapulse.com", "https://novapulse.com/api/me", "fetch") is None

    # Third-party tracker domain should be flagged
    tracker = classify_network_request("novapulse.com", "https://us.i.posthog.com/capture/", "fetch")
    assert tracker is not None
    assert tracker.category == ObligationCategory.ANALYTICS_TRACKING

    # Unencrypted third-party HTTP call should be flagged as encryption_security
    insecure = classify_network_request("novapulse.com", "http://metrics.adbroker.net/collect", "xhr")
    assert insecure is not None
    assert insecure.category == ObligationCategory.ENCRYPTION_SECURITY


def test_classify_cookie_and_storage_leaks():
    assert classify_cookie({"name": "session_id", "domain": "novapulse.com"}) is None

    ad_cookie = classify_cookie({"name": "np_ad_track", "domain": "novapulse.com", "httpOnly": False})
    assert ad_cookie is not None
    assert ad_cookie.category == ObligationCategory.COOKIES_CONSENT

    email_store = classify_storage_key("localStorage", "np_user_email")
    assert email_store is not None
    assert email_store.category == ObligationCategory.PII_LOGGING


def test_demo_target_routes_serve_html():
    client = TestClient(create_app())
    r_app = client.get("/demo-target")
    r_priv = client.get("/demo-target/privacy")
    assert r_app.status_code == 200
    assert "NovaPulse Cloud" in r_app.text
    assert r_priv.status_code == 200
    assert "No Pre-Consent Analytics Tracking" in r_priv.text


def test_runtime_sniff_endpoint(monkeypatch):
    async def fake_inspect(self, app_url: str, wait_ms: int = 2000):
        return RuntimeSnapshot(
            app_url=app_url,
            page_title="NovaPulse Cloud",
            cookies_count=1,
            third_party_requests_count=2,
            findings=[
                RuntimeFinding(
                    id="RUN-01",
                    category=ObligationCategory.COOKIES_CONSENT,
                    kind="cookie",
                    target="np_ad_track",
                    triggered_before_consent=True,
                    details="Tracking cookie placed prior to consent.",
                )
            ],
        )

    monkeypatch.setattr(PlaywrightRuntimeSniffer, "inspect", fake_inspect)
    client = TestClient(create_app())
    resp = client.post("/api/v1/runtime/sniff", json={"app_url": "https://novapulse.example.com"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["finding_count"] == 1
    assert data["findings"][0]["target"] == "np_ad_track"

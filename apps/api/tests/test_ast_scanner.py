from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.audit import ObligationCategory
from app.services.ast_scanner import ASTCodeScanner
from app.services.repo_cloner import RepoAccessError, validate_repo_url


def test_validate_repo_url_allows_https_github_only():
    assert validate_repo_url("https://github.com/fastapi/fastapi") == "https://github.com/fastapi/fastapi"
    with pytest.raises(RepoAccessError):
        validate_repo_url("http://github.com/fastapi/fastapi")
    with pytest.raises(RepoAccessError):
        validate_repo_url("https://evil.internal/repo")


def test_ast_scanner_ignores_comments_and_catches_real_drift(tmp_path: Path):
    sample_ts = tmp_path / "tracking.ts"
    sample_ts.write_text(
        "// posthog.init('commented_out_should_not_flag')\n"
        "/* gtag('config', 'G-IGNORED'); */\n"
        "import posthog from 'posthog-js';\n"
        "export function boot(email: string) {\n"
        "  posthog.init('phc_live');\n"
        "  document.cookie = 'ad_id=123';\n"
        "  console.log('User:', email);\n"
        "}\n",
        encoding="utf-8",
    )

    scanner = ASTCodeScanner()
    result = scanner.scan_directory(tmp_path)

    assert result.files_scanned == 1
    lines = {f.line_start for f in result.findings}
    # Lines 1 and 2 are comments and must NOT be flagged
    assert 1 not in lines
    assert 2 not in lines

    categories = {f.category for f in result.findings}
    assert ObligationCategory.ANALYTICS_TRACKING in categories
    assert ObligationCategory.COOKIES_CONSENT in categories
    assert ObligationCategory.PII_LOGGING in categories


def test_ast_scanner_on_sample_target_app():
    sample_target = Path(__file__).resolve().parents[3] / "sample-target"
    scanner = ASTCodeScanner()
    result = scanner.scan_directory(sample_target)

    assert result.files_scanned == 3
    categories = {f.category for f in result.findings}
    assert ObligationCategory.ANALYTICS_TRACKING in categories
    assert ObligationCategory.COOKIES_CONSENT in categories
    assert ObligationCategory.PII_LOGGING in categories
    assert ObligationCategory.THIRD_PARTY_SHARING in categories
    assert ObligationCategory.ENCRYPTION_SECURITY in categories


def test_code_scan_endpoint_with_local_sample_target():
    sample_target = Path(__file__).resolve().parents[3] / "sample-target"
    client = TestClient(create_app())
    resp = client.post("/api/v1/code/scan", json={"local_path": str(sample_target)})
    assert resp.status_code == 200
    body = resp.json()
    assert body["files_scanned"] == 3
    assert body["finding_count"] >= 6
    assert body["findings"][0]["id"] == "CODE-01"

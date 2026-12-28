import asyncio
import sys
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple
from urllib.parse import urlparse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from app.schemas.audit import ObligationCategory, RuntimeFinding


class RuntimeInspectError(RuntimeError):
    """Raised when headless browser inspection fails or receives an unsafe URL."""


_KNOWN_TRACKER_DOMAINS: Tuple[str, ...] = (
    "google-analytics.com",
    "googletagmanager.com",
    "analytics.google.com",
    "posthog.com",
    "mixpanel.com",
    "segment.io",
    "segment.com",
    "amplitude.com",
    "clarity.ms",
    "connect.facebook.net",
    "doubleclick.net",
    "hotjar.com",
    "heapanalytics.com",
    "sentry.io",
    "adbroker-sync.example.com",
)

_TRACKING_COOKIE_PREFIXES: Tuple[str, ...] = (
    "_ga",
    "_gid",
    "_gat",
    "_fbp",
    "_fbc",
    "ph_",
    "mp_",
    "ajs_",
    "amplitude_",
    "_hj",
    "np_ad_track",
    "__cf_bm",
)

_SENSITIVE_STORAGE_KEYS: Tuple[str, ...] = (
    "email",
    "user_email",
    "distinct_id",
    "posthog",
    "mixpanel",
    "ad_track",
    "token",
    "phone",
)


@dataclass(frozen=True)
class RuntimeSnapshot:
    """Structured output captured by Agent 3 (Playwright Runtime Sniffer)."""

    app_url: str
    page_title: str
    cookies_count: int
    third_party_requests_count: int
    findings: List[RuntimeFinding]


def validate_app_url(app_url: str) -> str:
    """Allow only http:// or https:// URLs with a valid network host."""
    cleaned = app_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeInspectError(
            f"Invalid app URL '{app_url}'. Only http:// or https:// URLs are supported."
        )
    return cleaned


def _host_without_port(netloc: str) -> str:
    return netloc.split(":")[0].lower()


def classify_network_request(target_host: str, request_url: str, resource_type: str) -> RuntimeFinding | None:
    """Classify an outbound browser request as tracker, third-party share, or insecure transport."""
    parsed = urlparse(request_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    req_host = _host_without_port(parsed.netloc)
    if req_host == target_host or req_host.endswith(f".{target_host}"):
        return None

    if parsed.scheme == "http" and req_host not in {"localhost", "127.0.0.1"}:
        return RuntimeFinding(
            id="RUN-00",
            category=ObligationCategory.ENCRYPTION_SECURITY,
            kind="network_beacon",
            target=request_url[:140],
            triggered_before_consent=True,
            details=f"Unencrypted HTTP {resource_type} request sent to third-party host '{req_host}'.",
        )

    is_known_tracker = any(domain in req_host for domain in _KNOWN_TRACKER_DOMAINS)
    if is_known_tracker:
        return RuntimeFinding(
            id="RUN-00",
            category=ObligationCategory.ANALYTICS_TRACKING,
            kind="network_beacon",
            target=req_host,
            triggered_before_consent=True,
            details=f"Analytics/tracking {resource_type} loaded before user consent: {request_url[:140]}",
        )

    if resource_type in {"xhr", "fetch", "beacon", "script"}:
        return RuntimeFinding(
            id="RUN-00",
            category=ObligationCategory.THIRD_PARTY_SHARING,
            kind="network_beacon",
            target=req_host,
            triggered_before_consent=True,
            details=f"Third-party {resource_type} request fired on initial page load: {request_url[:140]}",
        )
    return None


def classify_cookie(cookie: Dict) -> RuntimeFinding | None:
    """Detect non-essential or tracking cookies placed before explicit user consent."""
    name = str(cookie.get("name", ""))
    lowered = name.lower()
    is_tracking_cookie = any(lowered.startswith(prefix) for prefix in _TRACKING_COOKIE_PREFIXES) or (
        "track" in lowered or "ad_" in lowered or "analytics" in lowered
    )
    if not is_tracking_cookie:
        return None

    domain = str(cookie.get("domain", ""))
    return RuntimeFinding(
        id="RUN-00",
        category=ObligationCategory.COOKIES_CONSENT,
        kind="cookie",
        target=name,
        triggered_before_consent=True,
        details=f"Tracking cookie '{name}' (domain='{domain}', httpOnly={cookie.get('httpOnly', False)}) set prior to consent.",
    )


def classify_storage_key(storage_kind: str, key: str) -> RuntimeFinding | None:
    """Flag tracking or PII fingerprints persisted to browser storage on load."""
    lowered = key.lower()
    if not any(token in lowered for token in _SENSITIVE_STORAGE_KEYS):
        return None

    category = (
        ObligationCategory.PII_LOGGING
        if any(k in lowered for k in ("email", "phone", "token"))
        else ObligationCategory.ANALYTICS_TRACKING
    )
    return RuntimeFinding(
        id="RUN-00",
        category=category,
        kind="local_storage",
        target=f"{storage_kind}:{key}",
        triggered_before_consent=True,
        details=f"Browser {storage_kind} key '{key}' written automatically before user consent.",
    )


class PlaywrightRuntimeSniffer:
    """Agent 3: Live Runtime Inspector using headless Chromium via Playwright."""

    async def inspect(self, app_url: str, wait_ms: int = 2000) -> RuntimeSnapshot:
        safe_url = validate_app_url(app_url)
        if sys.platform == "win32":
            # Uvicorn --reload on Windows uses SelectorEventLoop, which lacks subprocess
            # transport support. Running async_playwright on a dedicated ProactorEventLoop
            # thread makes live inspection work identically with or without --reload.
            return await asyncio.to_thread(self._inspect_on_proactor_thread, safe_url, wait_ms)
        return await self._inspect_async(safe_url, wait_ms)

    def _inspect_on_proactor_thread(self, safe_url: str, wait_ms: int) -> RuntimeSnapshot:
        loop = asyncio.ProactorEventLoop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(self._inspect_async(safe_url, wait_ms))
        finally:
            loop.close()

    async def _inspect_async(self, safe_url: str, wait_ms: int) -> RuntimeSnapshot:
        target_host = _host_without_port(urlparse(safe_url).netloc)

        captured_requests: List[Tuple[str, str]] = []
        findings: List[RuntimeFinding] = []
        seen_keys: Set[Tuple[str, str, str]] = set()

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(ignore_https_errors=False)
                page = await context.new_page()

                def on_request(req) -> None:
                    captured_requests.append((req.url, req.resource_type))

                page.on("request", on_request)

                response = await page.goto(safe_url, wait_until="domcontentloaded", timeout=25_000)
                await page.wait_for_timeout(max(300, min(wait_ms, 8000)))

                page_title = await page.title()
                cookies = await context.cookies()

                storage_keys = await page.evaluate(
                    """() => ({
                        localStorage: Object.keys(window.localStorage || {}),
                        sessionStorage: Object.keys(window.sessionStorage || {})
                    })"""
                )

                resp_headers = {k.lower(): v for k, v in (response.headers.items() if response else [])}
                await context.close()
                await browser.close()
        except PlaywrightError as exc:
            raise RuntimeInspectError(f"Playwright runtime inspection failed for '{safe_url}': {exc}") from exc

        third_party_count = 0
        for req_url, rtype in captured_requests:
            finding = classify_network_request(target_host, req_url, rtype)
            if finding:
                third_party_count += 1
                key = (finding.kind, finding.target, finding.category.value)
                if key not in seen_keys:
                    seen_keys.add(key)
                    findings.append(finding)

        for cookie in cookies:
            finding = classify_cookie(cookie)
            if finding:
                key = (finding.kind, finding.target, finding.category.value)
                if key not in seen_keys:
                    seen_keys.add(key)
                    findings.append(finding)

        for storage_kind in ("localStorage", "sessionStorage"):
            for s_key in storage_keys.get(storage_kind, []):
                finding = classify_storage_key(storage_kind, s_key)
                if finding:
                    key = (finding.kind, finding.target, finding.category.value)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        findings.append(finding)

        if urlparse(safe_url).scheme == "https" and "strict-transport-security" not in resp_headers:
            findings.append(
                RuntimeFinding(
                    id="RUN-00",
                    category=ObligationCategory.ENCRYPTION_SECURITY,
                    kind="header",
                    target="strict-transport-security",
                    triggered_before_consent=True,
                    details="HTTPS response is missing Strict-Transport-Security (HSTS) header.",
                )
            )

        numbered = [
            item.model_copy(update={"id": f"RUN-{idx:02d}"})
            for idx, item in enumerate(findings, start=1)
        ]
        return RuntimeSnapshot(
            app_url=safe_url,
            page_title=page_title or safe_url,
            cookies_count=len(cookies),
            third_party_requests_count=third_party_count,
            findings=numbered,
        )

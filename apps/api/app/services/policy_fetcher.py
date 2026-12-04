import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup


class PolicyFetchError(RuntimeError):
    """Raised when a privacy policy cannot be fetched or contains no usable text."""


@dataclass(frozen=True)
class FetchedPolicy:
    """Normalized plain-text representation of a privacy policy."""

    source: str
    text: str
    char_count: int


_NOISE_TAGS = ("script", "style", "noscript", "svg", "iframe", "nav", "footer", "aside")
_MAX_POLICY_CHARS = 36_000


def clean_html_to_text(html: str) -> str:
    """Extract readable legal prose from raw HTML while stripping boilerplate."""
    soup = BeautifulSoup(html, "html.parser")
    for tag_name in _NOISE_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    raw_text = soup.get_text(separator="\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw_text.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty)


def validate_http_url(url: str) -> str:
    """Ensure only http/https URLs with a valid network host are accepted."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise PolicyFetchError(f"Invalid policy URL '{url}'. Only http:// or https:// URLs are supported.")
    return cleaned


async def fetch_policy_text(
    policy_url: str | None = None,
    policy_text: str | None = None,
    timeout_seconds: float = 20.0,
) -> FetchedPolicy:
    """Resolve policy prose from either raw text or a live HTTP(S) URL."""
    if policy_text and policy_text.strip():
        normalized = re.sub(r"\n{3,}", "\n\n", policy_text.strip())
        if len(normalized) < 30:
            raise PolicyFetchError("Provided policy_text is too short to contain compliance obligations.")
        clipped = normalized[:_MAX_POLICY_CHARS]
        return FetchedPolicy(source="direct_text", text=clipped, char_count=len(clipped))

    if not policy_url or not policy_url.strip():
        raise PolicyFetchError("Provide either 'policy_url' or 'policy_text'.")

    safe_url = validate_http_url(policy_url)
    headers = {
        "User-Agent": "Policy2Code-Auditor/0.1 (+https://github.com/policy2code)",
        "Accept": "text/html, text/plain, text/markdown;q=0.9, */*;q=0.8",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout_seconds) as client:
            resp = await client.get(safe_url, headers=headers)
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise PolicyFetchError(f"Failed to fetch policy from {safe_url}: {exc}") from exc

    content_type = resp.headers.get("content-type", "").lower()
    body = resp.text
    extracted = clean_html_to_text(body) if ("html" in content_type or "<html" in body.lower()) else body.strip()

    if len(extracted) < 40:
        raise PolicyFetchError(f"Fetched page at {safe_url} yielded insufficient readable text ({len(extracted)} chars).")

    clipped = extracted[:_MAX_POLICY_CHARS]
    return FetchedPolicy(source=safe_url, text=clipped, char_count=len(clipped))

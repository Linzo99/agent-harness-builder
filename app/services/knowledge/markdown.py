"""markdown.new client — convert web pages and files to clean markdown.

Two entry points:
- fetch_url(url)      — GET /:url, for public web pages (returns text/markdown)
- convert_file(url)   — POST / with a JSON body, for files behind a signed URL;
                        the response is a JSON envelope with the markdown in
                        its "content" field. POST keeps the signed URL's query
                        token intact, unlike the GET /:url form.

URL targets are validated against private/loopback ranges (SSRF guard).
"""
from __future__ import annotations

import re

import httpx

# Private/loopback CIDRs to block for SSRF protection (simple prefix check)
_BLOCKED_PREFIXES = (
    "127.", "10.", "0.", "169.254.",
    "192.168.", "172.16.", "172.17.", "172.18.", "172.19.",
    "172.20.", "172.21.", "172.22.", "172.23.", "172.24.",
    "172.25.", "172.26.", "172.27.", "172.28.", "172.29.",
    "172.30.", "172.31.",
)

# markdown.new's bot protection 403s httpx's default python-httpx/x.y user agent
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}


def validate_url(url: str) -> None:
    parsed = httpx.URL(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"URL must use http or https, got: {parsed.scheme!r}")
    host = parsed.host
    if host in ("localhost", "::1") or host.startswith(_BLOCKED_PREFIXES):
        raise ValueError(f"URL host is not allowed: {host!r}")


def _clean(text: str) -> str:
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


async def fetch_url(url: str) -> str:
    validate_url(url)
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers=_HEADERS) as client:
        resp = await client.get(f"https://markdown.new/{url}")
        resp.raise_for_status()
        text = resp.text
    return _clean(text)


async def convert_file(file_url: str) -> str:
    async with httpx.AsyncClient(timeout=120, follow_redirects=True, headers=_HEADERS) as client:
        resp = await client.post("https://markdown.new/", json={"url": file_url})
        resp.raise_for_status()
        data = resp.json()
    content = data.get("content")
    if not content:
        raise ValueError(f"markdown.new returned no content: {data.get('error') or data}")
    return _clean(content)

"""Shared agent helper utilities."""
from __future__ import annotations


def resolve_mcp_headers(server: dict, secrets: dict[str, str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    auth_type = server.get("auth_type", "none")
    secret_name = server.get("auth_secret")
    if secret_name and (secret_val := secrets.get(secret_name)):
        if auth_type == "bearer":
            headers["Authorization"] = f"Bearer {secret_val}"
        elif auth_type == "api_key":
            headers["X-API-Key"] = secret_val
        elif auth_type == "header" and (h := server.get("auth_header")):
            headers[h] = secret_val
    if extra := server.get("extra_headers"):
        headers.update(extra)
    return headers

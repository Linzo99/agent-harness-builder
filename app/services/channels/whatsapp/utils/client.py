"""WaMCP HTTP client — outbound transport to the WhatsApp (WaMCP) API."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

import httpx
from pydantic_ai import ModelRetry

from app.config import settings
from app.types.agent import AgentDeps
from app.utils.logger import get_logger
from app.utils.thread_helper import ThreadHelper
from ..types import Button, MessageBody, ListSection, ProductSectionInput

logger = get_logger(__name__)

# The owner's WaMCP tenant api key for the current run. Set via `authorized()`
# before the agent runs so the LLM-invoked send tools authenticate as the right
# tenant — without the key ever entering AgentDeps (which reaches Wasm tools).
_api_key: ContextVar[str] = ContextVar("wamcp_api_key", default="")


def _serialize_body(body: MessageBody) -> dict:
    if body.type == "text":
        return {"type": "text", "text": body.text}
    return {"type": body.type, body.type: body.url}


class WhatsappClient:
    _client: httpx.AsyncClient | None = None

    @classmethod
    @contextmanager
    def authorized(cls, api_key: str):
        """Bind the tenant api key for every send within this block."""
        token = _api_key.set(api_key or "")
        try:
            yield
        finally:
            _api_key.reset(token)

    @classmethod
    def _get_client(cls) -> httpx.AsyncClient:
        if cls._client is None or cls._client.is_closed:
            cls._client = httpx.AsyncClient(
                base_url=settings.wamcp_base_url,
                headers={"Content-Type": "application/json"},
                timeout=settings.whatsapp_api_timeout,
            )
        return cls._client

    @classmethod
    async def _post(cls, endpoint: str, payload: dict) -> dict:
        api_key = _api_key.get()
        if not api_key:
            logger.error("wamcp_no_api_key", endpoint=endpoint)
            raise ModelRetry(f"Messaging failed ({endpoint}): WhatsApp is not connected for this agent")
        try:
            resp = await cls._get_client().post(
                f"/{endpoint}", json=payload,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text
            logger.error(
                "wamcp_http_error",
                endpoint=endpoint,
                status=exc.response.status_code,
                body=body,
                payload=payload,
            )
            raise ModelRetry(f"Messaging failed ({endpoint}): {body}")
        except Exception as exc:
            logger.error("wamcp_error", endpoint=endpoint, error=str(exc))
            raise ModelRetry(f"Messaging error ({endpoint}): {exc}")

    @classmethod
    def _base(cls, deps: AgentDeps) -> dict:
        return {
            "client_id": deps.account_ref,
            "to": deps.sender,
            "tracker": f"agent:{deps.agent_id}",
        }

    # ------------------------------------------------------------------
    # Messaging methods
    # ------------------------------------------------------------------

    @classmethod
    async def send_text(cls, deps: AgentDeps, text: str) -> str:
        await cls._post("messaging/send-text", {**cls._base(deps), "body": text})
        return text

    @classmethod
    async def send_media(
        cls,
        deps: AgentDeps,
        type: str,
        url: str,
        caption: Optional[str] = None,
        filename: Optional[str] = None,
    ) -> str:
        payload = {**cls._base(deps), "type": type, "url": url}
        if caption:
            payload["caption"] = caption
        if filename:
            payload["filename"] = filename
        await cls._post("messaging/send-media", payload)
        return caption or f"[{type}] {url}"

    @classmethod
    async def send_buttons(
        cls,
        deps: AgentDeps,
        body: MessageBody,
        buttons: list[Button],
        header: Optional[str] = None,
        footer: Optional[str] = None,
    ) -> str:
        payload = {
            **cls._base(deps),
            "body": _serialize_body(body),
            "buttons": [{"id": b.id, "title": b.title} for b in buttons[:3]],
        }
        if header:
            payload["header"] = header
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-buttons", payload)
        return body.text or body.url

    @classmethod
    async def send_list(
        cls,
        deps: AgentDeps,
        body: str,
        button_title: str,
        sections: list[ListSection],
        header: Optional[str] = None,
        footer: Optional[str] = None,
    ) -> str:
        payload = {
            **cls._base(deps),
            "body": body,
            "list_button_title": button_title,
            "sections": [
                {
                    "title": s.title,
                    "rows": [
                        {"id": r.id, "title": r.title, **({"description": r.description} if r.description else {})}
                        for r in s.rows
                    ],
                }
                for s in sections
            ],
        }
        if header:
            payload["header"] = header
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-list", payload)
        return body

    @classmethod
    async def send_location(
        cls,
        deps: AgentDeps,
        latitude: float,
        longitude: float,
        name: Optional[str] = None,
        address: Optional[str] = None,
    ) -> str:
        payload = {**cls._base(deps), "latitude": latitude, "longitude": longitude}
        if name:
            payload["name"] = name
        if address:
            payload["address"] = address
        await cls._post("messaging/send-location", payload)
        return f"[Location] {name or f'{latitude},{longitude}'}"

    @classmethod
    async def send_catalog(
        cls,
        deps: AgentDeps,
        body: Optional[str] = None,
        footer: Optional[str] = None,
    ) -> str:
        """Send the business product catalog."""
        payload = {**cls._base(deps), "body": body or "Here is our product catalog"}
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-catalog", payload)
        return "[Catalog]"

    @classmethod
    async def send_product(
        cls,
        deps: AgentDeps,
        sku: str,
        body: Optional[str] = None,
        catalog_id: Optional[str] = None,
        footer: Optional[str] = None,
    ) -> str:
        """Send a single product card from the catalog."""
        payload = {**cls._base(deps), "sku": sku}
        if body:
            payload["body"] = body
        if catalog_id:
            payload["catalog_id"] = catalog_id
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-product", payload)
        return f"[Product] {sku}"

    @classmethod
    async def send_products(
        cls,
        deps: AgentDeps,
        title: str,
        body: str,
        sections: list[ProductSectionInput],
        catalog_id: Optional[str] = None,
        footer: Optional[str] = None,
    ) -> str:
        """Send a multi-product message with sections (up to 30 SKUs total)."""
        payload = {
            **cls._base(deps),
            "title": title,
            "body": body,
            "sections": [{"title": s.title, "skus": s.skus} for s in sections],
        }
        if catalog_id:
            payload["catalog_id"] = catalog_id
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-products", payload)
        return f"[Products] {title}"

    @classmethod
    async def request_location(cls, deps: AgentDeps, text: str) -> str:
        await cls._post("messaging/request-location", {**cls._base(deps), "text": text})
        return f"[Location request] {text}"

    @classmethod
    async def send_url_button(
        cls,
        deps: AgentDeps,
        body: MessageBody,
        button_title: str,
        url: str,
        footer: Optional[str] = None,
    ) -> str:
        payload = {
            **cls._base(deps),
            "body": _serialize_body(body),
            "button_text": button_title,
            "url": url,
        }
        if footer:
            payload["footer"] = footer
        await cls._post("messaging/send-url-button", payload)
        return body.text or body.url

    @classmethod
    async def send_template(
        cls,
        deps: AgentDeps,
        template_name: str,
        lang: str,
        params: Optional[list[str]] = None,
        header_type: Optional[str] = None,
        header_url: Optional[str] = None,
    ) -> str:
        payload = {**cls._base(deps), "template_name": template_name, "lang": lang}
        if params:
            payload["params"] = params
        if header_type:
            payload["header_type"] = header_type
        if header_url:
            payload["header_url"] = header_url
        await cls._post("messaging/send-template", payload)
        return f"[Template] {template_name}"

    @classmethod
    @ThreadHelper.background
    async def indicate_typing(cls, client_id: str, message_id: str) -> None:
        await cls._post("messaging/indicate-typing", {
            "client_id": client_id,
            "message_id": message_id,
        })

    @classmethod
    async def close(cls) -> None:
        if cls._client and not cls._client.is_closed:
            await cls._client.aclose()
            cls._client = None

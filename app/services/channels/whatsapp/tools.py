"""WhatsApp messaging tool functions for PydanticAI agents.

These are the terminal output tools — the agent MUST call one of these
to send its response back to the user.
"""
from __future__ import annotations

from typing import Optional

from pydantic_ai import RunContext, TextOutput, ToolOutput

from app.types.agent import AgentDeps
from .utils.client import WhatsappClient
from .types import Button, MessageBody, ListSection, ProductSectionInput


async def send_text(ctx: RunContext[AgentDeps], text: str) -> str:
    """Send a plain text message to the user."""
    return await WhatsappClient.send_text(ctx.deps, text)


async def send_media(
    ctx: RunContext[AgentDeps],
    type: str,
    url: str,
    caption: str = "",
    filename: str = "",
) -> str:
    """Send a media message.

    type: image | video | audio | document
    url: publicly accessible URL to the media file
    """
    return await WhatsappClient.send_media(
        ctx.deps, type, url,
        caption=caption or None,
        filename=filename or None,
    )


async def send_buttons(
    ctx: RunContext[AgentDeps],
    body: MessageBody,
    buttons: list[Button],
    header: Optional[str] = None,
    footer: Optional[str] = None,
) -> str:
    """Send an interactive button message (max 3 buttons).

    body.type can be 'text' (body.text) or 'image'/'video'/'document' (body.url).
    """
    return await WhatsappClient.send_buttons(ctx.deps, body, buttons, header=header, footer=footer)


async def send_list(
    ctx: RunContext[AgentDeps],
    body: str,
    button_title: str,
    sections: list[ListSection],
    header: Optional[str] = None,
    footer: Optional[str] = None,
) -> str:
    """Send an interactive list message with selectable rows grouped into sections."""
    return await WhatsappClient.send_list(ctx.deps, body, button_title, sections, header=header, footer=footer)


async def send_location(
    ctx: RunContext[AgentDeps],
    latitude: float,
    longitude: float,
    name: Optional[str] = None,
    address: Optional[str] = None,
) -> str:
    """Send a location pin to the user."""
    return await WhatsappClient.send_location(ctx.deps, latitude, longitude, name=name, address=address)


async def request_location(ctx: RunContext[AgentDeps], text: str) -> str:
    """Ask the user to share their current location."""
    return await WhatsappClient.request_location(ctx.deps, text)


async def send_url_button(
    ctx: RunContext[AgentDeps],
    body: MessageBody,
    button_title: str,
    url: str,
    footer: Optional[str] = None,
) -> str:
    """Send a message with a URL button that opens a link."""
    return await WhatsappClient.send_url_button(ctx.deps, body, button_title, url, footer=footer)


async def send_catalog(
    ctx: RunContext[AgentDeps],
    body: Optional[str] = None,
    footer: Optional[str] = None,
) -> str:
    """Send the business's full product catalog to the user."""
    return await WhatsappClient.send_catalog(ctx.deps, body, footer)


async def send_product(
    ctx: RunContext[AgentDeps],
    sku: str,
    body: Optional[str] = None,
    catalog_id: Optional[str] = None,
    footer: Optional[str] = None,
) -> str:
    """Send a single product card from the catalog, identified by its SKU."""
    return await WhatsappClient.send_product(ctx.deps, sku, body, catalog_id, footer)


async def send_products(
    ctx: RunContext[AgentDeps],
    title: str,
    body: str,
    sections: list[ProductSectionInput],
    catalog_id: Optional[str] = None,
    footer: Optional[str] = None,
) -> str:
    """Send a multi-product message grouping products into sections (max 30 SKUs total)."""
    return await WhatsappClient.send_products(ctx.deps, title, body, sections, catalog_id, footer)


async def send_template(
    ctx: RunContext[AgentDeps],
    template_name: str,
    lang: str,
    params: Optional[list[str]] = None,
    header_type: Optional[str] = None,
    header_url: Optional[str] = None,
) -> str:
    """Send a pre-approved WhatsApp template message by name (lang e.g. 'en', 'fr').

    params fill the template's {{1}}, {{2}} … placeholders in order. header_type/header_url
    set an optional media header (image/video/document).
    """
    return await WhatsappClient.send_template(
        ctx.deps, template_name, lang, params, header_type, header_url
    )


async def schedule_once(
    ctx: RunContext[AgentDeps],
    message: str,
    delay_minutes: int,
    to: str = "",
) -> str:
    """Schedule a one-shot message to be delivered after delay_minutes.

    to: recipient phone number (E.164). Defaults to the current user if omitted.
    Returns the job id.
    """
    from app.services.cron.scheduler import Scheduler
    recipient = to.strip() or ctx.deps.sender
    # This tool runs on the event loop → use the async insert (the sync
    # schedule_message bridges from Wasm worker threads and would deadlock here).
    job_id = await Scheduler.schedule_message_async(
        agent_id=ctx.deps.agent_id,
        user_phone=recipient,
        message=message,
        delay_minutes=delay_minutes,
    )
    return job_id


output_functions = [
    TextOutput(send_text),
    ToolOutput(send_media,       name="send_media",       max_retries=3),
    ToolOutput(send_buttons,     name="send_buttons",     max_retries=3),
    ToolOutput(send_list,        name="send_list",        max_retries=3),
    ToolOutput(send_location,    name="send_location",    max_retries=3),
    ToolOutput(request_location, name="request_location", max_retries=3),
    ToolOutput(send_url_button,  name="send_url_button",  max_retries=3),
    ToolOutput(send_catalog,     name="send_catalog",     max_retries=3),
    ToolOutput(send_product,     name="send_product",     max_retries=3),
    ToolOutput(send_products,    name="send_products",    max_retries=3),
    ToolOutput(send_template,    name="send_template",    max_retries=3),
]

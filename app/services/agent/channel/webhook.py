"""Config-driven inbound webhook ingestion.

Each customer declares their integrations in volumes/<agent_id>/webhooks.yaml.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import re
from pathlib import Path

import yaml

from app.config import settings
from app.services.database import AgentService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class WebhookService:

    @classmethod
    def load_config(cls, agent_id: str) -> dict:
        path = Path(settings.volumes_base_path) / agent_id / "webhooks.yaml"
        if not path.exists():
            return {}
        return yaml.safe_load(path.read_text()) or {}

    @staticmethod
    def _extract_field(payload: dict, headers: dict, field: str) -> str | None:
        if not field:
            return None
        if field.startswith("header:"):
            return headers.get(field[len("header:"):])
        value: object = payload
        for key in field.split("."):
            if not isinstance(value, dict) or key not in value:
                return None
            value = value[key]
        return None if value is None else str(value)

    @classmethod
    def extract_event_type(cls, payload: dict, headers: dict, event_field: str) -> str:
        return cls._extract_field(payload, headers, event_field) or "unknown"

    @staticmethod
    def _route(events: dict, event_type: str) -> dict | None:
        return events.get(event_type) or events.get("*")

    _ALGORITHMS = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}

    @staticmethod
    def _decode_secret(secret: str, encoding: str) -> bytes:
        if encoding == "base64":
            if secret.startswith("whsec_"):
                secret = secret[len("whsec_"):]
            return base64.b64decode(secret)
        if encoding == "hex":
            return bytes.fromhex(secret)
        return secret.encode()

    @staticmethod
    def _signed_bytes(template: str, captures: dict, headers: dict, body: bytes) -> bytes:
        template = re.sub(r"\{header:([^}]+)\}",
                          lambda m: headers.get(m.group(1), ""), template)
        for name, val in captures.items():
            template = template.replace(f"{{{name}}}", val or "")
        before, _, after = template.partition("{body}")
        return before.encode() + body + after.encode()

    @classmethod
    def verify_signature(cls, body: bytes, config: dict, secrets: dict, headers: dict) -> bool:
        sig = config.get("signature")
        if not sig:
            return True
        secret = secrets.get(config.get("secret_env", ""), "")
        if not secret:
            logger.warning("webhook_secret_missing", secret_env=config.get("secret_env"))
            return False
        digestmod = cls._ALGORITHMS.get(sig.get("algorithm", "sha256"))
        if digestmod is None:
            logger.warning("webhook_bad_algorithm", algorithm=sig.get("algorithm"))
            return False
        try:
            key = cls._decode_secret(secret, sig.get("secret_encoding", "raw"))
        except (binascii.Error, ValueError) as exc:
            logger.warning("webhook_bad_secret_encoding", error=str(exc))
            return False
        header_value = headers.get(sig["header"], "")
        if not header_value:
            return False
        template = sig.get("payload_template", "{body}")
        encoding = sig.get("encoding", "hex")
        for m in re.finditer(sig["header_regex"], header_value):
            captures = m.groupdict()
            received = captures.pop("signature", None)
            if not received:
                continue
            signed   = cls._signed_bytes(template, captures, headers, body)
            mac      = hmac.new(key, signed, digestmod)
            expected = mac.hexdigest() if encoding == "hex" else base64.b64encode(mac.digest()).decode()
            if hmac.compare_digest(expected, received):
                return True
        return False

    @classmethod
    async def handle(
        cls,
        agent_id: str,
        integration: str,
        body: bytes,
        payload: dict,
        headers: dict,
    ) -> str:
        agent, secrets, *_ = await AgentService.get_with_data(agent_id)
        if not agent:
            raise ValueError(f"No active agent '{agent_id}'")

        integration_config = cls.load_config(agent_id).get("integrations", {}).get(integration)
        if not integration_config:
            raise ValueError(f"No webhook config for integration '{integration}' on agent '{agent_id}'")

        if not cls.verify_signature(body, integration_config, secrets, headers):
            from app.utils.agent.log import log_event
            log_event(agent_id, "webhook_rejected", integration=integration, reason="invalid_signature")
            raise PermissionError("Invalid webhook signature")

        event_type = cls.extract_event_type(
            payload, headers, integration_config.get("event_field", "type")
        )
        route = cls._route(integration_config.get("events", {}), event_type)
        if not route:
            logger.debug("webhook_event_ignored", agent_id=agent_id,
                         integration=integration, event_type=event_type)
            return "ignored"

        user_phone = cls._extract_field(
            payload, headers, integration_config.get("user_phone_field", "")
        )

        channel = integration_config.get("channel", "whatsapp")
        handler = route.get("handler")
        if handler == "tool":
            result = await cls._run_tool(agent_id, route["tool_name"], payload, secrets, user_phone)
            if route.get("send_channel") and result.get("success"):
                asyncio.create_task(cls._dispatch_to_agent(
                    agent_id, channel, integration, event_type, result["result"], user_phone
                ))
        elif handler == "agent":
            asyncio.create_task(cls._dispatch_to_agent(
                agent_id, channel, integration, event_type, payload, user_phone
            ))
        else:
            raise ValueError(f"Unknown handler '{handler}' for event '{event_type}'")

        logger.info("webhook_handled", agent_id=agent_id,
                    integration=integration, event_type=event_type, handler=handler)
        return "ok"

    @classmethod
    async def _run_tool(
        cls,
        agent_id: str,
        tool_name: str,
        payload: dict,
        secrets: dict,
        user_phone: str | None = None,
    ) -> dict:
        from app.services.wasm.config import WasiSandboxConfig
        from app.services.wasm.host import WasmHost

        volume = Path(settings.volumes_base_path) / agent_id
        wasm   = volume / "tools.wasm"
        if not wasm.exists():
            logger.warning("webhook_wasm_not_found", agent_id=agent_id)
            return {"success": False, "error": "tools.wasm not found"}

        workspace = str(volume / "workspace")
        host = WasmHost(
            wasm_path=str(wasm),
            workspace_path=workspace,
            agent_id=agent_id,
            user_phone=user_phone or "",
            sandbox=WasiSandboxConfig(workspace_path=workspace, env_vars=secrets),
        )
        result = await host.call_tool(tool_name, payload)
        if not result.get("success"):
            logger.error("webhook_tool_failed", agent_id=agent_id,
                         tool=tool_name, error=result.get("error"))
            from app.utils.agent.log import log_event
            log_event(agent_id, "tool_failed", tool=tool_name, error=result.get("error"))
        return result

    @classmethod
    async def _dispatch_to_agent(
        cls,
        agent_id: str,
        channel: str,
        integration: str,
        event_type: str,
        data: dict,
        user_phone: str | None,
    ) -> None:
        from app.context import AgentContext, AgentNotFound
        from app.services.agent.channel.agent import BaseChannelAgent

        if not user_phone:
            logger.warning("webhook_no_user_phone", agent_id=agent_id,
                           integration=integration, event_type=event_type)
            return

        try:
            ctx = await AgentContext.build(agent_id, user_phone, channel=channel)
            trigger = f"[WEBHOOK:{integration}:{event_type}] {json.dumps(data)}"
            from app.services.channels.registry import get as get_channel
            channel_cls = get_channel(channel)
            agent_cls = (channel_cls and channel_cls.agent_class) or BaseChannelAgent
            await agent_cls.run(ctx, trigger)
            from app.utils.agent.log import log_event
            log_event(ctx.agent_id, "webhook_dispatched",
                      integration=integration, event_type=event_type, channel=channel)
        except AgentNotFound:
            logger.warning("webhook_agent_not_found", agent_id=agent_id)

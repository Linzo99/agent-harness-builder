"""Inbound parsing — raw Meta webhook payloads → typed updates and flat dicts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


# --------------------------------------------------------------- typed updates

@dataclass
class User:
    wa_id: str
    name: Optional[str] = None


@dataclass
class Metadata:
    phone_number_id: str


@dataclass
class BaseUpdate:
    id: str
    raw: dict
    from_user: User
    metadata: Metadata
    client_id: str = ""

    @property
    def sender(self) -> str:
        return self.from_user.wa_id


@dataclass
class Message(BaseUpdate):
    pass


@dataclass
class CallbackButton(BaseUpdate):
    pass


@dataclass
class CallbackSelection(BaseUpdate):
    pass


@dataclass
class MessageStatus(BaseUpdate):
    tracker: Optional[str] = None


def resolve_update(data: dict, client_id: str = "") -> Optional[BaseUpdate]:
    """Parse a raw Meta webhook payload into a typed update object."""
    try:
        change = data["entry"][0]["changes"][0]
        field = change["field"]
        value = change["value"]
    except (KeyError, IndexError):
        return None

    metadata = Metadata(phone_number_id=value.get("metadata", {}).get("phone_number_id", ""))
    base = dict(metadata=metadata, raw=data, client_id=client_id)

    if field == "messages":
        if "statuses" in value:
            status = value["statuses"][0]
            return MessageStatus(
                **base,
                id=status.get("id", ""),
                from_user=User(wa_id=status.get("recipient_id", "")),
                tracker=status.get("biz_opaque_callback_data"),
            )

        msgs = value.get("messages", [])
        if not msgs:
            return None

        msg = msgs[0]
        base["id"] = msg.get("id", "")
        contact = (value.get("contacts") or [{}])[0]
        from_user = User(
            wa_id=msg.get("from", ""),
            name=contact.get("profile", {}).get("name"),
        )

        msg_type = msg.get("type", "")
        if msg_type == "interactive":
            interactive_type = msg.get("interactive", {}).get("type", "")
            if interactive_type == "button_reply":
                return CallbackButton(**base, from_user=from_user)
            if interactive_type == "list_reply":
                return CallbackSelection(**base, from_user=from_user)

        return Message(**base, from_user=from_user)

    return None


# ------------------------------------------------------------- payload → dict

class MessageFormatter:
    """Flatten a raw Meta webhook payload into a simple dict."""

    @classmethod
    def format_incoming(cls, raw: dict) -> Dict[str, Any]:
        try:
            value = raw["entry"][0]["changes"][0]["value"]
        except (KeyError, IndexError):
            return {}

        msgs = value.get("messages", [{}])
        if not msgs or not msgs[0]:
            return {}

        msg = msgs[0]
        contact = (value.get("contacts") or [{}])[0]
        meta = value.get("metadata", {})

        return {
            "id": msg.get("id"),
            "from": msg.get("from"),
            "timestamp": msg.get("timestamp"),
            "type": msg.get("type"),
            "name": contact.get("profile", {}).get("name"),
            "phone_id": meta.get("phone_number_id"),
            **cls._extract(msg),
        }

    @classmethod
    def _extract(cls, msg: Dict) -> Dict[str, Any]:
        msg_type = msg.get("type")

        match msg_type:
            case "text":
                referred = msg.get("context", {}).get("referred_product", "")
                return {"text": msg.get("text", {}).get("body", "") + (f"\n{referred}" if referred else "")}
            case "audio" | "voice":
                return {"media_id": msg.get(msg_type, {}).get("id"), "type": "audio"}
            case "image" | "video" | "document":
                m = msg.get(msg_type, {})
                return {"media_id": m.get("id"), "text": m.get("caption", "")}
            case "interactive":
                inter = msg.get("interactive", {})
                reply = inter.get("button_reply") or inter.get("list_reply", {})
                return {
                    "reply_id": reply.get("id"),
                    "text": f"{reply.get('title', '')}\n\n{reply.get('id', '')}",
                }
            case "location":
                return {"type": "location", "text": msg.get("location")}
            case _:
                return {}

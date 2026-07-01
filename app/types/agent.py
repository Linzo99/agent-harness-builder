from dataclasses import dataclass


@dataclass
class AgentDeps:
    sender: str        # recipient on this channel (phone, telegram id, …)
    agent_id: str      # platform agent UUID
    account_ref: str = ""  # the channel account that sends (e.g. WhatsApp WABA client_id)
    channel: str = "whatsapp"

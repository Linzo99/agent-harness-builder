"""Channel registry — maps channel names to their BaseChannel classes."""
from __future__ import annotations

from app.services.channels.base import BaseChannel

_channels: dict[str, type[BaseChannel]] = {}


def register(channel: type[BaseChannel], agent_class=None) -> None:
    if agent_class is not None:
        channel.agent_class = agent_class
    _channels[channel.name] = channel


def get(name: str) -> type[BaseChannel] | None:
    return _channels.get(name)


def all_channels() -> dict[str, type[BaseChannel]]:
    return dict(_channels)

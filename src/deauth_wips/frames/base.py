"""Base interfaces shared by packet generators."""

from abc import ABC, abstractmethod


class PacketGenerator(ABC):
    """Generate one complete link-layer frame as immutable bytes."""

    @abstractmethod
    def generate(self) -> bytes:
        """Return a serialized frame."""


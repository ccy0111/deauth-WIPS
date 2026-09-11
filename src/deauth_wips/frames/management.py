"""Reusable primitives for IEEE 802.11 management frames."""

from abc import abstractmethod
from dataclasses import dataclass
import re
import struct

from .base import PacketGenerator


_MAC_PATTERN = re.compile(r"^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")


def mac_address_to_bytes(address: str) -> bytes:
    """Convert a colon-separated MAC address to its six-byte representation."""
    if not _MAC_PATTERN.fullmatch(address):
        raise ValueError(f"invalid MAC address: {address!r}")
    return bytes.fromhex(address.replace(":", ""))


@dataclass(frozen=True)
class ManagementFrameGenerator(PacketGenerator):
    """Serialize the common 24-byte IEEE 802.11 management header."""

    receiver: str
    transmitter: str
    bssid: str
    sequence_number: int = 0
    fragment_number: int = 0
    retry: bool = False

    @property
    @abstractmethod
    def subtype(self) -> int:
        """Return the four-bit management-frame subtype."""

    @abstractmethod
    def build_body(self) -> bytes:
        """Build the subtype-specific frame body."""

    def validate(self) -> None:
        """Validate fields common to every management frame."""
        mac_address_to_bytes(self.receiver)
        mac_address_to_bytes(self.transmitter)
        mac_address_to_bytes(self.bssid)
        if not 0 <= self.subtype <= 0xF:
            raise ValueError("subtype must fit in four bits")
        if not 0 <= self.sequence_number <= 0xFFF:
            raise ValueError("sequence_number must be between 0 and 4095")
        if not 0 <= self.fragment_number <= 0xF:
            raise ValueError("fragment_number must be between 0 and 15")

    def generate(self) -> bytes:
        """Validate and serialize a management frame without a radio header or FCS."""
        self.validate()

        frame_control = self.subtype << 4
        if self.retry:
            frame_control |= 1 << 11
        sequence_control = (self.sequence_number << 4) | self.fragment_number

        header = struct.pack(
            "<HH6s6s6sH",
            frame_control,
            0,
            mac_address_to_bytes(self.receiver),
            mac_address_to_bytes(self.transmitter),
            mac_address_to_bytes(self.bssid),
            sequence_control,
        )
        return header + self.build_body()

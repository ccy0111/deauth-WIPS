"""Generation of standards-compliant IEEE 802.11 deauthentication frames."""

from dataclasses import dataclass
from enum import IntEnum
import struct

from .management import ManagementFrameGenerator


class DeauthenticationReason(IntEnum):
    """Common reason codes valid in a normal deauthentication frame."""

    UNSPECIFIED = 1
    PREVIOUS_AUTHENTICATION_NO_LONGER_VALID = 2
    STATION_LEAVING = 3
    INACTIVITY = 4
    AP_UNABLE_TO_HANDLE_STATIONS = 5
    CLASS_2_FRAME_FROM_NONAUTHENTICATED_STATION = 6
    CLASS_3_FRAME_FROM_NONASSOCIATED_STATION = 7
    STATION_LEAVING_BSS = 8
    ASSOCIATION_WITHOUT_AUTHENTICATION = 9


@dataclass(frozen=True)
class NormalDeauthenticationFrameGenerator(ManagementFrameGenerator):
    """Build an AP-originated, standards-compliant deauthentication frame.

    The result contains only the raw 802.11 MAC frame. It intentionally has no
    radiotap header, frame check sequence, capture support, or transmit support.
    """

    reason: DeauthenticationReason = DeauthenticationReason.UNSPECIFIED

    @property
    def subtype(self) -> int:
        return 0xC

    def validate(self) -> None:
        super().validate()
        if self.transmitter.lower() != self.bssid.lower():
            raise ValueError("a normal AP-originated frame requires transmitter == bssid")
        if not isinstance(self.reason, DeauthenticationReason):
            raise ValueError("reason must be a DeauthenticationReason")

    def build_body(self) -> bytes:
        return struct.pack("<H", int(self.reason))

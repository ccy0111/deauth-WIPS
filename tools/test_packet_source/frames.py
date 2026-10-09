"""Anonymous raw management-frame fixtures; these functions never transmit."""

from __future__ import annotations

from scapy.layers.dot11 import (
    Dot11,
    Dot11Beacon,
    Dot11Deauth,
    Dot11Disas,
    RadioTap,
)


# Locally administered unicast addresses reserved for synthetic test traffic.
TEST_BSSID_A = "02:00:00:00:00:01"
TEST_STATION = "02:00:00:00:00:02"
TEST_BSSID_B = "02:00:00:00:00:03"


def deauthentication_frame(
    sequence_number: int,
    *,
    bssid: str | None = TEST_BSSID_A,
    station: str | None = TEST_STATION,
    retry: bool = False,
    missing_bssid: bool = False,
):
    """Build a Deauthentication frame; optionally omit only its BSSID field."""

    return _management_frame(
        subtype=12,
        body=Dot11Deauth(reason=3),
        sequence_number=sequence_number,
        bssid=bssid,
        station=station,
        retry=retry,
        missing_bssid=missing_bssid,
    )


def disassociation_frame(
    sequence_number: int,
    *,
    bssid: str | None = TEST_BSSID_A,
    station: str | None = TEST_STATION,
    retry: bool = False,
    missing_bssid: bool = False,
):
    """Build one raw Disassociation frame."""

    return _management_frame(
        subtype=10,
        body=Dot11Disas(reason=8),
        sequence_number=sequence_number,
        bssid=bssid,
        station=station,
        retry=retry,
        missing_bssid=missing_bssid,
    )


def beacon_frame(
    sequence_number: int,
    *,
    bssid: str | None = TEST_BSSID_A,
):
    """Build one raw Beacon frame."""

    return _management_frame(
        subtype=8,
        body=Dot11Beacon(),
        sequence_number=sequence_number,
        bssid=bssid,
        station=None,
        retry=False,
        missing_bssid=False,
    )


def _management_frame(
    *,
    subtype: int,
    body,
    sequence_number: int,
    bssid: str | None,
    station: str | None,
    retry: bool,
    missing_bssid: bool,
):
    if isinstance(sequence_number, bool) or not isinstance(sequence_number, int):
        raise TypeError("sequence_number must be an integer")
    if not 0 <= sequence_number <= 4095:
        raise ValueError("sequence_number must be between 0 and 4095")

    header = Dot11(
        type=0,
        subtype=subtype,
        addr1=station,
        addr2=bssid,
        addr3=None if missing_bssid else bssid,
        SC=sequence_number << 4,
        FCfield=8 if retry else 0,
    )
    return RadioTap() / header / body

"""Streaming PCAP and Linux monitor-mode input; no packet transmission."""

from __future__ import annotations

import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import Protocol

from scapy.layers.dot11 import Dot11, RadioTap
from scapy.utils import PcapReader, PcapWriter


class PacketSource(Protocol):
    def __enter__(self): ...
    def __exit__(self, exc_type, exc_value, traceback): ...
    def read(self, timeout: float): ...


class PcapSource:
    """Read in file order, optionally clamping backward event times.

    Packet timestamps are never changed. The strict default rejects regressions;
    clamp holds event_time at its previous value until packet time catches up.
    """

    def __init__(self, path: Path, *, timestamp_policy: str = "strict"):
        if timestamp_policy not in ("strict", "clamp"):
            raise ValueError("timestamp_policy must be strict or clamp")
        self.path = path
        self.timestamp_policy = timestamp_policy
        self.event_time = 0.0
        self.timestamp_adjustments = 0
        self.max_timestamp_adjustment_seconds = 0.0
        self._origin = None

    def __enter__(self):
        self._reader = PcapReader(str(self.path))
        return self

    def __exit__(self, *args):
        self._reader.close()

    def read(self, timeout: float):
        try:
            packet = self._reader.read_packet()
        except EOFError:
            raise StopIteration from None
        stamp = float(packet.time)
        if not math.isfinite(stamp):
            raise ValueError("PCAP contains a non-finite timestamp")
        if self._origin is None:
            self._origin = stamp
        elapsed = stamp - self._origin
        if elapsed < self.event_time:
            if self.timestamp_policy == "strict":
                raise ValueError("PCAP timestamps must be nondecreasing")
            self.timestamp_adjustments += 1
            self.max_timestamp_adjustment_seconds = max(
                self.max_timestamp_adjustment_seconds, self.event_time - elapsed
            )
            elapsed = self.event_time
        self.event_time = elapsed
        return packet


class LinuxMonitorSource:
    """Check mode/channel at startup and once per second while receiving.

    The interface must already be prepared. This source never changes its mode
    or channel. A bounded select keeps an idle capture stoppable.
    """

    def __init__(self, iface: str, channel: int):
        if not iface or channel < 1:
            raise ValueError("an interface and positive channel are required")
        self.iface = iface
        self.channel = channel
        self._socket = None

    def _check_interface(self):
        result = subprocess.run(
            ["iw", "dev", self.iface, "info"], capture_output=True, text=True,
            timeout=2, env={**os.environ, "LC_ALL": "C"},
        )
        if result.returncode:
            raise RuntimeError("Cannot query wireless interface; check USB attachment and iw")
        if not re.search(r"^\s*type monitor\s*$", result.stdout, re.M):
            raise RuntimeError("Interface must already be in monitor mode")
        match = re.search(r"^\s*channel (\d+)\s", result.stdout, re.M)
        if not match or int(match[1]) != self.channel:
            raise RuntimeError("Channel mismatch; pin airodump-ng and the interface to the requested channel")
        self._last_check = time.monotonic()

    def __enter__(self):
        if not sys.platform.startswith("linux"):
            raise RuntimeError("Live capture requires Linux; use --read for offline validation")
        self._check_interface()
        self._ifindex = socket.if_nametoindex(self.iface)
        # Import the native Linux capture implementation only on the live path.
        from scapy.arch.linux import L2ListenSocket
        self._socket = L2ListenSocket(iface=self.iface, promisc=False)
        return self

    def __exit__(self, *args):
        if self._socket is not None:
            self._socket.close()

    def read(self, timeout: float):
        if socket.if_nametoindex(self.iface) != self._ifindex:
            raise RuntimeError("Capture interface was replaced; start a new session")
        if time.monotonic() - self._last_check >= 1.0:
            self._check_interface()
        if self._socket.select([self._socket], timeout):
            return self._socket.recv()
        return None


class PcapSink:
    """Exclusive, size-limited PCAP output with its original packet bytes."""

    def __init__(self, path: Path, max_bytes: int):
        self.path = path
        self.max_bytes = max_bytes
        self._size = 24
        self._linktype = None

    def __enter__(self):
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self._file = os.fdopen(fd, "wb")
        try:
            self._writer = PcapWriter(self._file, sync=True)
        except Exception:
            self._file.close()
            raise
        return self

    def write(self, packet):
        linktype = 127 if isinstance(packet, RadioTap) else 105 if isinstance(packet, Dot11) else None
        if linktype is None or self._linktype not in (None, linktype):
            raise ValueError("PCAP output requires one consistent 802.11 link type")
        size = 16 + len(bytes(packet))
        if self._size + size > self.max_bytes:
            raise RuntimeError("PCAP size limit reached; capture stopped")
        self._linktype = linktype
        self._writer.linktype = linktype
        self._writer.write(packet)
        self._size += size

    def __exit__(self, *args):
        try:
            if not self._writer.header_present:
                self._writer.linktype = self._linktype or 127
                self._writer.write_header(None)
        finally:
            self._writer.close()

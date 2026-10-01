"""Create a small, anonymous 802.11 PCAP without transmitting packets."""

import argparse
from pathlib import Path

from scapy.layers.dot11 import Dot11, Dot11Beacon, Dot11Deauth, Dot11Disas, RadioTap

from src.packet_capture.sources import PcapSink


AP = "02:00:00:00:00:01"
STA = "02:00:00:00:00:02"
OTHER_AP = "02:00:00:00:00:03"


def frame(subtype=12, *, bssid=AP, sequence=42, retry=False):
    header = Dot11(type=0, subtype=subtype, addr1=STA, addr2=bssid,
                   addr3=bssid, SC=sequence << 4, FCfield=8 if retry else 0)
    body = {8: Dot11Beacon(), 10: Dot11Disas(reason=8), 12: Dot11Deauth(reason=3)}[subtype]
    return RadioTap() / header / body


def fixture_packets():
    packets = [
        frame(8), frame(12), frame(12, retry=True), frame(10),
        frame(8, bssid=OTHER_AP),
        RadioTap() / Dot11(type=2, subtype=0, addr1=STA, addr2=AP, addr3=AP),
        RadioTap() / Dot11(type=1, subtype=13, addr1=STA),
    ]
    for packet, elapsed in zip(packets, (0, 0.1, 0.1, 0.3, 0.5, 0.6, 0.7)):
        packet.time = 1000 + elapsed
    return packets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new output PCAP; existing files are preserved")
    args = parser.parse_args()
    with PcapSink(args.path, max_bytes=1024 * 1024) as output:
        for packet in fixture_packets():
            output.write(packet)
    print("Created 7 packets: 2 Deauth, 1 Disassoc, 2 Beacon, 1 Data, 1 Control.")


if __name__ == "__main__":
    main()

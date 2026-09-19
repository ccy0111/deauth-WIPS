#!/usr/bin/env python3
# 역할: Passive 802.11 deauthentication/disassociation monitor
# 버전: Python 3.9+.(3.9 이상)

import argparse # --iface mon0, --duration 30
from collections import deque   # 최근 이벤트를 제한된 개수만 보관할 deque를 가져옵니다.
from contextlib import nullcontext # 특별한 처리를 하지 않는 with 문용 도구입니다. 실시간 화면을 사용하지 않을 때 필요합니다.
from dataclasses import dataclass # 프레임 정보 보관용 클래스를 간편하게 만드는 도구입니다.
from datetime import datetime # 캡처 시각을 14:12:25.962 같은 문자열로 바꿉니다.
from pathlib import Path # 파일 경로를 다룹니다.
import re # 정규표현식으로 MAC 주소 형식을 검사합니다.
import sys # 시스템 종료 코드를 운영체제에게 전달합니다.
import threading # 캡처와 화면 출력이 공유하는 데이터에 잠금장치를 사용합니다.
import time # 
from typing import Optional

# rich는 콘솔 화면에 표, 색상, 패널 등을 그리는 라이브러리입니다.
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.console import Group

# scapy는 패킷 캡처와 분석을 위한 라이브러리입니다. 무선 프레임을 수집하고 해석하는 데 사용됩니다.
from scapy.all import AsyncSniffer
from scapy.all import Dot11
from scapy.all import Dot11Deauth
from scapy.all import Dot11Disas
from scapy.all import PcapReader
from scapy.all import PcapWriter
from scapy.all import RadioTap # 신호 세기·주파수 등 캡처 메타데이터

# frame 하나의 정보를 보관하는 클래스
# frozen=True로 설정하면 인스턴스가 불변(immutable)하게 됩니다.
@dataclass(frozen=True)
class Frame:
    timestamp: float
    kind: str
    source: str
    destination: str
    bssid: str
    reason: Optional[int]
    protected: bool # Protected 비트 설정 여부
    rssi: Optional[int]
    frequency: Optional[int]
    sequence: int
    retry: bool

# 프레임을 해석하여 Frame 객체로 변환합니다. BSSID 필터링도 수행합니다.
def parse_frame(packet, bssid=None):
    """Only normal management headers have the addr3 BSSID mapping used here."""
    if not packet.haslayer(Dot11):
        return None
    header = packet[Dot11]
    if header.type != 0 or header.subtype not in (10, 12):
        return None
    address = (header.addr3 or "N/A").lower()
    if bssid and address != bssid.lower():
        return None
    protected = bool(int(header.FCfield) & 0x40)
    layer = Dot11Deauth if header.subtype == 12 else Dot11Disas
    # A protected body must not be interpreted as a plaintext reason code.
    reason = int(packet[layer].reason) if not protected and packet.haslayer(layer) else None
    radio = packet.getlayer(RadioTap)
    rssi = getattr(radio, "dBm_AntSignal", None) if radio else None
    frequency = getattr(radio, "ChannelFrequency", None) if radio else None
    return Frame(
        float(packet.time), "DEAUTH" if header.subtype == 12 else "DISASSOC",
        header.addr2 or "N/A", header.addr1 or "N/A", address,
        reason, protected, rssi, frequency, int(header.SC) >> 4,
        bool(int(header.FCfield) & 0x08),
    )


class Monitor:
    def __init__(self, rows, bssid=None, writer=None):
        self.events = deque(maxlen=rows)
        self.bssid = bssid
        self.writer = writer
        self.lock = threading.Lock()
        self.observed = 0
        self.counts = {"DEAUTH": 0, "DISASSOC": 0}
        self.started = time.monotonic()
        self.error = None

    def receive(self, packet):
        # Scapy callbacks run on its capture thread. Surface callback failures
        # explicitly rather than letting Scapy log and suppress them.
        try:
            event = parse_frame(packet, self.bssid)
            with self.lock:
                self.observed += 1
                if event is None:
                    return
                if self.writer is not None:
                    self.writer.write(packet)
                self.counts[event.kind] += 1
                self.events.append(event)
        except Exception as exc:
            self.error = exc

    def render(self, source, width=80):
        with self.lock:
            events = list(self.events)
            observed = self.observed
            counts = self.counts.copy()
        elapsed = int(time.monotonic() - self.started)
        info = Text(
            f"{source}\nBSSID: {self.bssid or 'ALL'}  |  Runtime: {elapsed}s\n"
            f"Observed: {observed}  |  Deauth: {counts['DEAUTH']}  |  "
            f"Disassoc: {counts['DISASSOC']}\n"
            "Passive observation only; displayed frames are not attack verdicts."
        )
        detailed = width >= 120
        table = Table(expand=True, padding=(0, 1) if detailed else (0, 0))
        labels = ["Time", "Type", "Source", "Destination", "Reason", "dBm"]
        if detailed:
            labels.extend(["MHz", "Seq", "Retry"])
        for label in labels:
            table.add_column(label, overflow="fold")
        for event in events:
            stamp = datetime.fromtimestamp(event.timestamp).strftime("%H:%M:%S.%f")[:-3]
            reason = "Protected" if event.protected else str(event.reason) if event.reason is not None else "Unreadable"
            cells = [
                stamp, event.kind, event.source, event.destination, reason,
                str(event.rssi) if event.rssi is not None else "N/A",
            ]
            if detailed:
                cells.extend([str(event.frequency) if event.frequency is not None else "N/A",
                              str(event.sequence), "yes" if event.retry else "no"])
            table.add_row(*cells,
                style="yellow" if event.kind == "DEAUTH" else "cyan",
            )
        return Group(Panel(info, title="802.11 Management Monitor"), table)


def mac_address(value):
    if not re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", value):
        raise argparse.ArgumentTypeError("BSSID must be a MAC address, e.g. 02:00:00:00:00:01")
    return value.lower()


def positive_integer(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--iface", help="Linux monitor-mode interface; configure channel before capture")
    source.add_argument("--read", type=Path, help="read an existing PCAP/PCAPNG instead of capturing")
    parser.add_argument("--bssid", type=mac_address, help="target BSSID; omit to observe all BSSIDs")
    parser.add_argument("--write", type=Path, help="save matching original frames to a NEW PCAP")
    parser.add_argument("--rows", type=positive_integer, default=15, help="number of recent events (default: 15)")
    parser.add_argument("--duration", type=positive_integer, help="live capture duration in seconds")
    parser.add_argument("--plain", action="store_true", help="print only the final table; useful for logs")
    args = parser.parse_args()
    if args.read and args.duration:
        parser.error("--duration is only available with --iface")
    if args.read and not args.read.is_file():
        parser.error(f"capture file does not exist: {args.read}")
    if args.read and args.write and args.read.resolve() == args.write.resolve():
        parser.error("input and output must be different files")
    return args


# 무선 USB 랜카드에서 프레임 수집
def run_live(args, monitor, refresh):
    sniffer = AsyncSniffer(iface=args.iface, prn=monitor.receive, store=False)
    sniffer.start()
    deadline = time.monotonic() + args.duration if args.duration else None
    try:
        while sniffer.thread.is_alive():
            if monitor.error:
                raise monitor.error
            refresh()
            if deadline is not None and time.monotonic() >= deadline:
                break
            time.sleep(0.25)
    finally:
        # stop_cb exists only once socket initialization has completed.
        # Waiting for initialization avoids the AsyncSniffer early-stop race.
        while sniffer.thread.is_alive() and not hasattr(sniffer, "stop_cb"):
            time.sleep(0.05)
        if sniffer.running and sniffer.thread.is_alive():
            sniffer.stop(join=True)
        else:
            sniffer.join()  # Re-raise socket/permission/interface errors.
    if monitor.error:
        raise monitor.error


def main():
    args = arguments()
    console = Console()
    output = None
    writer = None
    monitor = None
    result = 0
    source = f"File: {args.read}" if args.read else f"Interface: {args.iface} (channel configured externally)"
    try:
        if args.write:
            # Exclusive creation protects existing captures and input files.
            output = args.write.open("xb")
            writer = PcapWriter(output, sync=True)
        monitor = Monitor(args.rows, args.bssid, writer)
        display = Live(console=console, auto_refresh=False, transient=True) if not args.plain and console.is_terminal else nullcontext()
        with display as live:
            last_refresh = 0.0

            def refresh():
                nonlocal last_refresh
                now = time.monotonic()
                if now - last_refresh >= 0.25:
                    if not args.plain and console.is_terminal:
                        live.update(monitor.render(source, console.width), refresh=True)
                    last_refresh = now

            if args.read:
                with PcapReader(str(args.read)) as reader:
                    for packet in reader:
                        monitor.receive(packet)
                        if monitor.error:
                            raise monitor.error
                        refresh()
            else:
                run_live(args, monitor, refresh)
    except KeyboardInterrupt:
        console.print("Capture stopped.")
    except Exception as exc:
        console.print(Text(f"Error: {exc}", style="red"))
        if args.iface:
            console.print("Check the interface name, capture permissions, USB passthrough and monitor mode.")
        result = 1
    finally:
        if writer is not None:
            # Create a valid, empty 802.11 PCAP when no matching frames arrived.
            if not writer.header_present:
                writer.linktype = 127  # DLT_IEEE802_11_RADIO
                writer.write_header(None)
            writer.close()
        elif output is not None:
            output.close()
    if monitor is not None:
        console.print(monitor.render(source, console.width))
        if args.write:
            console.print(Text(f"PCAP: {args.write}"))
    return result


if __name__ == "__main__":
    sys.exit(main())

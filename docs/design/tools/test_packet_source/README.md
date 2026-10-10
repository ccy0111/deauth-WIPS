# Test Packet Source

## Purpose

The Test Packet Source provides deterministic raw IEEE 802.11 management
frames at the same input boundary used by the production Packet Capture layer.
It supports the scenarios in
[`pipeline-black-box-testing.md`](../../design/system_architecture/bootstrap/pipeline-black-box-testing.md)
without transmitting packets or requiring a wireless adapter.

The tool belongs to `tools/test_packet_source/`. It is test infrastructure and
is not part of the deployed `wipsd` runtime.

## Boundary

```text
scheduled raw Scapy frames
        |
        v
TestPacketSource (PacketSource protocol)
        |
        v
production PacketCapture -> NormalizedEvent queue
```

The source replaces only the external packet stream. The production
`PacketCapture` still performs filtering, address extraction, event-time
assignment, record numbering, queue delivery, and failure conversion. The tool
does not construct `NormalizedEvent` or `DetectionResult` values.

It is receive-only. It does not open a monitor interface, create a raw socket,
change a channel, or transmit Deauthentication frames.

## Public API

```python
from tools.test_packet_source import (
    ScheduledPacket,
    TestPacketSource,
    deauthentication_frame,
)

source = TestPacketSource(
    [
        ScheduledPacket(0.00, deauthentication_frame(1)),
        ScheduledPacket(0.05, deauthentication_frame(2)),
    ],
    session_clock,
    remain_open=True,
)
```

`ScheduledPacket.at` is a nonnegative session-relative time. Entries must be in
nondecreasing order. When a packet is not yet due, `read(timeout)` waits for no
longer than the requested timeout and returns `None`, like an idle live source.

`remain_open=True` keeps the source idle after all scheduled packets have been
delivered. This lets a normal `wipsd` test verify that the daemon remains alive
until `SIGTERM`. `remain_open=False` raises `StopIteration` after the last
packet and is intended for bounded component validation.

For `BB-F01`, set `failure_at` and optionally `failure`. Once the shared clock
reaches that time, the next read raises the configured error. Production
`PacketCapture` converts it into a redacted `ComponentFailure`.

Frame builders use locally administered anonymous addresses. They support
sequence number, retry flag, alternate BSSID, and a `missing_bssid=True` mode
that preserves SA and DA while omitting the BSSID field for `BB-P06`. Beacon
and Disassociation builders are available for filter tests.

## Validation

From the repository root, run:

```bash
PYTHONPATH=src .venv/bin/python -m tools.test_packet_source.validate
PYTHONPATH=src .venv/bin/python -m unittest tools.test_packet_source.test_source -v
```

The validator schedules Beacon, Disassociation, original Deauthentication, and
retry Deauthentication frames through the real `PacketCapture` with its
production `deauth` filter. It checks that only both Deauthentication frames
are normalized, their sequence and retry fields survive, idle capture can be
stopped, the source closes, and no failure is emitted.

The unit tests also cover bounded idle reads, finite-source completion,
controlled fatal failure and MAC-address redaction, raw-frame filtering, and
invalid schedules.

## Use in the pipeline black-box suite

The future pipeline launcher should inject this source at Bootstrap's external
source-construction boundary and give it the same session clock used by
Packet Capture and Detector. Other substitutions should be limited to isolated
record directories and the Notification Bridge test receiver.

Pipeline assertions must continue to inspect only completed record files,
notification socket messages, process liveness, and exit code. They must not
inspect this source's delivery counter or the internal event queue when deciding
whether a black-box scenario passed.

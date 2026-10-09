# Test Packet Source

`TestPacketSource` supplies scheduled raw IEEE 802.11 management frames to the
service `PacketCapture` boundary. It is intended for deterministic integration
and `wipsd` black-box tests. It never opens a wireless interface or transmits a
packet.

The public API is exported from `tools.test_packet_source`:

- `ScheduledPacket(at, packet)` associates a raw Scapy packet with a
  session-relative delivery time.
- `TestPacketSource(packets, clock, ...)` implements the service
  `PacketSource` protocol.
- Frame builders create Deauthentication, Disassociation, and Beacon inputs
  with anonymous locally administered addresses.
- `failure_at` injects one fatal source read error for pipeline failure tests.
- `remain_open=True` keeps returning bounded idle reads after the last packet,
  matching a live capture source.

Run the boundary validation and unit tests from the repository root:

```bash
PYTHONPATH=src .venv/bin/python -m tools.test_packet_source.validate
PYTHONPATH=src .venv/bin/python -m unittest tools.test_packet_source.test_source -v
```

See [`docs/tools/test_packet_source/README.md`](../../docs/tools/test_packet_source/README.md)
for the design boundary and black-box-test usage.

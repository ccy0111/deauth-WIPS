# Mock Packet Streamer

This Python-only CLI sends timed synthetic Deauth stimuli to a local Unix datagram socket. It prints the sequence number and running count of successfully sent packets. The default repeats four-packet cycles separated by eight seconds of silence.

```bash
deauth-wips-mock-streamer --rate 20 --once
deauth-wips-mock-streamer --rate 20 --count 12
```

`--rate` accepts 1–100 packets per second. `--once` sends one cycle and `--count` sends a fixed number. `Ctrl+C` stops repeating mode.

## Local test channel

A receiver binds `$XDG_RUNTIME_DIR/deauth-wips-demo/input.sock`, with `/run/user/<uid>` as the runtime-directory fallback. Each datagram is an ASCII `DEAUTH1 <sequence>` stimulus, with a sequence in `0–4095` and no terminator. The synthetic stimulus carries no device address or over-the-air frame bytes.

Run from source with `python3 cmd/deauth-wips-mock-streamer`. Build the independent Debian package with `python3 cmd/build-demo-release`, or test against a standalone receiver with `python3 -m unittest discover -s tools/demo_packet_stream -v`.

# Local Synthetic Input

The local input channel is a Unix datagram socket at `/run/deauth-wips/input.sock`. A packet stimulus is one ASCII datagram containing `DEAUTH1 <sequence>`, with a decimal sequence in `0–4095` and no terminator. The receiver converts valid stimuli to anonymous in-memory fixtures.

The product opens the channel only when `packet_capture.source = "local"`. On Linux, it accepts the sender UID configured in `notification.user_id` and discards invalid or truncated datagrams. systemd creates the daemon-owned `/run/deauth-wips/` directory. The sender uses only the socket address and the datagram format.

Both input modes use `wipsd.service` and the same monitoring controls. Local records go to `/var/lib/deauth-wips/records/local-input/attacks/` and `/var/log/deauth-wips/local-input/failures/`. Local notifications go through the normal user bridge with a `[TEST]` prefix. Stop monitoring before changing the input source.

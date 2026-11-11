"""Receive synthetic stimuli on a private Unix datagram socket."""

from contextlib import ExitStack
import fcntl
import os
from pathlib import Path
import re
import socket
import stat

from scapy.layers.dot11 import Dot11, Dot11Deauth, RadioTap


_STIMULUS = re.compile(rb"DEAUTH1 ([0-9]{1,4})")


class LocalMockSource:
    """Turn bounded local test messages into anonymous in-memory frames."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.path = directory / "input.sock"

    def __enter__(self):
        with ExitStack() as stack:
            lock = os.open(self.directory / "input.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
            stack.callback(os.close, lock)
            info = os.fstat(lock)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise PermissionError("invalid demo lock file")
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError("a demo is already running for this user") from error

            try:
                previous = self.path.lstat()
            except FileNotFoundError:
                pass
            else:
                if not stat.S_ISSOCK(previous.st_mode) or previous.st_uid != os.geteuid():
                    raise PermissionError("invalid mock input socket path")
                self.path.unlink()

            self._socket = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
            self._socket.bind(str(self.path))
            bound = self.path.lstat()
            stack.callback(self._unlink_socket, bound.st_dev, bound.st_ino)
            self.path.chmod(0o600)
            self._resources = stack.pop_all()
        return self

    def _unlink_socket(self, device: int, inode: int) -> None:
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return
        if (info.st_dev, info.st_ino) == (device, inode):
            self.path.unlink()

    def __exit__(self, *_args) -> None:
        self._resources.close()

    def read(self, timeout: float):
        self._socket.settimeout(timeout)
        try:
            payload = self._socket.recv(64)
        except (TimeoutError, BlockingIOError):
            return None
        match = _STIMULUS.fullmatch(payload)
        if match is None or (sequence := int(match[1])) > 4095:
            return None
        return RadioTap() / Dot11(
            type=0, subtype=12, addr1="02:00:00:00:00:02",
            addr2="02:00:00:00:00:01", addr3="02:00:00:00:00:01", SC=sequence << 4,
        ) / Dot11Deauth(reason=3)

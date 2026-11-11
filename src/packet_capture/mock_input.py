"""Receive synthetic stimuli on a local Unix datagram socket."""

from array import array
from contextlib import ExitStack
import fcntl
import os
from pathlib import Path
import re
import socket
import stat
import struct

from scapy.layers.dot11 import Dot11, Dot11Deauth, RadioTap


_STIMULUS = re.compile(rb"DEAUTH1 ([0-9]{1,4})")
_CREDENTIALS = struct.Struct("iII")
DEFAULT_INPUT_DIRECTORY = Path("/run/deauth-wips")


class LocalMockSource:
    """Turn bounded local test messages into anonymous in-memory frames."""

    def __init__(self, directory: Path, *, allowed_uid: int) -> None:
        self.directory = directory
        self.path = directory / "input.sock"
        self.allowed_uid = allowed_uid
        self._check_credentials = hasattr(socket, "SO_PASSCRED") and hasattr(socket, "SCM_CREDENTIALS")

    def __enter__(self):
        directory = self.directory.lstat()
        owner = os.geteuid()
        if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != owner or directory.st_mode & 0o022:
            raise PermissionError("local input requires a service-owned runtime directory")
        if not self._check_credentials and (self.allowed_uid != owner or directory.st_mode & 0o077):
            raise PermissionError("local input requires sender credentials or a private same-user directory")

        with ExitStack() as stack:
            lock = os.open(self.directory / "input.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
            stack.callback(os.close, lock)
            info = os.fstat(lock)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise PermissionError("invalid local input lock file")
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError("the local input channel is already in use") from error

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
            if self._check_credentials:
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            self.path.chmod(0o600 if self.allowed_uid == owner else 0o622)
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
            payload = self._receive()
        except (TimeoutError, BlockingIOError):
            return None
        match = _STIMULUS.fullmatch(payload) if payload is not None else None
        if match is None or (sequence := int(match[1])) > 4095:
            return None
        return RadioTap() / Dot11(
            type=0, subtype=12, addr1="02:00:00:00:00:02",
            addr2="02:00:00:00:00:01", addr3="02:00:00:00:00:01", SC=sequence << 4,
        ) / Dot11Deauth(reason=3)

    def _receive(self) -> bytes | None:
        if not self._check_credentials:
            return self._socket.recv(64)

        payload, control, flags, _ = self._socket.recvmsg(
            64, socket.CMSG_SPACE(_CREDENTIALS.size), getattr(socket, "MSG_CMSG_CLOEXEC", 0),
        )
        sender_uid = None
        unexpected = False
        for level, kind, data in control:
            if level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS and len(data) == _CREDENTIALS.size:
                _, sender_uid, _ = _CREDENTIALS.unpack(data)
            else:
                unexpected = True
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    descriptors = array("i")
                    size = descriptors.itemsize
                    descriptors.frombytes(data[:len(data) // size * size])
                    for descriptor in descriptors:
                        os.close(descriptor)
        if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) or unexpected or sender_uid != self.allowed_uid:
            return None
        return payload

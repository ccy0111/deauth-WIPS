"""Linux peer credentials and ownership-aware Unix listener management."""

from __future__ import annotations

import asyncio
import errno
import fcntl
import os
from pathlib import Path
import socket
import stat
import struct

from .config import RUNTIME_DIRECTORY_MODE, SOCKET_MODE, SOCKET_PROBE_TIMEOUT_SECONDS


def peer_uid(connection: socket.socket) -> int:
    credentials = connection.getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
    )
    _, uid, _ = struct.unpack("3i", credentials)
    return uid


def _identity(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode), info.st_uid


class LocalListener:
    def __init__(self, path: Path, uid: int) -> None:
        self.path = path
        self.uid = uid
        self.socket: socket.socket | None = None
        self._directory_fd: int | None = None
        self._socket_identity: tuple[int, int, int, int] | None = None

    def _prepare_directory(self) -> None:
        directory = self.path.parent
        created = False
        try:
            directory.mkdir(mode=RUNTIME_DIRECTORY_MODE)
            created = True
        except FileExistsError:
            pass
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != self.uid
            or stat.S_IMODE(info.st_mode) != RUNTIME_DIRECTORY_MODE
        ):
            if created and _identity(directory.lstat()) == _identity(info):
                directory.rmdir()  # Only our newly created, still empty path.
            raise PermissionError("runtime_directory")
        self._directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        if _identity(os.fstat(self._directory_fd)) != _identity(info):
            raise PermissionError("runtime_directory_changed")
        # Serialize the bind-to-listen gap too: a concurrent launch must not
        # mistake our newly bound socket for stale state. No extra lock file.
        fcntl.flock(self._directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _stat_socket(self) -> os.stat_result:
        return os.stat(self.path.name, dir_fd=self._directory_fd, follow_symlinks=False)

    async def _remove_stale_socket(self) -> None:
        try:
            original = self._stat_socket()
        except FileNotFoundError:
            return
        if not stat.S_ISSOCK(original.st_mode) or original.st_uid != self.uid:
            raise PermissionError("existing_socket")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.setblocking(False)
            try:
                await asyncio.wait_for(
                    asyncio.get_running_loop().sock_connect(probe, str(self.path)),
                    SOCKET_PROBE_TIMEOUT_SECONDS,
                )
            except OSError as error:
                if error.errno == errno.ENOENT:
                    return
                if error.errno != errno.ECONNREFUSED:
                    raise
            else:
                raise FileExistsError("active_bridge")
        if _identity(self._stat_socket()) != _identity(original):
            raise PermissionError("existing_socket_changed")
        os.unlink(self.path.name, dir_fd=self._directory_fd)

    async def open(self) -> socket.socket:
        self._prepare_directory()
        await self._remove_stale_socket()
        assert self._directory_fd is not None
        if _identity(self.path.parent.lstat()) != _identity(os.fstat(self._directory_fd)):
            raise PermissionError("runtime_directory_changed")
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.setblocking(False)
        self.socket.bind(str(self.path))
        info = self._stat_socket()
        self._socket_identity = _identity(info)
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != self.uid:
            raise PermissionError("bound_socket")
        os.chmod(self.path.name, SOCKET_MODE, dir_fd=self._directory_fd, follow_symlinks=False)
        verified = self._stat_socket()
        if _identity(verified) != self._socket_identity or stat.S_IMODE(verified.st_mode) != SOCKET_MODE:
            raise PermissionError("bound_socket_changed")
        self.socket.listen()
        return self.socket

    def stop_accepting(self) -> None:
        if self.socket is not None:
            self.socket.close()
            self.socket = None

    def close(self) -> None:
        self.stop_accepting()
        try:
            if self._socket_identity is not None:
                try:
                    info = self._stat_socket()
                except FileNotFoundError:
                    pass
                else:
                    if _identity(info) == self._socket_identity:
                        os.unlink(self.path.name, dir_fd=self._directory_fd)
        finally:
            self._socket_identity = None
            if self._directory_fd is not None:
                os.close(self._directory_fd)
                self._directory_fd = None

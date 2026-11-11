"""Reproducible release assembly for the Kali Linux product."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile


PACKAGE_NAME = "deauth-wips"
_VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_RUNTIME_PACKAGES = (
    "bootstrap",
    "contracts",
    "desk_app",
    "detector",
    "event_handler",
    "notification_bridge",
    "packet_capture",
)
_COMMANDS = (
    "configure-wips",
    "desk-app",
    "notification-bridge",
    "wipsctl",
    "wipsd",
)
_SOURCE_ITEMS = (
    "src",
    "cmd",
    "config",
    "docs/design/system_architecture",
    "docs/deployment",
    "tools/demo_packet_stream",
    "LICENSE",
    "README.md",
    "VERSION",
    "requirements-runtime.txt",
    "requirements.txt",
)
_IGNORED_NAMES = {"__pycache__", ".DS_Store"}


class BuildError(RuntimeError):
    """Raised when a release cannot be assembled safely."""


@dataclass(frozen=True, slots=True)
class BuildResult:
    version: str
    output_directory: Path
    artifacts: tuple[Path, ...]
    staging_directory: Path | None = None


def build_release(
    repository_root: Path,
    *,
    output_root: Path | None = None,
    stage_only: bool = False,
    allow_dirty: bool = False,
    force: bool = False,
    source_date_epoch: int | None = None,
) -> BuildResult:
    """Create one versioned release directory from the repository sources."""

    root = repository_root.resolve()
    _require_repository(root)
    version = _read_version(root / "VERSION")
    package_version = _product_package_version(root, version)
    if not allow_dirty:
        _require_clean_tree(root)

    dpkg_deb = None if stage_only else shutil.which("dpkg-deb")
    if not stage_only and dpkg_deb is None:
        raise BuildError("dpkg-deb is required; build the package on Kali or Debian")

    release_root = (output_root or root / "release").resolve()
    output_directory = release_root / package_version
    _prepare_output_directory(output_directory, release_root, force=force)

    epoch = source_date_epoch if source_date_epoch is not None else _git_epoch(root)
    if epoch < 0:
        raise BuildError("SOURCE_DATE_EPOCH cannot be negative")

    source_archive = output_directory / f"{PACKAGE_NAME}-{package_version}-source.tar.gz"
    release_notes = output_directory / "RELEASE_NOTES.md"
    _write_source_archive(root, source_archive, version=package_version, epoch=epoch)
    _write_release_notes(release_notes, version=version)

    if stage_only:
        staging_directory = output_directory / "package-root"
        _stage_package(root, staging_directory, version=package_version, epoch=epoch)
        _write_checksums(output_directory, (source_archive,))
        return BuildResult(
            version=package_version,
            output_directory=output_directory,
            artifacts=(source_archive, release_notes, output_directory / "SHA256SUMS"),
            staging_directory=staging_directory,
        )

    with tempfile.TemporaryDirectory(prefix="deauth-wips-build-") as temporary:
        staging_directory = Path(temporary) / "package-root"
        _stage_package(root, staging_directory, version=package_version, epoch=epoch)
        package_path = output_directory / f"{PACKAGE_NAME}_{package_version}_all.deb"
        environment = dict(os.environ)
        environment["SOURCE_DATE_EPOCH"] = str(epoch)
        result = subprocess.run(
            [dpkg_deb, "--root-owner-group", "--build", str(staging_directory), str(package_path)],
            check=False,
            capture_output=True,
            text=True,
            env=environment,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            raise BuildError(f"dpkg-deb failed: {detail}")

    checksum_path = output_directory / "SHA256SUMS"
    _write_checksums(output_directory, (package_path, source_archive))
    return BuildResult(
        version=package_version,
        output_directory=output_directory,
        artifacts=(package_path, source_archive, release_notes, checksum_path),
    )


def _require_repository(root: Path) -> None:
    required = ("VERSION", "LICENSE", "src", "cmd", "config", "docs")
    missing = [name for name in required if not (root / name).exists()]
    if missing:
        raise BuildError(f"repository is missing: {', '.join(missing)}")


def _read_version(path: Path) -> str:
    version = path.read_text(encoding="utf-8").strip()
    if not _VERSION_PATTERN.fullmatch(version):
        raise BuildError("VERSION must contain a stable semantic version such as 0.1.0")
    return version


def _product_package_version(root: Path, version: str) -> str:
    path = root / "config/debian/product-revision"
    if not path.is_file():
        return version
    revision = path.read_text(encoding="utf-8").strip()
    if re.fullmatch(r"[1-9][0-9]*", revision) is None:
        raise BuildError("config/debian/product-revision must contain a positive integer")
    return f"{version}-{revision}"


def _require_clean_tree(root: Path) -> None:
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=normal"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise BuildError("could not inspect the Git working tree")
    changes = [
        line
        for line in result.stdout.splitlines()
        if not (line.startswith("?? ") and line[3:].startswith("release/"))
    ]
    if changes:
        raise BuildError("refusing to release from a dirty Git working tree; commit changes first")


def _prepare_output_directory(output: Path, release_root: Path, *, force: bool) -> None:
    release_root.mkdir(parents=True, exist_ok=True)
    if output.parent != release_root:
        raise BuildError("release output escaped the configured release directory")
    if output.exists():
        if not force:
            raise BuildError(f"release directory already exists: {output}")
        shutil.rmtree(output)
    output.mkdir(mode=0o755)


def _git_epoch(root: Path) -> int:
    override = os.environ.get("SOURCE_DATE_EPOCH")
    if override is not None:
        try:
            value = int(override)
        except ValueError as error:
            raise BuildError("SOURCE_DATE_EPOCH must be an integer") from error
        return value
    result = subprocess.run(
        ["git", "log", "-1", "--format=%ct"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode or not result.stdout.strip().isdecimal():
        raise BuildError("could not determine the release timestamp from Git")
    return int(result.stdout.strip())


def _stage_package(root: Path, stage: Path, *, version: str, epoch: int) -> None:
    application_root = stage / "opt/deauth-wips"
    source_root = application_root / "src"
    command_root = application_root / "cmd"
    source_root.mkdir(parents=True)
    command_root.mkdir(parents=True)

    for package in _RUNTIME_PACKAGES:
        _copy_tree(root / "src" / package, source_root / package)
    for command in _COMMANDS:
        target = command_root / command
        shutil.copy2(root / "cmd" / command, target)
        target.chmod(0o755)
    shutil.copy2(root / "VERSION", application_root / "VERSION")

    configuration_root = stage / "etc/deauth-wips"
    configuration_root.mkdir(parents=True)
    shutil.copy2(root / "config/wipsd.example.toml", configuration_root / "wipsd.toml")
    (configuration_root / "wipsd.toml").chmod(0o644)

    _copy_file(root / "config/wipsd.service", stage / "usr/lib/systemd/system/wipsd.service")
    _copy_file(
        root / "config/deauth-wips-notification-bridge.service",
        stage / "usr/lib/systemd/user/deauth-wips-notification-bridge.service",
    )
    _copy_file(root / "config/deauth-wips.desktop", stage / "usr/share/applications/deauth-wips.desktop")
    _copy_file(
        root / "config/io.github.ccy0111.deauth-wips.policy",
        stage / "usr/share/polkit-1/actions/io.github.ccy0111.deauth-wips.policy",
    )

    icon = root / "assets/deauth-wips.svg"
    if icon.is_file():
        _copy_file(
            icon,
            stage / "usr/share/icons/hicolor/scalable/apps/deauth-wips.svg",
        )

    binary_root = stage / "usr/bin"
    binary_root.mkdir(parents=True)
    (binary_root / "deauth-wips").symlink_to("/opt/deauth-wips/cmd/desk-app")
    (binary_root / "deauth-wips-configure").symlink_to(
        "/opt/deauth-wips/cmd/configure-wips"
    )

    documentation_root = stage / "usr/share/doc/deauth-wips"
    documentation_root.mkdir(parents=True)
    shutil.copy2(root / "LICENSE", documentation_root / "LICENSE")
    shutil.copy2(root / "config/debian/copyright", documentation_root / "copyright")
    shutil.copy2(root / "config/debian/README.Debian", documentation_root / "README.Debian")
    _write_changelog(documentation_root / "changelog.Debian.gz", version=version, epoch=epoch)

    metadata_root = stage / "DEBIAN"
    metadata_root.mkdir(mode=0o755)
    installed_size = _installed_size_kib(stage)
    control_template = (root / "config/debian/control.in").read_text(encoding="utf-8")
    control = control_template.replace("@VERSION@", version).replace(
        "@INSTALLED_SIZE@", str(installed_size)
    )
    (metadata_root / "control").write_text(control, encoding="utf-8")
    shutil.copy2(root / "config/debian/conffiles", metadata_root / "conffiles")
    for script in ("postinst", "prerm", "postrm"):
        target = metadata_root / script
        shutil.copy2(root / "config/debian" / script, target)
        target.chmod(0o755)

    _normalize_mtimes(stage, epoch)


def _copy_tree(source: Path, target: Path) -> None:
    if not source.is_dir():
        raise BuildError(f"missing runtime package: {source}")
    shutil.copytree(source, target, ignore=_ignore_build_files)


def _ignore_build_files(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in _IGNORED_NAMES or name.endswith((".pyc", ".pyo"))
    }


def _copy_file(source: Path, target: Path) -> None:
    if not source.is_file():
        raise BuildError(f"missing package resource: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _installed_size_kib(stage: Path) -> int:
    size = sum(
        path.stat().st_size
        for path in stage.rglob("*")
        if path.is_file() and "DEBIAN" not in path.relative_to(stage).parts
    )
    return max(1, (size + 1023) // 1024)


def _write_changelog(path: Path, *, version: str, epoch: int) -> None:
    stamp = datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    contents = (
        f"deauth-wips ({version}) unstable; urgency=medium\n\n"
        "  * Package Deauth WIPS.\n\n"
        f" -- deauth-WIPS contributors <ccy0111@users.noreply.github.com>  {stamp}\n"
    ).encode("utf-8")
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=epoch) as compressed:
            compressed.write(contents)
    path.chmod(0o644)


def _normalize_mtimes(root: Path, epoch: int) -> None:
    paths = sorted(root.rglob("*"), key=lambda path: len(path.parts), reverse=True)
    for path in paths:
        if not path.is_symlink():
            os.utime(path, (epoch, epoch))
    os.utime(root, (epoch, epoch))


def _write_source_archive(
    root: Path, output: Path, *, version: str, epoch: int,
    package_name: str = PACKAGE_NAME, source_items: tuple[str, ...] = _SOURCE_ITEMS,
) -> None:
    prefix = f"{package_name}-{version}"
    with output.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=epoch) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for relative in _source_paths(root, source_items):
                    source = root / relative
                    archive_name = f"{prefix}/{relative.as_posix()}"
                    information = archive.gettarinfo(str(source), arcname=archive_name)
                    information.uid = 0
                    information.gid = 0
                    information.uname = "root"
                    information.gname = "root"
                    information.mtime = epoch
                    if source.is_file():
                        with source.open("rb") as stream:
                            archive.addfile(information, stream)
                    else:
                        archive.addfile(information)


def _source_paths(root: Path, items: tuple[str, ...]) -> list[Path]:
    paths: set[Path] = set()
    for item in items:
        source = root / item
        if not source.exists():
            raise BuildError(f"missing corresponding source item: {item}")
        relative = Path(item)
        paths.add(relative)
        if source.is_dir():
            for child in source.rglob("*"):
                child_relative = child.relative_to(root)
                if _include_source_path(child_relative):
                    paths.add(child_relative)
    return sorted(paths, key=lambda path: path.as_posix())


def _include_source_path(path: Path) -> bool:
    return not any(part in _IGNORED_NAMES for part in path.parts) and not path.name.endswith(
        (".pyc", ".pyo")
    )


def _write_release_notes(output: Path, *, version: str) -> None:
    contents = f"""# Deauth WIPS {version}

- **Deauth WIPS** — A Linux desktop app and background service for detecting Wi-Fi deauthentication activity and displaying alerts.
- **Mock Packet Streamer** — A standalone CLI for sending synthetic Deauth input over a local test channel.
- **Source Archive** — Source code, build scripts, and licensing for both packages.
"""
    output.write_text(contents, encoding="utf-8")


def _write_checksums(
    output_directory: Path, artifacts: tuple[Path, ...], *, filename: str = "SHA256SUMS"
) -> None:
    lines = []
    for artifact in sorted(artifacts, key=lambda path: path.name):
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        lines.append(f"{digest}  {artifact.name}")
    (output_directory / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")

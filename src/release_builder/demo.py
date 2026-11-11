"""Build an optional demo package alongside the matching product release."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .builder import (
    BuildError,
    _copy_file,
    _git_epoch,
    _normalize_mtimes,
    _prepare_output_directory,
    _read_version,
    _write_checksums,
    _write_source_archive,
)


PACKAGE = "deauth-wips-mock-streamer"
SOURCE_ITEMS = (
    "LICENSE", "VERSION", "cmd/build-demo-release", "cmd/deauth-wips-mock-streamer",
    "config/debian/copyright", "config/debian/demo-control.in",
    "src/release_builder", "tools/demo_packet_stream",
)


def build_demo(root: Path, output_root: Path) -> Path:
    version = _read_version(root / "VERSION")
    dpkg_deb = shutil.which("dpkg-deb")
    if dpkg_deb is None:
        raise BuildError("dpkg-deb is required to build the demo package")
    epoch = _git_epoch(root) if (root / ".git").exists() or "SOURCE_DATE_EPOCH" in os.environ else 0
    if epoch < 0:
        raise BuildError("SOURCE_DATE_EPOCH cannot be negative")

    output = output_root.resolve() / version / "mock-streamer"
    if output.exists():
        raise BuildError(f"demo output already exists: {output}")

    with tempfile.TemporaryDirectory(prefix="deauth-wips-demo-build-") as temp:
        work = Path(temp)
        stage = work / "package-root"
        _stage_demo(root, stage, version)
        _normalize_mtimes(stage, epoch)
        package = work / f"{PACKAGE}_{version}_all.deb"
        result = subprocess.run(
            [dpkg_deb, "--root-owner-group", "--build", str(stage), str(package)],
            check=False, capture_output=True, text=True,
            env=dict(os.environ, SOURCE_DATE_EPOCH=str(epoch)),
        )
        if result.returncode != 0:
            raise BuildError(result.stderr.strip() or "dpkg-deb failed")
        archive = work / f"{PACKAGE}-{version}-source.tar.gz"
        _write_source_archive(root, archive, version=version, epoch=epoch,
                              package_name=PACKAGE, source_items=SOURCE_ITEMS)
        _write_checksums(work, (archive, package), filename="SHA256SUMS.demo")
        _prepare_output_directory(output, output.parent, force=False)
        for artifact in (package, archive, work / "SHA256SUMS.demo"):
            shutil.move(artifact, output / artifact.name)
    return output


def _stage_demo(root: Path, stage: Path, version: str) -> None:
    application = stage / "opt" / PACKAGE
    command = application / "cmd" / PACKAGE
    _copy_file(root / "cmd" / PACKAGE, command)
    command.chmod(0o755)
    _copy_file(root / "VERSION", application / "VERSION")
    module = Path("tools/demo_packet_stream/__init__.py")
    _copy_file(root / module, application / module)

    binaries = stage / "usr/bin"
    binaries.mkdir(parents=True)
    (binaries / PACKAGE).symlink_to(f"/opt/{PACKAGE}/cmd/{PACKAGE}")

    documentation = stage / "usr/share/doc" / PACKAGE
    _copy_file(root / "LICENSE", documentation / "LICENSE")
    _copy_file(root / "tools/demo_packet_stream/README.md", documentation / "README.md")
    copyright_text = (root / "config/debian/copyright").read_text(encoding="utf-8")
    (documentation / "copyright").write_text(
        copyright_text.replace("/doc/deauth-wips/", f"/doc/{PACKAGE}/"), encoding="utf-8",
    )

    metadata = stage / "DEBIAN"
    metadata.mkdir()
    control = (root / "config/debian/demo-control.in").read_text(encoding="utf-8")
    (metadata / "control").write_text(control.replace("@VERSION@", version), encoding="utf-8")

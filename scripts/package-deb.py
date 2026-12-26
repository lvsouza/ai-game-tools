#!/usr/bin/env python3
"""Build the Linux x86_64 .deb package for the AIGameTools CLI.

Usage: python3 scripts/package-deb.py [--binary PATH] [--output PATH]

Writes dist/aigametools-<version>-linux-x86_64.deb and its .sha256 checksum.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CLI_DIR = ROOT_DIR / "src" / "cli"
DIST_DIR = ROOT_DIR / "dist"
MUSL_TARGET = "x86_64-unknown-linux-musl"
MUSL_BIN = CLI_DIR / "target" / MUSL_TARGET / "release" / "aigametools"
HOST_BIN = CLI_DIR / "target" / "release" / "aigametools"


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def read_version() -> str:
    version = (ROOT_DIR / "VERSION").read_text(encoding="utf-8").strip()
    if not version:
        fail("VERSION is empty")
    return version


def debian_version(version: str) -> str:
    return version.replace("-", "~", 1)


def musl_available() -> bool:
    rustup = shutil.which("rustup")
    if not rustup:
        return False
    result = subprocess.run(
        [rustup, "target", "list", "--installed"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and MUSL_TARGET in result.stdout.split()


def build_cli() -> Path:
    cargo = shutil.which("cargo")
    if not cargo:
        fail("cargo not found and no compiled CLI binary available")
    if musl_available():
        command = [
            cargo,
            "build",
            "--release",
            "--manifest-path",
            str(CLI_DIR / "Cargo.toml"),
            "--target",
            MUSL_TARGET,
        ]
        binary = MUSL_BIN
    else:
        command = [
            cargo,
            "build",
            "--release",
            "--manifest-path",
            str(CLI_DIR / "Cargo.toml"),
        ]
        binary = HOST_BIN
    result = subprocess.run(command, cwd=ROOT_DIR)
    if result.returncode != 0 or not binary.is_file():
        fail(f"failed to build CLI binary: {binary}")
    return binary


def read_binary_version(binary: Path) -> str | None:
    try:
        result = subprocess.run(
            [str(binary), "version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    parts = result.stdout.strip().split()
    return parts[0] if parts else None


def resolve_binary(override: str | None, version: str) -> Path:
    if override:
        binary = Path(override).resolve()
        if not binary.is_file():
            fail(f"binary not found: {binary}")
        return binary
    if MUSL_BIN.is_file() and read_binary_version(MUSL_BIN) == version:
        return MUSL_BIN
    return build_cli()


def tar_info(name: str, mode: int, size: int = 0) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.mode = mode
    info.size = size
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    info.mtime = 0
    return info


def make_tar_gz(entries: list[tuple[str, int, bytes | None]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.GNU_FORMAT) as tar:
        for name, mode, data in entries:
            if data is None:
                tar.addfile(tar_info(name, mode))
            else:
                info = tar_info(name, mode, len(data))
                tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def ar_archive(members: list[tuple[str, bytes]]) -> bytes:
    parts = [b"!<arch>\n"]
    for name, data in members:
        header = (
            f"{name + '/':<16}{0:<12}{0:<6}{0:<6}"
            f"{'100644':<8}{len(data):<10}`\n"
        ).encode("ascii")
        parts.append(header)
        parts.append(data)
        if len(data) % 2:
            parts.append(b"\n")
    return b"".join(parts)


def build_package(binary: Path, output: Path, version: str) -> None:
    desktop = (ROOT_DIR / "appimage" / "aigametools.desktop").read_bytes()
    icon = (ROOT_DIR / "appimage" / "aigametools.png").read_bytes()
    license_text = (ROOT_DIR / "LICENSE").read_bytes()
    cli_bytes = binary.read_bytes()

    data_files: list[tuple[str, int, bytes]] = [
        ("usr/bin/aigametools", 0o755, cli_bytes),
        ("usr/share/applications/aigametools.desktop", 0o644, desktop),
        ("usr/share/icons/hicolor/512x512/apps/aigametools.png", 0o644, icon),
        ("usr/share/doc/aigametools/copyright", 0o644, license_text),
    ]

    data_entries: list[tuple[str, int, bytes | None]] = []
    seen_dirs: set[str] = set()
    for path, _, _ in data_files:
        current = Path(path).parent
        parents = []
        while str(current) not in (".", ""):
            parents.append(str(current))
            current = current.parent
        for directory in reversed(parents):
            arc_dir = f"./{directory}/"
            if arc_dir not in seen_dirs:
                seen_dirs.add(arc_dir)
                data_entries.append((arc_dir, 0o755, None))
    for path, mode, data in data_files:
        data_entries.append((f"./{path}", mode, data))

    data_tar = make_tar_gz(data_entries)

    md5_lines = []
    for path, _, data in data_files:
        md5_lines.append(f"{hashlib.md5(data).hexdigest()}  {path}\n")
    md5sums = "".join(md5_lines).encode("utf-8")

    installed_kb = max(
        1, (sum(len(data) for _, _, data in data_files) + 1023) // 1024
    )
    control = (
        "Package: aigametools\n"
        f"Version: {debian_version(version)}\n"
        "Section: utils\n"
        "Priority: optional\n"
        "Architecture: amd64\n"
        "Maintainer: Lucas Souza <ls18017@gmail.com>\n"
        f"Installed-Size: {installed_kb}\n"
        "Recommends: docker.io | docker-ce\n"
        "Description: local AI generation suite CLI\n"
        " AIGameTools command line client that manages the local container\n"
        " for audio, image, 3D, rigging and animation generation.\n"
    ).encode("utf-8")

    control_tar = make_tar_gz(
        [
            ("./control", 0o644, control),
            ("./md5sums", 0o644, md5sums),
        ]
    )

    deb = ar_archive(
        [
            ("debian-binary", b"2.0\n"),
            ("control.tar.gz", control_tar),
            ("data.tar.gz", data_tar),
        ]
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(deb)
    digest = hashlib.sha256(deb).hexdigest()
    checksum_path = output.with_name(f"{output.name}.sha256")
    checksum_path.write_text(f"{digest}  {output.name}\n", encoding="utf-8")

    print(f"done: {output} ({output.stat().st_size / 1024:.0f} KB)")
    print(f"checksum: {checksum_path}")


def main() -> None:
    version = read_version()
    parser = argparse.ArgumentParser(
        description="Build the Linux x86_64 .deb package for the CLI."
    )
    parser.add_argument("--binary", help="prebuilt CLI binary to package")
    parser.add_argument(
        "--output",
        default=str(
            DIST_DIR / f"aigametools-{version}-linux-x86_64.deb"
        ),
        help="output .deb path",
    )
    args = parser.parse_args()

    binary = resolve_binary(args.binary, version)
    reported = read_binary_version(binary)
    if reported != version:
        fail(
            f"CLI binary version mismatch: expected {version}, "
            f"got {reported or 'unknown'} ({binary})"
        )
    build_package(binary, Path(args.output).resolve(), version)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Kosmio OS Build-Time Package Snapshot & Offline Repository Builder

Lädt zum ISO-Build-Zeitpunkt die aktuellsten Paketversionen aller Pakete aus
archiso/packages.x86_64 (inkl. aller Abhängigkeiten) herunter, erzeugt daraus
ein vollständiges lokales Pacman-Repository unter:
  /opt/kosmio-offline-repo (kosmio-offline.db.tar.gz)
und schreibt ein verifiziertes Paket-Manifest nach:
  /usr/share/kosmio/build-package-snapshot.json

Dadurch liefert die ISO die tagesaktuellen Paketversionen direkt mit und der
grafische Installer kann sie bei der Installation offline & deterministisch
ausliefern.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def parse_package_list(path: Path) -> list[str]:
    pkgs: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            pkgs.append(line)
    return pkgs


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_offline_pacman_conf(airootfs: Path) -> None:
    conf_path = airootfs / "etc" / "pacman.d" / "kosmio-offline.conf"
    conf_path.parent.mkdir(parents=True, exist_ok=True)
    conf_path.write_text(
        "\n".join(
            [
                "# Kosmio OS Build-Time Offline Package Repository",
                "# Enthält alle zum ISO-Build-Zeitpunkt aktuellsten Paketversionen.",
                "[options]",
                "HoldPkg = pacman glibc",
                "Architecture = auto",
                "SigLevel = Optional TrustAll",
                "",
                "[kosmio-offline]",
                "SigLevel = Optional TrustAll",
                "Server = file:///opt/kosmio-offline-repo",
            ]
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def build_mock_snapshot(pkgs: list[str], snapshot_json: Path, airootfs: Path) -> dict[str, Any]:
    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).isoformat(timespec="seconds")
    write_offline_pacman_conf(airootfs)
    payload = {
        "schema_version": 1,
        "mode": "check-only",
        "built_at": now_iso,
        "repo_path": "/opt/kosmio-offline-repo",
        "repo_db": "/opt/kosmio-offline-repo/kosmio-offline.db.tar.gz",
        "package_count": len(pkgs),
        "total_size_bytes": 0,
        "total_size_mb": 0.0,
        "packages": [{"name": p, "version": "latest-at-build", "filename": f"{p}.pkg.tar.zst"} for p in pkgs],
    }
    snapshot_json.parent.mkdir(parents=True, exist_ok=True)
    snapshot_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def build_live_offline_repo(
    pacman_conf: Path,
    pkgs: list[str],
    cache_dir: Path,
    repo_dir: Path,
    snapshot_json: Path,
    airootfs: Path,
) -> dict[str, Any]:
    repo_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Frische isolierte Pacman-DB verwenden, damit ALLE Pakete inkl. transitiver
    # Abhängigkeiten (nicht nur im Container fehlende) aufgelöst und heruntergeladen werden!
    with tempfile.TemporaryDirectory(prefix="kosmio-pkgdb-") as tmp_db:
        print(f"[PkgSnapshot] Synchronisiere aktuelle Arch-Datenbanken ({pacman_conf})...")
        subprocess.run(
            ["pacman", "--config", str(pacman_conf), "--dbpath", tmp_db, "-Sy", "--noconfirm"],
            check=True,
        )

        print(f"[PkgSnapshot] Lade aktuellste Paketversionen für {len(pkgs)} Manifest-Pakete + Abhängigkeiten...")
        subprocess.run(
            [
                "pacman",
                "--config", str(pacman_conf),
                "--dbpath", tmp_db,
                "--cachedir", str(cache_dir),
                "-Sw", "--noconfirm", "--needed",
                *pkgs,
            ],
            check=True,
        )

        print("[PkgSnapshot] Ermittle exakte aufgelöste Paketliste & Versionen...")
        proc = subprocess.run(
            [
                "pacman",
                "--config", str(pacman_conf),
                "--dbpath", tmp_db,
                "-Sp",
                "--print-format", "%n|%v|%l",
                *pkgs,
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        resolved_entries: list[dict[str, Any]] = []
        total_bytes = 0
        copied_files: list[Path] = []

        for line in proc.stdout.splitlines():
            line = line.strip()
            if "|" not in line:
                continue
            parts = line.split("|", 2)
            if len(parts) != 3:
                continue
            name, version, url = parts
            filename = url.rsplit("/", 1)[-1]
            src_file = cache_dir / filename
            if not src_file.exists():
                continue
            dst_file = repo_dir / filename
            shutil.copy2(src_file, dst_file)
            sig_src = cache_dir / f"{filename}.sig"
            if sig_src.exists():
                shutil.copy2(sig_src, repo_dir / f"{filename}.sig")

            size = dst_file.stat().st_size
            total_bytes += size
            copied_files.append(dst_file)
            resolved_entries.append(
                {
                    "name": name,
                    "version": version,
                    "filename": filename,
                    "size_bytes": size,
                    "sha256": sha256_file(dst_file),
                }
            )

        if copied_files:
            db_path = repo_dir / "kosmio-offline.db.tar.gz"
            print(f"[PkgSnapshot] Erstelle lokale Paket-Datenbank {db_path} ({len(copied_files)} Pakete)...")
            subprocess.run(
                ["repo-add", "-q", str(db_path), *(str(p) for p in copied_files)],
                check=True,
            )

    write_offline_pacman_conf(airootfs)
    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).isoformat(timespec="seconds")
    payload = {
        "schema_version": 1,
        "mode": "bundled-offline-repo",
        "built_at": now_iso,
        "repo_path": "/opt/kosmio-offline-repo",
        "repo_db": "/opt/kosmio-offline-repo/kosmio-offline.db.tar.gz",
        "package_count": len(resolved_entries),
        "total_size_bytes": total_bytes,
        "total_size_mb": round(total_bytes / (1024 * 1024), 1),
        "packages": resolved_entries,
    }
    snapshot_json.parent.mkdir(parents=True, exist_ok=True)
    snapshot_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[PkgSnapshot] Fertig: {len(resolved_entries)} aktuelle Pakete "
        f"({payload['total_size_mb']} MiB) in {repo_dir} gebündelt."
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Build-Time Package Snapshot Builder")
    parser.add_argument("--repo-root", type=Path, required=True, help="Staging/Repo-Wurzelverzeichnis")
    parser.add_argument("--cache-dir", type=Path, default=Path("/var/cache/pacman/pkg"), help="Pacman Cache-Verzeichnis")
    parser.add_argument("--check-only", action="store_true", help="Nur Manifest/Struktur prüfen, nichts laden")
    args = parser.parse_args(argv)

    root = args.repo_root.resolve()
    archiso_dir = root / "archiso"
    airootfs = archiso_dir / "airootfs"
    pkgs = parse_package_list(archiso_dir / "packages.x86_64")
    snapshot_json = airootfs / "usr" / "share" / "kosmio" / "build-package-snapshot.json"
    offline_repo = airootfs / "opt" / "kosmio-offline-repo"

    if args.check_only or not shutil.which("pacman"):
        result = build_mock_snapshot(pkgs, snapshot_json, airootfs)
        print(f"[PkgSnapshot] Check-Only: {result['package_count']} Manifest-Pakete vorbereitet -> {snapshot_json}")
        return 0

    build_live_offline_repo(
        pacman_conf=archiso_dir / "pacman.conf",
        pkgs=pkgs,
        cache_dir=args.cache_dir,
        repo_dir=offline_repo,
        snapshot_json=snapshot_json,
        airootfs=airootfs,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Notfall-Datenrettungs- & SD-Karten-Labor (kosmio-datarecovery)

Vereint professionelle Open-Source-Datenrettung direkt auf Kosmio OS & dem Live-USB-Stick:
  - TestDisk (verlorene Partitionstabellen & Bootsektoren auf NTFS, FAT32, exFAT, ext4, Btrfs retten)
  - PhotoRec (gelöschte Fotos, RAWs, Videos & Dokumente von SD-Karten, USB-Sticks & SSDs wiederherstellen)
  - GNU ddrescue (2-Phasen-Sektor-Image-Rettung von defekten Datenträgern inkl. fortsetzbarer Mapfile)
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Notfall-Datenrettungs- & SD-Karten-Labor",
        "testdisk_installed": bool(shutil.which("testdisk")),
        "photorec_installed": bool(shutil.which("photorec")),
        "ddrescue_installed": bool(shutil.which("ddrescue")),
        "supported_filesystems": ["NTFS", "FAT32", "exFAT", "ext2/3/4", "Btrfs", "XFS", "HFS+/APFS"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Notfall-Datenrettungs- & SD-Karten-Labor ===")
    print(f"TestDisk (Partitionen retten)  : {'OK' if payload['testdisk_installed'] else 'Im ISO enthalten'}")
    print(f"PhotoRec (Fotos/SD-Karten)     : {'OK' if payload['photorec_installed'] else 'Im ISO enthalten'}")
    print(f"GNU ddrescue (Defekte Disks)   : {'OK' if payload['ddrescue_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_interactive(tool: str, device: str | None, dry_run: bool) -> int:
    base = [tool] + ([device] if device else [])
    cmd = elevate_cmd(base)
    print(f"[Datenrettung] Starte {tool}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(tool):
        print(f"[FEHLER] {tool} ist nicht installiert.", file=sys.stderr)
        return 1
    if not sys.stdin.isatty() and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        term = shutil.which("cosmic-term") or shutil.which("xterm") or shutil.which("alacritty")
        if term:
            shell_str = f"{shlex.join(cmd)}; echo ''; read -rp 'Drücke Enter zum Schließen...'"
            term_cmd = [term, "--", "bash", "-c", shell_str] if Path(term).name == "cosmic-term" else [term, "-e", "bash", "-c", shell_str]
            subprocess.Popen(term_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            print(f"[Datenrettung] {tool} im Terminal ({Path(term).name}) geöffnet.")
            return 0
    return subprocess.run(cmd, check=False).returncode


def cmd_rescue_image(source: str, dest: Path, mapfile: Path | None, retries: int, dry_run: bool) -> int:
    if not source.strip():
        print("[FEHLER] Quellgerät (--source) fehlt.", file=sys.stderr)
        return 2
    if str(dest) == source:
        print("[FEHLER] Ziel-Image darf nicht identisch mit dem Quellgerät sein!", file=sys.stderr)
        return 2
    eff_map = mapfile or Path(f"{dest}.mapfile")
    pass1 = elevate_cmd(["ddrescue", "-f", "-n", source, str(dest), str(eff_map)])
    pass2 = elevate_cmd(["ddrescue", "-d", "-f", f"-r{max(1, retries)}", source, str(dest), str(eff_map)])
    print(f"[Datenrettung/ddrescue] Phase 1 (Schnelllesung guter Sektoren): {' '.join(pass1)}")
    print(f"[Datenrettung/ddrescue] Phase 2 (Defekte Sektoren {retries}x nachlesen): {' '.join(pass2)}")
    if dry_run:
        return 0
    if not shutil.which("ddrescue"):
        print("[FEHLER] ddrescue ist nicht installiert.", file=sys.stderr)
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    rc1 = subprocess.run(pass1, check=False).returncode
    if rc1 != 0:
        return rc1
    return subprocess.run(pass2, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-datarecovery",
        description="Kosmio OS Notfall-Datenrettungs- & SD-Karten-Labor (TestDisk, PhotoRec & GNU ddrescue)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status aller Datenrettungs-Werkzeuge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_td = sub.add_parser("testdisk", help="TestDisk starten (gelöschte Partitionen wiederherstellen)")
    p_td.add_argument("--device", default=None, help="Optionales Quelllaufwerk (z. B. /dev/sdb)")

    p_pr = sub.add_parser("photorec", help="PhotoRec starten (gelöschte Fotos/Dateien von SD/USB/SSD retten)")
    p_pr.add_argument("--device", default=None, help="Optionales Quelllaufwerk (z. B. /dev/sdb)")

    p_dd = sub.add_parser("rescue-image", help="Defektes Laufwerk per 2-Phasen GNU ddrescue als Image sichern")
    p_dd.add_argument("--source", required=True, help="Defektes Quellgerät (z. B. /dev/sdb)")
    p_dd.add_argument("--dest", type=Path, required=True, help="Ziel-Imagedatei auf intaktem Laufwerk")
    p_dd.add_argument("--mapfile", type=Path, default=None, help="Mapfile zum Fortsetzen (Standard: <dest>.mapfile)")
    p_dd.add_argument("--retries", type=int, default=3, help="Wiederholungen für fehlerhafte Sektoren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "testdisk":
        return cmd_interactive("testdisk", args.device, args.dry_run)
    if args.command == "photorec":
        return cmd_interactive("photorec", args.device, args.dry_run)
    if args.command == "rescue-image":
        return cmd_rescue_image(args.source, args.dest, args.mapfile, args.retries, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

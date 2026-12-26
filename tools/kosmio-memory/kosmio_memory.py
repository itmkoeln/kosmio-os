#!/usr/bin/env python3
"""
Kosmio OS RAM-Turbo (ZRAM + EarlyOOM) & Speicher-/Archiv-Pro Manager (kosmio-memory)

Steuert:
  - Komprimierten ZRAM-Swap (zstd via systemd zram-generator)
  - EarlyOOM Anti-Freeze Daemon (verhindert Hänger bei vollem RAM)
  - Speicherplatz-Analyzer (Baobab), Live-Ressourcenmonitor (btop),
    Visual Diff (Meld) & Archiv-Pro-Werkzeuge (7zip, unrar)
"""

from __future__ import annotations

import argparse
import json
import os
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
    zram_conf = Path("/etc/systemd/zram-generator.conf").exists()
    earlyoom_conf = Path("/etc/default/earlyoom").exists()
    zram_out = ""
    if shutil.which("zramctl"):
        p = subprocess.run(["zramctl"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            zram_out = p.stdout.strip()

    payload: dict[str, Any] = {
        "tool": "Kosmio ZRAM-Swap, EarlyOOM & Speicher-/Archiv-Pro",
        "zram_configured": zram_conf,
        "earlyoom_configured": earlyoom_conf,
        "earlyoom_installed": bool(shutil.which("earlyoom")),
        "zram_devices": zram_out,
        "tools": {
            "7z": bool(shutil.which("7z")),
            "unrar": bool(shutil.which("unrar")),
            "btop": bool(shutil.which("btop")),
            "baobab": bool(shutil.which("baobab")),
            "meld": bool(shutil.which("meld")),
        },
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS ZRAM-Swap, EarlyOOM & Speicher-/Archiv-Pro ===")
    print(f"ZRAM-Swap (zstd)      : {'Konfiguriert (/etc/systemd/zram-generator.conf)' if zram_conf else 'Im ISO enthalten'}")
    print(f"EarlyOOM Anti-Freeze  : {'Konfiguriert' if earlyoom_conf else 'Im ISO enthalten'}")
    print(f"Archiv & Analyse-Tools: 7z={payload['tools']['7z']}, unrar={payload['tools']['unrar']}, btop={payload['tools']['btop']}, baobab={payload['tools']['baobab']}, meld={payload['tools']['meld']}")
    if zram_out:
        print("\nAktive ZRAM-Geräte:\n" + zram_out)
    return 0


def cmd_enable(dry_run: bool) -> int:
    cmds = [
        elevate_cmd(["systemctl", "daemon-reload"]),
        elevate_cmd(["systemctl", "start", "systemd-zram-setup@zram0.service"]),
        elevate_cmd(["systemctl", "enable", "--now", "earlyoom.service"]),
    ]
    print("[Memory] Aktiviere ZRAM-Swap (zstd) & EarlyOOM Anti-Freeze Daemon...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run and shutil.which("systemctl"):
            subprocess.run(c, check=False)
    return 0


def cmd_launch(tool: str, extra: list[str], dry_run: bool) -> int:
    cmd = [tool, *extra]
    print(f"[Memory/Tools] Starte {' '.join(cmd)}...")
    if dry_run:
        return 0
    if not shutil.which(tool):
        print(f"[FEHLER] {tool} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-memory",
        description="Kosmio OS ZRAM-Swap, EarlyOOM Anti-Freeze & Speicher-/Archiv-Pro Manager",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="ZRAM-, EarlyOOM- & Speichertool-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("enable", help="ZRAM-Swap & EarlyOOM Anti-Freeze aktivieren")
    sub.add_parser("disk-analyzer", help="Grafischen Speicherplatz-Analyzer (Baobab) öffnen")
    sub.add_parser("monitor", help="System- & RAM-Monitor (btop) starten")

    p_df = sub.add_parser("diff", help="Visual Diff & Merge Tool (Meld) öffnen")
    p_df.add_argument("paths", nargs="*", help="Optionale Dateien oder Ordner zum Vergleichen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "enable":
        return cmd_enable(args.dry_run)
    if args.command == "disk-analyzer":
        return cmd_launch("baobab", [], args.dry_run)
    if args.command == "monitor":
        return cmd_launch("btop", [], args.dry_run)
    if args.command == "diff":
        return cmd_launch("meld", args.paths, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

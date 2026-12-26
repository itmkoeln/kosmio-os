#!/usr/bin/env python3
"""
Kosmio OS Drucken & Scannen Out-of-the-Box (kosmio-print)

Treiberloses AirPrint / IPP-Everywhere Drucken (CUPS + cups-browsed + Avahi mDNS)
sowie treiberloses Scannen (SANE + sane-airscan + GNOME Document Scanner).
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
    printers: list[str] = []
    if shutil.which("lpstat"):
        p = subprocess.run(["lpstat", "-p"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            printers = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]

    nss = Path("/etc/nsswitch.conf")
    mdns_nss = nss.exists() and "mdns_minimal" in nss.read_text(encoding="utf-8", errors="replace")

    payload: dict[str, Any] = {
        "tool": "Kosmio Drucken & Scannen (CUPS / AirPrint / SANE AirScan)",
        "cups_installed": bool(shutil.which("lpstat")),
        "avahi_installed": bool(shutil.which("avahi-browse")),
        "sane_installed": bool(shutil.which("scanimage")),
        "simple_scan_installed": bool(shutil.which("simple-scan")),
        "printer_gui_installed": bool(shutil.which("system-config-printer")),
        "mdns_nss_configured": mdns_nss,
        "printers": printers,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Drucken & Scannen (AirPrint / IPP / AirScan) ===")
    print(f"CUPS / AirPrint       : {'OK' if payload['cups_installed'] else 'Im ISO enthalten'} ({len(printers)} Drucker)")
    print(f"Avahi mDNS (.local)   : {'Aktiv' if mdns_nss else 'Wird via enable aktiviert'}")
    print(f"SANE + AirScan        : {'OK' if payload['sane_installed'] else 'Im ISO enthalten'}")
    print(f"Grafische Apps        : system-config-printer={payload['printer_gui_installed']}, simple-scan={payload['simple_scan_installed']}")
    return 0


def cmd_enable(dry_run: bool) -> int:
    cmds = [
        elevate_cmd(["systemctl", "enable", "--now", "avahi-daemon.service"]),
        elevate_cmd(["systemctl", "enable", "--now", "cups.socket"]),
        elevate_cmd(["systemctl", "enable", "--now", "cups-browsed.service"]),
    ]
    print("[Print/Scan] Aktiviere treiberloses AirPrint (CUPS + cups-browsed + Avahi mDNS)...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def cmd_discover(dry_run: bool) -> int:
    print("[Print/Scan] Suche Drucker (IPP/AirPrint) & Scanner (eSCL/WSD AirScan)...")
    cmds = [["lpinfo", "-v"], ["scanimage", "-L"]]
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run and shutil.which(c[0]):
            subprocess.run(c, check=False)
    return 0


def cmd_gui(tool: str, dry_run: bool) -> int:
    exe = "system-config-printer" if tool == "printer" else "simple-scan"
    print(f"[Print/Scan] Starte GUI: {exe}")
    if dry_run:
        return 0
    if not shutil.which(exe):
        print(f"[FEHLER] {exe} nicht gefunden.", file=sys.stderr)
        return 1
    subprocess.Popen([exe])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-print",
        description="Kosmio OS Drucken & Scannen Out-of-the-Box (CUPS, AirPrint, mDNS, SANE AirScan)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Drucker-, Scanner- & mDNS-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")
    sub.add_parser("enable", help="CUPS, cups-browsed & Avahi mDNS aktivieren")
    sub.add_parser("discover", help="Netzwerk- & USB-Drucker/Scanner automatisch erkennen")
    p_g = sub.add_parser("gui", help="Grafische Drucker- oder Scanner-App öffnen")
    p_g.add_argument("--tool", choices=["printer", "scanner"], default="printer", help="printer oder scanner")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "enable":
        return cmd_enable(args.dry_run)
    if args.command == "discover":
        return cmd_discover(args.dry_run)
    if args.command == "gui":
        return cmd_gui(args.tool, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

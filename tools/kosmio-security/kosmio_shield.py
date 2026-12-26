#!/usr/bin/env python3
"""
Kosmio OS Shield — USBGuard (BadUSB-Schutz) & ClamAV On-Demand Virenscanner (kosmio-shield)

Schützt vor manipulierten USB-Geräten (BadUSB / Rubber Ducky) via USBGuard-Allowlist
und scannt Downloads, USB-Sticks oder beliebige Ordner per ClamAV On-Demand-Scanner.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
    rules_path = Path("/etc/usbguard/rules.conf")
    usbguard_rules = rules_path.exists() and rules_path.stat().st_size > 0
    clam_db = Path("/var/lib/clamav")
    has_sig = clam_db.exists() and any(clam_db.glob("*.c[lv]d"))

    payload: dict[str, Any] = {
        "tool": "Kosmio Shield (USBGuard BadUSB-Schutz & ClamAV Scanner)",
        "usbguard_installed": bool(shutil.which("usbguard")),
        "usbguard_policy_configured": usbguard_rules,
        "clamav_installed": bool(shutil.which("clamscan")),
        "clamav_signatures_present": has_sig,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Shield (USBGuard & ClamAV) ===")
    print(f"USBGuard (BadUSB-Schutz) : {'Policy aktiv' if usbguard_rules else ('Bereit (setup-usbguard)' if payload['usbguard_installed'] else 'Im ISO enthalten')}")
    print(f"ClamAV Virenscanner      : {'Signaturen aktuell' if has_sig else ('Bereit (update-db)' if payload['clamav_installed'] else 'Im ISO enthalten')}")
    return 0


def cmd_setup_usbguard(dry_run: bool) -> int:
    print("[Shield/USBGuard] Erzeuge sichere Basis-Allowlist aus aktuell angeschlossenen USB-Geräten...")
    if dry_run:
        print("  [DRY-RUN] $ usbguard generate-policy > /etc/usbguard/rules.conf")
        print("  [DRY-RUN] $ systemctl enable --now usbguard.service")
        return 0
    if not shutil.which("usbguard"):
        print("[FEHLER] usbguard ist nicht installiert.", file=sys.stderr)
        return 1
    proc = subprocess.run(elevate_cmd(["usbguard", "generate-policy"]), capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        print(f"[FEHLER] USBGuard Policy-Erzeugung fehlgeschlagen: {proc.stderr.strip()}", file=sys.stderr)
        return proc.returncode or 1
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
        tmp.write(proc.stdout)
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(elevate_cmd(["install", "-D", "-m", "600", str(tmp_path), "/etc/usbguard/rules.conf"]), check=False)
        subprocess.run(elevate_cmd(["systemctl", "enable", "--now", "usbguard.service"]), check=False)
    finally:
        tmp_path.unlink(missing_ok=True)
    print("[Shield/USBGuard] BadUSB-Schutz aktiv! Alle aktuellen Geräte sind freigegeben; neue fremde USB-Geräte werden geprüft.")
    return 0


def cmd_usb_list(dry_run: bool) -> int:
    cmd = elevate_cmd(["usbguard", "list-devices"])
    print(f"[Shield/USBGuard] Liste USB-Geräte: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def cmd_clamav_update(dry_run: bool) -> int:
    cmd = elevate_cmd(["freshclam"])
    print(f"[Shield/ClamAV] Aktualisiere Virensignaturen: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("freshclam"):
        print("[FEHLER] freshclam (clamav) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_clamav_scan(target: str, dry_run: bool) -> int:
    target_path = Path(target).expanduser()
    cmd = ["clamscan", "-r", "--infected", "--bell", str(target_path)]
    print(f"[Shield/ClamAV] Starte On-Demand-Virenscan für {target_path}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("clamscan"):
        print("[FEHLER] clamscan (clamav) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-shield",
        description="Kosmio OS Shield — USBGuard (BadUSB-Schutz) & ClamAV On-Demand-Virenscanner",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="USBGuard- & ClamAV-Schutzstatus anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("setup-usbguard", help="USBGuard Allowlist aus aktuellen USB-Geräten erzeugen & aktivieren")
    sub.add_parser("usb-list", help="Alle von USBGuard erfassten USB-Geräte anzeigen")
    sub.add_parser("update-db", help="ClamAV-Virensignaturen via freshclam aktualisieren")

    p_sc = sub.add_parser("scan", help="Ordner oder Datei per ClamAV on-demand auf Malware prüfen")
    p_sc.add_argument("--target", default=str(Path.home() / "Downloads"), help="Zielordner (Standard: ~/Downloads)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "setup-usbguard":
        return cmd_setup_usbguard(args.dry_run)
    if args.command == "usb-list":
        return cmd_usb_list(args.dry_run)
    if args.command == "update-db":
        return cmd_clamav_update(args.dry_run)
    if args.command == "scan":
        return cmd_clamav_scan(args.target, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

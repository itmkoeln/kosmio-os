#!/usr/bin/env python3
"""
Kosmio OS Zentraler Update-Notifier & LVFS Firmware-Manager (kosmio-updates)

Vereint alle Update-Quellen in einem einheitlichen Überblick & Notifier:
  - Arch Mainline Pakete (`checkupdates`)
  - Flatpak / Flathub Apps (`flatpak remote-ls --updates`)
  - Snap Apps (`snap refresh --list`)
  - Hardware-Firmware via LVFS (`fwupdmgr`: BIOS/UEFI, Thunderbolt-Docks, NVMe, YubiKeys)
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


def collect_updates(live_query: bool = True) -> dict[str, Any]:
    counts = {"arch": 0, "flatpak": 0, "snap": 0, "firmware": 0}
    if live_query:
        if shutil.which("checkupdates"):
            p = subprocess.run(["checkupdates"], capture_output=True, text=True, check=False)
            if p.returncode == 0:
                counts["arch"] = len([ln for ln in p.stdout.splitlines() if ln.strip()])
        if shutil.which("flatpak"):
            p = subprocess.run(["flatpak", "remote-ls", "--updates", "--columns=application"], capture_output=True, text=True, check=False)
            if p.returncode == 0:
                counts["flatpak"] = len([ln for ln in p.stdout.splitlines() if ln.strip()])
        if shutil.which("snap"):
            p = subprocess.run(["snap", "refresh", "--list"], capture_output=True, text=True, check=False)
            if p.returncode == 0:
                lines = [ln for ln in p.stdout.splitlines()[1:] if ln.strip()]
                counts["snap"] = len(lines)
        if shutil.which("fwupdmgr"):
            p = subprocess.run(["fwupdmgr", "get-updates", "--no-unreported-check"], capture_output=True, text=True, check=False)
            if p.returncode == 0 and "New version" in p.stdout:
                counts["firmware"] = p.stdout.count("New version")

    return {
        "tool": "Kosmio Update-Notifier & LVFS Firmware-Manager",
        "fwupd_installed": bool(shutil.which("fwupdmgr")),
        "checkupdates_installed": bool(shutil.which("checkupdates")),
        "updates": counts,
        "total_updates": sum(counts.values()),
    }


def cmd_status(as_json: bool) -> int:
    data = collect_updates(live_query=False)
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Update-Notifier & LVFS Firmware Status ===")
    print(f"LVFS Firmware (fwupd) : {'OK' if data['fwupd_installed'] else 'Im ISO enthalten'}")
    print(f"Arch Update-Checker   : {'OK' if data['checkupdates_installed'] else 'Im ISO enthalten'}")
    print("Nutze 'kosmio-updates check --notify' für eine Live-Prüfung aller 4 Kanäle.")
    return 0


def cmd_check(notify: bool, dry_run: bool) -> int:
    if dry_run:
        print("[DRY-RUN] Prüfe Arch (checkupdates), Flatpak, Snap & LVFS Firmware (fwupdmgr)...")
        if notify:
            print("[DRY-RUN] Würde bei verfügbaren Updates Desktop-Benachrichtigung via notify-send anzeigen.")
        return 0
    if Path("/run/archiso").exists():
        print("[Updates] Live-ISO aktiv — automatische Update-Benachrichtigung übersprungen.")
        return 0
    data = collect_updates(live_query=True)
    u = data["updates"]
    total = data["total_updates"]
    summary = f"Arch: {u['arch']} | Flatpak: {u['flatpak']} | Snap: {u['snap']} | Firmware (LVFS): {u['firmware']}"
    print(f"[Updates] Gesamt: {total} ({summary})")
    if notify and total > 0 and shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "Kosmio OS Updates verfügbar", f"{total} Updates bereit:\n{summary}"],
            check=False,
        )
    return 0


def cmd_firmware_update(dry_run: bool) -> int:
    cmds = [
        elevate_cmd(["fwupdmgr", "refresh", "--force"]),
        elevate_cmd(["fwupdmgr", "get-updates"]),
        elevate_cmd(["fwupdmgr", "update", "-y"]),
    ]
    print("[Firmware/LVFS] Prüfe & installiere Hardware-Firmware (UEFI/BIOS, Thunderbolt, NVMe, YubiKey)...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run and shutil.which("fwupdmgr"):
            subprocess.run(c, check=False)
    return 0


def cmd_enable_notifier(interval: str, dry_run: bool) -> int:
    udir = Path.home() / ".config" / "systemd" / "user"
    svc = udir / "kosmio-update-notifier.service"
    tmr = udir / "kosmio-update-notifier.timer"
    print(f"[Updates] Aktiviere periodischen Kosmio Update-Notifier (Intervall: {interval})...")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {svc} & {tmr} und aktiviere kosmio-update-notifier.timer")
        return 0
    udir.mkdir(parents=True, exist_ok=True)
    svc.write_text(
        "[Unit]\nDescription=Kosmio OS Update-Notifier (Arch/Flatpak/Snap/LVFS)\n\n"
        "[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-updates check --notify\n",
        encoding="utf-8",
    )
    tmr.write_text(
        "[Unit]\nDescription=Kosmio OS Update-Notifier Timer\n\n"
        f"[Timer]\nOnBootSec=5min\nOnUnitActiveSec={interval}\nPersistent=true\n\n"
        "[Install]\nWantedBy=timers.target\n",
        encoding="utf-8",
    )
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-update-notifier.timer"], check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-updates",
        description="Kosmio OS Zentraler Update-Notifier & LVFS Firmware-Manager (fwupd)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Update- & Firmware-Werkzeugstatus anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_ck = sub.add_parser("check", help="Alle 4 Update-Quellen prüfen (Arch, Flatpak, Snap, LVFS)")
    p_ck.add_argument("--notify", action="store_true", help="Desktop-Benachrichtigung senden")

    sub.add_parser("firmware-update", help="LVFS Hardware-Firmware via fwupdmgr prüfen & installieren")

    p_en = sub.add_parser("enable-notifier", help="Automatischen Update-Notifier-Timer einrichten")
    p_en.add_argument("--interval", default="6h", help="Prüfintervall (Standard: 6h)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "check":
        return cmd_check(args.notify, args.dry_run)
    if args.command == "firmware-update":
        return cmd_firmware_update(args.dry_run)
    if args.command == "enable-notifier":
        return cmd_enable_notifier(args.interval, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

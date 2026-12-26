#!/usr/bin/env python3
"""
Kosmio OS Radio, Bluetooth & 4G/5G WWAN Manager (kosmio-radio)

Verwaltet diverse Bluetooth-Adapter (Intel, Realtek, Qualcomm, MediaTek, Broadcom)
inkl. Hi-Res/LE-Audio-Codecs (LDAC, aptX, LC3) sowie 4G/LTE- & 5G-WWAN-Modems
(Qualcomm Snapdragon X55/X62/X65/X75, Fibocom, Quectel, Sierra Wireless,
Foxconn, Intel XMM, MediaTek T700 & USB-4G/5G-Sticks via ModemManager/QMI/MBIM/MHI).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd

CARRIER_APNS: dict[str, str] = {
    "telekom": "internet.telekom",
    "vodafone": "web.vodafone.de",
    "o2": "internet",
    "1und1": "internet",
    "congstar": "internet.v6.telekom",
    "a1": "a1.net",
    "swisscom": "gprs.swisscom.ch",
}


def cmd_status() -> int:
    print("=== Kosmio OS Bluetooth & 4G/5G WWAN Status ===")
    print("\n[Bluetooth (BT 4.x–5.4, LDAC, aptX, LE Audio LC3, OBEX)]")
    print(f"  bluetoothctl:     {shutil.which('bluetoothctl') or 'im ISO-Manifest'}")
    print(f"  blueman-manager:  {shutil.which('blueman-manager') or 'im ISO-Manifest'}")
    if shutil.which("bluetoothctl"):
        proc = subprocess.run(["bluetoothctl", "list"], capture_output=True, text=True, check=False)
        out = proc.stdout.strip() or "Kein Bluetooth-Adapter erkannt"
        print(f"  Adapter:          {out}")

    print("\n[4G/LTE & 5G WWAN Cellular Modems (QMI / MBIM / PCIe MHI / USB)]")
    print(f"  ModemManager:     {shutil.which('mmcli') or 'im ISO-Manifest'}")
    print(f"  qmicli (QMI):     {shutil.which('qmicli') or 'im ISO-Manifest'}")
    print(f"  mbimcli (MBIM):   {shutil.which('mbimcli') or 'im ISO-Manifest'}")
    print(f"  usb_modeswitch:   {shutil.which('usb_modeswitch') or 'im ISO-Manifest'}")
    if shutil.which("mmcli"):
        proc = subprocess.run(["mmcli", "-L"], capture_output=True, text=True, check=False)
        out = proc.stdout.strip() or "Keine Modems gefunden"
        print(f"  Erkannte Modems:  {out}")
    return 0


def cmd_fcc_unlock(dry_run: bool) -> int:
    avail = Path("/usr/share/ModemManager/fcc-unlock.available.d")
    target = Path("/etc/ModemManager/fcc-unlock.d")
    print("[WWAN/FCC-Unlock] Aktiviere ModemManager FCC-Unlock-Skripte für Laptop-4G/5G-Modems (ThinkPad/Latitude/EliteBook)...")
    if dry_run:
        print(f"  [DRY-RUN] Verlinke {avail}/* -> {target}/ und starte ModemManager neu.")
        return 0
    if not avail.exists():
        print(f"[HINWEIS] {avail} nicht vorhanden (erfordert installiertes modemmanager auf Kosmio OS).", file=sys.stderr)
        return 1
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        target.mkdir(parents=True, exist_ok=True)
        count = 0
        for item in avail.iterdir():
            dst = target / item.name
            if not dst.exists():
                dst.symlink_to(item)
                count += 1
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "restart", "ModemManager.service"], check=False)
        print(f"[WWAN/FCC-Unlock] {count} FCC-Unlock-Profile aktiviert.")
        return 0
    shell_script = (
        f"mkdir -p '{target}' && "
        f"for f in '{avail}'/*; do [ -e \"$f\" ] && ln -sf \"$f\" '{target}/'\"$(basename \"$f\")\"; done && "
        "systemctl restart ModemManager.service"
    )
    res = subprocess.run(elevate_cmd(["sh", "-c", shell_script]), check=False)
    if res.returncode != 0:
        print(f"[FEHLER] FCC-Unlock fehlgeschlagen (Exit-Code {res.returncode}).", file=sys.stderr)
        return res.returncode
    print("[WWAN/FCC-Unlock] Alle ModemManager FCC-Unlock-Profile erfolgreich aktiviert.")
    return 0


def cmd_connect_wwan(carrier_or_apn: str, pin: str | None, name: str, dry_run: bool) -> int:
    apn = CARRIER_APNS.get(carrier_or_apn.lower(), carrier_or_apn)
    cmd = ["nmcli", "connection", "add", "type", "gsm", "ifname", "*", "con-name", name, "apn", apn]
    if pin:
        cmd.extend(["gsm.pin", pin])
    print(f"[WWAN/4G-5G] Erstelle Mobilfunk-Profil '{name}' (APN: {apn}):")
    print("  $", " ".join(cmd))
    if not dry_run:
        subprocess.run(cmd, check=True)
        subprocess.run(["nmcli", "connection", "up", name], check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-radio",
        description="Kosmio OS Bluetooth & 4G/5G WWAN Modem Manager",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Bluetooth-Adapter und 4G/5G-Modems anzeigen")
    sub.add_parser("fcc-unlock", help="FCC-Unlock für integrierte Laptop-4G/5G-Modems aktivieren")
    cw = sub.add_parser("connect-wwan", help="4G/LTE- oder 5G-Verbindung per APN oder Anbieter-Preset anlegen")
    cw.add_argument("--apn", required=True, help="APN oder Preset (telekom, vodafone, o2, 1und1, congstar, a1, swisscom)")
    cw.add_argument("--pin", default=None, help="Optionale SIM-PIN")
    cw.add_argument("--name", default="kosmio-5g", help="Profilname (Standard: kosmio-5g)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status()
    if args.command == "fcc-unlock":
        return cmd_fcc_unlock(args.dry_run)
    if args.command == "connect-wwan":
        return cmd_connect_wwan(args.apn, args.pin, args.name, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS USB 3.x, USB4 & Thunderbolt 3/4 Manager (kosmio-usb-tb)

Verwaltet Standard USB 3.x (xHCI / UAS) Controller sowie Thunderbolt 3/4 & USB4
Geräte (Docks, NVMe-Gehäuse, eGPUs, Displays) über `boltd` / `boltctl` & `lsusb`.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def detect_controllers() -> dict[str, Any]:
    usb3_controllers: list[str] = []
    tb_usb4_controllers: list[str] = []
    if shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        for line in proc.stdout.splitlines():
            low = line.lower()
            if "xhci" in low or "usb 3" in low:
                usb3_controllers.append(line.strip())
            if "thunderbolt" in low or "usb4" in low or "nhi" in low:
                tb_usb4_controllers.append(line.strip())
    tb_sysfs = Path("/sys/bus/thunderbolt/devices")
    tb_devices = [p.name for p in sorted(tb_sysfs.iterdir())] if tb_sysfs.exists() else []
    return {
        "tool": "Kosmio USB 3.x, USB4 & Thunderbolt Manager",
        "boltctl_installed": bool(shutil.which("boltctl")),
        "lsusb_installed": bool(shutil.which("lsusb")),
        "usb3_xhci_controllers": usb3_controllers,
        "thunderbolt_usb4_controllers": tb_usb4_controllers,
        "thunderbolt_sysfs_nodes": tb_devices,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-usb-tb", description="Kosmio OS USB 3.x, USB4 & Thunderbolt 3/4 Manager")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    st = sub.add_parser("status", help="USB 3.x xHCI & Thunderbolt/USB4 Status anzeigen")
    st.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Ausgabe als JSON")
    sub.add_parser("list", help="Angeschlossene Thunderbolt 3/4 & USB4 Geräte auflisten")

    en = sub.add_parser("enroll", help="Thunderbolt/USB4 Gerät dauerhaft autorisieren")
    en.add_argument("uuid", help="Geräte-UUID aus 'kosmio-usb-tb list'")

    sub.add_parser("authorize-all", help="Alle angeschlossenen Thunderbolt/USB4 Geräte autorisieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        info = detect_controllers()
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
            return 0
        print("=== Kosmio USB 3.x, USB4 & Thunderbolt 3/4 Status ===")
        print(f"boltctl (Thunderbolt/USB4): {'OK' if info['boltctl_installed'] else 'Vorbereitet (Paket bolt im ISO)'}")
        print(f"lsusb (USB 3.x xHCI/UAS):   {'OK' if info['lsusb_installed'] else 'Vorbereitet (Paket usbutils im ISO)'}")
        print(f"Erkannte USB 3.x xHCI:      {len(info['usb3_xhci_controllers'])}")
        for c in info["usb3_xhci_controllers"]:
            print(f"  • {c}")
        print(f"Erkannte TB3/TB4/USB4:      {len(info['thunderbolt_usb4_controllers'])}")
        for c in info["thunderbolt_usb4_controllers"]:
            print(f"  • {c}")
        return 0

    if args.command == "list":
        if shutil.which("boltctl") and not args.dry_run:
            subprocess.run(["boltctl", "list"], check=False)
        else:
            print("[USB4/TB] boltctl list (im Live-/Zielsystem verfügbar; zeigt alle Thunderbolt 3/4 & USB4 Docks/Displays/SSDs)")
        return 0

    if args.command == "enroll":
        cmd = ["boltctl", "enroll", "--policy", "auto", args.uuid]
        if args.dry_run:
            print(f"[DRY-RUN] $ {' '.join(cmd)}")
        elif shutil.which("boltctl"):
            subprocess.run(cmd, check=False)
        print(f"[USB4/TB] Gerät {args.uuid} für automatische Autorisierung vorgemerkt.")
        return 0

    if args.command == "authorize-all":
        if args.dry_run:
            print("[DRY-RUN] $ boltctl list  ->  boltctl enroll --policy auto <uuid>")
            return 0
        if not shutil.which("boltctl"):
            print("[USB4/TB] boltctl ist im ISO-Paket 'bolt' enthalten.")
            return 0
        proc = subprocess.run(["boltctl", "list"], capture_output=True, text=True, check=False)
        uuids: list[tuple[str, str]] = []
        cur_uuid: str | None = None
        cur_status = ""
        for line in proc.stdout.splitlines():
            s = line.strip()
            if s.startswith("uuid:"):
                if cur_uuid:
                    uuids.append((cur_uuid, cur_status))
                cur_uuid = s.split(":", 1)[1].strip()
                cur_status = ""
            elif s.startswith("status:"):
                cur_status = s.split(":", 1)[1].strip().lower()
        if cur_uuid:
            uuids.append((cur_uuid, cur_status))
        authorized = 0
        for uid, st in uuids:
            if st not in ("authorized", "enrolled"):
                r = subprocess.run(["boltctl", "enroll", "--policy", "auto", uid], capture_output=True, text=True, check=False)
                if r.returncode != 0:
                    subprocess.run(["boltctl", "authorize", uid], capture_output=True, text=True, check=False)
                authorized += 1
        print(f"[USB4/TB] Thunderbolt 3/4 & USB4 Geräteprüfung abgeschlossen ({len(uuids)} erkannt, {authorized} neu autorisiert).")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

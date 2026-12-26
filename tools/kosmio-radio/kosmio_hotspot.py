#!/usr/bin/env python3
"""
Kosmio OS iPhone/iPad USB-Bridge & 1-Klick-WLAN-Hotspot (kosmio-hotspot)

Vereint:
  - 1-Klick-WLAN-Hotspot via NetworkManager (nmcli) mit automatischem WPA2/WPA3-Passwort & QR-Code (qrencode)
  - iPhone/iPad USB-Tethering & nativer Dateizugriff via usbmuxd, libimobiledevice, ifuse & gvfs-afc
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import string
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


def generate_hotspot_password(length: int = 16) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(max(8, length)))


def build_wifi_qr_payload(ssid: str, password: str, security: str = "WPA") -> str:
    def _esc(val: str) -> str:
        for ch in ("\\", ";", ",", ":", '"'):
            val = val.replace(ch, f"\\{ch}")
        return val

    return f"WIFI:T:{security};S:{_esc(ssid)};P:{_esc(password)};;"


def detect_ios_devices() -> list[str]:
    if not shutil.which("idevice_id"):
        return []
    res = subprocess.run(["idevice_id", "-l"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]


def cmd_status(as_json: bool) -> int:
    ios_devs = detect_ios_devices()
    payload: dict[str, Any] = {
        "tool": "Kosmio iPhone/iPad USB-Bridge & 1-Klick-WLAN-Hotspot",
        "nmcli_installed": bool(shutil.which("nmcli")),
        "qrencode_installed": bool(shutil.which("qrencode")),
        "usbmuxd_installed": bool(shutil.which("usbmuxd")),
        "libimobiledevice_installed": bool(shutil.which("idevicepair") or shutil.which("idevice_id")),
        "ifuse_installed": bool(shutil.which("ifuse")),
        "connected_ios_devices": ios_devs,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS iPhone/iPad USB-Bridge & WLAN-Hotspot Status ===")
    print(f"NetworkManager Hotspot (nmcli): {'OK' if payload['nmcli_installed'] else 'Im ISO enthalten'}")
    print(f"QR-Code Generator (qrencode)  : {'OK' if payload['qrencode_installed'] else 'Im ISO enthalten'}")
    print(f"iOS USB-Stack (usbmuxd/ifuse) : usbmuxd={payload['usbmuxd_installed']}, ifuse={payload['ifuse_installed']}")
    print(f"Verbundene iPhone/iPad Geräte : {len(ios_devs)}")
    return 0


def cmd_hotspot_start(ssid: str, password: str | None, band: str, ifname: str | None, dry_run: bool) -> int:
    pwd = password if password and len(password) >= 8 else generate_hotspot_password()
    cmd = ["nmcli", "device", "wifi", "hotspot", "ssid", ssid, "password", pwd]
    if band in ("bg", "a"):
        cmd.extend(["band", band])
    if ifname:
        cmd.extend(["ifname", ifname])
    qr_payload = build_wifi_qr_payload(ssid, pwd)
    print(f"[Hotspot] Starte WLAN-Hotspot '{ssid}' (Band: {band}): {' '.join(cmd)}")
    print(f"[Hotspot] WLAN-Passwort: {pwd}")
    print(f"[Hotspot] QR-Payload   : {qr_payload}")
    if dry_run:
        return 0
    if not shutil.which("nmcli"):
        print("[FEHLER] nmcli ist nicht installiert.", file=sys.stderr)
        return 1
    rc = subprocess.run(cmd, check=False).returncode
    if rc == 0 and shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", qr_payload], check=False)
    return rc


def cmd_hotspot_stop(dry_run: bool) -> int:
    cmd = ["nmcli", "connection", "down", "Hotspot"]
    print(f"[Hotspot] Beende aktiven WLAN-Hotspot: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("nmcli"):
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_hotspot_qr(ssid: str, password: str, out_png: Path | None, dry_run: bool) -> int:
    payload = build_wifi_qr_payload(ssid, password)
    print(f"[Hotspot/QR] {payload}")
    if dry_run:
        return 0
    if not shutil.which("qrencode"):
        print("[Hinweis] qrencode nicht installiert — QR-String oben angezeigt.")
        return 0
    if out_png:
        out_png.parent.mkdir(parents=True, exist_ok=True)
        return subprocess.run(["qrencode", "-o", str(out_png), "-s", "8", payload], check=False).returncode
    return subprocess.run(["qrencode", "-t", "ANSIUTF8", payload], check=False).returncode


def cmd_ios_pair(dry_run: bool) -> int:
    svc_cmd = elevate_cmd(["systemctl", "enable", "--now", "usbmuxd.service"])
    pair_cmd = ["idevicepair", "pair"]
    print(f"[iOS-Bridge] Aktiviere usbmuxd: {' '.join(svc_cmd)}")
    print(f"[iOS-Bridge] Kopple verbundenes iPhone/iPad (auf dem Gerät 'Vertrauen' bestätigen): {' '.join(pair_cmd)}")
    if dry_run:
        return 0
    if shutil.which("systemctl"):
        subprocess.run(svc_cmd, check=False)
    if not shutil.which("idevicepair"):
        print("[FEHLER] libimobiledevice (idevicepair) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(pair_cmd, check=False).returncode


def cmd_ios_mount(mountpoint: Path, dry_run: bool) -> int:
    cmd = ["ifuse", str(mountpoint)]
    print(f"[iOS-Bridge] Hänge iPhone/iPad-Speicher ein -> {mountpoint}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("ifuse"):
        print("[FEHLER] ifuse ist nicht installiert.", file=sys.stderr)
        return 1
    mountpoint.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def cmd_ios_unmount(mountpoint: Path, dry_run: bool) -> int:
    tool = "fusermount3" if shutil.which("fusermount3") else "umount"
    cmd = [tool, "-u", str(mountpoint)] if tool == "fusermount3" else [tool, str(mountpoint)]
    print(f"[iOS-Bridge] Hänge iPhone/iPad-Speicher sicher aus: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-hotspot",
        description="Kosmio OS iPhone/iPad USB-Bridge (usbmuxd/ifuse) & 1-Klick-WLAN-Hotspot mit QR-Code",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Hotspot- & iOS-USB-Bridge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_hs = sub.add_parser("hotspot-start", help="1-Klick-WLAN-Hotspot mit WPA2/WPA3 & QR-Code starten")
    p_hs.add_argument("--ssid", default="Kosmio-Hotspot", help="WLAN-Name (SSID)")
    p_hs.add_argument("--password", default=None, help="Passwort (mind. 8 Zeichen, sonst automatisch generiert)")
    p_hs.add_argument("--band", choices=["bg", "a"], default="bg", help="Frequenzband (bg=2.4GHz, a=5GHz)")
    p_hs.add_argument("--ifname", default=None, help="Optionales WLAN-Interface")

    sub.add_parser("hotspot-stop", help="Aktiven WLAN-Hotspot stoppen")

    p_qr = sub.add_parser("hotspot-qr", help="WLAN-QR-Code ausgeben oder als PNG speichern")
    p_qr.add_argument("--ssid", required=True, help="WLAN-SSID")
    p_qr.add_argument("--password", required=True, help="WLAN-Passwort")
    p_qr.add_argument("--out", type=Path, default=None, help="Optionaler PNG-Ausgabepfad")

    sub.add_parser("ios-pair", help="iPhone/iPad über usbmuxd + idevicepair für USB-Tethering & Dateien koppeln")

    p_im = sub.add_parser("ios-mount", help="iPhone/iPad-Dateisystem per ifuse einhängen")
    p_im.add_argument("--mountpoint", type=Path, default=Path.home() / "iPhone", help="Ziel-Mountpoint")

    p_iu = sub.add_parser("ios-unmount", help="iPhone/iPad-Dateisystem sicher aushängen")
    p_iu.add_argument("--mountpoint", type=Path, default=Path.home() / "iPhone", help="Mountpoint")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "hotspot-start":
        return cmd_hotspot_start(args.ssid, args.password, args.band, args.ifname, args.dry_run)
    if args.command == "hotspot-stop":
        return cmd_hotspot_stop(args.dry_run)
    if args.command == "hotspot-qr":
        return cmd_hotspot_qr(args.ssid, args.password, args.out, args.dry_run)
    if args.command == "ios-pair":
        return cmd_ios_pair(args.dry_run)
    if args.command == "ios-mount":
        return cmd_ios_mount(args.mountpoint, args.dry_run)
    if args.command == "ios-unmount":
        return cmd_ios_unmount(args.mountpoint, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Laufwerks-, Partitions- & USB-Image-Werkstatt (kosmio-disk-workshop)

Vereint:
  - GParted (Grafischer Partitions-Editor für GPT, Btrfs, ext4, NTFS, FAT32, exFAT)
  - GNOME Disks / Laufwerke (SMART-Prüfung, Benchmarks, Disk-Images & Formatierung)
  - Kosmio USB-Image-Flasher (ISO/IMG sicher auf Wechseldatenträger schreiben inkl. SHA256-Prüfung & Systemdisk-Schutz)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


USB_DEVICE_RE = re.compile(r"^/dev/(sd[a-z]{1,2}|mmcblk[0-9]+)$")


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest().lower()


def load_expected_sha256(image_path: Path, explicit: str | None) -> str | None:
    if explicit:
        return explicit.strip().split()[0].lower()
    sidecar = Path(f"{image_path}.sha256")
    if sidecar.exists():
        content = sidecar.read_text(encoding="utf-8", errors="ignore").strip()
        if content:
            return content.splitlines()[0].strip().split()[0].lower()
    return None


def list_usb_block_devices() -> list[dict[str, Any]]:
    """Listet ausschließlich entfernbare USB-Wechseldatenträger (niemals System-/Root-Disks)."""
    if not shutil.which("lsblk"):
        return []
    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,PATH,SIZE,MODEL,TRAN,RM,TYPE,MOUNTPOINT"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return []
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return []
    usb_disks: list[dict[str, Any]] = []
    for dev in data.get("blockdevices", []):
        if dev.get("type") != "disk":
            continue
        is_usb = str(dev.get("tran") or "").lower() == "usb"
        is_rm = bool(dev.get("rm") in (True, 1, "1", "true"))
        children = dev.get("children") or []
        mounts = [c.get("mountpoint") for c in children if c.get("mountpoint")]
        if dev.get("mountpoint"):
            mounts.append(dev["mountpoint"])
        if "/" in mounts or "/boot" in mounts:
            continue
        if is_usb and is_rm:
            usb_disks.append(
                {
                    "path": dev.get("path") or f"/dev/{dev.get('name', '')}",
                    "size": dev.get("size", "?"),
                    "model": (dev.get("model") or "USB-Datenträger").strip(),
                    "transport": dev.get("tran", "usb"),
                    "mounted_partitions": mounts,
                }
            )
    return usb_disks


def validate_usb_target(device: str, allow_unlisted_dry_run: bool = False) -> tuple[bool, str]:
    """Stellt sicher, dass nur ganze USB-Geräte (niemals Partitionen oder interne System-SSDs) beschrieben werden."""
    if not USB_DEVICE_RE.match(device):
        return (
            False,
            f"Unsicheres Zielgerät '{device}': Nur ganze Wechseldatenträger (/dev/sdX oder /dev/mmcblkN, keine Partitionen/NVMe) zulässig.",
        )
    if allow_unlisted_dry_run:
        return True, "Dry-Run-Validierung OK"
    usb_devices = list_usb_block_devices()
    allowed_paths = {d["path"] for d in usb_devices}
    if device not in allowed_paths:
        return (
            False,
            f"Sicherheitsabbruch: '{device}' ist kein erkannter entfernbarer USB-Datenträger (erkannt: {sorted(allowed_paths) or 'keine'}).",
        )
    return True, "USB-Zielgerät verifiziert"


def cmd_status(as_json: bool) -> int:
    usb_disks = list_usb_block_devices()
    payload: dict[str, Any] = {
        "tool": "Kosmio Laufwerks-, Partitions- & USB-Image-Werkstatt",
        "gparted_installed": bool(shutil.which("gparted")),
        "gnome_disks_installed": bool(shutil.which("gnome-disks")),
        "parted_installed": bool(shutil.which("parted")),
        "dd_installed": bool(shutil.which("dd")),
        "removable_usb_devices": usb_disks,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Laufwerks-, Partitions- & USB-Image-Werkstatt ===")
    print(f"GParted (Partitionierung)   : {'OK' if payload['gparted_installed'] else 'Im ISO enthalten'}")
    print(f"GNOME Disks (SMART/Images)  : {'OK' if payload['gnome_disks_installed'] else 'Im ISO enthalten'}")
    print(f"Kosmio USB-Image-Flasher    : Bereit (SHA256-Prüfung + Systemdisk-Schutz)")
    print(f"Erkannte USB-Sticks         : {len(usb_disks)}")
    for d in usb_disks:
        print(f"  - {d['path']} ({d['size']}, {d['model']})")
    return 0


def cmd_launch(binary: str, dry_run: bool) -> int:
    cmd = [binary]
    print(f"[Laufwerk-Werkstatt] Starte {binary}...")
    if dry_run:
        return 0
    if not shutil.which(binary):
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_list_usb(as_json: bool) -> int:
    usb_disks = list_usb_block_devices()
    if as_json:
        print(json.dumps({"usb_devices": usb_disks}, indent=2, ensure_ascii=False))
        return 0
    if not usb_disks:
        print("[USB-Flasher] Kein entfernbarer USB-Wechseldatenträger erkannt.")
        return 0
    for d in usb_disks:
        print(f"- {d['path']} | {d['size']} | {d['model']}")
    return 0


def cmd_verify_sha256(image: Path, expected: str | None) -> int:
    if not image.is_file():
        print(f"[FEHLER] Image-Datei nicht gefunden: {image}", file=sys.stderr)
        return 2
    actual = compute_sha256(image)
    target = load_expected_sha256(image, expected)
    print(f"[SHA256] Datei    : {image}")
    print(f"[SHA256] Berechnet: {actual}")
    if target:
        print(f"[SHA256] Erwartet : {target}")
        if actual != target:
            print("[FEHLER] SHA256-Prüfsumme stimmt NICHT überein!", file=sys.stderr)
            return 1
        print("[SHA256] OK — Prüfsumme verifiziert.")
    else:
        print("[SHA256] Keine .sha256-Referenzdatei vorhanden (Hash ausgegeben).")
    return 0


def cmd_flash_usb(image: Path, device: str, expected_sha256: str | None, yes: bool, dry_run: bool) -> int:
    if not image.is_file():
        print(f"[FEHLER] ISO-/Image-Datei nicht gefunden: {image}", file=sys.stderr)
        return 2

    ok, msg = validate_usb_target(device, allow_unlisted_dry_run=dry_run)
    if not ok:
        print(f"[FEHLER] {msg}", file=sys.stderr)
        return 2

    target_hash = load_expected_sha256(image, expected_sha256)
    if target_hash:
        actual = compute_sha256(image)
        if actual != target_hash:
            print(f"[FEHLER] SHA256-Prüfung fehlgeschlagen! Erwartet {target_hash}, erhalten {actual}.", file=sys.stderr)
            return 1
        print(f"[USB-Flasher] SHA256 verifiziert: {actual[:16]}...")

    dd_cmd = elevate_cmd(
        [
            "dd",
            f"if={image}",
            f"of={device}",
            "bs=4M",
            "conv=fsync",
            "oflag=sync",
            "status=progress",
        ]
    )
    print(f"[USB-Flasher] Zielgerät : {device} ({msg})")
    print(f"[USB-Flasher] Schreibbefehl: {' '.join(dd_cmd)}")
    if dry_run:
        return 0
    if not yes:
        print("[FEHLER] Zum tatsächlichen Schreiben muss explizit --yes angegeben werden.", file=sys.stderr)
        return 2

    # Bestehende Partitionen auf dem Zielstick aushängen
    if shutil.which("lsblk") and shutil.which("umount"):
        ls = subprocess.run(["lsblk", "-ln", "-o", "PATH", device], capture_output=True, text=True, check=False)
        for line in ls.stdout.splitlines():
            part = line.strip()
            if part and part != device:
                subprocess.run(elevate_cmd(["umount", part]), check=False)

    rc = subprocess.run(dd_cmd, check=False).returncode
    if rc == 0 and shutil.which("sync"):
        subprocess.run(["sync"], check=False)
        print(f"[USB-Flasher] Fertig! {image.name} wurde sicher auf {device} geschrieben.")
    return rc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-disk-workshop",
        description="Kosmio OS Laufwerks-, Partitions- & USB-Image-Werkstatt (GParted, GNOME Disks & SHA256 USB-Flasher)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen, nichts schreiben")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status der Laufwerks-Werkstatt & erkannter USB-Sticks anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("gparted", help="GParted grafischen Partitions-Editor starten")
    sub.add_parser("disks", help="GNOME Disks (Laufwerke, SMART & Images) starten")

    p_usb = sub.add_parser("list-usb", help="Nur entfernbare USB-Wechseldatenträger auflisten")
    p_usb.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sha = sub.add_parser("verify-sha256", help="SHA256-Prüfsumme eines ISO-/IMG-Images prüfen")
    p_sha.add_argument("--image", type=Path, required=True, help="Pfad zur ISO-/IMG-Datei")
    p_sha.add_argument("--expected", default=None, help="Optionale erwartete SHA256-Prüfsumme")

    p_fl = sub.add_parser("flash-usb", help="ISO/IMG sicher mit SHA256-Prüfung auf USB-Stick schreiben")
    p_fl.add_argument("--image", type=Path, required=True, help="Pfad zur ISO-/IMG-Datei")
    p_fl.add_argument("--device", required=True, help="Ziel-USB-Gerät (z. B. /dev/sdb)")
    p_fl.add_argument("--sha256", default=None, help="Optionale SHA256-Prüfsumme (sonst .sha256-Datei)")
    p_fl.add_argument("--yes", action="store_true", help="Überschreiben des USB-Sticks explizit bestätigen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "gparted":
        return cmd_launch("gparted", args.dry_run)
    if args.command == "disks":
        return cmd_launch("gnome-disks", args.dry_run)
    if args.command == "list-usb":
        return cmd_list_usb(args.json)
    if args.command == "verify-sha256":
        return cmd_verify_sha256(args.image, args.expected)
    if args.command == "flash-usb":
        return cmd_flash_usb(args.image, args.device, args.sha256, args.yes, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

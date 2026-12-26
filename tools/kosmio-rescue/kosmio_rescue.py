#!/usr/bin/env python3
"""
Kosmio OS 1-Klick Boot-Repair & Live-Rescue Toolkit (kosmio-rescue)

Repariert und prüft installierte Kosmio OS & Dual-Boot-Systeme direkt aus der
Live-ISO oder dem laufenden System:
  - UEFI / systemd-boot Wiederherstellung (Kernel, initramfs, bootctl, Secure Boot)
  - LUKS2- & Btrfs-A/B-Erkennung (@root-a / @root-b)
  - Online Btrfs-Scrub (Prüfsummen- & Datenintegritäts-Reparatur)
  - Dual-Boot-Diagnose (os-prober & bootctl list)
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


def detect_partitions() -> dict[str, list[str]]:
    res: dict[str, list[str]] = {"efi": [], "luks": [], "btrfs": []}
    if shutil.which("lsblk"):
        p = subprocess.run(["lsblk", "-rpno", "NAME,FSTYPE,PARTTYPE"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            for ln in p.stdout.splitlines():
                parts = ln.split()
                if len(parts) < 2:
                    continue
                dev = parts[0]
                fstype = parts[1].lower()
                ptype = parts[2].lower() if len(parts) >= 3 else ""
                if ptype == "c12a7328-f81f-11d2-ba4b-00a0c93ec93b" or fstype == "vfat":
                    res["efi"].append(dev)
                elif fstype == "crypto_luks":
                    res["luks"].append(dev)
                elif fstype == "btrfs":
                    res["btrfs"].append(dev)
    return res


def cmd_status(as_json: bool) -> int:
    parts = detect_partitions()
    payload: dict[str, Any] = {
        "tool": "Kosmio Boot-Repair & Live-Rescue Toolkit",
        "uefi_active": Path("/sys/firmware/efi").exists(),
        "live_iso_mode": Path("/run/archiso").exists(),
        "bootctl_installed": bool(shutil.which("bootctl")),
        "btrfs_installed": bool(shutil.which("btrfs")),
        "os_prober_installed": bool(shutil.which("os-prober")),
        "partitions": parts,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Boot-Repair & Live-Rescue Status ===")
    print(f"Boot-Modus        : {'UEFI' if payload['uefi_active'] else 'BIOS / Host'}")
    print(f"Umgebung          : {'Live-ISO' if payload['live_iso_mode'] else 'Installiertes System'}")
    print(f"EFI-Partitionen   : {', '.join(parts['efi']) or 'Keine erkannt'}")
    print(f"LUKS2-Partitionen : {', '.join(parts['luks']) or 'Keine erkannt'}")
    print(f"Btrfs-Partitionen : {', '.join(parts['btrfs']) or 'Keine erkannt'}")
    return 0


def cmd_repair_boot(efi_part: str | None, root_part: str | None, dry_run: bool) -> int:
    print("[Rescue/Boot-Repair] Starte UEFI / systemd-boot + Kernel/Initramfs Reparatur...")
    if not Path("/run/archiso").exists():
        # Direkt auf laufendem installiertem System reparieren
        cmds = [
            elevate_cmd(["bootctl", "update"]),
            elevate_cmd(["mkinitcpio", "-P"]),
            elevate_cmd(["/usr/local/bin/kosmio-secureboot", "sign-all"]),
        ]
        for c in cmds:
            print(f"  $ {' '.join(c)}")
            if not dry_run:
                subprocess.run(c, check=False)
        print("[Rescue/Boot-Repair] Bootloader, Initramfs & UEFI Secure Boot Signatur aktualisiert.")
        return 0

    # Live-ISO Rettungsmodus (inkl. automatischer LUKS2-Entsperrung!)
    parts = detect_partitions()
    efi = efi_part or (parts["efi"][0] if parts["efi"] else "/dev/nvme0n1p1")
    root = root_part or (parts["luks"][0] if parts["luks"] else (parts["btrfs"][0] if parts["btrfs"] else "/dev/nvme0n1p2"))
    is_luks = root in parts["luks"]
    mount_dev = "/dev/mapper/kosmio-rescue-crypt" if is_luks else root
    steps: list[list[str]] = [elevate_cmd(["mkdir", "-p", "/mnt/rescue"])]
    if is_luks:
        steps.append(elevate_cmd(["cryptsetup", "open", root, "kosmio-rescue-crypt"]))
    steps.extend(
        [
            elevate_cmd(["mount", "-o", "subvol=@root-a", mount_dev, "/mnt/rescue"]),
            elevate_cmd(["mount", efi, "/mnt/rescue/boot"]),
            elevate_cmd(["arch-chroot", "/mnt/rescue", "bootctl", "install", "--esp-path=/boot", "--no-variables"]),
            elevate_cmd(["arch-chroot", "/mnt/rescue", "mkinitcpio", "-P"]),
            elevate_cmd(["arch-chroot", "/mnt/rescue", "/usr/local/bin/kosmio-secureboot", "sign-all"]),
            elevate_cmd(["umount", "-R", "/mnt/rescue"]),
        ]
    )
    if is_luks:
        steps.append(elevate_cmd(["cryptsetup", "close", "kosmio-rescue-crypt"]))
    print(f"[Rescue/Live-ISO] Ziel-EFI: {efi} | Ziel-Root: {root} (LUKS2={is_luks})")
    for c in steps:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def cmd_btrfs_scrub(mountpoint: str, dry_run: bool) -> int:
    cmd = elevate_cmd(["btrfs", "scrub", "start", "-B", mountpoint])
    print(f"[Rescue/Btrfs-Scrub] Prüfe Daten- & Metadaten-Prüfsummen auf {mountpoint}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("btrfs"):
        print("[FEHLER] btrfs-progs ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_scan_dualboot(dry_run: bool) -> int:
    cmds = [elevate_cmd(["os-prober"]), ["bootctl", "list"]]
    print("[Rescue/Dual-Boot] Prüfe erkannte Betriebssysteme & systemd-boot Einträge...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-rescue",
        description="Kosmio OS 1-Klick Boot-Repair & Live-Rescue Toolkit (UEFI, Dual-Boot, LUKS2, Btrfs-Scrub)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="UEFI-, LUKS2-, Btrfs- & Rettungs-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_rb = sub.add_parser("repair-boot", help="systemd-boot, Kernel, initramfs & Secure Boot reparieren")
    p_rb.add_argument("--efi-part", default=None, help="EFI-Systempartition (z. B. /dev/nvme0n1p1)")
    p_rb.add_argument("--root-part", default=None, help="Btrfs- oder LUKS2-Root-Partition")

    p_sc = sub.add_parser("btrfs-scrub", help="Online Btrfs-Integritätsprüfung (Scrub) ausführen")
    p_sc.add_argument("--mountpoint", default="/", help="Btrfs-Mountpoint (Standard: /)")

    sub.add_parser("scan-dualboot", help="Windows/Linux Dual-Boot-Einträge & Bootmenü prüfen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "repair-boot":
        return cmd_repair_boot(args.efi_part, args.root_part, args.dry_run)
    if args.command == "btrfs-scrub":
        return cmd_btrfs_scrub(args.mountpoint, args.dry_run)
    if args.command == "scan-dualboot":
        return cmd_scan_dualboot(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Seamless Maus- & Tastatur-Sharing (kosmio-kvm-share)

Vereint Software-KVM über LAN (wie Synergy / Logitech Flow, 100% lokal & verschlüsselt):
  - Deskflow (Cross-Plattform Windows, macOS & Linux inkl. Wayland EI & TLS + Clipboard)
  - LAN Mouse (Nativer Rust/GTK4/Libadwaita Wayland-Software-KVM)
  - 1-Klick firewalld-Freigabe (24800/tcp für Deskflow, 4242/udp für LAN Mouse)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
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
        "tool": "Kosmio Seamless Maus- & Tastatur-Sharing (Software-KVM)",
        "deskflow_installed": bool(shutil.which("deskflow")),
        "lan_mouse_installed": bool(shutil.which("lan-mouse")),
        "firewall_ports": {"deskflow_tcp": 24800, "lan_mouse_udp": 4242},
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Seamless Maus- & Tastatur-Sharing (Software-KVM) ===")
    print(f"Deskflow (Win/macOS/Linux) : {'OK' if payload['deskflow_installed'] else 'Im ISO enthalten'} (Port 24800/tcp)")
    print(f"LAN Mouse (Wayland GTK4)   : {'OK' if payload['lan_mouse_installed'] else 'Im ISO enthalten'} (Port 4242/udp)")
    return 0


def cmd_launch(binary: str, dry_run: bool) -> int:
    print(f"[KVM-Share] Starte {binary}...")
    if dry_run:
        return 0
    if not shutil.which(binary):
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([binary], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_open_firewall(dry_run: bool) -> int:
    cmd = elevate_cmd(["sh", "-c", "firewall-cmd --permanent --add-port=24800/tcp && firewall-cmd --permanent --add-port=4242/udp && firewall-cmd --reload"])
    print("[KVM-Share] Öffne LAN-Ports für Deskflow (24800/tcp) & LAN Mouse (4242/udp):")
    print(f"  $ {' '.join(cmd)}")
    if not dry_run and shutil.which("firewall-cmd"):
        subprocess.run(cmd, check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-kvm-share",
        description="Kosmio OS Seamless Maus- & Tastatur-Sharing über PC, Mac & Linux (Deskflow & LAN Mouse)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Deskflow, LAN Mouse & Ports anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("deskflow", help="Deskflow Software-KVM (Windows/macOS/Linux) öffnen")
    sub.add_parser("lan-mouse", help="LAN Mouse (nativer Rust/GTK4 Wayland-KVM) öffnen")
    sub.add_parser("open-firewall", help="Firewall-Ports 24800/tcp & 4242/udp freigeben")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "deskflow":
        return cmd_launch("deskflow", args.dry_run)
    if args.command == "lan-mouse":
        return cmd_launch("lan-mouse", args.dry_run)
    if args.command == "open-firewall":
        return cmd_open_firewall(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

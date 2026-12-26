#!/usr/bin/env python3
"""
Kosmio OS Mesh-VPN Manager (kosmio-meshvpn) — Tailscale & ZeroTier One

Ergänzt den Kosmio WireGuard Client um Zero-Config Mesh-VPN-Netzwerke:
  - Tailscale (WireGuard-basiertes Mesh-VPN inkl. MagicDNS & Exit-Nodes)
  - ZeroTier One (Virtuelles L2/L3 Ethernet-Mesh-Netzwerk)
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
    ts_state = "nicht installiert"
    if shutil.which("tailscale"):
        p = subprocess.run(["tailscale", "status"], capture_output=True, text=True, check=False)
        ts_state = "verbunden" if p.returncode == 0 else "bereit (getrennt)"
    zt_state = "nicht installiert"
    if shutil.which("zerotier-cli"):
        p = subprocess.run(["zerotier-cli", "info"], capture_output=True, text=True, check=False)
        zt_state = p.stdout.strip() if p.returncode == 0 else "bereit (Dienst inaktiv)"

    payload: dict[str, Any] = {
        "tool": "Kosmio Mesh-VPN Manager (Tailscale & ZeroTier)",
        "tailscale_installed": bool(shutil.which("tailscale")),
        "tailscale_state": ts_state,
        "zerotier_installed": bool(shutil.which("zerotier-cli")),
        "zerotier_state": zt_state,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Mesh-VPN Status (Tailscale & ZeroTier) ===")
    print(f"Tailscale : {ts_state}")
    print(f"ZeroTier  : {zt_state}")
    return 0


def cmd_tailscale(action: str, dry_run: bool) -> int:
    if action == "up":
        cmds = [
            elevate_cmd(["systemctl", "enable", "--now", "tailscaled.service"]),
            elevate_cmd(["tailscale", "up"]),
        ]
    elif action == "down":
        cmds = [elevate_cmd(["tailscale", "down"])]
    else:
        cmds = [["tailscale", "status"]]
    print(f"[Mesh-VPN/Tailscale] Aktion: {action}")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def cmd_zerotier(action: str, network_id: str | None, dry_run: bool) -> int:
    if action == "enable":
        cmds = [elevate_cmd(["systemctl", "enable", "--now", "zerotier-one.service"])]
    elif action == "join":
        if not network_id:
            print("[FEHLER] Bitte --network <16-stellige-ZeroTier-ID> angeben.", file=sys.stderr)
            return 2
        cmds = [
            elevate_cmd(["systemctl", "enable", "--now", "zerotier-one.service"]),
            elevate_cmd(["zerotier-cli", "join", network_id]),
        ]
    elif action == "leave":
        if not network_id:
            print("[FEHLER] Bitte --network <ZeroTier-ID> angeben.", file=sys.stderr)
            return 2
        cmds = [elevate_cmd(["zerotier-cli", "leave", network_id])]
    else:
        cmds = [elevate_cmd(["zerotier-cli", "listnetworks"])]
    print(f"[Mesh-VPN/ZeroTier] Aktion: {action}")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-meshvpn",
        description="Kosmio OS Mesh-VPN Manager (Tailscale & ZeroTier One)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Tailscale & ZeroTier anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_ts = sub.add_parser("tailscale", help="Tailscale verbinden, trennen oder Status prüfen")
    p_ts.add_argument("action", choices=["up", "down", "status"])

    p_zt = sub.add_parser("zerotier", help="ZeroTier aktivieren, Netzwerk beitreten/verlassen oder auflisten")
    p_zt.add_argument("action", choices=["enable", "join", "leave", "list"])
    p_zt.add_argument("--network", default=None, help="16-stellige ZeroTier-Netzwerk-ID")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "tailscale":
        return cmd_tailscale(args.action, args.dry_run)
    if args.command == "zerotier":
        return cmd_zerotier(args.action, args.network, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Hardware-Diagnose & SMART/NVMe-Gesundheits-Monitor (kosmio-diag)

Prüft NVMe-/SATA-SMART-Zustand (nvme-cli, smartmontools), CPU-/GPU-/Board-Sensoren
(lm_sensors) und führt kontrollierte Kurz-Stresstests (stress-ng) aus.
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
    sensors_out = ""
    if shutil.which("sensors"):
        p = subprocess.run(["sensors"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            sensors_out = p.stdout.strip()[:800]

    payload: dict[str, Any] = {
        "tool": "Kosmio Hardware-Diagnose & SMART/NVMe Monitor",
        "smartctl_installed": bool(shutil.which("smartctl")),
        "nvme_cli_installed": bool(shutil.which("nvme")),
        "lm_sensors_installed": bool(shutil.which("sensors")),
        "stress_ng_installed": bool(shutil.which("stress-ng")),
        "sensors_preview": sensors_out,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Hardware-Diagnose & SMART/NVMe Monitor ===")
    print(f"smartmontools (SMART) : {'OK' if payload['smartctl_installed'] else 'Im ISO enthalten'}")
    print(f"nvme-cli (NVMe Health): {'OK' if payload['nvme_cli_installed'] else 'Im ISO enthalten'}")
    print(f"lm_sensors (Temp/Fan) : {'OK' if payload['lm_sensors_installed'] else 'Im ISO enthalten'}")
    print(f"stress-ng (Benchmark) : {'OK' if payload['stress_ng_installed'] else 'Im ISO enthalten'}")
    if sensors_out:
        print("\nSensoren:\n" + sensors_out)
    return 0


def cmd_smart(device: str | None, dry_run: bool) -> int:
    if device:
        cmds = [elevate_cmd(["smartctl", "-H", "-A", device])]
    else:
        cmds = [
            elevate_cmd(["nvme", "list"]),
            elevate_cmd(["smartctl", "--scan"]),
        ]
    print("[Diagnose/SMART] Prüfe NVMe/SATA Laufwerksgesundheit...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run and shutil.which(c[-len(c)] if c[0] not in ("pkexec", "sudo") else c[1]):
            subprocess.run(c, check=False)
    return 0


def cmd_sensors(dry_run: bool) -> int:
    cmd = ["sensors"]
    print(f"[Diagnose/Sensoren] Lese Temperaturen, Spannungen & Lüfter: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("sensors"):
        print("[FEHLER] sensors (lm_sensors) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_stress(seconds: int, dry_run: bool) -> int:
    sec = max(5, min(300, seconds))
    cmd = ["stress-ng", "--cpu", "0", "--vm", "1", "--vm-bytes", "25%", "--timeout", f"{sec}s", "--metrics-brief"]
    print(f"[Diagnose/Stress] Starte kurzen CPU-/RAM-Stabilitätstest ({sec}s): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("stress-ng"):
        print("[FEHLER] stress-ng ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-diag",
        description="Kosmio OS Hardware-Diagnose, SMART/NVMe-Monitor & Sensoren",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Diagnose-Tools & Sensoren-Überblick anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sm = sub.add_parser("smart", help="SMART-/NVMe-Gesundheit aller oder eines Laufwerks prüfen")
    p_sm.add_argument("--device", default=None, help="Optionales Laufwerk, z. B. /dev/nvme0n1")

    sub.add_parser("sensors", help="CPU/GPU/Mainboard-Temperaturen & Lüfter auslesen")

    p_sr = sub.add_parser("stress", help="Kontrollierten CPU/RAM-Stabilitätstest (stress-ng) ausführen")
    p_sr.add_argument("--seconds", type=int, default=15, help="Dauer in Sekunden (5..300)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "smart":
        return cmd_smart(args.device, args.dry_run)
    if args.command == "sensors":
        return cmd_sensors(args.dry_run)
    if args.command == "stress":
        return cmd_stress(args.seconds, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

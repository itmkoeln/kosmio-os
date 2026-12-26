#!/usr/bin/env python3
"""
Kosmio OS USV- / Notstrom-Manager (kosmio-ups)

Verwaltet USB- & Netzwerk-USVs (APC, Eaton, CyberPower, Riello, Tripp Lite, Synology)
über Network UPS Tools (NUT):
  - Automatische USB-USV-Erkennung (nut-scanner -U)
  - 1-Klick Standalone-Konfiguration (nut.conf, ups.conf, upsd.users, upsmon.conf)
    inkl. sauberem Btrfs-Sync & automatischem Herunterfahren bei niedrigem Akkustand
  - Live-Telemetrie (Ladestand %, Watt-Last %, Restlaufzeit, Netzspannung) via upsc
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


NUT_ETC = Path("/etc/nut")


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def query_ups_vars(target: str) -> dict[str, str]:
    if not shutil.which("upsc"):
        return {}
    res = subprocess.run(["upsc", target], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return {}
    out: dict[str, str] = {}
    for ln in res.stdout.splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def cmd_status(etc_dir: Path, ups_name: str, as_json: bool) -> int:
    configured = (etc_dir / "ups.conf").exists() and (etc_dir / "nut.conf").exists()
    live = query_ups_vars(f"{ups_name}@localhost")
    payload: dict[str, Any] = {
        "tool": "Kosmio USV- / Notstrom-Manager (NUT)",
        "nut_installed": bool(shutil.which("upsc") or shutil.which("upsmon")),
        "nut_scanner_installed": bool(shutil.which("nut-scanner")),
        "configured": configured,
        "ups_name": ups_name,
        "live_telemetry": {
            "status": live.get("ups.status", "unbekannt"),
            "battery_charge": live.get("battery.charge", "-"),
            "battery_runtime_sec": live.get("battery.runtime", "-"),
            "ups_load_percent": live.get("ups.load", "-"),
            "input_voltage": live.get("input.voltage", "-"),
        },
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS USV- / Notstrom-Manager (NUT) ===")
    print(f"Network UPS Tools (NUT) : {'OK' if payload['nut_installed'] else 'Im ISO enthalten'}")
    print(f"Konfiguration ({etc_dir}): {'Vorhanden' if configured else 'Noch nicht eingerichtet (configure-usb)'}")
    t = payload["live_telemetry"]
    print(f"USV-Status ({ups_name})  : {t['status']} | Akku: {t['battery_charge']}% | Last: {t['ups_load_percent']}% | Laufzeit: {t['battery_runtime_sec']}s")
    return 0


def cmd_scan(dry_run: bool) -> int:
    cmd = elevate_cmd(["nut-scanner", "-U"])
    print(f"[USV] Suche USB-USVs (APC, Eaton, CyberPower, Tripp Lite): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("nut-scanner"):
        print("[FEHLER] nut-scanner (Paket nut) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_configure_usb(ups_name: str, driver: str, etc_dir: Path, dry_run: bool) -> int:
    mon_pass = secrets.token_hex(12)
    files: dict[Path, str] = {
        etc_dir / "nut.conf": "# Kosmio OS NUT Standalone USB-USV Modus\nMODE=standalone\n",
        etc_dir / "ups.conf": (
            "# Kosmio OS USB-USV Definition (APC / Eaton / CyberPower / HID)\n"
            f"[{ups_name}]\n"
            f"    driver = {driver}\n"
            "    port = auto\n"
            '    desc = "Kosmio Workstation USB-USV"\n'
        ),
        etc_dir / "upsd.users": (
            "[kosmio-mon]\n"
            f"    password = {mon_pass}\n"
            "    upsmon primary\n"
        ),
        etc_dir / "upsmon.conf": (
            f"MONITOR {ups_name}@localhost 1 kosmio-mon {mon_pass} primary\n"
            "MINSUPPLIES 1\n"
            'SHUTDOWNCMD "/usr/bin/sync && /usr/bin/systemctl poweroff"\n'
            "POLLFREQ 5\n"
            "POLLFREQALERT 5\n"
            "DEADTIME 15\n"
            "RBWARNTIME 43200\n"
            "NOCOMMWARNTIME 300\n"
            "FINALDELAY 5\n"
        ),
    }
    print(f"[USV] Erzeuge sichere NUT Standalone-Konfiguration ({ups_name}, Treiber: {driver}) in {etc_dir}")
    if dry_run:
        return 0
    etc_dir.mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        try:
            path.write_text(content, encoding="utf-8")
            if path.name in ("upsd.users", "upsmon.conf"):
                os.chmod(path, 0o640)
        except PermissionError:
            subprocess.run(elevate_cmd(["tee", str(path)]), input=content, text=True, stdout=subprocess.DEVNULL, check=False)
    if etc_dir == NUT_ETC and shutil.which("systemctl"):
        for svc in ("nut-driver.target", "nut-server.service", "nut-monitor.service"):
            subprocess.run(elevate_cmd(["systemctl", "enable", "--now", svc]), check=False)
    return 0


def cmd_query(target: str, dry_run: bool) -> int:
    cmd = ["upsc", target]
    print(f"[USV] Lese Live-Telemetrie von {target}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("upsc"):
        print("[FEHLER] upsc (Paket nut) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-ups",
        description="Kosmio OS USV- / Notstrom-Manager für Workstations (NUT — APC, Eaton, CyberPower)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--etc-dir", type=Path, default=NUT_ETC, help="NUT-Konfigurationsverzeichnis (Standard: /etc/nut)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="USV- & NUT-Status inkl. Akkustand/Last anzeigen")
    p_st.add_argument("--ups", default="kosmio-ups", help="USV-Name")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("scan", help="Angeschlossene USB-USVs automatisch erkennen (nut-scanner)")

    p_cf = sub.add_parser("configure-usb", help="USB-USV Standalone-Überwachung & sauberen Auto-Shutdown einrichten")
    p_cf.add_argument("--name", default="kosmio-ups", help="USV-Bezeichner")
    p_cf.add_argument("--driver", default="usbhid-ups", help="NUT-Treiber (Standard: usbhid-ups)")

    p_qr = sub.add_parser("query", help="Alle Live-Messwerte einer USV per upsc abrufen")
    p_qr.add_argument("--target", default="kosmio-ups@localhost", help="Ziel-USV (<name>@<host>)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.etc_dir, args.ups, args.json)
    if args.command == "scan":
        return cmd_scan(args.dry_run)
    if args.command == "configure-usb":
        return cmd_configure_usb(args.name, args.driver, args.etc_dir, args.dry_run)
    if args.command == "query":
        return cmd_query(args.target, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

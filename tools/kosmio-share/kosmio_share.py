#!/usr/bin/env python3
"""
Kosmio OS AirDrop- & Smartphone-Brücke (kosmio-share)

Nahtloser Dateiaustausch, geteilte Zwischenablage & Benachrichtigungen zwischen
Kosmio OS, iPhone/iPad, Android, macOS und Windows im lokalen WLAN:
  - LocalSend (AirDrop-Alternative ohne Cloud, Port 53317/tcp+udp, Auto-Flathub)
  - KDE Connect (Android/iOS Kopplung: Clipboard, SMS, Benachrichtigungen, Remote-Touchpad, Ports 1714-1764)
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from typing import Any

FLATHUB_REPO_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _has_flatpak_app(app_id: str) -> bool:
    if not shutil.which("flatpak"):
        return False
    p = subprocess.run(["flatpak", "info", app_id], capture_output=True, text=True, check=False)
    return p.returncode == 0


def ensure_flathub_user(dry_run: bool = False) -> bool:
    add_cmd = ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO_URL]
    if dry_run:
        print(f"  $ {' '.join(add_cmd)}")
        return True
    if not shutil.which("flatpak"):
        print("[FEHLER] flatpak nicht gefunden.", file=sys.stderr)
        return False
    proc = subprocess.run(add_cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        print(f"[FEHLER] Flathub konnte nicht registriert werden: {(proc.stderr or proc.stdout).strip()}", file=sys.stderr)
        return False
    return True


def detect_kdeconnect_devices() -> list[str]:
    if shutil.which("kdeconnect-cli"):
        p = subprocess.run(["kdeconnect-cli", "-l"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return [ln.strip() for ln in p.stdout.splitlines() if ln.strip().startswith("- ")]
    return []


def cmd_status(as_json: bool) -> int:
    ls_native = bool(shutil.which("localsend_app") or shutil.which("localsend"))
    ls_flatpak = _has_flatpak_app("org.localsend.localsend_app")
    devices = detect_kdeconnect_devices()
    payload: dict[str, Any] = {
        "tool": "Kosmio AirDrop- & Smartphone-Brücke (LocalSend + KDE Connect)",
        "localsend_installed": ls_native or ls_flatpak,
        "localsend_mode": "nativ" if ls_native else ("flatpak" if ls_flatpak else "1-Klick via setup-localsend (Flathub)"),
        "kdeconnect_installed": bool(shutil.which("kdeconnect-cli")),
        "paired_devices": devices,
        "firewall_ports": ["53317/tcp", "53317/udp", "1714-1764/tcp", "1714-1764/udp"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS AirDrop- & Smartphone-Brücke ===")
    print(f"LocalSend (AirDrop LAN) : {payload['localsend_mode']}")
    print(f"KDE Connect (Android/iOS): {'OK' if payload['kdeconnect_installed'] else 'Im ISO enthalten'} ({len(devices)} Geräte)")
    for d in devices:
        print(f"  {d}")
    return 0


def cmd_open_firewall(dry_run: bool) -> int:
    ports = ("53317/tcp", "53317/udp", "1714-1764/tcp", "1714-1764/udp")
    shell_parts = [f"firewall-cmd --permanent --add-port={shlex.quote(p)}" for p in ports]
    shell_parts.append("firewall-cmd --reload")
    cmd = elevate_cmd(["sh", "-c", " && ".join(shell_parts)])
    print("[Share/Firewall] Schalte LocalSend (53317) & KDE Connect (1714-1764) im LAN frei...")
    print(f"  $ {' '.join(cmd)}")
    if not dry_run and shutil.which("firewall-cmd"):
        subprocess.run(cmd, check=False)
    return 0


def cmd_setup_localsend(dry_run: bool) -> int:
    native = shutil.which("localsend_app") or shutil.which("localsend")
    if native:
        print(f"[Share/LocalSend] Starte natives LocalSend: {native}")
        if not dry_run:
            _launch_detached([native])
        return 0
    app_id = "org.localsend.localsend_app"
    install_cmd = ["flatpak", "install", "--user", "-y", "flathub", app_id]
    run_cmd = ["flatpak", "run", app_id]
    print(f"[Share/LocalSend] Richte LocalSend via Flathub ein & starte es...")
    if dry_run:
        ensure_flathub_user(dry_run=True)
        print(f"  [DRY-RUN] $ {' '.join(install_cmd)}")
        print(f"  [DRY-RUN] $ {' '.join(run_cmd)}")
        return 0
    if not _has_flatpak_app(app_id):
        if not ensure_flathub_user(dry_run=False):
            return 1
        res = subprocess.run(install_cmd, check=False)
        if res.returncode != 0:
            print(f"[FEHLER] LocalSend-Installation fehlgeschlagen (Exit {res.returncode}).", file=sys.stderr)
            return res.returncode
    _launch_detached(run_cmd)
    print("[Share/LocalSend] LocalSend gestartet! (Firewall-Ports 53317/tcp+udp bei Bedarf über 'open-firewall' öffnen.)")
    return 0


def cmd_pair_phone(dry_run: bool) -> int:
    print("[Share/KDE Connect] Suche Android- & iOS-Geräte im WLAN und öffne Kopplungs-App...")
    if dry_run:
        print("  [DRY-RUN] $ kdeconnect-cli --refresh")
        print("  [DRY-RUN] $ kdeconnect-app")
        return 0
    if shutil.which("kdeconnect-cli"):
        subprocess.run(["kdeconnect-cli", "--refresh"], check=False)
        subprocess.run(["kdeconnect-cli", "-a"], check=False)
    gui = shutil.which("kdeconnect-app") or shutil.which("kdeconnect-settings")
    if gui:
        _launch_detached([gui])
        print(f"[Share/KDE Connect] {gui} gestartet.")
        return 0
    print("[FEHLER] kdeconnect-app nicht gefunden.", file=sys.stderr)
    return 1


def cmd_send(file_path: str, device: str | None, dry_run: bool) -> int:
    if device and shutil.which("kdeconnect-cli"):
        cmd = ["kdeconnect-cli", "--device", device, "--share", file_path]
        print(f"[Share] Sende '{file_path}' per KDE Connect: {' '.join(cmd)}")
        if not dry_run:
            return subprocess.run(cmd, check=False).returncode
        return 0
    print(f"[Share] Öffne LocalSend für Datei '{file_path}'...")
    return cmd_setup_localsend(dry_run)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-share",
        description="Kosmio OS AirDrop- & Smartphone-Brücke (LocalSend + KDE Connect)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="LocalSend-, KDE-Connect- & Geräte-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("setup-localsend", help="LocalSend (AirDrop-Alternative) einrichten & starten")
    sub.add_parser("open-firewall", help="LAN-Firewall-Ports für LocalSend & KDE Connect öffnen")
    sub.add_parser("pair-phone", help="Smartphone (Android/iOS) per KDE Connect koppeln")

    p_sd = sub.add_parser("send", help="Datei an gekoppeltes Smartphone oder via LocalSend senden")
    p_sd.add_argument("--file", required=True, help="Pfad zur Datei")
    p_sd.add_argument("--device", default=None, help="Optionale KDE-Connect Geräte-ID")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "setup-localsend":
        return cmd_setup_localsend(args.dry_run)
    if args.command == "open-firewall":
        return cmd_open_firewall(args.dry_run)
    if args.command == "pair-phone":
        return cmd_pair_phone(args.dry_run)
    if args.command == "send":
        return cmd_send(args.file, args.device, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

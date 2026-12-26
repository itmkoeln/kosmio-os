#!/usr/bin/env python3
"""
Kosmio OS 1-Klick App-Sandboxing & Kiosk-Mode Manager (kosmio-sandbox)

Bietet:
  - 1-Klick Firejail-Sandboxing (Namespaces, seccomp-bpf, optionales RAM-Private-Home & Offline-Netzwerk)
  - Abgeriegelter Fullscreen Wayland Kiosk-Modus via `cage` (z. B. für Info-Terminals, Banking-Browser oder Einzel-Apps)
  - Flatseal Integration für grafische Flatpak-Berechtigungsverwaltung (inkl. Auto-Flathub)
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from typing import Any

FLATHUB_REPO_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio 1-Klick App-Sandboxing & Kiosk-Modus (Firejail / Cage / Flatseal)",
        "firejail_installed": bool(shutil.which("firejail")),
        "cage_installed": bool(shutil.which("cage")),
        "flatpak_installed": bool(shutil.which("flatpak")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS App-Sandboxing & Kiosk-Modus ===")
    print(f"Firejail Sandbox (seccomp) : {'OK' if payload['firejail_installed'] else 'Im ISO enthalten'}")
    print(f"Cage Wayland Kiosk         : {'OK' if payload['cage_installed'] else 'Im ISO enthalten'}")
    print(f"Flatseal / Flatpak         : {'OK' if payload['flatpak_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_run(app: str, private_home: bool, no_net: bool, dry_run: bool) -> int:
    cmd = ["firejail", "--seccomp", "--caps.drop=all", "--nonewprivs"]
    if private_home:
        cmd.append("--private")
    if no_net:
        cmd.append("--net=none")
    cmd.extend(shlex.split(app))
    print(f"[Sandbox] Starte '{app}' isoliert: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("firejail"):
        print("[FEHLER] firejail ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached(cmd)
    return 0


def cmd_kiosk(app: str, url: str | None, private_home: bool, dry_run: bool) -> int:
    inner = shlex.split(app)
    if url:
        if "vivaldi" in inner[0] or "chromium" in inner[0] or "firefox" in inner[0]:
            inner.extend(["--kiosk", url])
        else:
            inner.append(url)

    sandbox_part = ["firejail", "--seccomp", "--nonewprivs"]
    if private_home:
        sandbox_part.append("--private")

    cmd = ["cage", "-s", "--", *sandbox_part, *inner]
    print(f"[Kiosk] Starte abgeriegelten Fullscreen Wayland Kiosk: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("cage"):
        print("[FEHLER] cage (Wayland Kiosk Compositor) ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached(cmd)
    return 0


def cmd_flatseal(dry_run: bool) -> int:
    app_id = "com.github.tchx84.Flatseal"
    remote_cmd = ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO_URL]
    install_cmd = ["flatpak", "install", "--user", "-y", "flathub", app_id]
    run_cmd = ["flatpak", "run", app_id]
    print("[Sandbox/Flatseal] Öffne grafische Flatpak-Rechteverwaltung...")
    if dry_run:
        print(f"  [DRY-RUN] $ {' '.join(remote_cmd)}")
        print(f"  [DRY-RUN] $ {' '.join(install_cmd)}")
        print(f"  [DRY-RUN] $ {' '.join(run_cmd)}")
        return 0
    if not shutil.which("flatpak"):
        print("[FEHLER] flatpak ist nicht installiert.", file=sys.stderr)
        return 1
    chk = subprocess.run(["flatpak", "info", app_id], capture_output=True, check=False)
    if chk.returncode != 0:
        r_add = subprocess.run(remote_cmd, capture_output=True, text=True, check=False)
        if r_add.returncode != 0:
            print(f"[FEHLER] Flathub nicht erreichbar: {(r_add.stderr or r_add.stdout).strip()}", file=sys.stderr)
            return r_add.returncode
        r_inst = subprocess.run(install_cmd, check=False)
        if r_inst.returncode != 0:
            print(f"[FEHLER] Flatseal-Installation fehlgeschlagen (Exit {r_inst.returncode}).", file=sys.stderr)
            return r_inst.returncode
    _launch_detached(run_cmd)
    print("[Sandbox/Flatseal] Flatseal gestartet.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-sandbox",
        description="Kosmio OS 1-Klick App-Sandboxing (Firejail/Flatseal) & Wayland Kiosk-Modus (cage)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Sandbox- & Kiosk-Werkzeugstatus anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_run = sub.add_parser("run", help="Anwendung isoliert in Firejail-Sandbox starten")
    p_run.add_argument("--app", default="vivaldi-stable", help="Anwendungsbefehl (Standard: vivaldi-stable)")
    p_run.add_argument("--private", action="store_true", help="Temporäres RAM-Home ohne Spuren auf der Platte")
    p_run.add_argument("--no-net", action="store_true", help="Netzwerkzugriff vollständig sperren")

    p_kk = sub.add_parser("kiosk", help="Einzel-App oder Browser im Vollbild-Kiosk-Modus (cage + firejail) starten")
    p_kk.add_argument("--app", default="vivaldi-stable", help="Anwendung für den Kiosk-Modus")
    p_kk.add_argument("--url", default=None, help="Optionale Start-URL im Browser-Kiosk")
    p_kk.add_argument("--private", action="store_true", help="Spurloser RAM-Kiosk (empfohlen für Terminals/Banking)")

    sub.add_parser("flatseal", help="Flatseal Rechteverwaltung für Flatpak-Apps öffnen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "run":
        return cmd_run(args.app, args.private, args.no_net, args.dry_run)
    if args.command == "kiosk":
        return cmd_kiosk(args.app, args.url, args.private, args.dry_run)
    if args.command == "flatseal":
        return cmd_flatseal(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

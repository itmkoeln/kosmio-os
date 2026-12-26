#!/usr/bin/env python3
"""
Kosmio OS Input-Ergonomie, Tastatur-Remapping & Barrierefreiheit (kosmio-ergo)

Steuert:
  - Systemweites Hardware-Tastatur-Remapping via `keyd` (Wayland & TTY!):
      * standard          : Standard-Tastaturbelegung (kein Remap)
      * capslock-esc-ctrl : CapsLock -> Tippen = Escape, Halten = Strg (ideal für Entwickler)
      * macos-shortcuts   : macOS-ähnliche Tastaturkürzel (Super/Cmd + C/V/X/A/Z/T/W)
  - Barrierefreiheit: GNOME/Wayland Screenreader `orca`
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

KEYD_CONF = Path("/etc/keyd/default.conf")

KEYD_PROFILES: dict[str, str] = {
    "standard": "# Kosmio OS keyd Standard (kein Remapping aktiv)\n[ids]\n*\n\n[main]\n",
    "capslock-esc-ctrl": (
        "# Kosmio OS keyd Ergonomie-Profil: CapsLock = Tap Escape / Hold Control\n"
        "[ids]\n*\n\n[main]\n"
        "capslock = overload(control, esc)\n"
    ),
    "macos-shortcuts": (
        "# Kosmio OS keyd macOS-Shortcuts-Profil (Super/Cmd für Kopieren/Einfügen/Tabs)\n"
        "[ids]\n*\n\n[main]\n"
        "leftmeta = layer(kosmio_mac)\n\n"
        "[kosmio_mac:M]\n"
        "c = C-c\n"
        "v = C-v\n"
        "x = C-x\n"
        "a = C-a\n"
        "z = C-z\n"
        "s = C-s\n"
        "f = C-f\n"
        "t = C-t\n"
        "w = C-w\n"
        "q = A-f4\n"
    ),
}


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def detect_active_profile() -> str:
    if KEYD_CONF.exists():
        txt = KEYD_CONF.read_text(encoding="utf-8", errors="replace")
        if "kosmio_mac" in txt:
            return "macos-shortcuts"
        if "overload(control, esc)" in txt:
            return "capslock-esc-ctrl"
    return "standard"


def cmd_status(as_json: bool) -> int:
    active = detect_active_profile()
    payload: dict[str, Any] = {
        "tool": "Kosmio Input-Ergonomie & Barrierefreiheit (keyd + Orca)",
        "keyd_installed": bool(shutil.which("keyd")),
        "active_keymap_profile": active,
        "available_profiles": list(KEYD_PROFILES.keys()),
        "orca_installed": bool(shutil.which("orca")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Input-Ergonomie & Barrierefreiheit ===")
    print(f"keyd Remapping Daemon : {'OK' if payload['keyd_installed'] else 'Im ISO enthalten'} (Profil: {active})")
    print(f"Screenreader (Orca)   : {'OK' if payload['orca_installed'] else 'Im ISO enthalten'}")
    print(f"Verfügbare Profile    : {', '.join(KEYD_PROFILES.keys())}")
    return 0


def cmd_apply_keymap(profile: str, dry_run: bool) -> int:
    content = KEYD_PROFILES[profile]
    print(f"[Ergo/keyd] Aktiviere Tastatur-Profil '{profile}' -> {KEYD_CONF}")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {KEYD_CONF} & aktiviere keyd.service")
        return 0
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(KEYD_CONF)]), check=False)
        if profile == "standard":
            subprocess.run(elevate_cmd(["systemctl", "disable", "--now", "keyd.service"]), check=False)
        else:
            subprocess.run(elevate_cmd(["systemctl", "enable", "--now", "keyd.service"]), check=False)
            subprocess.run(elevate_cmd(["keyd", "reload"]), check=False)
    finally:
        tmp_path.unlink(missing_ok=True)
    print(f"[Ergo/keyd] Tastatur-Profil '{profile}' aktiv.")
    return 0


def cmd_orca(state: str, dry_run: bool) -> int:
    if state == "off":
        print("[Ergo/Orca] Beende Screenreader Orca...")
        if not dry_run and shutil.which("pkill"):
            subprocess.run(["pkill", "-x", "orca"], check=False)
        return 0
    print("[Ergo/Orca] Starte Screenreader Orca (Wayland/AT-SPI)...")
    if dry_run:
        return 0
    if not shutil.which("orca"):
        print("[FEHLER] orca ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(["orca"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-ergo",
        description="Kosmio OS Input-Ergonomie (keyd Tastatur-Remapping) & Barrierefreiheit (Orca Screenreader)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Aktives keyd-Profil & Orca-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_km = sub.add_parser("apply-keymap", help="Systemweites keyd-Tastaturprofil anwenden")
    p_km.add_argument("--profile", choices=list(KEYD_PROFILES.keys()), default="capslock-esc-ctrl")

    p_or = sub.add_parser("orca", help="Screenreader Orca ein- oder ausschalten")
    p_or.add_argument("--state", choices=["on", "off"], default="on")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "apply-keymap":
        return cmd_apply_keymap(args.profile, args.dry_run)
    if args.command == "orca":
        return cmd_orca(args.state, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

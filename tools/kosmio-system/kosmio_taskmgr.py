#!/usr/bin/env python3
"""
Kosmio OS Moderner Task-Manager, Autostart- & Live-Netzwerk-Wächter (kosmio-taskmgr)

Vereint Windows-Task-Manager & Autoruns-Komfort nativ auf COSMIC Wayland:
  - GTK4/Libadwaita Task-Manager (`resources`) für CPU, RAM, NVMe/SSD, Netzwerk & Apps
  - Terminal-Systemmonitor (`btop`)
  - Live-Prozess-Netzwerk-Monitor (`bandwhich` — zeigt pro App aktive Verbindungen & Traffic)
  - XDG-Autostart-Manager (`~/.config/autostart` + `/etc/xdg/autostart`, non-destruktives Ein-/Ausschalten)
  - Systemd-Dienst-Übersicht (`systemctl`)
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


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _user_autostart_dir(override: Path | None = None) -> Path:
    return override if override else (Path.home() / ".config" / "autostart")


def list_autostart_entries(user_dir: Path | None = None, sys_dir: Path | None = None) -> list[dict[str, Any]]:
    u_dir = _user_autostart_dir(user_dir)
    s_dir = sys_dir if sys_dir else Path("/etc/xdg/autostart")
    entries: dict[str, dict[str, Any]] = {}

    for scope, d in (("system", s_dir), ("user", u_dir)):
        if not d.exists():
            continue
        for f in sorted(d.glob("*.desktop")):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            name = f.stem
            hidden = False
            enabled = True
            for ln in txt.splitlines():
                if ln.startswith("Name="):
                    name = ln.split("=", 1)[1].strip()
                elif ln.startswith("Hidden="):
                    hidden = ln.split("=", 1)[1].strip().lower() == "true"
                elif ln.startswith("X-GNOME-Autostart-enabled="):
                    enabled = ln.split("=", 1)[1].strip().lower() != "false"
            entries[f.stem] = {
                "id": f.stem,
                "name": name,
                "scope": scope,
                "active": (not hidden) and enabled,
                "path": str(f),
            }
    return [entries[k] for k in sorted(entries.keys())]


def toggle_autostart_entry(entry_id: str, enable: bool, user_dir: Path | None = None, sys_dir: Path | None = None, dry_run: bool = False) -> int:
    clean_id = entry_id.removesuffix(".desktop")
    u_dir = _user_autostart_dir(user_dir)
    s_dir = sys_dir if sys_dir else Path("/etc/xdg/autostart")
    dst = u_dir / f"{clean_id}.desktop"
    src = dst if dst.exists() else (s_dir / f"{clean_id}.desktop")

    if dry_run:
        print(f"[DRY-RUN] Würde Autostart '{clean_id}' -> {'AKTIV' if enable else 'DEAKTIVIERT'} in {dst} setzen.")
        return 0

    u_dir.mkdir(parents=True, exist_ok=True)
    if src.exists():
        lines = [
            ln for ln in src.read_text(encoding="utf-8", errors="ignore").splitlines()
            if not ln.startswith("Hidden=") and not ln.startswith("X-GNOME-Autostart-enabled=")
        ]
    else:
        lines = ["[Desktop Entry]", "Type=Application", f"Name={clean_id}"]
    lines.append(f"Hidden={'false' if enable else 'true'}")
    lines.append(f"X-GNOME-Autostart-enabled={'true' if enable else 'false'}")
    dst.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"[TaskMgr] Autostart '{clean_id}' -> {'AKTIVIERT' if enable else 'DEAKTIVIERT'} ({dst})")
    return 0


def cmd_status(as_json: bool, user_dir: Path | None = None) -> int:
    autostarts = list_autostart_entries(user_dir=user_dir)
    payload: dict[str, Any] = {
        "tool": "Kosmio Task-Manager, Autostart- & Live-Netzwerk-Wächter",
        "resources_installed": bool(shutil.which("resources")),
        "btop_installed": bool(shutil.which("btop")),
        "bandwhich_installed": bool(shutil.which("bandwhich")),
        "autostart_total": len(autostarts),
        "autostart_active": sum(1 for a in autostarts if a["active"]),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Task-Manager, Autostart & Netzwerk-Wächter ===")
    print(f"Resources (GTK4 Task-Manager): {'OK' if payload['resources_installed'] else 'Im ISO enthalten'}")
    print(f"btop (Terminal-Monitor)      : {'OK' if payload['btop_installed'] else 'Im ISO enthalten'}")
    print(f"bandwhich (Prozess-Traffic)  : {'OK' if payload['bandwhich_installed'] else 'Im ISO enthalten'}")
    print(f"Autostart-Einträge           : {payload['autostart_active']} aktiv / {payload['autostart_total']} gesamt")
    return 0


def cmd_gui(dry_run: bool) -> int:
    print("[TaskMgr] Starte Resources (GTK4/Libadwaita Task-Manager)...")
    if dry_run:
        return 0
    exe = shutil.which("resources")
    if not exe:
        print("[FEHLER] resources ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached([exe])
    return 0


def cmd_btop(dry_run: bool) -> int:
    print("[TaskMgr] Starte btop System-Monitor...")
    if dry_run:
        return 0
    if not shutil.which("btop"):
        print("[FEHLER] btop ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(["btop"], check=False).returncode


def cmd_net_monitor(dry_run: bool) -> int:
    cmd = elevate_cmd(["bandwhich"])
    print(f"[TaskMgr/Netzwerk] Starte Live-Prozess-Traffic-Monitor: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("bandwhich"):
        print("[FEHLER] bandwhich ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_services(failed_only: bool, dry_run: bool) -> int:
    cmd = ["systemctl", "list-units", "--type=service", "--no-pager"]
    if failed_only:
        cmd.append("--failed")
    print(f"[TaskMgr/Dienste] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("systemctl"):
        print("[TaskMgr/Dienste] systemctl nicht verfügbar (nur auf Linux/Kosmio OS).")
        return 0
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-taskmgr",
        description="Kosmio OS Moderner Task-Manager (resources/btop), Autostart- & Prozess-Netzwerk-Wächter (bandwhich)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    parser.add_argument("--autostart-dir", type=Path, default=None, help="Optionales User-Autostart-Verzeichnis")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Task-Manager, Netzwerk-Wächter & Autostart anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("gui", help="Grafischen GTK4/Libadwaita Task-Manager (resources) öffnen")
    sub.add_parser("btop", help="Terminal-Ressourcenmonitor (btop) starten")
    sub.add_parser("net-monitor", help="Live-Netzwerk-Traffic pro Prozess anzeigen (bandwhich)")

    p_al = sub.add_parser("autostart-list", help="Alle Desktop-Autostart-Einträge auflisten")
    p_al.add_argument("--json", action="store_true")

    p_at = sub.add_parser("autostart-toggle", help="Einen Autostart-Eintrag aktivieren oder deaktivieren")
    p_at.add_argument("--name", required=True, help="Name/ID der .desktop-Datei")
    p_at.add_argument("--state", choices=["on", "off"], required=True)

    p_sv = sub.add_parser("services", help="Systemd-Dienste prüfen")
    p_sv.add_argument("--failed", action="store_true", help="Nur fehlgeschlagene Dienste anzeigen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json, user_dir=args.autostart_dir)
    if args.command == "gui":
        return cmd_gui(args.dry_run)
    if args.command == "btop":
        return cmd_btop(args.dry_run)
    if args.command == "net-monitor":
        return cmd_net_monitor(args.dry_run)
    if args.command == "autostart-list":
        items = list_autostart_entries(user_dir=args.autostart_dir)
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        else:
            for it in items:
                st = "AKTIV" if it["active"] else "AUS  "
                print(f"  [{st}] {it['id']:<34} ({it['scope']}) — {it['name']}")
        return 0
    if args.command == "autostart-toggle":
        return toggle_autostart_entry(args.name, enable=(args.state == "on"), user_dir=args.autostart_dir, dry_run=args.dry_run)
    if args.command == "services":
        return cmd_services(args.failed, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

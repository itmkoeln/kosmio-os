#!/usr/bin/env python3
"""
Kosmio OS Multi-Monitor-, Dock-Profil- & Präsentations-Manager (kosmio-dock-display)

Vereint:
  - Automatisches Umschalten gespeicherter Monitor-Layouts beim An-/Abstecken von
    USB-C-/Thunderbolt-Docks & Beamern über kanshi + wlr-randr / cosmic-randr
  - Profil-Schnappschüsse (~/.config/kanshi/config) für Büro-Dock, Mobil & Beamer
  - 1-Klick-Präsentationsmodus (deaktiviert Bildschirmschoner/Standby via systemd-inhibit
    und spiegelt optional Beamer-Ausgänge)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


KANSHI_CONFIG = Path.home() / ".config" / "kanshi" / "config"
PRESENT_PID_FILE = Path.home() / ".cache" / "kosmio" / "presentation-inhibit.pid"


def parse_cosmic_randr_list(raw: str) -> list[dict[str, Any]]:
    """Parst `cosmic-randr list` Ausgabe in das einheitliche Output-Format."""
    outputs: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in raw.splitlines():
        if not line.strip():
            continue
        if not line.startswith((" ", "\t")):
            if cur:
                outputs.append(cur)
            m_hdr = re.match(r"^([A-Za-z0-9_.-]+)\s*(?:\(([^)]*)\))?", line.strip())
            name = m_hdr.group(1) if m_hdr else line.strip().split()[0]
            desc = (m_hdr.group(2) or "").strip() if m_hdr else ""
            cur = {"name": name, "description": desc, "enabled": "disabled" not in line.lower(), "width": 1920, "height": 1080, "refresh": 60.0, "scale": 1.0, "x": 0, "y": 0}
        elif cur is not None:
            s = line.strip()
            m_mode = re.search(r"(\d{3,5})x(\d{3,5})\s*@\s*([\d.]+)\s*Hz.*current", s, flags=re.IGNORECASE)
            if m_mode:
                cur["width"], cur["height"], cur["refresh"] = int(m_mode.group(1)), int(m_mode.group(2)), round(float(m_mode.group(3)), 2)
            m_pos = re.search(r"Position:\s*(-?\d+)\s*,\s*(-?\d+)", s, flags=re.IGNORECASE)
            if m_pos:
                cur["x"], cur["y"] = int(m_pos.group(1)), int(m_pos.group(2))
            m_sc = re.search(r"Scale:\s*([\d.]+)", s, flags=re.IGNORECASE)
            if m_sc:
                cur["scale"] = float(m_sc.group(1))
    if cur:
        outputs.append(cur)
    return outputs


def detect_outputs() -> list[dict[str, Any]]:
    """Liest angeschlossene Wayland-Monitore primär via cosmic-randr, mit Fallback auf wlr-randr --json."""
    if shutil.which("cosmic-randr"):
        res = subprocess.run(["cosmic-randr", "list"], capture_output=True, text=True, check=False)
        if res.returncode == 0 and res.stdout.strip():
            parsed = parse_cosmic_randr_list(res.stdout)
            if parsed:
                return parsed
    if shutil.which("wlr-randr"):
        res = subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True, check=False)
        if res.returncode == 0 and res.stdout.strip():
            try:
                data = json.loads(res.stdout)
                outputs: list[dict[str, Any]] = []
                for item in data:
                    modes = item.get("modes") or []
                    cur = next((m for m in modes if m.get("current")), modes[0] if modes else {})
                    pos = item.get("position") or {"x": 0, "y": 0}
                    outputs.append(
                        {
                            "name": item.get("name", "unknown"),
                            "description": item.get("description", ""),
                            "enabled": bool(item.get("enabled", True)),
                            "width": int(cur.get("width", 1920)),
                            "height": int(cur.get("height", 1080)),
                            "refresh": round(float(cur.get("refresh", 60.0)), 2),
                            "scale": float(item.get("scale", 1.0)),
                            "x": int(pos.get("x", 0)),
                            "y": int(pos.get("y", 0)),
                        }
                    )
                return outputs
            except (json.JSONDecodeError, ValueError, TypeError):
                pass
    return []


def parse_kanshi_profiles(config_path: Path) -> list[str]:
    if not config_path.exists():
        return []
    text = config_path.read_text(encoding="utf-8", errors="ignore")
    return re.findall(r"^\s*profile\s+([A-Za-z0-9_.-]+)\s*\{", text, flags=re.MULTILINE)


def render_kanshi_profile_block(name: str, outputs: list[dict[str, Any]]) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name.strip()) or "kosmio-profile"
    lines = [f"profile {safe_name} {{"]
    if not outputs:
        lines.append("    output * enable")
    else:
        for out in outputs:
            if not out.get("enabled", True):
                lines.append(f"    output {out['name']} disable")
            else:
                lines.append(
                    f"    output {out['name']} enable mode {out['width']}x{out['height']}@{out['refresh']}Hz "
                    f"position {out['x']},{out['y']} scale {out['scale']}"
                )
    lines.append("}")
    return "\n".join(lines) + "\n"


def is_presentation_active(pid_file: Path = PRESENT_PID_FILE) -> bool:
    if not pid_file.exists():
        return False
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        if pid <= 0:
            return False
        os.kill(pid, 0)
        return True
    except (ValueError, OSError):
        return False


def cmd_status(config_path: Path, as_json: bool) -> int:
    outputs = detect_outputs()
    profiles = parse_kanshi_profiles(config_path)
    pres_active = is_presentation_active()
    payload: dict[str, Any] = {
        "tool": "Kosmio Multi-Monitor-, Dock-Profil- & Präsentations-Manager",
        "kanshi_installed": bool(shutil.which("kanshi")),
        "wlr_randr_installed": bool(shutil.which("wlr-randr")),
        "cosmic_randr_installed": bool(shutil.which("cosmic-randr")),
        "config_path": str(config_path),
        "saved_profiles": profiles,
        "connected_outputs": outputs,
        "presentation_mode_active": pres_active,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Multi-Monitor-, Dock-Profil- & Präsentations-Status ===")
    print(f"kanshi (Auto-Dock-Switch): {'OK' if payload['kanshi_installed'] else 'Im ISO enthalten'}")
    print(f"wlr-randr / cosmic-randr : wlr-randr={payload['wlr_randr_installed']}, cosmic-randr={payload['cosmic_randr_installed']}")
    print(f"Gespeicherte Profile     : {', '.join(profiles) if profiles else 'Noch keine (init-presets oder save-profile)'}")
    print(f"Erkannte Monitore        : {len(outputs)}")
    print(f"Präsentationsmodus       : {'AKTIV (Standby/Sperre pausiert)' if pres_active else 'Aus'}")
    return 0


def cmd_list_outputs(as_json: bool) -> int:
    outputs = detect_outputs()
    if as_json:
        print(json.dumps({"outputs": outputs}, indent=2, ensure_ascii=False))
        return 0
    if not outputs:
        print("[Displays] Keine aktiven Wayland-Outputs über wlr-randr erkannt (Desktop-Sitzung erforderlich).")
        return 0
    for o in outputs:
        print(f"- {o['name']}: {o['width']}x{o['height']}@{o['refresh']}Hz pos={o['x']},{o['y']} scale={o['scale']} ({o['description']})")
    return 0


def cmd_save_profile(name: str, config_path: Path, dry_run: bool) -> int:
    outputs = detect_outputs()
    block = render_kanshi_profile_block(name, outputs)
    print(f"[Dock-Display] Speichere kanshi-Profil '{name}' -> {config_path}")
    print(block.rstrip())
    if dry_run:
        return 0
    config_path.parent.mkdir(parents=True, exist_ok=True)
    existing = config_path.read_text(encoding="utf-8", errors="ignore") if config_path.exists() else ""
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name.strip()) or "kosmio-profile"
    cleaned = re.sub(rf"(?ms)^\s*profile\s+{re.escape(safe_name)}\s*\{{.*?\}}\s*", "", existing).strip()
    new_content = (cleaned + "\n\n" + block) if cleaned else block
    config_path.write_text(new_content, encoding="utf-8")
    if shutil.which("kanshictl"):
        subprocess.run(["kanshictl", "reload"], check=False)
    return 0


def cmd_init_presets(config_path: Path, dry_run: bool) -> int:
    starter = (
        "# Kosmio OS kanshi Auto-Dock & Multi-Monitor Profile\n"
        "# Schaltet Layouts automatisch beim An-/Abstecken von USB-C-/Thunderbolt-Docks & Beamern um.\n\n"
        "profile mobile-laptop {\n"
        "    output eDP-1 enable\n"
        "}\n\n"
        "profile office-dock {\n"
        "    output eDP-1 enable position 0,0\n"
        "    output DP-1 enable position 1920,0\n"
        "}\n\n"
        "profile beamer-present {\n"
        "    output eDP-1 enable position 0,0\n"
        "    output HDMI-A-1 enable position 1920,0\n"
        "}\n"
    )
    print(f"[Dock-Display] Initialisiere Standard-Dock-Profile -> {config_path}")
    if dry_run:
        return 0
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(starter, encoding="utf-8")
    return 0


def cmd_presentation(state: str, mirror: bool, dry_run: bool) -> int:
    if state == "off":
        print(f"[Präsentation] Beende Präsentationsmodus (PID-Datei: {PRESENT_PID_FILE})")
        if dry_run:
            return 0
        if PRESENT_PID_FILE.exists():
            try:
                pid = int(PRESENT_PID_FILE.read_text(encoding="utf-8").strip())
                os.kill(pid, signal.SIGTERM)
            except (ValueError, OSError):
                pass
            try:
                PRESENT_PID_FILE.unlink()
            except OSError:
                pass
        print("[Präsentation] Standby & Bildschirmschoner wieder normal aktiv.")
        return 0

    cmd = [
        "systemd-inhibit",
        "--what=idle:sleep:handle-lid-switch",
        "--who=Kosmio Praesentationsmodus",
        "--why=Praesentation / Beamer aktiv",
        "sleep",
        "86400",
    ]
    print(f"[Präsentation] Aktiviere Präsentationsmodus (Standby/Sperre pausiert, Mirror={mirror}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("systemd-inhibit"):
        print("[FEHLER] systemd-inhibit ist nicht verfügbar.", file=sys.stderr)
        return 1
    if is_presentation_active():
        print("[Präsentation] Präsentationsmodus läuft bereits.")
        return 0
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    PRESENT_PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PRESENT_PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    if mirror and shutil.which("wlr-randr"):
        outputs = detect_outputs()
        if len(outputs) >= 2:
            subprocess.run(["wlr-randr", "--output", outputs[1]["name"], "--pos", "0,0"], check=False)
    print(f"[Präsentation] Aktiv (PID {proc.pid}). Zum Beenden: kosmio-dock-display presentation --state off")
    return 0


def cmd_reload(dry_run: bool) -> int:
    cmd = ["kanshictl", "reload"] if shutil.which("kanshictl") else ["kanshi"]
    print(f"[Dock-Display] Lade kanshi Monitor-Profile neu: {' '.join(cmd)}")
    if dry_run:
        return 0
    if shutil.which("kanshictl"):
        rc = subprocess.run(["kanshictl", "reload"], check=False).returncode
        if rc == 0:
            return 0
    if shutil.which("kanshi"):
        subprocess.Popen(["kanshi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return 0
    print("[FEHLER] kanshi ist nicht installiert.", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-dock-display",
        description="Kosmio OS Multi-Monitor-, Dock-Profil- (kanshi) & Präsentations-Manager",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--config", type=Path, default=KANSHI_CONFIG, help="Pfad zur kanshi-Konfiguration")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von kanshi, Monitoren & Präsentationsmodus anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_lo = sub.add_parser("list-outputs", help="Verbundene Wayland-Monitore & Modi anzeigen")
    p_lo.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sv = sub.add_parser("save-profile", help="Aktuelles Monitor-Layout als automatisches kanshi-Profil speichern")
    p_sv.add_argument("--name", required=True, help="Profilname (z. B. buero-dock, mobil, beamer)")

    sub.add_parser("init-presets", help="Standard-Dock- & Beamer-Vorlagen in ~/.config/kanshi/config anlegen")

    p_pr = sub.add_parser("presentation", help="1-Klick-Präsentationsmodus (Standby/Bildschirmschoner pausieren)")
    p_pr.add_argument("--state", choices=["on", "off"], default="on", help="on oder off")
    p_pr.add_argument("--mirror", action="store_true", help="Externes Display / Beamer auf 0,0 spiegeln")

    sub.add_parser("reload", help="kanshi-Daemon neu laden oder starten")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.config, args.json)
    if args.command == "list-outputs":
        return cmd_list_outputs(args.json)
    if args.command == "save-profile":
        return cmd_save_profile(args.name, args.config, args.dry_run)
    if args.command == "init-presets":
        return cmd_init_presets(args.config, args.dry_run)
    if args.command == "presentation":
        return cmd_presentation(args.state, args.mirror, args.dry_run)
    if args.command == "reload":
        return cmd_reload(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

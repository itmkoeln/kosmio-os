#!/usr/bin/env python3
"""
Kosmio OS Controller-, DualSense- & Grafiktablett-Hub (kosmio-gamepad-tablet)

Vereint:
  - Gamepad-Remapping (AntiMicroX) für Nicht-Steam-Spiele & Desktop-Steuerung
  - Sony DualSense / DualShock 4 Akku-Status & RGB-Lightbar-Steuerung (Kernel hid-playstation sysfs + optional dualsensectl)
  - udev-Regeln (68-kosmio-controllers-tablets.rules) für Xbox, PlayStation, Switch, 8BitDo, Lenkräder & Tabletts
  - Grafiktablett-Erkennung (libwacom) & Wayland-Monitor-Zuordnung (Wacom, XP-Pen, Huion, Gaomon)
  - Eingabe-Diagnose via evtest
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


UDEV_RULES_PATH = Path("/etc/udev/rules.d/68-kosmio-controllers-tablets.rules")
TABLET_CONFIG_PATH = Path.home() / ".config" / "kosmio" / "tablet-mapping.json"
POWER_SUPPLY_DIR = Path("/sys/class/power_supply")
LEDS_DIR = Path("/sys/class/leds")


def parse_rgb_color(color_spec: str) -> tuple[int, int, int]:
    """Parst '#RRGGBB' oder 'R,G,B' in ein validiertes RGB-Tupel (0..255)."""
    text = color_spec.strip()
    if text.startswith("#"):
        hex_part = text[1:]
        if not re.fullmatch(r"[0-9a-fA-F]{6}", hex_part):
            raise ValueError(f"Ungültige Hex-Farbe '{color_spec}' (erwartet #RRGGBB).")
        return (int(hex_part[0:2], 16), int(hex_part[2:4], 16), int(hex_part[4:6], 16))
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"Ungültige RGB-Farbe '{color_spec}' (erwartet #RRGGBB oder R,G,B).")
    vals = tuple(int(p) for p in parts)
    if any(v < 0 or v > 255 for v in vals):
        raise ValueError(f"RGB-Werte müssen zwischen 0 und 255 liegen: '{color_spec}'.")
    return vals  # type: ignore[return-value]


def detect_controllers() -> list[dict[str, Any]]:
    """Erkennt angeschlossene Gamepads unter /dev/input/js* und Controller-Akkus in sysfs."""
    devices: list[dict[str, Any]] = []
    input_dir = Path("/dev/input")
    if input_dir.exists():
        for js in sorted(input_dir.glob("js*")):
            name_file = Path(f"/sys/class/input/{js.name}/device/name")
            name = name_file.read_text(encoding="utf-8", errors="ignore").strip() if name_file.exists() else js.name
            devices.append({"device": str(js), "name": name})
    return devices


def detect_controller_batteries() -> list[dict[str, Any]]:
    """Liest Akkustand von DualSense, DualShock 4, Switch Pro & HID-Gamepads aus /sys/class/power_supply."""
    batteries: list[dict[str, Any]] = []
    if not POWER_SUPPLY_DIR.exists():
        return batteries
    for entry in sorted(POWER_SUPPLY_DIR.iterdir()):
        low = entry.name.lower()
        if any(k in low for k in ("ps-controller", "sony_controller", "nintendo_switch", "hid-", "xbox")):
            cap_f = entry / "capacity"
            stat_f = entry / "status"
            capacity = cap_f.read_text(encoding="utf-8", errors="ignore").strip() if cap_f.exists() else "unbekannt"
            status = stat_f.read_text(encoding="utf-8", errors="ignore").strip() if stat_f.exists() else "unbekannt"
            batteries.append({"id": entry.name, "capacity_percent": capacity, "status": status})
    return batteries


def detect_playstation_led_nodes() -> list[Path]:
    """Findet Linux-Kernel hid-playstation RGB-LED-Pfade."""
    if not LEDS_DIR.exists():
        return []
    nodes: list[Path] = []
    for entry in sorted(LEDS_DIR.iterdir()):
        low = entry.name.lower()
        if ("playstation" in low or "dualshock" in low) and ("rgb" in low or "indicator" in low):
            nodes.append(entry)
    return nodes


def detect_tablets() -> list[str]:
    """Listet erkannte Wacom-/Stifttabletts via libwacom-list-local-devices."""
    tool = shutil.which("libwacom-list-local-devices")
    if not tool:
        return []
    res = subprocess.run([tool], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    found: list[str] = []
    for line in res.stdout.splitlines():
        if line.strip().startswith("Name="):
            found.append(line.split("=", 1)[1].strip())
    return found


def cmd_status(as_json: bool) -> int:
    controllers = detect_controllers()
    batteries = detect_controller_batteries()
    tablets = detect_tablets()
    mapping_exists = TABLET_CONFIG_PATH.exists()
    payload: dict[str, Any] = {
        "tool": "Kosmio Controller-, DualSense- & Grafiktablett-Hub",
        "antimicrox_installed": bool(shutil.which("antimicrox")),
        "libwacom_installed": bool(shutil.which("libwacom-list-local-devices")),
        "evtest_installed": bool(shutil.which("evtest")),
        "dualsensectl_installed": bool(shutil.which("dualsensectl")),
        "udev_rules_present": UDEV_RULES_PATH.exists(),
        "controllers": controllers,
        "controller_batteries": batteries,
        "tablets": tablets,
        "tablet_mapping_configured": mapping_exists,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Controller-, DualSense- & Grafiktablett-Hub ===")
    print(f"AntiMicroX (Gamepad-Remapping): {'OK' if payload['antimicrox_installed'] else 'Im ISO enthalten'}")
    print(f"libwacom (Grafiktabletts)     : {'OK' if payload['libwacom_installed'] else 'Im ISO enthalten'}")
    print(f"evtest (Eingabe-Diagnose)     : {'OK' if payload['evtest_installed'] else 'Im ISO enthalten'}")
    print(f"udev-Regeln (68-kosmio)       : {'Aktiv' if payload['udev_rules_present'] else 'Beim ISO-Build installiert'}")
    print(f"Angeschlossene Gamepads       : {len(controllers)}")
    print(f"Controller-Akkus erkannt      : {len(batteries)}")
    print(f"Erkannte Grafiktabletts       : {len(tablets)}")
    print(f"Tablett-Monitor-Mapping       : {'Konfiguriert' if mapping_exists else 'Standard (Vollbild)'}")
    return 0


def cmd_antimicrox(profile: str | None, dry_run: bool) -> int:
    cmd = ["antimicrox"]
    if profile:
        cmd.extend(["--profile", profile])
    print(f"[Gamepad] Starte AntiMicroX: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("antimicrox"):
        print("[FEHLER] antimicrox ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_dualsense_led(color: str, dry_run: bool) -> int:
    try:
        r, g, b = parse_rgb_color(color)
    except ValueError as exc:
        print(f"[FEHLER] {exc}", file=sys.stderr)
        return 2

    if shutil.which("dualsensectl"):
        cmd = ["dualsensectl", "lightbar", str(r), str(g), str(b)]
        print(f"[DualSense] Setze RGB-Lightbar via dualsensectl: {' '.join(cmd)}")
        if dry_run:
            return 0
        return subprocess.run(cmd, check=False).returncode

    nodes = detect_playstation_led_nodes()
    print(f"[DualSense] Setze RGB-Lightbar auf R={r}, G={g}, B={b} (sysfs hid-playstation, Knoten: {len(nodes)})")
    if dry_run:
        return 0
    if not nodes:
        print("[Hinweis] Kein DualSense/DualShock-4 RGB-LED-Knoten unter /sys/class/leds gefunden (Controller anschließen).")
        return 0
    updated = 0
    for node in nodes:
        mi = node / "multi_intensity"
        if mi.exists():
            try:
                mi.write_text(f"{r} {g} {b}\n", encoding="utf-8")
                updated += 1
            except OSError as exc:
                print(f"[Warnung] Konnte {mi} nicht schreiben: {exc}", file=sys.stderr)
    print(f"[DualSense] {updated} Lightbar-LED(s) aktualisiert.")
    return 0


def cmd_dualsense_battery(as_json: bool) -> int:
    batteries = detect_controller_batteries()
    if as_json:
        print(json.dumps({"batteries": batteries}, indent=2, ensure_ascii=False))
        return 0
    if not batteries:
        print("[Controller] Keine drahtlosen Controller-Akkus unter /sys/class/power_supply erkannt.")
        return 0
    for item in batteries:
        print(f"- {item['id']}: {item['capacity_percent']}% ({item['status']})")
    return 0


def cmd_tablets(as_json: bool) -> int:
    tablets = detect_tablets()
    mapping: dict[str, Any] = {}
    if TABLET_CONFIG_PATH.exists():
        try:
            mapping = json.loads(TABLET_CONFIG_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            mapping = {}
    payload = {"tablets": tablets, "mapping": mapping}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Erkannte Grafiktabletts (libwacom) ===")
    if not tablets:
        print("Keine Wacom-/Stifttabletts aktuell angeschlossen.")
    else:
        for t in tablets:
            print(f"- {t}")
    if mapping:
        print(f"Aktives Monitor-Mapping: Ausgang={mapping.get('output')}, Bereich={mapping.get('area')}, Seitenverhältnis={mapping.get('keep_aspect')}")
    return 0


def cmd_map_tablet(output: str, area: str, keep_aspect: bool, config_path: Path, dry_run: bool) -> int:
    cfg = {
        "output": output,
        "area": area,
        "keep_aspect": keep_aspect,
        "left_handed": False,
        "wayland_compositor": "cosmic-comp",
    }
    print(f"[Grafiktablett] Speichere Monitor-Mapping (Ausgang={output}, Bereich={area}) -> {config_path}")
    if dry_run:
        return 0
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def cmd_test_input(device: str | None, dry_run: bool) -> int:
    cmd = ["evtest"] + ([device] if device else [])
    print(f"[Eingabe-Diagnose] Starte evtest: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("evtest"):
        print("[FEHLER] evtest ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-gamepad-tablet",
        description="Kosmio OS Controller-, DualSense- & Grafiktablett-Hub (AntiMicroX, DualSense LED/Akku, libwacom)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen, nichts ändern")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status aller Gamepad-, DualSense- & Tablett-Werkzeuge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_am = sub.add_parser("antimicrox", help="AntiMicroX Gamepad-Remapping öffnen")
    p_am.add_argument("--profile", default=None, help="Optionaler Pfad zu einer AntiMicroX-Profildatei")

    p_led = sub.add_parser("dualsense-led", help="DualSense / DualShock-4 RGB-Lightbar setzen (#RRGGBB oder R,G,B)")
    p_led.add_argument("--color", default="#448AFF", help="Zielfarbe (#RRGGBB oder R,G,B, Standard: #448AFF)")

    p_bat = sub.add_parser("dualsense-battery", help="Akkustand verbundener Controller anzeigen")
    p_bat.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_tab = sub.add_parser("tablets", help="Angeschlossene Grafiktabletts (Wacom, XP-Pen, Huion) anzeigen")
    p_tab.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_map = sub.add_parser("map-tablet", help="Grafiktablett einem Monitor / Bereich zuordnen")
    p_map.add_argument("--output", default="primary", help="Ziel-Monitor (z. B. primary, DP-1, HDMI-A-1)")
    p_map.add_argument("--area", choices=["full", "left", "right", "center"], default="full", help="Aktiver Bereich")
    p_map.add_argument("--no-aspect", action="store_true", help="Seitenverhältnis nicht erzwingen")
    p_map.add_argument("--config", type=Path, default=TABLET_CONFIG_PATH, help="Konfigurationspfad")

    p_ev = sub.add_parser("test-input", help="Eingabegerät (Gamepad/Stift/Lenkrad) mit evtest prüfen")
    p_ev.add_argument("--device", default=None, help="Optionales Eingabegerät (z. B. /dev/input/event0)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "antimicrox":
        return cmd_antimicrox(args.profile, args.dry_run)
    if args.command == "dualsense-led":
        return cmd_dualsense_led(args.color, args.dry_run)
    if args.command == "dualsense-battery":
        return cmd_dualsense_battery(args.json)
    if args.command == "tablets":
        return cmd_tablets(args.json)
    if args.command == "map-tablet":
        return cmd_map_tablet(args.output, args.area, not args.no_aspect, args.config, args.dry_run)
    if args.command == "test-input":
        return cmd_test_input(args.device, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

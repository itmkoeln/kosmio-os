#!/usr/bin/env python3
"""
Kosmio OS COSMIC-Hotkeys Manager (kosmio-hotkeys)

Verwaltet vorkonfigurierte globale Tastenkürzel im COSMIC Desktop (RON-Format unter
~/.config/cosmic/com.system76.CosmicSettings.Shortcuts/v1/custom):
  - Super + Shift + O : Screenshot-OCR (Text aus Bildschirmbereich kopieren)
  - Super + V         : Clipboard-History (cliphist)
  - Super + Shift + K : Kosmio Control Center öffnen
  - Super + Shift + S : Vivaldi in spurloser Firejail-Sandbox starten
  - Super + Shift + A : Virtual Audio Cable Studio öffnen
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HOTKEYS: list[dict[str, Any]] = [
    {
        "combo": "Super + F1",
        "modifiers": ["Super"],
        "key": "F1",
        "label": "1-Tasten-Spickzettel für Umsteiger (Windows/macOS → Kosmio)",
        "command": "/usr/local/bin/kosmio-cheatsheet --gui",
    },
    {
        "combo": "Super + Shift + O",
        "modifiers": ["Super", "Shift"],
        "key": "O",
        "label": "Screenshot-OCR (Text kopieren)",
        "command": "/usr/local/bin/kosmio-ocr-pdf screenshot-ocr --lang deu+eng",
    },
    {
        "combo": "Super + V",
        "modifiers": ["Super"],
        "key": "v",
        "label": "Clipboard-History Picker (GTK4 Popup)",
        "command": "/usr/local/bin/kosmio-clipboard picker",
    },
    {
        "combo": "Super + Shift + K",
        "modifiers": ["Super", "Shift"],
        "key": "K",
        "label": "Kosmio Control Center",
        "command": "/usr/local/bin/kosmio-control",
    },
    {
        "combo": "Super + Shift + S",
        "modifiers": ["Super", "Shift"],
        "key": "S",
        "label": "Firejail Sandbox-Browser (Spurlos)",
        "command": "/usr/local/bin/kosmio-sandbox run --app vivaldi-stable --private",
    },
    {
        "combo": "Super + Shift + A",
        "modifiers": ["Super", "Shift"],
        "key": "A",
        "label": "Virtual Audio Cable Studio",
        "command": "/usr/local/bin/kosmio-audio-cable --gui",
    },
]


def cosmic_shortcuts_path() -> Path:
    return Path.home() / ".config" / "cosmic" / "com.system76.CosmicSettings.Shortcuts" / "v1" / "custom"


def render_cosmic_shortcuts_ron() -> str:
    entries: list[str] = []
    for hk in HOTKEYS:
        mods = ", ".join(hk["modifiers"])
        cmd = hk["command"].replace('"', '\\"')
        entries.append(
            f'    (\n'
            f'        modifiers: [{mods}],\n'
            f'        key: "{hk["key"]}",\n'
            f'    ): Spawn("{cmd}"),'
        )
    return "{\n" + "\n".join(entries) + "\n}\n"


def cmd_status(as_json: bool) -> int:
    p = cosmic_shortcuts_path()
    installed = p.exists() and "kosmio-ocr-pdf" in p.read_text(encoding="utf-8", errors="replace")
    payload = {
        "tool": "Kosmio COSMIC-Hotkeys Manager",
        "config_path": str(p),
        "installed": installed,
        "hotkeys": HOTKEYS,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Vorkonfigurierte COSMIC-Hotkeys ===")
    print(f"Status : {'Aktiv (' + str(p) + ')' if installed else 'Bereit (kosmio-hotkeys apply)'}")
    for hk in HOTKEYS:
        print(f"  - {hk['combo']:<20} -> {hk['label']} ({hk['command']})")
    return 0


def cmd_apply(dry_run: bool) -> int:
    p = cosmic_shortcuts_path()
    ron = render_cosmic_shortcuts_ron()
    print(f"[Hotkeys] Schreibe {len(HOTKEYS)} vorkonfigurierte COSMIC-Hotkeys -> {p}")
    if dry_run:
        print(ron)
        return 0
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(ron, encoding="utf-8")
    print("[Hotkeys] COSMIC-Shortcuts gespeichert (sofort aktiv in COSMIC Desktop).")
    return 0


def cmd_reset(dry_run: bool) -> int:
    p = cosmic_shortcuts_path()
    print(f"[Hotkeys] Setze benutzerdefinierte COSMIC-Hotkeys zurück ({p})...")
    if not dry_run:
        p.unlink(missing_ok=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-hotkeys",
        description="Kosmio OS Vorkonfigurierte COSMIC-Desktop-Hotkeys (OCR, Clipboard, KCC, Sandbox)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Konfiguration nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Aktive Kosmio COSMIC-Hotkeys anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("list", help="Alle vorkonfigurierten Tastenkürzel auflisten")
    sub.add_parser("apply", help="Kosmio COSMIC-Hotkeys einrichten & aktivieren")
    sub.add_parser("reset", help="Benutzerdefinierte Kosmio-Hotkeys zurücksetzen")

    args = parser.parse_args(argv)
    if args.command in ("status", "list"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "apply":
        return cmd_apply(args.dry_run)
    if args.command == "reset":
        return cmd_reset(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

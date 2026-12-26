#!/usr/bin/env python3
"""
Kosmio OS Font- & Schriftglättungs-Studio (kosmio-fonts)

Bietet macOS-Schriftsammlung- & Windows-ClearType-Komfort unter COSMIC Wayland:
  - Grafischer Schriftarten-Manager (`font-manager`) für .ttf/.otf/.woff2
  - 1-Klick Fontconfig-Glättungsprofile (`macos-smooth`, `windows-cleartype`, `hidpi-standard`)
  - 1-Klick Installation lokaler Schriftdateien nach `~/.local/share/fonts/kosmio-user/` + `fc-cache`
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

RENDERING_PROFILES: dict[str, dict[str, str]] = {
    "macos-smooth": {
        "label": "macOS-glatt (weiches Graustufen-Antialiasing, minimales Hinting)",
        "antialias": "true",
        "hinting": "true",
        "hintstyle": "hintslight",
        "rgba": "none",
        "lcdfilter": "lcdlight",
    },
    "windows-cleartype": {
        "label": "Windows-ClearType-scharf (RGB-Subpixel + volles Hinting)",
        "antialias": "true",
        "hinting": "true",
        "hintstyle": "hintfull",
        "rgba": "rgb",
        "lcdfilter": "lcddefault",
    },
    "hidpi-standard": {
        "label": "HiDPI-Standard (optimal für 4K/QHD & OLED-Displays)",
        "antialias": "true",
        "hinting": "false",
        "hintstyle": "hintnone",
        "rgba": "none",
        "lcdfilter": "lcddefault",
    },
}


def render_fontconfig_xml(profile_name: str) -> str:
    cfg = RENDERING_PROFILES[profile_name]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
        "<fontconfig>\n"
        f"  <!-- Kosmio OS Font Rendering Profile: {profile_name} -->\n"
        '  <match target="font">\n'
        f'    <edit name="antialias" mode="assign"><bool>{cfg["antialias"]}</bool></edit>\n'
        f'    <edit name="hinting" mode="assign"><bool>{cfg["hinting"]}</bool></edit>\n'
        f'    <edit name="hintstyle" mode="assign"><const>{cfg["hintstyle"]}</const></edit>\n'
        f'    <edit name="rgba" mode="assign"><const>{cfg["rgba"]}</const></edit>\n'
        f'    <edit name="lcdfilter" mode="assign"><const>{cfg["lcdfilter"]}</const></edit>\n'
        "  </match>\n"
        "</fontconfig>\n"
    )


def _active_profile(conf_dir: Path) -> str:
    p = conf_dir / "60-kosmio-rendering.conf"
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for key in RENDERING_PROFILES:
            if f"Profile: {key}" in txt:
                return key
    return "system-default"


def _count_font_families() -> int:
    if not shutil.which("fc-list"):
        return 0
    proc = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return 0
    return len({ln.strip() for ln in proc.stdout.splitlines() if ln.strip()})


def cmd_status(conf_dir: Path, as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Font- & Schriftglättungs-Studio",
        "font_manager_installed": bool(shutil.which("font-manager")),
        "fc_cache_installed": bool(shutil.which("fc-cache")),
        "font_families_count": _count_font_families(),
        "active_rendering_profile": _active_profile(conf_dir),
        "available_profiles": list(RENDERING_PROFILES.keys()),
        "config_file": str(conf_dir / "60-kosmio-rendering.conf"),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Font- & Schriftglättungs-Studio ===")
    print(f"Font Manager (GTK GUI) : {'OK' if payload['font_manager_installed'] else 'Im ISO enthalten'}")
    print(f"Installierte Familien  : {payload['font_families_count']}")
    print(f"Aktives Glättungsprofil: {payload['active_rendering_profile']}")
    print(f"Fontconfig-Datei       : {payload['config_file']}")
    return 0


def cmd_gui(dry_run: bool) -> int:
    print("[Fonts] Starte Font Manager (Schriftarten-Verwaltung)...")
    if dry_run:
        return 0
    exe = shutil.which("font-manager")
    if not exe:
        print("[FEHLER] font-manager ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_apply_rendering(profile: str, conf_dir: Path, dry_run: bool) -> int:
    xml_body = render_fontconfig_xml(profile)
    out_file = conf_dir / "60-kosmio-rendering.conf"
    print(f"[Fonts] Aktiviere Schriftglättungs-Profil '{profile}' ({RENDERING_PROFILES[profile]['label']}) -> {out_file}")
    if dry_run:
        return 0
    conf_dir.mkdir(parents=True, exist_ok=True)
    out_file.write_text(xml_body, encoding="utf-8", newline="\n")
    if shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f"], capture_output=True, check=False)
    print(f"[Fonts] Profil '{profile}' gespeichert & Font-Cache aktualisiert.")
    return 0


def cmd_install_font(font_file: Path, dest_dir: Path, dry_run: bool) -> int:
    if not font_file.exists():
        print(f"[FEHLER] Schriftdatei nicht gefunden: {font_file}", file=sys.stderr)
        return 2
    dst = dest_dir / font_file.name
    print(f"[Fonts] Installiere Schriftart '{font_file.name}' -> {dst}")
    if dry_run:
        return 0
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(font_file, dst)
    if shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f", str(dest_dir)], capture_output=True, check=False)
    print(f"[Fonts] '{font_file.name}' installiert & sofort verfügbar.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-fonts",
        description="Kosmio OS Font- & Schriftglättungs-Studio (font-manager & Fontconfig-Profile)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--conf-dir", type=Path, default=Path.home() / ".config" / "fontconfig" / "conf.d")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Font-Manager- & Schriftglättungs-Status anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("gui", help="Grafischen Font Manager öffnen")

    p_ap = sub.add_parser("apply-rendering", help="Fontconfig-Schriftglättungsprofil anwenden")
    p_ap.add_argument("--profile", choices=list(RENDERING_PROFILES.keys()), default="macos-smooth")

    p_in = sub.add_parser("install-font", help="Lokale .ttf/.otf/.woff2 Schriftdatei installieren")
    p_in.add_argument("--file", type=Path, required=True)
    p_in.add_argument("--dest-dir", type=Path, default=Path.home() / ".local" / "share" / "fonts" / "kosmio-user")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.conf_dir, args.json)
    if args.command == "gui":
        return cmd_gui(args.dry_run)
    if args.command == "apply-rendering":
        return cmd_apply_rendering(args.profile, args.conf_dir, args.dry_run)
    if args.command == "install-font":
        return cmd_install_font(args.file.expanduser(), args.dest_dir.expanduser(), args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

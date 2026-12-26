#!/usr/bin/env python3
"""
Kosmio OS Display-Pro Manager (kosmio-display-pro)

Steuert:
  - ICC-Farbkalibrierung & Monitorprofile (colord / colormgr)
  - Wayland HDR-Toggle (ENABLE_HDR_WSI=1 + DXVK_HDR=1 + COSMIC HDR)
  - Wayland Nachtlicht / Blaulichtfilter (wlsunset mit frei wählbarer Farbtemperatur)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def hdr_env_file() -> Path:
    return Path.home() / ".config" / "environment.d" / "72-kosmio-hdr.conf"


def display_pro_state_file() -> Path:
    return Path.home() / ".config" / "kosmio" / "display-pro.json"


def _save_display_state(updates: dict[str, Any]) -> None:
    p = display_pro_state_file()
    data: dict[str, Any] = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data.update(updates)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_status(as_json: bool) -> int:
    icc_profiles: list[str] = []
    if shutil.which("colormgr"):
        p = subprocess.run(["colormgr", "get-profiles"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            icc_profiles = [ln.split(":", 1)[1].strip() for ln in p.stdout.splitlines() if ln.strip().startswith("Title:")]
    hdr_on = hdr_env_file().exists() and "ENABLE_HDR_WSI=1" in hdr_env_file().read_text(encoding="utf-8", errors="replace")

    payload: dict[str, Any] = {
        "tool": "Kosmio Display-Pro (ICC / HDR / Nachtlicht)",
        "colord_installed": bool(shutil.which("colormgr")),
        "wlsunset_installed": bool(shutil.which("wlsunset")),
        "hdr_enabled": hdr_on,
        "icc_profile_count": len(icc_profiles),
        "icc_profiles": icc_profiles[:10],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Display-Pro (ICC-Kalibrierung, HDR & Nachtlicht) ===")
    print(f"Farbmanagement (colord) : {'OK (' + str(len(icc_profiles)) + ' Profile)' if payload['colord_installed'] else 'Im ISO enthalten'}")
    print(f"Wayland HDR (WSI/DXVK)  : {'Aktiv' if hdr_on else 'Aus'}")
    print(f"Nachtlicht (wlsunset)   : {'Installiert' if payload['wlsunset_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_nightlight(state: str, temp: int, dry_run: bool, lat: float = 52.52, lon: float = 13.40) -> int:
    t = max(2200, min(6500, temp))
    if state == "off":
        print("[Display-Pro] Deaktiviere Nachtlicht (wlsunset)...")
        if not dry_run:
            _save_display_state({"nightlight_enabled": False, "nightlight_temp": t})
            if shutil.which("pkill"):
                subprocess.run(["pkill", "-x", "wlsunset"], check=False)
        return 0
    cmd = ["wlsunset", "-l", f"{lat:.2f}", "-L", f"{lon:.2f}", "-T", "6500", "-t", str(t)]
    print(f"[Display-Pro] Aktiviere Wayland-Nachtlicht ({t} K, {lat:.2f}°N/{lon:.2f}°E): {' '.join(cmd)}")
    if dry_run:
        return 0
    _save_display_state({"nightlight_enabled": True, "nightlight_temp": t, "lat": lat, "lon": lon})
    if not shutil.which("wlsunset"):
        print("[FEHLER] wlsunset ist nicht installiert.", file=sys.stderr)
        return 1
    if shutil.which("pkill"):
        subprocess.run(["pkill", "-x", "wlsunset"], check=False)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_hdr(state: str, dry_run: bool, output_name: str | None = None) -> int:
    ef = hdr_env_file()
    print(f"[Display-Pro] Setze Wayland HDR-Modus -> {state.upper()} ({ef})")
    if dry_run:
        print(f"  [DRY-RUN] cosmic-randr + {ef}")
        return 0
    ef.parent.mkdir(parents=True, exist_ok=True)
    if state == "on":
        ef.write_text("# Kosmio OS Wayland HDR\nENABLE_HDR_WSI=1\nDXVK_HDR=1\n", encoding="utf-8", newline="\n")
    else:
        ef.write_text("# Kosmio OS Wayland HDR (deaktiviert)\nENABLE_HDR_WSI=0\nDXVK_HDR=0\n", encoding="utf-8", newline="\n")
    _save_display_state({"hdr_enabled": state == "on", "hdr_output": output_name})
    # Sofortige Live-Umschaltung unter COSMIC Wayland (falls cosmic-randr verfügbar)
    if shutil.which("cosmic-randr"):
        targets = [output_name] if output_name else []
        if not targets:
            ls = subprocess.run(["cosmic-randr", "list"], capture_output=True, text=True, check=False)
            for ln in ls.stdout.splitlines():
                if ln and not ln.startswith((" ", "\t")):
                    targets.append(ln.strip().split()[0])
        for out_id in targets:
            subprocess.run(["cosmic-randr", "mode", out_id, "--hdr", state], check=False)
    return 0


def cmd_icc(profile_path: str, dry_run: bool) -> int:
    cmd = ["colormgr", "import-profile", profile_path]
    print(f"[Display-Pro/ICC] Importiere ICC-Farbprofil: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("colormgr"):
        print("[FEHLER] colormgr (colord) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-display-pro",
        description="Kosmio OS Display-Pro (ICC-Farbkalibrierung, Wayland HDR & Nachtlicht)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="ICC-Profile, HDR & Nachtlicht-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_nl = sub.add_parser("nightlight", help="Wayland-Nachtlicht (wlsunset) umschalten")
    p_nl.add_argument("--state", choices=["on", "off"], default="on")
    p_nl.add_argument("--temp", type=int, default=3500, help="Nachttemperatur in Kelvin (2200..6500)")
    p_nl.add_argument("--lat", type=float, default=52.52, help="Breitengrad für Sonnenstand")
    p_nl.add_argument("--lon", type=float, default=13.40, help="Längengrad für Sonnenstand")

    p_hd = sub.add_parser("hdr", help="Wayland HDR (COSMIC Live + WSI/DXVK) umschalten")
    p_hd.add_argument("--state", choices=["on", "off"], default="on")
    p_hd.add_argument("--output", default=None, help="Optionaler Monitor-Ausgang (z. B. DP-1)")

    p_ic = sub.add_parser("icc", help="ICC-Monitorprofil über colord importieren")
    p_ic.add_argument("--profile", required=True, help="Pfad zur .icc/.icm-Datei")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "nightlight":
        return cmd_nightlight(args.state, args.temp, args.dry_run, args.lat, args.lon)
    if args.command == "hdr":
        return cmd_hdr(args.state, args.dry_run, args.output)
    if args.command == "icc":
        return cmd_icc(args.profile, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

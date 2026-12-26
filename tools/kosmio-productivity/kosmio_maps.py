#!/usr/bin/env python3
"""
Kosmio OS Karten-, GPS-Track- & Reise-Werkstatt (kosmio-maps)

Offizielle Arch-Extra-Tools für OpenStreetMap, Wandern, Fahrrad, Garmin & Komoot:
  - GNOME Maps (`gnome-maps`): OpenStreetMap-Desktop-Karten mit Routen- & ÖPNV-Suche
  - GPXSee (`gpxsee`): GPX/FIT/TCX/KML-Viewer mit Höhen-, Geschwindigkeits- & Herzfrequenz-Profilen
  - GPSBabel (`gpsbabel`): Konvertierung zwischen GPX, KML, FIT & TCX + Track-Statistik (Python GPX-Parser)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

FORMAT_MAP: dict[str, str] = {
    ".gpx": "gpx",
    ".kml": "kml",
    ".tcx": "gtrnctr",
    ".fit": "garmin_fit",
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def inspect_gpx(gpx_path: Path) -> dict[str, Any]:
    tree = ET.parse(gpx_path)
    root = tree.getroot()
    pts: list[tuple[float, float, float | None]] = []
    for elem in root.iter():
        if elem.tag.endswith("trkpt"):
            lat = float(elem.attrib["lat"])
            lon = float(elem.attrib["lon"])
            ele: float | None = None
            for child in elem:
                if child.tag.endswith("ele") and child.text:
                    ele = float(child.text.strip())
            pts.append((lat, lon, ele))

    dist_km = 0.0
    elev_gain = 0.0
    for i in range(1, len(pts)):
        dist_km += _haversine_km(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1])
        e0, e1 = pts[i - 1][2], pts[i][2]
        if e0 is not None and e1 is not None and e1 > e0:
            elev_gain += e1 - e0

    return {
        "file": str(gpx_path),
        "trackpoints": len(pts),
        "distance_km": round(dist_km, 3),
        "elevation_gain_m": round(elev_gain, 1),
    }


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Karten-, GPS-Track- & Reise-Werkstatt",
        "gnome_maps_installed": bool(shutil.which("gnome-maps")),
        "gpxsee_installed": bool(shutil.which("gpxsee")),
        "gpsbabel_installed": bool(shutil.which("gpsbabel")),
        "supported_formats": sorted(FORMAT_MAP.keys()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Karten-, GPS-Track- & Reise-Werkstatt ===")
    print(f"GNOME Maps (OSM)   : {'OK' if payload['gnome_maps_installed'] else 'Im ISO enthalten'}")
    print(f"GPXSee (GPS-Tracks): {'OK' if payload['gpxsee_installed'] else 'Im ISO enthalten'}")
    print(f"GPSBabel (Convert) : {'OK' if payload['gpsbabel_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_launch(app: str, track_file: Path | None, dry_run: bool) -> int:
    binary = "gnome-maps" if app == "maps" else "gpxsee"
    args = [binary] + ([str(track_file)] if track_file else [])
    print(f"[Maps] Starte {' '.join(args)}...")
    if dry_run:
        return 0
    exe = shutil.which(binary)
    if not exe:
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe] + ([str(track_file)] if track_file else []),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_convert(src: Path, dst: Path, dry_run: bool) -> int:
    in_fmt = FORMAT_MAP.get(src.suffix.lower(), "gpx")
    out_fmt = FORMAT_MAP.get(dst.suffix.lower(), "gpx")
    cmd = ["gpsbabel", "-i", in_fmt, "-f", str(src), "-o", out_fmt, "-F", str(dst)]
    print(f"[Maps/GPSBabel] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("gpsbabel"):
        print("[FEHLER] gpsbabel ist nicht installiert.", file=sys.stderr)
        return 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioMapsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Maps")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Karten & GPS-Track-Studio")
            win.set_default_size(760, 460)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Karten & GPS-Werkstatt",
                    subtitle="GNOME Maps (OpenStreetMap) • GPXSee (GPX/FIT/TCX/KML) • GPSBabel",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Karten- & GPS-Werkzeuge")
            for key, title, sub in (
                ("maps", "GNOME Maps öffnen", "OpenStreetMap-Karten, Adresssuche & Routenplanung"),
                ("gpxsee", "GPXSee Track-Analyzer öffnen", "Höhenprofil, Geschwindigkeit & Karte für GPX, FIT, TCX & KML"),
            ):
                row = Adw.ActionRow(title=title, subtitle=sub)
                btn = Gtk.Button(label="Starten", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=key: cmd_launch(k, None, False))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioMapsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-maps",
        description="Kosmio OS Karten-, GPS-Track- & Reise-Werkstatt (GNOME Maps, GPXSee, GPSBabel)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Karten- & GPS-Hub öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von GNOME Maps, GPXSee & GPSBabel")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="GNOME Maps oder GPXSee starten")
    p_ln.add_argument("--app", choices=["maps", "gpxsee"], required=True)
    p_ln.add_argument("--file", type=Path, default=None)

    p_cv = sub.add_parser("convert", help="GPS-Tracks zwischen GPX, KML, FIT & TCX konvertieren")
    p_cv.add_argument("--input", type=Path, required=True)
    p_cv.add_argument("--output", type=Path, required=True)

    p_in = sub.add_parser("inspect-gpx", help="Strecke (km), Höhenmeter & Trackpunkte einer GPX-Datei auswerten")
    p_in.add_argument("--file", type=Path, required=True)
    p_in.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Maps] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.app, args.file.expanduser() if args.file else None, args.dry_run)
    if args.command == "convert":
        return cmd_convert(args.input.expanduser(), args.output.expanduser(), args.dry_run)
    if args.command == "inspect-gpx":
        info = inspect_gpx(args.file.expanduser())
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
        else:
            print(f"Track: {info['file']} | Punkte: {info['trackpoints']} | Distanz: {info['distance_km']} km | Anstieg: +{info['elevation_gain_m']} m")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

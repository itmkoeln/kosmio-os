#!/usr/bin/env python3
"""
Kosmio OS Foto-Alben-Verwaltung & Diashow-Galerie (kosmio-photos)

Komfortable lokale Fotobibliothek (wie Apple Fotos) als Ergänzung zu Darktable & Loupe:
  - Shotwell (`shotwell`): Ereignis-Zeitleiste, Alben, Bewertungen, Basis-Korrektur & Vollbild-Diashow
  - Automatische Jahres-/Monats-Sortierung für Kamera-/Handy-Importe (~/Bilder/Kamera -> ~/Bilder/Alben/YYYY/MM)
  - 1-Klick-Verknüpfung mit dem Privacy-Metadaten-Cleaner vor dem Teilen
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".heic", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf"}


def default_pictures_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Bilder"


def count_photos(root: Path) -> int:
    if not root.exists():
        return 0
    return sum(1 for p in root.rglob("*") if p.is_file() and p.suffix.lower() in PHOTO_EXTS)


def resolve_photo_date(fp: Path) -> dt.datetime:
    """Liest echtes EXIF-Aufnahmedatum (DateTimeOriginal via exiftool) mit sicherem mtime-Fallback."""
    if shutil.which("exiftool"):
        res = subprocess.run(
            ["exiftool", "-s3", "-d", "%Y-%m-%d %H:%M:%S", "-DateTimeOriginal", str(fp)],
            capture_output=True, text=True, check=False, timeout=4,
        )
        raw = res.stdout.strip()
        if raw:
            try:
                return dt.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
    return dt.datetime.fromtimestamp(fp.stat().st_mtime)


def cmd_organize(source: Path, dest: Path, copy_only: bool, dry_run: bool) -> int:
    print(f"[Photos/Organize] Quelle: {source} -> Ziel: {dest} ({'Kopie' if copy_only else 'Verschieben'})")
    if not source.exists():
        print("[Photos/Organize] Quellordner existiert noch nicht — nichts zu sortieren.")
        return 0

    files = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() in PHOTO_EXTS)
    moved = 0
    for fp in files:
        taken = resolve_photo_date(fp)
        target_dir = dest / f"{taken.year:04d}" / f"{taken.month:02d}"
        target = target_dir / fp.name
        if dry_run:
            print(f"  [Dry-Run] {fp.name} -> {target}")
            moved += 1
            continue
        target_dir.mkdir(parents=True, exist_ok=True)
        if copy_only:
            shutil.copy2(fp, target)
        else:
            shutil.move(str(fp), str(target))
        moved += 1

    print(f"[Photos/Organize] {moved} Foto(s) nach Jahr/Monat einsortiert.")
    return 0


def cmd_launch_shotwell(library_dir: Path | None, dry_run: bool) -> int:
    cmd = ["shotwell"] + ([str(library_dir)] if library_dir else [])
    print(f"[Photos] Starte {' '.join(cmd)}...")
    if dry_run:
        return 0
    exe = shutil.which("shotwell")
    if not exe:
        print("[FEHLER] shotwell ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe] + ([str(library_dir)] if library_dir else []),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    pics = default_pictures_dir(home)
    cam = pics / "Kamera"
    payload: dict[str, Any] = {
        "tool": "Kosmio Foto-Alben-Verwaltung & Diashow-Galerie",
        "shotwell_installed": bool(shutil.which("shotwell")),
        "darktable_installed": bool(shutil.which("darktable")),
        "loupe_installed": bool(shutil.which("loupe")),
        "pictures_dir": str(pics),
        "camera_import_dir": str(cam),
        "total_photos": count_photos(pics),
        "camera_pending": count_photos(cam),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Foto-Alben & Diashow-Galerie ===")
    print(f"Shotwell (Alben/Diashow): {'OK' if payload['shotwell_installed'] else 'Im ISO enthalten'}")
    print(f"Bilder-Ordner           : {pics} ({payload['total_photos']} Fotos)")
    print(f"Kamera-Eingang          : {cam} ({payload['camera_pending']} wartend)")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioPhotosApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Photos")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Foto-Alben & Diashow-Galerie")
            win.set_default_size(760, 480)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Foto-Alben & Galerie",
                    subtitle="Shotwell (Zeitleiste & Diashow) • Auto-Jahr/Monat-Sortierung • Privacy-Clean",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Fotobibliothek & Aktionen")

            r1 = Adw.ActionRow(title="Shotwell Fotobibliothek öffnen", subtitle="Zeitleiste, Ereignisse, Alben, Bewertungen & Vollbild-Diashow")
            b1 = Gtk.Button(label="Öffnen", valign=Gtk.Align.CENTER)
            b1.add_css_class("suggested-action")
            b1.connect("clicked", lambda _b: cmd_launch_shotwell(None, False))
            r1.add_suffix(b1)
            grp.add(r1)

            r2 = Adw.ActionRow(title="Kamera-Import nach EXIF-Datum (Jahr/Monat) sortieren", subtitle="Sortiert ~/Bilder/Kamera per EXIF DateTimeOriginal nach ~/Bilder/Alben/YYYY/MM")
            b2 = Gtk.Button(label="Sortieren", valign=Gtk.Align.CENTER)
            b2.connect("clicked", self._on_org)
            r2.add_suffix(b2)
            grp.add(r2)

            r3 = Adw.ActionRow(title="Privacy-Metadaten-Cleaner (GPS/EXIF entfernen)", subtitle="Bereinigt Fotos vor dem Teilen über kosmio-photo-privacy (mat2)")
            b3 = Gtk.Button(label="Bereinigen", valign=Gtk.Align.CENTER)
            b3.connect("clicked", self._on_privacy_clean)
            r3.add_suffix(b3)
            grp.add(r3)
            box.append(grp)

            self.lbl = Gtk.Label(label=f"Bibliothek: {default_pictures_dir()} ({count_photos(default_pictures_dir())} Fotos)", xalign=0.0)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_org(self, _b: Any) -> None:
            pics = default_pictures_dir()
            rc = cmd_organize(pics / "Kamera", pics / "Alben", copy_only=False, dry_run=False)
            self.lbl.set_text("Kamera-Import erfolgreich per EXIF-Datum einsortiert." if rc == 0 else "Fehler beim Sortieren.")

        def _on_privacy_clean(self, _b: Any) -> None:
            exe = shutil.which("kosmio-photo-privacy")
            if exe:
                subprocess.Popen([exe, "clean", str(default_pictures_dir() / "Kamera")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self.lbl.set_text("Privacy-Cleaner für ~/Bilder/Kamera gestartet.")
            else:
                self.lbl.set_text("kosmio-photo-privacy ist im installierten ISO enthalten.")

    return int(KosmioPhotosApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-photos",
        description="Kosmio OS Foto-Alben-Verwaltung & Diashow-Galerie (Shotwell)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Foto-Alben-Hub öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Fotobibliothek & Shotwell-Status anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_sh = sub.add_parser("shotwell", help="Shotwell Foto-Alben & Diashow direkt starten")
    p_sh.add_argument("--dir", type=Path, default=None)

    p_or = sub.add_parser("organize", help="Fotos aus Eingangsordner sauber nach YYYY/MM einsortieren")
    p_or.add_argument("--source", type=Path, default=None)
    p_or.add_argument("--dest", type=Path, default=None)
    p_or.add_argument("--copy", action="store_true")
    p_or.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Photos] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "shotwell":
        return cmd_launch_shotwell(args.dir.expanduser() if args.dir else None, args.dry_run)
    if args.command == "organize":
        pics = default_pictures_dir(args.home)
        src = args.source.expanduser() if args.source else pics / "Kamera"
        dst = args.dest.expanduser() if args.dest else pics / "Alben"
        return cmd_organize(src, dst, args.copy, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

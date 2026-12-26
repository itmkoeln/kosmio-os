#!/usr/bin/env python3
"""
Kosmio OS PowerFiles Datei-Werkstatt (kosmio-powerfiles)

Windows-PowerToys-Stil direkt in Kosmio OS (CLI + GTK4/Libadwaita GUI):
  - Regex-/Präfix-/Datum-Massen-Umbenennung mit sicherem Kollisionsschutz & Vorschau
  - Blitzschneller Duplikat-Finder (`fdupes` + SHA256-Engine)
  - Batch-Bildkonverter & Resizer nach WebP / AVIF / JPEG / PNG (`imagemagick`)
  - 1-Klick PDF-Verkleinerer für E-Mail-Anhänge (`ghostscript`)
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp", ".tif", ".tiff"}


def _magick_bin() -> str | None:
    return shutil.which("magick") or shutil.which("convert")


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio PowerFiles Datei-Werkstatt",
        "fdupes_installed": bool(shutil.which("fdupes")),
        "imagemagick_installed": bool(_magick_bin()),
        "ghostscript_installed": bool(shutil.which("gs")),
        "batch_rename_engine": "built-in Python Regex + Kollisionsschutz",
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS PowerFiles Datei-Werkstatt ===")
    print(f"Massen-Umbenennung (Regex) : Aktiv (integriert)")
    print(f"Duplikat-Finder (fdupes)   : {'OK' if payload['fdupes_installed'] else 'SHA256-Fallback aktiv (fdupes im ISO)'}")
    print(f"Bildkonverter (ImageMagick): {'OK' if payload['imagemagick_installed'] else 'Im ISO enthalten'}")
    print(f"PDF-Komprimierer (GS)      : {'OK' if payload['ghostscript_installed'] else 'Im ISO enthalten'}")
    return 0


def batch_rename(directory: Path, pattern: str, replace: str, dry_run: bool = False) -> list[tuple[str, str]]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Verzeichnis nicht gefunden: {directory}")
    rx = re.compile(pattern)
    planned: list[tuple[Path, Path]] = []
    targets_seen: set[Path] = set()

    for item in sorted(directory.iterdir()):
        if not item.is_file():
            continue
        new_name = rx.sub(replace, item.name)
        if new_name == item.name or not new_name.strip():
            continue
        dst = directory / new_name
        if dst in targets_seen or (dst.exists() and dst != item):
            print(f"[PowerFiles] Übersprungen (Kollision): {item.name} -> {new_name}")
            continue
        targets_seen.add(dst)
        planned.append((item, dst))

    results: list[tuple[str, str]] = []
    for src, dst in planned:
        if dry_run:
            print(f"  [DRY-RUN] {src.name}  ->  {dst.name}")
        else:
            src.rename(dst)
            print(f"  [Umbenannt] {src.name}  ->  {dst.name}")
        results.append((src.name, dst.name))
    print(f"[PowerFiles] Massen-Umbenennung: {len(results)} Datei(en) {'geplant' if dry_run else 'umbenannt'}.")
    return results


def find_duplicates(directory: Path, delete_dups: bool = False, dry_run: bool = False) -> list[list[str]]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Verzeichnis nicht gefunden: {directory}")
    if shutil.which("fdupes") and not delete_dups and not dry_run:
        r = subprocess.run(["fdupes", "-r", str(directory)], capture_output=True, text=True, check=False)
        if r.returncode == 0 and r.stdout.strip():
            print(r.stdout.strip())

    # Deterministische SHA256-Analyse (funktioniert plattformunabhängig & liefert exakte Gruppen + MB-Ersparnis)
    by_size: dict[int, list[Path]] = {}
    for p in sorted(directory.rglob("*")):
        if p.is_file() and not p.is_symlink():
            by_size.setdefault(p.stat().st_size, []).append(p)

    groups: list[list[Path]] = []
    reclaim_bytes = 0
    for sz, paths in by_size.items():
        if len(paths) < 2 or sz == 0:
            continue
        by_hash: dict[str, list[Path]] = {}
        for p in paths:
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            by_hash.setdefault(h, []).append(p)
        for grp in by_hash.values():
            if len(grp) >= 2:
                groups.append(grp)
                reclaim_bytes += sz * (len(grp) - 1)

    print(f"[PowerFiles] Duplikat-Suche in {directory}: {len(groups)} Gruppen (~{reclaim_bytes / (1024 * 1024):.2f} MiB einsparbar)")
    for idx, grp in enumerate(groups, 1):
        print(f"  Gruppe {idx}:")
        for j, f in enumerate(grp):
            tag = "ORIGINAL" if j == 0 else ("LÖSCHEN" if delete_dups else "DUPLIKAT")
            print(f"    [{tag}] {f}")
            if j > 0 and delete_dups and not dry_run:
                f.unlink(missing_ok=True)
    return [[str(p) for p in g] for g in groups]


def convert_images(
    input_path: Path,
    fmt: str = "webp",
    max_width: int = 1920,
    quality: int = 82,
    out_dir: Path | None = None,
    dry_run: bool = False,
) -> int:
    files = [input_path] if input_path.is_file() else [
        p for p in sorted(input_path.iterdir()) if p.is_file() and p.suffix.lower() in IMG_EXTS
    ]
    if not files:
        print(f"[PowerFiles] Keine Bilder gefunden in {input_path}.")
        return 0
    target_dir = out_dir or (input_path.parent if input_path.is_file() else input_path / f"converted-{fmt}")
    magick = _magick_bin() or "magick"
    for src in files:
        dst = target_dir / f"{src.stem}.{fmt}"
        cmd = [magick, str(src), "-resize", f"{max_width}x>", "-quality", str(quality), str(dst)]
        print(f"  $ {' '.join(cmd)}")
        if not dry_run:
            if not _magick_bin():
                print("[FEHLER] imagemagick (magick/convert) ist nicht installiert.", file=sys.stderr)
                return 1
            target_dir.mkdir(parents=True, exist_ok=True)
            res = subprocess.run(cmd, check=False)
            if res.returncode != 0:
                return res.returncode
    print(f"[PowerFiles] {len(files)} Bild(er) nach .{fmt.upper()} (max {max_width}px, Q{quality}) konvertiert -> {target_dir}")
    return 0


def compress_pdf(
    input_pdf: Path,
    output_pdf: Path | None = None,
    quality: str = "ebook",
    dry_run: bool = False,
) -> int:
    dst = output_pdf or input_pdf.with_name(f"{input_pdf.stem}-komprimiert.pdf")
    cmd = [
        "gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
        f"-dPDFSETTINGS=/{quality}", "-dNOPAUSE", "-dQUIET", "-dBATCH",
        f"-sOutputFile={dst}", str(input_pdf),
    ]
    print(f"[PowerFiles/PDF] Komprimiere '{input_pdf.name}' (Profil: /{quality}) -> {dst.name}")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("gs"):
        print("[FEHLER] ghostscript (gs) ist nicht installiert.", file=sys.stderr)
        return 1
    res = subprocess.run(cmd, check=False)
    if res.returncode == 0:
        print(f"[PowerFiles/PDF] Fertig: {dst}")
    return res.returncode


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioPowerFilesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.PowerFiles")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — PowerFiles Datei-Werkstatt")
            win.set_default_size(820, 560)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio PowerFiles",
                    subtitle="Massen-Umbenennung • Duplikat-Finder • Bild-Konverter (WebP/AVIF) • PDF-Komprimierer",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            self.en_dir = Gtk.Entry(placeholder_text="Zielordner oder Datei (z. B. ~/Downloads oder ~/Bilder)")
            self.en_dir.set_text(str(Path.home() / "Downloads"))
            box.append(self.en_dir)

            btn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_dup = Gtk.Button(label="Duplikate suchen")
            b_dup.add_css_class("suggested-action")
            b_dup.connect("clicked", lambda _b: self._run_bg(lambda: find_duplicates(Path(self.en_dir.get_text()).expanduser())))
            b_webp = Gtk.Button(label="Bilder -> WebP (1920px)")
            b_webp.connect("clicked", lambda _b: self._run_bg(lambda: convert_images(Path(self.en_dir.get_text()).expanduser(), "webp")))
            b_pdf = Gtk.Button(label="PDF verkleinern (E-Mail)")
            b_pdf.connect("clicked", lambda _b: self._run_bg(lambda: compress_pdf(Path(self.en_dir.get_text()).expanduser())))
            for w in (b_dup, b_webp, b_pdf):
                btn_bar.append(w)
            box.append(btn_bar)

            ren_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.en_pat = Gtk.Entry(placeholder_text="Regex-Muster (z. B. IMG_)")
            self.en_rep = Gtk.Entry(placeholder_text="Ersetzen durch (z. B. Urlaub_)")
            b_ren = Gtk.Button(label="Massen-Umbenennen")
            b_ren.connect(
                "clicked",
                lambda _b: self._run_bg(
                    lambda: batch_rename(Path(self.en_dir.get_text()).expanduser(), self.en_pat.get_text(), self.en_rep.get_text())
                ),
            )
            for w in (self.en_pat, self.en_rep, b_ren):
                ren_row.append(w)
            box.append(ren_row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            self.buf.set_text("Wähle oben einen Ordner oder eine PDF-/Bild-Datei und klicke auf ein Werkzeug.\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _log(self, text: str) -> bool:
            self.buf.insert(self.buf.get_end_iter(), text + "\n")
            return False

        def _run_bg(self, fn: Any) -> None:
            self._log("[Start] Aktion läuft...")

            def worker() -> None:
                try:
                    res = fn()
                    GLib.idle_add(self._log, f"[OK] Fertig ({res}).")
                except Exception as exc:
                    GLib.idle_add(self._log, f"[FEHLER] {exc}")

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioPowerFilesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-powerfiles",
        description="Kosmio OS PowerFiles: Massen-Umbenennung, Duplikat-Finder, Bild-Konverter & PDF-Komprimierer",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="Grafische GTK4/Libadwaita PowerFiles-Werkstatt öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status aller PowerFiles-Werkzeuge anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_rn = sub.add_parser("batch-rename", help="Dateien per Regex sicher massen-umbenennen")
    p_rn.add_argument("--dir", type=Path, required=True)
    p_rn.add_argument("--pattern", required=True)
    p_rn.add_argument("--replace", required=True)

    p_dp = sub.add_parser("find-duplicates", help="Doppelte Dateien per SHA256/fdupes finden")
    p_dp.add_argument("--dir", type=Path, default=Path.home() / "Downloads")
    p_dp.add_argument("--delete", action="store_true", help="Duplikate entfernen (Original behalten)")

    p_im = sub.add_parser("convert-images", help="Bilder stapelweise konvertieren & verkleinern")
    p_im.add_argument("--input", type=Path, required=True)
    p_im.add_argument("--format", choices=["webp", "avif", "jpg", "png"], default="webp")
    p_im.add_argument("--max-width", type=int, default=1920)
    p_im.add_argument("--quality", type=int, default=82)
    p_im.add_argument("--out-dir", type=Path, default=None)

    p_pd = sub.add_parser("compress-pdf", help="PDF-Datei mit Ghostscript verkleinern")
    p_pd.add_argument("--input", type=Path, required=True)
    p_pd.add_argument("--output", type=Path, default=None)
    p_pd.add_argument("--quality", choices=["screen", "ebook", "printer", "prepress"], default="ebook")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[PowerFiles] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "batch-rename":
        batch_rename(args.dir.expanduser(), args.pattern, args.replace, dry_run=args.dry_run)
        return 0
    if args.command == "find-duplicates":
        find_duplicates(args.dir.expanduser(), delete_dups=args.delete, dry_run=args.dry_run)
        return 0
    if args.command == "convert-images":
        return convert_images(args.input.expanduser(), args.format, args.max_width, args.quality, args.out_dir, dry_run=args.dry_run)
    if args.command == "compress-pdf":
        return compress_pdf(args.input.expanduser(), args.output, args.quality, dry_run=args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

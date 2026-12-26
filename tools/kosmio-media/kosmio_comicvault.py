#!/usr/bin/env python3
"""
Kosmio ComicVault — Lokaler Comic-, Manga- & Retro-Magazin-Reader (.cbz/.cbr/.cb7/.pdf) mit Lesefortschritt
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

COMIC_EXTS = {".cbz", ".cbr", ".cb7", ".pdf"}
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif"}


def lib_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".local" / "share" / "kosmio" / "comicvault.json"


def load_lib(home: Path, explicit: Path | None) -> dict[str, Any]:
    p = lib_path_for(home, explicit)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": 1, "manga_rtl_default": False, "items": {}, "progress": {}}


def save_lib(home: Path, explicit: Path | None, data: dict[str, Any]) -> Path:
    p = lib_path_for(home, explicit)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def inspect_cbz(path: Path) -> dict[str, Any]:
    pages: list[str] = []
    if path.suffix.lower() == ".cbz" and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            pages = sorted(n for n in zf.namelist() if Path(n).suffix.lower() in IMG_EXTS and not n.startswith("__MACOSX"))
    return {"file": str(path), "title": path.stem, "format": path.suffix.lower().lstrip("."), "pages_count": len(pages), "pages": pages[:50]}


def scan_library(home: Path, explicit: Path | None, directory: Path) -> dict[str, Any]:
    lib = load_lib(home, explicit)
    found = 0
    for p in sorted(directory.rglob("*")):
        if p.is_file() and p.suffix.lower() in COMIC_EXTS:
            info = inspect_cbz(p)
            lib["items"][str(p)] = {"title": info["title"], "format": info["format"], "pages_count": info["pages_count"], "size": p.stat().st_size}
            found += 1
    saved = save_lib(home, explicit, lib)
    return {"scanned_dir": str(directory), "found": found, "total_library": len(lib["items"]), "library_file": str(saved)}


def launch_gui(home: Path, explicit: Path | None) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Comicvault")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio ComicVault — Comic-, Manga- & Magazin-Bibliothek")
            win.set_default_size(800, 560)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio ComicVault", subtitle="CBZ/CBR/PDF • Manga RTL • Doppelseiten — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            lib = load_lib(home, explicit)
            box.append(Gtk.Label(label=f"Bibliothek: {len(lib['items'])} Comics / Mangas / Magazine", xalign=0))
            grp = Adw.PreferencesGroup(title="Gespeicherte Bände")
            for fpath, meta in list(lib["items"].items())[:25]:
                prog = lib["progress"].get(fpath, {}).get("page", 1)
                grp.add(Adw.ActionRow(title=meta["title"], subtitle=f"{meta['format'].upper()} • {meta['pages_count']} Seiten • Lesezeichen: Seite {prog}"))
            box.append(grp)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            tb.set_content(sc)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-comicvault", description="Kosmio ComicVault — Lokaler Comic-, Manga- & Magazin-Reader")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--library-file", type=Path, default=None)
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    sc = sub.add_parser("scan", help="Scannt Ordner nach .cbz/.cbr/.cb7/.pdf-Bänden")
    sc.add_argument("--dir", type=Path, required=True)
    sc.add_argument("--json", action="store_true", dest="as_json")

    inf = sub.add_parser("info", help="Listet Seiten & Metadaten einer .cbz-Datei")
    inf.add_argument("--file", type=Path, required=True)
    inf.add_argument("--json", action="store_true", dest="as_json")

    pr = sub.add_parser("set-progress", help="Speichert Lesefortschritt & Manga-RTL-Modus")
    pr.add_argument("--file", type=Path, required=True)
    pr.add_argument("--page", type=int, required=True)
    pr.add_argument("--rtl", action="store_true")
    pr.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.library_file)
    if not args.cmd or args.cmd == "status":
        lib = load_lib(args.home, args.library_file)
        out = {"items_count": len(lib["items"]), "bookmarks_count": len(lib["progress"]), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[ComicVault] Bände={out['items_count']} Lesezeichen={out['bookmarks_count']}")
        return 0
    if args.cmd == "scan":
        res = scan_library(args.home, args.library_file, args.dir)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[ComicVault] {res['found']} Bände gefunden.")
        return 0
    if args.cmd == "info":
        res = inspect_cbz(args.file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[ComicVault] {res['title']}: {res['pages_count']} Seiten")
        return 0
    if args.cmd == "set-progress":
        lib = load_lib(args.home, args.library_file)
        lib["progress"][str(args.file)] = {"page": max(1, args.page), "rtl": bool(args.rtl)}
        save_lib(args.home, args.library_file, lib)
        res = {"file": str(args.file), **lib["progress"][str(args.file)]}
        print(json.dumps(res, indent=2) if args.as_json else f"[ComicVault] Lesezeichen Seite {res['page']} gespeichert.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

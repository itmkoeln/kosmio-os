#!/usr/bin/env python3
"""
Kosmio OS Heimkino- & Lokale Mediathek (kosmio-cinema)
Copyright © 2026 Thomas Müller (itm)

100 % lokale Plex-/Jellyfin-Alternative für eigene Filme, Serien & Urlaubsvideos (0 Cloud):
  - Scannt lokale Medienordner & erkennt automatisch Filme, Jahreszahlen & Serien-Episoden (S01E02)
  - Speichert „Weiterschauen“-Merkliste & Abspielpositionen lokal
  - Hardware-AV1/NVDEC/VAAPI-Wiedergabe über mpv (inkl. Untertitel-Auto-Laden)
  - 1-Klick Smart-TV-Heimnetz-Freigabe über MiniDLNA (kosmio-music-media)
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".ts"}


def default_library_file() -> Path:
    return Path.home() / ".local" / "share" / "kosmio" / "cinema-library.json"


def parse_media_filename(path: Path) -> dict[str, Any]:
    stem = path.stem
    ep_m = re.search(r"[Ss](\d{1,2})[Ee](\d{1,2})", stem)
    yr_m = re.search(r"(19\d{2}|20\d{2})", stem)
    clean_title = re.sub(r"[._]+", " ", stem)
    if ep_m:
        show = re.sub(r"[._]+", " ", stem[: ep_m.start()]).strip(" -") or stem
        return {
            "kind": "series",
            "title": show,
            "season": int(ep_m.group(1)),
            "episode": int(ep_m.group(2)),
            "year": int(yr_m.group(1)) if yr_m else None,
            "path": str(path),
            "filename": path.name,
            "has_subtitle": any(path.with_suffix(ext).exists() for ext in (".srt", ".ass", ".vtt")),
        }
    title = clean_title
    if yr_m:
        title = clean_title[: yr_m.start()].strip(" (-") or clean_title
    return {
        "kind": "movie",
        "title": title,
        "season": None,
        "episode": None,
        "year": int(yr_m.group(1)) if yr_m else None,
        "path": str(path),
        "filename": path.name,
        "has_subtitle": any(path.with_suffix(ext).exists() for ext in (".srt", ".ass", ".vtt")),
    }


def load_library(lib_file: Path) -> dict[str, Any]:
    if not lib_file.exists():
        return {"folders": [], "items": [], "watch_progress": {}, "last_scan": ""}
    try:
        data = json.loads(lib_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("folders", [])
            data.setdefault("items", [])
            data.setdefault("watch_progress", {})
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"folders": [], "items": [], "watch_progress": {}, "last_scan": ""}


def save_library(lib_file: Path, data: dict[str, Any]) -> None:
    lib_file.parent.mkdir(parents=True, exist_ok=True)
    lib_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_scan(folders: list[Path], lib_file: Path, dry_run: bool) -> int:
    data = load_library(lib_file)
    scan_dirs = folders or [Path(f) for f in data["folders"]] or [Path.home() / "Videos", Path.home() / "Filme"]
    items: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for folder in scan_dirs:
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                sp = str(p.resolve())
                if sp not in seen_paths:
                    seen_paths.add(sp)
                    items.append(parse_media_filename(p.resolve()))
    print(f"[Cinema] Mediathek gescannt: {len(items)} Videos gefunden ({sum(1 for i in items if i['kind'] == 'movie')} Filme, {sum(1 for i in items if i['kind'] == 'series')} Episoden)")
    if dry_run:
        return 0
    data["folders"] = [str(f) for f in scan_dirs]
    data["items"] = items
    data["last_scan"] = datetime.datetime.now().isoformat(timespec="seconds")
    save_library(lib_file, data)
    return 0


def cmd_mark_progress(media_path: str, percent: int, lib_file: Path, dry_run: bool) -> int:
    pct = max(0, min(100, int(percent)))
    print(f"[Cinema] Merke Weiterschauen-Stand: {media_path} -> {pct}%")
    if dry_run:
        return 0
    data = load_library(lib_file)
    data["watch_progress"][media_path] = {"percent": pct, "updated_at": datetime.datetime.now().isoformat(timespec="seconds")}
    save_library(lib_file, data)
    return 0


def cmd_play(media_path: Path, lib_file: Path, dry_run: bool) -> int:
    data = load_library(lib_file)
    prog = data.get("watch_progress", {}).get(str(media_path), {})
    start_pct = int(prog.get("percent", 0))
    cmd = ["mpv", "--hwdec=auto-safe", "--save-position-on-quit", "--sub-auto=fuzzy"]
    if 0 < start_pct < 95:
        cmd.append(f"--start={start_pct}%")
    cmd.append(str(media_path))
    print(f"[Cinema/mpv] {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("mpv"):
        print("[FEHLER] mpv nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def collect_status(lib_file: Path) -> dict[str, Any]:
    data = load_library(lib_file)
    items = data.get("items", [])
    movies = [i for i in items if i.get("kind") == "movie"]
    series = [i for i in items if i.get("kind") == "series"]
    continue_watching = [
        {"path": p, **meta}
        for p, meta in data.get("watch_progress", {}).items()
        if 0 < int(meta.get("percent", 0)) < 95
    ]
    return {
        "tool": "Kosmio Heimkino- & Lokale Mediathek",
        "library_file": str(lib_file),
        "mpv_available": bool(shutil.which("mpv")),
        "movies_count": len(movies),
        "series_episodes_count": len(series),
        "continue_watching_count": len(continue_watching),
        "continue_watching": continue_watching,
        "items": items,
        "last_scan": data.get("last_scan", ""),
    }


def cmd_status(lib_file: Path, as_json: bool) -> int:
    st = collect_status(lib_file)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Heimkino- & Lokale Mediathek ===")
    print(f"Filme: {st['movies_count']} | Serien-Episoden: {st['series_episodes_count']} | Weiterschauen: {st['continue_watching_count']}")
    for it in st["items"][:20]:
        tag = f"S{it['season']:02d}E{it['episode']:02d}" if it["kind"] == "series" else str(it["year"] or "Film")
        print(f"  - [{tag}] {it['title']} ({it['filename']})")
    return 0


def run_gtk4_gui(lib_file: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioCinemaApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Cinema")

        def do_activate(self) -> None:
            st = collect_status(lib_file)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Heimkino & Lokale Mediathek")
            win.set_default_size(940, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Cinema", subtitle="100 % Lokale Mediathek • Hardware-AV1/NVDEC (mpv) • Weiterschauen • Smart-TV DLNA"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.ent_dir = Gtk.Entry(placeholder_text="Medienordner (Standard: ~/Videos)", hexpand=True)
            b_sc = Gtk.Button(label="Mediathek scannen")
            b_sc.add_css_class("suggested-action")
            b_sc.connect("clicked", lambda *_: (cmd_scan([Path(self.ent_dir.get_text().strip())] if self.ent_dir.get_text().strip() else [], lib_file, False), self.lbl.set_text("Mediathek neu eingelesen.")))
            b_dlna = Gtk.Button(label="Smart-TV DLNA aktivieren")
            b_dlna.connect("clicked", lambda *_: (subprocess.Popen([shutil.which("kosmio-music-media") or "kosmio-music-media", "dlna-setup"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) if shutil.which("kosmio-music-media") else None, self.lbl.set_text("Smart-TV DLNA-Freigabe gestartet.")))
            for w in (self.ent_dir, b_sc, b_dlna):
                bar.append(w)
            box.append(bar)

            grp_lib = Adw.PreferencesGroup(title=f"Deine Filme & Serien ({st['movies_count']} Filme • {st['series_episodes_count']} Episoden)")
            for it in st["items"][:30]:
                tag = f"Staffel {it['season']} Folge {it['episode']}" if it["kind"] == "series" else f"Film {it['year'] or ''}".strip()
                sub = f"{tag} • {'Untertitel erkannt' if it['has_subtitle'] else it['filename']}"
                r = Adw.ActionRow(title=it["title"], subtitle=sub)
                b_pl = Gtk.Button(label="Abspielen", valign=Gtk.Align.CENTER)
                b_pl.add_css_class("suggested-action")
                b_pl.connect("clicked", lambda *_, p=it["path"]: (cmd_play(Path(p), lib_file, False), self.lbl.set_text(f"Spiele {Path(p).name} in mpv…")))
                r.add_suffix(b_pl)
                grp_lib.add(r)
            if not st["items"]:
                grp_lib.add(Adw.ActionRow(title="Noch keine Videos in der Mediathek", subtitle="Lege Filme/Serien unter ~/Videos ab und klicke oben auf 'Mediathek scannen'."))
            box.append(grp_lib)

            self.lbl = Gtk.Label(label="Bereit — 100 % lokal ohne Cloud-Konto.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioCinemaApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-cinema", description="Kosmio OS Heimkino- & Lokale Mediathek")
    parser.add_argument("--library-file", default=str(default_library_file()))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Filme, Serien & Weiterschauen-Stand anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_sc = sub.add_parser("scan", help="Lokale Medienordner einlesen")
    p_sc.add_argument("--dir", action="append", default=[])

    p_pl = sub.add_parser("play", help="Video mit Hardware-Beschleunigung in mpv abspielen")
    p_pl.add_argument("--file", required=True)

    p_pr = sub.add_parser("mark-progress", help="Weiterschauen-Fortschritt (0-100 %%) speichern")
    p_pr.add_argument("--file", required=True)
    p_pr.add_argument("--percent", type=int, required=True)

    args = parser.parse_args(argv)
    lib_file = Path(args.library_file)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(lib_file)
        except Exception as exc:
            print(f"[Cinema] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(lib_file, False)

    if args.command in (None, "status"):
        return cmd_status(lib_file, getattr(args, "json", False))
    if args.command == "scan":
        return cmd_scan([Path(d) for d in args.dir], lib_file, args.dry_run)
    if args.command == "play":
        return cmd_play(Path(args.file), lib_file, args.dry_run)
    if args.command == "mark-progress":
        return cmd_mark_progress(args.file, args.percent, lib_file, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

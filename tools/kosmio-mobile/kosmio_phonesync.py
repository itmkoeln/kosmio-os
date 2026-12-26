#!/usr/bin/env python3
"""
Kosmio PhoneSync — 1-Klick USB-Backup & deduplizierter Foto-Sync für iPhone & Android (0 Cloud)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".dng", ".mp4", ".mov", ".m4v", ".3gp"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def sync_photos(source: Path, dest: Path, convert_heic: bool, dry_run: bool) -> dict[str, Any]:
    if not source.exists():
        raise FileNotFoundError(f"Quellordner fehlt: {source}")
    index_path = dest / ".kosmio-phonesync-index.json"
    known_hashes: set[str] = set()
    if index_path.exists():
        try:
            known_hashes = set(json.loads(index_path.read_text(encoding="utf-8")).get("hashes", []))
        except Exception:
            known_hashes = set()

    copied = 0
    skipped_dup = 0
    converted = 0
    if not dry_run:
        dest.mkdir(parents=True, exist_ok=True)

    for p in sorted(source.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in MEDIA_EXTS:
            continue
        digest = sha256_file(p)
        if digest in known_hashes:
            skipped_dup += 1
            continue
        target = dest / p.name
        if not dry_run:
            shutil.copy2(p, target)
            if convert_heic and p.suffix.lower() in (".heic", ".heif") and shutil.which("magick"):
                jpg_out = target.with_suffix(".jpg")
                if subprocess.run(["magick", str(target), str(jpg_out)], check=False).returncode == 0:
                    converted += 1
        known_hashes.add(digest)
        copied += 1

    if not dry_run:
        index_path.write_text(json.dumps({"hashes": sorted(known_hashes)}, indent=2) + "\n", encoding="utf-8")

    return {"source": str(source), "dest": str(dest), "copied": copied, "skipped_duplicates": skipped_dup, "converted_heic": converted, "dry_run": dry_run}


def build_backup_cmd(platform_kind: str, out_dir: Path) -> list[str]:
    if platform_kind == "iphone":
        return ["idevicebackup2", "backup", "--full", str(out_dir)]
    return ["adb", "backup", "-apk", "-shared", "-all", "-f", str(out_dir / "android-backup.ab")]


def launch_gui(dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.PhoneSync")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio PhoneSync — USB-Backup & Foto-Sync")
            win.set_default_size(760, 500)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio PhoneSync", subtitle="100 % Lokal per USB für iPhone & Android — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            src_e = Gtk.Entry(placeholder_text="Smartphone-Mount (z. B. ~/iPhone/DCIM)")
            dst_e = Gtk.Entry(placeholder_text="Lokales Ziel (z. B. ~/Bilder/Smartphone)")
            lbl = Gtk.Label(label="Bereit für deduplizierten USB-Foto-Sync & Vollbackup (0 Cloud).", xalign=0)
            btn = Gtk.Button(label="Fotos ohne Duplikate synchronisieren")
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _b: lbl.set_text(str(sync_photos(Path(src_e.get_text()).expanduser(), Path(dst_e.get_text()).expanduser(), True, dry_run)) if src_e.get_text().strip() and dst_e.get_text().strip() else "Bitte Pfade angeben."))
            for w in (src_e, dst_e, btn, lbl):
                box.append(w)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-phonesync", description="Kosmio PhoneSync — USB-Backup & Foto-Sync für iPhone & Android")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    st = sub.add_parser("status", help="Prüft iPhone/Android USB-Tools (libimobiledevice, adb, ifuse)")
    st.add_argument("--json", action="store_true", dest="as_json")
    sy = sub.add_parser("sync-photos", help="Synchronisiert Fotos/Videos inkrementell ohne Duplikate")
    sy.add_argument("--source", type=Path, required=True)
    sy.add_argument("--dest", type=Path, required=True)
    sy.add_argument("--convert-heic", action="store_true")
    sy.add_argument("--json", action="store_true", dest="as_json")
    bk = sub.add_parser("backup", help="Startet lokales USB-Vollbackup für iPhone oder Android")
    bk.add_argument("--platform", choices=("iphone", "android"), required=True)
    bk.add_argument("--out", type=Path, required=True)
    bk.add_argument("--json", action="store_true", dest="as_json")
    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.dry_run)
    if not args.cmd or args.cmd == "status":
        out = {"tools": {t: bool(shutil.which(t)) for t in ("idevicebackup2", "ifuse", "adb", "magick")}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[PhoneSync] Tools={out['tools']}")
        return 0
    if args.cmd == "sync-photos":
        res = sync_photos(args.source, args.dest, args.convert_heic, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[PhoneSync] Kopiert: {res['copied']}, Duplikate übersprungen: {res['skipped_duplicates']}")
        return 0
    if args.cmd == "backup":
        cmd = build_backup_cmd(args.platform, args.out)
        status = "dry-run"
        if not args.dry_run and shutil.which(cmd[0]):
            args.out.mkdir(parents=True, exist_ok=True)
            status = "ok" if subprocess.run(cmd, check=False).returncode == 0 else "error"
        res = {"platform": args.platform, "cmd": cmd, "status": status}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[PhoneSync] Backup ({status}): {' '.join(cmd)}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

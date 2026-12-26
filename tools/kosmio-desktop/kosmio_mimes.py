#!/usr/bin/env python3
"""
Kosmio OS Standard-Apps-, MIME- & Protokoll-Studio (kosmio-mimes)
Copyright © 2026 Thomas Müller (itm)

Grafische & CLI-Zentrale für Dateiendungen, Standard-Apps & Link-Protokolle:
  - Liest & schreibt ~/.config/mimeapps.list sauber (inkl. xdg-mime default)
  - Verwaltet Browser, E-Mail, PDF, Bilder, Video, Audio, Text/Code, Archive & Pakete
  - 1-Klick-Vorlagen (Kosmio Standard, Entwickler, Kreativ/Medien)
  - Verwaiste / defekte .desktop-Verknüpfungen erkennen und optional bereinigen
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

CATEGORIES: dict[str, dict[str, Any]] = {
    "web": {
        "label": "Webbrowser (http / https / HTML)",
        "mimes": ["x-scheme-handler/http", "x-scheme-handler/https", "text/html"],
        "candidates": ["vivaldi-stable.desktop", "firefox.desktop", "chromium.desktop"],
    },
    "mail": {
        "label": "E-Mail-Client (mailto:)",
        "mimes": ["x-scheme-handler/mailto"],
        "candidates": ["mailcraft.desktop", "thunderbird.desktop"],
    },
    "pdf": {
        "label": "PDF-Dokumente",
        "mimes": ["application/pdf"],
        "candidates": ["org.gnome.Evince.desktop", "vivaldi-stable.desktop", "libreoffice-draw.desktop"],
    },
    "images": {
        "label": "Bilder (PNG, JPEG, WebP)",
        "mimes": ["image/png", "image/jpeg", "image/webp"],
        "candidates": ["org.gnome.Loupe.desktop", "gimp.desktop", "kosmio-photos.desktop"],
    },
    "video": {
        "label": "Videos (MP4, MKV, WebM)",
        "mimes": ["video/mp4", "video/x-matroska", "video/webm"],
        "candidates": ["mpv.desktop", "vlc.desktop", "org.kde.kdenlive.desktop"],
    },
    "audio": {
        "label": "Audio & Musik (MP3, FLAC, OGG)",
        "mimes": ["audio/mpeg", "audio/flac", "audio/ogg"],
        "candidates": ["mpv.desktop", "audacity.desktop", "rhythmbox.desktop"],
    },
    "code": {
        "label": "Text, Code & Markdown",
        "mimes": ["text/plain", "text/markdown", "application/json"],
        "candidates": ["dev.zed.Zed.desktop", "code-oss.desktop", "com.system76.CosmicEdit.desktop"],
    },
    "packages": {
        "label": "Linux-Pakete (.deb / .rpm)",
        "mimes": ["application/vnd.debian.binary-package", "application/x-rpm"],
        "candidates": ["kosmio-pkg-installer.desktop"],
    },
}

PRESETS: dict[str, dict[str, str]] = {
    "kosmio-standard": {
        "web": "vivaldi-stable.desktop",
        "mail": "mailcraft.desktop",
        "pdf": "org.gnome.Evince.desktop",
        "images": "org.gnome.Loupe.desktop",
        "video": "mpv.desktop",
        "audio": "mpv.desktop",
        "code": "com.system76.CosmicEdit.desktop",
        "packages": "kosmio-pkg-installer.desktop",
    },
    "developer": {
        "web": "vivaldi-stable.desktop",
        "mail": "mailcraft.desktop",
        "pdf": "org.gnome.Evince.desktop",
        "images": "org.gnome.Loupe.desktop",
        "video": "mpv.desktop",
        "audio": "mpv.desktop",
        "code": "dev.zed.Zed.desktop",
        "packages": "kosmio-pkg-installer.desktop",
    },
    "creative": {
        "web": "vivaldi-stable.desktop",
        "mail": "mailcraft.desktop",
        "pdf": "org.gnome.Evince.desktop",
        "images": "gimp.desktop",
        "video": "org.kde.kdenlive.desktop",
        "audio": "audacity.desktop",
        "code": "com.system76.CosmicEdit.desktop",
        "packages": "kosmio-pkg-installer.desktop",
    },
}


def default_mimeapps_path() -> Path:
    return Path.home() / ".config" / "mimeapps.list"


def default_app_dirs() -> list[Path]:
    return [
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
    ]


def load_mimeapps(path: Path) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.optionxform = str  # type: ignore[assignment]
    if path.exists():
        try:
            cfg.read(path, encoding="utf-8")
        except configparser.Error:
            pass
    if "Default Applications" not in cfg:
        cfg["Default Applications"] = {}
    return cfg


def save_mimeapps(path: Path, cfg: configparser.ConfigParser) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        cfg.write(fh, space_around_delimiters=False)


def available_desktop_ids(app_dirs: list[Path]) -> set[str]:
    found: set[str] = set()
    for d in app_dirs:
        if d.exists():
            for p in d.glob("*.desktop"):
                found.add(p.name)
    return found


def find_orphans(mimeapps_path: Path, app_dirs: list[Path]) -> list[dict[str, str]]:
    cfg = load_mimeapps(mimeapps_path)
    installed = available_desktop_ids(app_dirs)
    if not installed:
        return []
    orphans: list[dict[str, str]] = []
    for section in ("Default Applications", "Added Associations"):
        if section not in cfg:
            continue
        for mime, val in cfg[section].items():
            for desk in [v.strip() for v in val.split(";") if v.strip()]:
                if desk not in installed:
                    orphans.append({"section": section, "mime": mime, "desktop": desk})
    return orphans


def collect_status(mimeapps_path: Path, app_dirs: list[Path]) -> dict[str, Any]:
    cfg = load_mimeapps(mimeapps_path)
    defaults = cfg["Default Applications"]
    cats: dict[str, Any] = {}
    for cid, meta in CATEGORIES.items():
        primary_mime = meta["mimes"][0]
        handler = defaults.get(primary_mime, "").split(";")[0].strip()
        if not handler and shutil.which("xdg-mime"):
            p = subprocess.run(["xdg-mime", "query", "default", primary_mime], capture_output=True, text=True, check=False)
            if p.returncode == 0:
                handler = p.stdout.strip()
        cats[cid] = {
            "label": meta["label"],
            "primary_mime": primary_mime,
            "current": handler or "(System-Standard)",
            "candidates": meta["candidates"],
        }
    orphans = find_orphans(mimeapps_path, app_dirs)
    return {
        "tool": "Kosmio Standard-Apps-, MIME- & Protokoll-Studio",
        "mimeapps_path": str(mimeapps_path),
        "xdg_mime_available": bool(shutil.which("xdg-mime")),
        "categories": cats,
        "orphan_count": len(orphans),
        "orphans": orphans,
        "presets": list(PRESETS.keys()),
    }


def cmd_set_mime(mime: str, desktop: str, mimeapps_path: Path, dry_run: bool) -> int:
    desk = desktop if desktop.endswith(".desktop") else f"{desktop}.desktop"
    print(f"[MIME] Setze {mime} -> {desk} ({mimeapps_path})")
    if dry_run:
        return 0
    cfg = load_mimeapps(mimeapps_path)
    cfg["Default Applications"][mime] = desk
    save_mimeapps(mimeapps_path, cfg)
    if mimeapps_path == default_mimeapps_path() and shutil.which("xdg-mime"):
        subprocess.run(["xdg-mime", "default", desk, mime], check=False)
    return 0


def cmd_apply_preset(preset_name: str, mimeapps_path: Path, dry_run: bool) -> int:
    preset = PRESETS.get(preset_name)
    if not preset:
        print(f"[FEHLER] Unbekannte Vorlage: {preset_name}", file=sys.stderr)
        return 1
    print(f"[MIME] Wende Standard-App-Vorlage '{preset_name}' an ({mimeapps_path})...")
    if dry_run:
        for cid, desk in preset.items():
            print(f"  [DRY-RUN] {cid} -> {desk}")
        return 0
    cfg = load_mimeapps(mimeapps_path)
    for cid, desk in preset.items():
        for mime in CATEGORIES[cid]["mimes"]:
            cfg["Default Applications"][mime] = desk
            if mimeapps_path == default_mimeapps_path() and shutil.which("xdg-mime"):
                subprocess.run(["xdg-mime", "default", desk, mime], check=False)
    save_mimeapps(mimeapps_path, cfg)
    print(f"[MIME] Vorlage '{preset_name}' erfolgreich gespeichert.")
    return 0


def cmd_audit_orphans(mimeapps_path: Path, app_dirs: list[Path], fix: bool, dry_run: bool) -> int:
    orphans = find_orphans(mimeapps_path, app_dirs)
    print(f"[MIME/Audit] Verwaiste .desktop-Verknüpfungen gefunden: {len(orphans)}")
    for o in orphans:
        print(f"  - [{o['section']}] {o['mime']} -> {o['desktop']} (nicht installiert)")
    if fix and orphans:
        print("[MIME/Audit] Bereinige verwaiste Einträge…")
        if dry_run:
            return 0
        installed = available_desktop_ids(app_dirs)
        cfg = load_mimeapps(mimeapps_path)
        for section in ("Default Applications", "Added Associations"):
            if section not in cfg:
                continue
            for mime in list(cfg[section].keys()):
                kept = [v.strip() for v in cfg[section][mime].split(";") if v.strip() and v.strip() in installed]
                if kept:
                    cfg[section][mime] = ";".join(kept)
                else:
                    del cfg[section][mime]
        save_mimeapps(mimeapps_path, cfg)
        print("[MIME/Audit] Verwaiste Verknüpfungen bereinigt.")
    return 0


def cmd_status(mimeapps_path: Path, app_dirs: list[Path], as_json: bool) -> int:
    st = collect_status(mimeapps_path, app_dirs)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Standard-Apps-, MIME- & Protokoll-Studio ===")
    for cid, info in st["categories"].items():
        print(f"  - {info['label']:38s}: {info['current']}")
    print(f"Verwaiste Verknüpfungen: {st['orphan_count']}")
    return 0


def run_gtk4_gui(mimeapps_path: Path, app_dirs: list[Path]) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioMimesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Mimes")

        def do_activate(self) -> None:
            st = collect_status(mimeapps_path, app_dirs)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Standard-Apps-, MIME- & Protokoll-Studio")
            win.set_default_size(860, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Standard-Apps & MIME", subtitle="Dateitypen • Link-Protokolle • 1-Klick-Vorlagen • Verwaiste Einträge bereinigen"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            pre_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for pid, plbl in (("kosmio-standard", "Preset: Kosmio Standard"), ("developer", "Preset: Entwickler"), ("creative", "Preset: Kreativ/Medien")):
                b = Gtk.Button(label=plbl)
                b.add_css_class("suggested-action" if pid == "kosmio-standard" else "pill")
                b.connect("clicked", lambda *_, p=pid: (cmd_apply_preset(p, mimeapps_path, False), self.lbl.set_text(f"Vorlage '{p}' angewendet.")))
                pre_row.append(b)
            b_clean = Gtk.Button(label=f"Verwaiste bereinigen ({st['orphan_count']})")
            b_clean.connect("clicked", lambda *_: (cmd_audit_orphans(mimeapps_path, app_dirs, True, False), self.lbl.set_text("Verwaiste MIME-Verknüpfungen geprüft & bereinigt.")))
            pre_row.append(b_clean)
            box.append(pre_row)

            grp_cat = Adw.PreferencesGroup(title="Standard-Apps nach Kategorie")
            self.dropdowns: dict[str, tuple[Gtk.DropDown, list[str]]] = {}
            for cid, info in st["categories"].items():
                opts = list(dict.fromkeys(([info["current"]] if info["current"] != "(System-Standard)" else []) + list(info["candidates"])))
                dd = Gtk.DropDown.new_from_strings(opts)
                r = Adw.ActionRow(title=info["label"], subtitle=info["primary_mime"])
                r.add_suffix(dd)
                b_save = Gtk.Button(label="Setzen", valign=Gtk.Align.CENTER)
                b_save.connect("clicked", lambda *_, c=cid: self._save_category(c))
                r.add_suffix(b_save)
                grp_cat.add(r)
                self.dropdowns[cid] = (dd, opts)
            box.append(grp_cat)

            grp_custom = Adw.PreferencesGroup(title="Benutzerdefinierter MIME-Typ / Protokoll-Handler")
            self.ent_mime = Adw.EntryRow(title="MIME-Typ (z. B. x-scheme-handler/magnet oder application/zip)")
            self.ent_desk = Adw.EntryRow(title=".desktop-Datei (z. B. vivaldi-stable.desktop)")
            grp_custom.add(self.ent_mime)
            grp_custom.add(self.ent_desk)
            box.append(grp_custom)

            b_cust = Gtk.Button(label="Benutzerdefinierte Zuordnung speichern")
            b_cust.connect("clicked", self._save_custom)
            box.append(b_cust)

            self.lbl = Gtk.Label(label=f"Konfigurationsdatei: {mimeapps_path}", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _save_category(self, cid: str) -> None:
            dd, opts = self.dropdowns[cid]
            desk = opts[min(int(dd.get_selected()), len(opts) - 1)]
            for mime in CATEGORIES[cid]["mimes"]:
                cmd_set_mime(mime, desk, mimeapps_path, False)
            self.lbl.set_text(f"Kategorie '{cid}' -> {desk} gespeichert.")

        def _save_custom(self, *_: object) -> None:
            m = self.ent_mime.get_text().strip()
            d = self.ent_desk.get_text().strip()
            if not m or not d:
                self.lbl.set_text("Bitte MIME-Typ und .desktop-Datei angeben.")
                return
            cmd_set_mime(m, d, mimeapps_path, False)
            self.lbl.set_text(f"Gespeichert: {m} -> {d}.")

    return int(KosmioMimesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-mimes", description="Kosmio OS Standard-Apps-, MIME- & Protokoll-Studio")
    parser.add_argument("--mimeapps", default=str(default_mimeapps_path()), help="Pfad zu mimeapps.list")
    parser.add_argument("--apps-dir", action="append", default=[], help="Zusätzlicher/Benutzerdefinierter applications-Ordner für Orphan-Audit")
    parser.add_argument("--dry-run", action="store_true", help="Änderungen nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Standard-Apps-Studio öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Aktuelle Standard-Apps & verwaiste Verknüpfungen anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_set = sub.add_parser("set", help="Standard-App für einen MIME-Typ setzen")
    p_set.add_argument("--mime", required=True)
    p_set.add_argument("--desktop", required=True)

    p_pre = sub.add_parser("apply-preset", help="1-Klick Standard-App-Vorlage anwenden")
    p_pre.add_argument("--preset", choices=list(PRESETS.keys()), required=True)

    p_au = sub.add_parser("audit-orphans", help="Verwaiste .desktop-Verknüpfungen prüfen/bereinigen")
    p_au.add_argument("--fix", action="store_true", help="Verwaiste Einträge aus mimeapps.list entfernen")

    args = parser.parse_args(argv)
    mimeapps_path = Path(args.mimeapps)
    app_dirs = [Path(d) for d in args.apps_dir] if args.apps_dir else default_app_dirs()

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(mimeapps_path, app_dirs)
        except Exception as exc:
            print(f"[MIME] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(mimeapps_path, app_dirs, False)

    if args.command in (None, "status"):
        return cmd_status(mimeapps_path, app_dirs, getattr(args, "json", False))
    if args.command == "set":
        return cmd_set_mime(args.mime, args.desktop, mimeapps_path, args.dry_run)
    if args.command == "apply-preset":
        return cmd_apply_preset(args.preset, mimeapps_path, args.dry_run)
    if args.command == "audit-orphans":
        return cmd_audit_orphans(mimeapps_path, app_dirs, args.fix, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

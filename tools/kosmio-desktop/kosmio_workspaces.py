#!/usr/bin/env python3
"""
Kosmio OS Fenster-Zonen & Arbeitsflächen-Sitzungen (kosmio-workspaces)
Copyright © 2026 Thomas Müller (itm)

FancyZones-Stil & Projekt-Session-Restore für COSMIC Wayland:
  - Vordefinierte 21:9-/4K-Kachelzonen (Dreispaltig, Quadranten, Dual-Split, Video-Studio)
  - Projekt-Arbeitsflächen-Sitzungen (Videoschnitt, Entwicklung, Recherche, Streaming + eigene)
  - 1-Klick-Wiederherstellung ganzer App-Konstellationen inkl. COSMIC-Auto-Tiling-Sync
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ZONE_TEMPLATES: dict[str, dict[str, Any]] = {
    "ultrawide-3col": {
        "label": "21:9 Ultrawide — 3 Spalten (25 % / 50 % / 25 %)",
        "auto_tiling": True,
        "gaps": 8,
        "zones": [{"name": "Links", "x": 0, "w": 25}, {"name": "Fokus-Mitte", "x": 25, "w": 50}, {"name": "Rechts", "x": 75, "w": 25}],
    },
    "4k-quadrants": {
        "label": "4K UHD — 4 Quadranten (2×2 Raster)",
        "auto_tiling": True,
        "gaps": 6,
        "zones": [{"name": "OL", "x": 0, "w": 50}, {"name": "OR", "x": 50, "w": 50}, {"name": "UL", "x": 0, "w": 50}, {"name": "UR", "x": 50, "w": 50}],
    },
    "dual-split": {
        "label": "Klassisch 50 / 50 Split",
        "auto_tiling": True,
        "gaps": 6,
        "zones": [{"name": "Links", "x": 0, "w": 50}, {"name": "Rechts", "x": 50, "w": 50}],
    },
    "studio-focus": {
        "label": "Kreativ-Studio (70 % Hauptfenster + 30 % Werkzeugleiste)",
        "auto_tiling": True,
        "gaps": 4,
        "zones": [{"name": "Studio-Canvas", "x": 0, "w": 70}, {"name": "Tools/Mixer", "x": 70, "w": 30}],
    },
}

DEFAULT_SESSIONS: dict[str, dict[str, Any]] = {
    "video-editing": {
        "label": "Videoschnitt-Studio",
        "zone": "studio-focus",
        "scene": "studio",
        "apps": ["kdenlive", "kosmio-mixer --gui", "cosmic-files"],
    },
    "development": {
        "label": "Software-Entwicklung",
        "zone": "ultrawide-3col",
        "scene": "work",
        "apps": ["zed", "cosmic-term", "vivaldi-stable"],
    },
    "research": {
        "label": "Recherche & Schreiben",
        "zone": "dual-split",
        "scene": "work",
        "apps": ["vivaldi-stable", "libreoffice --writer", "kosmio-notes --gui"],
    },
    "streaming": {
        "label": "Streaming & Gaming-Regie",
        "zone": "studio-focus",
        "scene": "gaming",
        "apps": ["obs", "kosmio-audio-cable --gui", "discord"],
    },
}


def default_config_root() -> Path:
    return Path.home() / ".config"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", text.lower()).strip("-") or "session"


def load_store(config_root: Path) -> dict[str, Any]:
    path = config_root / "kosmio" / "workspaces.json"
    out = {"active_zone": "ultrawide-3col", "active_session": "", "sessions": {k: dict(v) for k, v in DEFAULT_SESSIONS.items()}}
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                out["active_zone"] = str(raw.get("active_zone") or out["active_zone"])
                out["active_session"] = str(raw.get("active_session") or "")
                if isinstance(raw.get("sessions"), dict):
                    for k, v in raw["sessions"].items():
                        if isinstance(v, dict):
                            out["sessions"][str(k)] = dict(v)
        except (OSError, json.JSONDecodeError):
            pass
    return out


def save_store(config_root: Path, data: dict[str, Any]) -> None:
    path = config_root / "kosmio" / "workspaces.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def apply_zone(zone_id: str, config_root: Path, dry_run: bool) -> int:
    z = ZONE_TEMPLATES[zone_id]
    comp_dir = config_root / "cosmic" / "com.system76.CosmicComp" / "v1"
    print(f"[Workspaces] Aktiviere Fenster-Zone '{z['label']}' (Auto-Tiling={z['auto_tiling']}, Gaps={z['gaps']}px)")
    if dry_run:
        return 0
    store = load_store(config_root)
    store["active_zone"] = zone_id
    save_store(config_root, store)
    comp_dir.mkdir(parents=True, exist_ok=True)
    (comp_dir / "autotile").write_text("true\n" if z["auto_tiling"] else "false\n", encoding="utf-8", newline="\n")
    (comp_dir / "gaps").write_text(f"({z['gaps']}, {z['gaps']})\n", encoding="utf-8", newline="\n")
    return 0


def save_session(name: str, label: str, zone: str, apps: list[str], scene: str, config_root: Path, dry_run: bool) -> int:
    sid = _slug(name)
    print(f"[Workspaces] Speichere Projekt-Sitzung '{sid}' ({label or name}, Zone={zone}, Apps={len(apps)})")
    if dry_run:
        return 0
    store = load_store(config_root)
    store["sessions"][sid] = {"label": label or name, "zone": zone, "scene": scene, "apps": apps}
    save_store(config_root, store)
    return 0


def restore_session(session_id: str, config_root: Path, dry_run: bool) -> int:
    store = load_store(config_root)
    sess = store["sessions"].get(session_id)
    if not sess:
        print(f"[FEHLER] Arbeitsflächen-Sitzung unbekannt: {session_id}", file=sys.stderr)
        return 1
    zone = str(sess.get("zone") or "dual-split")
    if zone in ZONE_TEMPLATES:
        apply_zone(zone, config_root, dry_run)
    print(f"[Workspaces] Stelle Sitzung '{sess['label']}' wieder her ({len(sess.get('apps', []))} Apps)...")
    for app_cmd in sess.get("apps", []):
        parts = app_cmd.split()
        if not parts:
            continue
        print(f"  -> Starte: {app_cmd}")
        if not dry_run and shutil.which(parts[0]):
            subprocess.Popen(parts, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if not dry_run:
        store["active_session"] = session_id
        save_store(config_root, store)
    return 0


def collect_status(config_root: Path) -> dict[str, Any]:
    store = load_store(config_root)
    return {
        "tool": "Kosmio Fenster-Zonen & Arbeitsflächen-Sitzungen",
        "config_root": str(config_root),
        "active_zone": store["active_zone"],
        "active_session": store["active_session"],
        "zones": {k: v["label"] for k, v in ZONE_TEMPLATES.items()},
        "sessions_count": len(store["sessions"]),
        "sessions": store["sessions"],
    }


def cmd_status(config_root: Path, as_json: bool) -> int:
    st = collect_status(config_root)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Fenster-Zonen & Arbeitsflächen-Sitzungen ===")
    print(f"Aktive Fenster-Zone : {st['zones'].get(st['active_zone'], st['active_zone'])}")
    print(f"Letzte Sitzung      : {st['active_session'] or '(keine)'}")
    for sid, s in st["sessions"].items():
        print(f"  - [{sid}] {s['label']} (Zone: {s['zone']}, Apps: {', '.join(s['apps'])})")
    return 0


def run_gtk4_gui(config_root: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioWorkspacesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Workspaces")

        def do_activate(self) -> None:
            st = collect_status(config_root)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Fenster-Zonen & Arbeitsflächen-Sitzungen")
            win.set_default_size(900, 650)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Workspaces", subtitle="21:9-/4K-Kachelzonen • 1-Klick Projekt-Sitzungen • COSMIC Auto-Tiling"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_z = Adw.PreferencesGroup(title="Fenster-Kachelzonen (FancyZones-Stil für COSMIC)")
            for zid, zmeta in ZONE_TEMPLATES.items():
                r = Adw.ActionRow(title=zmeta["label"], subtitle=f"Abstände: {zmeta['gaps']} px • {len(zmeta['zones'])} Zonen")
                b = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                b.connect("clicked", lambda *_, k=zid: (apply_zone(k, config_root, False), self.lbl.set_text(f"Fenster-Zone '{k}' aktiviert.")))
                r.add_suffix(b)
                grp_z.add(r)
            box.append(grp_z)

            grp_s = Adw.PreferencesGroup(title=f"Projekt-Sitzungen mit 1 Klick wiederherstellen ({st['sessions_count']})")
            for sid, smeta in st["sessions"].items():
                r = Adw.ActionRow(title=smeta["label"], subtitle=f"Zone: {smeta['zone']} • Apps: {', '.join(smeta['apps'])}")
                b = Gtk.Button(label="Sitzung starten", valign=Gtk.Align.CENTER)
                b.add_css_class("suggested-action")
                b.connect("clicked", lambda *_, k=sid: (restore_session(k, config_root, False), self.lbl.set_text(f"Sitzung '{k}' gestartet.")))
                r.add_suffix(b)
                grp_s.add(r)
            box.append(grp_s)

            grp_n = Adw.PreferencesGroup(title="Eigene Projekt-Sitzung anlegen")
            self.ent_name = Adw.EntryRow(title="Sitzungsname (z. B. Podcast-Schnitt)")
            self.ent_apps = Adw.EntryRow(title="Apps (kommagetrennt, z. B. ardour, kosmio-mixer --gui)")
            grp_n.add(self.ent_name)
            grp_n.add(self.ent_apps)
            box.append(grp_n)

            b_sv = Gtk.Button(label="Eigene Sitzung speichern")
            b_sv.connect("clicked", lambda *_: (save_session(self.ent_name.get_text().strip(), self.ent_name.get_text().strip(), "studio-focus", [a.strip() for a in self.ent_apps.get_text().split(",") if a.strip()], "work", config_root, False), self.lbl.set_text("Eigene Sitzung gespeichert.")))
            box.append(b_sv)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioWorkspacesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-workspaces", description="Kosmio OS Fenster-Zonen & Arbeitsflächen-Sitzungen")
    parser.add_argument("--config-dir", default=str(default_config_root()))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Aktive Fenster-Zone & gespeicherte Sitzungen anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_zn = sub.add_parser("apply-zone", help="Fenster-Kachelzone in COSMIC aktivieren")
    p_zn.add_argument("--zone", choices=list(ZONE_TEMPLATES.keys()), required=True)

    p_sv = sub.add_parser("save-session", help="Projekt-Sitzung speichern")
    p_sv.add_argument("--name", required=True)
    p_sv.add_argument("--label", default="")
    p_sv.add_argument("--zone", choices=list(ZONE_TEMPLATES.keys()), default="ultrawide-3col")
    p_sv.add_argument("--apps", required=True, help="Kommagetrennte App-Befehle")
    p_sv.add_argument("--scene", default="work")

    p_rs = sub.add_parser("restore", help="Gespeicherte Projekt-Sitzung wiederherstellen")
    p_rs.add_argument("--session", required=True)

    args = parser.parse_args(argv)
    cfg_root = Path(args.config_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(cfg_root)
        except Exception as exc:
            print(f"[Workspaces] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(cfg_root, False)

    if args.command in (None, "status"):
        return cmd_status(cfg_root, getattr(args, "json", False))
    if args.command == "apply-zone":
        return apply_zone(args.zone, cfg_root, args.dry_run)
    if args.command == "save-session":
        apps = [a.strip() for a in args.apps.split(",") if a.strip()]
        return save_session(args.name, args.label, args.zone, apps, args.scene, cfg_root, args.dry_run)
    if args.command == "restore":
        return restore_session(args.session, cfg_root, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

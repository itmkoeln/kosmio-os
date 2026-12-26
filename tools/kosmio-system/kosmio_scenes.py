#!/usr/bin/env python3
"""
Kosmio OS Szenen & 1-Klick-Fokus-Modi (kosmio-scenes)

Verbindet bestehende Kosmio-OS-Module zu umschaltbaren 1-Klick-Szenen (wie Apple Fokus-Modi):
  - `work`   (Arbeit):           Helles Theme, Balanced-Energieprofil, DND aus, optional Fokus-Timer
  - `gaming` (Gaming):           Dunkles Theme, Performance-Profil, EasyEffects `gaming-spatial`, DND an, Kosmio Arcade
  - `studio` (Studio/Aufnahme):  Dunkles Theme, Performance-Profil, Virtual Audio Cable A/B, RNNoise, Studio-Webcam, DND an
  - `travel` (Reise/Akku):       Energiespar-Profil (`power-saver`), DND aus, Nachtlicht optional
  - Plus beliebige benutzerdefinierte Szenen (`save-scene`) in `~/.config/kosmio/scenes.json` + GTK4-GUI
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

BUILTIN_SCENES: dict[str, dict[str, Any]] = {
    "work": {
        "title": "Arbeit & Fokus",
        "description": "Klares Light-Theme, Balanced-Energieprofil, DND aus & Fokus-Bereitschaft",
        "theme": "macos",
        "theme_mode": "light",
        "power_profile": "balanced",
        "dnd": False,
        "dsp_preset": None,
        "rnnoise": False,
        "vac_presets": False,
        "launch_apps": [],
    },
    "gaming": {
        "title": "Gaming & Performance",
        "description": "Dark-Theme, Performance-Profil, Spatial-Audio-DSP, Nicht-Stören & Kosmio Arcade",
        "theme": "win11",
        "theme_mode": "dark",
        "power_profile": "performance",
        "dnd": True,
        "dsp_preset": "gaming-spatial",
        "rnnoise": False,
        "vac_presets": False,
        "launch_apps": ["kosmio-arcade"],
    },
    "studio": {
        "title": "Studio & Aufnahme",
        "description": "Dark-Theme, Performance, Virtual Audio Cable A/B, RNNoise KI-Mikrofon, Studio-Webcam & DND",
        "theme": "macos",
        "theme_mode": "dark",
        "power_profile": "performance",
        "dnd": True,
        "dsp_preset": None,
        "rnnoise": True,
        "vac_presets": True,
        "launch_apps": ["obs"],
    },
    "travel": {
        "title": "Reise & Akku-Sparen",
        "description": "Maximaler Akku-Schutz (power-saver), Dark-Theme & ruhige Benachrichtigungen",
        "theme": "macos",
        "theme_mode": "dark",
        "power_profile": "power-saver",
        "dnd": False,
        "dsp_preset": "laptop-boost",
        "rnnoise": False,
        "vac_presets": False,
        "launch_apps": [],
    },
}


def scenes_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "scenes.json"


def load_store(home: Path | None = None) -> dict[str, Any]:
    p = scenes_file(home)
    data: dict[str, Any] = {"active_scene": None, "last_activated_at": None, "custom_scenes": {}}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            data["active_scene"] = raw.get("active_scene")
            data["last_activated_at"] = raw.get("last_activated_at")
            data["custom_scenes"] = dict(raw.get("custom_scenes", {}))
        except Exception:
            pass
    return data


def save_store(store: dict[str, Any], home: Path | None = None) -> None:
    p = scenes_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(store, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def all_scenes(home: Path | None = None) -> dict[str, dict[str, Any]]:
    store = load_store(home)
    merged = {k: {**v, "builtin": True} for k, v in BUILTIN_SCENES.items()}
    for k, v in store["custom_scenes"].items():
        merged[k] = {**v, "builtin": False}
    return merged


def build_scene_commands(scene: dict[str, Any]) -> list[list[str]]:
    cmds: list[list[str]] = []
    if scene.get("theme"):
        cmds.append(["kosmio-theme", "apply", str(scene["theme"]), "--mode", str(scene.get("theme_mode", "dark"))])
    if scene.get("power_profile"):
        cmds.append(["powerprofilesctl", "set", str(scene["power_profile"])])
    if scene.get("dsp_preset"):
        cmds.append(["kosmio-dsp", "apply-preset", "--preset", str(scene["dsp_preset"])])
    if scene.get("vac_presets"):
        cmds.append(["kosmio-audio-cable", "presets"])
    if scene.get("rnnoise"):
        cmds.append(["kosmio-rnnoise", "enable", "--vad", "50"])
    if scene.get("dnd"):
        cmds.append(["kosmio-focus", "start", "--minutes", "60", "--label", str(scene.get("title", "Szene"))])
    return cmds


def cmd_activate(scene_id: str, launch_apps: bool, dry_run: bool, home: Path | None) -> int:
    scenes = all_scenes(home)
    if scene_id not in scenes:
        print(f"[FEHLER] Szene '{scene_id}' nicht gefunden (verfügbar: {', '.join(scenes.keys())}).", file=sys.stderr)
        return 1
    sc = scenes[scene_id]
    cmds = build_scene_commands(sc)
    print(f"[Scenes] Aktiviere Szene '{scene_id}' — {sc['title']}")
    for c in cmds:
        print(f"  -> $ {' '.join(c)}")
        if not dry_run and shutil.which(c[0]):
            subprocess.run(c, check=False)

    if launch_apps:
        for app in sc.get("launch_apps", []):
            print(f"  -> App starten: {app}")
            if not dry_run and shutil.which(app):
                subprocess.Popen([app], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    if not dry_run:
        store = load_store(home)
        store["active_scene"] = scene_id
        store["last_activated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        save_store(store, home)
    return 0


def cmd_save_scene(
    scene_id: str,
    title: str,
    theme: str,
    theme_mode: str,
    power_profile: str,
    dnd: bool,
    dsp_preset: str | None,
    rnnoise: bool,
    vac_presets: bool,
    apps: list[str],
    home: Path | None,
) -> int:
    slug = re.sub(r"[^a-z0-9_-]+", "-", scene_id.strip().lower()).strip("-") or "custom"
    store = load_store(home)
    store["custom_scenes"][slug] = {
        "title": title.strip() or slug.title(),
        "description": f"Eigene Szene ({theme}/{theme_mode}, {power_profile})",
        "theme": theme,
        "theme_mode": theme_mode,
        "power_profile": power_profile,
        "dnd": bool(dnd),
        "dsp_preset": dsp_preset,
        "rnnoise": bool(rnnoise),
        "vac_presets": bool(vac_presets),
        "launch_apps": [a.strip() for a in apps if a.strip()],
    }
    save_store(store, home)
    print(f"[Scenes] Benutzerdefinierte Szene gespeichert: '{slug}' ({store['custom_scenes'][slug]['title']})")
    return 0


def cmd_status(as_json: bool, home: Path | None) -> int:
    store = load_store(home)
    scenes = all_scenes(home)
    payload = {
        "tool": "Kosmio OS Szenen & 1-Klick-Fokus-Modi",
        "active_scene": store["active_scene"],
        "last_activated_at": store["last_activated_at"],
        "scene_count": len(scenes),
        "scenes": scenes,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Szenen & 1-Klick-Fokus-Modi ===")
    print(f"Aktive Szene : {store['active_scene'] or 'Keine'} (Stand: {store['last_activated_at'] or '—'})")
    for k, v in scenes.items():
        mark = "●" if k == store["active_scene"] else "○"
        print(f"  {mark} [{k:<8}] {v['title']} — {v['description']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioScenesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Scenes")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Szenen & 1-Klick-Fokus-Modi")
            win.set_default_size(840, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Szenen", subtitle="Arbeit • Gaming • Studio/Aufnahme • Reise/Akku • Eigene 1-Klick-Workflows"))
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            self.chk_apps = Gtk.CheckButton(label="Zugehörige Szenen-Apps beim Umschalten automatisch starten", active=True)
            box.append(self.chk_apps)

            grp = Adw.PreferencesGroup(title="Verfügbare 1-Klick-Szenen")
            for sid, meta in all_scenes().items():
                r = Adw.ActionRow(title=meta["title"], subtitle=meta["description"])
                b = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                b.add_css_class("suggested-action")
                b.connect("clicked", lambda _b, _s=sid: self._activate(_s))
                r.add_suffix(b)
                grp.add(r)
            box.append(grp)

            self.lbl = Gtk.Label(label="Bereit — wähle eine Szene mit einem Klick.", xalign=0.0)
            box.append(self.lbl)
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _activate(self, sid: str) -> None:
            cmd_activate(sid, self.chk_apps.get_active(), False, None)
            self.lbl.set_text(f"Szene '{sid}' aktiviert!")

    return int(KosmioScenesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-scenes", description="Kosmio OS Szenen & 1-Klick-Fokus-Modi")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Alle Szenen & aktive Szene anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_ac = sub.add_parser("activate", help="Szene mit einem Klick aktivieren")
    p_ac.add_argument("--scene", required=True)
    p_ac.add_argument("--no-apps", action="store_true")
    p_ac.add_argument("--home", type=Path, default=None)

    p_sv = sub.add_parser("save-scene", help="Eigene Szene speichern")
    p_sv.add_argument("--id", required=True)
    p_sv.add_argument("--title", required=True)
    p_sv.add_argument("--theme", default="macos")
    p_sv.add_argument("--theme-mode", choices=["light", "dark"], default="dark")
    p_sv.add_argument("--power", choices=["power-saver", "balanced", "performance"], default="balanced")
    p_sv.add_argument("--dnd", action="store_true")
    p_sv.add_argument("--dsp", default=None)
    p_sv.add_argument("--rnnoise", action="store_true")
    p_sv.add_argument("--vac", action="store_true")
    p_sv.add_argument("--app", action="append", default=[])
    p_sv.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Scenes] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, None)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "activate":
        return cmd_activate(args.scene, not args.no_apps, args.dry_run, args.home)
    if args.command == "save-scene":
        return cmd_save_scene(args.id, args.title, args.theme, args.theme_mode, args.power, args.dnd, args.dsp, args.rnnoise, args.vac, args.app, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

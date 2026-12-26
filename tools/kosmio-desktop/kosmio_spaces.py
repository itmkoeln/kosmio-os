#!/usr/bin/env python3
"""
Kosmio Spaces — Saubere Lebenswelten-Trennung (Privat, Homeoffice, Livestream)
Copyright © 2026 Thomas Müller (itm)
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

DEFAULT_SPACES: dict[str, dict[str, Any]] = {
    "privat": {
        "id": "privat",
        "title": "Privat",
        "icon": "user-home-symbolic",
        "desc": "Entspannter Alltags-Desktop, privates Vivaldi-Profil, normale Benachrichtigungen.",
        "vivaldi_profile": "Default",
        "dnd": False,
        "clear_clipboard": True,
        "wallpaper": "",
        "audio_profile": "default",
        "camera_preset": "natural",
        "apps": ["vivaldi-stable"],
    },
    "homeoffice": {
        "id": "homeoffice",
        "title": "Homeoffice & Fokus",
        "icon": "x-office-calendar-symbolic",
        "desc": "Arbeits-Browser-Profil, Nicht-Stören für Chat-Popups, Studio-Webcam & saubere Zwischenablage.",
        "vivaldi_profile": "Work",
        "dnd": True,
        "clear_clipboard": True,
        "wallpaper": "",
        "audio_profile": "meeting-headset",
        "camera_preset": "studio",
        "apps": ["vivaldi-stable", "thunderbird"],
    },
    "livestream": {
        "id": "livestream",
        "title": "Livestream & Aufnahme",
        "icon": "camera-video-symbolic",
        "desc": "Striktes DND (keine privaten Popups!), Zwischenablage gelöscht, Streaming-Profil & RNNoise-Mikro.",
        "vivaldi_profile": "Stream",
        "dnd": True,
        "clear_clipboard": True,
        "wallpaper": "",
        "audio_profile": "streaming-studio",
        "camera_preset": "studio",
        "apps": ["obs"],
    },
}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", value.strip().lower()).strip("-")
    return slug or "space"


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit
    return home / ".config" / "kosmio" / "spaces.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("spaces"), dict):
                return data
        except Exception:
            pass
    return {
        "version": 1,
        "active_space": "privat",
        "last_switch": None,
        "clipboard_cleared_count": 0,
        "spaces": {k: dict(v) for k, v in DEFAULT_SPACES.items()},
        "history": [],
    }


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _run_optional(cmd: list[str], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"cmd": cmd, "status": "dry-run"}
    exe = shutil.which(cmd[0])
    if not exe:
        return {"cmd": cmd, "status": "skipped-not-installed"}
    try:
        proc = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, check=False, timeout=15)
        return {"cmd": cmd, "status": "ok" if proc.returncode == 0 else f"rc={proc.returncode}"}
    except Exception as exc:
        return {"cmd": cmd, "status": f"error:{exc}"}


def clear_clipboard(dry_run: bool) -> list[dict[str, Any]]:
    actions = [
        _run_optional(["wl-copy", "--clear"], dry_run),
        _run_optional(["cliphist", "wipe"], dry_run),
    ]
    return actions


def write_browser_launcher(home: Path, space: dict[str, Any]) -> Path:
    launcher_dir = home / ".local" / "share" / "kosmio" / "spaces"
    launcher_dir.mkdir(parents=True, exist_ok=True)
    profile = str(space.get("vivaldi_profile") or "Default")
    script = launcher_dir / f"launch-browser-{space['id']}.sh"
    body = (
        "#!/usr/bin/env bash\n"
        f"# Kosmio Space Browser-Starter ({space['title']})\n"
        f'exec vivaldi-stable --profile-directory="{profile}" "$@"\n'
    )
    script.write_text(body, encoding="utf-8", newline="\n")
    try:
        os.chmod(script, 0o755)
    except OSError:
        pass
    return script


def switch_space(home: Path, explicit: Path | None, space_id: str, dry_run: bool) -> dict[str, Any]:
    state = load_state(home, explicit)
    spaces = state["spaces"]
    key = _slugify(space_id)
    if key not in spaces:
        raise ValueError(f"Unbekannter Space: '{space_id}'. Verfügbar: {', '.join(sorted(spaces))}")

    space = spaces[key]
    steps: list[dict[str, Any]] = []

    if space.get("clear_clipboard", True):
        steps.extend(clear_clipboard(dry_run))
        state["clipboard_cleared_count"] = int(state.get("clipboard_cleared_count", 0)) + 1

    dnd_arg = "on" if space.get("dnd") else "off"
    steps.append(_run_optional(["kosmio-notify", "dnd", "--state", dnd_arg], dry_run))

    wallpaper = str(space.get("wallpaper") or "").strip()
    if wallpaper:
        steps.append(_run_optional(["kosmio-wallpaper", "set", "--file", wallpaper], dry_run))

    audio_prof = str(space.get("audio_profile") or "").strip()
    if audio_prof and audio_prof != "default":
        steps.append(_run_optional(["kosmio-mixer", "apply-profile", "--name", audio_prof], dry_run))

    cam_preset = str(space.get("camera_preset") or "").strip()
    if cam_preset and cam_preset != "natural":
        steps.append(_run_optional(["kosmio-camera-pro", "apply-profile", "--preset", cam_preset], dry_run))

    launcher = write_browser_launcher(home, space)
    active_env = home / ".config" / "kosmio" / "active-space.env"
    active_env.parent.mkdir(parents=True, exist_ok=True)
    active_env.write_text(
        f"KOSMIO_SPACE_ID={space['id']}\n"
        f"KOSMIO_SPACE_TITLE={space['title']}\n"
        f"KOSMIO_SPACE_VIVALDI_PROFILE={space.get('vivaldi_profile', 'Default')}\n"
        f"KOSMIO_SPACE_DND={'1' if space.get('dnd') else '0'}\n",
        encoding="utf-8",
        newline="\n",
    )

    state["active_space"] = key
    state["last_switch"] = _now_iso()
    history = list(state.get("history", []))
    history.append({"space": key, "at": state["last_switch"], "dry_run": dry_run})
    state["history"] = history[-25:]
    saved = save_state(home, explicit, state)

    return {
        "active_space": key,
        "title": space["title"],
        "dnd": bool(space.get("dnd")),
        "vivaldi_profile": space.get("vivaldi_profile", "Default"),
        "browser_launcher": str(launcher),
        "state_file": str(saved),
        "steps": steps,
    }


def create_space(
    home: Path,
    explicit: Path | None,
    space_id: str,
    title: str,
    vivaldi_profile: str,
    dnd: bool,
    clear_clip: bool,
    wallpaper: str,
    audio_profile: str,
    apps_csv: str,
) -> dict[str, Any]:
    state = load_state(home, explicit)
    key = _slugify(space_id)
    apps = [a.strip() for a in apps_csv.split(",") if a.strip()]
    entry = {
        "id": key,
        "title": title.strip() or key.title(),
        "icon": "preferences-desktop-workspaces-symbolic",
        "desc": f"Benutzerdefinierte Lebenswelt '{title.strip() or key}'.",
        "vivaldi_profile": vivaldi_profile.strip() or key.title(),
        "dnd": bool(dnd),
        "clear_clipboard": bool(clear_clip),
        "wallpaper": wallpaper.strip(),
        "audio_profile": audio_profile.strip() or "default",
        "camera_preset": "studio" if dnd else "natural",
        "apps": apps,
    }
    state["spaces"][key] = entry
    saved = save_state(home, explicit, state)
    return {"created": entry, "state_file": str(saved)}


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Spaces] GTK4/Libadwaita nicht verfügbar ({exc}) — nutze CLI-Status.", file=sys.stderr)
        print(json.dumps(load_state(home, explicit), indent=2, ensure_ascii=False))
        return 0

    class KosmioSpacesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Spaces")
            self.status_lbl: Any = None

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Spaces — Lebenswelten-Trennung")
            win.set_default_size(760, 560)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Spaces",
                    subtitle="Privat • Homeoffice • Livestream — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            state = load_state(home, explicit)
            self.status_lbl = Gtk.Label(
                label=f"Aktive Lebenswelt: {state['spaces'].get(state['active_space'], {}).get('title', state['active_space'])}",
                xalign=0,
            )
            self.status_lbl.add_css_class("title-3")
            box.append(self.status_lbl)

            grp = Adw.PreferencesGroup(
                title="Lebenswelten (1-Klick-Umschaltung)",
                description="Schaltet Browser-Profil, Nicht-Stören, Zwischenablage-Reset, Audio & Webcam synchron um.",
            )
            for sid, sp in state["spaces"].items():
                row = Adw.ActionRow(
                    title=sp["title"],
                    subtitle=f"{sp.get('desc', '')}  [Vivaldi: {sp.get('vivaldi_profile', 'Default')} | DND: {'An' if sp.get('dnd') else 'Aus'}]",
                )
                btn = Gtk.Button(label="Aktivieren")
                btn.set_valign(Gtk.Align.CENTER)
                if sid == state["active_space"]:
                    btn.add_css_class("suggested-action")
                btn.connect("clicked", self._on_switch, sid)
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            clip_btn = Gtk.Button(label="Zwischenablage & Verlauf jetzt leeren")
            clip_btn.connect("clicked", self._on_clear_clip)
            box.append(clip_btn)

            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _on_switch(self, _btn: Any, sid: str) -> None:
            res = switch_space(home, explicit, sid, dry_run)
            if self.status_lbl is not None:
                self.status_lbl.set_text(
                    f"Aktive Lebenswelt: {res['title']} (Vivaldi: {res['vivaldi_profile']} • DND: {'An' if res['dnd'] else 'Aus'})"
                )

        def _on_clear_clip(self, _btn: Any) -> None:
            clear_clipboard(dry_run)
            if self.status_lbl is not None:
                self.status_lbl.set_text("Zwischenablage & Cliphist-Verlauf wurden geleert.")

    app = KosmioSpacesApp()
    return int(app.run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kosmio-spaces",
        description="Kosmio Spaces — Saubere Lebenswelten-Trennung auf demselben Benutzerkonto",
    )
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis für Profile & Konfiguration")
    p.add_argument("--state-file", type=Path, default=None, help="Pfad zur Spaces-Zustandsdatei (JSON)")
    p.add_argument("--dry-run", action="store_true", help="Führt externe Systembefehle nur als Simulation aus")
    p.add_argument("--gui", action="store_true", help="Startet die GTK4/Libadwaita-Oberfläche")

    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt aktiven Space und Lebenswelten-Status")
    st.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    ls = sub.add_parser("list", help="Listet alle verfügbaren Spaces auf")
    ls.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    sw = sub.add_parser("switch", help="Wechselt per 1 Klick in eine Lebenswelt")
    sw.add_argument("--id", required=True, help="Space-ID (z. B. privat, homeoffice, livestream)")
    sw.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    cr = sub.add_parser("create", help="Erstellt eine eigene Lebenswelt")
    cr.add_argument("--id", required=True, help="Kurz-ID (z. B. studium)")
    cr.add_argument("--title", required=True, help="Anzeigename")
    cr.add_argument("--vivaldi-profile", default="", help="Vivaldi-Profilname")
    cr.add_argument("--dnd", choices=("on", "off"), default="off", help="Nicht-Stören aktivieren")
    cr.add_argument("--no-clear-clipboard", action="store_true", help="Zwischenablage beim Wechsel behalten")
    cr.add_argument("--wallpaper", default="", help="Optionaler Pfad zu einem Space-Wallpaper")
    cr.add_argument("--audio-profile", default="default", help="Optionales kosmio-mixer Audio-Profil")
    cr.add_argument("--apps", default="", help="Kommagetrennte Liste bevorzugter Apps")
    cr.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    rc = sub.add_parser("reset-clipboard", help="Leert Zwischenablage und Verlauf sofort")
    rc.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui or not args.cmd:
        if args.gui:
            return launch_gui(args.home, args.state_file, args.dry_run)
        state = load_state(args.home, args.state_file)
        print(f"Kosmio Spaces — Aktive Lebenswelt: {state['active_space']} ({len(state['spaces'])} Profile)")
        return 0

    if args.cmd == "status":
        state = load_state(args.home, args.state_file)
        payload = {
            "active_space": state["active_space"],
            "active_title": state["spaces"].get(state["active_space"], {}).get("title", state["active_space"]),
            "spaces_count": len(state["spaces"]),
            "last_switch": state.get("last_switch"),
            "clipboard_cleared_count": state.get("clipboard_cleared_count", 0),
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        if args.as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"[Spaces] Aktiv: {payload['active_title']} ({payload['active_space']}) | Profile: {payload['spaces_count']}")
        return 0

    if args.cmd == "list":
        state = load_state(args.home, args.state_file)
        items = list(state["spaces"].values())
        if args.as_json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        else:
            for item in items:
                mark = "*" if item["id"] == state["active_space"] else " "
                print(f" {mark} {item['id']:<14} {item['title']} (Vivaldi: {item.get('vivaldi_profile', 'Default')})")
        return 0

    if args.cmd == "switch":
        res = switch_space(args.home, args.state_file, args.id, args.dry_run)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Spaces] Gewechselt zu '{res['title']}' (Vivaldi: {res['vivaldi_profile']}, DND: {'An' if res['dnd'] else 'Aus'})")
        return 0

    if args.cmd == "create":
        res = create_space(
            args.home,
            args.state_file,
            args.id,
            args.title,
            args.vivaldi_profile,
            args.dnd == "on",
            not args.no_clear_clipboard,
            args.wallpaper,
            args.audio_profile,
            args.apps,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Spaces] Lebenswelt '{res['created']['title']}' ({res['created']['id']}) gespeichert.")
        return 0

    if args.cmd == "reset-clipboard":
        res = {"actions": clear_clipboard(args.dry_run)}
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print("[Spaces] Zwischenablage & Verlauf bereinigt.")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

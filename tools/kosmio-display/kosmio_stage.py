#!/usr/bin/env python3
"""
Kosmio Stage — Zwei-Bildschirm-Präsentations- & Vortrags-Regie (Notizen, Countdown, Cues, Beamer-Schutz)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / "stage.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "version": 1,
        "live": False,
        "presenter_output": "eDP-1",
        "audience_output": "HDMI-A-1",
        "duration_minutes": 30,
        "current_cue": 0,
        "cues": [
            {"title": "Begrüßung & Agenda", "duration_sec": 180, "notes": "Publikum begrüßen, Ziel des Vortrags nennen.", "media": ""},
            {"title": "Live-Demo", "duration_sec": 600, "notes": "Auf Beamer umschalten, keine Popups aktiv.", "media": ""},
            {"title": "Zusammenfassung & Q&A", "duration_sec": 300, "notes": "Kontaktfolie stehen lassen.", "media": ""},
        ],
        "updated_at": None,
    }


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _run_opt(cmd: list[str], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"cmd": cmd, "status": "dry-run"}
    exe = shutil.which(cmd[0])
    if not exe:
        return {"cmd": cmd, "status": "skipped-not-installed"}
    proc = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, check=False)
    return {"cmd": cmd, "status": "ok" if proc.returncode == 0 else f"rc={proc.returncode}"}


def toggle_stage(
    home: Path,
    explicit: Path | None,
    live: bool,
    presenter_output: str | None,
    audience_output: str | None,
    duration_minutes: int | None,
    dry_run: bool,
) -> dict[str, Any]:
    state = load_state(home, explicit)
    if presenter_output:
        state["presenter_output"] = presenter_output
    if audience_output:
        state["audience_output"] = audience_output
    if duration_minutes is not None:
        state["duration_minutes"] = max(1, int(duration_minutes))
    state["live"] = live
    dnd = "on" if live else "off"
    pres = "on" if live else "off"
    steps = [
        _run_opt(["kosmio-notify", "dnd", "--state", dnd], dry_run),
        _run_opt(["kosmio-dock-display", "presentation", "--state", pres], dry_run),
    ]
    saved = save_state(home, explicit, state)
    return {
        "live": live,
        "presenter_output": state["presenter_output"],
        "audience_output": state["audience_output"],
        "duration_minutes": state["duration_minutes"],
        "steps": steps,
        "state_file": str(saved),
    }


def add_cue(home: Path, explicit: Path | None, title: str, duration_sec: int, notes: str, media: str) -> dict[str, Any]:
    state = load_state(home, explicit)
    cue = {"title": title.strip(), "duration_sec": max(5, int(duration_sec)), "notes": notes.strip(), "media": media.strip()}
    state.setdefault("cues", []).append(cue)
    saved = save_state(home, explicit, state)
    return {"added": cue, "total_cues": len(state["cues"]), "state_file": str(saved)}


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Stage] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioStageApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Stage")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Stage — Vortrags- & Präsentations-Regie")
            win.set_default_size(820, 580)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Stage",
                    subtitle="Referenten-Ansicht • Countdown • Störungsfreier Beamer — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)
            st = load_state(home, explicit)
            status_lbl = Gtk.Label(
                label=f"Regie: {'LIVE (Beamer geschützt)' if st['live'] else 'Bereit'} | Referent: {st['presenter_output']} -> Beamer: {st['audience_output']} | Dauer: {st['duration_minutes']} Min.",
                xalign=0,
            )
            status_lbl.add_css_class("title-4")
            box.append(status_lbl)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            start_btn = Gtk.Button(label="Vortrag LIVE schalten (DND + Beamer-Schutz)")
            start_btn.add_css_class("suggested-action")
            stop_btn = Gtk.Button(label="Vortrag beenden")
            start_btn.connect("clicked", lambda _b: self._set_live(status_lbl, True))
            stop_btn.connect("clicked", lambda _b: self._set_live(status_lbl, False))
            btn_row.append(start_btn)
            btn_row.append(stop_btn)
            box.append(btn_row)

            grp = Adw.PreferencesGroup(title=f"Ablauf & Referenten-Cues ({len(st.get('cues', []))})")
            for idx, cue in enumerate(st.get("cues", []), start=1):
                grp.add(Adw.ActionRow(title=f"{idx}. {cue['title']} ({cue['duration_sec']}s)", subtitle=cue.get("notes", "")))
            box.append(grp)

            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _set_live(self, lbl: Any, live: bool) -> None:
            res = toggle_stage(home, explicit, live, None, None, None, dry_run)
            lbl.set_text(
                f"Regie: {'LIVE (Beamer geschützt)' if res['live'] else 'Beendet'} | Referent: {res['presenter_output']} -> Beamer: {res['audience_output']}"
            )

    return int(KosmioStageApp().run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kosmio-stage", description="Kosmio Stage — Zwei-Bildschirm-Präsentations- & Vortrags-Regie")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--state-file", type=Path, default=None, help="Pfad zur Stage-Konfiguration")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Systemaktionen")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4 Regie-Oberfläche")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt Regie-Status, Monitore & Cues")
    st.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    go = sub.add_parser("start", help="Schaltet Vortrags-Regie live (DND + Standby-Sperre)")
    go.add_argument("--presenter", default=None, help="Referenten-Monitor (z. B. eDP-1)")
    go.add_argument("--audience", default=None, help="Beamer/TV-Monitor (z. B. HDMI-A-1)")
    go.add_argument("--minutes", type=int, default=None, help="Vortragsdauer in Minuten")
    go.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    sp = sub.add_parser("stop", help="Beendet Vortrags-Regie & hebt Beamer-Sperre auf")
    sp.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ac = sub.add_parser("add-cue", help="Fügt eine Folie/Video-Cue mit Notizen & Zeit hinzu")
    ac.add_argument("--title", required=True, help="Titel des Abschnitts")
    ac.add_argument("--seconds", type=int, default=180, help="Geplante Dauer in Sekunden")
    ac.add_argument("--notes", default="", help="Referenten-Notizen")
    ac.add_argument("--media", default="", help="Optionaler Pfad zu Video/Folie")
    ac.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.state_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.state_file)
        st["copyright"] = "Copyright © 2026 Thomas Müller (itm)"
        if getattr(args, "as_json", False):
            print(json.dumps(st, indent=2, ensure_ascii=False))
        else:
            print(f"[Stage] Live={st['live']} | {st['presenter_output']} -> {st['audience_output']} | Cues={len(st.get('cues', []))}")
        return 0
    if args.cmd == "start":
        res = toggle_stage(args.home, args.state_file, True, args.presenter, args.audience, args.minutes, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Stage] LIVE ({res['presenter_output']} -> {res['audience_output']})")
        return 0
    if args.cmd == "stop":
        res = toggle_stage(args.home, args.state_file, False, None, None, None, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else "[Stage] Vortrags-Regie beendet.")
        return 0
    if args.cmd == "add-cue":
        res = add_cue(args.home, args.state_file, args.title, args.seconds, args.notes, args.media)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Stage] Cue hinzugefügt (Gesamt: {res['total_cues']}).")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

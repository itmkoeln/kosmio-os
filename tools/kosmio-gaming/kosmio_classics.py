#!/usr/bin/env python3
"""
Kosmio OS Klassische Offline-Pausenspiele (kosmio-classics)

Zeitlose, 100 % werbefreie & offline spielbare Desktop-Klassiker:
  - AisleRiot (`sol`): 80+ Solitär- & Patience-Varianten (Klondike, FreeCell, Spider...)
  - GNOME Chess + GNU Chess (`gnome-chess`): Schach gegen lokale KI-Engine
  - GNOME Sudoku (`gnome-sudoku`): Klassisches Zahlenrätsel in 4 Schwierigkeitsgraden
  - GNOME Mines (`gnome-mines`): Klassisches Minesweeper
  - GNOME Mahjongg (`gnome-mahjongg`): Klassisches Solitär-Mahjongg
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Any

CLASSIC_GAMES: dict[str, dict[str, str]] = {
    "solitaire": {
        "label": "Solitär & FreeCell (AisleRiot)",
        "binary": "sol",
        "desc": "80+ klassische Kartenspiele (Klondike, FreeCell, Spider, TriPeaks)",
    },
    "chess": {
        "label": "Schach (GNOME Chess + GNU Chess)",
        "binary": "gnome-chess",
        "desc": "Klassisches Schach gegen lokale GNU-Chess-KI — 100 % offline",
    },
    "sudoku": {
        "label": "Sudoku (GNOME Sudoku)",
        "binary": "gnome-sudoku",
        "desc": "Zahlenrätsel in 4 Schwierigkeitsgraden inkl. Notiz-Modus",
    },
    "mines": {
        "label": "Minesweeper (GNOME Mines)",
        "binary": "gnome-mines",
        "desc": "Der zeitlose Klassiker zum schnellen Abschalten",
    },
    "mahjongg": {
        "label": "Mahjongg (GNOME Mahjongg)",
        "binary": "gnome-mahjongg",
        "desc": "Klassisches Steine-Paare-Puzzle mit mehreren Brett-Layouts",
    },
}


def cmd_status(as_json: bool) -> int:
    installed = {k: bool(shutil.which(v["binary"])) for k, v in CLASSIC_GAMES.items()}
    payload: dict[str, Any] = {
        "tool": "Kosmio Klassische Offline-Pausenspiele",
        "games": installed,
        "gnuchess_engine": bool(shutil.which("gnuchess")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Klassische Offline-Pausenspiele ===")
    for k, meta in CLASSIC_GAMES.items():
        print(f"{meta['label']:<36}: {'OK' if installed[k] else 'Im ISO enthalten'}")
    print(f"{'GNU Chess KI-Engine':<36}: {'OK' if payload['gnuchess_engine'] else 'Im ISO enthalten'}")
    return 0


def cmd_launch(game: str, dry_run: bool) -> int:
    meta = CLASSIC_GAMES[game]
    binary = meta["binary"]
    print(f"[Classics] Starte {meta['label']} ({binary})...")
    if dry_run:
        return 0
    exe = shutil.which(binary)
    if not exe:
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioClassicsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Classics")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Klassische Offline-Pausenspiele")
            win.set_default_size(760, 500)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Classic Games",
                    subtitle="Solitär • Schach • Sudoku • Minesweeper • Mahjongg — 100 % offline & werbefrei",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Klassiker starten")
            for k, meta in CLASSIC_GAMES.items():
                row = Adw.ActionRow(title=meta["label"], subtitle=meta["desc"])
                btn = Gtk.Button(label="Spielen", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, g=k: cmd_launch(g, False))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioClassicsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-classics",
        description="Kosmio OS Klassische Offline-Pausenspiele (Solitär, Schach, Sudoku, Minesweeper, Mahjongg)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Classic-Games-Hub öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Verfügbare Offline-Klassiker anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="Ein klassisches Pausenspiel direkt starten")
    p_ln.add_argument("--game", choices=list(CLASSIC_GAMES.keys()), required=True)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Classics] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.game, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

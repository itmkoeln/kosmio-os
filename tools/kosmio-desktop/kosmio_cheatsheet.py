#!/usr/bin/env python3
"""
Kosmio OS 1-Tasten-Spickzettel für Windows- & macOS-Umsteiger (kosmio-cheatsheet)
Copyright © 2026 Thomas Müller (itm)

Per Super + F1 sofort erreichbarer GTK4/Libadwaita- & Terminal-Spickzettel:
  - Direkter Vergleich: Windows -> macOS -> Kosmio OS (COSMIC Wayland)
  - Alle Kosmio Spezial-Hotkeys, Umsteiger-App-Äquivalente, 1-Wort-Terminal (`kosmio`) & 1-Klick-Notfall-Heiler
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path
from typing import Any

CHEATSHEET_SECTIONS: list[dict[str, Any]] = [
    {
        "id": "kosmio-hotkeys",
        "title": "Kosmio OS Spezial-Hotkeys",
        "entries": [
            {"action": "Dieser Umsteiger-Spickzettel", "windows": "—", "macos": "—", "kosmio": "Super + F1"},
            {"action": "Kosmio Control Center (KCC)", "windows": "Win + I", "macos": "Cmd + ,", "kosmio": "Super + Shift + K"},
            {"action": "Zwischenablage-Verlauf (cliphist)", "windows": "Win + V", "macos": "Drittanbieter", "kosmio": "Super + V"},
            {"action": "Screenshot-OCR (Text kopieren)", "windows": "Win + Shift + T", "macos": "Live Text", "kosmio": "Super + Shift + O"},
            {"action": "Virtual Audio Cable Studio", "windows": "VoiceMeeter", "macos": "BlackHole", "kosmio": "Super + Shift + A"},
            {"action": "Spurloser Sandbox-Browser", "windows": "InPrivate", "macos": "Privat-Fenster", "kosmio": "Super + Shift + S"},
        ],
    },
    {
        "id": "window-management",
        "title": "Fenster, Suche & Arbeitsflächen (COSMIC Wayland)",
        "entries": [
            {"action": "App-Starter / Schnellsuche", "windows": "Win", "macos": "Cmd + Leertaste", "kosmio": "Super (oder GirAncora)"},
            {"action": "Zwischen offenen Fenstern wechseln", "windows": "Alt + Tab", "macos": "Cmd + Tab", "kosmio": "Alt + Tab / Super + Tab"},
            {"action": "Fenster links / rechts andocken", "windows": "Win + ← / →", "macos": "Magnet / Tile", "kosmio": "Super + ← / → (Auto-Tile)"},
            {"action": "Fenster schließen", "windows": "Alt + F4", "macos": "Cmd + Q", "kosmio": "Super + Q / Alt + F4"},
            {"action": "Bildschirm sperren", "windows": "Win + L", "macos": "Ctrl + Cmd + Q", "kosmio": "Super + Escape"},
            {"action": "Arbeitsfläche wechseln", "windows": "Ctrl + Win + ←/→", "macos": "Ctrl + ←/→", "kosmio": "Super + ↑ / ↓"},
            {"action": "Terminal öffnen", "windows": "Win + X → Terminal", "macos": "Spotlight → Terminal", "kosmio": "Super + T"},
        ],
    },
    {
        "id": "switcher-apps",
        "title": "Programm-Äquivalente für Umsteiger",
        "entries": [
            {"action": "Dateimanager", "windows": "Explorer", "macos": "Finder", "kosmio": "COSMIC Dateien (cosmic-files)"},
            {"action": "Einstellungen & System-Hub", "windows": "Systemsteuerung", "macos": "Systemeinstellungen", "kosmio": "Kosmio Control Center (kosmio kcc)"},
            {"action": "Bildbetrachter (inkl. RAW/PSD)", "windows": "Fotos", "macos": "Vorschau", "kosmio": "LuxoraView (v1.33.0)"},
            {"action": "Schnell-Starter / Dock", "windows": "Startmenü / Taskleiste", "macos": "Dock / Launchpad", "kosmio": "GirAncora (v1.23.0) + COSMIC Panel"},
            {"action": "Office (1:1 Calibri/Cambria-Metrik)", "windows": "Microsoft 365", "macos": "Pages / Numbers", "kosmio": "LibreOffice (Carlito/Caladea 1:1)"},
            {"action": "App-Store (6 Paketwelten)", "windows": "Microsoft Store / winget", "macos": "App Store / Homebrew", "kosmio": "Kosmio Store (Arch/Flatpak/Snap/AppImage/deb/rpm)"},
            {"action": "Task-Manager & Ressourcen", "windows": "Strg + Shift + Esc", "macos": "Aktivitätsanzeige", "kosmio": "Systemmonitor / kosmio appwatch"},
        ],
    },
    {
        "id": "one-word-cli",
        "title": "1-Wort-Terminal & 1-Klick-Notfall-Heiler",
        "entries": [
            {"action": "Alle 250+ Kosmio-Tools durchsuchen", "windows": "—", "macos": "—", "kosmio": "kosmio search <begriff>"},
            {"action": "Kein Ton / BT-Blechdosen-Audio", "windows": "Sound-Problembehandlung", "macos": "CoreAudio Reset", "kosmio": "kosmio heal (kosmio-mixer heal)"},
            {"action": "Display-Skalierung Notfall-Reset", "windows": "Anzeigeeinstellungen", "macos": "Displays", "kosmio": "kosmio hidpi reset"},
            {"action": "WLAN / Bluetooth nach Standby tot", "windows": "Netzwerk zurücksetzen", "macos": "WLAN aus/an", "kosmio": "kosmio wifi (kosmio-hwdoc reset-wifi-bt)"},
            {"action": "OBS/Discord ScreenShare schwarz", "windows": "—", "macos": "Bildschirmaufnahme", "kosmio": "kosmio portal (check-portal --fix)"},
            {"action": "Komplettes Profil sichern/umziehen", "windows": "Easy Transfer", "macos": "Migrationsassistent", "kosmio": "kosmio profile export / import"},
        ],
    },
]


def filter_sections(query: str = "") -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return CHEATSHEET_SECTIONS
    out: list[dict[str, Any]] = []
    for sec in CHEATSHEET_SECTIONS:
        hits = [
            e
            for e in sec["entries"]
            if q in e["action"].lower()
            or q in e["windows"].lower()
            or q in e["macos"].lower()
            or q in e["kosmio"].lower()
            or q in sec["title"].lower()
        ]
        if hits:
            out.append({**sec, "entries": hits})
    return out


def render_html(query: str = "") -> str:
    sections = filter_sections(query)
    blocks: list[str] = []
    for sec in sections:
        rows = "".join(
            f"<tr><td><strong>{html.escape(e['action'])}</strong></td>"
            f"<td>{html.escape(e['windows'])}</td>"
            f"<td>{html.escape(e['macos'])}</td>"
            f"<td><code>{html.escape(e['kosmio'])}</code></td></tr>"
            for e in sec["entries"]
        )
        blocks.append(
            f"<section><h2>{html.escape(sec['title'])}</h2>"
            "<table><thead><tr><th>Aktion / Aufgabe</th><th>Windows</th><th>macOS</th><th>Kosmio OS</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></section>"
        )
    return (
        "<!doctype html><html lang='de'><head><meta charset='utf-8'>"
        "<title>Kosmio OS — Umsteiger-Spickzettel (Super + F1)</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#090e1a;color:#eaf1fc;padding:2rem;}"
        "h1{color:#00e5ff;margin-top:0;}h2{color:#ffb300;margin-top:1.5rem;}"
        "table{width:100%;border-collapse:collapse;background:#111a2e;border-radius:10px;overflow:hidden;}"
        "th,td{padding:.65rem .9rem;border-bottom:1px solid #223252;text-align:left;}"
        "code{background:#1c2944;color:#00e5ff;padding:.15rem .45rem;border-radius:6px;}</style></head>"
        f"<body><h1>Kosmio OS — Umsteiger-Spickzettel (Super + F1)</h1>{''.join(blocks)}</body></html>\n"
    )


def run_gtk4_gui(initial_query: str = "") -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioCheatsheetApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Cheatsheet")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — 1-Tasten-Spickzettel (Super + F1)")
            win.set_default_size(940, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Umsteiger-Spickzettel",
                    subtitle="Super + F1 • Windows & macOS → Kosmio OS (COSMIC Wayland)",
                )
            )
            toolbar.add_top_bar(header)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12, margin_start=16, margin_end=16)
            search = Gtk.SearchEntry(placeholder_text="Suchen nach Shortcut, App oder Problem (z. B. Screenshot, Audio, WLAN, Explorer)…")
            if initial_query:
                search.set_text(initial_query)
            outer.append(search)

            scroll = Gtk.ScrolledWindow()
            scroll.set_vexpand(True)
            content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            scroll.set_child(content_box)
            outer.append(scroll)

            def rebuild(q: str) -> None:
                child = content_box.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    content_box.remove(child)
                    child = nxt
                for sec in filter_sections(q):
                    grp = Adw.PreferencesGroup(title=html.escape(sec["title"], quote=False))
                    for e in sec["entries"]:
                        row = Adw.ActionRow(
                            title=html.escape(e["action"], quote=False),
                            subtitle=html.escape(f"Windows: {e['windows']}  •  macOS: {e['macos']}", quote=False),
                        )
                        badge = Gtk.Label(label=e["kosmio"])
                        badge.add_css_class("accent")
                        row.add_suffix(badge)
                        grp.add(row)
                    content_box.append(grp)

            search.connect("search-changed", lambda w: rebuild(w.get_text()))
            rebuild(initial_query)

            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

    return int(KosmioCheatsheetApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-cheatsheet", description="Kosmio OS 1-Tasten-Spickzettel für Windows-/macOS-Umsteiger (Super + F1)")
    parser.add_argument("--gui", action="store_true", help="GTK4 Spickzettel-Fenster öffnen")
    parser.add_argument("--json", action="store_true", help="Als JSON ausgeben")
    parser.add_argument("--export-html", type=Path, default=None, help="Spickzettel als HTML-Datei speichern")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Übersicht der Spickzettel-Kategorien")
    p_st.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    p_ls = sub.add_parser("list", help="Alle Umsteiger-Kürzel & Äquivalente anzeigen")
    p_ls.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    p_sr = sub.add_parser("search", help="Nach Shortcut, App oder Problem suchen")
    p_sr.add_argument("--query", required=True, help="Suchbegriff")
    p_sr.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    query = getattr(args, "query", "")

    if args.export_html:
        args.export_html.parent.mkdir(parents=True, exist_ok=True)
        args.export_html.write_text(render_html(query), encoding="utf-8", newline="\n")
        print(f"[Cheatsheet] HTML exportiert: {args.export_html}")
        return 0

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(query)
        except Exception as exc:
            print(f"[Cheatsheet] GTK4 nicht verfügbar ({exc}), wechsle auf Terminal-Ausgabe:", file=sys.stderr)

    sections = filter_sections(query)
    if args.json:
        payload = {
            "tool": "Kosmio 1-Tasten-Spickzettel (Super + F1)",
            "hotkey": "Super + F1",
            "query": query,
            "sections_count": len(sections),
            "entries_count": sum(len(s["entries"]) for s in sections),
            "sections": sections,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS — 1-Tasten-Spickzettel (Super + F1) ===")
    for sec in sections:
        print(f"\n[{sec['title']}]")
        for e in sec["entries"]:
            print(f"  - {e['action']:36s} | Win: {e['windows']:18s} | macOS: {e['macos']:16s} | Kosmio: {e['kosmio']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

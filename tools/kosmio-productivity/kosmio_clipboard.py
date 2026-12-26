#!/usr/bin/env python3
"""
Kosmio OS Wayland Clipboard-History Manager (kosmio-clipboard)

Nutzt cliphist + wl-clipboard für einen durchsuchbaren Zwischenablagen-Verlauf
(Text & Bilder) unter COSMIC Wayland.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Any


def list_entries(limit: int = 25) -> list[str]:
    if shutil.which("cliphist"):
        p = subprocess.run(["cliphist", "list"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return [ln for ln in p.stdout.splitlines() if ln.strip()][:limit]
    return []


def cmd_status(as_json: bool) -> int:
    entries = list_entries(50)
    payload: dict[str, Any] = {
        "tool": "Kosmio Wayland Clipboard-History Manager (cliphist)",
        "cliphist_installed": bool(shutil.which("cliphist")),
        "wl_paste_installed": bool(shutil.which("wl-paste")),
        "wl_copy_installed": bool(shutil.which("wl-copy")),
        "stored_entries": len(entries),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Clipboard-History Manager (Wayland) ===")
    print(f"cliphist / wl-clipboard : {'OK' if payload['cliphist_installed'] else 'Im ISO enthalten'}")
    print(f"Gespeicherte Einträge   : {len(entries)}")
    return 0


def cmd_watch(dry_run: bool) -> int:
    c1 = ["wl-paste", "--type", "text", "--watch", "cliphist", "store"]
    c2 = ["wl-paste", "--type", "image", "--watch", "cliphist", "store"]
    print(f"[Clipboard] Starte Wayland Clipboard-Watcher (Text & Bilder)...")
    if dry_run:
        print(f"  [DRY-RUN] $ {' '.join(c1)}")
        print(f"  [DRY-RUN] $ {' '.join(c2)}")
        return 0
    if not shutil.which("wl-paste") or not shutil.which("cliphist"):
        print("[FEHLER] wl-paste oder cliphist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(c1, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(c2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_list(limit: int, query: str | None) -> int:
    entries = list_entries(limit * 4 if query else limit)
    if query:
        q = query.lower()
        entries = [e for e in entries if q in e.lower()][:limit]
    if not entries:
        print("[Clipboard] Noch keine Einträge im Verlauf.")
        return 0
    for e in entries:
        print(e)
    return 0


def cmd_copy(entry_id: str, dry_run: bool) -> int:
    print(f"[Clipboard] Kopiere Verlaufseintrag #{entry_id} zurück in die Zwischenablage...")
    if dry_run:
        print(f"  [DRY-RUN] $ cliphist decode {entry_id} | wl-copy")
        return 0
    if not shutil.which("cliphist") or not shutil.which("wl-copy"):
        print("[FEHLER] cliphist oder wl-copy nicht installiert.", file=sys.stderr)
        return 1
    dec = subprocess.run(["cliphist", "decode", entry_id], capture_output=True, check=False)
    if dec.returncode != 0:
        return dec.returncode
    return subprocess.run(["wl-copy"], input=dec.stdout, check=False).returncode


def cmd_wipe(dry_run: bool) -> int:
    cmd = ["cliphist", "wipe"]
    print(f"[Clipboard] Lösche gesamten Zwischenablagen-Verlauf: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("cliphist"):
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_delete(entry_line: str, dry_run: bool) -> int:
    print(f"[Clipboard] Entferne Verlaufseintrag...")
    if dry_run:
        return 0
    if not shutil.which("cliphist"):
        return 1
    return subprocess.run(["cliphist", "delete"], input=entry_line.encode("utf-8"), check=False).returncode


def run_gtk4_picker() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioClipboardPicker(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.ClipboardPicker")
            self.rows: list[Any] = []
            self.entries: list[str] = []

        def do_activate(self) -> None:
            self.win = Adw.ApplicationWindow(application=self)
            self.win.set_title("Kosmio Clipboard-Verlauf (Super + V)")
            self.win.set_default_size(640, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Zwischenablagen-Verlauf", subtitle="Klick kopiert sofort zurück in Wayland (wl-copy)"))
            b_wipe = Gtk.Button(label="Alles leeren")
            b_wipe.add_css_class("destructive-action")
            b_wipe.connect("clicked", lambda *_: (cmd_wipe(False), self._reload()))
            header.pack_end(b_wipe)
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12, margin_start=14, margin_end=14)
            self.en_q = Gtk.SearchEntry(placeholder_text="Zwischenablage durchsuchen...")
            self.en_q.connect("search-changed", lambda *_: self._render())
            box.append(self.en_q)

            sc = Gtk.ScrolledWindow(vexpand=True)
            self.grp = Adw.PreferencesGroup()
            sc.set_child(self.grp)
            box.append(sc)

            toolbar.set_content(box)
            self.win.set_content(toolbar)
            self._reload()
            self.win.present()

        def _reload(self) -> None:
            self.entries = list_entries(80)
            self._render()

        def _render(self) -> None:
            for r in self.rows:
                self.grp.remove(r)
            self.rows.clear()
            q = self.en_q.get_text().strip().lower()
            shown = [e for e in self.entries if not q or q in e.lower()]
            if not shown:
                r = Adw.ActionRow(title="Keine Einträge im Verlauf", subtitle="Kopiere Text oder Bilder — cliphist speichert sie automatisch.")
                self.grp.add(r)
                self.rows.append(r)
                return
            for line in shown[:40]:
                parts = line.split("\t", 1)
                eid = parts[0].strip()
                preview = (parts[1] if len(parts) > 1 else line).strip()[:100]
                r = Adw.ActionRow(title=preview or f"Eintrag #{eid}", subtitle=f"ID #{eid}")
                b_cp = Gtk.Button(label="Kopieren", valign=Gtk.Align.CENTER)
                b_cp.add_css_class("suggested-action")
                b_cp.connect("clicked", lambda _b, _id=eid: (cmd_copy(_id, False), self.win.close()))
                b_rm = Gtk.Button(label="×", valign=Gtk.Align.CENTER)
                b_rm.connect("clicked", lambda _b, _ln=line: (cmd_delete(_ln, False), self._reload()))
                r.add_suffix(b_cp)
                r.add_suffix(b_rm)
                self.grp.add(r)
                self.rows.append(r)

    return int(KosmioClipboardPicker().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-clipboard",
        description="Kosmio OS Wayland Clipboard-History Manager (cliphist + wl-clipboard)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Clipboard-Picker Popup öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status & Anzahl gespeicherter Einträge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("watch", help="Hintergrund-Watcher für Text- & Bild-Zwischenablage starten")
    sub.add_parser("picker", help="Grafisches GTK4 Clipboard-Auswahlfenster (Super + V) öffnen")

    p_ls = sub.add_parser("list", help="Zwischenablagen-Verlauf anzeigen oder durchsuchen")
    p_ls.add_argument("--limit", type=int, default=25, help="Maximale Anzahl Einträge")
    p_ls.add_argument("--query", default=None, help="Optionaler Suchbegriff")

    p_cp = sub.add_parser("copy", help="Eintrag per ID wieder in die Zwischenablage kopieren")
    p_cp.add_argument("--id", required=True, help="cliphist Eintrags-ID")

    sub.add_parser("wipe", help="Gesamten Zwischenablagen-Verlauf sicher löschen")

    args = parser.parse_args(argv)
    if args.gui or args.command == "picker" or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        if args.dry_run:
            print("[Clipboard] [DRY-RUN] Öffne GTK4 Clipboard-Picker Popup (Super + V)")
            return 0
        try:
            return run_gtk4_picker()
        except Exception as exc:
            print(f"[Clipboard] GTK4-Picker nicht verfügbar ({exc}), wechsle auf Liste:", file=sys.stderr)
            return cmd_list(25, None)
    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "watch":
        return cmd_watch(args.dry_run)
    if args.command == "list":
        return cmd_list(args.limit, args.query)
    if args.command == "copy":
        return cmd_copy(args.id, args.dry_run)
    if args.command == "wipe":
        return cmd_wipe(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

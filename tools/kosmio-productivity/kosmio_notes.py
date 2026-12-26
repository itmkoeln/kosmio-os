#!/usr/bin/env python3
"""
Kosmio OS Sticky-Notes — Schnelle Desktop-Haftnotizen & Checklisten (kosmio-notes)

Ultraleichte, farbige Haftnotizzettel & Checklisten (wie Windows Sticky Notes / macOS Notizzettel):
  - 5 Farbcodes: `yellow`, `cyan`, `emerald`, `violet`, `coral`
  - Abhakbare Checklisten-Einträge (`toggle-item`), Pinning (`pin`), Sofort-Suche (`list --query`)
  - 100 % lokale JSON-Speicherung in `~/.local/share/kosmio/notes/notes.json` (kein Cloud-Zwang)
  - Einfacher Klartext-/Markdown-Export (`export`) + schlanke GTK4/Libadwaita-GUI
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any

NOTE_COLORS: dict[str, tuple[str, str]] = {
    "yellow": ("Sonnengelb", "#FFD600"),
    "cyan": ("Kosmio Cyan", "#00E5FF"),
    "emerald": ("Smaragd", "#00E676"),
    "violet": ("Violett", "#B388FF"),
    "coral": ("Koralle", "#FF6E40"),
}


def notes_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "share" / "kosmio" / "notes" / "notes.json"


def load_notes(home: Path | None = None) -> list[dict[str, Any]]:
    p = notes_path(home)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data.get("notes", [])) if isinstance(data, dict) else []
    except Exception:
        return []


def save_notes(notes: list[dict[str, Any]], home: Path | None = None) -> None:
    p = notes_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"notes": notes}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_add(title: str, body: str, color: str, pinned: bool, checklist: list[str], home: Path | None) -> int:
    notes = load_notes(home)
    nid = re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")[:24] or "note"
    nid = f"{nid}-{uuid.uuid4().hex[:6]}"
    items = [{"text": item.strip(), "done": False} for item in checklist if item.strip()]
    entry: dict[str, Any] = {
        "id": nid,
        "title": title.strip() or "Haftnotiz",
        "body": body.strip(),
        "color": color if color in NOTE_COLORS else "yellow",
        "pinned": bool(pinned),
        "checklist": items,
        "updated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    notes.append(entry)
    save_notes(notes, home)
    print(f"[Notes] Haftnotiz angelegt: [{nid}] {entry['title']} ({entry['color']}, {len(items)} Checkpunkte)")
    return 0


def cmd_list(as_json: bool, query: str | None, color: str | None, home: Path | None) -> int:
    notes = load_notes(home)
    q = (query or "").strip().lower()
    filtered: list[dict[str, Any]] = []
    for n in notes:
        if color and n.get("color") != color:
            continue
        if q:
            hay = " ".join([
                str(n.get("title", "")),
                str(n.get("body", "")),
                " ".join(str(i.get("text", "")) for i in n.get("checklist", [])),
            ]).lower()
            if q not in hay:
                continue
        filtered.append(n)
    filtered.sort(key=lambda x: (not bool(x.get("pinned")), str(x.get("updated_at", ""))), reverse=False)
    filtered.sort(key=lambda x: not bool(x.get("pinned")))

    if as_json:
        print(json.dumps({"count": len(filtered), "notes": filtered}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio Sticky-Notes ({len(filtered)}) ===")
    for n in filtered:
        pin = "📌 " if n.get("pinned") else ""
        done = sum(1 for i in n.get("checklist", []) if i.get("done"))
        tot = len(n.get("checklist", []))
        chk = f" | Checkliste {done}/{tot}" if tot else ""
        print(f"  {pin}[{n['id']}] {n['title']} ({n['color']}{chk})")
    return 0


def cmd_toggle_item(note_id: str, index: int, home: Path | None) -> int:
    notes = load_notes(home)
    for n in notes:
        if n.get("id") == note_id:
            cl = n.get("checklist") or []
            if not (0 <= index < len(cl)):
                print(f"[FEHLER] Checklisten-Index {index} ungültig.", file=sys.stderr)
                return 1
            cl[index]["done"] = not bool(cl[index].get("done"))
            n["updated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
            save_notes(notes, home)
            print(f"[Notes] Punkt {index} in '{n['title']}': {'ERLEDIGT' if cl[index]['done'] else 'OFFEN'}")
            return 0
    print(f"[FEHLER] Notiz '{note_id}' nicht gefunden.", file=sys.stderr)
    return 1


def cmd_pin(note_id: str, state: str, home: Path | None) -> int:
    notes = load_notes(home)
    for n in notes:
        if n.get("id") == note_id:
            if state == "on":
                n["pinned"] = True
            elif state == "off":
                n["pinned"] = False
            else:
                n["pinned"] = not bool(n.get("pinned"))
            save_notes(notes, home)
            print(f"[Notes] Pin '{n['title']}': {'AN' if n['pinned'] else 'AUS'}")
            return 0
    print(f"[FEHLER] Notiz '{note_id}' nicht gefunden.", file=sys.stderr)
    return 1


def cmd_delete(note_id: str, home: Path | None) -> int:
    notes = load_notes(home)
    rest = [n for n in notes if n.get("id") != note_id]
    if len(rest) == len(notes):
        print(f"[FEHLER] Notiz '{note_id}' nicht gefunden.", file=sys.stderr)
        return 1
    save_notes(rest, home)
    print(f"[Notes] Haftnotiz '{note_id}' gelöscht.")
    return 0


def cmd_export(out_file: Path, home: Path | None) -> int:
    notes = load_notes(home)
    lines: list[str] = ["# Kosmio Sticky-Notes Export\n"]
    for n in notes:
        pin = " [Gepinnt]" if n.get("pinned") else ""
        lines.append(f"## {n['title']}{pin} ({n['color']})\n")
        if n.get("body"):
            lines.append(str(n["body"]) + "\n")
        for it in n.get("checklist", []):
            box = "x" if it.get("done") else " "
            lines.append(f"- [{box}] {it['text']}")
        lines.append("")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    print(f"[Notes] {len(notes)} Haftnotizen exportiert -> {out_file}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioNotesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Notes")
            self.rows: list[Any] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Sticky-Notes — Haftnotizen & Checklisten")
            win.set_default_size(840, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Sticky-Notes", subtitle="Farbige Haftnotizen • Checklisten • Pinning • Sofort-Suche • 100 % lokal"))
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_new = Adw.PreferencesGroup(title="Neue Haftnotiz anlegen")
            self.en_title = Adw.EntryRow(title="Titel (z. B. Einkaufsliste oder Idee)")
            self.en_body = Adw.EntryRow(title="Notiztext")
            self.en_chk = Adw.EntryRow(title="Checklisten-Punkte (kommagetrennt, optional)")
            self.col_keys = list(NOTE_COLORS.keys())
            self.dd_col = Gtk.DropDown.new_from_strings([NOTE_COLORS[k][0] for k in self.col_keys])
            r_col = Adw.ActionRow(title="Notizzettel-Farbe")
            r_col.add_suffix(self.dd_col)
            for w in (self.en_title, self.en_body, self.en_chk, r_col):
                grp_new.add(w)
            box.append(grp_new)

            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_add = Gtk.Button(label="+ Haftnotiz erstellen")
            b_add.add_css_class("suggested-action")
            b_add.connect("clicked", self._on_add)
            self.en_search = Gtk.SearchEntry(placeholder_text="Notizen durchsuchen...", hexpand=True)
            self.en_search.connect("search-changed", lambda *_: self._refresh())
            bar.append(b_add)
            bar.append(self.en_search)
            box.append(bar)

            self.grp_list = Adw.PreferencesGroup(title="Deine Haftnotizen")
            box.append(self.grp_list)
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh()
            win.present()

        def _on_add(self, _b: Any) -> None:
            t = self.en_title.get_text().strip()
            if not t:
                return
            items = [x.strip() for x in self.en_chk.get_text().split(",") if x.strip()]
            cmd_add(t, self.en_body.get_text(), self.col_keys[int(self.dd_col.get_selected())], False, items, None)
            self.en_title.set_text("")
            self.en_body.set_text("")
            self.en_chk.set_text("")
            self._refresh()

        def _refresh(self) -> None:
            for r in self.rows:
                self.grp_list.remove(r)
            self.rows.clear()
            q = self.en_search.get_text().strip().lower()
            notes = load_notes()
            notes.sort(key=lambda x: not bool(x.get("pinned")))
            for n in notes:
                if q and q not in (str(n.get("title", "")) + " " + str(n.get("body", ""))).lower():
                    continue
                nid = str(n["id"])
                pin = "📌 " if n.get("pinned") else ""
                cl = n.get("checklist") or []
                sub = str(n.get("body", ""))
                if cl:
                    done = sum(1 for i in cl if i.get("done"))
                    sub = (sub + " • " if sub else "") + f"Checkliste {done}/{len(cl)}: " + ", ".join(("☑ " if i.get("done") else "☐ ") + i["text"] for i in cl)
                r = Adw.ActionRow(title=f"{pin}{n['title']} ({NOTE_COLORS.get(n.get('color', 'yellow'), ('Gelb', ''))[0]})", subtitle=sub)
                b_pin = Gtk.Button(label="Pin", valign=Gtk.Align.CENTER)
                b_pin.connect("clicked", lambda _b, _id=nid: (cmd_pin(_id, "toggle", None), self._refresh()))
                b_del = Gtk.Button(label="Löschen", valign=Gtk.Align.CENTER)
                b_del.connect("clicked", lambda _b, _id=nid: (cmd_delete(_id, None), self._refresh()))
                r.add_suffix(b_pin)
                r.add_suffix(b_del)
                self.grp_list.add(r)
                self.rows.append(r)

    return int(KosmioNotesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-notes", description="Kosmio OS Sticky-Notes — Haftnotizen & Checklisten")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_ad = sub.add_parser("add", help="Neue farbige Haftnotiz anlegen")
    p_ad.add_argument("--title", required=True)
    p_ad.add_argument("--body", default="")
    p_ad.add_argument("--color", choices=list(NOTE_COLORS.keys()), default="yellow")
    p_ad.add_argument("--pinned", action="store_true")
    p_ad.add_argument("--item", action="append", default=[], help="Checklisten-Punkt (mehrfach möglich)")
    p_ad.add_argument("--home", type=Path, default=None)

    p_ls = sub.add_parser("list", help="Haftnotizen auflisten oder durchsuchen")
    p_ls.add_argument("--json", action="store_true")
    p_ls.add_argument("--query", default=None)
    p_ls.add_argument("--color", choices=list(NOTE_COLORS.keys()), default=None)
    p_ls.add_argument("--home", type=Path, default=None)

    p_tg = sub.add_parser("toggle-item", help="Checklisten-Punkt abhaken / öffnen")
    p_tg.add_argument("--id", required=True)
    p_tg.add_argument("--index", type=int, required=True)
    p_tg.add_argument("--home", type=Path, default=None)

    p_pn = sub.add_parser("pin", help="Notiz oben anpinnen")
    p_pn.add_argument("--id", required=True)
    p_pn.add_argument("--state", choices=["on", "off", "toggle"], default="toggle")
    p_pn.add_argument("--home", type=Path, default=None)

    p_dl = sub.add_parser("delete", help="Haftnotiz löschen")
    p_dl.add_argument("--id", required=True)
    p_dl.add_argument("--home", type=Path, default=None)

    p_ex = sub.add_parser("export", help="Alle Haftnotizen als Klartext/Markdown exportieren")
    p_ex.add_argument("--out", type=Path, required=True)
    p_ex.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Notes] GTK4 nicht verfügbar ({exc}), wechsle auf Liste:", file=sys.stderr)
            return cmd_list(False, None, None, None)

    if args.command in (None, "list"):
        return cmd_list(getattr(args, "json", False), getattr(args, "query", None), getattr(args, "color", None), getattr(args, "home", None))
    if args.command == "add":
        return cmd_add(args.title, args.body, args.color, args.pinned, args.item, args.home)
    if args.command == "toggle-item":
        return cmd_toggle_item(args.id, args.index, args.home)
    if args.command == "pin":
        return cmd_pin(args.id, args.state, args.home)
    if args.command == "delete":
        return cmd_delete(args.id, args.home)
    if args.command == "export":
        return cmd_export(args.out, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

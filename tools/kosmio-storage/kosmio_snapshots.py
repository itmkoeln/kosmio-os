#!/usr/bin/env python3
"""
Kosmio OS Snapshot-Timeline & Visueller Diff (kosmio-snapshots)

Grafische GTK4-Zeitmaschine für Btrfs / Snapper Wiederherstellungspunkte:
  - Listet alle Snapper-Snapshots mit Zeitstempel, Typ & Beschreibung auf einer Zeitachse (`list`)
  - Erstellt mit 1 Klick benannte Wiederherstellungspunkte vor Systemänderungen (`create`)
  - Vergleicht zwei beliebige Snapshots direkt auf Dateiebene (`diff --from A --to B`)
  - Unterstützt gezieltes Einzeldatei-Rollback (`restore-file`) oder vollständiges System-Rollback (`rollback`)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def parse_snapper_list(raw: str) -> list[dict[str, Any]]:
    snaps: list[dict[str, Any]] = []
    for line in raw.splitlines():
        if "|" not in line or line.strip().startswith("#") or line.strip().startswith("-"):
            continue
        cols = [c.strip() for c in line.split("|")]
        if len(cols) < 6 or not cols[0].isdigit():
            continue
        snaps.append(
            {
                "id": int(cols[0]),
                "type": cols[1],
                "pre": cols[2],
                "date": cols[3],
                "user": cols[4],
                "description": cols[-1],
            }
        )
    return snaps


def parse_snapper_status(raw: str) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or " " not in s:
            continue
        flags, path = s.split(" ", 1)
        kind = "geändert"
        if flags.startswith("+"):
            kind = "hinzugefügt"
        elif flags.startswith("-"):
            kind = "gelöscht"
        changes.append({"flags": flags, "kind": kind, "path": path.strip()})
    return changes


def cmd_list(config: str, as_json: bool, sample_raw: str | None = None) -> int:
    snaps: list[dict[str, Any]] = []
    if sample_raw is not None:
        snaps = parse_snapper_list(sample_raw)
    elif shutil.which("snapper"):
        res = subprocess.run(["snapper", "-c", config, "list"], capture_output=True, text=True, check=False)
        snaps = parse_snapper_list(res.stdout)
    payload = {
        "tool": "Kosmio OS Snapshot-Timeline & Visueller Diff",
        "config": config,
        "snapper_installed": bool(shutil.which("snapper")),
        "btrfs_installed": bool(shutil.which("btrfs")),
        "count": len(snaps),
        "snapshots": snaps,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio OS Btrfs / Snapper Timeline (Konfig: {config} • {len(snaps)} Snapshots) ===")
    for s in snaps:
        print(f"  #{s['id']:<4} [{s['type']:<6}] {s['date']} — {s['description']}")
    if not snaps:
        print("  (Keine Snapshots gelistet oder nicht auf Btrfs/Snapper-System)")
    return 0


def cmd_create(config: str, description: str, dry_run: bool) -> int:
    desc = description.strip() or f"Kosmio Sicherungspunkt {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}"
    cmd = ["snapper", "-c", config, "create", "--type", "single", "--description", desc]
    print(f"[Snapshots] Erstelle Wiederherstellungspunkt: $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("snapper"):
        print("[FEHLER] snapper ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_diff(config: str, snap_from: int, snap_to: int, as_json: bool, dry_run: bool, sample_raw: str | None = None) -> int:
    cmd = ["snapper", "-c", config, "status", f"{snap_from}..{snap_to}"]
    if dry_run and sample_raw is None:
        print(f"[Snapshots/Diff Dry-Run] $ {' '.join(cmd)}")
        return 0
    if sample_raw is not None:
        changes = parse_snapper_status(sample_raw)
    elif shutil.which("snapper"):
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        changes = parse_snapper_status(res.stdout)
    else:
        changes = []
    if as_json:
        print(json.dumps({"from": snap_from, "to": snap_to, "count": len(changes), "changes": changes}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Snapshot-Diff #{snap_from} -> #{snap_to} ({len(changes)} Änderungen) ===")
    for ch in changes[:100]:
        print(f"  [{ch['kind']:<11}] {ch['flags']} {ch['path']}")
    return 0


def cmd_restore_file(config: str, snap_id: int, target_path: str, dry_run: bool) -> int:
    cmd = ["snapper", "-c", config, "undochange", f"{snap_id}..0", target_path]
    print(f"[Snapshots/Einzeldatei-Rollback] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("snapper"):
        print("[FEHLER] snapper ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_rollback(snap_id: int, dry_run: bool) -> int:
    cmd = ["snapper", "rollback", str(snap_id)]
    print(f"[Snapshots/System-Rollback] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("snapper"):
        print("[FEHLER] snapper ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioSnapshotsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Snapshots")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Btrfs Snapshot-Timeline & Visueller Diff")
            win.set_default_size(940, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Snapshot-Timeline", subtitle="Btrfs / Snapper Zeitmaschine • Datei-Diff • 1-Klick-Wiederherstellungspunkt & Rollback"))
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_new = Adw.PreferencesGroup(title="Neuen Wiederherstellungspunkt anlegen")
            self.en_desc = Adw.EntryRow(title="Beschreibung (z. B. Vor Treiber-Update)")
            grp_new.add(self.en_desc)
            box.append(grp_new)

            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_mk = Gtk.Button(label="+ Snapshot erstellen")
            b_mk.add_css_class("suggested-action")
            b_mk.connect("clicked", self._on_create)
            b_rf = Gtk.Button(label="Timeline aktualisieren")
            b_rf.connect("clicked", lambda *_: self._refresh())
            bar.append(b_mk)
            bar.append(b_rf)
            box.append(bar)

            grp_df = Adw.PreferencesGroup(title="Snapshot-Diff, Einzeldatei-Wiederherstellung & System-Rollback")
            self.en_from = Adw.EntryRow(title="Quell-Snapshot # (z. B. 1)")
            self.en_to = Adw.EntryRow(title="Vergleichs-Snapshot # (z. B. 0 für aktuelles System)")
            self.en_to.set_text("0")
            self.en_path = Adw.EntryRow(title="Pfad für Einzeldatei-Wiederherstellung (z. B. /etc/fstab)")
            for w in (self.en_from, self.en_to, self.en_path):
                grp_df.add(w)
            box.append(grp_df)

            act_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_df = Gtk.Button(label="Datei-Änderungen anzeigen (Diff)")
            b_df.connect("clicked", self._on_diff)
            b_rf_file = Gtk.Button(label="Einzeldatei wiederherstellen")
            b_rf_file.connect("clicked", self._on_restore_file)
            b_rb = Gtk.Button(label="System-Rollback auf Snapshot #")
            b_rb.add_css_class("destructive-action")
            b_rb.connect("clicked", self._on_rollback)
            for b in (b_df, b_rf_file, b_rb):
                act_bar.append(b)
            box.append(act_bar)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            sc_log = Gtk.ScrolledWindow(min_content_height=220, vexpand=True)
            sc_log.set_child(tv)
            box.append(sc_log)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh()
            win.present()

        def _run_snapper(self, args_list: list[str]) -> subprocess.CompletedProcess[str]:
            res = subprocess.run(["snapper", *args_list], capture_output=True, text=True, check=False)
            if res.returncode != 0 and os.geteuid() != 0 and shutil.which("pkexec"):
                res = subprocess.run(["pkexec", "snapper", *args_list], capture_output=True, text=True, check=False)
            return res

        def _refresh(self) -> None:
            if shutil.which("snapper"):
                res = self._run_snapper(["-c", "root", "list"])
                self.buf.set_text(res.stdout or res.stderr or "Keine Snapshots vorhanden.")
            else:
                self.buf.set_text("Snapper ist im installierten Kosmio OS auf Btrfs aktiv.")

        def _on_create(self, _b: Any) -> None:
            desc = self.en_desc.get_text().strip() or "Kosmio GUI Sicherungspunkt"
            self._run_snapper(["-c", "root", "create", "--type", "single", "--description", desc])
            self._refresh()

        def _on_diff(self, _b: Any) -> None:
            try:
                f_id = int(self.en_from.get_text().strip())
                t_id = int(self.en_to.get_text().strip() or "0")
                if shutil.which("snapper"):
                    res = self._run_snapper(["-c", "root", "status", f"{f_id}..{t_id}"])
                    self.buf.set_text(res.stdout or res.stderr or "Keine Unterschiede gefunden.")
            except ValueError:
                self.buf.set_text("Bitte gültige Snapshot-Nummern angeben.")

        def _on_restore_file(self, _b: Any) -> None:
            try:
                sid = int(self.en_from.get_text().strip())
                target = self.en_path.get_text().strip()
                if not target:
                    self.buf.set_text("Bitte Dateipfad (z. B. /etc/fstab) angeben.")
                    return
                res = self._run_snapper(["-c", "root", "undochange", f"{sid}..0", target])
                self.buf.set_text(f"[OK] Wiederherstellung '{target}' aus #{sid}:\n{res.stdout}\n{res.stderr}")
            except ValueError:
                self.buf.set_text("Bitte Quell-Snapshot-Nummer (#) angeben.")

        def _on_rollback(self, _b: Any) -> None:
            try:
                sid = int(self.en_from.get_text().strip())
                res = self._run_snapper(["rollback", str(sid)])
                self.buf.set_text(f"[Rollback #{sid}] Bitte danach neu starten:\n{res.stdout}\n{res.stderr}")
            except ValueError:
                self.buf.set_text("Bitte Quell-Snapshot-Nummer (#) angeben.")

    return int(KosmioSnapshotsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-snapshots", description="Kosmio OS Snapshot-Timeline & Visueller Diff (Btrfs/Snapper)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--config", default="root")
    sub = parser.add_subparsers(dest="command")

    p_ls = sub.add_parser("list", help="Alle Btrfs/Snapper-Snapshots auflisten")
    p_ls.add_argument("--json", action="store_true")

    p_cr = sub.add_parser("create", help="Benannten Wiederherstellungspunkt erstellen")
    p_cr.add_argument("--description", default="")

    p_df = sub.add_parser("diff", help="Datei-Änderungen zwischen zwei Snapshots anzeigen")
    p_df.add_argument("--from-id", type=int, required=True)
    p_df.add_argument("--to-id", type=int, default=0)
    p_df.add_argument("--json", action="store_true")

    p_rf = sub.add_parser("restore-file", help="Einzelne Datei oder Verzeichnis aus Snapshot wiederherstellen")
    p_rf.add_argument("--id", type=int, required=True)
    p_rf.add_argument("--path", required=True)

    p_rb = sub.add_parser("rollback", help="System auf Snapshot-ID zurückrollen")
    p_rb.add_argument("--id", type=int, required=True)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Snapshots] GTK4 nicht verfügbar ({exc}), wechsle auf Liste:", file=sys.stderr)
            return cmd_list(args.config, False)

    if args.command in (None, "list"):
        return cmd_list(args.config, getattr(args, "json", False))
    if args.command == "create":
        return cmd_create(args.config, args.description, args.dry_run)
    if args.command == "diff":
        return cmd_diff(args.config, args.from_id, args.to_id, args.json, args.dry_run)
    if args.command == "restore-file":
        return cmd_restore_file(args.config, args.id, args.path, args.dry_run)
    if args.command == "rollback":
        return cmd_rollback(args.id, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

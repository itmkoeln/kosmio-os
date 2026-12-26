#!/usr/bin/env python3
"""
Kosmio OS System-Protokoll-, Kernel- & Absturz-Konsole (kosmio-logs)

Das Gegenstück zu macOS Konsole & Windows Ereignisanzeige:
  - GNOME Logs (`gnome-logs`): Moderner GTK4/Libadwaita systemd-Journal-Browser (Arch `extra`)
  - 1-Klick-Fehlerfilter seit letztem Boot (`journalctl -b -p err`) & `coredumpctl`-Absturz-Übersicht
  - Anonymisierter Diagnose-Export (maskiert IPv4, IPv6, MAC-Adressen & Hostnamen automatisch!)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
IPV6_RE = re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}\b")


def anonymize_log_text(text: str, hostname: str | None = None) -> str:
    cleaned = MAC_RE.sub("[MAC-REDACTED]", text)
    cleaned = IPV4_RE.sub("[IP-REDACTED]", cleaned)
    cleaned = IPV6_RE.sub("[IPV6-REDACTED]", cleaned)
    host = hostname or socket.gethostname()
    if host and len(host) >= 3:
        cleaned = re.sub(re.escape(host), "[HOST-REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned


def collect_boot_errors(lines_limit: int = 80) -> list[str]:
    if not shutil.which("journalctl"):
        return []
    res = subprocess.run(
        ["journalctl", "-b", "-p", "err", "--no-pager", "-n", str(max(10, min(500, lines_limit)))],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return [ln for ln in res.stdout.splitlines() if ln.strip()] if res.returncode == 0 else []


def collect_crashes() -> list[str]:
    if not shutil.which("coredumpctl"):
        return []
    res = subprocess.run(
        ["coredumpctl", "list", "--no-pager", "-n", "20"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return [ln for ln in res.stdout.splitlines() if ln.strip()] if res.returncode == 0 else []


def cmd_export_anon(out_path: Path, sample_input: Path | None, dry_run: bool) -> int:
    print(f"[Logs/Export] Erzeuge anonymisierten Diagnose-Bericht -> {out_path}")
    if dry_run:
        return 0
    if sample_input and sample_input.exists():
        raw_content = sample_input.read_text(encoding="utf-8", errors="ignore")
    else:
        errs = collect_boot_errors(120)
        crashes = collect_crashes()
        sections = [
            "=== Kosmio OS Anonymisierter Diagnose-Bericht ===",
            f"\n--- Boot-Fehler (journalctl -b -p err: {len(errs)} Zeilen) ---",
            *errs,
            f"\n--- Abstürze (coredumpctl: {len(crashes)} Zeilen) ---",
            *crashes,
        ]
        raw_content = "\n".join(sections) + "\n"

    anon = anonymize_log_text(raw_content)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(anon, encoding="utf-8", newline="\n")
    print(f"[Logs/Export] Gespeichert ({len(anon)} Bytes, IPs/MACs/Hostname anonymisiert).")
    return 0


def cmd_gnome_logs(dry_run: bool) -> int:
    print("[Logs] Starte GNOME Logs (GTK4 Journal-Browser)...")
    if dry_run:
        return 0
    exe = shutil.which("gnome-logs")
    if not exe:
        print("[FEHLER] gnome-logs ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_status(as_json: bool) -> int:
    errs = collect_boot_errors(40)
    crashes = collect_crashes()
    payload: dict[str, Any] = {
        "tool": "Kosmio System-Protokoll-, Kernel- & Absturz-Konsole",
        "gnome_logs_installed": bool(shutil.which("gnome-logs")),
        "journalctl_available": bool(shutil.which("journalctl")),
        "coredumpctl_available": bool(shutil.which("coredumpctl")),
        "boot_error_lines": len(errs),
        "crash_entries": max(0, len(crashes) - 1) if crashes else 0,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS System-Protokoll- & Absturz-Konsole ===")
    print(f"GNOME Logs (GTK4)   : {'OK' if payload['gnome_logs_installed'] else 'Im ISO enthalten'}")
    print(f"Boot-Fehler-Zeilen  : {payload['boot_error_lines']}")
    print(f"Absturz-Einträge    : {payload['crash_entries']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioLogsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Logs")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — System-Protokoll- & Absturz-Konsole")
            win.set_default_size(880, 600)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Protokoll-Konsole",
                    subtitle="GNOME Logs • Boot-Fehler-Filter • Coredumps • Anonymisierter Diagnose-Export",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_gl = Gtk.Button(label="GNOME Logs öffnen")
            b_gl.add_css_class("suggested-action")
            b_gl.connect("clicked", lambda _b: cmd_gnome_logs(False))
            b_er = Gtk.Button(label="Boot-Fehler laden")
            b_er.connect("clicked", lambda _b: self._load_errors())
            b_ex = Gtk.Button(label="Anonymisierten Bericht exportieren")
            b_ex.connect("clicked", lambda _b: self._export())
            for w in (b_gl, b_er, b_ex):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            self._load_errors()
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _load_errors(self) -> None:
            errs = collect_boot_errors(100)
            crashes = collect_crashes()
            txt = "=== Boot-Fehler (journalctl -b -p err) ===\n"
            txt += ("\n".join(errs) if errs else "(Keine kritischen Fehler in diesem Boot gefunden.)") + "\n\n"
            txt += "=== Abstürze (coredumpctl) ===\n"
            txt += ("\n".join(crashes) if crashes else "(Keine Coredumps vorhanden.)") + "\n"
            self.buf.set_text(txt)

        def _export(self) -> None:
            out = Path.home() / "Dokumente" / "kosmio-diagnose-anonym.txt"
            cmd_export_anon(out, None, False)
            self.buf.insert(self.buf.get_end_iter(), f"\n[OK] Anonymisierter Bericht exportiert: {out}\n")

    return int(KosmioLogsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-logs",
        description="Kosmio OS System-Protokoll-, Kernel- & Absturz-Konsole (GNOME Logs, journalctl, coredumpctl)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Protokoll-Konsole öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Boot-Fehler & Absturz-Statistik anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("gnome-logs", help="GNOME Logs Journal-Browser starten")

    p_ex = sub.add_parser("export-anon", help="Anonymisierten Diagnose-Bericht exportieren (ohne IPs/MACs/Hostname)")
    p_ex.add_argument("--output", type=Path, default=Path.home() / "Dokumente" / "kosmio-diagnose-anonym.txt")
    p_ex.add_argument("--input", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Logs] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "gnome-logs":
        return cmd_gnome_logs(args.dry_run)
    if args.command == "export-anon":
        return cmd_export_anon(args.output.expanduser(), args.input.expanduser() if args.input else None, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

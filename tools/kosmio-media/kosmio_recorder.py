#!/usr/bin/env python3
"""
Kosmio OS Sprachmemo-Rekorder & EBU-R128-Lautheits-Studio (kosmio-recorder)

Schlankes Diktier- & Sprachmemo-Werkzeug (100 % lokal, ohne Cloud/Speech-to-Text):
  - GNOME Sound Recorder (`gnome-sound-recorder`): GTK4/Libadwaita-Aufnahme in FLAC, Opus & MP3
  - Optionale 1-Klick-Aktivierung des RNNoise-KI-Mikrofons (`kosmio-rnnoise`)
  - EBU-R128-Lautheits-Normalisierung (-16 LUFS) via `ffmpeg loudnorm` für gleichmäßige Sprachmemos
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def default_memos_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Musik" / "Sprachmemos"


def cmd_launch(rnnoise: bool, dry_run: bool) -> int:
    if rnnoise:
        print("[Recorder] Aktiviere RNNoise KI-Mikrofon vor Aufnahme...")
        if not dry_run and shutil.which("kosmio-rnnoise"):
            subprocess.run(["kosmio-rnnoise", "enable", "--vad", "50"], check=False)
    print("[Recorder] Starte GNOME Sound Recorder...")
    if dry_run:
        return 0
    exe = shutil.which("gnome-sound-recorder")
    if not exe:
        print("[FEHLER] gnome-sound-recorder ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_normalize(inp: Path, out: Path, target_lufs: float, dry_run: bool) -> int:
    lufs = max(-24.0, min(-10.0, float(target_lufs)))
    cmd = [
        "ffmpeg", "-y", "-i", str(inp),
        "-af", f"loudnorm=I={lufs:.1f}:TP=-1.5:LRA=11",
        str(out),
    ]
    print(f"[Recorder/EBU-R128] Normalisiere {inp} -> {out} ({lufs:.1f} LUFS)")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("ffmpeg"):
        print("[FEHLER] ffmpeg ist nicht installiert.", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    memos = default_memos_dir(home)
    payload: dict[str, Any] = {
        "tool": "Kosmio Sprachmemo-Rekorder & EBU-R128-Lautheits-Studio",
        "sound_recorder_installed": bool(shutil.which("gnome-sound-recorder")),
        "ffmpeg_installed": bool(shutil.which("ffmpeg")),
        "memos_dir": str(memos),
        "memo_count": len(list(memos.glob("*.*"))) if memos.exists() else 0,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Sprachmemo-Rekorder & Lautheits-Studio ===")
    print(f"GNOME Sound Recorder : {'OK' if payload['sound_recorder_installed'] else 'Im ISO enthalten'}")
    print(f"FFmpeg EBU-R128      : {'OK' if payload['ffmpeg_installed'] else 'Im ISO enthalten'}")
    print(f"Sprachmemos-Ordner   : {memos} ({payload['memo_count']} Dateien)")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioRecorderApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Recorder")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Sprachmemo-Rekorder & Lautheits-Studio")
            win.set_default_size(760, 480)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Sprachmemos",
                    subtitle="GNOME Sound Recorder (FLAC/Opus/MP3) • RNNoise KI-Mikro • EBU-R128 Normalisierung",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b1 = Gtk.Button(label="Sprachmemo-Rekorder öffnen")
            b1.add_css_class("suggested-action")
            b1.connect("clicked", lambda _b: cmd_launch(False, False))
            b2 = Gtk.Button(label="Mit KI-Mikrofon (RNNoise) starten")
            b2.connect("clicked", lambda _b: cmd_launch(True, False))
            row.append(b1)
            row.append(b2)
            box.append(row)

            grp = Adw.PreferencesGroup(title="EBU-R128 Lautheits-Normalisierung (-16 LUFS)")
            self.en_in = Adw.EntryRow(title="Audiodatei (.flac / .opus / .mp3 / .wav)")
            b_pick = Gtk.Button(label="Durchsuchen…", valign=Gtk.Align.CENTER)
            b_pick.connect("clicked", lambda _b: self._pick_file(win))
            self.en_in.add_suffix(b_pick)
            grp.add(self.en_in)
            box.append(grp)

            b_norm = Gtk.Button(label="Lautheit auf -16 LUFS normalisieren")
            b_norm.connect("clicked", self._on_norm)
            box.append(b_norm)

            self.lbl = Gtk.Label(label="Bereit — 100 % lokal.", xalign=0.0)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _pick_file(self, win: Any) -> None:
            dlg = Gtk.FileDialog(title="Audiodatei für EBU-R128 Normalisierung wählen")

            def on_done(dialog: Any, res: Any) -> None:
                try:
                    f = dialog.open_finish(res)
                    if f and f.get_path():
                        self.en_in.set_text(f.get_path())
                except Exception:
                    pass

            dlg.open(win, None, on_done)

        def _on_norm(self, _b: Any) -> None:
            inp = Path(self.en_in.get_text().strip()).expanduser()
            if not inp.is_file():
                self.lbl.set_text("Datei nicht gefunden.")
                return
            out = inp.with_name(f"{inp.stem}_loudnorm{inp.suffix}")
            rc = cmd_normalize(inp, out, -16.0, False)
            self.lbl.set_text(f"Normalisiert: {out}" if rc == 0 else f"Fehler (Exit {rc}).")

    return int(KosmioRecorderApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-recorder",
        description="Kosmio OS Sprachmemo-Rekorder & EBU-R128-Lautheits-Studio",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Sprachmemo-Studio öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von Sound Recorder & FFmpeg anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="GNOME Sound Recorder starten")
    p_ln.add_argument("--rnnoise", action="store_true")

    p_nm = sub.add_parser("normalize", help="Aufnahme nach EBU-R128 (-16 LUFS) normalisieren")
    p_nm.add_argument("--input", type=Path, required=True)
    p_nm.add_argument("--output", type=Path, default=None)
    p_nm.add_argument("--lufs", type=float, default=-16.0)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Recorder] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.rnnoise, args.dry_run)
    if args.command == "normalize":
        inp = args.input.expanduser()
        out = args.output.expanduser() if args.output else inp.with_name(f"{inp.stem}_loudnorm{inp.suffix}")
        return cmd_normalize(inp, out, args.lufs, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

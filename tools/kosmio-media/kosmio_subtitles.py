#!/usr/bin/env python3
"""
Kosmio OS Video-Untertitel- & Synchronisations-Studio (kosmio-subtitles)

Profi-Werkzeuge für .srt, .ass & .vtt Untertitel:
  - Aegisub (`aegisub`): Grafischer Profi-Untertitel-Editor mit Audio-Wellenform-Timing & ASS-Styling
  - 1-Klick-Zeitversatz-Korrektur für .srt-Dateien (z. B. +1.5s / -0.8s) in reinem Python
  - SRT <-> WebVTT Konverter für Web-Player & Tutorials
  - Extrahieren & verlustfreies Einbetten (Muxen) von Untertitelspuren in MKV/MP4 via `ffmpeg`
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SRT_TIME_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")


def _to_ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 3600) + (int(m) * 60) + int(s)) * 1000 + int(ms)


def _from_ms(total_ms: int, sep: str = ",") -> str:
    clamped = max(0, total_ms)
    h, rem = divmod(clamped, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def shift_srt_text(text: str, offset_seconds: float) -> str:
    delta_ms = int(round(offset_seconds * 1000))

    def repl(match: re.Match[str]) -> str:
        ms = _to_ms(match.group(1), match.group(2), match.group(3), match.group(4))
        return _from_ms(ms + delta_ms, sep=",")

    return SRT_TIME_RE.sub(repl, text)


def srt_to_vtt_text(srt_text: str) -> str:
    body = SRT_TIME_RE.sub(lambda m: f"{m.group(1)}:{m.group(2)}:{m.group(3)}.{m.group(4)}", srt_text.strip())
    return "WEBVTT\n\n" + body + "\n"


def cmd_shift(inp: Path, out: Path, offset: float, dry_run: bool) -> int:
    print(f"[Subtitles/Shift] {inp} ({offset:+.3f}s) -> {out}")
    if dry_run:
        return 0
    if not inp.exists():
        print(f"[FEHLER] Datei nicht gefunden: {inp}", file=sys.stderr)
        return 1
    shifted = shift_srt_text(inp.read_text(encoding="utf-8-sig", errors="replace"), offset)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(shifted, encoding="utf-8", newline="\n")
    print(f"[Subtitles/Shift] Synchronisierte Untertitel geschrieben: {out}")
    return 0


def cmd_to_vtt(inp: Path, out: Path, dry_run: bool) -> int:
    print(f"[Subtitles/VTT] Konvertiere {inp} -> {out}")
    if dry_run:
        return 0
    if not inp.exists():
        print(f"[FEHLER] Datei nicht gefunden: {inp}", file=sys.stderr)
        return 1
    vtt = srt_to_vtt_text(inp.read_text(encoding="utf-8-sig", errors="replace"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(vtt, encoding="utf-8", newline="\n")
    print(f"[Subtitles/VTT] WebVTT erstellt: {out}")
    return 0


def cmd_mux(video: Path, subtitle: Path, out_video: Path, lang: str, dry_run: bool) -> int:
    codec = "mov_text" if out_video.suffix.lower() == ".mp4" else "srt"
    cmd = [
        "ffmpeg", "-y", "-i", str(video), "-i", str(subtitle),
        "-c", "copy", "-c:s", codec, f"-metadata:s:s:0", f"language={lang}",
        str(out_video),
    ]
    print(f"[Subtitles/Mux] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("ffmpeg"):
        print("[FEHLER] ffmpeg ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_aegisub(sub_file: Path | None, dry_run: bool) -> int:
    args = ["aegisub"] + ([str(sub_file)] if sub_file else [])
    print(f"[Subtitles] Starte {' '.join(args)}...")
    if dry_run:
        return 0
    exe = shutil.which("aegisub")
    if not exe:
        print("[FEHLER] aegisub ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe] + ([str(sub_file)] if sub_file else []),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Video-Untertitel- & Synchronisations-Studio",
        "aegisub_installed": bool(shutil.which("aegisub")),
        "ffmpeg_installed": bool(shutil.which("ffmpeg")),
        "supported_formats": [".srt", ".ass", ".vtt"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Video-Untertitel- & Synchronisations-Studio ===")
    print(f"Aegisub (Editor) : {'OK' if payload['aegisub_installed'] else 'Im ISO enthalten'}")
    print(f"FFmpeg (Muxing)  : {'OK' if payload['ffmpeg_installed'] else 'Im ISO enthalten'}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioSubtitlesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Subtitles")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Video-Untertitel- & Sync-Studio")
            win.set_default_size(800, 500)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Untertitel-Studio",
                    subtitle="Aegisub (.srt/.ass) • Zeitversatz-Korrektur (+/- Sek.) • SRT→WebVTT • FFmpeg-Mux",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            b_ae = Gtk.Button(label="Aegisub Untertitel-Editor öffnen")
            b_ae.add_css_class("suggested-action")
            b_ae.connect("clicked", lambda _b: cmd_aegisub(None, False))
            box.append(b_ae)

            grp = Adw.PreferencesGroup(title="Schnell-Synchronisation & Konvertierung")
            self.en_srt = Adw.EntryRow(title="Pfad zur .srt-Datei")
            self.en_off = Adw.EntryRow(title="Zeitversatz in Sekunden (z. B. +1.5 oder -0.8)")
            self.en_off.set_text("+1.0")
            grp.add(self.en_srt)
            grp.add(self.en_off)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_sh = Gtk.Button(label="Zeitversatz anwenden")
            b_sh.connect("clicked", self._on_shift)
            b_vt = Gtk.Button(label="Nach WebVTT (.vtt) konvertieren")
            b_vt.connect("clicked", self._on_vtt)
            row.append(b_sh)
            row.append(b_vt)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_shift(self, _b: Any) -> None:
            p = Path(self.en_srt.get_text().strip()).expanduser()
            try:
                off = float(self.en_off.get_text().strip().replace(",", "."))
            except ValueError:
                self.lbl.set_text("Ungültiger Zahlenwert für Zeitversatz.")
                return
            out = p.with_name(f"{p.stem}_synced.srt")
            rc = cmd_shift(p, out, off, False)
            self.lbl.set_text(f"Gespeichert: {out}" if rc == 0 else "Fehler beim Synchronisieren.")

        def _on_vtt(self, _b: Any) -> None:
            p = Path(self.en_srt.get_text().strip()).expanduser()
            out = p.with_suffix(".vtt")
            rc = cmd_to_vtt(p, out, False)
            self.lbl.set_text(f"Erstellt: {out}" if rc == 0 else "Fehler bei WebVTT-Konvertierung.")

    return int(KosmioSubtitlesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-subtitles",
        description="Kosmio OS Video-Untertitel- & Synchronisations-Studio (Aegisub, SRT-Shift, WebVTT, FFmpeg)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Untertitel-Studio öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von Aegisub & FFmpeg anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ae = sub.add_parser("aegisub", help="Aegisub Untertitel-Editor öffnen")
    p_ae.add_argument("--file", type=Path, default=None)

    p_sh = sub.add_parser("shift", help="Zeitversatz in Sekunden auf eine .srt-Datei anwenden")
    p_sh.add_argument("--input", type=Path, required=True)
    p_sh.add_argument("--output", type=Path, default=None)
    p_sh.add_argument("--offset", type=float, required=True)

    p_vt = sub.add_parser("to-vtt", help=".srt Untertitel nach WebVTT (.vtt) konvertieren")
    p_vt.add_argument("--input", type=Path, required=True)
    p_vt.add_argument("--output", type=Path, default=None)

    p_mx = sub.add_parser("mux", help="Untertitel verlustfrei in MKV/MP4 einbetten (FFmpeg)")
    p_mx.add_argument("--video", type=Path, required=True)
    p_mx.add_argument("--subtitle", type=Path, required=True)
    p_mx.add_argument("--output", type=Path, required=True)
    p_mx.add_argument("--lang", default="ger")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Subtitles] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "aegisub":
        return cmd_aegisub(args.file.expanduser() if args.file else None, args.dry_run)
    if args.command == "shift":
        inp = args.input.expanduser()
        out = args.output.expanduser() if args.output else inp.with_name(f"{inp.stem}_synced.srt")
        return cmd_shift(inp, out, args.offset, args.dry_run)
    if args.command == "to-vtt":
        inp = args.input.expanduser()
        out = args.output.expanduser() if args.output else inp.with_suffix(".vtt")
        return cmd_to_vtt(inp, out, args.dry_run)
    if args.command == "mux":
        return cmd_mux(args.video.expanduser(), args.subtitle.expanduser(), args.output.expanduser(), args.lang, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

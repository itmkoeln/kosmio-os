#!/usr/bin/env python3
"""
Kosmio OS Download- & Medien-Archivierungs-Zentrale (kosmio-downloader)

Vereint High-Speed-Downloads & lokale Medien-Archivierung in einer GTK4-GUI + CLI:
  - Paralleler High-Speed-Downloader (`aria2c` mit 16 Verbindungen + Resume)
  - Moderner BitTorrent-Client (`qbittorrent` für Linux-ISOs & große Dateien)
  - 1-Klick YouTube-/Mediathek-Archivierung via `yt-dlp` (4K-MP4, MP3, FLAC, Opus)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Download- & Medien-Archivierungs-Zentrale",
        "aria2_installed": bool(shutil.which("aria2c")),
        "qbittorrent_installed": bool(shutil.which("qbittorrent")),
        "yt_dlp_installed": bool(shutil.which("yt-dlp")),
        "ffmpeg_installed": bool(shutil.which("ffmpeg")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Download- & Medien-Archivierungs-Zentrale ===")
    print(f"aria2c (16x High-Speed) : {'OK' if payload['aria2_installed'] else 'Im ISO enthalten'}")
    print(f"qBittorrent (ISO/P2P)   : {'OK' if payload['qbittorrent_installed'] else 'Im ISO enthalten'}")
    print(f"yt-dlp (Medien-Archiv)  : {'OK' if payload['yt_dlp_installed'] else 'Im ISO enthalten'}")
    print(f"FFmpeg (Mux/Audio-Conv) : {'OK' if payload['ffmpeg_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_download(url: str, out_dir: Path, connections: int, dry_run: bool) -> int:
    con = max(1, min(16, int(connections)))
    cmd = ["aria2c", "-x", str(con), "-s", str(con), "-c", "--dir", str(out_dir), url]
    print(f"[Downloader/aria2] Starte parallelen {con}x-Download nach {out_dir}:")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("aria2c"):
        print("[FEHLER] aria2c ist nicht installiert.", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def build_ytdlp_command(url: str, mode: str, out_dir: Path) -> list[str]:
    tmpl = str(out_dir / "%(title)s [%(id)s].%(ext)s")
    if mode == "video-4k":
        return [
            "yt-dlp", "-f", "bestvideo[height<=2160]+bestaudio/best",
            "--merge-output-format", "mp4", "--embed-thumbnail", "--embed-metadata",
            "-o", tmpl, url,
        ]
    if mode == "audio-mp3":
        return ["yt-dlp", "-x", "--audio-format", "mp3", "--audio-quality", "0", "--embed-thumbnail", "--embed-metadata", "-o", tmpl, url]
    if mode == "audio-flac":
        return ["yt-dlp", "-x", "--audio-format", "flac", "--embed-thumbnail", "--embed-metadata", "-o", tmpl, url]
    return ["yt-dlp", "-x", "--audio-format", "opus", "--embed-thumbnail", "--embed-metadata", "-o", tmpl, url]


def cmd_media_download(url: str, mode: str, out_dir: Path, dry_run: bool) -> int:
    cmd = build_ytdlp_command(url, mode, out_dir)
    print(f"[Downloader/yt-dlp] Archiviere Medien ({mode}) nach {out_dir}:")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("yt-dlp"):
        print("[FEHLER] yt-dlp ist nicht installiert.", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def cmd_qbittorrent(dry_run: bool) -> int:
    print("[Downloader] Starte qBittorrent...")
    if dry_run:
        return 0
    exe = shutil.which("qbittorrent")
    if not exe:
        print("[FEHLER] qbittorrent ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioDownloaderApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Downloader")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Download- & Medien-Archivierungs-Zentrale")
            win.set_default_size(840, 560)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Download-Zentrale",
                    subtitle="aria2c (16x High-Speed) • yt-dlp (4K MP4 / MP3 / FLAC / Opus) • qBittorrent",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            self.en_url = Gtk.Entry(placeholder_text="URL einfügen (YouTube, Mediathek oder direkter Datei-Link)...")
            box.append(self.en_url)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.dd_mode = Gtk.DropDown.new_from_strings([
                "4K Video (MP4 via yt-dlp)",
                "Audio MP3 (320k via yt-dlp)",
                "Audio FLAC (Verlustfrei via yt-dlp)",
                "Audio Opus (via yt-dlp)",
                "Direkt-Datei (16x High-Speed via aria2c)",
            ])
            self.dd_mode.set_hexpand(True)
            btn_go = Gtk.Button(label="Herunterladen")
            btn_go.add_css_class("suggested-action")
            btn_go.connect("clicked", self._on_download)
            btn_qb = Gtk.Button(label="qBittorrent öffnen")
            btn_qb.connect("clicked", lambda _b: cmd_qbittorrent(False))
            for w in (self.dd_mode, btn_go, btn_qb):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            self.buf.set_text("Bereit — URL oben einfügen, Format wählen und auf 'Herunterladen' klicken.\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _log(self, text: str) -> bool:
            self.buf.insert(self.buf.get_end_iter(), text)
            return False

        def _on_download(self, _b: Any) -> None:
            url = self.en_url.get_text().strip()
            if not url:
                return
            idx = int(self.dd_mode.get_selected())
            dl_dir = Path.home() / "Downloads"
            if idx == 4:
                cmd = ["aria2c", "-x", "16", "-s", "16", "-c", "--dir", str(dl_dir), url]
            else:
                mode_map = {0: "video-4k", 1: "audio-mp3", 2: "audio-flac", 3: "audio-opus"}
                cmd = build_ytdlp_command(url, mode_map.get(idx, "video-4k"), dl_dir)
            self._log(f"\n$ {' '.join(cmd)}\n")

            def worker() -> None:
                try:
                    dl_dir.mkdir(parents=True, exist_ok=True)
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
                    if proc.stdout is not None:
                        for ln in proc.stdout:
                            GLib.idle_add(self._log, ln)
                    rc = proc.wait()
                    GLib.idle_add(self._log, f"[{'OK' if rc == 0 else 'FEHLER'}] Beendet (Exit {rc}).\n")
                except Exception as exc:
                    GLib.idle_add(self._log, f"[FEHLER] {exc}\n")

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioDownloaderApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-downloader",
        description="Kosmio OS Download- & Medien-Archivierungs-Zentrale (aria2c, yt-dlp & qBittorrent)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="Native GTK4/Libadwaita Download-Zentrale öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von aria2c, yt-dlp & qBittorrent anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_dl = sub.add_parser("download", help="Parallelen 16x High-Speed-Download über aria2c starten")
    p_dl.add_argument("--url", required=True)
    p_dl.add_argument("--out-dir", type=Path, default=Path.home() / "Downloads")
    p_dl.add_argument("--connections", type=int, default=16)

    p_md = sub.add_parser("media-download", help="Video oder Audio (MP4/MP3/FLAC/Opus) über yt-dlp archivieren")
    p_md.add_argument("--url", required=True)
    p_md.add_argument("--mode", choices=["video-4k", "audio-mp3", "audio-flac", "audio-opus"], default="video-4k")
    p_md.add_argument("--out-dir", type=Path, default=Path.home() / "Downloads")

    sub.add_parser("qbittorrent", help="qBittorrent BitTorrent-Client öffnen")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Downloader] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "download":
        return cmd_download(args.url, args.out_dir.expanduser(), args.connections, args.dry_run)
    if args.command == "media-download":
        return cmd_media_download(args.url, args.mode, args.out_dir.expanduser(), args.dry_run)
    if args.command == "qbittorrent":
        return cmd_qbittorrent(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

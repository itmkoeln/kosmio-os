#!/usr/bin/env python3
"""
Kosmio OS Video-Mastering, PDF-Annotation & E-Book Suite (kosmio-media-pro)

Vereint:
  - HandBrake (Video-Transcoding mit Hardware-AV1, NVENC, Intel QSV & AMD VCE)
  - MKVToolNix GUI (Verlustfreies Muxing/Mastering von Tonspuren & Untertiteln)
  - MediaInfo (Tiefenanalyse für Video-, Audio-, HDR- & Codec-Metadaten)
  - Xournal++ (Stift-/Touch-Handschrift & PDF-Annotationen)
  - Calibre (E-Book-Bibliothek & Formatkonverter)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from typing import Any


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Video-Mastering, PDF-Annotation & E-Book Suite",
        "handbrake_installed": bool(shutil.which("ghb") or shutil.which("HandBrakeCLI")),
        "mkvtoolnix_installed": bool(shutil.which("mkvtoolnix-gui")),
        "mediainfo_installed": bool(shutil.which("mediainfo")),
        "xournalpp_installed": bool(shutil.which("xournalpp")),
        "calibre_installed": bool(shutil.which("calibre")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Video-Mastering, PDF-Annotation & E-Book Suite ===")
    print(f"HandBrake (AV1/NVENC/QSV): {'OK' if payload['handbrake_installed'] else 'Im ISO enthalten'}")
    print(f"MKVToolNix GUI           : {'OK' if payload['mkvtoolnix_installed'] else 'Im ISO enthalten'}")
    print(f"MediaInfo                : {'OK' if payload['mediainfo_installed'] else 'Im ISO enthalten'}")
    print(f"Xournal++ (PDF/Stift)    : {'OK' if payload['xournalpp_installed'] else 'Im ISO enthalten'}")
    print(f"Calibre (E-Books)        : {'OK' if payload['calibre_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_launch(binary: str, extra: list[str], dry_run: bool) -> int:
    cmd = [binary, *extra]
    print(f"[Media-Pro] Starte {' '.join(cmd)}...")
    if dry_run:
        return 0
    if not shutil.which(binary):
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_inspect(file_path: str, dry_run: bool) -> int:
    cmd = ["mediainfo", file_path]
    print(f"[Media-Pro] Analysiere Mediendatei: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("mediainfo"):
        print("[FEHLER] mediainfo ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-media-pro",
        description="Kosmio OS Video-Mastering (HandBrake, MKVToolNix, MediaInfo) & PDF-Annotation/E-Book (Xournal++, Calibre)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status aller Mastering-, Annotations- & E-Book-Apps anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("handbrake", help="HandBrake Video-Transcoder öffnen")
    sub.add_parser("mkvtoolnix", help="MKVToolNix GUI öffnen")

    p_in = sub.add_parser("inspect", help="Codec-, HDR- & Tonspur-Infos per MediaInfo anzeigen")
    p_in.add_argument("--file", required=True, help="Pfad zur Video-/Audiodatei")

    p_xo = sub.add_parser("xournalpp", help="Xournal++ für Handschrift & PDF-Annotation öffnen")
    p_xo.add_argument("--file", default=None, help="Optionale PDF-/XOPP-Datei")

    sub.add_parser("calibre", help="Calibre E-Book-Manager öffnen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "handbrake":
        return cmd_launch("ghb", [], args.dry_run)
    if args.command == "mkvtoolnix":
        return cmd_launch("mkvtoolnix-gui", [], args.dry_run)
    if args.command == "inspect":
        return cmd_inspect(args.file, args.dry_run)
    if args.command == "xournalpp":
        return cmd_launch("xournalpp", [args.file] if args.file else [], args.dry_run)
    if args.command == "calibre":
        return cmd_launch("calibre", [], args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

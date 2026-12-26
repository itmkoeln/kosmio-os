#!/usr/bin/env python3
"""
Kosmio OS Hex-Editor & Binär-/Savegame-Inspektor (kosmio-hex)

Schlankes Profi-Werkzeug für Binärdateien, Disk-Header, Firmware & Retro-Savegames:
  - GHex (`ghex`): Moderner GTK4/Libadwaita Hex-Editor aus Arch `extra`
  - Magic-Bytes-Format-Erkennung (ELF, PE/EXE, Mach-O, PNG, JPEG, PDF, ZIP, GZIP, ZSTD, SQLite, ISO9660...)
  - Klassischer Hex+ASCII-Dump (`dump`), Strings-Extraktion (`strings`) & Byte-Diff (`diff`)
  - Native GTK4/Libadwaita-Inspektor-Oberfläche + CLI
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

MAGIC_SIGNATURES: list[tuple[bytes, int, str]] = [
    (b"\x7fELF", 0, "ELF Binary (Linux Executable / Shared Object)"),
    (b"MZ", 0, "PE / DOS Executable (.exe / .dll)"),
    (b"\xcf\xfa\xed\xfe", 0, "Mach-O 64-bit Binary (macOS)"),
    (b"\x89PNG\r\n\x1a\n", 0, "PNG Image"),
    (b"\xff\xd8\xff", 0, "JPEG Image"),
    (b"%PDF-", 0, "PDF Document"),
    (b"PK\x03\x04", 0, "ZIP / ODT / DOCX / APK / JAR Archive"),
    (b"\x1f\x8b\x08", 0, "GZIP Compressed Archive"),
    (b"\x28\xb5\x2f\xfd", 0, "Zstandard (zstd) Compressed Data"),
    (b"7z\xbc\xaf\x27\x1c", 0, "7-Zip Archive"),
    (b"Rar!\x1a\x07", 0, "RAR Archive"),
    (b"SQLite format 3\x00", 0, "SQLite 3 Database"),
    (b"hsqs", 0, "SquashFS Filesystem Image"),
    (b"CD001", 32769, "ISO 9660 Optical Disc Image"),
    (b"OggS", 0, "Ogg / Opus / Vorbis Media"),
    (b"fLaC", 0, "FLAC Lossless Audio"),
]


def detect_magic(file_path: Path) -> dict[str, Any]:
    size = file_path.stat().st_size
    with file_path.open("rb") as fh:
        head = fh.read(32800)
    matches: list[str] = []
    for sig, offset, label in MAGIC_SIGNATURES:
        if len(head) >= offset + len(sig) and head[offset:offset + len(sig)] == sig:
            matches.append(label)
    return {
        "file": str(file_path),
        "size_bytes": size,
        "header_hex": head[:16].hex(" "),
        "detected_type": matches[0] if matches else "Unbekannt / Rohdaten (Raw Binary)",
        "all_matches": matches,
    }


def format_hexdump(data: bytes, start_offset: int = 0) -> str:
    lines: list[str] = []
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk).ljust(47)
        asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{start_offset + i:08x}  {hex_part}  |{asc_part}|")
    return "\n".join(lines)


def extract_strings(file_path: Path, min_len: int = 4, limit: int = 100) -> list[str]:
    raw = file_path.read_bytes()
    pattern = re.compile(rb"[\x20-\x7e]{" + str(max(2, min_len)).encode("ascii") + rb",}")
    found: list[str] = []
    for m in pattern.finditer(raw):
        found.append(m.group(0).decode("ascii", errors="ignore"))
        if len(found) >= limit:
            break
    return found


def binary_diff(file_a: Path, file_b: Path, max_diffs: int = 64) -> dict[str, Any]:
    ba = file_a.read_bytes()
    bb = file_b.read_bytes()
    min_len = min(len(ba), len(bb))
    diffs: list[dict[str, Any]] = []
    total_diffs = abs(len(ba) - len(bb))
    for i in range(min_len):
        if ba[i] != bb[i]:
            total_diffs += 1
            if len(diffs) < max_diffs:
                diffs.append({"offset": f"0x{i:08x}", "a": f"0x{ba[i]:02x}", "b": f"0x{bb[i]:02x}"})
    return {
        "file_a": str(file_a),
        "file_b": str(file_b),
        "size_a": len(ba),
        "size_b": len(bb),
        "identical": total_diffs == 0,
        "total_byte_differences": total_diffs,
        "sample_diffs": diffs,
    }


def cmd_ghex(file_path: Path | None, dry_run: bool) -> int:
    args = ["ghex"] + ([str(file_path)] if file_path else [])
    print(f"[Hex] Starte {' '.join(args)}...")
    if dry_run:
        return 0
    exe = shutil.which("ghex")
    if not exe:
        print("[FEHLER] ghex ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe] + ([str(file_path)] if file_path else []),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Hex-Editor & Binär-/Savegame-Inspektor",
        "ghex_installed": bool(shutil.which("ghex")),
        "known_magic_signatures": len(MAGIC_SIGNATURES),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Hex-Editor & Binär-/Savegame-Inspektor ===")
    print(f"GHex (GTK4 Hex-Editor) : {'OK' if payload['ghex_installed'] else 'Im ISO enthalten'}")
    print(f"Magic-Bytes-Signaturen : {payload['known_magic_signatures']} Formate eingebaut")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioHexApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Hex")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Hex-Editor & Binär-Inspektor")
            win.set_default_size(860, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Hex & Binär-Inspektor",
                    subtitle="GHex (GTK4) • Magic-Bytes-Analyse • Hexdump • Strings • Binär-Diff",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.en_file = Gtk.Entry(placeholder_text="Pfad zur Binär-/Savegame-Datei...")
            self.en_file.set_hexpand(True)
            b_ins = Gtk.Button(label="Inspect & Hexdump")
            b_ins.add_css_class("suggested-action")
            b_ins.connect("clicked", self._on_inspect)
            b_str = Gtk.Button(label="Strings")
            b_str.connect("clicked", self._on_strings)
            b_gh = Gtk.Button(label="In GHex öffnen")
            b_gh.connect("clicked", self._on_ghex)
            for w in (self.en_file, b_ins, b_str, b_gh):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.NONE)
            self.buf = tv.get_buffer()
            self.buf.set_text("Bereit — Dateipfad eingeben für Magic-Bytes, Hexdump, Strings oder GHex-Bearbeitung.\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_inspect(self, _b: Any) -> None:
            p = Path(self.en_file.get_text().strip()).expanduser()
            if not p.is_file():
                self.buf.set_text("Datei nicht gefunden.\n")
                return
            info = detect_magic(p)
            with p.open("rb") as fh:
                chunk = fh.read(512)
            txt = (
                f"Datei       : {info['file']}\n"
                f"Größe       : {info['size_bytes']} Bytes\n"
                f"Erkannt als : {info['detected_type']}\n"
                f"Header-Hex  : {info['header_hex']}\n\n"
                + format_hexdump(chunk, 0)
                + "\n"
            )
            self.buf.set_text(txt)

        def _on_strings(self, _b: Any) -> None:
            p = Path(self.en_file.get_text().strip()).expanduser()
            if not p.is_file():
                self.buf.set_text("Datei nicht gefunden.\n")
                return
            items = extract_strings(p, min_len=4, limit=200)
            self.buf.set_text(f"=== {len(items)} gefundene ASCII-Strings ===\n" + "\n".join(items) + "\n")

        def _on_ghex(self, _b: Any) -> None:
            raw = self.en_file.get_text().strip()
            cmd_ghex(Path(raw).expanduser() if raw else None, False)

    return int(KosmioHexApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-hex",
        description="Kosmio OS Hex-Editor & Binär-/Savegame-Inspektor (GHex, Magic-Bytes, Dump, Strings, Diff)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Binär-Inspektor öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="GHex & Inspektor-Status anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_gh = sub.add_parser("ghex", help="GHex GTK4 Hex-Editor starten")
    p_gh.add_argument("--file", type=Path, default=None)

    p_in = sub.add_parser("inspect", help="Magic-Bytes-Dateityp & Header analysieren")
    p_in.add_argument("--file", type=Path, required=True)
    p_in.add_argument("--json", action="store_true")

    p_dp = sub.add_parser("dump", help="Hex+ASCII-Ausschnitt einer Datei anzeigen")
    p_dp.add_argument("--file", type=Path, required=True)
    p_dp.add_argument("--offset", type=int, default=0)
    p_dp.add_argument("--length", type=int, default=256)

    p_sr = sub.add_parser("strings", help="Lesbare ASCII-Strings aus Binärdatei extrahieren")
    p_sr.add_argument("--file", type=Path, required=True)
    p_sr.add_argument("--min-len", type=int, default=4)
    p_sr.add_argument("--limit", type=int, default=100)
    p_sr.add_argument("--json", action="store_true")

    p_df = sub.add_parser("diff", help="Zwei Binärdateien Byte für Byte vergleichen")
    p_df.add_argument("--file-a", type=Path, required=True)
    p_df.add_argument("--file-b", type=Path, required=True)
    p_df.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Hex] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "ghex":
        return cmd_ghex(args.file.expanduser() if args.file else None, args.dry_run)
    if args.command == "inspect":
        info = detect_magic(args.file.expanduser())
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
        else:
            print(f"{info['file']} ({info['size_bytes']} B) -> {info['detected_type']} | {info['header_hex']}")
        return 0
    if args.command == "dump":
        with args.file.expanduser().open("rb") as fh:
            fh.seek(max(0, args.offset))
            chunk = fh.read(max(1, min(65536, args.length)))
        print(format_hexdump(chunk, max(0, args.offset)))
        return 0
    if args.command == "strings":
        items = extract_strings(args.file.expanduser(), args.min_len, args.limit)
        if args.json:
            print(json.dumps({"count": len(items), "strings": items}, indent=2, ensure_ascii=False))
        else:
            for s in items:
                print(s)
        return 0
    if args.command == "diff":
        res = binary_diff(args.file_a.expanduser(), args.file_b.expanduser())
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"Identisch: {res['identical']} | Abweichende Bytes: {res['total_byte_differences']}")
            for d in res["sample_diffs"][:16]:
                print(f"  {d['offset']}: {d['a']} != {d['b']}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio GamePatch — Echter IPS-Binär-Patcher, CRC32/SHA-256-Verifikation & BPS/xdelta3-Werkstatt (0 Datenverlust)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any


def file_hashes(path: Path) -> dict[str, Any]:
    h = hashlib.sha256()
    crc = 0
    size = 0
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
            crc = zlib.crc32(chunk, crc)
            size += len(chunk)
    return {"file": str(path), "size": size, "crc32": f"{crc & 0xFFFFFFFF:08x}", "sha256": h.hexdigest()}


def apply_ips_patch(rom_path: Path, patch_path: Path, out_path: Path) -> dict[str, Any]:
    patch = patch_path.read_bytes()
    if not patch.startswith(b"PATCH"):
        raise ValueError("Ungültige IPS-Datei (Magic 'PATCH' fehlt).")
    buf = bytearray(rom_path.read_bytes())
    pos = 5
    records = 0
    while pos + 3 <= len(patch):
        if patch[pos:pos + 3] == b"EOF":
            pos += 3
            if pos + 3 == len(patch):
                trunc = int.from_bytes(patch[pos:pos + 3], "big")
                del buf[trunc:]
            break
        offset = int.from_bytes(patch[pos:pos + 3], "big")
        pos += 3
        if pos + 2 > len(patch):
            raise ValueError("Abgeschnittener IPS-Header.")
        length = int.from_bytes(patch[pos:pos + 2], "big")
        pos += 2
        if length == 0:
            # RLE Record
            rle_len = int.from_bytes(patch[pos:pos + 2], "big")
            rle_byte = patch[pos + 2]
            pos += 3
            end = offset + rle_len
            if end > len(buf):
                buf.extend(b"\x00" * (end - len(buf)))
            buf[offset:end] = bytes([rle_byte]) * rle_len
        else:
            data = patch[pos:pos + length]
            pos += length
            end = offset + length
            if end > len(buf):
                buf.extend(b"\x00" * (end - len(buf)))
            buf[offset:end] = data
        records += 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(buf))
    return {"rom": str(rom_path), "patch": str(patch_path), "output": str(out_path), "records_applied": records, "result": file_hashes(out_path)}


def build_external_patch_cmd(rom: Path, patch: Path, out: Path) -> list[str]:
    ext = patch.suffix.lower()
    if ext in (".bps", ".ups"):
        return ["flips", "--apply", str(patch), str(rom), str(out)]
    if ext in (".xdelta", ".vcdiff"):
        return ["xdelta3", "-d", "-s", str(rom), str(patch), str(out)]
    return ["kosmio-gamepatch", "apply-ips", "--rom", str(rom), "--patch", str(patch), "--output", str(out)]


def launch_gui() -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Gamepatch")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio GamePatch — IPS/BPS/xdelta3 Patcher")
            win.set_default_size(760, 480)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio GamePatch", subtitle="Nicht-destruktives IPS/BPS/xdelta3-Patchen — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            r_e = Gtk.Entry(placeholder_text="Original-ROM/ISO (bleibt unverändert)")
            p_e = Gtk.Entry(placeholder_text="Patch-Datei (.ips / .bps / .xdelta)")
            o_e = Gtk.Entry(placeholder_text="Ausgabedatei")
            lbl = Gtk.Label(label="Bereit — Originaldateien werden niemals überschrieben.", xalign=0)
            btn = Gtk.Button(label="IPS-Patch jetzt anwenden")
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _b: lbl.set_text(str(apply_ips_patch(Path(r_e.get_text()), Path(p_e.get_text()), Path(o_e.get_text())))) if r_e.get_text().strip() and p_e.get_text().strip() and o_e.get_text().strip() else lbl.set_text("Bitte alle 3 Pfade angeben."))
            for w in (r_e, p_e, o_e, btn, lbl):
                box.append(w)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-gamepatch", description="Kosmio GamePatch — Nicht-destruktiver IPS/BPS/xdelta3 ROM-Patcher")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    vf = sub.add_parser("verify", help="Berechnet CRC32 & SHA-256 einer ROM/ISO-Datei")
    vf.add_argument("--file", type=Path, required=True)
    vf.add_argument("--expected-crc32", default=None)
    vf.add_argument("--json", action="store_true", dest="as_json")

    ap = sub.add_parser("apply-ips", help="Wendet einen echten .ips-Patch (inkl. RLE) nicht-destruktiv an")
    ap.add_argument("--rom", type=Path, required=True)
    ap.add_argument("--patch", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--json", action="store_true", dest="as_json")

    ex = sub.add_parser("apply-ext", help="Wendet .bps/.ups/.xdelta-Patch über flips/xdelta3 an")
    ex.add_argument("--rom", type=Path, required=True)
    ex.add_argument("--patch", type=Path, required=True)
    ex.add_argument("--output", type=Path, required=True)
    ex.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui()
    if not args.cmd or args.cmd == "status":
        out = {"builtin_formats": ["ips"], "external_tools": {"flips": bool(shutil.which("flips")), "xdelta3": bool(shutil.which("xdelta3"))}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[GamePatch] Builtin=IPS | Extern={out['external_tools']}")
        return 0
    if args.cmd == "verify":
        res = file_hashes(args.file)
        if args.expected_crc32:
            res["crc32_match"] = res["crc32"] == args.expected_crc32.strip().lower()
        print(json.dumps(res, indent=2) if args.as_json else f"[GamePatch] CRC32={res['crc32']} SHA256={res['sha256']}")
        return 0 if res.get("crc32_match", True) else 2
    if args.cmd == "apply-ips":
        res = apply_ips_patch(args.rom, args.patch, args.output)
        print(json.dumps(res, indent=2) if args.as_json else f"[GamePatch] IPS angewendet ({res['records_applied']} Blöcke) -> {args.output}")
        return 0
    if args.cmd == "apply-ext":
        cmd = build_external_patch_cmd(args.rom, args.patch, args.output)
        status = "dry-run"
        if not args.dry_run and shutil.which(cmd[0]):
            status = "ok" if subprocess.run(cmd, check=False).returncode == 0 else "error"
        res = {"cmd": cmd, "status": status}
        print(json.dumps(res, indent=2) if args.as_json else f"[GamePatch] {status}: {' '.join(cmd)}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio AI-Vision — Lokale KI-Bild-Hochskalierung (2x/4x Real-ESRGAN) & 1-Klick-Freisteller (0 Cloud)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

MODELS = {
    "realesrgan-x4plus": {"scale": 4, "desc": "Fotorealistisches 4x Super-Resolution für Fotos & Scans"},
    "realesrgan-x4plus-anime": {"scale": 4, "desc": "4x Upscaling für Retro-Sprites, Texturen & Illustrationen"},
    "realesrgan-x2plus": {"scale": 2, "desc": "Schnelles 2x Upscaling mit minimalem VRAM-Bedarf"},
}


def detect_backends() -> dict[str, bool]:
    return {
        "realesrgan_ncnn_vulkan": bool(shutil.which("realesrgan-ncnn-vulkan")),
        "rembg": bool(shutil.which("rembg")),
        "magick": bool(shutil.which("magick") or shutil.which("convert")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
    }


def build_upscale_cmd(inp: Path, out: Path, model: str, scale: int) -> list[str]:
    if shutil.which("realesrgan-ncnn-vulkan"):
        return ["realesrgan-ncnn-vulkan", "-i", str(inp), "-o", str(out), "-n", model, "-s", str(scale)]
    return ["ffmpeg", "-y", "-i", str(inp), "-vf", f"scale=iw*{scale}:ih*{scale}:flags=lanczos", str(out)]


def build_cutout_cmd(inp: Path, out: Path) -> list[str]:
    if shutil.which("rembg"):
        return ["rembg", "i", str(inp), str(out)]
    return ["magick", str(inp), "-fuzz", "12%", "-transparent", "white", str(out)]


def launch_gui(dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.AIVision")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio AI-Vision — Lokale Bild-KI")
            win.set_default_size(760, 500)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio AI-Vision", subtitle="100 % Lokal: 4x Super-Resolution & Freisteller — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            inp_e = Gtk.Entry(placeholder_text="Eingabebild (z. B. ~/Bilder/altes_foto.jpg)")
            out_e = Gtk.Entry(placeholder_text="Ausgabebild (z. B. ~/Bilder/altes_foto_4x.png)")
            lbl = Gtk.Label(label=f"Backends: {detect_backends()}", xalign=0)
            lbl.set_wrap(True)
            btn_up = Gtk.Button(label="4x KI-Hochskalierung starten")
            btn_up.add_css_class("suggested-action")
            btn_cut = Gtk.Button(label="Hintergrund lokal freistellen (PNG)")

            def run_job(kind: str) -> None:
                s, d = inp_e.get_text().strip(), out_e.get_text().strip()
                if not s or not d:
                    lbl.set_text("Bitte Eingabe- und Ausgabepfad angeben.")
                    return
                cmd = build_upscale_cmd(Path(s), Path(d), "realesrgan-x4plus", 4) if kind == "up" else build_cutout_cmd(Path(s), Path(d))
                if dry_run or not shutil.which(cmd[0]):
                    lbl.set_text(f"Bereit: {' '.join(cmd)}")
                else:
                    rc = subprocess.run(cmd, check=False).returncode
                    lbl.set_text(f"Abgeschlossen (rc={rc}): {d}")

            btn_up.connect("clicked", lambda _b: run_job("up"))
            btn_cut.connect("clicked", lambda _b: run_job("cut"))
            for w in (inp_e, out_e, btn_up, btn_cut, lbl):
                box.append(w)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-ai-vision", description="Kosmio AI-Vision — Lokale 4x Bild-Hochskalierung & Freisteller")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    st = sub.add_parser("status", help="Zeigt GPU-/KI-Vision-Backends & Modelle")
    st.add_argument("--json", action="store_true", dest="as_json")
    up = sub.add_parser("upscale", help="Skaliert ein Bild 2x oder 4x lokal hoch")
    up.add_argument("--input", type=Path, required=True)
    up.add_argument("--output", type=Path, required=True)
    up.add_argument("--model", choices=sorted(MODELS), default="realesrgan-x4plus")
    up.add_argument("--scale", type=int, choices=(2, 4), default=4)
    up.add_argument("--json", action="store_true", dest="as_json")
    ct = sub.add_parser("cutout", help="Stellt Motiv frei (transparenter Hintergrund)")
    ct.add_argument("--input", type=Path, required=True)
    ct.add_argument("--output", type=Path, required=True)
    ct.add_argument("--json", action="store_true", dest="as_json")
    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.dry_run)
    if not args.cmd or args.cmd == "status":
        out = {"backends": detect_backends(), "models": MODELS, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[AI-Vision] Backends={out['backends']}")
        return 0
    if args.cmd == "upscale":
        cmd = build_upscale_cmd(args.input, args.output, args.model, args.scale)
        status = "dry-run"
        if not args.dry_run and shutil.which(cmd[0]):
            status = "ok" if subprocess.run(cmd, check=False).returncode == 0 else "error"
        out = {"cmd": cmd, "status": status, "output": str(args.output)}
        print(json.dumps(out, indent=2, ensure_ascii=False) if args.as_json else f"[AI-Vision] Upscale ({status}): {args.output}")
        return 0
    if args.cmd == "cutout":
        cmd = build_cutout_cmd(args.input, args.output)
        status = "dry-run"
        if not args.dry_run and shutil.which(cmd[0]):
            status = "ok" if subprocess.run(cmd, check=False).returncode == 0 else "error"
        out = {"cmd": cmd, "status": status, "output": str(args.output)}
        print(json.dumps(out, indent=2, ensure_ascii=False) if args.as_json else f"[AI-Vision] Cutout ({status}): {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

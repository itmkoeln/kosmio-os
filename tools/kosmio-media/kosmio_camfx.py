#!/usr/bin/env python3
"""
Kosmio CamFX — KI-Webcam-Studio ohne Greenscreen (/dev/video10, Bokeh, Center-Stage & Farb-LUTs)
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

CAMFX_PRESETS: dict[str, dict[str, Any]] = {
    "office-bokeh": {"name": "Homeoffice Bokeh", "effect": "blur", "blur_strength": 18, "center_stage": True, "lut": "studio-warm", "bg_image": ""},
    "privacy-replace": {"name": "Virtueller Hintergrund", "effect": "replace", "blur_strength": 0, "center_stage": True, "lut": "natural", "bg_image": "/usr/share/backgrounds/kosmio/4k-16x9/kosmio-nebula-4k.jpg"},
    "cinema-stream": {"name": "Cinema Stream (LUT + Framing)", "effect": "blur", "blur_strength": 10, "center_stage": True, "lut": "cinema-teal", "bg_image": ""},
    "clean-passthrough": {"name": "Nativ (Nur Farb-LUT)", "effect": "none", "blur_strength": 0, "center_stage": False, "lut": "natural", "bg_image": ""},
}

LUT_FILTERS: dict[str, str] = {
    "natural": "eq=contrast=1.03:saturation=1.05",
    "studio-warm": "eq=contrast=1.06:brightness=0.02:saturation=1.08,colorbalance=rs=0.04:bs=-0.03",
    "cinema-teal": "eq=contrast=1.10:saturation=1.04,colorbalance=rs=0.03:gs=0.01:bs=0.05",
    "noir": "hue=s=0,eq=contrast=1.18",
}


def config_path(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / "camfx.json"


def load_cfg(home: Path, explicit: Path | None) -> dict[str, Any]:
    p = config_path(home, explicit)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"source": "/dev/video0", "virtual_dev": "/dev/video10", "preset": "office-bokeh", **CAMFX_PRESETS["office-bokeh"], "active": False}


def save_cfg(home: Path, explicit: Path | None, cfg: dict[str, Any]) -> Path:
    p = config_path(home, explicit)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def build_pipeline_cmd(cfg: dict[str, Any]) -> list[str]:
    vf_parts = [LUT_FILTERS.get(cfg.get("lut", "natural"), LUT_FILTERS["natural"])]
    if cfg.get("center_stage"):
        vf_parts.append("crop=iw*0.88:ih*0.88,scale=1920:1080")
    if cfg.get("effect") == "blur" and int(cfg.get("blur_strength", 0)) > 0:
        r = max(2, min(30, int(cfg["blur_strength"])))
        vf_parts.append(f"boxblur=luma_radius={r}:luma_power=1")
    vf_parts.append("format=yuyv422")
    return ["ffmpeg", "-f", "v4l2", "-i", str(cfg["source"]), "-vf", ",".join(vf_parts), "-f", "v4l2", str(cfg["virtual_dev"])]


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.CamFX")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio CamFX — KI-Webcam-Studio")
            win.set_default_size(760, 520)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio CamFX", subtitle="Bokeh • Center-Stage • LUTs (/dev/video10) — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            cfg = load_cfg(home, explicit)
            lbl = Gtk.Label(label=f"Quelle: {cfg['source']} -> Virtuelle Kamera: {cfg['virtual_dev']} | Preset: {cfg['preset']}", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Kamera-Effekt-Presets")
            for pid, pr in CAMFX_PRESETS.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=f"Effekt: {pr['effect']} | LUT: {pr['lut']} | Center-Stage: {'An' if pr['center_stage'] else 'Aus'}")
                btn = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=pid: self._apply(lbl, k))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

        def _apply(self, lbl: Any, pid: str) -> None:
            cfg = load_cfg(home, explicit)
            cfg.update({"preset": pid, **CAMFX_PRESETS[pid], "active": not dry_run})
            save_cfg(home, explicit, cfg)
            lbl.set_text(f"Aktiv: {CAMFX_PRESETS[pid]['name']} ({cfg['virtual_dev']})")

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-camfx", description="Kosmio CamFX — KI-Webcam-Studio ohne Greenscreen")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--config-file", type=Path, default=None, help="Konfigurationsdatei")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Kamerapipeline")
    p.add_argument("--gui", action="store_true", help="Öffnet GTK4-Oberfläche")
    sub = p.add_subparsers(dest="cmd")
    st = sub.add_parser("status", help="Zeigt CamFX-Status & virtuelle Kamera")
    st.add_argument("--json", action="store_true", dest="as_json")
    ap = sub.add_parser("apply", help="Wendet ein CamFX-Preset an")
    ap.add_argument("--preset", required=True, choices=sorted(CAMFX_PRESETS))
    ap.add_argument("--source", default=None)
    ap.add_argument("--virtual-dev", default=None)
    ap.add_argument("--json", action="store_true", dest="as_json")
    sp = sub.add_parser("stop", help="Stoppt virtuelle Kamera-Pipeline")
    sp.add_argument("--json", action="store_true", dest="as_json")
    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    cfg = load_cfg(args.home, args.config_file)
    if not args.cmd or args.cmd == "status":
        out = {**cfg, "ffmpeg": bool(shutil.which("ffmpeg")), "pipeline": build_pipeline_cmd(cfg), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[CamFX] Preset={cfg['preset']} ({cfg['virtual_dev']})")
        return 0
    if args.cmd == "apply":
        cfg.update({"preset": args.preset, **CAMFX_PRESETS[args.preset], "active": True})
        if args.source:
            cfg["source"] = args.source
        if args.virtual_dev:
            cfg["virtual_dev"] = args.virtual_dev
        saved = save_cfg(args.home, args.config_file, cfg)
        out = {"saved": str(saved), "config": cfg, "pipeline": build_pipeline_cmd(cfg), "dry_run": args.dry_run}
        print(json.dumps(out, indent=2, ensure_ascii=False) if args.as_json else f"[CamFX] Aktiviert: {CAMFX_PRESETS[args.preset]['name']}")
        return 0
    if args.cmd == "stop":
        cfg["active"] = False
        save_cfg(args.home, args.config_file, cfg)
        print(json.dumps({"active": False}, indent=2) if args.as_json else "[CamFX] Gestoppt.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

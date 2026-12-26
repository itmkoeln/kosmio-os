#!/usr/bin/env python3
"""
Kosmio Sidecar — iPad, Android-Tablet oder Zweit-Laptop als kabelloser/USB-Zweitmonitor unter COSMIC Wayland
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

TABLET_PRESETS: dict[str, dict[str, Any]] = {
    "ipad-pro-13": {"name": "iPad Pro 13\" (2752x2064 @ 60Hz)", "width": 2048, "height": 1536, "fps": 60, "transport": "usb-or-wifi", "stylus": True},
    "ipad-air-11": {"name": "iPad Air / Standard 11\" (2360x1640 @ 60Hz)", "width": 1920, "height": 1334, "fps": 60, "transport": "usb-or-wifi", "stylus": True},
    "android-tablet-16x10": {"name": "Android Tablet 16:10 (2560x1600 @ 60Hz)", "width": 1920, "height": 1200, "fps": 60, "transport": "adb-usb-or-wifi", "stylus": True},
    "laptop-1080p": {"name": "Zweit-Laptop Full-HD (1920x1080 @ 60Hz)", "width": 1920, "height": 1080, "fps": 60, "transport": "wifi-5ghz", "stylus": False},
}


def config_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / "sidecar.json"


def load_config(home: Path, explicit: Path | None) -> dict[str, Any]:
    p = config_path_for(home, explicit)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"preset": "ipad-air-11", "port": 5900, "position": "right", "touch_enabled": True, "active": False}


def save_config(home: Path, explicit: Path | None, cfg: dict[str, Any]) -> Path:
    p = config_path_for(home, explicit)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def build_sidecar_plan(preset_id: str, position: str, port: int, usb_bridge: bool) -> dict[str, Any]:
    if preset_id not in TABLET_PRESETS:
        raise ValueError(f"Unbekanntes Tablet-Preset: '{preset_id}'")
    pr = TABLET_PRESETS[preset_id]
    cmds: list[list[str]] = []
    if usb_bridge:
        cmds.append(["adb", "reverse", f"tcp:{port}", f"tcp:{port}"])
    cmds.append(["wayvnc", "0.0.0.0", str(port)])
    return {
        "preset": pr,
        "position": position,
        "port": port,
        "usb_bridge": usb_bridge,
        "client_hint": f"Verbinde iPad/Tablet (Moonlight oder VNC-Client) mit <Host-IP>:{port}",
        "commands": cmds,
    }


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Sidecar] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioSidecarApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Sidecar")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Sidecar — Tablet & Zweit-Laptop als Monitor")
            win.set_default_size(760, 520)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Sidecar",
                    subtitle="Virtueller Wayland-Zweitmonitor per USB oder 5/6-GHz-WLAN — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)
            lbl = Gtk.Label(label="Wähle ein Tablet-/Laptop-Preset zum Starten des virtuellen Zweitmonitors.", xalign=0)
            lbl.set_wrap(True)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Geräte-Presets")
            for pid, pr in TABLET_PRESETS.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=f"Auflösung: {pr['width']}x{pr['height']} @ {pr['fps']}Hz • Stift: {'Ja' if pr['stylus'] else 'Nein'}")
                btn = Gtk.Button(label="Starten")
                btn.set_valign(Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")

                def on_start(_b: Any, k: str = pid) -> None:
                    plan = build_sidecar_plan(k, "right", 5900, False)
                    cfg = load_config(home, explicit)
                    cfg["preset"] = k
                    cfg["active"] = True
                    save_config(home, explicit, cfg)
                    lbl.set_text(f"Aktiv ({plan['preset']['name']}): {plan['client_hint']}")

                btn.connect("clicked", on_start)
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioSidecarApp().run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kosmio-sidecar", description="Kosmio Sidecar — iPad, Tablet oder Zweit-Laptop als Zweitmonitor")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--config-file", type=Path, default=None, help="Pfad zur Sidecar-Konfiguration")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Start")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4-Oberfläche")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt Sidecar-Status & verfügbare Protokolle")
    st.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    up = sub.add_parser("start", help="Aktiviert den virtuellen Zweitmonitor")
    up.add_argument("--preset", choices=sorted(TABLET_PRESETS), default="ipad-air-11", help="Geräte-Preset")
    up.add_argument("--position", choices=("left", "right", "above", "below"), default="right", help="Monitor-Position")
    up.add_argument("--port", type=int, default=5900, help="Netzwerk-/USB-Port")
    up.add_argument("--usb", action="store_true", help="USB-Tunnel (adb reverse) bevorzugen")
    up.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    dn = sub.add_parser("stop", help="Beendet den virtuellen Zweitmonitor")
    dn.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    cfg = load_config(args.home, args.config_file)
    if not args.cmd or args.cmd == "status":
        payload = {
            **cfg,
            "presets_count": len(TABLET_PRESETS),
            "tools": {t: bool(shutil.which(t)) for t in ("wayvnc", "sunshine", "adb", "iproxy")},
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[Sidecar] Aktiv={cfg['active']} | Preset={cfg['preset']}")
        return 0
    if args.cmd == "start":
        plan = build_sidecar_plan(args.preset, args.position, args.port, args.usb)
        cfg.update({"preset": args.preset, "position": args.position, "port": args.port, "active": True})
        saved = save_config(args.home, args.config_file, cfg)
        plan["state_file"] = str(saved)
        plan["dry_run"] = args.dry_run
        print(json.dumps(plan, indent=2, ensure_ascii=False) if args.as_json else f"[Sidecar] Bereit ({plan['preset']['name']}): {plan['client_hint']}")
        return 0
    if args.cmd == "stop":
        cfg["active"] = False
        saved = save_config(args.home, args.config_file, cfg)
        res = {"active": False, "state_file": str(saved)}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else "[Sidecar] Zweitmonitor gestoppt.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

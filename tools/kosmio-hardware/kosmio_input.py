#!/usr/bin/env python3
"""
Kosmio OS Maus-, Touchpad- & Zeiger-Studio (kosmio-input)
Copyright © 2026 Thomas Müller (itm)

Feineinstellung für Laptop-Touchpads & Gaming-/Büro-Mäuse in COSMIC Wayland:
  - Liest angeschlossene Zeigegeräte via libinput list-devices
  - Schreibt native COSMIC Comp Konfiguration (~/.config/cosmic/com.system76.CosmicComp/v1/)
  - Maus: 1-Klick Gaming-Flat-Profil (Beschleunigung aus), Geschwindigkeit, Linkshänder, Scroll-Tempo
  - Touchpad: Natürliches Scrollen, Tap-to-Click, Handballen-Schutz (Disable-while-Typing), Mittelklick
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

DEFAULT_SETTINGS: dict[str, Any] = {
    "mouse": {
        "accel_profile": "adaptive",
        "speed": 0.0,
        "left_handed": False,
        "scroll_factor": 1.0,
    },
    "touchpad": {
        "natural_scroll": True,
        "tap_to_click": True,
        "disable_while_typing": True,
        "middle_click_emulation": True,
        "speed": 0.15,
    },
}

INPUT_PRESETS: dict[str, dict[str, Any]] = {
    "gaming-fps": {
        "label": "Gaming-Maus (Beschleunigung AUS / Flat)",
        "mouse": {"accel_profile": "flat", "speed": 0.0, "left_handed": False, "scroll_factor": 1.0},
        "touchpad": {"natural_scroll": True, "tap_to_click": True, "disable_while_typing": True, "middle_click_emulation": True, "speed": 0.1},
    },
    "laptop-natural": {
        "label": "Laptop Komfort (Natürliches Scrollen + Tap-to-Click)",
        "mouse": {"accel_profile": "adaptive", "speed": 0.1, "left_handed": False, "scroll_factor": 1.0},
        "touchpad": {"natural_scroll": True, "tap_to_click": True, "disable_while_typing": True, "middle_click_emulation": True, "speed": 0.2},
    },
    "classic-desktop": {
        "label": "Klassischer Desktop (Standard-Scrollen, Adaptiv)",
        "mouse": {"accel_profile": "adaptive", "speed": 0.0, "left_handed": False, "scroll_factor": 1.0},
        "touchpad": {"natural_scroll": False, "tap_to_click": True, "disable_while_typing": True, "middle_click_emulation": False, "speed": 0.0},
    },
}


def default_config_root() -> Path:
    return Path.home() / ".config"


def parse_libinput_devices(text: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Device:"):
            if cur is not None and any(k in cur["capabilities"] for k in ("pointer", "touchpad")):
                devices.append(cur)
            cur = {"name": line.split(":", 1)[1].strip(), "kernel": "", "capabilities": [], "tap_available": False, "is_touchpad": False}
            continue
        if cur is None:
            continue
        if line.startswith("Kernel:"):
            cur["kernel"] = line.split(":", 1)[1].strip()
        elif line.startswith("Capabilities:"):
            caps = [c.strip() for c in line.split(":", 1)[1].split() if c.strip()]
            cur["capabilities"] = caps
            if "touchpad" in caps or "touchpad" in cur["name"].lower() or "trackpad" in cur["name"].lower():
                cur["is_touchpad"] = True
        elif line.startswith("Tap-to-click:"):
            cur["tap_available"] = "n/a" not in line.lower()
            if cur["tap_available"]:
                cur["is_touchpad"] = True
    if cur is not None and any(k in cur["capabilities"] for k in ("pointer", "touchpad")):
        devices.append(cur)
    return devices


def detect_input_devices() -> list[dict[str, Any]]:
    if not shutil.which("libinput"):
        return []
    p = subprocess.run(["libinput", "list-devices"], capture_output=True, text=True, check=False)
    if p.returncode != 0:
        return []
    return parse_libinput_devices(p.stdout)


def load_settings(config_root: Path) -> dict[str, Any]:
    path = config_root / "kosmio" / "input-settings.json"
    out = json.loads(json.dumps(DEFAULT_SETTINGS))
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            for section in ("mouse", "touchpad"):
                if isinstance(raw.get(section), dict):
                    out[section].update(raw[section])
        except (OSError, json.JSONDecodeError):
            pass
    return out


def render_cosmic_mouse_ron(mouse: dict[str, Any]) -> str:
    prof = "Flat" if mouse.get("accel_profile") == "flat" else "Adaptive"
    spd = max(-1.0, min(1.0, float(mouse.get("speed", 0.0))))
    lh = "true" if mouse.get("left_handed") else "false"
    sf = max(0.25, min(3.0, float(mouse.get("scroll_factor", 1.0))))
    return (
        "(\n"
        "    state: Enabled,\n"
        f"    acceleration: Some((profile: Some({prof}), speed: {spd:.2f})),\n"
        f"    left_handed: Some({lh}),\n"
        f"    scroll_config: Some((method: None, natural_scroll: Some(false), scroll_button: None, scroll_factor: Some({sf:.2f}))),\n"
        ")\n"
    )


def render_cosmic_touchpad_ron(tp: dict[str, Any]) -> str:
    spd = max(-1.0, min(1.0, float(tp.get("speed", 0.15))))
    nat = "true" if tp.get("natural_scroll", True) else "false"
    tap = "true" if tp.get("tap_to_click", True) else "false"
    dwt = "true" if tp.get("disable_while_typing", True) else "false"
    mid = "true" if tp.get("middle_click_emulation", True) else "false"
    return (
        "(\n"
        "    state: Enabled,\n"
        f"    acceleration: Some((profile: Some(Adaptive), speed: {spd:.2f})),\n"
        f"    disable_while_typing: Some({dwt}),\n"
        f"    tap_config: Some((enabled: {tap}, button_map: Some(LeftRightMiddle), drag: true, drag_lock: false)),\n"
        f"    scroll_config: Some((method: Some(TwoFinger), natural_scroll: Some({nat}), scroll_button: None, scroll_factor: Some(1.00))),\n"
        f"    click_method: Some(Clickfinger),\n"
        f"    middle_click_emulation: Some({mid}),\n"
        ")\n"
    )


def save_and_sync_cosmic(settings: dict[str, Any], config_root: Path, dry_run: bool) -> int:
    json_path = config_root / "kosmio" / "input-settings.json"
    comp_dir = config_root / "cosmic" / "com.system76.CosmicComp" / "v1"
    mouse_ron = render_cosmic_mouse_ron(settings["mouse"])
    tp_ron = render_cosmic_touchpad_ron(settings["touchpad"])
    print(f"[Input] Synchronisiere COSMIC Maus-/Touchpad-Konfiguration -> {comp_dir}")
    if dry_run:
        return 0
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    comp_dir.mkdir(parents=True, exist_ok=True)
    (comp_dir / "input_default").write_text(mouse_ron, encoding="utf-8", newline="\n")
    (comp_dir / "input_touchpad").write_text(tp_ron, encoding="utf-8", newline="\n")
    return 0


def collect_status(config_root: Path) -> dict[str, Any]:
    return {
        "tool": "Kosmio Maus-, Touchpad- & Zeiger-Studio",
        "config_root": str(config_root),
        "libinput_available": bool(shutil.which("libinput")),
        "devices": detect_input_devices(),
        "settings": load_settings(config_root),
        "presets": list(INPUT_PRESETS.keys()),
    }


def cmd_status(config_root: Path, as_json: bool) -> int:
    st = collect_status(config_root)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    m = st["settings"]["mouse"]
    t = st["settings"]["touchpad"]
    print("=== Kosmio OS Maus-, Touchpad- & Zeiger-Studio ===")
    print(f"Maus     : Profil={m['accel_profile']}, Tempo={m['speed']}, Linkshänder={m['left_handed']}, Scroll={m['scroll_factor']}x")
    print(f"Touchpad : Natürliches Scrollen={t['natural_scroll']}, Tap={t['tap_to_click']}, Handballenschutz={t['disable_while_typing']}, Tempo={t['speed']}")
    print(f"Erkannte libinput-Zeigegeräte: {len(st['devices'])}")
    for d in st["devices"]:
        print(f"  - {d['name']} ({'Touchpad' if d['is_touchpad'] else 'Maus/Zeiger'})")
    return 0


def run_gtk4_gui(config_root: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioInputApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.InputStudio")

        def do_activate(self) -> None:
            self.cfg = load_settings(config_root)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Maus-, Touchpad- & Zeiger-Studio")
            win.set_default_size(840, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Maus & Touchpad", subtitle="Gaming-Flat (Beschleunigung aus) • Natürliches Scrollen • Tap-to-Click • Handballenschutz"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            pre_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for pid, meta in INPUT_PRESETS.items():
                b = Gtk.Button(label=meta["label"])
                b.add_css_class("suggested-action" if pid == "gaming-fps" else "pill")
                b.connect("clicked", lambda *_, p=pid: self._apply_preset(p))
                pre_row.append(b)
            box.append(pre_row)

            grp_m = Adw.PreferencesGroup(title="Maus-Einstellungen (COSMIC Wayland)")
            self.sw_flat = Adw.SwitchRow(title="Gaming-Flat-Profil (Mausbeschleunigung AUS)", subtitle="1:1 unverfälschte Mausbewegung für FPS & Präzisionsarbeit")
            self.sw_flat.set_active(self.cfg["mouse"]["accel_profile"] == "flat")
            self.sw_lh = Adw.SwitchRow(title="Linkshänder-Modus", subtitle="Tauscht linke und rechte Maustaste")
            self.sw_lh.set_active(bool(self.cfg["mouse"]["left_handed"]))
            self.sp_mspd = Adw.SpinRow.new_with_range(-1.0, 1.0, 0.05)
            self.sp_mspd.set_title("Maus-Geschwindigkeit (-1.0 bis +1.0)")
            self.sp_mspd.set_value(float(self.cfg["mouse"]["speed"]))
            for w in (self.sw_flat, self.sw_lh, self.sp_mspd):
                grp_m.add(w)
            box.append(grp_m)

            grp_t = Adw.PreferencesGroup(title="Touchpad-Einstellungen")
            self.sw_nat = Adw.SwitchRow(title="Natürliches Scrollen", subtitle="Scroll-Richtung wie auf Smartphone & MacBook")
            self.sw_nat.set_active(bool(self.cfg["touchpad"]["natural_scroll"]))
            self.sw_tap = Adw.SwitchRow(title="Tippen zum Klicken (Tap-to-Click)")
            self.sw_tap.set_active(bool(self.cfg["touchpad"]["tap_to_click"]))
            self.sw_dwt = Adw.SwitchRow(title="Handballen-Schutz (Disable-while-Typing)", subtitle="Deaktiviert Touchpad automatisch während des Tippens")
            self.sw_dwt.set_active(bool(self.cfg["touchpad"]["disable_while_typing"]))
            self.sw_mid = Adw.SwitchRow(title="Mittelklick-Emulation (3-Finger / Beidtasten)")
            self.sw_mid.set_active(bool(self.cfg["touchpad"]["middle_click_emulation"]))
            for w in (self.sw_nat, self.sw_tap, self.sw_dwt, self.sw_mid):
                grp_t.add(w)
            box.append(grp_t)

            b_save = Gtk.Button(label="Einstellungen in COSMIC übernehmen")
            b_save.add_css_class("suggested-action")
            b_save.connect("clicked", self._on_save)
            box.append(b_save)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _apply_preset(self, pid: str) -> None:
            p = INPUT_PRESETS[pid]
            self.cfg = {"mouse": dict(p["mouse"]), "touchpad": dict(p["touchpad"])}
            save_and_sync_cosmic(self.cfg, config_root, False)
            self.sw_flat.set_active(self.cfg["mouse"]["accel_profile"] == "flat")
            self.sw_nat.set_active(bool(self.cfg["touchpad"]["natural_scroll"]))
            self.sw_tap.set_active(bool(self.cfg["touchpad"]["tap_to_click"]))
            self.lbl.set_text(f"Preset '{pid}' sofort in COSMIC übernommen.")

        def _on_save(self, *_: object) -> None:
            self.cfg["mouse"]["accel_profile"] = "flat" if self.sw_flat.get_active() else "adaptive"
            self.cfg["mouse"]["left_handed"] = self.sw_lh.get_active()
            self.cfg["mouse"]["speed"] = round(float(self.sp_mspd.get_value()), 2)
            self.cfg["touchpad"]["natural_scroll"] = self.sw_nat.get_active()
            self.cfg["touchpad"]["tap_to_click"] = self.sw_tap.get_active()
            self.cfg["touchpad"]["disable_while_typing"] = self.sw_dwt.get_active()
            self.cfg["touchpad"]["middle_click_emulation"] = self.sw_mid.get_active()
            save_and_sync_cosmic(self.cfg, config_root, False)
            self.lbl.set_text("Maus- & Touchpad-Einstellungen gespeichert.")

    return int(KosmioInputApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-input", description="Kosmio OS Maus-, Touchpad- & Zeiger-Studio")
    parser.add_argument("--config-dir", default=str(default_config_root()), help="XDG Config-Verzeichnis (Standard: ~/.config)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Maus-, Touchpad-Einstellungen & libinput-Geräte anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ms = sub.add_parser("set-mouse", help="Maus-Optionen ändern")
    p_ms.add_argument("--accel", choices=["flat", "adaptive"], default=None)
    p_ms.add_argument("--speed", type=float, default=None)
    p_ms.add_argument("--left-handed", choices=["on", "off"], default=None)
    p_ms.add_argument("--scroll-factor", type=float, default=None)

    p_tp = sub.add_parser("set-touchpad", help="Touchpad-Optionen ändern")
    p_tp.add_argument("--natural-scroll", choices=["on", "off"], default=None)
    p_tp.add_argument("--tap-to-click", choices=["on", "off"], default=None)
    p_tp.add_argument("--disable-while-typing", choices=["on", "off"], default=None)
    p_tp.add_argument("--middle-click", choices=["on", "off"], default=None)
    p_tp.add_argument("--speed", type=float, default=None)

    p_pr = sub.add_parser("apply-preset", help="1-Klick Eingabe-Profil anwenden")
    p_pr.add_argument("--preset", choices=list(INPUT_PRESETS.keys()), required=True)

    args = parser.parse_args(argv)
    cfg_root = Path(args.config_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(cfg_root)
        except Exception as exc:
            print(f"[Input] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(cfg_root, False)

    if args.command in (None, "status"):
        return cmd_status(cfg_root, getattr(args, "json", False))
    if args.command == "set-mouse":
        cfg = load_settings(cfg_root)
        if args.accel is not None:
            cfg["mouse"]["accel_profile"] = args.accel
        if args.speed is not None:
            cfg["mouse"]["speed"] = max(-1.0, min(1.0, args.speed))
        if args.left_handed is not None:
            cfg["mouse"]["left_handed"] = args.left_handed == "on"
        if args.scroll_factor is not None:
            cfg["mouse"]["scroll_factor"] = max(0.25, min(3.0, args.scroll_factor))
        return save_and_sync_cosmic(cfg, cfg_root, args.dry_run)
    if args.command == "set-touchpad":
        cfg = load_settings(cfg_root)
        if args.natural_scroll is not None:
            cfg["touchpad"]["natural_scroll"] = args.natural_scroll == "on"
        if args.tap_to_click is not None:
            cfg["touchpad"]["tap_to_click"] = args.tap_to_click == "on"
        if args.disable_while_typing is not None:
            cfg["touchpad"]["disable_while_typing"] = args.disable_while_typing == "on"
        if args.middle_click is not None:
            cfg["touchpad"]["middle_click_emulation"] = args.middle_click == "on"
        if args.speed is not None:
            cfg["touchpad"]["speed"] = max(-1.0, min(1.0, args.speed))
        return save_and_sync_cosmic(cfg, cfg_root, args.dry_run)
    if args.command == "apply-preset":
        p = INPUT_PRESETS[args.preset]
        return save_and_sync_cosmic({"mouse": dict(p["mouse"]), "touchpad": dict(p["touchpad"])}, cfg_root, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

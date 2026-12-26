#!/usr/bin/env python3
"""
Kosmio SimRig — Lenkrad-, Force-Feedback- & HOTAS-Studio (Logitech, Thrustmaster, Fanatec, Moza)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SIMRIG_PROFILES: dict[str, dict[str, Any]] = {
    "f1": {"name": "Formel 1 / Open-Wheel", "wheel_range_deg": 360, "ffb_gain_pct": 85, "spring_pct": 15, "damper_pct": 25, "brake_deadzone_pct": 2, "throttle_deadzone_pct": 1},
    "gt-rally": {"name": "GT3 & Rally", "wheel_range_deg": 540, "ffb_gain_pct": 80, "spring_pct": 20, "damper_pct": 30, "brake_deadzone_pct": 3, "throttle_deadzone_pct": 2},
    "truck-sim": {"name": "Euro / American Truck Sim", "wheel_range_deg": 900, "ffb_gain_pct": 65, "spring_pct": 45, "damper_pct": 35, "brake_deadzone_pct": 5, "throttle_deadzone_pct": 3},
    "flight-hotas": {"name": "Flight-Sim / HOTAS Joystick", "wheel_range_deg": 270, "ffb_gain_pct": 70, "spring_pct": 50, "damper_pct": 20, "brake_deadzone_pct": 4, "throttle_deadzone_pct": 2},
}

KNOWN_VENDORS = {"046d": "Logitech (G29/G920/G923)", "044f": "Thrustmaster", "0eb7": "Fanatec", "346e": "Moza Racing", "231d": "VKB-Sim HOTAS"}


def state_path(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / "simrig.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    p = state_path(home, explicit)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"active_profile": "gt-rally", **SIMRIG_PROFILES["gt-rally"]}


def save_state(home: Path, explicit: Path | None, st: dict[str, Any]) -> Path:
    p = state_path(home, explicit)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def render_udev_rules() -> str:
    lines = ["# Kosmio SimRig udev rules — Copyright © 2026 Thomas Müller (itm)"]
    for vid, label in KNOWN_VENDORS.items():
        lines.append(f'# {label}')
        lines.append(f'SUBSYSTEM=="hidraw", ATTRS{{idVendor}}=="{vid}", MODE="0660", TAG+="uaccess"')
    return "\n".join(lines) + "\n"


def launch_gui(home: Path, explicit: Path | None) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.SimRig")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio SimRig — Lenkrad & HOTAS Studio")
            win.set_default_size(760, 520)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio SimRig", subtitle="Lenkwinkel 270–900° • Force Feedback • HOTAS — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            st = load_state(home, explicit)
            lbl = Gtk.Label(label=f"Aktiv: {st['name']} ({st['wheel_range_deg']}° • FFB {st['ffb_gain_pct']}%)", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="1-Klick Sim-Profile")
            for pid, pr in SIMRIG_PROFILES.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=f"Winkel: {pr['wheel_range_deg']}° • FFB: {pr['ffb_gain_pct']}% • Dämpfer: {pr['damper_pct']}%")
                btn = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=pid: (save_state(home, explicit, {"active_profile": k, **SIMRIG_PROFILES[k]}), lbl.set_text(f"Aktiv: {SIMRIG_PROFILES[k]['name']} ({SIMRIG_PROFILES[k]['wheel_range_deg']}°)")))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-simrig", description="Kosmio SimRig — Lenkrad-, Force-Feedback- & HOTAS-Studio")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--state-file", type=Path, default=None)
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    st = sub.add_parser("status", help="Zeigt aktives SimRig-Profil & unterstützte Hersteller")
    st.add_argument("--json", action="store_true", dest="as_json")
    ap = sub.add_parser("apply-profile", help="Aktiviert ein Sim-Racing- oder Flight-Sim-Profil")
    ap.add_argument("--profile", required=True, choices=sorted(SIMRIG_PROFILES))
    ap.add_argument("--range", type=int, default=None, help="Optionaler Lenkwinkel (270–1080)")
    ap.add_argument("--ffb", type=int, default=None, help="Optionaler Force-Feedback-Gain in Prozent")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ud = sub.add_parser("export-udev", help="Erzeugt udev-Regeln für Logitech/Thrustmaster/Fanatec/Moza")
    ud.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.state_file)
    cur = load_state(args.home, args.state_file)
    if not args.cmd or args.cmd == "status":
        out = {**cur, "supported_vendors": KNOWN_VENDORS, "profiles": sorted(SIMRIG_PROFILES), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[SimRig] Profil={cur['active_profile']} ({cur['wheel_range_deg']}°)")
        return 0
    if args.cmd == "apply-profile":
        new_st = {"active_profile": args.profile, **SIMRIG_PROFILES[args.profile]}
        if args.range is not None:
            new_st["wheel_range_deg"] = max(180, min(1080, args.range))
        if args.ffb is not None:
            new_st["ffb_gain_pct"] = max(0, min(100, args.ffb))
        saved = save_state(args.home, args.state_file, new_st)
        out = {"saved": str(saved), "state": new_st}
        print(json.dumps(out, indent=2, ensure_ascii=False) if args.as_json else f"[SimRig] Aktiviert: {new_st['name']} ({new_st['wheel_range_deg']}°)")
        return 0
    if args.cmd == "export-udev":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_udev_rules(), encoding="utf-8", newline="\n")
        print(f"[SimRig] udev-Regeln geschrieben: {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

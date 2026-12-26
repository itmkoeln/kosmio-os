#!/usr/bin/env python3
"""
Kosmio WakeCtrl — Echter /proc/acpi/wakeup-Parser & persistente systemd-tmpfiles-Regeln gegen Nacht-Aufwachen
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-wakectrl"
TOOL_TITLE = "Kosmio WakeCtrl (Standby-Aufwach-Wächter)"
TOOL_SUBTITLE = "Übersetzt /proc/acpi/wakeup in Klartext-Geräte mit persistenten Schaltern (Funkmaus AUS, Tastatur AN)"
APP_ID = "org.kosmio.Wakectrl"
DEPENDENCY_BINS = ["systemd-tmpfiles"]
DEFAULT_PRESET = "keyboard-only-wake"
CONFIG_ARTIFACT_REL = ".config/kosmio/90-kosmio-wakectrl.tmpfiles.conf"

ACPI_FRIENDLY_NAMES: dict[str, str] = {
    "XHC": "USB 3.x xHCI Controller (Maus/Tastatur/Hubs)",
    "XHC0": "USB 3.x xHCI Root-Hub 0",
    "XHC1": "USB 3.x xHCI Root-Hub 1",
    "XHCI": "USB 3.x/USB4 Controller",
    "EHC1": "USB 2.0 EHCI Controller 1",
    "EHC2": "USB 2.0 EHCI Controller 2",
    "PS2K": "Interne PS/2-Tastatur",
    "PS2M": "Internes PS/2-Touchpad/Maus",
    "PWRB": "Ein-/Aus-Power-Taste",
    "SLPB": "Standby-Taste",
    "LID0": "Laptop-Deckel (Lid-Switch)",
    "GLAN": "Gigabit-LAN (Wake-on-LAN)",
    "RP01": "PCIe Root Port 1",
    "GPP0": "AMD PCIe Bridge 0 (GPU/NVMe)",
    "PTXH": "AMD Chipsatz USB xHCI Controller",
}

PRESETS: dict[str, dict[str, Any]] = {
    "keyboard-only-wake": {
        "name": "Nur Tastatur & Power-Knopf (Funkmaus/USB-Hubs AUS)",
        "desc": "Verhindert zuverlässig, dass der PC nachts durch Maus-Vibrationen aufwacht.",
        "params": {"keyboard_wake": True, "mouse_wake": False, "usb_hub_wake": False, "lan_wol": True},
        "commands": [["cat", "/proc/acpi/wakeup"]],
    },
    "power-button-only": {
        "name": "Strikter Schlaf (Nur Power-Taste weckt PC)",
        "desc": "Deaktiviert alle USB-/PCIe-Wakeup-Trigger für tiefsten S3/S0ix-Standby.",
        "params": {"keyboard_wake": False, "mouse_wake": False, "usb_hub_wake": False, "lan_wol": False},
        "commands": [["cat", "/proc/acpi/wakeup"]],
    },
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / f"{TOOL_ID}.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def parse_acpi_wakeup(text: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("Device"):
            continue
        parts = s.split()
        if len(parts) < 3:
            continue
        dev = parts[0]
        s_state = parts[1]
        raw_status = parts[2].lstrip("*")
        sysfs = parts[3] if len(parts) >= 4 else ""
        friendly = ACPI_FRIENDLY_NAMES.get(dev.upper())
        if not friendly:
            if dev.upper().startswith(("XHC", "USB", "EHC")):
                friendly = f"USB-Controller ({dev})"
            elif dev.upper().startswith(("GPP", "RP", "PEG", "PXSX")):
                friendly = f"PCIe-Port ({dev})"
            else:
                friendly = f"ACPI-Gerät ({dev})"
        devices.append({
            "device": dev,
            "s_state": s_state,
            "enabled": raw_status.lower() == "enabled",
            "sysfs": sysfs,
            "friendly_name": friendly,
        })
    return devices


def render_tmpfiles_rules(disable_codes: list[str]) -> str:
    lines = [
        "# Kosmio WakeCtrl — Persistente ACPI-Wakeup-Deaktivierung (/etc/tmpfiles.d/90-kosmio-wakectrl.conf)",
        "# Copyright © 2026 Thomas Müller (itm)",
        "",
    ]
    for code in disable_codes:
        c = code.strip()
        if c:
            lines.append(f"w /proc/acpi/wakeup - - - - {c}")
    return "\n".join(lines) + "\n"


def render_native_config(preset_id: str, params: dict[str, Any]) -> str:
    pr = PRESETS[preset_id]
    lines = [f"# {TOOL_TITLE} — {pr['name']}", "# Copyright © 2026 Thomas Müller (itm)", f"# Preset: {preset_id}", ""]
    for k, v in sorted(params.items()):
        lines.append(f"{k}={v}")
    return "\n".join(lines) + "\n"


def apply_preset(home: Path, explicit: Path | None, preset_id: str, overrides: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    pr = PRESETS[preset_id]
    params = dict(pr["params"])
    params.update(overrides)
    st = load_state(home, explicit)
    st.update({"active": True, "preset": preset_id, "preset_name": pr["name"], "params": params})
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    if not dry_run:
        art.parent.mkdir(parents=True, exist_ok=True)
        art.write_text(render_native_config(preset_id, params), encoding="utf-8", newline="\n")
    return {"tool": TOOL_ID, "preset": preset_id, "name": pr["name"], "params": params, "state_file": str(saved), "artifact_file": str(art), "dry_run": dry_run}


def disable_tool(home: Path, explicit: Path | None) -> dict[str, Any]:
    st = load_state(home, explicit)
    st["active"] = False
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    removed = False
    if art.exists():
        art.unlink()
        removed = True
    return {"tool": TOOL_ID, "active": False, "state_file": str(saved), "artifact_removed": removed}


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
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(TOOL_TITLE)
            win.set_default_size(800, 560)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title=TOOL_TITLE, subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            wakeup_p = Path("/proc/acpi/wakeup")
            devs = parse_acpi_wakeup(wakeup_p.read_text(encoding="utf-8")) if wakeup_p.exists() else []
            lbl = Gtk.Label(label=f"Erkannte ACPI-Wakeup-Quellen: {len(devs)} ({sum(1 for d in devs if d['enabled'])} aktiv)", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Standby-Schutzprofile")
            for pid, pr in PRESETS.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=pr["desc"])
                btn = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=pid: lbl.set_text(f"Aktiviert: {apply_preset(home, explicit, k, {}, dry_run)['name']}"))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog=TOOL_ID, description=f"{TOOL_TITLE} — {TOOL_SUBTITLE}")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--config-file", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    for name in ("status", "list", "disable"):
        sp = sub.add_parser(name)
        sp.add_argument("--json", action="store_true", dest="as_json")

    ap = sub.add_parser("apply")
    ap.add_argument("--preset", required=True, choices=sorted(PRESETS))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--json", action="store_true", dest="as_json")

    ex = sub.add_parser("export-config")
    ex.add_argument("--preset", choices=sorted(PRESETS), default=None)
    ex.add_argument("--output", type=Path, required=True)

    sc = sub.add_parser("scan", help="Liest & übersetzt /proc/acpi/wakeup in lesbare Gerätenamen")
    sc.add_argument("--wakeup-file", type=Path, default=Path("/proc/acpi/wakeup"))
    sc.add_argument("--json", action="store_true", dest="as_json")

    gt = sub.add_parser("generate-tmpfiles", help="Erzeugt persistente systemd-tmpfiles.d-Regeln")
    gt.add_argument("--disable", required=True, help="Kommagetrennte ACPI-Codes (z. B. XHC0,XHC1,PXSX)")
    gt.add_argument("--output", type=Path, required=True)

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        out = {**st, "presets_count": len(PRESETS), "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Preset={st.get('preset')}")
        return 0
    if args.cmd == "list":
        items = [{"id": k, "name": v["name"], "desc": v["desc"], "params": v["params"]} for k, v in PRESETS.items()]
        print(json.dumps(items, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" - {i['id']}: {i['name']}" for i in items))
        return 0
    if args.cmd == "apply":
        ov = {kv.split("=", 1)[0].strip(): kv.split("=", 1)[1].strip() for kv in args.set if "=" in kv}
        res = apply_preset(args.home, args.config_file, args.preset, ov, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Aktiviert: {res['name']}")
        return 0
    if args.cmd == "disable":
        res = disable_tool(args.home, args.config_file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Deaktiviert.")
        return 0
    if args.cmd == "export-config":
        st = load_state(args.home, args.config_file)
        pid = args.preset or st.get("preset") or DEFAULT_PRESET
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_native_config(pid, dict(PRESETS[pid]["params"])), encoding="utf-8", newline="\n")
        return 0
    if args.cmd == "scan":
        txt = args.wakeup_file.read_text(encoding="utf-8") if args.wakeup_file.exists() else ""
        devs = parse_acpi_wakeup(txt)
        res = {"source": str(args.wakeup_file), "total": len(devs), "enabled_count": sum(1 for d in devs if d["enabled"]), "devices": devs}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" {d['device']:<6} {'AN ' if d['enabled'] else 'AUS'}  {d['friendly_name']}" for d in devs))
        return 0
    if args.cmd == "generate-tmpfiles":
        codes = [c.strip() for c in args.disable.split(",") if c.strip()]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_tmpfiles_rules(codes), encoding="utf-8", newline="\n")
        print(f"[{TOOL_ID}] tmpfiles.d geschrieben ({len(codes)} Regeln): {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

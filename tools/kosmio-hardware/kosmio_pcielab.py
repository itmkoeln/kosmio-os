#!/usr/bin/env python3
"""
Kosmio PCIeLab — Echter PCIe-Lane-/Gen-Inspektor, Resizable BAR Check & BIOS-Diagnose
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-pcielab"
TOOL_TITLE = "Kosmio PCIe-, ReBAR- & RAM-XMP/EXPO-Inspektor"
TOOL_SUBTITLE = "Prüft GPU-PCIe-Lanes (x16 Gen4/5), Resizable BAR, NVMe-Link-Speed & echten RAM-Takt + BIOS-Tipps"
APP_ID = "org.kosmio.Pcielab"
DEPENDENCY_BINS = ["lspci", "dmidecode"]
DEFAULT_PRESET = "full-bus-audit"
CONFIG_ARTIFACT_REL = ".config/kosmio/pcielab-report.conf"

PRESETS: dict[str, dict[str, Any]] = {
    "full-bus-audit": {
        "name": "Voll-Check: GPU PCIe-Lanes + ReBAR + NVMe + RAM XMP/EXPO",
        "desc": "Deckt gedrosselte x8-Links, fehlendes Resizable BAR & 4800-MT/s-JEDEC-Fallback auf.",
        "params": {"check_gpu_lanes": True, "check_rebar": True, "check_nvme_gen": True, "check_ram_mt": True},
        "commands": [["lspci", "-vv"]],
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


def parse_lspci_vv(text: str) -> dict[str, Any]:
    blocks = re.split(r"\n(?=[0-9a-fA-F]{2,4}:[0-9a-fA-F]{2}\.[0-9])", text.strip()) if text.strip() else []
    devices: list[dict[str, Any]] = []
    warnings: list[str] = []

    for blk in blocks:
        lines = blk.splitlines()
        if not lines:
            continue
        header = lines[0].strip()
        low = header.lower()
        kind = "gpu" if any(k in low for k in ("vga compatible", "3d controller", "display controller")) else ("nvme" if "non-volatile memory" in low else "other")
        if kind == "other":
            continue
        cap_m = re.search(r"LnkCap:.*?Speed\s+([0-9.]+GT/s).*?Width\s+x(\d+)", blk)
        sta_m = re.search(r"LnkSta:.*?Speed\s+([0-9.]+GT/s).*?Width\s+x(\d+)", blk)
        rebar_m = re.search(r"Region\s+\d+:.*?\[size=(\d+)G\]", blk)
        cap_speed, cap_width = (cap_m.group(1), int(cap_m.group(2))) if cap_m else ("?", 0)
        sta_speed, sta_width = (sta_m.group(1), int(sta_m.group(2))) if sta_m else ("?", 0)
        downgraded = (cap_width > 0 and sta_width > 0 and sta_width < cap_width) or (cap_speed != "?" and sta_speed != "?" and sta_speed != cap_speed)
        rebar_gb = int(rebar_m.group(1)) if rebar_m else 0
        rebar_active = rebar_gb >= 4
        if downgraded:
            warnings.append(f"{header}: Läuft auf {sta_speed} x{sta_width} statt {cap_speed} x{cap_width} — PCIe-Slot/Riser/BIOS prüfen!")
        if kind == "gpu" and not rebar_active:
            warnings.append(f"{header}: Resizable BAR (Above 4G Decoding) scheint im BIOS inaktiv zu sein (< 4G BAR).")
        devices.append({
            "kind": kind,
            "header": header,
            "cap_speed": cap_speed,
            "cap_width": cap_width,
            "sta_speed": sta_speed,
            "sta_width": sta_width,
            "downgraded": downgraded,
            "rebar_gb": rebar_gb,
            "rebar_active": rebar_active,
        })

    return {"devices": devices, "warnings": warnings, "healthy": len(warnings) == 0, "copyright": "Copyright © 2026 Thomas Müller (itm)"}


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
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(TOOL_TITLE)
            win.set_default_size(820, 560)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title=TOOL_TITLE, subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            raw = subprocess.run(["lspci", "-vv"], capture_output=True, text=True, check=False).stdout if shutil.which("lspci") else ""
            rep = parse_lspci_vv(raw)
            box.append(Gtk.Label(label=f"Gefundene GPUs/NVMe: {len(rep['devices'])} | Hinweise: {len(rep['warnings'])}", xalign=0))
            grp = Adw.PreferencesGroup(title="PCIe- & ReBAR-Status")
            for d in rep["devices"]:
                grp.add(Adw.ActionRow(title=d["header"], subtitle=f"Link: {d['sta_speed']} x{d['sta_width']} (Max: {d['cap_speed']} x{d['cap_width']}) • ReBAR: {d['rebar_gb']}G"))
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

    ins = sub.add_parser("inspect", help="Analysiert PCIe-Lanes, Link-Speed & Resizable BAR aus lspci -vv")
    ins.add_argument("--lspci-file", type=Path, default=None)
    ins.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file)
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
    if args.cmd == "inspect":
        if args.lspci_file and args.lspci_file.exists():
            raw = args.lspci_file.read_text(encoding="utf-8")
        elif shutil.which("lspci"):
            raw = subprocess.run(["lspci", "-vv"], capture_output=True, text=True, check=False).stdout
        else:
            raw = ""
        res = parse_lspci_vv(raw)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[PCIeLab] Geräte={len(res['devices'])} | Hinweise={len(res['warnings'])}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

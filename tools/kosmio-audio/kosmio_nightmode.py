#!/usr/bin/env python3
"""
Kosmio NightMode Audio — Native EasyEffects Dialog-Boost & Explosions-Bremse für Abends
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-nightmode"
TOOL_TITLE = "Kosmio NightMode Audio (Abend-Kino-Modus)"
TOOL_SUBTITLE = "Hebt Dialoge (1–4 kHz) glasklar an und bremst Explosions-Spitzen & Tiefbass nachbarschaftsfreundlich"
APP_ID = "org.kosmio.Nightmode"
DEPENDENCY_BINS = ["easyeffects", "wpctl"]
DEFAULT_PRESET = "late-cinema"
CONFIG_ARTIFACT_REL = ".config/easyeffects/output/kosmio-nightmode.conf"
EE_JSON_REL = ".config/easyeffects/output/kosmio-nightmode.json"

PRESETS: dict[str, dict[str, Any]] = {
    "late-cinema": {
        "name": "Abend-Kino (Dialog +4 dB, Bass-Roll-Off 65 Hz)",
        "desc": "Starke Dynamik-Kompression (4:1) macht leise Gespräche klar & bremst laute Action.",
        "params": {"dialog_boost_db": 4.0, "highpass_hz": 65.0, "comp_ratio": 4.0, "limiter_db": -6.0},
        "commands": [["easyeffects", "-l", "kosmio-nightmode"]],
    },
    "whisper-night": {
        "name": "Flüster-Modus (Extrem kompakt für späte Nacht)",
        "desc": "Maximale Nachbarschafts- & Kinderzimmer-Schonung bei klarer Sprache.",
        "params": {"dialog_boost_db": 5.5, "highpass_hz": 90.0, "comp_ratio": 6.0, "limiter_db": -10.0},
        "commands": [["easyeffects", "-l", "kosmio-nightmode"]],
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
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def build_easyeffects_json(params: dict[str, Any]) -> dict[str, Any]:
    return {
        "output": {
            "blocklist": [],
            "filter#0": {"bypass": False, "type": "High-pass", "frequency": float(params.get("highpass_hz", 65.0)), "slope": "x2"},
            "equalizer#0": {
                "bypass": False, "num-bands": 2,
                "left": {
                    "band0": {"frequency": 1800.0, "gain": float(params.get("dialog_boost_db", 4.0)), "q": 1.1, "type": "Bell"},
                    "band1": {"frequency": 3400.0, "gain": float(params.get("dialog_boost_db", 4.0)) * 0.75, "q": 1.4, "type": "Bell"},
                },
            },
            "compressor#0": {"bypass": False, "threshold": -24.0, "ratio": float(params.get("comp_ratio", 4.0)), "attack": 8.0, "release": 180.0, "makeup": 4.0},
            "limiter#0": {"bypass": False, "threshold": float(params.get("limiter_db", -6.0)), "lookahead": 5.0},
            "plugins_order": ["filter#0", "equalizer#0", "compressor#0", "limiter#0"],
        }
    }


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
    ee_json = home / EE_JSON_REL
    if not dry_run:
        art.parent.mkdir(parents=True, exist_ok=True)
        art.write_text(render_native_config(preset_id, params), encoding="utf-8", newline="\n")
        ee_json.write_text(json.dumps(build_easyeffects_json(params), indent=2) + "\n", encoding="utf-8")
        if shutil.which("easyeffects"):
            subprocess.run(["easyeffects", "-l", "kosmio-nightmode"], capture_output=True, check=False)
    return {"tool": TOOL_ID, "preset": preset_id, "name": pr["name"], "params": params, "state_file": str(saved), "artifact_file": str(art), "easyeffects_json": str(ee_json), "dry_run": dry_run}


def disable_tool(home: Path, explicit: Path | None) -> dict[str, Any]:
    st = load_state(home, explicit)
    st["active"] = False
    saved = save_state(home, explicit, st)
    removed = False
    for rel in (CONFIG_ARTIFACT_REL, EE_JSON_REL):
        p = home / rel
        if p.exists():
            p.unlink()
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
            win.set_default_size(760, 480)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title=TOOL_TITLE, subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            lbl = Gtk.Label(label="1-Klick EasyEffects Nachtmodus aktivieren.", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Nachtmodus-Profile")
            for pid, pr in PRESETS.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=pr["desc"])
                btn = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=pid: lbl.set_text(f"Aktiv: {apply_preset(home, explicit, k, {}, dry_run)['name']}"))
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

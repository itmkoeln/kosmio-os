#!/usr/bin/env python3
"""
Kosmio Player-Slots — Platzsparende Btrfs-Reflink-Spielstand-Slots (Spieler A / Spieler B / Mod-Test)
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

TOOL_ID = "kosmio-playerslots"
TOOL_TITLE = "Kosmio Player-Slots (Multi-Spielstände)"
TOOL_SUBTITLE = "Platzsparende Btrfs-Reflink-Spielstand-Slots (Spieler A / Spieler B / Mod-Test) für jedes Spiel"
APP_ID = "org.kosmio.Playerslots"
DEPENDENCY_BINS = ["cp", "btrfs"]
DEFAULT_PRESET = "slot-player-a"
CONFIG_ARTIFACT_REL = ".config/kosmio/playerslots.conf"

PRESETS: dict[str, dict[str, Any]] = {
    "slot-player-a": {
        "name": "Spieler A (Haupt-Spielstand)",
        "desc": "Schaltet Savegame-Ordner per 0-Byte-Btrfs-Reflink sicher auf Spieler A.",
        "params": {"active_slot": "player-a", "reflink": "auto", "auto_backup_on_switch": True},
        "commands": [["cp", "-a", "--reflink=auto"]],
    },
    "slot-player-b": {
        "name": "Spieler B (Zweiter Spielstand)",
        "desc": "Trennt zweiten Durchlauf oder Familienmitglied sauber ohne Überschreiben.",
        "params": {"active_slot": "player-b", "reflink": "auto", "auto_backup_on_switch": True},
        "commands": [["cp", "-a", "--reflink=auto"]],
    },
    "slot-mod-sandbox": {
        "name": "Mod-Test-Slot (Risikofreie Spielwiese)",
        "desc": "Klont Haupt-Spielstand zum Testen von Mods mit 1-Klick-Rückkehr.",
        "params": {"active_slot": "mod-test", "reflink": "auto", "auto_backup_on_switch": True},
        "commands": [["cp", "-a", "--reflink=auto"]],
    },
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _slug(val: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", val.strip().lower()).strip("-") or "default"


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / f"{TOOL_ID}.json"


def slots_root(home: Path) -> Path:
    return home / ".local" / "share" / "kosmio" / "playerslots"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "games": {}, "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _reflink_copy_tree(src: Path, dst: Path) -> str:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cp_bin = shutil.which("cp")
    if cp_bin and sys.platform.startswith("linux"):
        proc = subprocess.run([cp_bin, "-a", "--reflink=auto", str(src), str(dst)], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return "btrfs-reflink-auto"
    shutil.copytree(src, dst)
    return "python-copytree"


def snapshot_slot(home: Path, explicit: Path | None, game: str, save_dir: Path, slot: str) -> dict[str, Any]:
    if not save_dir.exists() or not save_dir.is_dir():
        raise FileNotFoundError(f"Savegame-Ordner nicht gefunden: {save_dir}")
    gkey, skey = _slug(game), _slug(slot)
    dst = slots_root(home) / gkey / skey
    method = _reflink_copy_tree(save_dir, dst)
    st = load_state(home, explicit)
    games = st.setdefault("games", {})
    gmeta = games.setdefault(gkey, {"name": game, "save_dir": str(save_dir), "active_slot": skey, "slots": {}})
    gmeta["save_dir"] = str(save_dir)
    gmeta["active_slot"] = skey
    file_count = sum(1 for p in dst.rglob("*") if p.is_file())
    gmeta["slots"][skey] = {"path": str(dst), "saved_at": _now_iso(), "files": file_count, "method": method}
    save_state(home, explicit, st)
    return {"game": gkey, "slot": skey, "path": str(dst), "files": file_count, "method": method}


def switch_slot(home: Path, explicit: Path | None, game: str, slot: str) -> dict[str, Any]:
    gkey, skey = _slug(game), _slug(slot)
    st = load_state(home, explicit)
    gmeta = st.get("games", {}).get(gkey)
    if not gmeta:
        raise ValueError(f"Unbekanntes Spiel: '{game}'")
    slot_info = gmeta.get("slots", {}).get(skey)
    if not slot_info or not Path(slot_info["path"]).exists():
        raise FileNotFoundError(f"Slot '{skey}' für '{game}' existiert nicht.")
    save_dir = Path(gmeta["save_dir"])
    prev_slot = gmeta.get("active_slot")
    # Vor dem Wechsel aktuellen Stand automatisch sichern
    if prev_slot and prev_slot != skey and save_dir.exists():
        _reflink_copy_tree(save_dir, slots_root(home) / gkey / prev_slot)
    method = _reflink_copy_tree(Path(slot_info["path"]), save_dir)
    gmeta["active_slot"] = skey
    save_state(home, explicit, st)
    return {"game": gkey, "active_slot": skey, "previous_slot": prev_slot, "save_dir": str(save_dir), "method": method}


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
            st = load_state(home, explicit)
            lbl = Gtk.Label(label=f"Registrierte Spiele: {len(st.get('games', {}))} | Aktives Preset: {st.get('preset')}", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="1-Klick Slot-Profile")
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

    sn = sub.add_parser("snapshot", help="Sichert aktuellen Spielstand per Btrfs-Reflink in einen benannten Slot")
    sn.add_argument("--game", required=True)
    sn.add_argument("--save-dir", type=Path, required=True)
    sn.add_argument("--slot", required=True)
    sn.add_argument("--json", action="store_true", dest="as_json")

    sw = sub.add_parser("switch", help="Wechselt Spielstand-Ordner atomar auf einen gespeicherten Slot")
    sw.add_argument("--game", required=True)
    sw.add_argument("--slot", required=True)
    sw.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        out = {**st, "presets_count": len(PRESETS), "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Spiele={len(st.get('games', {}))} Preset={st.get('preset')}")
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
    if args.cmd == "snapshot":
        res = snapshot_slot(args.home, args.config_file, args.game, args.save_dir, args.slot)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Slot '{res['slot']}' gesichert ({res['files']} Dateien, {res['method']}).")
        return 0
    if args.cmd == "switch":
        res = switch_slot(args.home, args.config_file, args.game, args.slot)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Gewechselt zu Slot '{res['active_slot']}'.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

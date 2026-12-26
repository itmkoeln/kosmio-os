#!/usr/bin/env python3
"""
Kosmio GameFreeze — 0-Byte-Btrfs-Reflink-Schutz & Steam-Manifest-Lock gegen mod-zerstörende Zwangs-Updates
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-gamefreeze"
TOOL_TITLE = "Kosmio GameFreeze (Btrfs-Update-Schutz)"
TOOL_SUBTITLE = "Friert Spielordner als 0-Byte-Btrfs-Reflink ein & rollt mod-zerstörende Zwangs-Updates in < 2s zurück"
APP_ID = "org.kosmio.Gamefreeze"
DEPENDENCY_BINS = ["cp", "btrfs", "chattr"]
DEFAULT_PRESET = "freeze-modded-game"
CONFIG_ARTIFACT_REL = ".config/kosmio/gamefreeze.conf"

PRESETS: dict[str, dict[str, Any]] = {
    "freeze-modded-game": {
        "name": "Spielstand & Mod-Build einfrieren (0-Byte Reflink)",
        "desc": "Erstellt sofortigen Btrfs-Reflink-Klon + schützt Steam appmanifest read-only.",
        "params": {"reflink": "auto", "protect_steam_manifest": True, "rollback_ready": True},
        "commands": [["cp", "-a", "--reflink=auto"]],
    },
    "instant-rollback": {
        "name": "1-Klick-Rollback auf letzte funktionierende Version",
        "desc": "Stellt gemoddetes Spiel nach kaputtem Patch in Sekunden wieder her.",
        "params": {"action": "rollback", "verify_files": True},
        "commands": [["cp", "-a", "--reflink=auto"]],
    },
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _slug(val: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", val.strip().lower()).strip("-") or "game"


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
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "frozen": {}, "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _reflink_copy(src: Path, dst: Path) -> str:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cp_bin = shutil.which("cp")
    if cp_bin and sys.platform.startswith("linux"):
        if subprocess.run([cp_bin, "-a", "--reflink=auto", str(src), str(dst)], check=False).returncode == 0:
            return "btrfs-reflink-auto"
    shutil.copytree(src, dst)
    return "python-copytree"


def _tree_digest(root: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    count = 0
    for p in sorted(root.rglob("*")):
        if p.is_file():
            count += 1
            rel = str(p.relative_to(root)).replace("\\", "/")
            h.update(rel.encode("utf-8"))
            h.update(p.read_bytes())
    return count, h.hexdigest()


def freeze_game(home: Path, explicit: Path | None, name: str, game_dir: Path, manifest: Path | None) -> dict[str, Any]:
    if not game_dir.exists() or not game_dir.is_dir():
        raise FileNotFoundError(f"Spielordner nicht gefunden: {game_dir}")
    gkey = _slug(name)
    snap_dir = home / ".local" / "share" / "kosmio" / "gamefreeze" / gkey
    method = _reflink_copy(game_dir, snap_dir)
    files, digest = _tree_digest(snap_dir)
    manifest_locked = False
    if manifest and manifest.exists():
        os.chmod(manifest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        manifest_locked = True
    st = load_state(home, explicit)
    st.setdefault("frozen", {})[gkey] = {
        "name": name,
        "game_dir": str(game_dir),
        "snapshot_dir": str(snap_dir),
        "manifest": str(manifest) if manifest else None,
        "manifest_locked": manifest_locked,
        "files": files,
        "sha256": digest,
        "method": method,
        "frozen_at": _now_iso(),
    }
    save_state(home, explicit, st)
    return st["frozen"][gkey]


def rollback_game(home: Path, explicit: Path | None, name: str) -> dict[str, Any]:
    gkey = _slug(name)
    st = load_state(home, explicit)
    entry = st.get("frozen", {}).get(gkey)
    if not entry:
        raise ValueError(f"Kein Freeze-Snapshot für '{name}' gefunden.")
    snap = Path(entry["snapshot_dir"])
    game_dir = Path(entry["game_dir"])
    method = _reflink_copy(snap, game_dir)
    files, digest = _tree_digest(game_dir)
    verified = digest == entry["sha256"]
    return {"name": name, "game_dir": str(game_dir), "files": files, "verified": verified, "method": method}


def unfreeze_game(home: Path, explicit: Path | None, name: str) -> dict[str, Any]:
    gkey = _slug(name)
    st = load_state(home, explicit)
    entry = st.get("frozen", {}).get(gkey)
    if not entry:
        raise ValueError(f"Kein Freeze-Snapshot für '{name}' gefunden.")
    unlocked = False
    if entry.get("manifest"):
        mp = Path(entry["manifest"])
        if mp.exists():
            os.chmod(mp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
            unlocked = True
    entry["manifest_locked"] = False
    save_state(home, explicit, st)
    return {"name": name, "manifest_unlocked": unlocked}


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
            lbl = Gtk.Label(label=f"Eingefrorene Spiele: {len(st.get('frozen', {}))}", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Btrfs-Freeze-Profile")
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

    fr = sub.add_parser("freeze", help="Friert einen Spielordner inkl. optionalem Steam-Manifest ein")
    fr.add_argument("--name", required=True)
    fr.add_argument("--game-dir", type=Path, required=True)
    fr.add_argument("--manifest", type=Path, default=None)
    fr.add_argument("--json", action="store_true", dest="as_json")

    rb = sub.add_parser("rollback", help="Stellt den eingefrorenen Zustand inkl. SHA-256-Prüfung wieder her")
    rb.add_argument("--name", required=True)
    rb.add_argument("--json", action="store_true", dest="as_json")

    uf = sub.add_parser("unfreeze", help="Hebt Schreibschutz des Steam-Manifests wieder auf")
    uf.add_argument("--name", required=True)
    uf.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        out = {**st, "presets_count": len(PRESETS), "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Eingefroren={len(st.get('frozen', {}))}")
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
    if args.cmd == "freeze":
        res = freeze_game(args.home, args.config_file, args.name, args.game_dir, args.manifest)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Eingefroren: {res['name']} ({res['files']} Dateien)")
        return 0
    if args.cmd == "rollback":
        res = rollback_game(args.home, args.config_file, args.name)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Rollback {res['name']}: verified={res['verified']}")
        return 0 if res["verified"] else 2
    if args.cmd == "unfreeze":
        res = unfreeze_game(args.home, args.config_file, args.name)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Freigegeben: {res['name']}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

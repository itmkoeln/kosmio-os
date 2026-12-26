#!/usr/bin/env python3
"""
Kosmio OS Proton-/Wine-Prefix- & Spiele-Mod-Werkstatt (kosmio-modhub)
Copyright © 2026 Thomas Müller (itm)

Grafische & CLI-Steuerung für Wine-/Proton-Prefixes & Btrfs-Reflink-Mod-Profile:
  - Scannt Steam Proton compatdata, Lutris & Kosmio Wine-Prefixes
  - 1-Klick Winetricks-Pakete (vcrun2022, d3dx9, d3dcompiler_47, dotnet48, physx)
  - Spiel-Umgebungsvariablen (HDR, FSR, DLSS/NVAPI, MangoHud, Wayland-Wine)
  - Btrfs-Reflink-Mod-Profile: Mods ohne doppelten Speicherverbrauch sichern, aktivieren & 1-Klick-Reset
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

WINETRICKS_PRESETS: dict[str, tuple[str, list[str]]] = {
    "dx9-classic": ("DirectX 9 + Compiler (Klassiker & Mods)", ["d3dx9", "d3dcompiler_43", "d3dcompiler_47"]),
    "vcredist-all": ("Visual C++ Runtimes (2015–2022)", ["vcrun2022"]),
    "dotnet48": (".NET Framework 4.8 (Mod-Manager & Launcher)", ["dotnet48"]),
    "fonts-core": ("Windows Core-Fonts & ClearType", ["corefonts"]),
    "physx": ("NVIDIA PhysX Legacy Runtime", ["physx"]),
}

LAUNCH_PRESETS: dict[str, dict[str, str]] = {
    "hdr-wayland": {"ENABLE_HDR_WSI": "1", "DXVK_HDR": "1"},
    "dlss-nvapi": {"PROTON_ENABLE_NVAPI": "1", "PROTON_HIDE_NVIDIA_GPU": "0"},
    "fsr-upscale": {"WINE_FULLSCREEN_FSR": "1", "WINE_FULLSCREEN_FSR_STRENGTH": "2"},
    "gamemode-perf": {"GAMEMODERUN": "1", "MANGOHUD": "1"},
}


def default_state_dir() -> Path:
    return Path.home() / ".local" / "share" / "kosmio" / "modhub"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", text.lower()).strip("-") or "game"


def _copy_reflink_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix" and shutil.which("cp"):
        p = subprocess.run(["cp", "-a", "--reflink=auto", str(src), str(dst)], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return
    shutil.copytree(src, dst)


def discover_prefixes(home: Path) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    candidates = [
        ("Kosmio Standard Wine", home / ".local" / "share" / "kosmio" / "winprefix"),
        ("Standard Wine (~/.wine)", home / ".wine"),
    ]
    for label, p in candidates:
        if (p / "drive_c").exists():
            found.append({"name": label, "engine": "wine", "path": str(p)})
    compat = home / ".local" / "share" / "Steam" / "steamapps" / "compatdata"
    if compat.exists():
        for app_dir in sorted(compat.iterdir()):
            pfx = app_dir / "pfx"
            if (pfx / "drive_c").exists():
                found.append({"name": f"Steam AppID {app_dir.name}", "engine": "proton", "path": str(pfx)})
    return found


def load_profiles(state_dir: Path) -> dict[str, Any]:
    pf = state_dir / "profiles.json"
    if not pf.exists():
        return {"games": {}}
    try:
        data = json.loads(pf.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and "games" in data else {"games": {}}
    except (OSError, json.JSONDecodeError):
        return {"games": {}}


def save_profiles(state_dir: Path, data: dict[str, Any]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "profiles.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_init_game(name: str, game_dir: Path, state_dir: Path, dry_run: bool) -> int:
    if not game_dir.exists():
        print(f"[FEHLER] Spielordner nicht gefunden: {game_dir}", file=sys.stderr)
        return 1
    gid = _slug(name)
    vanilla_dir = state_dir / "vanilla" / gid
    print(f"[ModHub] Sichere Vanilla-Basis (Btrfs-Reflink) für '{name}' ({game_dir} -> {vanilla_dir})")
    if dry_run:
        return 0
    _copy_reflink_tree(game_dir, vanilla_dir)
    data = load_profiles(state_dir)
    data["games"][gid] = {
        "name": name,
        "game_dir": str(game_dir),
        "vanilla_dir": str(vanilla_dir),
        "active_mods": [],
        "env": {},
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    save_profiles(state_dir, data)
    return 0


def cmd_apply_mod(game_id: str, mod_dir: Path, mod_name: str, state_dir: Path, dry_run: bool) -> int:
    data = load_profiles(state_dir)
    game = data["games"].get(game_id)
    if not game:
        print(f"[FEHLER] Spiel-ID unbekannt (zuerst init-game ausführen): {game_id}", file=sys.stderr)
        return 1
    if not mod_dir.exists():
        print(f"[FEHLER] Mod-Ordner nicht gefunden: {mod_dir}", file=sys.stderr)
        return 1
    target_dir = Path(game["game_dir"])
    print(f"[ModHub] Aktiviere Mod '{mod_name}' per Reflink in {target_dir}")
    if dry_run:
        return 0
    for src in mod_dir.rglob("*"):
        if src.is_file():
            rel = src.relative_to(mod_dir)
            dst = target_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if os.name == "posix" and shutil.which("cp"):
                subprocess.run(["cp", "-f", "--reflink=auto", str(src), str(dst)], check=False)
            else:
                shutil.copy2(src, dst)
    if mod_name not in game["active_mods"]:
        game["active_mods"].append(mod_name)
    game["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    save_profiles(state_dir, data)
    return 0


def cmd_reset_vanilla(game_id: str, state_dir: Path, dry_run: bool) -> int:
    data = load_profiles(state_dir)
    game = data["games"].get(game_id)
    if not game:
        print(f"[FEHLER] Spiel-ID unbekannt: {game_id}", file=sys.stderr)
        return 1
    vanilla = Path(game["vanilla_dir"])
    target = Path(game["game_dir"])
    print(f"[ModHub] 1-Klick-Reset auf Vanilla-Basis: {vanilla} -> {target}")
    if dry_run:
        return 0
    if not vanilla.exists():
        print(f"[FEHLER] Vanilla-Snapshot fehlt: {vanilla}", file=sys.stderr)
        return 1
    _copy_reflink_tree(vanilla, target)
    game["active_mods"] = []
    game["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    save_profiles(state_dir, data)
    return 0


def cmd_set_env(game_id: str, preset: str, pairs: list[str], state_dir: Path, dry_run: bool) -> int:
    data = load_profiles(state_dir)
    game = data["games"].get(game_id)
    if not game:
        print(f"[FEHLER] Spiel-ID unbekannt: {game_id}", file=sys.stderr)
        return 1
    env_map = dict(game.get("env", {}))
    if preset and preset in LAUNCH_PRESETS:
        env_map.update(LAUNCH_PRESETS[preset])
    for kv in pairs:
        if "=" in kv:
            k, v = kv.split("=", 1)
            env_map[k.strip()] = v.strip()
    launch_str = " ".join(f"{k}={v}" for k, v in sorted(env_map.items())) + " %command%"
    print(f"[ModHub/Env] Steam/Lutris Startoptionen für '{game['name']}': {launch_str}")
    if dry_run:
        return 0
    game["env"] = env_map
    game["launch_options"] = launch_str
    save_profiles(state_dir, data)
    return 0


def cmd_winetricks(prefix: Path, preset: str, dry_run: bool) -> int:
    _, verbs = WINETRICKS_PRESETS[preset]
    cmd = ["winetricks", "-q", *verbs]
    print(f"[ModHub/Prefix] WINEPREFIX={prefix} {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("winetricks"):
        print("[FEHLER] winetricks nicht installiert.", file=sys.stderr)
        return 1
    env = dict(os.environ)
    env["WINEPREFIX"] = str(prefix)
    return subprocess.run(cmd, env=env, check=False).returncode


def collect_status(state_dir: Path, home: Path) -> dict[str, Any]:
    data = load_profiles(state_dir)
    prefixes = discover_prefixes(home)
    return {
        "tool": "Kosmio Proton-/Wine-Prefix- & Spiele-Mod-Werkstatt",
        "state_dir": str(state_dir),
        "winetricks_available": bool(shutil.which("winetricks")),
        "prefixes_count": len(prefixes),
        "prefixes": prefixes,
        "managed_games_count": len(data["games"]),
        "managed_games": data["games"],
        "winetricks_presets": {k: v[0] for k, v in WINETRICKS_PRESETS.items()},
        "launch_presets": list(LAUNCH_PRESETS.keys()),
    }


def cmd_status(state_dir: Path, home: Path, as_json: bool) -> int:
    st = collect_status(state_dir, home)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Proton-/Wine-Prefix- & Mod-Werkstatt ===")
    print(f"Erkannte Prefixes : {st['prefixes_count']} | Verwaltete Mod-Spiele: {st['managed_games_count']}")
    for gid, g in st["managed_games"].items():
        print(f"  - [{gid}] {g['name']} | Aktive Mods: {', '.join(g['active_mods']) or 'Vanilla'}")
    return 0


def run_gtk4_gui(state_dir: Path, home: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioModHubApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.ModHub")

        def do_activate(self) -> None:
            st = collect_status(state_dir, home)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Proton-Prefix- & Spiele-Mod-Werkstatt")
            win.set_default_size(920, 660)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio ModHub", subtitle="Wine/Proton-Prefixes • Winetricks • Btrfs-Reflink-Mod-Profile & 1-Klick-Vanilla-Reset"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_pfx = Adw.PreferencesGroup(title=f"Wine-/Proton-Prefix-Werkstatt ({st['prefixes_count']} erkannt)")
            self.pfx_paths = [p["path"] for p in st["prefixes"]] or [str(home / ".local" / "share" / "kosmio" / "winprefix")]
            self.dd_pfx = Gtk.DropDown.new_from_strings([f"{p['name']} ({p['path']})" for p in st["prefixes"]] or ["Standard Kosmio Wine-Prefix"])
            r_p = Adw.ActionRow(title="Ziel-Prefix")
            r_p.add_suffix(self.dd_pfx)
            self.wt_keys = list(WINETRICKS_PRESETS.keys())
            self.dd_wt = Gtk.DropDown.new_from_strings([WINETRICKS_PRESETS[k][0] for k in self.wt_keys])
            r_w = Adw.ActionRow(title="Winetricks-Laufzeitpaket")
            r_w.add_suffix(self.dd_wt)
            grp_pfx.add(r_p)
            grp_pfx.add(r_w)
            box.append(grp_pfx)

            b_wt = Gtk.Button(label="Winetricks-Paket in Prefix installieren")
            b_wt.add_css_class("suggested-action")
            b_wt.connect("clicked", lambda *_: (cmd_winetricks(Path(self.pfx_paths[int(self.dd_pfx.get_selected())]), self.wt_keys[int(self.dd_wt.get_selected())], False), self.lbl.set_text("Winetricks-Paket ausgeführt.")))
            box.append(b_wt)

            grp_mod = Adw.PreferencesGroup(title="Btrfs-Reflink Mod-Verwaltung (0 doppelter Speicherverbrauch)")
            self.ent_gname = Adw.EntryRow(title="Spielname (z. B. Skyrim SE)")
            self.ent_gdir = Adw.EntryRow(title="Spielordner-Pfad")
            self.ent_mdir = Adw.EntryRow(title="Mod-Ordner-Pfad (optional zum Aktivieren)")
            for w in (self.ent_gname, self.ent_gdir, self.ent_mdir):
                grp_mod.add(w)
            box.append(grp_mod)

            m_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_init = Gtk.Button(label="Vanilla-Basis sichern (Reflink)")
            b_init.connect("clicked", lambda *_: (cmd_init_game(self.ent_gname.get_text().strip(), Path(self.ent_gdir.get_text().strip()), state_dir, False), self.lbl.set_text("Vanilla-Reflink-Basis erstellt.")))
            b_mod = Gtk.Button(label="Mod aktivieren")
            b_mod.connect("clicked", lambda *_: (cmd_apply_mod(_slug(self.ent_gname.get_text().strip()), Path(self.ent_mdir.get_text().strip()), Path(self.ent_mdir.get_text().strip()).name, state_dir, False), self.lbl.set_text("Mod aktiviert.")))
            b_rst = Gtk.Button(label="1-Klick-Reset auf Vanilla")
            b_rst.add_css_class("destructive-action")
            b_rst.connect("clicked", lambda *_: (cmd_reset_vanilla(_slug(self.ent_gname.get_text().strip()), state_dir, False), self.lbl.set_text("Spiel auf Vanilla-Stand zurückgesetzt.")))
            for b in (b_init, b_mod, b_rst):
                m_row.append(b)
            box.append(m_row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioModHubApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-modhub", description="Kosmio OS Proton-/Wine-Prefix- & Spiele-Mod-Werkstatt")
    parser.add_argument("--state-dir", default=str(default_state_dir()))
    parser.add_argument("--home", default=str(Path.home()))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Erkannte Prefixes & Mod-Spiele anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_in = sub.add_parser("init-game", help="Vanilla-Reflink-Basis eines Spielordners anlegen")
    p_in.add_argument("--name", required=True)
    p_in.add_argument("--game-dir", required=True)

    p_am = sub.add_parser("apply-mod", help="Mod-Ordner per Reflink über ein Spiel legen")
    p_am.add_argument("--game-id", required=True)
    p_am.add_argument("--mod-dir", required=True)
    p_am.add_argument("--mod-name", required=True)

    p_rs = sub.add_parser("reset-vanilla", help="Spiel per 1-Klick auf die Vanilla-Basis zurücksetzen")
    p_rs.add_argument("--game-id", required=True)

    p_ev = sub.add_parser("set-env", help="Steam/Lutris Startoptionen & Umgebungsvariablen erzeugen")
    p_ev.add_argument("--game-id", required=True)
    p_ev.add_argument("--preset", choices=list(LAUNCH_PRESETS.keys()), default="")
    p_ev.add_argument("--var", action="append", default=[])

    p_wt = sub.add_parser("winetricks", help="Winetricks-Laufzeitpaket in einem Prefix installieren")
    p_wt.add_argument("--prefix", required=True)
    p_wt.add_argument("--preset", choices=list(WINETRICKS_PRESETS.keys()), required=True)

    args = parser.parse_args(argv)
    state_dir = Path(args.state_dir)
    home = Path(args.home)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(state_dir, home)
        except Exception as exc:
            print(f"[ModHub] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(state_dir, home, False)

    if args.command in (None, "status"):
        return cmd_status(state_dir, home, getattr(args, "json", False))
    if args.command == "init-game":
        return cmd_init_game(args.name, Path(args.game_dir), state_dir, args.dry_run)
    if args.command == "apply-mod":
        return cmd_apply_mod(args.game_id, Path(args.mod_dir), args.mod_name, state_dir, args.dry_run)
    if args.command == "reset-vanilla":
        return cmd_reset_vanilla(args.game_id, state_dir, args.dry_run)
    if args.command == "set-env":
        return cmd_set_env(args.game_id, args.preset, args.var, state_dir, args.dry_run)
    if args.command == "winetricks":
        return cmd_winetricks(Path(args.prefix), args.preset, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

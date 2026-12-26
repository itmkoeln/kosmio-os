#!/usr/bin/env python3
"""
Kosmio OS Arcade — Zentraler Multi-Welt-Spiele-Launcher (kosmio-arcade)

Vereint alle Spielewelten von Kosmio OS in einer einheitlichen GTK4/Libadwaita-Bibliothek:
  - BYO Windows 3.11–Vista Legacy Spiele (`~/.local/share/kosmio/winlegacy/games.json`)
  - Steam (`~/.local/share/Steam/steamapps/appmanifest_*.acf`)
  - Lutris (Kosmio LucasArts/Retro YAML-Skripte & Lutris-Katalog)
  - Heroic Games Launcher (`~/.config/heroic/legendaryConfig/legendary/installed.json`)
  - DOSBox, ScummVM & RetroArch

Features:
  - Einheitliche Suche, Plattform-Filter, Favoriten & lokales Spielzeit-Tracking
  - 1-Klick-Start inkl. optionalem Pre-Launch-Backup (`kosmio-gamevault`) oder QCOW2-Snapshot (WinLegacy)
  - Direktsprung zu Controller-Hub (`kosmio-gamepad-tablet`), Passthrough (`kosmio-passthrough`) & WinLegacy
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PLATFORMS: dict[str, str] = {
    "winlegacy": "Windows 3.11–Vista Legacy (BYO-VM)",
    "steam": "Steam / Proton",
    "lutris": "Lutris / Wine",
    "heroic": "Heroic (Epic / GOG / Amazon)",
    "dosbox": "DOSBox / LucasArts",
    "scummvm": "ScummVM Klassiker",
    "retroarch": "RetroArch Emulatoren",
}


def state_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "share" / "kosmio" / "arcade" / "library-state.json"


def load_state(home: Path | None = None) -> dict[str, Any]:
    p = state_path(home)
    if not p.exists():
        return {"favorites": [], "playtime_minutes": {}, "last_played": {}, "custom_games": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return {
            "favorites": list(data.get("favorites", [])),
            "playtime_minutes": dict(data.get("playtime_minutes", {})),
            "last_played": dict(data.get("last_played", {})),
            "custom_games": list(data.get("custom_games", [])),
        }
    except Exception:
        return {"favorites": [], "playtime_minutes": {}, "last_played": {}, "custom_games": []}


def save_state(state: dict[str, Any], home: Path | None = None) -> None:
    p = state_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _discover_winlegacy(home: Path) -> list[dict[str, Any]]:
    cat = home / ".local" / "share" / "kosmio" / "winlegacy" / "games.json"
    if not cat.exists():
        return []
    out: list[dict[str, Any]] = []
    try:
        raw = json.loads(cat.read_text(encoding="utf-8"))
        for g in raw.get("games", []):
            gid = str(g.get("id", ""))
            if not gid:
                continue
            out.append(
                {
                    "id": f"winlegacy:{gid}",
                    "platform": "winlegacy",
                    "title": str(g.get("title", gid)),
                    "subtitle": f"VM: {g.get('vm', '')} ({g.get('mode', 'winxp')})",
                    "vm": str(g.get("vm", "")),
                    "launch_cmd": ["kosmio-winlegacy", "launch-game", "--id", gid],
                }
            )
    except Exception:
        return []
    return out


def _discover_steam(home: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for base in (home / ".local" / "share" / "Steam" / "steamapps", home / ".steam" / "steam" / "steamapps"):
        if not base.exists():
            continue
        for acf in sorted(base.glob("appmanifest_*.acf")):
            try:
                txt = acf.read_text(encoding="utf-8", errors="ignore")
                m_id = re.search(r'"appid"\s+"(\d+)"', txt)
                m_nm = re.search(r'"name"\s+"([^"]+)"', txt)
                if not (m_id and m_nm):
                    continue
                appid, name = m_id.group(1), m_nm.group(1)
                if appid in seen or "proton" in name.lower() or "steam linux runtime" in name.lower():
                    continue
                seen.add(appid)
                out.append(
                    {
                        "id": f"steam:{appid}",
                        "platform": "steam",
                        "title": name,
                        "subtitle": f"Steam AppID {appid}",
                        "launch_cmd": ["steam", f"steam://rungameid/{appid}"],
                    }
                )
            except Exception:
                continue
    return out


def _discover_heroic(home: Path) -> list[dict[str, Any]]:
    inst = home / ".config" / "heroic" / "legendaryConfig" / "legendary" / "installed.json"
    if not inst.exists():
        return []
    out: list[dict[str, Any]] = []
    try:
        data = json.loads(inst.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for app_name, meta in sorted(data.items()):
                title = str(meta.get("title") or app_name) if isinstance(meta, dict) else str(app_name)
                out.append(
                    {
                        "id": f"heroic:{app_name}",
                        "platform": "heroic",
                        "title": title,
                        "subtitle": f"Heroic / Epic ({app_name})",
                        "launch_cmd": ["heroic", f"heroic://launch/{app_name}"],
                    }
                )
    except Exception:
        return []
    return out


def _discover_lutris_and_retro(home: Path, repo_root: Path | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    # Lutris installierte Spiele aus ~/.config/lutris/games/*.yml
    lutris_dir = home / ".config" / "lutris" / "games"
    if lutris_dir.exists():
        for yml in sorted(lutris_dir.glob("*.yml")):
            slug = yml.stem
            out.append(
                {
                    "id": f"lutris:{slug}",
                    "platform": "lutris",
                    "title": slug.replace("-", " ").title(),
                    "subtitle": "Lutris Spielprofil",
                    "launch_cmd": ["lutris", f"lutris:rungame/{slug}"],
                }
            )
    # Kuratierte Kosmio-Retro-Launcher (DOSBox, ScummVM, RetroArch)
    out.extend(
        [
            {
                "id": "dosbox:kosmio-dosbox",
                "platform": "dosbox",
                "title": "DOSBox Classic & LucasArts Umgebung",
                "subtitle": "DOS 6.22 • FluidSynth MIDI • MT-32 / Sound Blaster",
                "launch_cmd": ["kosmio-retro", "dosbox"],
            },
            {
                "id": "scummvm:kosmio-scummvm",
                "platform": "scummvm",
                "title": "ScummVM Point-and-Click Klassiker",
                "subtitle": "Monkey Island, Day of the Tentacle, Indiana Jones",
                "launch_cmd": ["kosmio-retro", "scummvm"],
            },
            {
                "id": "retroarch:kosmio-retroarch",
                "platform": "retroarch",
                "title": "RetroArch Multi-Konsolen-Hub",
                "subtitle": "SNES, GBA, Mega Drive & Shader-Filter",
                "launch_cmd": ["kosmio-gaming", "launch-retroarch"],
            },
        ]
    )
    return out


def discover_all_games(home: Path | None = None, platform_filter: str | None = None, favorites_only: bool = False) -> list[dict[str, Any]]:
    h = home or Path.home()
    st = load_state(h)
    favs = set(st["favorites"])
    ptimes = st["playtime_minutes"]
    last = st["last_played"]

    games: list[dict[str, Any]] = []
    games.extend(_discover_winlegacy(h))
    games.extend(_discover_steam(h))
    games.extend(_discover_heroic(h))
    games.extend(_discover_lutris_and_retro(h))
    for cg in st.get("custom_games", []):
        if isinstance(cg, dict) and cg.get("id") and cg.get("title"):
            games.append(cg)

    enriched: list[dict[str, Any]] = []
    for g in games:
        gid = str(g["id"])
        plat = str(g.get("platform", "lutris"))
        if platform_filter and plat != platform_filter:
            continue
        is_fav = gid in favs
        if favorites_only and not is_fav:
            continue
        enriched.append(
            {
                **g,
                "platform_label": PLATFORMS.get(plat, plat),
                "favorite": is_fav,
                "playtime_minutes": int(ptimes.get(gid, 0)),
                "last_played": last.get(gid),
            }
        )
    enriched.sort(key=lambda x: (not x["favorite"], x["platform"], x["title"].lower()))
    return enriched


def cmd_list(as_json: bool, platform: str | None, favorites_only: bool, home: Path | None) -> int:
    games = discover_all_games(home, platform, favorites_only)
    if as_json:
        print(json.dumps({"count": len(games), "platforms": list(PLATFORMS.keys()), "games": games}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio Arcade — Multi-Welt-Spielebibliothek ({len(games)}) ===")
    for g in games:
        star = "★" if g["favorite"] else " "
        mins = g["playtime_minutes"]
        print(f"  {star} [{g['id']}] {g['title']} | {g['platform_label']} | Spielzeit: {mins} Min.")
    return 0


def cmd_favorite(game_id: str, state_flag: str, home: Path | None) -> int:
    st = load_state(home)
    favs = set(st["favorites"])
    if state_flag == "on":
        favs.add(game_id)
    elif state_flag == "off":
        favs.discard(game_id)
    else:
        if game_id in favs:
            favs.remove(game_id)
        else:
            favs.add(game_id)
    st["favorites"] = sorted(favs)
    save_state(st, home)
    print(f"[Arcade] Favorit '{game_id}': {'AKTIV' if game_id in favs else 'ENTFERNT'}")
    return 0


def cmd_log_playtime(game_id: str, minutes: int, home: Path | None) -> int:
    st = load_state(home)
    cur = int(st["playtime_minutes"].get(game_id, 0))
    st["playtime_minutes"][game_id] = cur + max(0, minutes)
    st["last_played"][game_id] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    save_state(st, home)
    print(f"[Arcade] Spielzeit für '{game_id}': {st['playtime_minutes'][game_id]} Min.")
    return 0


def cmd_launch(game_id: str, pre_backup: bool, dry_run: bool, home: Path | None) -> int:
    games = [g for g in discover_all_games(home) if g["id"] == game_id]
    if not games:
        print(f"[FEHLER] Spiel '{game_id}' in Kosmio Arcade nicht gefunden.", file=sys.stderr)
        return 1
    g = games[0]
    cmd = list(g["launch_cmd"])
    if pre_backup:
        if g["platform"] == "winlegacy" and g.get("vm"):
            snap_name = f"pre-launch-{dt.datetime.now().strftime('%Y%m%d-%H%M')}"
            snap_cmd = ["kosmio-winlegacy", "snapshot", "--name", str(g["vm"]), "--action", "create", "--snap", snap_name]
            print(f"[Arcade/Pre-Snapshot] $ {' '.join(snap_cmd)}")
            if not dry_run and shutil.which("kosmio-winlegacy"):
                subprocess.run(snap_cmd, check=False)
        else:
            bk_cmd = ["kosmio-gamevault", "backup-saves", "--sources", "all"]
            print(f"[Arcade/Pre-Backup] $ {' '.join(bk_cmd)}")
            if not dry_run and shutil.which("kosmio-gamevault"):
                subprocess.run(bk_cmd, check=False)

    print(f"[Arcade] Starte '{g['title']}' ({g['platform_label']}): $ {' '.join(cmd)}")
    if not dry_run:
        cmd_log_playtime(game_id, 0, home)
        exe = shutil.which(cmd[0])
        if not exe:
            print(f"[FEHLER] Starter '{cmd[0]}' ist nicht installiert.", file=sys.stderr)
            return 1
        subprocess.Popen([exe, *cmd[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_status(as_json: bool, home: Path | None) -> int:
    games = discover_all_games(home)
    by_plat: dict[str, int] = {k: 0 for k in PLATFORMS}
    for g in games:
        p = str(g["platform"])
        by_plat[p] = by_plat.get(p, 0) + 1
    payload = {
        "tool": "Kosmio Arcade — Multi-Welt-Spiele-Launcher",
        "total_games": len(games),
        "favorites_count": sum(1 for g in games if g["favorite"]),
        "total_playtime_minutes": sum(int(g["playtime_minutes"]) for g in games),
        "by_platform": by_plat,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio Arcade Status ===")
    print(f"Spiele gesamt : {payload['total_games']} (Favoriten: {payload['favorites_count']}, Spielzeit: {payload['total_playtime_minutes']} Min.)")
    for k, cnt in by_plat.items():
        print(f"  - {PLATFORMS[k]:<38} {cnt}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioArcadeApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Arcade")
            self.rows: list[Any] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Arcade — Alle Spielewelten")
            win.set_default_size(960, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Arcade",
                    subtitle="BYO Windows 3.11–Vista Legacy • Steam/Proton • Lutris • Heroic • DOSBox • ScummVM • RetroArch",
                )
            )
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.plat_keys = ["all", *PLATFORMS.keys()]
            self.dd_plat = Gtk.DropDown.new_from_strings(["Alle Plattformen", *[PLATFORMS[k] for k in PLATFORMS]])
            self.dd_plat.connect("notify::selected", lambda *_: self._refresh())
            self.chk_fav = Gtk.CheckButton(label="Nur Favoriten")
            self.chk_fav.connect("toggled", lambda *_: self._refresh())
            self.chk_bk = Gtk.CheckButton(label="Pre-Launch Backup / Snapshot")
            b_ref = Gtk.Button(label="Aktualisieren")
            b_ref.connect("clicked", lambda *_: self._refresh())
            b_ctl = Gtk.Button(label="Controller-Hub")
            b_ctl.connect("clicked", lambda *_: self._open_helper("kosmio-gamepad-tablet"))
            b_pt = Gtk.Button(label="GPU-Durchreichen")
            b_pt.connect("clicked", lambda *_: self._open_helper("kosmio-passthrough"))
            for w in (self.dd_plat, self.chk_fav, self.chk_bk, b_ref, b_ctl, b_pt):
                bar.append(w)
            box.append(bar)

            self.grp = Adw.PreferencesGroup(title="Spielebibliothek")
            box.append(self.grp)
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh()
            win.present()

        def _open_helper(self, tool: str) -> None:
            exe = shutil.which(tool)
            if exe:
                subprocess.Popen([exe, "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        def _refresh(self) -> None:
            for r in self.rows:
                self.grp.remove(r)
            self.rows.clear()
            idx = int(self.dd_plat.get_selected())
            pf = None if idx == 0 else self.plat_keys[idx]
            games = discover_all_games(platform_filter=pf, favorites_only=self.chk_fav.get_active())
            for g in games:
                gid = str(g["id"])
                star = "★ " if g["favorite"] else ""
                r = Adw.ActionRow(
                    title=f"{star}{g['title']}",
                    subtitle=f"{g['platform_label']} • {g.get('subtitle', '')} • Spielzeit: {g['playtime_minutes']} Min.",
                )
                b_fav = Gtk.Button(label="★" if g["favorite"] else "☆", valign=Gtk.Align.CENTER)
                b_fav.connect("clicked", lambda _b, _gid=gid: (cmd_favorite(_gid, "toggle", None), self._refresh()))
                b_go = Gtk.Button(label="Spielen", valign=Gtk.Align.CENTER)
                b_go.add_css_class("suggested-action")
                b_go.connect("clicked", lambda _b, _gid=gid: cmd_launch(_gid, self.chk_bk.get_active(), False, None))
                r.add_suffix(b_fav)
                r.add_suffix(b_go)
                self.grp.add(r)
                self.rows.append(r)

    return int(KosmioArcadeApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-arcade", description="Kosmio OS Arcade — Multi-Welt-Spiele-Launcher")
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Arcade-Bibliothek öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Bibliotheks-Statistik anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_ls = sub.add_parser("list", help="Alle erkannten Spiele auflisten")
    p_ls.add_argument("--json", action="store_true")
    p_ls.add_argument("--platform", choices=list(PLATFORMS.keys()), default=None)
    p_ls.add_argument("--favorites", action="store_true")
    p_ls.add_argument("--home", type=Path, default=None)

    p_fv = sub.add_parser("favorite", help="Favoriten-Status umschalten")
    p_fv.add_argument("--id", required=True)
    p_fv.add_argument("--state", choices=["on", "off", "toggle"], default="toggle")
    p_fv.add_argument("--home", type=Path, default=None)

    p_pt = sub.add_parser("log-playtime", help="Spielzeit in Minuten verbuchen")
    p_pt.add_argument("--id", required=True)
    p_pt.add_argument("--minutes", type=int, required=True)
    p_pt.add_argument("--home", type=Path, default=None)

    p_ln = sub.add_parser("launch", help="Spiel aus Kosmio Arcade starten")
    p_ln.add_argument("--id", required=True)
    p_ln.add_argument("--pre-backup", action="store_true", help="Vor dem Start Savegame-Backup bzw. WinLegacy-Snapshot ausführen")
    p_ln.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Arcade] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, None)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "list":
        return cmd_list(args.json, args.platform, args.favorites, args.home)
    if args.command == "favorite":
        return cmd_favorite(args.id, args.state, args.home)
    if args.command == "log-playtime":
        return cmd_log_playtime(args.id, args.minutes, args.home)
    if args.command == "launch":
        return cmd_launch(args.id, args.pre_backup, args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

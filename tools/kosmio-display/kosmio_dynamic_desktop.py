#!/usr/bin/env python3
"""
Kosmio OS Dynamic Desktop — Tageszeit-Themes & Tier-Wallpaper-Kino (kosmio-dynamic-desktop)

Wie macOS Dynamic Desktop — 100 % offline ohne Cloud-API:
  - Berechnet Sonnenaufgang & Sonnenuntergang astronomisch aus Breiten-/Längengrad & Datum
  - Schaltet alle 11 Kosmio OS-Themes (macOS, Classic Mac, Win 98–11, Ubuntu) automatisch
    morgens auf Light Mode und abends auf Dark Mode um (`kosmio-theme apply`)
  - Rotiert optional stündlich, täglich oder wöchentlich durch alle echten Tier-Wallpapers
    (Full Color oder Greyscale via `kosmio-wallpaper codename`)
  - Richtet einen schlanken `systemd --user` Timer ein + native GTK4/Libadwaita-GUI
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

CITY_PRESETS: dict[str, tuple[str, float, float]] = {
    "berlin": ("Berlin (DE)", 52.5200, 13.4050),
    "muenchen": ("München (DE)", 48.1351, 11.5820),
    "hamburg": ("Hamburg (DE)", 53.5511, 9.9937),
    "wien": ("Wien (AT)", 48.2082, 16.3738),
    "zuerich": ("Zürich (CH)", 47.3769, 8.5417),
    "london": ("London (UK)", 51.5074, -0.1278),
    "newyork": ("New York (US)", 40.7128, -74.0060),
    "tokyo": ("Tokio (JP)", 35.6762, 139.6503),
}

ROTATION_CADENCES: dict[str, str] = {
    "off": "Keine automatische Rotation",
    "hourly": "Stündlich neues Tier-Wallpaper",
    "daily": "Täglich neues Tier-Wallpaper",
    "weekly": "Wöchentlich neues Tier-Wallpaper",
}


def config_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "dynamic-desktop.json"


def default_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "theme": "macos",
        "city": "berlin",
        "lat": 52.5200,
        "lon": 13.4050,
        "rotate_codenames": "daily",
        "wallpaper_tone": "color",
        "rotation_index": 0,
    }


def load_config(home: Path | None = None) -> dict[str, Any]:
    p = config_path(home)
    cfg = default_config()
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def save_config(cfg: dict[str, Any], home: Path | None = None) -> None:
    p = config_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def compute_sun_times(lat: float, lon: float, on_date: dt.date, tz_offset_hours: float = 1.0) -> tuple[float, float]:
    """NOAA-Näherung für lokalen Sonnenaufgang und Sonnenuntergang (Dezimalstunden 0..24, 100 % offline)."""
    n = on_date.timetuple().tm_yday
    gamma = 2.0 * math.pi / 365.0 * (n - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_rad = math.radians(lat)
    zenith_rad = math.radians(90.833)
    cos_ha = (math.cos(zenith_rad) / (math.cos(lat_rad) * math.cos(decl))) - (math.tan(lat_rad) * math.tan(decl))
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha_deg = math.degrees(math.acos(cos_ha))
    sunrise_min = 720.0 - 4.0 * (lon + ha_deg) - eqtime + tz_offset_hours * 60.0
    sunset_min = 720.0 - 4.0 * (lon - ha_deg) - eqtime + tz_offset_hours * 60.0
    return (sunrise_min % 1440.0) / 60.0, (sunset_min % 1440.0) / 60.0


def fmt_hour(h: float) -> str:
    total_m = int(round(h * 60)) % 1440
    return f"{total_m // 60:02d}:{total_m % 60:02d}"


def resolve_day_phase(now: dt.datetime, lat: float, lon: float) -> dict[str, Any]:
    off = now.utcoffset()
    tz_h = (off.total_seconds() / 3600.0) if off is not None else 1.0
    sr, ss = compute_sun_times(lat, lon, now.date(), tz_h)
    cur_h = now.hour + now.minute / 60.0
    is_day = sr <= cur_h < ss
    if is_day and cur_h < sr + 2.0:
        phase = "morning"
    elif is_day and cur_h >= ss - 2.0:
        phase = "evening"
    elif is_day:
        phase = "day"
    else:
        phase = "night"
    return {
        "sunrise": fmt_hour(sr),
        "sunset": fmt_hour(ss),
        "current_time": now.strftime("%H:%M"),
        "phase": phase,
        "recommended_mode": "light" if is_day else "dark",
    }


def _load_codename_ids(repo_root: Path | None = None) -> list[str]:
    candidates = [
        Path("/usr/share/kosmio/codenames.json"),
        Path(__file__).resolve().parent.parent.parent / "releases" / "codenames.json",
    ]
    if repo_root:
        candidates.insert(0, repo_root / "releases" / "codenames.json")
    for p in candidates:
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                return [str(a["codename"]).lower() for a in data.get("animals", []) if a.get("codename")]
            except Exception:
                continue
    return ["lupo", "aglo", "salamandro", "tukano"]


def pick_codename_for_now(cadence: str, now: dt.datetime, codenames: list[str], fallback_index: int = 0) -> str:
    if not codenames:
        return "tukano"
    if cadence == "hourly":
        idx = (now.timetuple().tm_yday * 24 + now.hour) % len(codenames)
    elif cadence == "daily":
        idx = now.timetuple().tm_yday % len(codenames)
    elif cadence == "weekly":
        idx = now.isocalendar()[1] % len(codenames)
    else:
        idx = fallback_index % len(codenames)
    return codenames[idx]


def cmd_apply(now_iso: str | None, dry_run: bool, home: Path | None, repo_root: Path | None = None) -> int:
    cfg = load_config(home)
    now = dt.datetime.fromisoformat(now_iso) if now_iso else dt.datetime.now().astimezone()
    sun = resolve_day_phase(now, float(cfg["lat"]), float(cfg["lon"]))
    mode = sun["recommended_mode"]
    theme = str(cfg.get("theme", "macos"))

    theme_cmd = ["kosmio-theme", "apply", theme, "--mode", mode]
    print(f"[DynamicDesktop] Phase={sun['phase']} ({sun['current_time']} | Aufgang {sun['sunrise']}, Untergang {sun['sunset']}) -> {mode.upper()}")
    print(f"  -> $ {' '.join(theme_cmd)}")
    if not dry_run and shutil.which("kosmio-theme"):
        subprocess.run(theme_cmd, check=False)

    cadence = str(cfg.get("rotate_codenames", "off"))
    if cadence != "off":
        ids = _load_codename_ids(repo_root)
        chosen = pick_codename_for_now(cadence, now, ids, int(cfg.get("rotation_index", 0)))
        tone = str(cfg.get("wallpaper_tone", "color"))
        wp_cmd = ["kosmio-wallpaper", "codename", chosen, "--tone", tone]
        print(f"  -> Tier-Wallpaper-Kino ({cadence}): $ {' '.join(wp_cmd)}")
        if not dry_run and shutil.which("kosmio-wallpaper"):
            subprocess.run(wp_cmd, check=False)
    return 0


def cmd_configure(
    theme: str | None,
    city: str | None,
    lat: float | None,
    lon: float | None,
    rotate: str | None,
    tone: str | None,
    enable_timer: bool | None,
    dry_run: bool,
    home: Path | None,
) -> int:
    cfg = load_config(home)
    if theme:
        cfg["theme"] = theme
    if city and city in CITY_PRESETS:
        cfg["city"] = city
        cfg["lat"], cfg["lon"] = CITY_PRESETS[city][1], CITY_PRESETS[city][2]
    if lat is not None:
        cfg["lat"] = float(lat)
    if lon is not None:
        cfg["lon"] = float(lon)
    if rotate:
        cfg["rotate_codenames"] = rotate
    if tone:
        cfg["wallpaper_tone"] = tone
    if enable_timer is not None:
        cfg["enabled"] = bool(enable_timer)

    print(f"[DynamicDesktop] Konfiguration: Theme={cfg['theme']}, Ort={cfg['city']} ({cfg['lat']:.2f}, {cfg['lon']:.2f}), Rotation={cfg['rotate_codenames']} ({cfg['wallpaper_tone']}), Timer={'AN' if cfg['enabled'] else 'AUS'}")
    if dry_run:
        return 0
    save_config(cfg, home)

    u_dir = (home or Path.home()) / ".config" / "systemd" / "user"
    svc = u_dir / "kosmio-dynamic-desktop.service"
    tmr = u_dir / "kosmio-dynamic-desktop.timer"
    if cfg["enabled"]:
        u_dir.mkdir(parents=True, exist_ok=True)
        svc.write_text(
            "[Unit]\nDescription=Kosmio OS Dynamic Desktop (Tageszeit-Theme & Tier-Wallpaper-Rotation)\n\n"
            "[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-dynamic-desktop apply\n",
            encoding="utf-8",
            newline="\n",
        )
        tmr.write_text(
            "[Unit]\nDescription=Kosmio OS Dynamic Desktop Timer (alle 15 Minuten)\n\n"
            "[Timer]\nOnBootSec=1min\nOnUnitActiveSec=15min\nPersistent=true\n\n"
            "[Install]\nWantedBy=timers.target\n",
            encoding="utf-8",
            newline="\n",
        )
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
            subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-dynamic-desktop.timer"], check=False)
    else:
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "disable", "--now", "kosmio-dynamic-desktop.timer"], check=False)
        for p in (svc, tmr):
            if p.exists():
                p.unlink()
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    return 0


def cmd_status(as_json: bool, now_iso: str | None, home: Path | None, repo_root: Path | None = None) -> int:
    cfg = load_config(home)
    now = dt.datetime.fromisoformat(now_iso) if now_iso else dt.datetime.now().astimezone()
    sun = resolve_day_phase(now, float(cfg["lat"]), float(cfg["lon"]))
    ids = _load_codename_ids(repo_root)
    u_tmr = (home or Path.home()) / ".config" / "systemd" / "user" / "kosmio-dynamic-desktop.timer"
    payload = {
        "tool": "Kosmio OS Dynamic Desktop",
        "config": cfg,
        "sun": sun,
        "timer_unit_installed": u_tmr.exists(),
        "available_codenames_count": len(ids),
        "current_rotation_codename": pick_codename_for_now(str(cfg["rotate_codenames"]), now, ids),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Dynamic Desktop (Tageszeit-Themes & Tier-Kino) ===")
    print(f"Status        : {'AKTIV (systemd Timer)' if cfg['enabled'] else 'Manuell'} | Theme: {cfg['theme']}")
    print(f"Sonnenstand   : Aufgang {sun['sunrise']} | Untergang {sun['sunset']} | Jetzt: {sun['current_time']} -> {sun['recommended_mode'].upper()}")
    print(f"Tier-Kino     : {cfg['rotate_codenames']} ({cfg['wallpaper_tone']}) -> aktuell: {payload['current_rotation_codename']} ({len(ids)} Tiere)")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioDynamicDesktopApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.DynamicDesktop")

        def do_activate(self) -> None:
            cfg = load_config()
            sun = resolve_day_phase(dt.datetime.now().astimezone(), float(cfg["lat"]), float(cfg["lon"]))
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Dynamic Desktop — Tageszeit-Themes & Tier-Kino")
            win.set_default_size(820, 600)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Dynamic Desktop",
                    subtitle=f"Sonnenaufgang {sun['sunrise']} • Sonnenuntergang {sun['sunset']} • Empfohlen: {sun['recommended_mode'].upper()}",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Automatischer Light/Dark-Wechsel & Tier-Wallpaper-Rotation")

            self.sw_en = Adw.SwitchRow(title="Automatischen 15-Minuten-Timer aktivieren", subtitle="Wechselt Light/Dark-Theme exakt nach Sonnenstand (100 % offline)")
            self.sw_en.set_active(bool(cfg["enabled"]))

            self.themes = ["macos", "classic-macos", "win11", "win10", "win8", "win7", "winvista", "winxp", "win2000", "win98", "ubuntu"]
            self.dd_theme = Gtk.DropDown.new_from_strings(self.themes)
            if cfg["theme"] in self.themes:
                self.dd_theme.set_selected(self.themes.index(cfg["theme"]))
            r_th = Adw.ActionRow(title="Basis-OS-Theme")
            r_th.add_suffix(self.dd_theme)

            self.cities = list(CITY_PRESETS.keys())
            self.dd_city = Gtk.DropDown.new_from_strings([CITY_PRESETS[k][0] for k in self.cities])
            if cfg["city"] in self.cities:
                self.dd_city.set_selected(self.cities.index(cfg["city"]))
            r_ct = Adw.ActionRow(title="Standort (für Offline-Sonnenstand)")
            r_ct.add_suffix(self.dd_city)

            self.rot_keys = list(ROTATION_CADENCES.keys())
            self.dd_rot = Gtk.DropDown.new_from_strings([ROTATION_CADENCES[k] for k in self.rot_keys])
            if cfg["rotate_codenames"] in self.rot_keys:
                self.dd_rot.set_selected(self.rot_keys.index(cfg["rotate_codenames"]))
            r_rot = Adw.ActionRow(title="Tier-Wallpaper-Rotation (alle 39 Tiere)")
            r_rot.add_suffix(self.dd_rot)

            self.tones = ["color", "greyscale"]
            self.dd_tone = Gtk.DropDown.new_from_strings(["Full Color (Echte Tierfotografie)", "Greyscale (Schwarzweiß-Edition)"])
            self.dd_tone.set_selected(1 if cfg["wallpaper_tone"] == "greyscale" else 0)
            r_tn = Adw.ActionRow(title="Wallpaper-Farbstil")
            r_tn.add_suffix(self.dd_tone)

            for w in (self.sw_en, r_th, r_ct, r_rot, r_tn):
                grp.add(w)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_save = Gtk.Button(label="Speichern & Timer konfigurieren")
            b_save.add_css_class("suggested-action")
            b_save.connect("clicked", self._on_save)
            b_now = Gtk.Button(label="Jetzt sofort anwenden")
            b_now.connect("clicked", lambda *_: cmd_apply(None, False, None))
            row.append(b_save)
            row.append(b_now)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_save(self, _b: Any) -> None:
            cmd_configure(
                self.themes[int(self.dd_theme.get_selected())],
                self.cities[int(self.dd_city.get_selected())],
                None,
                None,
                self.rot_keys[int(self.dd_rot.get_selected())],
                self.tones[int(self.dd_tone.get_selected())],
                self.sw_en.get_active(),
                False,
                None,
            )
            self.lbl.set_text("Gespeichert & Dynamic-Desktop-Timer aktualisiert.")

    return int(KosmioDynamicDesktopApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-dynamic-desktop", description="Kosmio OS Dynamic Desktop (Tageszeit-Themes & Tier-Kino)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=None)
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Sonnenstand, Theme- & Rotations-Status anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--now", default=None, help="ISO-Zeitstempel für Simulation")
    p_st.add_argument("--home", type=Path, default=None)

    p_ap = sub.add_parser("apply", help="Passendes Light/Dark-Theme & Tier-Wallpaper für aktuelle Tageszeit anwenden")
    p_ap.add_argument("--now", default=None)
    p_ap.add_argument("--home", type=Path, default=None)

    p_cf = sub.add_parser("configure", help="Standort, Basis-Theme, Rotation & systemd-Timer konfigurieren")
    p_cf.add_argument("--theme", default=None)
    p_cf.add_argument("--city", choices=list(CITY_PRESETS.keys()), default=None)
    p_cf.add_argument("--lat", type=float, default=None)
    p_cf.add_argument("--lon", type=float, default=None)
    p_cf.add_argument("--rotate", choices=list(ROTATION_CADENCES.keys()), default=None)
    p_cf.add_argument("--tone", choices=["color", "greyscale"], default=None)
    p_cf.add_argument("--enable", action="store_true")
    p_cf.add_argument("--disable", action="store_true")
    p_cf.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[DynamicDesktop] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, None, None, args.repo_root)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "now", None), getattr(args, "home", None), args.repo_root)
    if args.command == "apply":
        return cmd_apply(args.now, args.dry_run, args.home, args.repo_root)
    if args.command == "configure":
        en = True if args.enable else (False if args.disable else None)
        return cmd_configure(args.theme, args.city, args.lat, args.lon, args.rotate, args.tone, en, args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

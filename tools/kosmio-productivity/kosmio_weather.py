#!/usr/bin/env python3
"""
Kosmio OS Wetter-, Luftqualitäts- & Unwetter-Zentrale (kosmio-weather)

Privatsphärefreundlicher Wetter- & AQI-Begleiter (100 % ohne API-Key & ohne Tracking):
  - GNOME Weather (`gnome-weather`): Nativer GTK4/Libadwaita-Wetter-Client
  - Open-Meteo / DWD ICON API: Live-Temperatur, Regenwahrscheinlichkeit, Wind, UV-Index & Luftqualität (EU-AQI)
  - Unwetter-Hinweis-Erkennung anhand WMO-Wettercodes + Desktop-Benachrichtigung (`notify-send`)
  - 1-Klick-Kopplung an `kosmio-automate` für den täglichen Morgen-Wetterbericht
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "Kosmio-OS-Weather/2026"

CITY_PRESETS: dict[str, dict[str, Any]] = {
    "berlin": {"name": "Berlin", "lat": 52.5200, "lon": 13.4050},
    "muenchen": {"name": "München", "lat": 48.1351, "lon": 11.5820},
    "hamburg": {"name": "Hamburg", "lat": 53.5511, "lon": 9.9937},
    "koeln": {"name": "Köln", "lat": 50.9375, "lon": 6.9603},
    "frankfurt": {"name": "Frankfurt am Main", "lat": 50.1109, "lon": 8.6821},
    "stuttgart": {"name": "Stuttgart", "lat": 48.7758, "lon": 9.1829},
    "wien": {"name": "Wien", "lat": 48.2082, "lon": 16.3738},
    "zuerich": {"name": "Zürich", "lat": 47.3769, "lon": 8.5417},
}

WMO_CODES: dict[int, tuple[str, bool]] = {
    0: ("Klar / Sonnig", False),
    1: ("Überwiegend klar", False),
    2: ("Teilweise bewölkt", False),
    3: ("Bedeckt", False),
    45: ("Nebel", False),
    48: ("Reifnebel", False),
    51: ("Leichter Nieselregen", False),
    53: ("Mäßiger Nieselregen", False),
    55: ("Starker Nieselregen", False),
    61: ("Leichter Regen", False),
    63: ("Mäßiger Regen", False),
    65: ("Starker Regen", True),
    66: ("Gefrierender Regen (Glätte!)", True),
    67: ("Starker gefrierender Regen (Unwetter!)", True),
    71: ("Leichter Schneefall", False),
    73: ("Mäßiger Schneefall", False),
    75: ("Starker Schneefall", True),
    80: ("Regenschauer", False),
    82: ("Heftige Regenschauer", True),
    95: ("Gewitter", True),
    96: ("Gewitter mit leichtem Hagel (Unwetter!)", True),
    99: ("Schweres Gewitter mit Hagel (Unwetter!)", True),
}


def _config_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "weather.json"


def load_location(home: Path | None = None) -> dict[str, Any]:
    p = _config_file(home)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if "lat" in data and "lon" in data:
                return data
        except Exception:
            pass
    return dict(CITY_PRESETS["berlin"])


def save_location(name: str, lat: float, lon: float, home: Path | None = None) -> dict[str, Any]:
    loc = {"name": name, "lat": round(float(lat), 4), "lon": round(float(lon), 4)}
    p = _config_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(loc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return loc


def describe_wmo(code: int) -> tuple[str, bool]:
    return WMO_CODES.get(int(code), (f"Wettercode {code}", False))


def describe_aqi(aqi: int | None) -> str:
    if aqi is None:
        return "unbekannt"
    if aqi <= 20:
        return f"{aqi} (Sehr gut)"
    if aqi <= 40:
        return f"{aqi} (Gut)"
    if aqi <= 60:
        return f"{aqi} (Mäßig)"
    if aqi <= 80:
        return f"{aqi} (Ausreichend)"
    return f"{aqi} (Schlecht)"


def fetch_open_meteo(lat: float, lon: float) -> dict[str, Any]:
    w_params = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
            "timezone": "auto",
            "forecast_days": 1,
        }
    )
    a_params = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lon,
            "current": "european_aqi,pm2_5,uv_index",
            "timezone": "auto",
        }
    )
    req_w = urllib.request.Request(f"https://api.open-meteo.com/v1/forecast?{w_params}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req_w, timeout=12) as resp:
        weather_data = json.loads(resp.read().decode("utf-8"))

    aqi_data: dict[str, Any] = {}
    try:
        req_a = urllib.request.Request(
            f"https://air-quality-api.open-meteo.com/v1/air-quality?{a_params}",
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(req_a, timeout=12) as resp:
            aqi_data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        aqi_data = {}

    cur = weather_data.get("current", {})
    daily = weather_data.get("daily", {})
    acur = aqi_data.get("current", {})
    code = int(cur.get("weather_code", 0))
    desc, severe = describe_wmo(code)

    return {
        "temperature_c": cur.get("temperature_2m"),
        "feels_like_c": cur.get("apparent_temperature"),
        "humidity_pct": cur.get("relative_humidity_2m"),
        "wind_kmh": cur.get("wind_speed_10m"),
        "precipitation_mm": cur.get("precipitation"),
        "weather_code": code,
        "condition": desc,
        "severe_alert": severe,
        "temp_max_c": (daily.get("temperature_2m_max") or [None])[0],
        "temp_min_c": (daily.get("temperature_2m_min") or [None])[0],
        "rain_prob_max_pct": (daily.get("precipitation_probability_max") or [None])[0],
        "uv_index_max": (daily.get("uv_index_max") or [None])[0],
        "european_aqi": acur.get("european_aqi"),
        "aqi_label": describe_aqi(acur.get("european_aqi")),
        "pm2_5": acur.get("pm2_5"),
    }


def cmd_forecast(city: str | None, notify: bool, as_json: bool, dry_run: bool, home: Path | None = None) -> int:
    if city and city.strip().lower() in CITY_PRESETS:
        loc = dict(CITY_PRESETS[city.strip().lower()])
    else:
        loc = load_location(home)

    if dry_run:
        sample = {
            "location": loc,
            "temperature_c": 14.5,
            "feels_like_c": 13.8,
            "condition": "Überwiegend klar",
            "severe_alert": False,
            "rain_prob_max_pct": 15,
            "uv_index_max": 3.2,
            "european_aqi": 18,
            "aqi_label": describe_aqi(18),
            "dry_run": True,
        }
        if as_json:
            print(json.dumps(sample, indent=2, ensure_ascii=False))
        else:
            print(f"[Weather/Dry-Run] {loc['name']} ({loc['lat']}, {loc['lon']}): 14.5 °C, Überwiegend klar, EU-AQI {sample['aqi_label']}")
        return 0

    data = fetch_open_meteo(float(loc["lat"]), float(loc["lon"]))
    data["location"] = loc
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        alert = " [UNWETTER-HINWEIS]" if data["severe_alert"] else ""
        print(f"=== Wetter & Luftqualität: {loc['name']}{alert} ===")
        print(f"Zustand      : {data['condition']}")
        print(f"Temperatur   : {data['temperature_c']} °C (gefühlt {data['feels_like_c']} °C | Min {data['temp_min_c']} °C / Max {data['temp_max_c']} °C)")
        print(f"Wind / Regen : {data['wind_kmh']} km/h | Regenrisiko max. {data['rain_prob_max_pct']} %")
        print(f"UV / EU-AQI  : UV max. {data['uv_index_max']} | Luftqualität {data['aqi_label']}")

    if notify and shutil.which("notify-send"):
        title = f"Wetter {loc['name']}: {data['temperature_c']} °C ({data['condition']})"
        body = f"Regenrisiko: {data['rain_prob_max_pct']}% | UV: {data['uv_index_max']} | EU-AQI: {data['aqi_label']}"
        urgency = "critical" if data["severe_alert"] else "normal"
        subprocess.run(["notify-send", "-u", urgency, "-a", "Kosmio Wetter", title, body], check=False)
    return 0


def cmd_schedule_daily(time_str: str, dry_run: bool, home: Path | None = None) -> int:
    hhmm = time_str.strip() if ":" in time_str else "07:30"
    schedule = f"*-*-* {hhmm}:00"
    unit_dir = (home or Path.home()) / ".config" / "systemd" / "user"
    svc = unit_dir / "kosmio-auto-weather-daily.service"
    tmr = unit_dir / "kosmio-auto-weather-daily.timer"
    print(f"[Weather/Automate] Täglicher Morgen-Wetterbericht um {hhmm} ({schedule})")
    if dry_run:
        return 0
    unit_dir.mkdir(parents=True, exist_ok=True)
    svc.write_text(
        "[Unit]\n"
        "Description=Kosmio Täglicher Wetter- & Luftqualitäts-Hinweis\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        "ExecStart=/usr/local/bin/kosmio-weather forecast --notify\n",
        encoding="utf-8",
        newline="\n",
    )
    tmr.write_text(
        "[Unit]\n"
        "Description=Kosmio Täglicher Wetter-Timer\n"
        "\n"
        "[Timer]\n"
        f"OnCalendar={schedule}\n"
        "Persistent=true\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n",
        encoding="utf-8",
        newline="\n",
    )
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-auto-weather-daily.timer"], check=False)
    print(f"[Weather/Automate] Timer aktiviert: {tmr}")
    return 0


def cmd_launch(dry_run: bool) -> int:
    print("[Weather] Starte GNOME Weather...")
    if dry_run:
        return 0
    exe = shutil.which("gnome-weather")
    if not exe:
        print("[FEHLER] gnome-weather ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    loc = load_location(home)
    tmr = (home or Path.home()) / ".config" / "systemd" / "user" / "kosmio-auto-weather-daily.timer"
    payload: dict[str, Any] = {
        "tool": "Kosmio Wetter-, Luftqualitäts- & Unwetter-Zentrale",
        "gnome_weather_installed": bool(shutil.which("gnome-weather")),
        "provider": "Open-Meteo / DWD ICON (kein API-Key, kein Tracking)",
        "location": loc,
        "daily_timer_configured": tmr.exists(),
        "city_presets": sorted(CITY_PRESETS.keys()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Wetter-, Luftqualitäts- & Unwetter-Zentrale ===")
    print(f"GNOME Weather (GTK4) : {'OK' if payload['gnome_weather_installed'] else 'Im ISO enthalten'}")
    print(f"Standort             : {loc['name']} ({loc['lat']}, {loc['lon']})")
    print(f"Morgen-Timer         : {'Aktiv' if payload['daily_timer_configured'] else 'Nicht eingerichtet'}")
    print(f"Datenquelle          : {payload['provider']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioWeatherApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Weather")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Wetter, Luftqualität & Unwetter-Zentrale")
            win.set_default_size(780, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Wetter & Luftqualität",
                    subtitle="GNOME Weather • Open-Meteo / DWD ICON • UV-Index & EU-AQI (kein API-Key)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.keys = sorted(CITY_PRESETS.keys())
            self.dd_city = Gtk.DropDown.new_from_strings([CITY_PRESETS[k]["name"] for k in self.keys])
            self.dd_city.set_hexpand(True)
            btn_fetch = Gtk.Button(label="Live-Wetter & AQI laden")
            btn_fetch.add_css_class("suggested-action")
            btn_fetch.connect("clicked", self._on_fetch)
            btn_gw = Gtk.Button(label="GNOME Weather öffnen")
            btn_gw.connect("clicked", lambda _b: cmd_launch(False))
            btn_tmr = Gtk.Button(label="Morgen-Hinweis (07:30)")
            btn_tmr.connect("clicked", lambda _b: self._on_schedule())
            for w in (self.dd_city, btn_fetch, btn_gw, btn_tmr):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            loc = load_location()
            self.buf.set_text(f"Standort: {loc['name']} ({loc['lat']}, {loc['lon']})\nKlicke oben auf 'Live-Wetter & AQI laden'.\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _set_text(self, text: str) -> bool:
            self.buf.set_text(text)
            return False

        def _on_fetch(self, _b: Any) -> None:
            k = self.keys[int(self.dd_city.get_selected())]
            preset = CITY_PRESETS[k]
            save_location(preset["name"], preset["lat"], preset["lon"])
            self.buf.set_text(f"Lade Open-Meteo / DWD Daten für {preset['name']}...\n")

            def worker() -> None:
                try:
                    d = fetch_open_meteo(preset["lat"], preset["lon"])
                    alert = "\n[ACHTUNG] UNWETTER-HINWEIS AKTIV!\n" if d["severe_alert"] else ""
                    txt = (
                        f"Standort    : {preset['name']} ({preset['lat']}, {preset['lon']})\n"
                        f"Zustand     : {d['condition']}\n"
                        f"Temperatur  : {d['temperature_c']} °C (gefühlt {d['feels_like_c']} °C)\n"
                        f"Tagesbereich: {d['temp_min_c']} °C .. {d['temp_max_c']} °C\n"
                        f"Wind / Regen: {d['wind_kmh']} km/h | Regenrisiko max. {d['rain_prob_max_pct']} %\n"
                        f"UV-Index max: {d['uv_index_max']}\n"
                        f"Luftqualität: EU-AQI {d['aqi_label']} (PM2.5: {d['pm2_5']} µg/m³)\n"
                        f"{alert}"
                    )
                    GLib.idle_add(self._set_text, txt)
                except Exception as exc:
                    GLib.idle_add(self._set_text, f"[FEHLER] Abruf fehlgeschlagen: {exc}\n")

            threading.Thread(target=worker, daemon=True).start()

        def _on_schedule(self) -> None:
            cmd_schedule_daily("07:30", False)
            self.buf.insert(self.buf.get_end_iter(), "\n[OK] Täglicher Morgen-Wetterbericht (07:30) aktiviert.\n")

    return int(KosmioWeatherApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-weather",
        description="Kosmio OS Wetter-, Luftqualitäts- & Unwetter-Zentrale (GNOME Weather & Open-Meteo/DWD)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Wetter- & Luftqualitäts-Zentrale öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status, Standort & Morgen-Timer anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_loc = sub.add_parser("set-location", help="Standard-Standort für Wetter & Luftqualität speichern")
    p_loc.add_argument("--city", required=True)
    p_loc.add_argument("--lat", type=float, default=None)
    p_loc.add_argument("--lon", type=float, default=None)
    p_loc.add_argument("--home", type=Path, default=None)

    p_fc = sub.add_parser("forecast", help="Wetter, Regenrisiko, UV-Index & EU-AQI abrufen")
    p_fc.add_argument("--city", default=None)
    p_fc.add_argument("--notify", action="store_true")
    p_fc.add_argument("--json", action="store_true")
    p_fc.add_argument("--home", type=Path, default=None)

    p_sc = sub.add_parser("schedule-daily", help="Täglichen Morgen-Wetterbericht via systemd-Timer aktivieren")
    p_sc.add_argument("--time", default="07:30")
    p_sc.add_argument("--home", type=Path, default=None)

    sub.add_parser("launch", help="GNOME Weather Desktop-App direkt öffnen")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Weather] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "set-location":
        key = args.city.strip().lower()
        if args.lat is not None and args.lon is not None:
            loc = save_location(args.city.strip(), args.lat, args.lon, args.home)
        elif key in CITY_PRESETS:
            p = CITY_PRESETS[key]
            loc = save_location(p["name"], p["lat"], p["lon"], args.home)
        else:
            print(f"[FEHLER] Unbekannte Stadt '{args.city}' — bitte --lat und --lon angeben.", file=sys.stderr)
            return 1
        print(f"[Weather] Standort gespeichert: {loc['name']} ({loc['lat']}, {loc['lon']})")
        return 0
    if args.command == "forecast":
        return cmd_forecast(args.city, args.notify, args.json, args.dry_run, args.home)
    if args.command == "schedule-daily":
        return cmd_schedule_daily(args.time, args.dry_run, args.home)
    if args.command == "launch":
        return cmd_launch(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

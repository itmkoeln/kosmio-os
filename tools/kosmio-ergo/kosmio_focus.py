#!/usr/bin/env python3
"""
Kosmio OS Bildschirmzeit, Fokus-Sitzungen & 20-20-20-Augenschutz (kosmio-focus)

Wie macOS Bildschirmzeit & Windows 11 Fokus-Sitzungen — 100 % lokal, 0 % Cloud/Tracking:
  - Deep-Work- / Pomodoro-Timer mit automatischem COSMIC „Bitte nicht stören“-Toggle
  - 20-20-20-Augen- & Haltungspausen-Coach via systemd-User-Timer & Desktop-Benachrichtigung
  - Lokales Sitzungs- & Tageszeit-Log (~/.local/share/kosmio/focus-history.json)
  - Optionaler Feierabend-Wecker & native GTK4/Libadwaita-GUI
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def _history_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "share" / "kosmio" / "focus-history.json"


def _cosmic_dnd_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "cosmic" / "com.system76.CosmicNotifications" / "v1" / "do_not_disturb"


def _systemd_user_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "systemd" / "user"


def set_cosmic_dnd(enabled: bool, dry_run: bool = False, home: Path | None = None) -> None:
    dnd = _cosmic_dnd_file(home)
    val = "true" if enabled else "false"
    print(f"[Focus] COSMIC Bitte-nicht-stören -> {val} ({dnd})")
    if dry_run:
        return
    dnd.parent.mkdir(parents=True, exist_ok=True)
    dnd.write_text(val + "\n", encoding="utf-8", newline="\n")


def send_notify(title: str, body: str, dry_run: bool = False) -> None:
    print(f"[Focus/Notify] {title}: {body}")
    if not dry_run and shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Kosmio Focus", title, body], check=False)


def _load_history(home: Path | None = None) -> dict[str, Any]:
    p = _history_file(home)
    if not p.exists():
        return {"sessions": [], "daily_minutes": {}, "eye_care_enabled": False}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"sessions": [], "daily_minutes": {}, "eye_care_enabled": False}


def _save_history(data: dict[str, Any], home: Path | None = None) -> None:
    p = _history_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_log_session(minutes: int, label: str, dnd: bool, dry_run: bool, home: Path | None = None) -> int:
    mins = max(1, min(480, int(minutes)))
    today = dt.date.today().isoformat()
    if dnd:
        set_cosmic_dnd(True, dry_run=dry_run, home=home)
    send_notify("Fokus-Sitzung gestartet", f"{label} ({mins} Min.) — COSMIC Nicht-stören aktiv.", dry_run=dry_run)
    if dry_run:
        return 0
    hist = _load_history(home)
    hist["sessions"].append(
        {
            "date": today,
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "label": label,
            "minutes": mins,
        }
    )
    hist["daily_minutes"][today] = int(hist["daily_minutes"].get(today, 0)) + mins
    _save_history(hist, home)
    print(f"[Focus] Sitzung gespeichert: {label} ({mins} Min.) — Tagesgesamt: {hist['daily_minutes'][today]} Min.")
    return 0


def cmd_stop_focus(dry_run: bool, home: Path | None = None) -> int:
    set_cosmic_dnd(False, dry_run=dry_run, home=home)
    send_notify("Fokus-Sitzung beendet", "COSMIC Benachrichtigungen sind wieder aktiv.", dry_run=dry_run)
    return 0


def cmd_eyecare(state: str, interval_min: int, dry_run: bool, home: Path | None = None) -> int:
    unit_dir = _systemd_user_dir(home)
    svc = unit_dir / "kosmio-eyecare.service"
    tmr = unit_dir / "kosmio-eyecare.timer"
    enabled = state == "on"
    mins = max(5, min(120, int(interval_min)))

    print(f"[Focus/Augenschutz] 20-20-20 Coach -> {state} (alle {mins} Min.)")
    if dry_run:
        return 0

    if enabled:
        unit_dir.mkdir(parents=True, exist_ok=True)
        svc.write_text(
            "[Unit]\n"
            "Description=Kosmio 20-20-20 Augenschutz-Erinnerung\n"
            "\n"
            "[Service]\n"
            "Type=oneshot\n"
            "ExecStart=/usr/local/bin/kosmio-focus eye-break-ping\n",
            encoding="utf-8",
            newline="\n",
        )
        tmr.write_text(
            "[Unit]\n"
            "Description=Kosmio 20-20-20 Augenschutz-Timer\n"
            "\n"
            "[Timer]\n"
            f"OnActiveSec={mins}min\n"
            f"OnUnitActiveSec={mins}min\n"
            "\n"
            "[Install]\n"
            "WantedBy=timers.target\n",
            encoding="utf-8",
            newline="\n",
        )
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
            subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-eyecare.timer"], check=False)
    else:
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "--user", "disable", "--now", "kosmio-eyecare.timer"], check=False)
        tmr.unlink(missing_ok=True)
        svc.unlink(missing_ok=True)

    hist = _load_history(home)
    hist["eye_care_enabled"] = enabled
    hist["eye_care_interval_min"] = mins
    _save_history(hist, home)
    return 0


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    hist = _load_history(home)
    today = dt.date.today().isoformat()
    today_min = int(hist.get("daily_minutes", {}).get(today, 0))
    dnd_file = _cosmic_dnd_file(home)
    dnd_active = dnd_file.exists() and dnd_file.read_text(encoding="utf-8").strip().lower() == "true"

    payload: dict[str, Any] = {
        "tool": "Kosmio Bildschirmzeit, Fokus & 20-20-20-Augenschutz",
        "today_focus_minutes": today_min,
        "total_sessions": len(hist.get("sessions", [])),
        "eye_care_enabled": bool(hist.get("eye_care_enabled", False)),
        "cosmic_dnd_active": dnd_active,
        "history_file": str(_history_file(home)),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Bildschirmzeit, Fokus & 20-20-20-Augenschutz ===")
    print(f"Heutige Fokus-Zeit    : {today_min} Min. ({payload['total_sessions']} Sitzungen gesamt)")
    print(f"20-20-20 Augenschutz  : {'Aktiv' if payload['eye_care_enabled'] else 'Aus'}")
    print(f"COSMIC Nicht-stören   : {'Aktiv' if dnd_active else 'Aus'}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioFocusApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Focus")
            self._remaining = 25 * 60
            self._timer_id: int | None = None

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Fokus-Sitzungen, Bildschirmzeit & Augenschutz")
            win.set_default_size(760, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Fokus & Augenschutz",
                    subtitle="Deep-Work Pomodoro • COSMIC Nicht-stören • 20-20-20 Coach • 100 % Lokal",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=20, margin_bottom=20, margin_start=24, margin_end=24)
            self.lbl_clock = Gtk.Label(label="25:00")
            self.lbl_clock.add_css_class("title-1")
            box.append(self.lbl_clock)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.CENTER)
            for mins, title in ((25, "25 Min. Pomodoro"), (50, "50 Min. Deep Work")):
                b = Gtk.Button(label=title)
                b.add_css_class("suggested-action")
                b.connect("clicked", lambda _btn, m=mins, t=title: self._start_timer(m, t))
                btn_row.append(b)
            b_stop = Gtk.Button(label="Stoppen & DND Aus")
            b_stop.connect("clicked", lambda _b: self._stop_timer())
            btn_row.append(b_stop)
            box.append(btn_row)

            grp = Adw.PreferencesGroup(title="20-20-20 Augen- & Haltungspausen-Coach")
            row_eye = Adw.ActionRow(
                title="Alle 20 Minuten: 20 Sekunden in die Ferne (6 m) blicken",
                subtitle="Schützt Augen & Nacken bei langer Bildschirmarbeit per Desktop-Hinweis",
            )
            sw_eye = Gtk.Switch(valign=Gtk.Align.CENTER)
            sw_eye.set_active(bool(_load_history().get("eye_care_enabled", False)))
            sw_eye.connect("state-set", lambda _sw, st: (cmd_eyecare("on" if st else "off", 20, False), False)[1])
            row_eye.add_suffix(sw_eye)
            grp.add(row_eye)
            box.append(grp)

            hist = _load_history()
            today = dt.date.today().isoformat()
            self.lbl_stats = Gtk.Label(
                label=f"Heutige Fokus-Zeit (lokal): {hist.get('daily_minutes', {}).get(today, 0)} Min. | Gesamt-Sitzungen: {len(hist.get('sessions', []))}",
                xalign=0.0,
            )
            box.append(self.lbl_stats)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _tick(self) -> bool:
            if self._remaining <= 0:
                self._stop_timer()
                send_notify("Fokus-Phase abgeschlossen!", "Zeit für eine 5-Minuten-Pause.", False)
                return False
            self._remaining -= 1
            m, s = divmod(self._remaining, 60)
            self.lbl_clock.set_text(f"{m:02d}:{s:02d}")
            return True

        def _start_timer(self, mins: int, label: str) -> None:
            if self._timer_id is not None:
                GLib.source_remove(self._timer_id)
            self._remaining = mins * 60
            self.lbl_clock.set_text(f"{mins:02d}:00")
            cmd_log_session(mins, label, True, False)
            self._timer_id = GLib.timeout_add_seconds(1, self._tick)

        def _stop_timer(self) -> None:
            if self._timer_id is not None:
                GLib.source_remove(self._timer_id)
                self._timer_id = None
            cmd_stop_focus(False)

    return int(KosmioFocusApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-focus",
        description="Kosmio OS Bildschirmzeit, Fokus-Sitzungen & 20-20-20-Augenschutz",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Fokus- & Augenschutz-Fenster öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Lokale Bildschirmzeit, Fokus-Minuten & Augenschutz-Status")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_go = sub.add_parser("start", help="Fokus-Sitzung protokollieren & COSMIC Nicht-stören aktivieren")
    p_go.add_argument("--minutes", type=int, default=25)
    p_go.add_argument("--label", default="Deep Work")
    p_go.add_argument("--no-dnd", action="store_true")
    p_go.add_argument("--home", type=Path, default=None)

    p_sp = sub.add_parser("stop", help="Fokus-Sitzung beenden & COSMIC Nicht-stören ausschalten")
    p_sp.add_argument("--home", type=Path, default=None)

    p_ec = sub.add_parser("eyecare", help="20-20-20-Augenschutz-Timer aktivieren oder deaktivieren")
    p_ec.add_argument("--state", choices=["on", "off"], required=True)
    p_ec.add_argument("--interval", type=int, default=20)
    p_ec.add_argument("--home", type=Path, default=None)

    sub.add_parser("eye-break-ping", help="Sendet sofort eine 20-20-20-Augenpausen-Benachrichtigung")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Focus] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "start":
        return cmd_log_session(args.minutes, args.label, not args.no_dnd, args.dry_run, args.home)
    if args.command == "stop":
        return cmd_stop_focus(args.dry_run, args.home)
    if args.command == "eyecare":
        return cmd_eyecare(args.state, args.interval, args.dry_run, args.home)
    if args.command == "eye-break-ping":
        send_notify("20-20-20 Augenpause", "Blicke 20 Sekunden in die Ferne (mind. 6 m) und entspanne deine Schultern.", args.dry_run)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

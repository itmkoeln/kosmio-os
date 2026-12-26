#!/usr/bin/env python3
"""
Kosmio OS Benachrichtigungs-, Ruhezeit- & Klang-Center (kosmio-notify)
Copyright © 2026 Thomas Müller (itm)

Zentrale Steuerung für Desktop-Mitteilungen, Ruhezeiten & Systemklänge:
  - Automatischer Ruhezeit-Zeitplan (z. B. 22:00–07:00 Nicht-Stören via systemd --user Timer)
  - Direkter Nicht-Stören-Schalter für COSMIC Notifications
  - Lokaler Benachrichtigungs-Verlauf (JSONL) für nachlesbare Hinweise
  - System-Klangschemata (Kosmio Modern, Sanft, Klassisch, Lautlos) + Klang-Test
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

SOUND_SCHEMES: dict[str, dict[str, Any]] = {
    "kosmio-modern": {"label": "Kosmio Modern (freedesktop)", "theme": "freedesktop", "event_sounds": True, "event_id": "message-new-instant"},
    "gentle": {"label": "Sanft & Dezent", "theme": "freedesktop", "event_sounds": True, "event_id": "bell"},
    "classic": {"label": "Klassisch (Desktop-Signal)", "theme": "freedesktop", "event_sounds": True, "event_id": "complete"},
    "silent": {"label": "Lautlos (Alle Systemklänge aus)", "theme": "freedesktop", "event_sounds": False, "event_id": ""},
}


def default_home() -> Path:
    return Path.home()


def settings_file(home: Path) -> Path:
    return home / ".config" / "kosmio" / "notify-settings.json"


def history_file(home: Path) -> Path:
    return home / ".local" / "share" / "kosmio" / "notifications.jsonl"


def load_settings(home: Path) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "dnd": False,
        "quiet_hours_enabled": False,
        "quiet_start": "22:00",
        "quiet_end": "07:00",
        "sound_scheme": "kosmio-modern",
        "muted_apps": [],
    }
    p = settings_file(home)
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                defaults.update(raw)
        except (OSError, json.JSONDecodeError):
            pass
    return defaults


def save_settings(home: Path, cfg: dict[str, Any]) -> None:
    p = settings_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def read_history(home: Path, limit: int = 50) -> list[dict[str, Any]]:
    hf = history_file(home)
    if not hf.exists():
        return []
    items: list[dict[str, Any]] = []
    for raw in hf.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s:
            continue
        try:
            items.append(json.loads(s))
        except json.JSONDecodeError:
            pass
    return items[-limit:]


def cmd_log_add(app: str, title: str, body: str, home: Path, send_desktop: bool, dry_run: bool) -> int:
    entry = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "app": app,
        "title": title,
        "body": body,
    }
    print(f"[Notify] Protokolliere Hinweis: [{app}] {title}")
    if dry_run:
        return 0
    hf = history_file(home)
    hf.parent.mkdir(parents=True, exist_ok=True)
    with hf.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    if send_desktop and shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", app, title, body], check=False)
    return 0


def cmd_dnd(state: str, home: Path, dry_run: bool) -> int:
    enabled = state == "on"
    cosmic_dnd = home / ".config" / "cosmic" / "com.system76.CosmicNotifications" / "v1" / "do_not_disturb"
    print(f"[Notify] Setze Nicht-Stören (DND) = {'EIN' if enabled else 'AUS'} -> {cosmic_dnd}")
    if dry_run:
        return 0
    cfg = load_settings(home)
    cfg["dnd"] = enabled
    save_settings(home, cfg)
    cosmic_dnd.parent.mkdir(parents=True, exist_ok=True)
    cosmic_dnd.write_text("true\n" if enabled else "false\n", encoding="utf-8", newline="\n")
    return 0


def _valid_hhmm(val: str) -> bool:
    return bool(re.match(r"^([01]\d|2[0-3]):[0-5]\d$", val.strip()))


def cmd_quiet_hours(enabled: bool, start: str, end: str, home: Path, dry_run: bool) -> int:
    if not _valid_hhmm(start) or not _valid_hhmm(end):
        print(f"[FEHLER] Ungültiges Zeitformat (erwartet HH:MM): {start} – {end}", file=sys.stderr)
        return 1
    unit_dir = home / ".config" / "systemd" / "user"
    print(f"[Notify/Ruhezeit] Ruhezeit={'EIN' if enabled else 'AUS'} ({start} bis {end}) -> {unit_dir}")
    if dry_run:
        return 0
    cfg = load_settings(home)
    cfg["quiet_hours_enabled"] = enabled
    cfg["quiet_start"] = start
    cfg["quiet_end"] = end
    save_settings(home, cfg)

    unit_dir.mkdir(parents=True, exist_ok=True)
    timers = ("kosmio-quiet-start.timer", "kosmio-quiet-end.timer")
    if enabled:
        (unit_dir / "kosmio-quiet-start.service").write_text(
            "[Unit]\nDescription=Kosmio Ruhezeit aktivieren (DND EIN)\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-notify dnd --state on\n",
            encoding="utf-8",
            newline="\n",
        )
        (unit_dir / "kosmio-quiet-start.timer").write_text(
            f"[Unit]\nDescription=Kosmio Ruhezeit Start ({start})\n[Timer]\nOnCalendar=*-*-* {start}:00\nPersistent=false\n[Install]\nWantedBy=timers.target\n",
            encoding="utf-8",
            newline="\n",
        )
        (unit_dir / "kosmio-quiet-end.service").write_text(
            "[Unit]\nDescription=Kosmio Ruhezeit beenden (DND AUS)\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-notify dnd --state off\n",
            encoding="utf-8",
            newline="\n",
        )
        (unit_dir / "kosmio-quiet-end.timer").write_text(
            f"[Unit]\nDescription=Kosmio Ruhezeit Ende ({end})\n[Timer]\nOnCalendar=*-*-* {end}:00\nPersistent=false\n[Install]\nWantedBy=timers.target\n",
            encoding="utf-8",
            newline="\n",
        )
        if shutil.which("systemctl") and home == default_home():
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
            for t in timers:
                subprocess.run(["systemctl", "--user", "enable", "--now", t], check=False)
    else:
        if shutil.which("systemctl") and home == default_home():
            for t in timers:
                subprocess.run(["systemctl", "--user", "disable", "--now", t], check=False)
        for name in ("kosmio-quiet-start.timer", "kosmio-quiet-start.service", "kosmio-quiet-end.timer", "kosmio-quiet-end.service"):
            (unit_dir / name).unlink(missing_ok=True)
    return 0


def cmd_sound_scheme(scheme: str, home: Path, dry_run: bool) -> int:
    meta = SOUND_SCHEMES[scheme]
    print(f"[Notify/Klang] Setze System-Klangschema '{meta['label']}' (event_sounds={meta['event_sounds']})")
    if dry_run:
        return 0
    cfg = load_settings(home)
    cfg["sound_scheme"] = scheme
    save_settings(home, cfg)
    if shutil.which("gsettings") and home == default_home():
        subprocess.run(["gsettings", "set", "org.gnome.desktop.sound", "event-sounds", "true" if meta["event_sounds"] else "false"], check=False)
        subprocess.run(["gsettings", "set", "org.gnome.desktop.sound", "theme-name", str(meta["theme"])], check=False)
    return 0


def cmd_test_sound(home: Path, dry_run: bool) -> int:
    cfg = load_settings(home)
    meta = SOUND_SCHEMES.get(str(cfg.get("sound_scheme", "kosmio-modern")), SOUND_SCHEMES["kosmio-modern"])
    if not meta["event_sounds"]:
        print("[Notify/Klang] Klangschema steht auf 'Lautlos' — kein Ton abgespielt.")
        return 0
    eid = str(meta["event_id"])
    print(f"[Notify/Klang] Spiele Testklang '{eid}' ab…")
    if dry_run:
        return 0
    if shutil.which("canberra-gtk-play"):
        return subprocess.run(["canberra-gtk-play", "-i", eid], check=False).returncode
    print("[Notify/Klang] Hinweis: canberra-gtk-play nicht verfügbar (System-Glocke).")
    return 0


def collect_status(home: Path) -> dict[str, Any]:
    cfg = load_settings(home)
    hist = read_history(home, 30)
    return {
        "tool": "Kosmio Benachrichtigungs-, Ruhezeit- & Klang-Center",
        "home": str(home),
        "settings": cfg,
        "history_count": len(hist),
        "history": hist,
        "sound_schemes": {k: v["label"] for k, v in SOUND_SCHEMES.items()},
    }


def cmd_status(home: Path, as_json: bool) -> int:
    st = collect_status(home)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    c = st["settings"]
    print("=== Kosmio OS Benachrichtigungs-, Ruhezeit- & Klang-Center ===")
    print(f"Nicht-Stören (DND) : {'EIN' if c['dnd'] else 'AUS'}")
    print(f"Ruhezeit-Zeitplan  : {'AKTIV (' + c['quiet_start'] + ' – ' + c['quiet_end'] + ')' if c['quiet_hours_enabled'] else 'Aus'}")
    print(f"System-Klangschema : {SOUND_SCHEMES.get(c['sound_scheme'], {}).get('label', c['sound_scheme'])}")
    print(f"Verlauf-Einträge   : {st['history_count']}")
    return 0


def run_gtk4_gui(home: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioNotifyApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.NotifyCenter")

        def do_activate(self) -> None:
            st = collect_status(home)
            cfg = st["settings"]
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Benachrichtigungs-, Ruhezeit- & Klang-Center")
            win.set_default_size(860, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Mitteilungen & Ruhezeit", subtitle="Ruhezeit-Zeitplan • Nicht-Stören • System-Klangschema • Verlauf"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_q = Adw.PreferencesGroup(title="Nicht-Stören & Automatischer Ruhezeit-Zeitplan")
            self.sw_dnd = Adw.SwitchRow(title="Nicht-Stören (DND) sofort umschalten")
            self.sw_dnd.set_active(bool(cfg["dnd"]))
            self.sw_dnd.connect("notify::active", lambda r, _: (cmd_dnd("on" if r.get_active() else "off", home, False), self.lbl.set_text("DND-Status aktualisiert.")))
            self.sw_qh = Adw.SwitchRow(title="Tägliche Ruhezeit aktivieren (systemd --user Timer)")
            self.sw_qh.set_active(bool(cfg["quiet_hours_enabled"]))
            self.ent_start = Adw.EntryRow(title="Beginn (HH:MM)")
            self.ent_start.set_text(str(cfg["quiet_start"]))
            self.ent_end = Adw.EntryRow(title="Ende (HH:MM)")
            self.ent_end.set_text(str(cfg["quiet_end"]))
            for w in (self.sw_dnd, self.sw_qh, self.ent_start, self.ent_end):
                grp_q.add(w)
            box.append(grp_q)

            b_qh = Gtk.Button(label="Ruhezeit-Zeitplan speichern")
            b_qh.add_css_class("suggested-action")
            b_qh.connect("clicked", lambda *_: (cmd_quiet_hours(self.sw_qh.get_active(), self.ent_start.get_text().strip(), self.ent_end.get_text().strip(), home, False), self.lbl.set_text("Ruhezeit-Timer gespeichert.")))
            box.append(b_qh)

            grp_s = Adw.PreferencesGroup(title="System-Klangschema")
            self.scheme_keys = list(SOUND_SCHEMES.keys())
            self.dd_sch = Gtk.DropDown.new_from_strings([SOUND_SCHEMES[k]["label"] for k in self.scheme_keys])
            if cfg["sound_scheme"] in self.scheme_keys:
                self.dd_sch.set_selected(self.scheme_keys.index(cfg["sound_scheme"]))
            r_sc = Adw.ActionRow(title="Klangschema auswählen")
            r_sc.add_suffix(self.dd_sch)
            grp_s.add(r_sc)
            box.append(grp_s)

            s_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_ss = Gtk.Button(label="Klangschema speichern")
            b_ss.connect("clicked", lambda *_: (cmd_sound_scheme(self.scheme_keys[int(self.dd_sch.get_selected())], home, False), self.lbl.set_text("Klangschema gespeichert.")))
            b_ts = Gtk.Button(label="Testklang abspielen")
            b_ts.connect("clicked", lambda *_: (cmd_test_sound(home, False), self.lbl.set_text("Testklang ausgelöst.")))
            b_tn = Gtk.Button(label="Test-Benachrichtigung senden")
            b_tn.connect("clicked", lambda *_: (cmd_log_add("Kosmio OS", "Test-Hinweis", "Benachrichtigungen & Verlauf funktionieren einwandfrei.", home, True, False), self.lbl.set_text("Test-Benachrichtigung gesendet & protokolliert.")))
            for b in (b_ss, b_ts, b_tn):
                s_row.append(b)
            box.append(s_row)

            grp_h = Adw.PreferencesGroup(title=f"Benachrichtigungs-Verlauf ({st['history_count']})")
            for item in reversed(st["history"][-12:]):
                grp_h.add(Adw.ActionRow(title=f"[{item.get('app', 'System')}] {item.get('title', '')}", subtitle=f"{item.get('timestamp', '')} • {item.get('body', '')}"))
            if not st["history"]:
                grp_h.add(Adw.ActionRow(title="Noch keine protokollierten Hinweise", subtitle="Klicke auf 'Test-Benachrichtigung senden' zum Prüfen."))
            box.append(grp_h)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioNotifyApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-notify", description="Kosmio OS Benachrichtigungs-, Ruhezeit- & Klang-Center")
    parser.add_argument("--home", default=str(default_home()), help="Home-Verzeichnis")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="DND, Ruhezeiten, Klangschema & Verlauf anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_dn = sub.add_parser("dnd", help="Nicht-Stören (DND) ein-/ausschalten")
    p_dn.add_argument("--state", choices=["on", "off"], required=True)

    p_qh = sub.add_parser("set-quiet-hours", help="Täglichen Ruhezeit-Zeitplan konfigurieren")
    p_qh.add_argument("--enabled", choices=["on", "off"], required=True)
    p_qh.add_argument("--start", default="22:00")
    p_qh.add_argument("--end", default="07:00")

    p_sc = sub.add_parser("set-sound-theme", help="System-Klangschema setzen")
    p_sc.add_argument("--scheme", choices=list(SOUND_SCHEMES.keys()), required=True)

    sub.add_parser("test-sound", help="Aktuelles Klangschema testen")

    p_la = sub.add_parser("log-add", help="Benachrichtigung protokollieren (und optional anzeigen)")
    p_la.add_argument("--app", default="Kosmio OS")
    p_la.add_argument("--title", required=True)
    p_la.add_argument("--body", default="")
    p_la.add_argument("--send", action="store_true")

    sub.add_parser("history", help="Protokollierten Verlauf anzeigen")
    sub.add_parser("clear-history", help="Protokollierten Verlauf leeren")

    args = parser.parse_args(argv)
    home = Path(args.home)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(home)
        except Exception as exc:
            print(f"[Notify] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(home, False)

    if args.command in (None, "status"):
        return cmd_status(home, getattr(args, "json", False))
    if args.command == "dnd":
        return cmd_dnd(args.state, home, args.dry_run)
    if args.command == "set-quiet-hours":
        return cmd_quiet_hours(args.enabled == "on", args.start, args.end, home, args.dry_run)
    if args.command == "set-sound-theme":
        return cmd_sound_scheme(args.scheme, home, args.dry_run)
    if args.command == "test-sound":
        return cmd_test_sound(home, args.dry_run)
    if args.command == "log-add":
        return cmd_log_add(args.app, args.title, args.body, home, args.send, args.dry_run)
    if args.command == "history":
        for h in read_history(home, 50):
            print(f"{h.get('timestamp')} [{h.get('app')}] {h.get('title')}: {h.get('body')}")
        return 0
    if args.command == "clear-history":
        if not args.dry_run:
            history_file(home).unlink(missing_ok=True)
        print("[Notify] Verlauf geleert.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

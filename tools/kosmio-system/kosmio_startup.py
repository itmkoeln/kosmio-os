#!/usr/bin/env python3
"""
Kosmio OS Autostart-, Dienst- & Timer-Zentrale (kosmio-startup)
Copyright © 2026 Thomas Müller (itm)

Vereint Autostart-Verwaltung, Systemd-Timer (Aufgabenplanung) & Dienste:
  - XDG Autostart (~/.config/autostart & /etc/xdg/autostart): An/Aus, Verzögerung, Neu anlegen
  - Systemd User- & System-Timer (Backup, Battery-Hub, Dynamic-Desktop, Family-Guard, WoL, Snapper)
  - Systemd Dienste (Start/Stop/Neustart/Enable/Disable inkl. pkexec) & Live-journalctl-Log
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def default_user_autostart_dir() -> Path:
    return Path.home() / ".config" / "autostart"


def parse_desktop_entry(path: Path) -> dict[str, Any]:
    data: dict[str, str] = {}
    in_entry = False
    try:
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                in_entry = line == "[Desktop Entry]"
                continue
            if in_entry and "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
    except OSError:
        pass
    hidden = data.get("Hidden", "false").lower() == "true"
    delay_raw = data.get("X-GNOME-Autostart-Delay", "0")
    try:
        delay = max(0, int(delay_raw))
    except ValueError:
        delay = 0
    return {
        "file": path.name,
        "path": str(path),
        "name": data.get("Name", path.stem),
        "exec": data.get("Exec", ""),
        "comment": data.get("Comment", ""),
        "enabled": not hidden,
        "delay_seconds": delay,
        "scope": "user" if str(path).startswith(str(Path.home())) else "system",
    }


def list_autostart_entries(user_dir: Path | None = None, system_dir: Path | None = Path("/etc/xdg/autostart")) -> list[dict[str, Any]]:
    u_dir = user_dir or default_user_autostart_dir()
    by_file: dict[str, dict[str, Any]] = {}
    if system_dir and system_dir.exists():
        for p in sorted(system_dir.glob("*.desktop")):
            by_file[p.name] = parse_desktop_entry(p)
    if u_dir.exists():
        for p in sorted(u_dir.glob("*.desktop")):
            entry = parse_desktop_entry(p)
            entry["scope"] = "user"
            by_file[p.name] = entry
    return [by_file[k] for k in sorted(by_file)]


def parse_systemctl_timers(text: str) -> list[dict[str, Any]]:
    timers: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or ".timer" not in line:
            continue
        m = re.search(r"(\S+\.timer)\s+(\S+\.service)?", line)
        if not m:
            continue
        unit = m.group(1)
        activates = m.group(2) or unit.replace(".timer", ".service")
        prefix = line[: m.start()].strip()
        timers.append(
            {
                "unit": unit,
                "activates": activates,
                "schedule_info": prefix or "aktiv",
                "is_kosmio": unit.startswith("kosmio-"),
            }
        )
    return timers


def query_systemd_timers(scope: str = "user") -> list[dict[str, Any]]:
    if not shutil.which("systemctl"):
        return []
    cmd = ["systemctl"] + (["--user"] if scope == "user" else []) + ["list-timers", "--all", "--no-pager", "--no-legend"]
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        return []
    items = parse_systemctl_timers(p.stdout)
    for it in items:
        it["scope"] = scope
    return items


def query_systemd_services(scope: str = "user", limit: int = 80) -> list[dict[str, Any]]:
    if not shutil.which("systemctl"):
        return []
    cmd = ["systemctl"] + (["--user"] if scope == "user" else []) + ["list-units", "--type=service", "--all", "--no-pager", "--no-legend"]
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        return []
    out: list[dict[str, Any]] = []
    for raw in p.stdout.splitlines():
        clean = raw.lstrip("●•* ").strip()
        parts = clean.split(None, 4)
        if len(parts) < 4:
            continue
        out.append(
            {
                "unit": parts[0],
                "load": parts[1],
                "active": parts[2],
                "sub": parts[3],
                "description": parts[4] if len(parts) > 4 else "",
                "scope": scope,
            }
        )
        if len(out) >= limit:
            break
    return out


def cmd_toggle_autostart(filename: str, state: str, delay: int | None, user_dir: Path, system_dir: Path | None, dry_run: bool) -> int:
    fname = filename if filename.endswith(".desktop") else f"{filename}.desktop"
    user_path = user_dir / fname
    sys_path = (system_dir / fname) if system_dir else None
    src = user_path if user_path.exists() else (sys_path if (sys_path and sys_path.exists()) else None)
    if src is None:
        print(f"[FEHLER] Autostart-Eintrag nicht gefunden: {fname}", file=sys.stderr)
        return 1
    lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    hidden_val = "false" if state == "on" else "true"
    out: list[str] = []
    saw_hidden = False
    saw_delay = False
    for line in lines:
        if line.startswith("Hidden="):
            out.append(f"Hidden={hidden_val}")
            saw_hidden = True
        elif delay is not None and line.startswith("X-GNOME-Autostart-Delay="):
            out.append(f"X-GNOME-Autostart-Delay={max(0, int(delay))}")
            saw_delay = True
        else:
            out.append(line)
    if not saw_hidden:
        out.append(f"Hidden={hidden_val}")
    if delay is not None and not saw_delay:
        out.append(f"X-GNOME-Autostart-Delay={max(0, int(delay))}")
    print(f"[Startup] Setze Autostart {fname} -> {state} (Hidden={hidden_val}, Ziel={user_path})")
    if dry_run:
        return 0
    user_dir.mkdir(parents=True, exist_ok=True)
    user_path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    return 0


def cmd_add_autostart(name: str, exec_cmd: str, delay: int, comment: str, user_dir: Path, dry_run: bool) -> int:
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or "custom-app"
    target = user_dir / f"kosmio-user-{slug}.desktop"
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Exec={exec_cmd}",
        f"Comment={comment or 'Benutzerdefinierter Kosmio Autostart'}",
        "Hidden=false",
        "X-GNOME-Autostart-enabled=true",
    ]
    if delay > 0:
        lines.append(f"X-GNOME-Autostart-Delay={int(delay)}")
    content = "\n".join(lines) + "\n"
    print(f"[Startup] Erstelle Autostart-Eintrag: {target}")
    if dry_run:
        print(content)
        return 0
    user_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    return 0


def cmd_unit_action(scope: str, unit: str, action: str, dry_run: bool) -> int:
    cmd = ["systemctl"] + (["--user"] if scope == "user" else []) + [action, unit]
    if scope == "system":
        cmd = elevate_cmd(cmd)
    print(f"[Startup/Unit] {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("systemctl"):
        print("[FEHLER] systemctl nicht verfügbar.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_unit_log(scope: str, unit: str, lines: int) -> str:
    if not shutil.which("journalctl"):
        return "journalctl nicht verfügbar."
    cmd = ["journalctl"] + (["--user"] if scope == "user" else []) + ["-u", unit, "-n", str(max(1, lines)), "--no-pager"]
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return p.stdout.strip() or p.stderr.strip() or "(Keine Log-Einträge)"


def collect_status(user_dir: Path, system_dir: Path | None) -> dict[str, Any]:
    autostarts = list_autostart_entries(user_dir, system_dir)
    user_timers = query_systemd_timers("user")
    sys_timers = query_systemd_timers("system")
    return {
        "tool": "Kosmio Autostart-, Dienst- & Timer-Zentrale",
        "autostart_dir": str(user_dir),
        "autostart_count": len(autostarts),
        "autostart_enabled": sum(1 for a in autostarts if a["enabled"]),
        "autostarts": autostarts,
        "user_timers": user_timers,
        "system_timers": sys_timers,
        "systemctl_available": bool(shutil.which("systemctl")),
    }


def cmd_status(user_dir: Path, system_dir: Path | None, as_json: bool) -> int:
    st = collect_status(user_dir, system_dir)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Autostart-, Dienst- & Timer-Zentrale ===")
    print(f"Autostart-Apps : {st['autostart_enabled']}/{st['autostart_count']} aktiv")
    for a in st["autostarts"]:
        mark = "AN " if a["enabled"] else "AUS"
        print(f"  [{mark}] {a['name']} ({a['file']}) -> {a['exec']}")
    print(f"User-Timer     : {len(st['user_timers'])} | System-Timer: {len(st['system_timers'])}")
    for t in st["user_timers"] + st["system_timers"]:
        print(f"  - [{t['scope']}] {t['unit']} -> {t['activates']} ({t['schedule_info']})")
    return 0


def run_gtk4_gui(user_dir: Path, system_dir: Path | None) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioStartupApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Startup")

        def do_activate(self) -> None:
            st = collect_status(user_dir, system_dir)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Autostart-, Dienst- & Timer-Zentrale")
            win.set_default_size(900, 660)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # Tab 1: Autostart
            p_auto = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_a = Adw.PreferencesGroup(title=f"Autostart-Programme ({st['autostart_enabled']}/{st['autostart_count']} aktiv)")
            for item in st["autostarts"][:25]:
                row = Adw.SwitchRow(title=item["name"], subtitle=f"{item['file']} • {item['exec'][:80]}")
                row.set_active(bool(item["enabled"]))
                row.connect("notify::active", lambda r, _, f=item["file"]: self._toggle(f, r.get_active()))
                grp_a.add(row)
            p_auto.append(grp_a)

            grp_new = Adw.PreferencesGroup(title="Neues Autostart-Programm hinzufügen")
            self.ent_name = Adw.EntryRow(title="Anzeigename")
            self.ent_exec = Adw.EntryRow(title="Befehl (z. B. /usr/bin/vivaldi)")
            self.spin_del = Adw.SpinRow.new_with_range(0, 120, 1)
            self.spin_del.set_title("Startverzögerung (Sekunden)")
            grp_new.add(self.ent_name)
            grp_new.add(self.ent_exec)
            grp_new.add(self.spin_del)
            p_auto.append(grp_new)
            b_add = Gtk.Button(label="Autostart anlegen")
            b_add.add_css_class("suggested-action")
            b_add.connect("clicked", self._on_add)
            p_auto.append(b_add)
            sc1 = Gtk.ScrolledWindow()
            sc1.set_child(p_auto)
            stack.add_titled_with_icon(sc1, "autostart", "Autostart", "system-run-symbolic")

            # Tab 2: Timer
            p_tim = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            all_timers = st["user_timers"] + st["system_timers"]
            grp_t = Adw.PreferencesGroup(title=f"Systemd-Timer & Zeitpläne ({len(all_timers)})")
            for tm in all_timers[:30]:
                r = Adw.ActionRow(title=f"[{tm['scope']}] {tm['unit']}", subtitle=f"Startet: {tm['activates']} • {tm['schedule_info'][:90]}")
                b_run = Gtk.Button(label="Jetzt starten", valign=Gtk.Align.CENTER)
                b_run.connect("clicked", lambda *_, s=tm["scope"], u=tm["activates"]: self._unit_act(s, u, "start"))
                r.add_suffix(b_run)
                grp_t.add(r)
            p_tim.append(grp_t)
            sc2 = Gtk.ScrolledWindow()
            sc2.set_child(p_tim)
            stack.add_titled_with_icon(sc2, "timers", "Zeitpläne & Timer", "alarm-symbolic")

            # Tab 3: Dienste & Live-Log
            p_svc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_s = Adw.PreferencesGroup(title="Dienst-Steuerung & journalctl-Vorschau")
            self.dd_scope = Gtk.DropDown.new_from_strings(["user", "system"])
            r_sc = Adw.ActionRow(title="Bereich (User / System)")
            r_sc.add_suffix(self.dd_scope)
            self.ent_unit = Adw.EntryRow(title="Unit-Name (z. B. kosmio-backup.timer oder firewalld.service)")
            grp_s.add(r_sc)
            grp_s.add(self.ent_unit)
            p_svc.append(grp_s)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for lbl, act in (("Start", "start"), ("Stop", "stop"), ("Neustart", "restart"), ("Enable", "enable"), ("Disable", "disable")):
                b = Gtk.Button(label=lbl)
                b.connect("clicked", lambda *_, a=act: self._unit_act("user" if int(self.dd_scope.get_selected()) == 0 else "system", self.ent_unit.get_text().strip(), a))
                btn_row.append(b)
            b_log = Gtk.Button(label="Log laden")
            b_log.add_css_class("suggested-action")
            b_log.connect("clicked", self._on_load_log)
            btn_row.append(b_log)
            p_svc.append(btn_row)

            self.log_view = Gtk.TextView(editable=False, monospace=True, vexpand=True)
            self.log_view.set_size_request(-1, 260)
            p_svc.append(self.log_view)
            stack.add_titled_with_icon(p_svc, "services", "Dienste & Logs", "utilities-terminal-symbolic")

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0, margin_start=16, margin_bottom=8)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.append(stack)
            outer.append(self.lbl)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

        def _toggle(self, filename: str, active: bool) -> None:
            rc = cmd_toggle_autostart(filename, "on" if active else "off", None, user_dir, system_dir, False)
            self.lbl.set_text(f"Autostart {filename}: {'aktiviert' if active else 'deaktiviert'} (Exit {rc}).")

        def _on_add(self, *_: object) -> None:
            name = self.ent_name.get_text().strip()
            ex = self.ent_exec.get_text().strip()
            if not name or not ex:
                self.lbl.set_text("Bitte Name und Befehl angeben.")
                return
            rc = cmd_add_autostart(name, ex, int(self.spin_del.get_value()), "", user_dir, False)
            self.lbl.set_text(f"Autostart '{name}' erstellt (Exit {rc}).")

        def _unit_act(self, scope: str, unit: str, action: str) -> None:
            if not unit:
                self.lbl.set_text("Bitte eine systemd-Unit angeben.")
                return
            rc = cmd_unit_action(scope, unit, action, False)
            self.lbl.set_text(f"systemctl ({scope}) {action} {unit} -> Exit {rc}.")

        def _on_load_log(self, *_: object) -> None:
            unit = self.ent_unit.get_text().strip()
            if not unit:
                return
            scope = "user" if int(self.dd_scope.get_selected()) == 0 else "system"
            txt = cmd_unit_log(scope, unit, 30)
            self.log_view.get_buffer().set_text(txt)

    return int(KosmioStartupApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-startup", description="Kosmio OS Autostart-, Dienst- & Timer-Zentrale")
    parser.add_argument("--autostart-dir", default=str(default_user_autostart_dir()), help="User-Autostart-Ordner")
    parser.add_argument("--system-autostart-dir", default="/etc/xdg/autostart", help="System-Autostart-Ordner")
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Zentrale öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Autostart-Einträge & Timer anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_tg = sub.add_parser("toggle-autostart", help="Autostart-Eintrag aktivieren/deaktivieren")
    p_tg.add_argument("--name", required=True, help="Dateiname (z. B. app.desktop)")
    p_tg.add_argument("--state", choices=["on", "off"], required=True)
    p_tg.add_argument("--delay", type=int, default=None, help="Startverzögerung in Sekunden")

    p_ad = sub.add_parser("add-autostart", help="Neuen Autostart-Eintrag anlegen")
    p_ad.add_argument("--name", required=True)
    p_ad.add_argument("--exec", dest="exec_cmd", required=True)
    p_ad.add_argument("--delay", type=int, default=0)
    p_ad.add_argument("--comment", default="")

    p_ua = sub.add_parser("unit-action", help="Systemd-Dienst oder Timer steuern")
    p_ua.add_argument("--scope", choices=["user", "system"], default="user")
    p_ua.add_argument("--unit", required=True)
    p_ua.add_argument("--action", choices=["start", "stop", "restart", "enable", "disable"], required=True)

    p_ul = sub.add_parser("unit-log", help="Letzte journalctl-Zeilen einer Unit anzeigen")
    p_ul.add_argument("--scope", choices=["user", "system"], default="user")
    p_ul.add_argument("--unit", required=True)
    p_ul.add_argument("--lines", type=int, default=30)

    args = parser.parse_args(argv)
    user_dir = Path(args.autostart_dir)
    sys_dir = Path(args.system_autostart_dir) if args.system_autostart_dir else None

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(user_dir, sys_dir)
        except Exception as exc:
            print(f"[Startup] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(user_dir, sys_dir, False)

    if args.command in (None, "status"):
        return cmd_status(user_dir, sys_dir, getattr(args, "json", False))
    if args.command == "toggle-autostart":
        return cmd_toggle_autostart(args.name, args.state, args.delay, user_dir, sys_dir, args.dry_run)
    if args.command == "add-autostart":
        return cmd_add_autostart(args.name, args.exec_cmd, args.delay, args.comment, user_dir, args.dry_run)
    if args.command == "unit-action":
        return cmd_unit_action(args.scope, args.unit, args.action, args.dry_run)
    if args.command == "unit-log":
        print(cmd_unit_log(args.scope, args.unit, args.lines))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

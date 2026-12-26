#!/usr/bin/env python3
"""
Kosmio OS Automator: Grafische Aufgabenplanung & Ordner-Regeln (kosmio-automate)

Wie macOS Automator / Kurzbefehle + Windows Aufgabenplanung — nativ auf systemd-User-Units:
  - Zeitgesteuerte Aufgaben (`systemd.timer`: hourly, daily, weekly, boot/login oder OnCalendar)
  - Ordner-Wächter (`systemd.path`: PathChanged / DirectoryNotEmpty -> sofortige Aktion)
  - 1-Klick-Kosmio-Vorlagen (Paperless-Posteingang OCR, GameVault Savegame-Backup, Shader-Cleanup)
  - Native GTK4/Libadwaita-GUI zum Anlegen, Testen, Pausieren & Entfernen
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

PRESETS: dict[str, dict[str, str]] = {
    "paperless-inbox": {
        "title": "Posteingang sofort OCR-archivieren",
        "kind": "path",
        "watch_dir": "~/Dokumente/Posteingang",
        "exec": "/usr/local/bin/kosmio-paperless process-inbox",
        "desc": "Wandelt neue Scans/PDFs in ~/Dokumente/Posteingang automatisch in durchsuchbare PDF/A um",
    },
    "gamevault-weekly": {
        "title": "Wöchentliches Spielstand-Backup (GameVault)",
        "kind": "timer",
        "schedule": "Sun *-*-* 20:00:00",
        "exec": "/usr/local/bin/kosmio-gamevault backup-saves",
        "desc": "Sichert jeden Sonntag alle Spielstände (Steam, Wine, DOSBox, ScummVM, RetroArch)",
    },
    "shader-monthly": {
        "title": "Monatliche Shader-Cache-Bereinigung",
        "kind": "timer",
        "schedule": "monthly",
        "exec": "/usr/local/bin/kosmio-gamevault clean-caches",
        "desc": "Bereinigt einmal im Monat alte Steam-, Mesa-, NVIDIA- & Lutris-Shader-Caches",
    },
    "downloads-dupes": {
        "title": "Täglicher Duplikat-Bericht für ~/Downloads",
        "kind": "timer",
        "schedule": "daily",
        "exec": "/usr/local/bin/kosmio-powerfiles find-duplicates",
        "desc": "Prüft ~/Downloads automatisch auf doppelte Dateien",
    },
}

UNIT_PREFIX = "kosmio-auto-"


def _systemd_user_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "systemd" / "user"


def _registry_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "automate-rules.json"


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", name.strip().lower()).strip("-")
    return s or "regel"


def _load_rules(home: Path | None = None) -> list[dict[str, Any]]:
    p = _registry_file(home)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_rules(rules: list[dict[str, Any]], home: Path | None = None) -> None:
    p = _registry_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rules, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _systemctl_user(args: list[str], dry_run: bool) -> int:
    if dry_run or not shutil.which("systemctl"):
        return 0
    return subprocess.run(["systemctl", "--user", *args], check=False).returncode


def create_rule(
    name: str,
    kind: str,
    exec_cmd: str,
    schedule: str | None = None,
    watch_dir: str | None = None,
    desc: str = "",
    dry_run: bool = False,
    home: Path | None = None,
) -> int:
    slug = _slugify(name)
    unit_base = f"{UNIT_PREFIX}{slug}"
    unit_dir = _systemd_user_dir(home)
    service_file = unit_dir / f"{unit_base}.service"
    trigger_ext = "path" if kind == "path" else "timer"
    trigger_file = unit_dir / f"{unit_base}.{trigger_ext}"

    service_txt = (
        "[Unit]\n"
        f"Description=Kosmio Automator: {desc or name}\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={exec_cmd}\n"
    )

    if kind == "path":
        resolved = str(Path(watch_dir or "~/Dokumente/Posteingang").expanduser())
        trigger_txt = (
            "[Unit]\n"
            f"Description=Kosmio Automator Ordner-Wächter: {name}\n"
            "\n"
            "[Path]\n"
            f"DirectoryNotEmpty={resolved}\n"
            f"PathModified={resolved}\n"
            "\n"
            "[Install]\n"
            "WantedBy=default.target\n"
        )
    else:
        cal = schedule or "daily"
        trigger_txt = (
            "[Unit]\n"
            f"Description=Kosmio Automator Zeitplan: {name}\n"
            "\n"
            "[Timer]\n"
            f"OnCalendar={cal}\n"
            "Persistent=true\n"
            "\n"
            "[Install]\n"
            "WantedBy=timers.target\n"
        )

    print(f"[Automator] Regel '{slug}' ({kind}): {exec_cmd}")
    print(f"  Service: {service_file}")
    print(f"  Trigger: {trigger_file}")
    if dry_run:
        return 0

    unit_dir.mkdir(parents=True, exist_ok=True)
    service_file.write_text(service_txt, encoding="utf-8", newline="\n")
    trigger_file.write_text(trigger_txt, encoding="utf-8", newline="\n")
    if kind == "path" and watch_dir:
        Path(watch_dir).expanduser().mkdir(parents=True, exist_ok=True)

    rules = [r for r in _load_rules(home) if r.get("slug") != slug]
    rules.append(
        {
            "slug": slug,
            "name": name,
            "kind": kind,
            "exec": exec_cmd,
            "schedule": schedule if kind == "timer" else None,
            "watch_dir": watch_dir if kind == "path" else None,
            "desc": desc,
            "enabled": True,
            "service_file": str(service_file),
            "trigger_file": str(trigger_file),
        }
    )
    _save_rules(rules, home)

    _systemctl_user(["daemon-reload"], dry_run=False)
    _systemctl_user(["enable", "--now", f"{unit_base}.{trigger_ext}"], dry_run=False)
    print(f"[Automator] Regel '{slug}' aktiviert.")
    return 0


def remove_rule(name: str, dry_run: bool, home: Path | None = None) -> int:
    slug = _slugify(name)
    unit_base = f"{UNIT_PREFIX}{slug}"
    unit_dir = _systemd_user_dir(home)
    print(f"[Automator] Entferne Regel '{slug}'...")
    if dry_run:
        return 0
    for ext in ("timer", "path"):
        _systemctl_user(["disable", "--now", f"{unit_base}.{ext}"], dry_run=False)
        (unit_dir / f"{unit_base}.{ext}").unlink(missing_ok=True)
    (unit_dir / f"{unit_base}.service").unlink(missing_ok=True)
    _systemctl_user(["daemon-reload"], dry_run=False)
    rules = [r for r in _load_rules(home) if r.get("slug") != slug]
    _save_rules(rules, home)
    print(f"[Automator] Regel '{slug}' entfernt.")
    return 0


def cmd_apply_preset(preset_key: str, dry_run: bool, home: Path | None = None) -> int:
    p = PRESETS[preset_key]
    return create_rule(
        name=preset_key,
        kind=p["kind"],
        exec_cmd=p["exec"],
        schedule=p.get("schedule"),
        watch_dir=p.get("watch_dir"),
        desc=p["title"],
        dry_run=dry_run,
        home=home,
    )


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    rules = _load_rules(home)
    payload: dict[str, Any] = {
        "tool": "Kosmio Automator (Aufgabenplaner & Ordner-Regeln)",
        "systemctl_available": bool(shutil.which("systemctl")),
        "presets": list(PRESETS.keys()),
        "rule_count": len(rules),
        "rules": rules,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Automator (Aufgabenplaner & Ordner-Wächter) ===")
    print(f"Aktive Regeln      : {len(rules)}")
    print(f"1-Klick-Vorlagen   : {', '.join(PRESETS.keys())}")
    for r in rules:
        detail = r.get("watch_dir") or r.get("schedule") or "-"
        print(f"  - {r['slug']} [{r['kind']}] ({detail}) -> {r['exec']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioAutomateApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Automate")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Automator (Aufgaben & Ordner-Regeln)")
            win.set_default_size(860, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Automator",
                    subtitle="Grafische systemd-User-Timer & Ordner-Aktionen (macOS Automator / Aufgabenplanung)",
                )
            )
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_p = Adw.PreferencesGroup(title="1-Klick-Vorlagen", description="Sofort einsatzbereite Kosmio-Automatisierungen")
            for key, meta in PRESETS.items():
                row = Adw.ActionRow(title=meta["title"], subtitle=meta["desc"])
                btn = Gtk.Button(label="Aktivieren", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=key: self._activate_preset(k))
                row.add_suffix(btn)
                grp_p.add(row)
            box.append(grp_p)

            grp_c = Adw.PreferencesGroup(title="Eigene Aufgabe / Ordner-Regel anlegen")
            self.en_name = Adw.EntryRow(title="Regelname (z. B. mein-backup)")
            self.en_exec = Adw.EntryRow(title="Befehl (z. B. /usr/local/bin/kosmio-backup run)")
            self.en_sched = Adw.EntryRow(title="Zeitplan (daily, weekly, Mon 09:00) oder Ordnerpfad")
            self.dd_kind = Gtk.DropDown.new_from_strings(["timer — Zeitplan (systemd.timer)", "path — Ordner-Wächter (systemd.path)"])
            row_kind = Adw.ActionRow(title="Auslöser-Typ")
            row_kind.add_suffix(self.dd_kind)
            for r in (self.en_name, row_kind, self.en_sched, self.en_exec):
                grp_c.add(r)
            box.append(grp_c)

            btn_add = Gtk.Button(label="Regel speichern & aktivieren")
            btn_add.add_css_class("suggested-action")
            btn_add.connect("clicked", self._on_create)
            box.append(btn_add)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _activate_preset(self, key: str) -> None:
            rc = cmd_apply_preset(key, False)
            self.lbl.set_text(f"Vorlage '{key}' aktiviert!" if rc == 0 else "Fehler beim Aktivieren.")

        def _on_create(self, _b: Any) -> None:
            name = self.en_name.get_text().strip()
            cmd = self.en_exec.get_text().strip()
            val = self.en_sched.get_text().strip()
            kind = "path" if int(self.dd_kind.get_selected()) == 1 else "timer"
            if not name or not cmd:
                self.lbl.set_text("Bitte Name und Befehl ausfüllen.")
                return
            rc = create_rule(
                name=name,
                kind=kind,
                exec_cmd=cmd,
                schedule=val or "daily" if kind == "timer" else None,
                watch_dir=val or "~/Dokumente/Posteingang" if kind == "path" else None,
                dry_run=False,
            )
            self.lbl.set_text(f"Regel '{name}' gespeichert & aktiv." if rc == 0 else "Fehler.")

    return int(KosmioAutomateApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-automate",
        description="Kosmio OS Automator: Grafische Aufgabenplanung & Ordner-Regeln (systemd-User-Timer & Path)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Automator öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Alle aktiven Automator-Regeln & Vorlagen anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_pr = sub.add_parser("apply-preset", help="1-Klick-Kosmio-Vorlage aktivieren")
    p_pr.add_argument("--preset", choices=list(PRESETS.keys()), required=True)
    p_pr.add_argument("--home", type=Path, default=None)

    p_add = sub.add_parser("create", help="Eigene Timer- oder Ordner-Regel erstellen")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--kind", choices=["timer", "path"], default="timer")
    p_add.add_argument("--exec", dest="exec_cmd", required=True)
    p_add.add_argument("--schedule", default="daily")
    p_add.add_argument("--watch-dir", default=None)
    p_add.add_argument("--desc", default="")
    p_add.add_argument("--home", type=Path, default=None)

    p_rm = sub.add_parser("remove", help="Bestehende Automator-Regel entfernen")
    p_rm.add_argument("--name", required=True)
    p_rm.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Automator] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "apply-preset":
        return cmd_apply_preset(args.preset, args.dry_run, args.home)
    if args.command == "create":
        return create_rule(args.name, args.kind, args.exec_cmd, args.schedule, args.watch_dir, args.desc, args.dry_run, args.home)
    if args.command == "remove":
        return remove_rule(args.name, args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Verschlüsseltes Backup-Center (kosmio-backup)

Deduplizierte, verschlüsselte Backups auf USB-Laufwerke, NAS (SMB/NFS/SFTP)
oder Cloud-Speicher (Rclone: OneDrive, Google Drive, S3, Nextcloud/WebDAV)
mit Restic oder BorgBackup sowie automatischem systemd-User-Zeitplan.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def config_path() -> Path:
    return Path.home() / ".config" / "kosmio" / "backup-profiles.json"


def backup_key_path(name: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name.strip()) or "default"
    return Path.home() / ".config" / "kosmio" / "backup-keys" / f"{safe}.key"


def ensure_password_key(name: str, passphrase: str | None = None) -> Path:
    kp = backup_key_path(name)
    kp.parent.mkdir(parents=True, exist_ok=True)
    if passphrase is not None or not kp.exists():
        secret = passphrase if passphrase is not None else secrets.token_urlsafe(32)
        kp.write_text(secret.strip() + "\n", encoding="utf-8", newline="\n")
        try:
            os.chmod(kp, 0o600)
        except OSError:
            pass
    return kp


def build_engine_env(name: str, engine: str, password_file: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    kp = Path(password_file) if password_file else backup_key_path(name)
    if engine == "restic":
        if kp.exists():
            env["RESTIC_PASSWORD_FILE"] = str(kp)
        elif shutil.which("secret-tool"):
            env["RESTIC_PASSWORD_COMMAND"] = f"secret-tool lookup service kosmio-backup profile {name}"
    else:
        if kp.exists():
            env["BORG_PASSCOMMAND"] = f"cat {kp}"
        elif shutil.which("secret-tool"):
            env["BORG_PASSCOMMAND"] = f"secret-tool lookup service kosmio-backup profile {name}"
    return env


def systemd_user_dir() -> Path:
    return Path.home() / ".config" / "systemd" / "user"


def load_profiles() -> dict[str, Any]:
    p = config_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"profiles": {}}


def save_profiles(data: dict[str, Any]) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def default_sources() -> list[str]:
    return [str(Path.home())]


def cmd_status(as_json: bool) -> int:
    data = load_profiles()
    profiles = data.get("profiles", {})
    timer_file = systemd_user_dir() / "kosmio-backup.timer"
    timer_active = False
    if shutil.which("systemctl") and timer_file.exists():
        proc = subprocess.run(["systemctl", "--user", "is-active", "kosmio-backup.timer"], capture_output=True, text=True, check=False)
        timer_active = proc.returncode == 0

    payload: dict[str, Any] = {
        "tool": "Kosmio Verschlüsseltes Backup-Center",
        "restic_installed": bool(shutil.which("restic")),
        "borg_installed": bool(shutil.which("borg")),
        "rclone_installed": bool(shutil.which("rclone")),
        "profile_count": len(profiles),
        "profiles": profiles,
        "timer_configured": timer_file.exists(),
        "timer_active": timer_active,
        "config_file": str(config_path()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Verschlüsseltes Backup-Center ===")
    print(f"Restic Engine      : {'OK' if payload['restic_installed'] else 'Im ISO enthalten'}")
    print(f"BorgBackup Engine  : {'OK' if payload['borg_installed'] else 'Im ISO enthalten'}")
    print(f"Rclone Cloud/NAS   : {'OK' if payload['rclone_installed'] else 'Im ISO enthalten'}")
    print(f"Auto-Zeitplan      : {'Aktiv' if timer_active else ('Konfiguriert' if timer_file.exists() else 'Aus')}")
    print(f"Gespeicherte Ziele : {len(profiles)}")
    for name, prof in profiles.items():
        print(f"  - {name}: [{prof.get('engine', 'restic')}] -> {prof.get('repo', '?')}")
    return 0


def cmd_init(name: str, engine: str, repo: str, sources: list[str], dry_run: bool) -> int:
    if engine == "restic":
        init_cmd = ["restic", "-r", repo, "init"]
    else:
        init_cmd = ["borg", "init", "--encryption=repokey-blake2", repo]

    print(f"[Backup] Initialisiere verschlüsseltes {engine.upper()}-Repository '{name}' -> {repo}")
    print(f"  $ {' '.join(init_cmd)}")
    if dry_run:
        return 0

    if not shutil.which(engine):
        print(f"[FEHLER] Engine '{engine}' ist nicht installiert.", file=sys.stderr)
        return 1

    res = subprocess.run(init_cmd, check=False)
    if res.returncode != 0:
        print(f"[FEHLER] Initialisierung fehlgeschlagen (Exit-Code {res.returncode}).", file=sys.stderr)
        return res.returncode

    data = load_profiles()
    data.setdefault("profiles", {})[name] = {
        "engine": engine,
        "repo": repo,
        "sources": sources or default_sources(),
        "excludes": [".cache", "node_modules", ".local/share/Trash", ".local/share/Steam/steamapps"],
    }
    save_profiles(data)
    print(f"[Backup] Profil '{name}' gespeichert unter {config_path()}")
    return 0


def _resolve_profile(name: str, repo_override: str | None, engine_override: str | None) -> dict[str, Any]:
    data = load_profiles()
    prof = dict(data.get("profiles", {}).get(name, {}))
    if engine_override:
        prof["engine"] = engine_override
    if repo_override:
        prof["repo"] = repo_override
    prof.setdefault("engine", "restic")
    prof.setdefault("repo", str(Path.home() / "KosmioBackups" / "restic-repo"))
    prof.setdefault("sources", default_sources())
    prof.setdefault("excludes", [".cache", "node_modules", ".local/share/Trash"])
    return prof


def cmd_run(name: str, repo_override: str | None, engine_override: str | None, sources_override: list[str], dry_run: bool) -> int:
    prof = _resolve_profile(name, repo_override, engine_override)
    engine = prof["engine"]
    repo = prof["repo"]
    sources = sources_override or prof["sources"]
    excludes = prof["excludes"]

    if engine == "restic":
        backup_cmd = ["restic", "-r", repo, "backup", *sources]
        for ex in excludes:
            backup_cmd.extend(["--exclude", ex])
        prune_cmd = ["restic", "-r", repo, "forget", "--prune", "--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "6"]
    else:
        backup_cmd = ["borg", "create", "--compression", "zstd,6", "--stats", f"{repo}::kosmio-{{now:%Y-%m-%d_%H-%M}}", *sources]
        for ex in excludes:
            backup_cmd.extend(["--exclude", ex])
        prune_cmd = ["borg", "prune", "--keep-daily=7", "--keep-weekly=4", "--keep-monthly=6", repo]

    print(f"[Backup] Starte verschlüsseltes Backup ({engine.upper()}) für Profil '{name}'...")
    print(f"  $ {' '.join(backup_cmd)}")
    print(f"  $ {' '.join(prune_cmd)}")
    if dry_run:
        return 0

    if not shutil.which(engine):
        print(f"[FEHLER] Engine '{engine}' nicht installiert.", file=sys.stderr)
        return 1

    env = build_engine_env(name, engine, prof.get("password_file"))
    res = subprocess.run(backup_cmd, env=env, check=False)
    if res.returncode != 0:
        return res.returncode
    subprocess.run(prune_cmd, env=env, check=False)
    print(f"[Backup] Backup '{name}' erfolgreich abgeschlossen & Retention bereinigt.")
    return 0


def cmd_snapshots(name: str, repo_override: str | None, engine_override: str | None, dry_run: bool) -> int:
    prof = _resolve_profile(name, repo_override, engine_override)
    engine = prof["engine"]
    repo = prof["repo"]
    cmd = ["restic", "-r", repo, "snapshots"] if engine == "restic" else ["borg", "list", repo]
    print(f"[Backup] Liste Snapshots für '{name}' ({repo}):")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(engine):
        print(f"[FEHLER] Engine '{engine}' nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_restore(name: str, snapshot: str, target: str, repo_override: str | None, engine_override: str | None, dry_run: bool) -> int:
    prof = _resolve_profile(name, repo_override, engine_override)
    engine = prof["engine"]
    repo = prof["repo"]
    target_path = Path(target)
    if engine == "restic":
        cmd = ["restic", "-r", repo, "restore", snapshot, "--target", str(target_path)]
    else:
        cmd = ["borg", "extract", f"{repo}::{snapshot}"]
    print(f"[Backup] Stelle Snapshot '{snapshot}' nach {target_path} wieder her...")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    target_path.mkdir(parents=True, exist_ok=True)
    if not shutil.which(engine):
        print(f"[FEHLER] Engine '{engine}' nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, cwd=str(target_path) if engine == "borg" else None, check=False).returncode


def cmd_schedule(name: str, interval: str, dry_run: bool) -> int:
    unit_dir = systemd_user_dir()
    svc_file = unit_dir / "kosmio-backup.service"
    tmr_file = unit_dir / "kosmio-backup.timer"

    if interval == "off":
        print("[Backup] Deaktiviere automatischen Backup-Zeitplan...")
        if dry_run:
            print("  [DRY-RUN] systemctl --user disable --now kosmio-backup.timer")
            return 0
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "--user", "disable", "--now", "kosmio-backup.timer"], check=False)
        tmr_file.unlink(missing_ok=True)
        svc_file.unlink(missing_ok=True)
        return 0

    cal_map = {"hourly": "hourly", "daily": "*-*-* 20:00:00", "weekly": "Sun *-*-* 18:00:00"}
    on_cal = cal_map[interval]
    prof = _resolve_profile(name, None, None)
    key_file = Path(prof.get("password_file") or backup_key_path(name))
    if not dry_run and not key_file.exists():
        key_file = ensure_password_key(name)
    env_line = (
        f"Environment=RESTIC_PASSWORD_FILE={key_file}\n"
        if prof["engine"] == "restic"
        else f"Environment=\"BORG_PASSCOMMAND=cat {key_file}\"\n"
    )
    svc_txt = (
        "[Unit]\n"
        f"Description=Kosmio OS Verschlüsseltes Backup ({name})\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"{env_line}"
        f"ExecStart=/usr/local/bin/kosmio-backup run --name {name}\n"
    )
    tmr_txt = (
        "[Unit]\n"
        f"Description=Kosmio OS Backup-Zeitplan ({interval})\n\n"
        "[Timer]\n"
        f"OnCalendar={on_cal}\n"
        "Persistent=true\n"
        "RandomizedDelaySec=15m\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    print(f"[Backup] Richte systemd-User-Timer ({interval} -> {on_cal}) für Profil '{name}' ein...")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {svc_file} & {tmr_file} und aktiviere kosmio-backup.timer")
        return 0

    unit_dir.mkdir(parents=True, exist_ok=True)
    svc_file.write_text(svc_txt, encoding="utf-8")
    tmr_file.write_text(tmr_txt, encoding="utf-8")
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-backup.timer"], check=False)
    print(f"[Backup] Automatischer Zeitplan '{interval}' aktiviert!")
    return 0


def cmd_set_key(name: str, passphrase: str | None, dry_run: bool) -> int:
    kp = backup_key_path(name)
    print(f"[Backup/Keyring] Richte 0600-Schlüsseldatei für unbeaufsichtigte Timer ein -> {kp}")
    if dry_run:
        return 0
    kp = ensure_password_key(name, passphrase)
    data = load_profiles()
    if name in data.get("profiles", {}):
        data["profiles"][name]["password_file"] = str(kp)
        save_profiles(data)
    print(f"[Backup/Keyring] Schlüsseldatei bereit (chmod 0600): {kp}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBackupApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Backup")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Verschlüsseltes Backup-Center (Restic / Borg)")
            win.set_default_size(840, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Backup-Center", subtitle="Dedupliziert • Verschlüsselt • Automatischer Keyring-Timer • USB / NAS / Cloud"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Backup-Profil & automatischer Zeitplan")
            self.en_name = Adw.EntryRow(title="Profilname")
            self.en_name.set_text("default")
            self.en_repo = Adw.EntryRow(title="Ziel-Repository (USB-Pfad, SFTP oder rclone:<remote>:pfad)")
            self.en_repo.set_text(str(Path.home() / "KosmioBackups" / "restic-repo"))
            self.dd_eng = Gtk.DropDown.new_from_strings(["restic", "borg"])
            r_e = Adw.ActionRow(title="Backup-Engine")
            r_e.add_suffix(self.dd_eng)
            self.dd_int = Gtk.DropDown.new_from_strings(["daily", "weekly", "hourly", "off"])
            r_i = Adw.ActionRow(title="Automatischer Timer-Intervall")
            r_i.add_suffix(self.dd_int)
            for w in (self.en_name, self.en_repo, r_e, r_i):
                grp.add(w)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_key = Gtk.Button(label="0600-Schlüssel erzeugen")
            b_key.connect("clicked", lambda *_: (cmd_set_key(self.en_name.get_text().strip() or "default", None, False), self.lbl.set_text("Schlüsseldatei erzeugt (0600).")))
            b_run = Gtk.Button(label="Backup jetzt starten")
            b_run.add_css_class("suggested-action")
            b_run.connect("clicked", lambda *_: (cmd_run(self.en_name.get_text().strip() or "default", self.en_repo.get_text().strip(), ["restic", "borg"][int(self.dd_eng.get_selected())], [], False), self.lbl.set_text("Backup-Lauf gestartet.")))
            b_tmr = Gtk.Button(label="Auto-Timer anwenden")
            b_tmr.connect("clicked", lambda *_: (cmd_schedule(self.en_name.get_text().strip() or "default", ["daily", "weekly", "hourly", "off"][int(self.dd_int.get_selected())], False), self.lbl.set_text("Backup-Timer aktualisiert.")))
            for b in (b_key, b_run, b_tmr):
                row.append(b)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioBackupApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-backup",
        description="Kosmio OS Verschlüsseltes Backup-Center (Restic, BorgBackup & Rclone)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Backup-Center öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Backup-Engines, Profile & Zeitplan-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    p_init = sub.add_parser("init", help="Neues verschlüsseltes Backup-Repository anlegen")
    p_init.add_argument("--name", default="default", help="Profilname")
    p_init.add_argument("--engine", choices=["restic", "borg"], default="restic", help="Backup-Engine")
    p_init.add_argument("--repo", required=True, help="Zielpfad, SFTP/NAS-URL oder rclone:<remote>:pfad")
    p_init.add_argument("--sources", default="", help="Kommagetrennte Quellverzeichnisse (Standard: $HOME)")

    p_run = sub.add_parser("run", help="Backup sofort ausführen + alte Stände bereinigen")
    p_run.add_argument("--name", default="default", help="Profilname")
    p_run.add_argument("--repo", default=None, help="Repository optional überschreiben")
    p_run.add_argument("--engine", choices=["restic", "borg"], default=None, help="Engine optional überschreiben")
    p_run.add_argument("--sources", default="", help="Kommagetrennte Quellverzeichnisse")

    p_sn = sub.add_parser("snapshots", help="Alle gespeicherten verschlüsselten Sicherungspunkte anzeigen")
    p_sn.add_argument("--name", default="default", help="Profilname")
    p_sn.add_argument("--repo", default=None, help="Repository optional überschreiben")
    p_sn.add_argument("--engine", choices=["restic", "borg"], default=None, help="Engine optional überschreiben")

    p_rs = sub.add_parser("restore", help="Snapshot sicher wiederherstellen")
    p_rs.add_argument("--name", default="default", help="Profilname")
    p_rs.add_argument("--snapshot", default="latest", help="Snapshot-ID oder 'latest'")
    p_rs.add_argument("--target", required=True, help="Zielordner für die Wiederherstellung")
    p_rs.add_argument("--repo", default=None, help="Repository optional überschreiben")
    p_rs.add_argument("--engine", choices=["restic", "borg"], default=None, help="Engine optional überschreiben")

    p_sc = sub.add_parser("schedule", help="Automatischen Backup-Zeitplan (systemd user timer) setzen")
    p_sc.add_argument("--name", default="default", help="Profilname")
    p_sc.add_argument("--interval", choices=["hourly", "daily", "weekly", "off"], default="daily", help="Intervall")

    p_ky = sub.add_parser("set-key", help="0600-Passwortdatei für unbeaufsichtigte Backup-Timer einrichten")
    p_ky.add_argument("--name", default="default")
    p_ky.add_argument("--passphrase", default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Backup] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)
    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "init":
        srcs = [s.strip() for s in args.sources.split(",") if s.strip()]
        return cmd_init(args.name, args.engine, args.repo, srcs, args.dry_run)
    if args.command == "run":
        srcs = [s.strip() for s in args.sources.split(",") if s.strip()]
        return cmd_run(args.name, args.repo, args.engine, srcs, args.dry_run)
    if args.command == "snapshots":
        return cmd_snapshots(args.name, args.repo, args.engine, args.dry_run)
    if args.command == "restore":
        return cmd_restore(args.name, args.snapshot, args.target, args.repo, args.engine, args.dry_run)
    if args.command == "schedule":
        return cmd_schedule(args.name, args.interval, args.dry_run)
    if args.command == "set-key":
        return cmd_set_key(args.name, args.passphrase, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

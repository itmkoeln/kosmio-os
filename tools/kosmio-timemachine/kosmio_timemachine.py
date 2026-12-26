#!/usr/bin/env python3
"""
Kosmio OS Btrfs-Zeitreise & Snapshot-Manager (kosmio-timemachine)

Verwaltet Btrfs-Snapshots (@snapshots) und Snapper für 1-Klick-Zeitreisen & Rollbacks:
  - kosmio-timemachine status
  - kosmio-timemachine list [--json]
  - kosmio-timemachine create --desc "Vor Kernel-Update"
  - kosmio-timemachine rollback <snapshot-id>
  - kosmio-timemachine cleanup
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

SNAPSHOT_DIR = Path("/.snapshots")


def is_live_iso() -> bool:
    return Path("/run/archiso").exists() or os.environ.get("KOSMIO_FORCE_LIVE_ISO", "") == "1"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def run_cmd(cmd: list[str], dry_run: bool = False) -> subprocess.CompletedProcess[str] | None:
    full = elevate_cmd(cmd)
    if dry_run:
        print(f"[DRY-RUN] $ {' '.join(full)}")
        return None
    return subprocess.run(full, capture_output=True, text=True, check=False)


def list_snapshots() -> list[dict[str, str]]:
    if shutil.which("snapper"):
        proc = subprocess.run(["snapper", "--jsonout", "-c", "root", "list"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            try:
                raw = json.loads(proc.stdout).get("root", [])
                return [
                    {
                        "id": str(item.get("number", "")),
                        "date": str(item.get("date", "")),
                        "type": str(item.get("type", "single")),
                        "description": str(item.get("description", "")),
                    }
                    for item in raw
                ]
            except Exception:
                pass
    if SNAPSHOT_DIR.exists():
        entries = []
        for idx, p in enumerate(sorted(SNAPSHOT_DIR.iterdir()), 1):
            entries.append({"id": str(idx), "date": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"), "type": "btrfs", "description": p.name})
        return entries
    return []


def cmd_status(as_json: bool) -> int:
    snaps = list_snapshots()
    info = {
        "tool": "Kosmio Btrfs-Zeitreise",
        "live_iso": is_live_iso(),
        "snapper_installed": bool(shutil.which("snapper")),
        "btrfs_installed": bool(shutil.which("btrfs")),
        "snapshot_dir": str(SNAPSHOT_DIR),
        "snapshot_dir_exists": SNAPSHOT_DIR.exists(),
        "snapshot_count": len(snaps),
    }
    if as_json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio Btrfs-Zeitreise (Snapshot-Manager) ===")
    if info["live_iso"]:
        print("Modus:              [LIVE-ISO] Btrfs-Snapshots sind erst nach der Installation aktiv (kosmio-installer-gui)")
    print(f"Snapper:            {'OK' if info['snapper_installed'] else 'Vorbereitet (im ISO enthalten)'}")
    print(f"Btrfs-Progs:        {'OK' if info['btrfs_installed'] else 'Vorbereitet (im ISO enthalten)'}")
    print(f"Snapshot-Ablage:    {info['snapshot_dir']} ({'aktiv' if info['snapshot_dir_exists'] else 'wird bei Installation angelegt'})")
    print(f"Gespeicherte Punkte: {info['snapshot_count']}")
    return 0


def sync_boot_entries(
    entries_dir: Path = Path("/boot/loader/entries"),
    max_entries: int = 3,
    root_opts: str | None = None,
    snapshots_override: list[dict[str, str]] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Synchronisiert die letzten N Btrfs-Snapshots als direkt bootbare systemd-boot-Einträge."""
    snaps = snapshots_override if snapshots_override is not None else list_snapshots()
    base_opts = root_opts
    if not base_opts and entries_dir.exists():
        for cand in ("kosmio-slot-a+3.conf", "kosmio-slot-a.conf", "kosmio-slot-b+3.conf"):
            cf = entries_dir / cand
            if cf.exists():
                for ln in cf.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.strip().startswith("options "):
                        base_opts = ln.strip()[len("options "):].strip()
                        break
            if base_opts:
                break
    if not base_opts:
        base_opts = "root=LABEL=KOSMIO_SYS rootflags=subvol=@root-a rw quiet splash"

    chosen = [s for s in snaps if str(s.get("id", "")).strip() not in ("", "0")][-max(1, max_entries):]
    written: list[str] = []
    removed: list[str] = []
    if not dry_run:
        entries_dir.mkdir(parents=True, exist_ok=True)
        keep_names = {f"kosmio-snap-{s['id']}.conf" for s in chosen}
        for old in sorted(entries_dir.glob("kosmio-snap-*.conf")):
            if old.name not in keep_names:
                old.unlink(missing_ok=True)
                removed.append(old.name)
        import re as _re

        for s in chosen:
            sid = str(s["id"]).strip()
            desc = str(s.get("description") or f"Snapshot #{sid}").replace("\n", " ")[:60]
            date_s = str(s.get("date") or "")[:16]
            snap_opts = _re.sub(r"rootflags=subvol=[^\s]+", f"rootflags=subvol=@snapshots/{sid}/snapshot", base_opts)
            if "rootflags=subvol=" not in snap_opts:
                snap_opts = f"{snap_opts} rootflags=subvol=@snapshots/{sid}/snapshot"
            snap_opts = _re.sub(r"\brw\b", "ro", snap_opts)
            fname = f"kosmio-snap-{sid}.conf"
            body = (
                f"title   Kosmio OS Snapshot #{sid} ({date_s} — {desc})\n"
                "linux   /vmlinuz-linux\n"
                "initrd  /initramfs-linux.img\n"
                f"options {snap_opts}\n"
            )
            (entries_dir / fname).write_text(body, encoding="utf-8", newline="\n")
            written.append(fname)
    return {
        "entries_dir": str(entries_dir),
        "max_entries": max_entries,
        "written": written,
        "removed": removed,
        "dry_run": dry_run,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-timemachine", description="Kosmio OS Btrfs-Zeitreise & 1-Klick-Rollback")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    st_p = sub.add_parser("status", help="Status der Btrfs-Zeitreise anzeigen")
    st_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Ausgabe als JSON")
    ls_p = sub.add_parser("list", help="Alle Wiederherstellungspunkte auflisten")
    ls_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Ausgabe als JSON")

    cr = sub.add_parser("create", help="Neuen Read-Only-Wiederherstellungspunkt anlegen")
    cr.add_argument("--desc", default="Manueller Kosmio-Snapshot", help="Beschreibung")

    rb = sub.add_parser("rollback", help="Auf einen früheren Snapshot zurückrollen")
    rb.add_argument("snapshot_id", help="Snapshot-Nummer oder Name")

    sub.add_parser("cleanup", help="Alte Snapshots nach Zeitplan bereinigen")

    sb = sub.add_parser("sync-boot-entries", help="Letzte Btrfs-Snapshots als bootbare systemd-boot-Einträge pflegen")
    sb.add_argument("--entries-dir", type=Path, default=Path("/boot/loader/entries"))
    sb.add_argument("--max", type=int, default=3, help="Maximale Anzahl Snapshot-Boot-Einträge")
    sb.add_argument("--root-opts", default=None, help="Optionale Kernel-Root-Optionen")
    sb.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    if args.command == "sync-boot-entries":
        res = sync_boot_entries(entries_dir=args.entries_dir, max_entries=args.max, root_opts=args.root_opts, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Zeitreise] {len(res['written'])} Snapshot-Boot-Einträge synchronisiert -> {res['entries_dir']}")
        return 0
    if args.command == "status":
        return cmd_status(args.json)

    if args.command == "list":
        snaps = list_snapshots()
        if args.json:
            print(json.dumps(snaps, indent=2, ensure_ascii=False))
            return 0
        if not snaps:
            print("[Zeitreise] Noch keine Snapshots vorhanden. Mit 'kosmio-timemachine create --desc ...' anlegen.")
            return 0
        for s in snaps:
            print(f"  #{s['id']:<5} {s['date']:<22} [{s['type']}] {s['description']}")
        return 0

    if args.command in ("create", "rollback", "cleanup") and is_live_iso() and not args.dry_run:
        print("[Live-Modus] Btrfs-Zeitreise-Aktionen sind im Live-ISO-RAM-Modus deaktiviert. Bitte zuerst über 'kosmio-installer-gui' installieren.", file=sys.stderr)
        return 2

    if args.command == "create":
        ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        snapper_ok = False
        if shutil.which("snapper"):
            res = run_cmd(["snapper", "-c", "root", "create", "--description", args.desc], dry_run=args.dry_run)
            snapper_ok = args.dry_run or (res is not None and res.returncode == 0)
        if not snapper_ok:
            res2 = run_cmd(["btrfs", "subvolume", "snapshot", "-r", "/", f"/.snapshots/kosmio-{ts}"], dry_run=args.dry_run)
            if not args.dry_run and res2 is not None and res2.returncode != 0:
                print(f"[FEHLER] Snapshot fehlgeschlagen: {res2.stderr.strip() or res2.stdout.strip()}", file=sys.stderr)
                return res2.returncode
        print(f"[Zeitreise] Wiederherstellungspunkt erstellt: {args.desc}")
        return 0

    if args.command == "rollback":
        rb_res: subprocess.CompletedProcess[str] | None = None
        if shutil.which("snapper"):
            rb_res = run_cmd(["snapper", "--ambit", "classic", "rollback", args.snapshot_id], dry_run=args.dry_run)
            if not args.dry_run and rb_res is not None and rb_res.returncode != 0:
                rb_res = run_cmd(["kosmio-upgrade", "rollback"], dry_run=args.dry_run)
        else:
            rb_res = run_cmd(["kosmio-upgrade", "rollback"], dry_run=args.dry_run)
        if not args.dry_run and rb_res is not None and rb_res.returncode != 0:
            print(f"[FEHLER] Rollback fehlgeschlagen: {(rb_res.stderr or rb_res.stdout).strip()}", file=sys.stderr)
            return rb_res.returncode
        print(f"[Zeitreise] Rollback auf Snapshot #{args.snapshot_id} vorbereitet — Neustart aktiviert den früheren Stand.")
        return 0

    if args.command == "cleanup":
        r1 = run_cmd(["snapper", "-c", "root", "cleanup", "number"], dry_run=args.dry_run)
        r2 = run_cmd(["snapper", "-c", "root", "cleanup", "timeline"], dry_run=args.dry_run)
        if not args.dry_run:
            for r in (r1, r2):
                if r is not None and r.returncode != 0:
                    print(f"[FEHLER] Bereinigung fehlgeschlagen: {(r.stderr or r.stdout).strip()}", file=sys.stderr)
                    return r.returncode
        print("[Zeitreise] Bereinigung abgeschlossen.")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Hi-Res Musik-Bibliothek, Auto-Tagging & Smart-TV DLNA-Center (kosmio-music-media)

Vereint lokales Hi-Res-Audio & Heimnetz-Streaming:
  - Strawberry Hi-Res Musik-Player (FLAC, DSD, ALAC, PipeWire/ALSA Bit-Perfect)
  - MusicBrainz Picard (automatisches Cover- & Metadaten-Tagging ganzer Alben)
  - Globale MPRIS-Medientasten-Steuerung (`playerctl`)
  - 1-Klick DLNA / UPnP-AV Medienserver (`minidlna`) für Smart-TVs, Apple TV & Konsolen im WLAN
"""

from __future__ import annotations

import argparse
import json
import os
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


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def render_minidlna_conf(media_dir: Path, friendly_name: str = "Kosmio OS Medien") -> str:
    return (
        "# Kosmio OS DLNA / UPnP-AV Medienserver (automatisch verwaltet von kosmio-music-media)\n"
        f"friendly_name={friendly_name}\n"
        f"media_dir=A,{media_dir}\n"
        f"media_dir=V,{Path.home() / 'Videos'}\n"
        f"media_dir=P,{Path.home() / 'Bilder'}\n"
        "port=8200\n"
        "inotify=yes\n"
        "notify_interval=60\n"
        "album_art_names=Cover.jpg/cover.jpg/Folder.jpg/folder.jpg\n"
    )


def cmd_status(as_json: bool) -> int:
    players: list[str] = []
    if shutil.which("playerctl"):
        p = subprocess.run(["playerctl", "-l"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            players = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]
    payload: dict[str, Any] = {
        "tool": "Kosmio Hi-Res Musik-Bibliothek, Auto-Tagging & DLNA-Center",
        "strawberry_installed": bool(shutil.which("strawberry")),
        "picard_installed": bool(shutil.which("picard")),
        "playerctl_installed": bool(shutil.which("playerctl")),
        "minidlna_installed": bool(shutil.which("minidlnad")),
        "active_mpris_players": players,
        "dlna_ports": ["1900/udp", "8200/tcp"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Hi-Res Musik & Smart-TV DLNA-Center ===")
    print(f"Strawberry (Hi-Res Player) : {'OK' if payload['strawberry_installed'] else 'Im ISO enthalten'}")
    print(f"MusicBrainz Picard (Tagger): {'OK' if payload['picard_installed'] else 'Im ISO enthalten'}")
    print(f"playerctl (MPRIS-Steuerung): {'OK' if payload['playerctl_installed'] else 'Im ISO enthalten'} ({len(players)} aktiv)")
    print(f"MiniDLNA (Smart-TV Server) : {'OK' if payload['minidlna_installed'] else 'Im ISO enthalten'} (Ports 1900/udp, 8200/tcp)")
    return 0


def cmd_launch(binary: str, label: str, dry_run: bool) -> int:
    print(f"[MusicMedia] Starte {label} ({binary})...")
    if dry_run:
        return 0
    exe = shutil.which(binary)
    if not exe:
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached([exe])
    return 0


def cmd_media_control(action: str, dry_run: bool) -> int:
    cmd = ["playerctl", action]
    print(f"[MusicMedia/MPRIS] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("playerctl"):
        print("[FEHLER] playerctl ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_dlna_setup(media_dir: Path, friendly_name: str, conf_path: Path, dry_run: bool) -> int:
    conf_text = render_minidlna_conf(media_dir, friendly_name)
    fw_cmd = elevate_cmd(["sh", "-c", "firewall-cmd --permanent --add-port=1900/udp && firewall-cmd --permanent --add-port=8200/tcp && firewall-cmd --reload"])
    svc_cmd = elevate_cmd(["systemctl", "enable", "--now", "minidlna.service"])

    print(f"[MusicMedia/DLNA] Konfiguriere Smart-TV DLNA-Server '{friendly_name}' -> {conf_path}")
    if dry_run:
        print(f"  [DRY-RUN] Würde {conf_path} schreiben ({len(conf_text)} Bytes)")
        print(f"  [DRY-RUN] $ {' '.join(fw_cmd)}")
        print(f"  [DRY-RUN] $ {' '.join(svc_cmd)}")
        return 0

    try:
        conf_path.parent.mkdir(parents=True, exist_ok=True)
        conf_path.write_text(conf_text, encoding="utf-8", newline="\n")
    except PermissionError:
        subprocess.run(elevate_cmd(["tee", str(conf_path)]), input=conf_text, text=True, stdout=subprocess.DEVNULL, check=False)

    if shutil.which("firewall-cmd"):
        subprocess.run(fw_cmd, check=False)
    if shutil.which("systemctl") and shutil.which("minidlnad"):
        subprocess.run(svc_cmd, check=False)
    print(f"[MusicMedia/DLNA] DLNA-Server '{friendly_name}' bereit (im Smart-TV / WLAN unter Port 8200 sichtbar).")
    return 0


def cmd_dlna_stop(dry_run: bool) -> int:
    cmd = elevate_cmd(["systemctl", "disable", "--now", "minidlna.service"])
    print(f"[MusicMedia/DLNA] Stoppe DLNA-Server: {' '.join(cmd)}")
    if dry_run:
        return 0
    if shutil.which("systemctl"):
        return subprocess.run(cmd, check=False).returncode
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-music-media",
        description="Kosmio OS Hi-Res Musik-Bibliothek (Strawberry), Auto-Tagging (Picard) & Smart-TV DLNA (MiniDLNA)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Strawberry, Picard, playerctl & MiniDLNA anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("strawberry", help="Strawberry Hi-Res Musik-Player öffnen")
    sub.add_parser("picard", help="MusicBrainz Picard Auto-Tagger öffnen")

    p_mc = sub.add_parser("media-control", help="Aktiven Media-Player global über MPRIS steuern")
    p_mc.add_argument("--action", choices=["play-pause", "next", "previous", "stop", "status"], default="play-pause")

    p_dl = sub.add_parser("dlna-setup", help="Lokalen Smart-TV DLNA/UPnP-Medienserver einrichten & starten")
    p_dl.add_argument("--media-dir", type=Path, default=Path.home() / "Musik")
    p_dl.add_argument("--name", default="Kosmio OS Medien")
    p_dl.add_argument("--conf-path", type=Path, default=Path("/etc/minidlna.conf"))

    sub.add_parser("dlna-stop", help="DLNA-Medienserver stoppen & deaktivieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "strawberry":
        return cmd_launch("strawberry", "Strawberry Hi-Res Player", args.dry_run)
    if args.command == "picard":
        return cmd_launch("picard", "MusicBrainz Picard", args.dry_run)
    if args.command == "media-control":
        return cmd_media_control(args.action, args.dry_run)
    if args.command == "dlna-setup":
        return cmd_dlna_setup(args.media_dir.expanduser(), args.name, args.conf_path, args.dry_run)
    if args.command == "dlna-stop":
        return cmd_dlna_stop(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

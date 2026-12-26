#!/usr/bin/env python3
"""
Kosmio OS Eingabe-, Gaming-Peripherie- & Hi-Res Media Manager (kosmio-peripherals)

Vereint:
  - OpenRGB (RGB-Beleuchtung für Mainboards, RAM, Tastaturen, Mäuse & Lüfter)
  - Piper & libratbag (Gaming-Maus DPI, Makros, Polling-Rate & Profile)
  - Solaar (Logitech Unifying & Bolt Empfänger, Akkustand & Tastenbelegung)
  - Hi-Res Media-Suite (mpv mit Vulkan/AV1/VAAPI/NVDEC, VLC & yt-dlp)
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


def cmd_status(as_json: bool) -> int:
    mpv_conf = Path.home() / ".config" / "mpv" / "mpv.conf"
    payload: dict[str, Any] = {
        "tool": "Kosmio Peripherie-Pro & Hi-Res Media Suite",
        "openrgb_installed": bool(shutil.which("openrgb")),
        "piper_installed": bool(shutil.which("piper")),
        "solaar_installed": bool(shutil.which("solaar")),
        "mpv_installed": bool(shutil.which("mpv")),
        "mpv_hwdec_configured": mpv_conf.exists(),
        "vlc_installed": bool(shutil.which("vlc")),
        "yt_dlp_installed": bool(shutil.which("yt-dlp")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Peripherie-Pro & Hi-Res Media Status ===")
    print(f"OpenRGB (RGB-Steuerung)      : {'OK' if payload['openrgb_installed'] else 'Im ISO enthalten'}")
    print(f"Piper / libratbag (Mäuse)    : {'OK' if payload['piper_installed'] else 'Im ISO enthalten'}")
    print(f"Solaar (Logitech Bolt/Unify) : {'OK' if payload['solaar_installed'] else 'Im ISO enthalten'}")
    print(f"Hi-Res Media (mpv/VLC/yt-dlp): mpv={payload['mpv_installed']}, vlc={payload['vlc_installed']}, yt-dlp={payload['yt_dlp_installed']}")
    return 0


def cmd_launch_tool(name: str, dry_run: bool) -> int:
    if name == "piper" and (shutil.which("systemctl") or dry_run):
        svc_cmd = elevate_cmd(["systemctl", "enable", "--now", "ratbagd.service"])
        print(f"[Peripherie] Aktiviere libratbag-Daemon: {' '.join(svc_cmd)}")
        if not dry_run:
            subprocess.run(svc_cmd, check=False)
    print(f"[Peripherie] Starte {name}...")
    if dry_run:
        return 0
    if not shutil.which(name):
        print(f"[FEHLER] {name} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_configure_mpv(dry_run: bool) -> int:
    conf = Path.home() / ".config" / "mpv" / "mpv.conf"
    txt = (
        "# Kosmio OS Hi-Res Media (Vulkan + Hardware AV1/HEVC/VAAPI/NVDEC)\n"
        "profile=high-quality\n"
        "vo=gpu-next\n"
        "gpu-api=vulkan\n"
        "hwdec=auto-safe\n"
        "ao=pipewire\n"
        "save-position-on-quit=yes\n"
        "ytdl-format=bestvideo[height<=?2160]+bestaudio/best\n"
    )
    print(f"[Media/mpv] Konfiguriere Hardware-AV1/VAAPI/NVDEC Profil -> {conf}")
    if dry_run:
        return 0
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(txt, encoding="utf-8")
    return 0


def cmd_play(target: str, player: str, dry_run: bool) -> int:
    cmd = [player, target]
    print(f"[Media] Spiele '{target}' via {player}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(player):
        print(f"[FEHLER] {player} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-peripherals",
        description="Kosmio OS Eingabe-/Gaming-Peripherie (OpenRGB, Piper, Solaar) & Hi-Res Media (mpv, VLC, yt-dlp)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status aller Peripherie- & Media-Tools anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("openrgb", help="OpenRGB Beleuchtungssteuerung öffnen")
    sub.add_parser("piper", help="Piper Gaming-Maus-Konfiguration (+ ratbagd) öffnen")
    sub.add_parser("solaar", help="Solaar Logitech Bolt/Unifying Manager öffnen")
    sub.add_parser("configure-mpv", help="mpv Hardware-AV1/Vulkan/PipeWire Profil einrichten")

    p_pl = sub.add_parser("play", help="Medien-Datei oder Stream (yt-dlp) mit mpv oder VLC abspielen")
    p_pl.add_argument("--target", required=True, help="Datei oder URL")
    p_pl.add_argument("--player", choices=["mpv", "vlc"], default="mpv")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command in ("openrgb", "piper", "solaar"):
        return cmd_launch_tool(args.command, args.dry_run)
    if args.command == "configure-mpv":
        return cmd_configure_mpv(args.dry_run)
    if args.command == "play":
        return cmd_play(args.target, args.player, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS CD-, DVD- & Blu-ray-Werkstatt (kosmio-optical)

Vereint komplette Unterstützung für interne & USB-CD-/DVD-/Blu-ray-Laufwerke:
  - Direkte Wiedergabe von Kauf-DVDs & Blu-rays via VLC/mpv (libdvdcss, libbluray, libaacs)
  - Verlustfreies Audio-CD-Ripping als FLAC (cdparanoia + flac --best)
  - Grafisches Brennen (xfburn) & CLI-ISO-Brennen auf CD/DVD/BD (cdrtools / growisofs)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def detect_optical_drives() -> list[str]:
    dev_dir = Path("/dev")
    if not dev_dir.exists():
        return []
    return [str(p) for p in sorted(dev_dir.glob("sr*"))]


def cmd_status(as_json: bool) -> int:
    drives = detect_optical_drives()
    payload: dict[str, Any] = {
        "tool": "Kosmio CD-, DVD- & Blu-ray-Werkstatt",
        "drives": drives,
        "xfburn_installed": bool(shutil.which("xfburn")),
        "cdrecord_installed": bool(shutil.which("cdrecord")),
        "growisofs_installed": bool(shutil.which("growisofs")),
        "cdparanoia_installed": bool(shutil.which("cdparanoia")),
        "flac_installed": bool(shutil.which("flac")),
        "vlc_installed": bool(shutil.which("vlc")),
        "mpv_installed": bool(shutil.which("mpv")),
        "libdvdcss_present": Path("/usr/lib/libdvdcss.so").exists(),
        "libbluray_present": Path("/usr/lib/libbluray.so").exists(),
        "libaacs_present": Path("/usr/lib/libaacs.so").exists(),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS CD-, DVD- & Blu-ray-Werkstatt ===")
    print(f"Optische Laufwerke (/dev/sr*) : {', '.join(drives) if drives else 'Kein Laufwerk angeschlossen'}")
    print(f"DVD/Blu-ray Playback          : libdvdcss={payload['libdvdcss_present']}, libbluray={payload['libbluray_present']}, libaacs={payload['libaacs_present']}")
    print(f"Audio-CD FLAC Ripper          : cdparanoia={payload['cdparanoia_installed']}, flac={payload['flac_installed']}")
    print(f"Disc-Brenner (GUI & CLI)      : xfburn={payload['xfburn_installed']}, cdrecord={payload['cdrecord_installed']}, growisofs={payload['growisofs_installed']}")
    return 0


def cmd_play(media_type: str, device: str, player: str, dry_run: bool) -> int:
    if player == "vlc":
        uri = f"dvd://{device}" if media_type == "dvd" else f"bluray://{device}"
        cmd = ["vlc", uri]
    else:
        uri = f"dvd://" if media_type == "dvd" else f"bd://"
        flag = f"--dvd-device={device}" if media_type == "dvd" else f"--bluray-device={device}"
        cmd = ["mpv", flag, uri]
    print(f"[Optical] Starte {media_type.upper()}-Wiedergabe ({device}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(player):
        print(f"[FEHLER] {player} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_rip_audio_cd(device: str, dest: Path, fmt: str, dry_run: bool) -> int:
    rip_cmd = ["cdparanoia", "-d", device, "-B"]
    print(f"[Optical/Rip] Rippe Audio-CD ({device}) verlustfrei -> {dest} (Format: {fmt.upper()})")
    print(f"  $ {' '.join(rip_cmd)}")
    if fmt == "flac":
        print("  $ flac --best --delete-input-file track*.cdda.wav")
    if dry_run:
        return 0
    if not shutil.which("cdparanoia"):
        print("[FEHLER] cdparanoia ist nicht installiert.", file=sys.stderr)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    rc = subprocess.run(rip_cmd, cwd=str(dest), check=False).returncode
    if rc == 0 and fmt == "flac":
        if not shutil.which("flac"):
            print("[Warnung] flac nicht installiert — WAV-Dateien wurden behalten.", file=sys.stderr)
            return 0
        wavs = sorted(dest.glob("*.wav"))
        if wavs:
            rc = subprocess.run(["flac", "--best", "--delete-input-file", *[str(w) for w in wavs]], check=False).returncode
    return rc


def cmd_burn_iso(iso_path: Path, device: str, dry_run: bool) -> int:
    if not iso_path.is_file():
        print(f"[FEHLER] ISO-Datei nicht gefunden: {iso_path}", file=sys.stderr)
        return 2
    size_mib = iso_path.stat().st_size / (1024 * 1024)
    if size_mib <= 700 and shutil.which("cdrecord"):
        cmd = ["cdrecord", "-v", f"dev={device}", "-data", str(iso_path)]
    else:
        cmd = ["growisofs", "-dvd-compat", "-Z", f"{device}={iso_path}"]
    print(f"[Optical/Burn] Brenne ISO ({size_mib:.1f} MiB) auf {device}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(cmd[0]):
        print(f"[FEHLER] {cmd[0]} ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_burner(dry_run: bool) -> int:
    print("[Optical] Starte Xfburn CD/DVD/Blu-ray Brenner...")
    if dry_run:
        return 0
    if not shutil.which("xfburn"):
        print("[FEHLER] xfburn ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(["xfburn"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_eject(device: str, dry_run: bool) -> int:
    cmd = ["eject", device]
    print(f"[Optical] Werfe Medium aus ({device}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("eject"):
        print("[FEHLER] eject ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-optical",
        description="Kosmio OS CD-, DVD- & Blu-ray-Werkstatt (Wiedergabe, Audio-CD FLAC-Ripper & Disc-Brenner)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status optischer Laufwerke & Werkzeuge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_pl = sub.add_parser("play", help="DVD oder Blu-ray direkt in VLC/mpv wiedergeben")
    p_pl.add_argument("--type", choices=["dvd", "bluray"], default="dvd", help="Medientyp (dvd oder bluray)")
    p_pl.add_argument("--device", default="/dev/sr0", help="Optisches Laufwerk (Standard: /dev/sr0)")
    p_pl.add_argument("--player", choices=["vlc", "mpv"], default="vlc", help="Medienplayer")

    p_rp = sub.add_parser("rip-audio-cd", help="Audio-CD verlustfrei als FLAC oder WAV rippen")
    p_rp.add_argument("--device", default="/dev/sr0", help="Optisches Laufwerk")
    p_rp.add_argument("--dest", type=Path, default=Path.home() / "Musik" / "Audio-CD", help="Zielverzeichnis")
    p_rp.add_argument("--format", choices=["flac", "wav"], default="flac", help="Zielformat (Standard: flac)")

    p_bn = sub.add_parser("burn-iso", help="ISO-Abbild auf CD/DVD/Blu-ray brennen")
    p_bn.add_argument("--iso", type=Path, required=True, help="Pfad zur ISO-Datei")
    p_bn.add_argument("--device", default="/dev/sr0", help="Brenner-Laufwerk")

    sub.add_parser("burner", help="Grafischen CD/DVD/Blu-ray Brenner (Xfburn) starten")

    p_ej = sub.add_parser("eject", help="Optisches Laufwerk auswerfen")
    p_ej.add_argument("--device", default="/dev/sr0", help="Laufwerk")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "play":
        return cmd_play(args.type, args.device, args.player, args.dry_run)
    if args.command == "rip-audio-cd":
        return cmd_rip_audio_cd(args.device, args.dest, args.format, args.dry_run)
    if args.command == "burn-iso":
        return cmd_burn_iso(args.iso, args.device, args.dry_run)
    if args.command == "burner":
        return cmd_burner(args.dry_run)
    if args.command == "eject":
        return cmd_eject(args.device, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

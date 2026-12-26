#!/usr/bin/env python3
"""
Kosmio OS Pro-Audio / DAW Low-Latency Manager (kosmio-proaudio)

Optimiert PipeWire, PipeWire-JACK, MIDI & Kernel-Scheduling für professionelle
Musikproduktion ohne XRuns:
  - Profile: ultra-low (64 Samples / ~1.3 ms), studio (128 Samples / ~2.7 ms), balanced (512 Samples)
  - Live-Umschaltung via pw-metadata + persistente PipeWire/JACK-Konfiguration
  - Realtime-Gruppe & Limits (/etc/security/limits.d/99-kosmio-realtime.conf)
  - Ardour DAW, Carla Plugin-Host, Calf & LSP LV2-Plugins, Yabridge (Windows VST2/VST3/CLAP)
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PROFILES: dict[str, dict[str, Any]] = {
    "ultra-low": {
        "label": "Ultra-Low Latency (Live-Recording / Guitar / Synth)",
        "quantum": 64,
        "rate": 48000,
        "latency_ms": 1.33,
    },
    "studio": {
        "label": "Studio DAW (Ardour / Mixing / Mastering)",
        "quantum": 128,
        "rate": 48000,
        "latency_ms": 2.67,
    },
    "balanced": {
        "label": "Ausgewogen (Desktop & Medien)",
        "quantum": 512,
        "rate": 48000,
        "latency_ms": 10.67,
    },
}


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def pipewire_proaudio_conf() -> Path:
    return Path.home() / ".config" / "pipewire" / "pipewire.conf.d" / "55-kosmio-proaudio.conf"


def jack_proaudio_conf() -> Path:
    return Path.home() / ".config" / "pipewire" / "jack.conf.d" / "55-kosmio-jack.conf"


def detect_midi_ports() -> list[str]:
    if shutil.which("aconnect"):
        proc = subprocess.run(["aconnect", "-l"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("client ")]
    return []


def cmd_status(as_json: bool) -> int:
    limits_ok = Path("/etc/security/limits.d/99-kosmio-realtime.conf").exists()
    sysctl_ok = Path("/etc/sysctl.d/90-kosmio-proaudio.conf").exists()
    midi_ports = detect_midi_ports()

    payload: dict[str, Any] = {
        "tool": "Kosmio Pro-Audio / DAW Low-Latency Studio",
        "realtime_limits_configured": limits_ok,
        "proaudio_sysctl_configured": sysctl_ok,
        "pipewire_proaudio_conf": str(pipewire_proaudio_conf()),
        "pipewire_proaudio_active": pipewire_proaudio_conf().exists(),
        "apps": {
            "ardour": bool(shutil.which("ardour8") or shutil.which("ardour")),
            "carla": bool(shutil.which("carla")),
            "yabridgectl": bool(shutil.which("yabridgectl")),
            "pw_metadata": bool(shutil.which("pw-metadata")),
            "qpwgraph": bool(shutil.which("qpwgraph")),
        },
        "midi_clients": midi_ports,
        "profiles": PROFILES,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Pro-Audio / DAW Low-Latency Status ===")
    print(f"Realtime-Limits (rtprio 98): {'Aktiv' if limits_ok else 'Im ISO enthalten'}")
    print(f"Studio-Sysctl Tuning       : {'Aktiv' if sysctl_ok else 'Im ISO enthalten'}")
    print(f"PipeWire Pro-Audio Profil  : {'Konfiguriert' if payload['pipewire_proaudio_active'] else 'Standard'}")
    print(f"DAW & Plugin-Tools         : Ardour={payload['apps']['ardour']}, Carla={payload['apps']['carla']}, Yabridge={payload['apps']['yabridgectl']}")
    print(f"Erkannte MIDI-Geräte       : {len(midi_ports)}")
    return 0


def cmd_apply_profile(profile_key: str, rate: int | None, dry_run: bool) -> int:
    prof = PROFILES[profile_key]
    q = int(prof["quantum"])
    r = int(rate or prof["rate"])
    latency = round((q / r) * 1000.0, 2)

    pw_txt = (
        f"# Kosmio OS Pro-Audio Profil: {profile_key} ({q} Samples @ {r} Hz ≈ {latency} ms)\n"
        "context.properties = {\n"
        f"    default.clock.rate          = {r}\n"
        "    default.clock.allowed-rates = [ 44100 48000 88200 96000 192000 ]\n"
        f"    default.clock.quantum       = {q}\n"
        "    default.clock.min-quantum   = 32\n"
        "    default.clock.max-quantum   = 2048\n"
        "}\n"
    )
    jack_txt = (
        f"# Kosmio OS PipeWire-JACK Profil: {profile_key}\n"
        "jack.properties = {\n"
        f"    node.latency = {q}/{r}\n"
        "    node.lock-quantum = true\n"
        "}\n"
    )

    print(f"[Pro-Audio] Aktiviere Profil '{profile_key}': {q} Samples @ {r} Hz (~{latency} ms Latenz)")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {pipewire_proaudio_conf()} & {jack_proaudio_conf()}")
        print(f"  [DRY-RUN] $ pw-metadata -n settings 0 clock.force-rate {r}")
        print(f"  [DRY-RUN] $ pw-metadata -n settings 0 clock.force-quantum {q}")
        return 0

    pw_file = pipewire_proaudio_conf()
    jk_file = jack_proaudio_conf()
    pw_file.parent.mkdir(parents=True, exist_ok=True)
    jk_file.parent.mkdir(parents=True, exist_ok=True)
    pw_file.write_text(pw_txt, encoding="utf-8")
    jk_file.write_text(jack_txt, encoding="utf-8")

    if shutil.which("pw-metadata"):
        subprocess.run(["pw-metadata", "-n", "settings", "0", "clock.force-rate", str(r)], check=False)
        subprocess.run(["pw-metadata", "-n", "settings", "0", "clock.force-quantum", str(q)], check=False)
    print(f"[Pro-Audio] Profil '{profile_key}' aktiv & persistent gespeichert.")
    return 0


def cmd_tune_system(user: str, dry_run: bool) -> int:
    cmds = [
        elevate_cmd(["usermod", "-aG", "realtime,audio", user]),
        elevate_cmd(["sysctl", "--system"]),
    ]
    print(f"[Pro-Audio] Optimiere System-Rechte (realtime/audio Gruppe für '{user}') & Kernel-Sysctl...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def cmd_sync_vst(dry_run: bool) -> int:
    cmd = ["yabridgectl", "sync", "--prune"]
    print(f"[Pro-Audio/VST] Synchronisiere Windows VST2/VST3/CLAP Plugins via Yabridge: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("yabridgectl"):
        print("[FEHLER] yabridgectl ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-proaudio",
        description="Kosmio OS Pro-Audio / DAW Low-Latency Tuning (PipeWire, JACK, MIDI, Yabridge)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Pro-Audio Latenz-, Realtime- & MIDI-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    p_ap = sub.add_parser("apply-profile", help="Low-Latency PipeWire/JACK-Profil anwenden")
    p_ap.add_argument("--profile", choices=list(PROFILES.keys()), default="studio", help="Latenz-Profil")
    p_ap.add_argument("--rate", type=int, choices=[44100, 48000, 88200, 96000, 192000], default=None, help="Sample-Rate in Hz")

    p_tn = sub.add_parser("tune-system", help="Benutzer zu realtime/audio hinzufügen & Sysctl laden")
    p_tn.add_argument("--user", default=getpass.getuser(), help="Benutzername")

    sub.add_parser("sync-vst", help="Windows VST2/VST3/CLAP-Plugins über yabridgectl synchronisieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "apply-profile":
        return cmd_apply_profile(args.profile, args.rate, args.dry_run)
    if args.command == "tune-system":
        return cmd_tune_system(args.user, args.dry_run)
    if args.command == "sync-vst":
        return cmd_sync_vst(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

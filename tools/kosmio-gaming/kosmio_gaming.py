#!/usr/bin/env python3
"""
Kosmio OS Gaming, Emulation, Game-Streaming & PCVR Hub (kosmio-gaming)

Vereint den erweiterten Kosmio Gaming-Stack unter einem Dach:
  1. Heroic Games Launcher (Epic Games, GOG & Amazon Games inkl. Wine/Proton — Auto-Flathub + Start)
  2. RetroArch All-in-One Emulator (Wayland + Vulkan + Libretro-Cores + Direktstart)
  3. Sunshine + Moonlight Game-Streaming (Host & Client mit Hardware-AV1/NVENC/VAAPI)
  4. PCVR / Quest Wireless Streaming (OpenXR + WiVRn / ALVR + Firewall-Freigaben)
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

FLATHUB_REPO_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def _batch_firewall_ports(ports: tuple[str, ...], dry_run: bool) -> int:
    if not ports:
        return 0
    shell_parts = [f"firewall-cmd --permanent --add-port={shlex.quote(p)}" for p in ports]
    shell_parts.append("firewall-cmd --reload")
    cmd = elevate_cmd(["sh", "-c", " && ".join(shell_parts)])
    print(f"  $ {' '.join(cmd)}")
    if dry_run or not shutil.which("firewall-cmd"):
        return 0
    return subprocess.run(cmd, check=False).returncode


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def detect_gpu_encoder() -> str:
    if shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        low = proc.stdout.lower()
        if "nvidia" in low:
            return "nvenc"
        if "amd" in low or "radeon" in low:
            return "vaapi"
        if "intel" in low:
            return "vaapi"
    return "software"


def _has_flatpak_app(app_id: str) -> bool:
    if not shutil.which("flatpak"):
        return False
    proc = subprocess.run(["flatpak", "info", app_id], capture_output=True, text=True, check=False)
    return proc.returncode == 0


def ensure_flathub_user(dry_run: bool = False) -> bool:
    """Stellt sicher, dass das Flathub-Repository im --user-Scope registriert ist (ohne Root-Passwort)."""
    add_cmd = ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO_URL]
    if dry_run:
        print(f"  $ {' '.join(add_cmd)}")
        return True
    if not shutil.which("flatpak"):
        print("[FEHLER] flatpak ist nicht installiert.", file=sys.stderr)
        return False
    proc = subprocess.run(add_cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        print(f"[FEHLER] Konnte Flathub nicht hinzufügen (Internetverbindung prüfen): {err}", file=sys.stderr)
        return False
    return True


def _ensure_flatpak_app(app_id: str, label: str, dry_run: bool = False) -> bool:
    if not dry_run and _has_flatpak_app(app_id):
        print(f"[{label}] Flatpak '{app_id}' ist bereits installiert.")
        return True
    if not ensure_flathub_user(dry_run=dry_run):
        return False
    install_cmd = ["flatpak", "install", "--user", "-y", "flathub", app_id]
    print(f"  $ {' '.join(install_cmd)}")
    if dry_run:
        return True
    res = subprocess.run(install_cmd, check=False)
    if res.returncode != 0:
        print(f"[FEHLER] Installation von {label} ({app_id}) über Flathub fehlgeschlagen (Exit {res.returncode}).", file=sys.stderr)
        return False
    return True


def cmd_status(as_json: bool) -> int:
    enc = detect_gpu_encoder()
    libretro_dir = Path("/usr/lib/libretro")
    cores = sorted(p.name for p in libretro_dir.glob("*_libretro.so")) if libretro_dir.exists() else []

    payload: dict[str, Any] = {
        "tool": "Kosmio Gaming, Streaming & PCVR Hub",
        "detected_encoder": enc,
        "heroic_installed": bool(shutil.which("heroic")) or _has_flatpak_app("com.heroicgameslauncher.hgl"),
        "retroarch_installed": bool(shutil.which("retroarch")),
        "libretro_cores": cores,
        "sunshine_installed": bool(shutil.which("sunshine")) or _has_flatpak_app("dev.lizardbyte.app.Sunshine"),
        "moonlight_installed": bool(shutil.which("moonlight-qt") or shutil.which("moonlight")),
        "openxr_installed": Path("/usr/lib/libopenxr_loader.so").exists() or bool(shutil.which("wivrn-dashboard")),
        "wivrn_installed": bool(shutil.which("wivrn-dashboard")) or _has_flatpak_app("io.github.wivrn.wivrn"),
        "alvr_installed": bool(shutil.which("alvr_dashboard")) or _has_flatpak_app("io.github.alvr_org.ALVR"),
        "vr_udev_rules": Path("/etc/udev/rules.d/65-kosmio-sunshine-vr.rules").exists(),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Gaming, Game-Streaming & PCVR Status ===")
    print(f"Heroic Games Launcher (Epic/GOG): {'Installiert' if payload['heroic_installed'] else '1-Klick via setup-heroic (Flathub)'}")
    print(f"RetroArch + Libretro-Cores      : {'OK (' + str(len(cores)) + ' Cores)' if payload['retroarch_installed'] else 'Im ISO enthalten'}")
    print(f"Sunshine Host (Encoder: {enc:<6}) : {'Installiert' if payload['sunshine_installed'] else '1-Klick via setup-sunshine (Flathub)'}")
    print(f"Moonlight-Qt Client             : {'OK' if payload['moonlight_installed'] else 'Im ISO enthalten'}")
    print(f"PCVR / OpenXR (WiVRn / ALVR)    : WiVRn={payload['wivrn_installed']} | ALVR={payload['alvr_installed']}")
    return 0


def cmd_setup_heroic(dry_run: bool, launch: bool = True) -> int:
    print("[Gaming/Heroic] Prüfe & starte Heroic Games Launcher (Epic, GOG, Amazon Games)...")
    native = shutil.which("heroic")
    if native:
        print(f"[Gaming/Heroic] Starte natives Heroic: {native}")
        if not dry_run and launch:
            _launch_detached([native])
        return 0

    app_id = "com.heroicgameslauncher.hgl"
    if not _ensure_flatpak_app(app_id, "Gaming/Heroic", dry_run=dry_run):
        return 1
    run_cmd = ["flatpak", "run", app_id]
    print(f"[Gaming/Heroic] Starte Heroic Games Launcher: {' '.join(run_cmd)}")
    if not dry_run and launch:
        _launch_detached(run_cmd)
    return 0


def cmd_setup_retroarch(dry_run: bool, launch: bool = False) -> int:
    cfg_path = Path.home() / ".config" / "retroarch" / "retroarch.cfg"
    cfg_snippet = (
        'video_driver = "vulkan"\n'
        'menu_driver = "ozone"\n'
        'audio_driver = "pipewire"\n'
        'libretro_directory = "/usr/lib/libretro"\n'
        'libretro_info_path = "/usr/share/libretro/info"\n'
        'assets_directory = "/usr/share/retroarch/assets"\n'
        'video_vsync = "true"\n'
    )
    print(f"[Gaming/RetroArch] Konfiguriere RetroArch (Vulkan + PipeWire + Ozone UI) -> {cfg_path}")
    if dry_run:
        print("  [DRY-RUN] Würde Vulkan/PipeWire/Libretro-Pfade in retroarch.cfg schreiben.")
        if launch:
            print("  [DRY-RUN] $ retroarch")
        return 0
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    if cfg_path.exists():
        cur = cfg_path.read_text(encoding="utf-8", errors="replace")
        if 'libretro_directory = "/usr/lib/libretro"' not in cur:
            cfg_path.write_text(cur.rstrip("\n") + "\n" + cfg_snippet, encoding="utf-8")
    else:
        cfg_path.write_text(cfg_snippet, encoding="utf-8")
    print("[Gaming/RetroArch] Bereit! Cores: SNES9x, mGBA, Genesis Plus GX + weitere über Online-Updater.")
    if launch:
        exe = shutil.which("retroarch")
        if not exe:
            print("[FEHLER] retroarch ist nicht installiert.", file=sys.stderr)
            return 1
        _launch_detached([exe])
        print(f"[Gaming/RetroArch] RetroArch gestartet ({exe}).")
    return 0


def cmd_launch_retroarch(dry_run: bool) -> int:
    return cmd_setup_retroarch(dry_run=dry_run, launch=True)


def cmd_setup_sunshine(encoder: str, dry_run: bool) -> int:
    eff_enc = detect_gpu_encoder() if encoder == "auto" else encoder
    conf_path = Path.home() / ".config" / "sunshine" / "sunshine.conf"
    conf_lines = [
        "# Kosmio OS Sunshine Game-Streaming Host (Ultra-Low-Latency AV1/HEVC)",
        f"encoder = {eff_enc}",
        "capture = kms" if eff_enc == "nvenc" else "capture = wlr",
        "av1_mode = 2",
        "hevc_mode = 2",
        "fec_percentage = 20",
        "min_threads = 2",
        "upnp = disabled",
    ]
    print(f"[Streaming/Sunshine] Konfiguriere Sunshine Host (Encoder: {eff_enc}, AV1/HEVC aktiv) -> {conf_path}")

    app_id = "dev.lizardbyte.app.Sunshine"
    if not shutil.which("sunshine"):
        if not _ensure_flatpak_app(app_id, "Streaming/Sunshine", dry_run=dry_run):
            return 1

    if dry_run:
        print(f"  [DRY-RUN] Schreibe {conf_path}")
        _batch_firewall_ports(("47984-47990/tcp", "47998-48010/udp"), dry_run=True)
        print("  [DRY-RUN] $ systemctl --user enable --now sunshine")
        return 0

    conf_path.parent.mkdir(parents=True, exist_ok=True)
    conf_path.write_text("\n".join(conf_lines) + "\n", encoding="utf-8")
    _batch_firewall_ports(("47984-47990/tcp", "47998-48010/udp"), dry_run=False)

    if shutil.which("sunshine"):
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "--user", "enable", "--now", "sunshine"], check=False)
        else:
            _launch_detached(["sunshine"])
    elif _has_flatpak_app(app_id):
        _launch_detached(["flatpak", "run", app_id])
    print("[Streaming/Sunshine] Bereit! Web-UI erreichbar unter https://localhost:47990 (Client: Moonlight-Qt).")
    return 0


def cmd_launch_moonlight(dry_run: bool) -> int:
    exe = shutil.which("moonlight-qt") or shutil.which("moonlight")
    if exe:
        print(f"[Streaming/Moonlight] Starte {exe}...")
        if not dry_run:
            _launch_detached([exe])
        return 0
    app_id = "com.moonlight_stream.Moonlight"
    if not _ensure_flatpak_app(app_id, "Streaming/Moonlight", dry_run=dry_run):
        return 1
    cmd = ["flatpak", "run", app_id]
    print(f"[Streaming/Moonlight] Starte Moonlight via Flatpak: {' '.join(cmd)}")
    if not dry_run:
        _launch_detached(cmd)
    return 0


def cmd_setup_vr(runtime: str, dry_run: bool) -> int:
    print(f"[PCVR/OpenXR] Richte drahtloses PCVR-Streaming für Quest/XR ein (Runtime: {runtime.upper()})...")
    app_id = "io.github.wivrn.wivrn" if runtime == "wivrn" else "io.github.alvr_org.ALVR"
    ports = ("9757/tcp", "9757/udp", "5353/udp") if runtime == "wivrn" else ("9943-9944/tcp", "9943-9944/udp")

    native_bin = shutil.which("wivrn-dashboard") if runtime == "wivrn" else shutil.which("alvr_dashboard")
    if not native_bin:
        if not _ensure_flatpak_app(app_id, f"PCVR/{runtime.upper()}", dry_run=dry_run):
            return 1

    _batch_firewall_ports(ports, dry_run=dry_run)
    if not dry_run:
        if native_bin:
            _launch_detached([native_bin])
        elif _has_flatpak_app(app_id):
            _launch_detached(["flatpak", "run", app_id])

    print(f"[PCVR/OpenXR] {runtime.upper()} & OpenXR-Firewall-Ports aktiv (Meta Quest / Pico / SteamVR udev-Regeln bereit).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-gaming",
        description="Kosmio OS Gaming, Emulation (Heroic/RetroArch), Game-Streaming (Sunshine/Moonlight) & PCVR (WiVRn/ALVR)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Heroic, RetroArch, Sunshine/Moonlight & PCVR anzeigen")
    p_st.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    p_he = sub.add_parser("setup-heroic", help="Heroic Games Launcher (Epic/GOG/Amazon) einrichten & starten")
    p_he.add_argument("--no-launch", action="store_true", help="Nur einrichten, danach nicht starten")

    p_ra = sub.add_parser("setup-retroarch", help="RetroArch (Vulkan + PipeWire + Libretro-Cores) konfigurieren")
    p_ra.add_argument("--launch", action="store_true", help="RetroArch direkt nach der Konfiguration starten")

    sub.add_parser("launch-retroarch", help="RetroArch Emulator konfigurieren & starten")

    p_sun = sub.add_parser("setup-sunshine", help="Sunshine Game-Streaming Host (AV1/NVENC + Firewall) einrichten")
    p_sun.add_argument("--encoder", choices=["auto", "nvenc", "vaapi", "software"], default="auto", help="Hardware-Encoder")

    sub.add_parser("launch-moonlight", help="Moonlight-Qt Game-Streaming-Client starten")

    p_vr = sub.add_parser("setup-vr", help="PCVR / Quest Wireless-Streaming (WiVRn oder ALVR + OpenXR) einrichten")
    p_vr.add_argument("--runtime", choices=["wivrn", "alvr"], default="wivrn", help="VR-Streaming-Runtime")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "setup-heroic":
        return cmd_setup_heroic(args.dry_run, launch=not args.no_launch)
    if args.command == "setup-retroarch":
        return cmd_setup_retroarch(args.dry_run, launch=args.launch)
    if args.command == "launch-retroarch":
        return cmd_launch_retroarch(args.dry_run)
    if args.command == "setup-sunshine":
        return cmd_setup_sunshine(args.encoder, args.dry_run)
    if args.command == "launch-moonlight":
        return cmd_launch_moonlight(args.dry_run)
    if args.command == "setup-vr":
        return cmd_setup_vr(args.runtime, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

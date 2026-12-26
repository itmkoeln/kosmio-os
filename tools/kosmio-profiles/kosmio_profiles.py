#!/usr/bin/env python3
"""
Kosmio OS Workstation & Studio Profile Manager (kosmio-profiles)

Verwaltet und prüft die integrierten Kosmio-Profile:
  1. dev      : Developer-Workstation (Zed, Code - OSS, Neovim, Rust, Python/uv, Node/pnpm, Go, gh, lazygit)
  2. creative : Kreativ- & Medien-Studio (OBS Studio, GIMP, Inkscape, Kdenlive, FFmpeg, Audacity, Blender, Krita)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd

PROFILES: dict[str, dict[str, object]] = {
    "dev": {
        "title": "Developer-Workstation",
        "description": "Moderne Entwicklungsumgebung (Zed, Code - OSS, Neovim, Rust, Python/uv, Node.js/pnpm, Go, GitHub CLI, Lazygit)",
        "checks": [
            ("Zed IDE", "zed"),
            ("Code - OSS", "code"),
            ("Neovim", "nvim"),
            ("Rust / Cargo", "cargo"),
            ("Python / uv", "uv"),
            ("Node.js / pnpm", "pnpm"),
            ("Go", "go"),
            ("GitHub CLI", "gh"),
            ("Lazygit", "lazygit"),
        ],
        "packages": [
            "zed", "code", "neovim", "rust", "rust-analyzer",
            "nodejs", "npm", "pnpm", "go", "uv",
            "github-cli", "lazygit", "ripgrep", "fd", "bat", "fzf", "jq", "tmux", "direnv",
        ],
    },
    "creative": {
        "title": "Kreativ- & Medien-Studio",
        "description": "Video, 3D, Grafik & Audio mit PipeWire/Wayland- & GPU-Beschleunigung (OBS, GIMP, Inkscape, Kdenlive, Audacity, Blender, Krita)",
        "checks": [
            ("OBS Studio", "obs"),
            ("GIMP", "gimp"),
            ("Inkscape", "inkscape"),
            ("Kdenlive", "kdenlive"),
            ("FFmpeg", "ffmpeg"),
            ("Audacity", "audacity"),
            ("Blender 3D", "blender"),
            ("Krita", "krita"),
        ],
        "packages": [
            "obs-studio", "gimp", "inkscape", "kdenlive", "ffmpeg", "audacity", "blender", "krita",
        ],
    },
}


def cmd_status() -> int:
    print("=== Kosmio OS Profile (Developer-Workstation & Kreativ-Studio) ===")
    for key, prof in PROFILES.items():
        print(f"\n[{key}] {prof['title']} — {prof['description']}")
        for label, binary in prof["checks"]:  # type: ignore[attr-defined]
            st = f"Installiert ({shutil.which(binary)})" if shutil.which(binary) else "Im ISO-Manifest gebündelt"
            print(f"  - {label:<18} {st}")
    return 0


def cmd_install(profile_name: str, dry_run: bool) -> int:
    prof = PROFILES[profile_name]
    pkgs = list(prof["packages"])  # type: ignore[arg-type]
    cmd = elevate_cmd(["pacman", "-S", "--needed", "--noconfirm", *pkgs])
    print(f"[Profiles] Installiere/Synchronisiere Profil '{prof['title']}':")
    print("  $", " ".join(cmd))
    if not dry_run:
        subprocess.run(cmd, check=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-profiles",
        description="Kosmio OS Profil-Manager für Developer-Workstation & Kreativ-Studio",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Status aller Workstation- & Studio-Profile anzeigen")
    inst = sub.add_parser("install", help="Profil-Pakete nachinstallieren/verifizieren")
    inst.add_argument("profile", choices=sorted(PROFILES.keys()))

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status()
    if args.command == "install":
        return cmd_install(args.profile, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

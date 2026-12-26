#!/usr/bin/env python3
"""
Kosmio OS Container & App Store Manager (kosmio-containers)

Verwaltet:
  1. Docker Engine + Docker Desktop for Linux (inkl. GPG/`pass`-Credential-Store
     und Installation des im ISO gebündelten offiziellen Arch-Pakets)
  2. Flatpak + Flathub + COSMIC Store Integration
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd

DOCKER_DESKTOP_URL = "https://desktop.docker.com/linux/main/amd64/docker-desktop-x86_64.pkg.tar.zst"
BUNDLED_DOCKER_DESKTOP = Path("/opt/kosmio-offline-repo/docker-desktop-x86_64.pkg.tar.zst")
BUNDLED_RUSTDESK = Path("/opt/kosmio-offline-repo/rustdesk-x86_64.pkg.tar.zst")


def check_bin(name: str) -> str:
    return f"Installiert ({shutil.which(name)})" if shutil.which(name) else "Nicht installiert"


def cmd_status() -> int:
    print("=== Kosmio OS Docker Desktop & Flatpak Status ===")
    print("\n[Docker Engine & Docker Desktop]")
    print(f"  docker:           {check_bin('docker')}")
    print(f"  docker-compose:   {check_bin('docker-compose')}")
    print(f"  docker-desktop:   {'Installiert' if Path('/opt/docker-desktop/bin/docker-desktop').exists() else 'Gebündelt / bereit zur Einrichtung'}")
    print(f"  Bundled Paket:    {'Vorhanden (' + str(BUNDLED_DOCKER_DESKTOP) + ')' if BUNDLED_DOCKER_DESKTOP.exists() else 'Online-Abruf via Docker CDN'}")
    print(f"  pass Keyring:     {check_bin('pass')}")
    print(f"  KVM (/dev/kvm):   {'Verfügbar' if Path('/dev/kvm').exists() else 'Nicht verfügbar'}")

    print("\n[Flatpak & Flathub]")
    print(f"  flatpak:          {check_bin('flatpak')}")
    print(f"  cosmic-store:     {check_bin('cosmic-store')}")
    if shutil.which("flatpak"):
        proc = subprocess.run(["flatpak", "remotes"], capture_output=True, text=True, check=False)
        remotes = ", ".join(proc.stdout.split()) if proc.stdout.strip() else "noch nicht initialisiert"
        print(f"  Remotes:          {remotes}")
    print("\n[Snap (snapd)]")
    print(f"  snap:             {check_bin('snap')}")
    print(f"  Classic /snap:    {'Vorhanden' if Path('/snap').exists() else 'Wird bei setup-snap verlinkt'}")

    print("\n[Remote Desktop (RustDesk, Remmina RDP & VNC)]")
    print(f"  rustdesk:         {check_bin('rustdesk')}")
    print(f"  remmina (RDP/VNC):{check_bin('remmina')}")
    print(f"  vncviewer:        {check_bin('vncviewer')}")
    print(f"  xfreerdp3:        {check_bin('xfreerdp3')}")
    print(f"  Bundled RustDesk: {'Vorhanden (' + str(BUNDLED_RUSTDESK) + ')' if BUNDLED_RUSTDESK.exists() else 'GitHub Release / Flatpak Fallback'}")
    print("\n[E-Mail & Kommunikation (MailCraft)]")
    print(f"  mailcraft:        {check_bin('mailcraft')}")
    return 0


def cmd_setup_docker_desktop(dry_run: bool) -> int:
    print("[Docker Desktop] Richte Docker Engine, GPG/pass-Keyring und Docker Desktop ein...")
    steps: list[list[str]] = [
        elevate_cmd(["systemctl", "enable", "--now", "docker.service"]),
    ]
    if not Path("/opt/docker-desktop/bin/docker-desktop").exists():
        if BUNDLED_DOCKER_DESKTOP.exists():
            steps.append(elevate_cmd(["pacman", "-U", "--noconfirm", str(BUNDLED_DOCKER_DESKTOP)]))
        else:
            steps.append(["curl", "-fL", DOCKER_DESKTOP_URL, "-o", "/tmp/docker-desktop-x86_64.pkg.tar.zst"])
            steps.append(elevate_cmd(["pacman", "-U", "--noconfirm", "/tmp/docker-desktop-x86_64.pkg.tar.zst"]))
    steps.append(["systemctl", "--user", "enable", "--now", "docker-desktop"])

    for c in steps:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=True)

    print("[Docker Desktop] Bereit! Hinweis: Falls noch kein 'pass'-Tresor existiert, einmalig 'gpg --generate-key && pass init <KEY-ID>' ausführen.")
    return 0


def cmd_setup_flatpak(dry_run: bool, install_essentials: bool) -> int:
    print("[Flatpak] Konfiguriere Flathub-Repository (systemweit + Benutzer)...")
    cmds: list[list[str]] = [
        ["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"],
    ]
    if install_essentials:
        cmds.append(
            [
                "flatpak", "install", "-y", "flathub",
                "com.github.tchx84.Flatseal",
                "com.usebottles.bottles",
                "net.davidotek.pupgui2",
            ]
        )
    for c in cmds:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=True)
    print("[Flatpak] Flathub ist aktiv – Apps können direkt im COSMIC Store oder per 'flatpak install' installiert werden.")
    return 0


def cmd_setup_snap(dry_run: bool) -> int:
    print("[Snap] Richte snapd, AppArmor und Classic-Snap-Unterstützung (/snap) ein...")
    steps: list[list[str]] = []
    if not shutil.which("snap"):
        bundled = list(Path("/opt/kosmio-offline-repo").glob("snapd-*.pkg.tar.*"))
        if bundled:
            steps.append(elevate_cmd(["pacman", "-U", "--noconfirm", str(bundled[0])]))
        else:
            steps.append(["bash", "-lc", "tmp=$(mktemp -d /tmp/kosmio-snapd-XXXXXX) && trap 'rm -rf \"$tmp\"' EXIT && git clone --depth 1 https://aur.archlinux.org/snapd.git \"$tmp\" && cd \"$tmp\" && makepkg -si --noconfirm"])
    steps.extend(
        [
            elevate_cmd(["systemctl", "enable", "--now", "apparmor.service"]),
            elevate_cmd(["systemctl", "enable", "--now", "snapd.socket"]),
            elevate_cmd(["ln", "-sfn", "/var/lib/snapd/snap", "/snap"]),
        ]
    )
    for c in steps:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=False)
    print("[Snap] Bereit! Beispiel: 'sudo snap install hello-world'")
    return 0


def cmd_setup_mailcraft(dry_run: bool) -> int:
    print("[MailCraft] Richte MailCraft (Rust E-Mail-, Kalender- & Kontakte-Client) ein...")
    steps: list[list[str]] = []
    if not shutil.which("mailcraft"):
        bundled = list(Path("/opt/kosmio-offline-repo").glob("mailcraft*.pkg.tar.*"))
        if bundled:
            steps.append(elevate_cmd(["pacman", "-U", "--noconfirm", str(bundled[0])]))
        else:
            steps.append(["bash", "-lc", "tmp=$(mktemp -d /tmp/kosmio-mailcraft-XXXXXX) && trap 'rm -rf \"$tmp\"' EXIT && git clone --depth 1 https://aur.archlinux.org/mailcraft-bin.git \"$tmp\" && cd \"$tmp\" && makepkg -si --noconfirm"])
    for c in steps:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=False)
    print("[MailCraft] Bereit! Unterstützt IMAP, SMTP, JMAP, Microsoft 365 & Outlook.com.")
    return 0


def cmd_setup_rustdesk(dry_run: bool) -> int:
    print("[RustDesk] Richte RustDesk (Remote Desktop mit Wayland/PipeWire-Support) ein...")
    steps: list[list[str]] = []
    if not shutil.which("rustdesk"):
        if BUNDLED_RUSTDESK.exists():
            steps.append(elevate_cmd(["pacman", "-U", "--noconfirm", str(BUNDLED_RUSTDESK)]))
        else:
            steps.append(["flatpak", "install", "-y", "flathub", "com.rustdesk.RustDesk"])
    steps.append(elevate_cmd(["systemctl", "enable", "--now", "rustdesk.service"]))
    for c in steps:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=False)
    print("[RustDesk] Bereit!")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-containers",
        description="Kosmio OS Manager für Docker Desktop, Flatpak/Flathub und RustDesk",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Status von Docker Desktop, Flatpak & RustDesk anzeigen")
    sub.add_parser("setup-docker-desktop", help="Docker Engine & Docker Desktop einrichten und starten")
    sub.add_parser("setup-snap", help="Snap (snapd + AppArmor + /snap) einrichten und aktivieren")
    sub.add_parser("setup-mailcraft", help="MailCraft E-Mail-/Kalender-Client einrichten")
    sub.add_parser("setup-rustdesk", help="RustDesk einrichten und Dienst aktivieren")
    fp = sub.add_parser("setup-flatpak", help="Flathub aktivieren (optional inkl. Flatseal, Bottles, ProtonUp-Qt)")
    fp.add_argument("--essentials", action="store_true", help="Flatseal, Bottles & ProtonUp-Qt direkt installieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status()
    if args.command == "setup-docker-desktop":
        return cmd_setup_docker_desktop(args.dry_run)
    if args.command == "setup-snap":
        return cmd_setup_snap(args.dry_run)
    if args.command == "setup-mailcraft":
        return cmd_setup_mailcraft(args.dry_run)
    if args.command == "setup-rustdesk":
        return cmd_setup_rustdesk(args.dry_run)
    if args.command == "setup-flatpak":
        return cmd_setup_flatpak(args.dry_run, args.essentials)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS First-Run Preprovisioning & Slim On-Demand Bundle Installer (kosmio-first-run)

Preprovisioniert beim ersten Desktop-Login automatisch und idempotent alle
während der Installation ausgewählten Anwendungen, Profile und Multi-OS-Subsysteme
anhand von `/etc/kosmio/subsystems.conf`, `/etc/kosmio/profiles.conf` &
`/etc/kosmio/first-install-bundles.conf` und lädt auf redistribuierbaren Slim-ISOs
alle nicht mitverteilten proprietären EULA-Apps (Vivaldi, Discord, Steam, Docker Desktop)
sowie optionale Workstation-Suiten nach und konfiguriert sie automatisch fertig:
  - vivaldi           : Vivaldi + FFmpeg-Codecs, Wayland/VA-API-Flags & Standardbrowser
  - discord           : Discord Desktop, SKIP_HOST_UPDATE & Wayland/PipeWire-Flags
  - steam-gaming      : Steam, Proton, Lutris (+8 LucasArts), Wine-Staging, DOSBox, ScummVM, RetroArch
  - docker-desktop    : Docker Desktop (offizielles Paket), GPG/`pass` & User-Service
  - creative-studio   : Blender, Krita, Kdenlive, OBS Studio (AV1/NVENC), GIMP, Inkscape, Audacity, HandBrake, MKVToolNix
  - office-reading    : LibreOffice Fresh (DE), Calibre & Xournal++
  - dev-toolchains    : Rust, Go, Zed, Code-OSS, Clang, LLD + Editor-/Git-Konfiguration
  - pro-audio         : Ardour, Carla, Calf, LSP-Plugins, Yabridge + 128-Sample PipeWire-Studio & RNNoise
  - virt-full         : QEMU-Full & EDK2-AArch64 + VM-Arbeitsverzeichnisse
  - ai-security-tools : Ollama, ClamAV & stress-ng + Ollama-Datenordner
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

FLATHUB_REPO_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"

ONDEMAND_BUNDLES: dict[str, dict[str, Any]] = {
    "vivaldi": {
        "title": "Vivaldi Browser & FFmpeg-Codecs",
        "category": "proprietary",
        "license": "Proprietary (Vivaldi EULA)",
        "desc": "Installiert Vivaldi inkl. Hardware-VA-API/Wayland-Flags und setzt ihn als Standardbrowser",
        "packages": ["vivaldi", "vivaldi-ffmpeg-codecs"],
        "detect_bin": "vivaldi-stable",
        "profile_key": None,
    },
    "discord": {
        "title": "Discord Desktop Client",
        "category": "proprietary",
        "license": "Proprietary (Discord ToS)",
        "desc": "Installiert Discord mit SKIP_HOST_UPDATE & nativen Wayland-/PipeWire-ScreenShare-Flags",
        "packages": ["discord"],
        "detect_bin": "discord",
        "profile_key": None,
    },
    "steam-gaming": {
        "title": "Steam, Proton, Lutris, Wine & RetroArch",
        "category": "proprietary",
        "license": "Steam SSA + GPL/LGPL/MIT",
        "desc": "Lädt den kompletten Gaming-/Retro-Stack und richtet Proton, Lutris (8 LucasArts-Skripte), DOSBox, ScummVM, Wine64 & RetroArch ein",
        "packages": [
            "steam",
            "lutris",
            "dosbox",
            "scummvm",
            "soundfont-fluid",
            "wine-staging",
            "wine-mono",
            "wine-gecko",
            "winetricks",
            "retroarch",
            "retroarch-assets-xmb",
            "libretro-snes9x",
            "libretro-mgba",
            "libretro-genesis-plus-gx",
        ],
        "detect_bin": "steam",
        "profile_key": "ENABLE_GAMING",
    },
    "docker-desktop": {
        "title": "Docker Desktop (GUI + Compose/Buildx)",
        "category": "proprietary",
        "license": "Docker Subscription Service Agreement",
        "desc": "Lädt das offizielle Docker-Desktop-Arch-Paket, initialisiert GPG/pass und aktiviert den User-Service",
        "packages": ["docker-desktop"],
        "detect_bin": "docker-desktop",
        "profile_key": None,
        "custom_installer": "docker-desktop",
    },
    "creative-studio": {
        "title": "Kreativ-, Foto- & Streaming-Studio (Blender, OBS, GIMP, Darktable, Kdenlive)",
        "category": "profile",
        "license": "GPL / LGPL (Open Source)",
        "desc": "Installiert Blender, Krita, Kdenlive, OBS Studio, GIMP, Inkscape, Audacity, Darktable, Shotwell, Strawberry, Aegisub, HandBrake & MKVToolNix und richtet OBS AV1/NVENC + Audio-Kabel ein",
        "packages": [
            "blender",
            "krita",
            "kdenlive",
            "obs-studio",
            "gimp",
            "inkscape",
            "audacity",
            "handbrake",
            "mkvtoolnix-gui",
            "darktable",
            "shotwell",
            "strawberry",
            "aegisub",
        ],
        "detect_bin": "obs",
        "profile_key": "ENABLE_CREATIVE",
    },
    "office-reading": {
        "title": "Office, Mindmaps, E-Books & Handschrift (LibreOffice DE, Calibre, Xournal++, VYM)",
        "category": "profile",
        "license": "MPL-2.0 / GPL-3.0 (Open Source)",
        "desc": "Installiert LibreOffice Fresh (Deutsch), Calibre, Xournal++ & VYM inkl. deutscher Büro-Voreinstellungen",
        "packages": ["libreoffice-fresh", "libreoffice-fresh-de", "calibre", "xournalpp", "vym"],
        "detect_bin": "libreoffice",
        "profile_key": None,
    },
    "dev-toolchains": {
        "title": "Entwickler-Suite (Rust, Go, Zed, Code-OSS, Clang/LLD)",
        "category": "profile",
        "license": "MIT / Apache-2.0 / GPL-3.0 (Open Source)",
        "desc": "Installiert Rust, Go, Zed, Code-OSS & Clang/LLD und konfiguriert Zed, Code-OSS (JetBrainsMono, Wayland) & Git",
        "packages": ["rust", "rust-analyzer", "go", "zed", "code", "clang", "lld"],
        "detect_bin": "zed",
        "profile_key": "ENABLE_DEV",
    },
    "pro-audio": {
        "title": "Pro-Audio & DAW-Studio (Ardour, Carla, Calf, LSP, Yabridge)",
        "category": "profile",
        "license": "GPL / LGPL (Open Source)",
        "desc": "Installiert den Pro-Audio-Stack und aktiviert 128-Sample PipeWire-Studio-Latenz sowie RNNoise KI-Mikrofonfilter",
        "packages": ["ardour", "carla", "calf", "lsp-plugins", "yabridge", "yabridgectl"],
        "detect_bin": "ardour8",
        "profile_key": "ENABLE_PROAUDIO",
    },
    "virt-full": {
        "title": "QEMU Voll-Emulatoren, GNOME Boxes & ARM64-UEFI (macOS / Classic Mac / iOS)",
        "category": "profile",
        "license": "GPL-2.0 / LGPL-2.0 / BSD (Open Source)",
        "desc": "Installiert qemu-full, edk2-aarch64 & gnome-boxes und richtet alle VM-Arbeitsverzeichnisse für Multi-OS-Welten ein",
        "packages": ["qemu-full", "edk2-aarch64", "gnome-boxes"],
        "detect_bin": "qemu-system-aarch64",
        "profile_key": "ENABLE_MACOS",
    },
    "ai-security-tools": {
        "title": "Lokale KI, Virenscanner & Stresstest (Ollama, ClamAV, stress-ng)",
        "category": "profile",
        "license": "MIT / GPL-2.0 (Open Source)",
        "desc": "Installiert Ollama, ClamAV & stress-ng und legt das lokale KI-Modellverzeichnis an",
        "packages": ["ollama", "clamav", "stress-ng"],
        "detect_bin": "ollama",
        "profile_key": "ENABLE_LOCAL_AI",
    },
}


def _report_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "first-run-provision.json"


def _bundles_report_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "ondemand-bundles.json"


def _pending_bundles_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "pending-bundles.json"


def _log_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "state" / "kosmio" / "first-run.log"


def _append_log(msg: str, home: Path | None = None) -> None:
    try:
        lf = _log_file(home)
        lf.parent.mkdir(parents=True, exist_ok=True)
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with lf.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"[{ts}] {msg}\n")
    except OSError:
        pass


def _notify_user(title: str, body: str) -> None:
    if shutil.which("notify-send") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        subprocess.run(["notify-send", title, body], capture_output=True, check=False)


def _has_internet(timeout: float = 2.5) -> bool:
    for host in ("archlinux.org", "github.com"):
        try:
            with socket.create_connection((host, 443), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _save_pending_bundles(bundles: list[str], reason: str, home: Path | None = None) -> Path:
    pf = _pending_bundles_file(home)
    pf.parent.mkdir(parents=True, exist_ok=True)
    existing: list[str] = []
    if pf.exists():
        try:
            existing = list(json.loads(pf.read_text(encoding="utf-8")).get("pending", []))
        except Exception:
            existing = []
    merged = list(dict.fromkeys([*existing, *bundles]))
    payload = {
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "reason": reason,
        "pending": merged,
    }
    pf.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return pf


def _clear_pending_bundles(home: Path | None = None) -> None:
    pf = _pending_bundles_file(home)
    if pf.exists():
        try:
            pf.unlink()
        except OSError:
            pass


def parse_env_conf(path: Path, defaults: dict[str, bool]) -> dict[str, bool]:
    res = dict(defaults)
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            if k in res:
                res[k] = v.strip().strip('"').strip("'").lower() in ("true", "1", "yes", "on")
    return res


def parse_bundles_conf(path: Path) -> list[str]:
    if not path.exists():
        return []
    chosen: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        val = v.strip().strip('"').strip("'")
        if k == "KOSMIO_FIRST_INSTALL_BUNDLES" and val:
            for item in val.split(","):
                bid = item.strip()
                if bid in ONDEMAND_BUNDLES and bid not in chosen:
                    chosen.append(bid)
        elif k.startswith("BUNDLE_"):
            bid = k.removeprefix("BUNDLE_").lower().replace("_", "-")
            if bid in ONDEMAND_BUNDLES and val.lower() in ("true", "1", "yes", "on") and bid not in chosen:
                chosen.append(bid)
    return chosen


def load_selection(subsystems_conf: Path, profiles_conf: Path) -> dict[str, bool]:
    sub_defaults = {
        "ENABLE_ANDROID": True,
        "ENABLE_MACOS": True,
        "ENABLE_CLASSIC_MACOS": True,
        "ENABLE_WINDOWS": True,
        "ENABLE_DOSBOX": True,
        "ENABLE_IOS": True,
    }
    prof_defaults = {
        "ENABLE_GAMING": True,
        "ENABLE_DEV": True,
        "ENABLE_CREATIVE": True,
        "ENABLE_PROAUDIO": True,
        "ENABLE_FIDO2": True,
        "ENABLE_LOCAL_AI": True,
    }
    merged = parse_env_conf(subsystems_conf, sub_defaults)
    merged.update(parse_env_conf(profiles_conf, prof_defaults))
    return merged


def _run_tool_if_present(tool_name: str, args: list[str], dry_run: bool, timeout: int = 30) -> str:
    exe = shutil.which(tool_name)
    if not exe:
        sys_bin = Path("/usr/local/bin") / tool_name
        if sys_bin.exists():
            exe = str(sys_bin)
    if not exe:
        return f"skipped (not installed: {tool_name})"
    cmd = [exe, *args]
    if dry_run:
        print(f"  [DRY-RUN] $ {' '.join(cmd)}")
        return "dry-run"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout)
        return "ok" if proc.returncode == 0 else f"warn (rc={proc.returncode})"
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError as exc:
        return f"error ({exc})"


def _elevate_cmd(cmd: list[str]) -> list[str]:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if shutil.which("pkexec"):
        return ["pkexec", *cmd]
    return cmd


def _bundle_is_installed(bundle_id: str) -> bool:
    meta = ONDEMAND_BUNDLES[bundle_id]
    det = meta.get("detect_bin")
    if det and shutil.which(str(det)):
        return True
    if shutil.which("pacman"):
        first_pkg = meta["packages"][0]
        r = subprocess.run(["pacman", "-Qq", first_pkg], capture_output=True, check=False)
        return r.returncode == 0
    return False


def _provision_vivaldi(home: Path, dry_run: bool) -> str:
    flags_file = home / ".config" / "vivaldi-stable.conf"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe Wayland/VA-API Flags nach {flags_file} & setze vivaldi-stable.desktop als Standardbrowser")
        return "dry-run"
    flags_file.parent.mkdir(parents=True, exist_ok=True)
    flags_file.write_text(
        "# Kosmio OS Vivaldi Wayland & Hardware-Video-Beschleunigung\n"
        "--ozone-platform-hint=auto\n"
        "--enable-features=UseOzonePlatform,VaapiVideoDecodeLinuxGL,WebRTCPipeWireCapturer\n"
        "--enable-wayland-ime\n",
        encoding="utf-8",
        newline="\n",
    )
    if shutil.which("xdg-settings"):
        subprocess.run(["xdg-settings", "set", "default-web-browser", "vivaldi-stable.desktop"], capture_output=True, check=False)
    if shutil.which("xdg-mime"):
        subprocess.run(
            ["xdg-mime", "default", "vivaldi-stable.desktop", "text/html", "application/xhtml+xml", "x-scheme-handler/http", "x-scheme-handler/https"],
            capture_output=True,
            check=False,
        )
    return "ok"


def _provision_discord(home: Path, dry_run: bool) -> str:
    cfg_file = home / ".config" / "discord" / "settings.json"
    flags_file = home / ".config" / "discord-flags.conf"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe Discord SKIP_HOST_UPDATE ({cfg_file}) & Wayland/PipeWire Flags ({flags_file})")
        return "dry-run"
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if cfg_file.exists():
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["SKIP_HOST_UPDATE"] = True
    data.setdefault("IS_MAXIMIZED", False)
    data.setdefault("MINIMIZE_TO_TRAY", True)
    cfg_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    flags_file.parent.mkdir(parents=True, exist_ok=True)
    flags_file.write_text(
        "# Kosmio OS Discord Wayland & PipeWire ScreenShare Flags\n"
        "--ozone-platform-hint=auto\n"
        "--enable-features=UseOzonePlatform,WebRTCPipeWireCapturer\n",
        encoding="utf-8",
        newline="\n",
    )
    return "ok"


def _provision_steam_and_proton(home: Path, dry_run: bool) -> str:
    steam_cfg = home / ".local" / "share" / "Steam" / "config" / "config.vdf"
    if dry_run:
        print(f"  [DRY-RUN] Konfiguriere Steam Play Proton ({steam_cfg}), Lutris, DOSBox, ScummVM, Wine64 & RetroArch")
        return "dry-run"
    steam_cfg.parent.mkdir(parents=True, exist_ok=True)
    if not steam_cfg.exists():
        skel_vdf = Path("/etc/skel/.local/share/Steam/config/config.vdf")
        if skel_vdf.exists():
            shutil.copy2(skel_vdf, steam_cfg)
        else:
            steam_cfg.write_text(
                '"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
                '\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n\t\t\t\t\t"0"\n\t\t\t\t\t{\n'
                '\t\t\t\t\t\t"name"\t\t"proton_experimental"\n\t\t\t\t\t\t"config"\t\t""\n\t\t\t\t\t\t"priority"\t\t"250"\n'
                "\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n",
                encoding="utf-8",
                newline="\n",
            )
    _provision_lutris_and_retro(home, dry_run=False)
    _provision_dosbox_and_scummvm(home, dry_run=False)
    _provision_wine_prefix(home, dry_run=False)
    _run_tool_if_present("kosmio-gaming", ["setup-retroarch"], dry_run=False)
    return "ok"


def _provision_docker_desktop(home: Path, dry_run: bool) -> str:
    pw_store = home / ".password-store"
    if dry_run:
        print(f"  [DRY-RUN] Initialisiere GPG/pass ({pw_store}) & aktiviere docker-desktop.service")
        return "dry-run"
    if shutil.which("gpg") and shutil.which("pass") and not pw_store.exists():
        user = os.environ.get("USER", "kosmio")
        subprocess.run(
            ["gpg", "--batch", "--passphrase", "", "--quick-generate-key", f"Kosmio User ({user}) <{user}@kosmio.local>", "default", "default", "never"],
            capture_output=True,
            check=False,
        )
        r_keys = subprocess.run(["gpg", "--list-secret-keys", "--with-colons"], capture_output=True, text=True, check=False)
        fpr = ""
        for ln in r_keys.stdout.splitlines():
            parts = ln.split(":")
            if parts[0] == "fpr" and len(parts) > 9 and parts[9]:
                fpr = parts[9]
                break
        if fpr:
            subprocess.run(["pass", "init", fpr], capture_output=True, check=False)
    if shutil.which("systemctl") and Path("/usr/lib/systemd/user/docker-desktop.service").exists():
        subprocess.run(["systemctl", "--user", "enable", "docker-desktop.service"], capture_output=True, check=False)
    return "ok"


def _provision_office_reading(home: Path, dry_run: bool) -> str:
    lo_xcu = home / ".config" / "libreoffice" / "4" / "user" / "registrymodifications.xcu"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe LibreOffice DE-Voreinstellungen nach {lo_xcu}")
        return "dry-run"
    lo_xcu.parent.mkdir(parents=True, exist_ok=True)
    if not lo_xcu.exists():
        lo_xcu.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">\n'
            '  <item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooLocale" oor:op="fuse"><value>de-DE</value></prop></item>\n'
            '  <item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="UseSystemFileDialog" oor:op="fuse"><value>true</value></prop></item>\n'
            "</oor:items>\n",
            encoding="utf-8",
            newline="\n",
        )
    return "ok"


def _provision_lutris_and_retro(home: Path, dry_run: bool) -> str:
    lutris_cfg_dir = home / ".config" / "lutris"
    lutris_scripts_dst = home / ".local" / "share" / "lutris" / "kosmio-scripts"
    lutris_conf = lutris_cfg_dir / "lutris.conf"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {lutris_conf} & verknüpfe LucasArts-Skripte nach {lutris_scripts_dst}")
        return "dry-run"
    lutris_cfg_dir.mkdir(parents=True, exist_ok=True)
    if not lutris_conf.exists():
        lutris_conf.write_text(
            "[lutris]\ndark_theme = True\nshow_advanced_options = True\nhide_client_on_game_start = False\n",
            encoding="utf-8",
        )
    src_scripts = Path("/usr/share/kosmio/lutris-scripts")
    if src_scripts.exists():
        lutris_scripts_dst.mkdir(parents=True, exist_ok=True)
        for yml in src_scripts.glob("*.yaml"):
            dst = lutris_scripts_dst / yml.name
            if not dst.exists():
                shutil.copy2(yml, dst)
    return "ok"


def _provision_dosbox_and_scummvm(home: Path, dry_run: bool) -> str:
    dosbox_dir = home / ".dosbox"
    scumm_cfg = home / ".config" / "scummvm" / "scummvm.ini"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe DOSBox-Profil in {dosbox_dir} & ScummVM FluidSynth-Konfig in {scumm_cfg}")
        return "dry-run"
    dosbox_dir.mkdir(parents=True, exist_ok=True)
    src_conf = Path("/usr/share/kosmio/dosbox/dosbox-kosmio.conf")
    if src_conf.exists() and not (dosbox_dir / "dosbox-kosmio.conf").exists():
        shutil.copy2(src_conf, dosbox_dir / "dosbox-kosmio.conf")
    scumm_cfg.parent.mkdir(parents=True, exist_ok=True)
    if not scumm_cfg.exists():
        scumm_cfg.write_text(
            "[scummvm]\n"
            "music_driver=fluidsynth\n"
            "soundfont=/usr/share/soundfonts/FluidR3_GM.sf2\n"
            "aspect_ratio=true\n"
            "fullscreen=false\n"
            "gfx_mode=opengl\n",
            encoding="utf-8",
        )
    return "ok"


def _provision_dev_apps(home: Path, dry_run: bool) -> str:
    zed_cfg = home / ".config" / "zed" / "settings.json"
    code_cfg = home / ".config" / "Code - OSS" / "User" / "settings.json"
    if dry_run:
        print(f"  [DRY-RUN] Schreibe Zed-Settings ({zed_cfg}), Code-OSS-Settings ({code_cfg}) & Git-Defaults")
        return "dry-run"
    zed_cfg.parent.mkdir(parents=True, exist_ok=True)
    if not zed_cfg.exists():
        zed_cfg.write_text(
            json.dumps(
                {
                    "buffer_font_family": "JetBrainsMono Nerd Font",
                    "buffer_font_size": 14,
                    "theme": {"mode": "system", "light": "One Light", "dark": "One Dark"},
                    "format_on_save": "on",
                    "telemetry": {"diagnostics": False, "metrics": False},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    code_cfg.parent.mkdir(parents=True, exist_ok=True)
    if not code_cfg.exists():
        code_cfg.write_text(
            json.dumps(
                {
                    "editor.fontFamily": "'JetBrainsMono Nerd Font', monospace",
                    "editor.fontSize": 14,
                    "editor.formatOnSave": True,
                    "telemetry.telemetryLevel": "off",
                    "window.titleBarStyle": "custom",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    if shutil.which("git"):
        git_cfg = home / ".gitconfig"
        if not git_cfg.exists():
            subprocess.run(["git", "config", "--global", "init.defaultBranch", "main"], capture_output=True, check=False)
            subprocess.run(["git", "config", "--global", "pull.rebase", "false"], capture_output=True, check=False)
    return "ok"


def _provision_wine_prefix(home: Path, dry_run: bool) -> str:
    prefix = home / ".local" / "share" / "kosmio" / "winprefix"
    if dry_run:
        print(f"  [DRY-RUN] WINEDLLOVERRIDES='mscoree,mshtml=' DISPLAY='' WAYLAND_DISPLAY='' WINEPREFIX={prefix} wineboot -u")
        return "dry-run"
    if not shutil.which("wineboot"):
        return "skipped (wineboot not installed)"
    if (prefix / "system.reg").exists():
        return "already-provisioned"
    prefix.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["WINEPREFIX"] = str(prefix)
    env["WINEARCH"] = "win64"
    env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
    env["DISPLAY"] = ""
    env["WAYLAND_DISPLAY"] = ""
    try:
        proc = subprocess.run(["wineboot", "-u"], env=env, capture_output=True, text=True, check=False, timeout=45)
        return "ok" if proc.returncode == 0 else f"warn (rc={proc.returncode})"
    except subprocess.TimeoutExpired:
        return "timeout"


def _provision_vm_dirs(home: Path, sel: dict[str, bool], dry_run: bool) -> str:
    dirs: list[Path] = []
    if sel.get("ENABLE_MACOS"):
        dirs.append(home / ".local" / "share" / "kosmio" / "vms" / "macos")
    if sel.get("ENABLE_CLASSIC_MACOS"):
        dirs.append(home / ".local" / "share" / "kosmio" / "vms" / "classic-macos")
    if sel.get("ENABLE_IOS"):
        dirs.append(home / ".local" / "share" / "kosmio" / "vms" / "ios")
    if dry_run:
        print(f"  [DRY-RUN] Lege VM-Ordner an: {', '.join(str(d) for d in dirs)}")
        return "dry-run"
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        # Btrfs nodatacow (chattr +C) gegen Fragmentierung großer VM-Images aktivieren
        if shutil.which("chattr"):
            subprocess.run(["chattr", "+C", str(d)], capture_output=True, check=False)
    return f"ok ({len(dirs)} dirs, nodatacow)"


def _provision_flathub_and_apps(sel: dict[str, bool], with_online_flatpaks: bool, dry_run: bool) -> str:
    add_cmd = ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO_URL]
    if dry_run:
        print(f"  [DRY-RUN] $ {' '.join(add_cmd)}")
        if with_online_flatpaks and sel.get("ENABLE_GAMING"):
            print("  [DRY-RUN] $ flatpak install --user -y flathub com.heroicgameslauncher.hgl")
        return "dry-run"
    if not shutil.which("flatpak"):
        return "skipped (flatpak not installed)"
    try:
        r = subprocess.run(add_cmd, capture_output=True, text=True, check=False, timeout=15)
        if r.returncode != 0:
            return "offline-deferred (flathub)"
    except subprocess.TimeoutExpired:
        return "offline-deferred (timeout)"

    if with_online_flatpaks and sel.get("ENABLE_GAMING"):
        chk = subprocess.run(["flatpak", "info", "com.heroicgameslauncher.hgl"], capture_output=True, check=False)
        if chk.returncode != 0:
            subprocess.Popen(
                ["flatpak", "install", "--user", "-y", "flathub", "com.heroicgameslauncher.hgl"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return "ok (flathub + heroic background install)"
    return "ok (flathub ready)"


def _configure_bundle(bundle_id: str, home: Path, dry_run: bool) -> str:
    if bundle_id == "vivaldi":
        return _provision_vivaldi(home, dry_run)
    if bundle_id == "discord":
        return _provision_discord(home, dry_run)
    if bundle_id == "steam-gaming":
        return _provision_steam_and_proton(home, dry_run)
    if bundle_id == "docker-desktop":
        return _provision_docker_desktop(home, dry_run)
    if bundle_id == "creative-studio":
        r1 = _run_tool_if_present("kosmio-obs-setup", ["configure-obs", "--encoder", "auto"], dry_run)
        r2 = _run_tool_if_present("kosmio-audio-cable", ["presets"], dry_run)
        return f"obs={r1}, vac={r2}"
    if bundle_id == "office-reading":
        return _provision_office_reading(home, dry_run)
    if bundle_id == "dev-toolchains":
        return _provision_dev_apps(home, dry_run)
    if bundle_id == "pro-audio":
        r1 = _run_tool_if_present("kosmio-proaudio", ["apply-profile", "--profile", "studio"], dry_run)
        r2 = _run_tool_if_present("kosmio-rnnoise", ["enable", "--vad", "50"], dry_run)
        return f"studio={r1}, rnnoise={r2}"
    if bundle_id == "virt-full":
        return _provision_vm_dirs(home, {"ENABLE_MACOS": True, "ENABLE_CLASSIC_MACOS": True, "ENABLE_IOS": True}, dry_run)
    if bundle_id == "ai-security-tools":
        ai_dir = home / ".ollama"
        if not dry_run:
            ai_dir.mkdir(parents=True, exist_ok=True)
        return "dry-run" if dry_run else "ok"
    return "ok"


def install_and_configure_bundles(
    bundle_ids: list[str],
    home: Path | None = None,
    dry_run: bool = False,
    skip_pkg_install: bool = False,
    require_online: bool = False,
    assume_offline: bool = False,
) -> dict[str, Any]:
    target_home = home or Path.home()
    resolved: list[str] = []
    for raw in bundle_ids:
        for token in raw.split(","):
            t = token.strip()
            if t == "all-proprietary":
                for bid, meta in ONDEMAND_BUNDLES.items():
                    if meta["category"] == "proprietary" and bid not in resolved:
                        resolved.append(bid)
            elif t == "all":
                for bid in ONDEMAND_BUNDLES:
                    if bid not in resolved:
                        resolved.append(bid)
            elif t in ONDEMAND_BUNDLES and t not in resolved:
                resolved.append(t)

    if require_online and not dry_run and not skip_pkg_install and (assume_offline or not _has_internet()):
        pf = _save_pending_bundles(resolved, reason="offline-deferred", home=target_home)
        _append_log(f"Offline erkannt -> {len(resolved)} Bundles in Retry-Queue vorgemerkt: {', '.join(resolved)}", target_home)
        _notify_user(
            "Kosmio OS — Nachladen wartet auf Internet",
            f"{len(resolved)} ausgewählte Bundles ({', '.join(resolved)}) werden geladen, sobald WLAN/LAN aktiv ist.",
        )
        return {
            "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "status": "deferred-offline",
            "pending_file": str(pf),
            "bundles": resolved,
            "install_steps": [],
            "configured": {bid: "deferred-offline" for bid in resolved},
        }

    pacman_pkgs: list[str] = []
    custom_docker = False
    for bid in resolved:
        meta = ONDEMAND_BUNDLES[bid]
        if meta.get("custom_installer") == "docker-desktop":
            custom_docker = True
        else:
            for p in meta["packages"]:
                if p not in pacman_pkgs:
                    pacman_pkgs.append(p)

    install_steps: list[dict[str, Any]] = []
    if not dry_run and resolved:
        _append_log(f"Starte Bundle-Verarbeitung: {', '.join(resolved)}", target_home)
        _notify_user("Kosmio OS — Lade & konfiguriere Bundles", f"Aktive Bundles: {', '.join(resolved)}")

    if not skip_pkg_install and pacman_pkgs:
        # Vor großen Slim-Downloads automatisch die schnellsten HTTPS-Mirrors setzen (wenn root & online)
        if not dry_run and hasattr(os, "geteuid") and os.geteuid() == 0:
            _run_tool_if_present("kosmio-profiles", ["optimize-mirrors"], dry_run=False, timeout=20)
        cmd = _elevate_cmd(["pacman", "-S", "--noconfirm", "--needed", *pacman_pkgs])
        if dry_run:
            install_steps.append({"step": "pacman", "cmd": cmd, "status": "dry-run", "packages": pacman_pkgs})
        elif shutil.which("pacman"):
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            install_steps.append({
                "step": "pacman",
                "cmd": cmd,
                "status": "ok" if proc.returncode == 0 else f"warn (rc={proc.returncode})",
                "packages": pacman_pkgs,
            })
            _append_log(f"pacman -S ({len(pacman_pkgs)} Pakete) -> rc={proc.returncode}", target_home)
        else:
            install_steps.append({"step": "pacman", "cmd": cmd, "status": "skipped (pacman not present)", "packages": pacman_pkgs})

    if not skip_pkg_install and custom_docker:
        dd_res = _run_tool_if_present("kosmio-containers", ["setup-docker-desktop"], dry_run, timeout=300)
        install_steps.append({"step": "docker-desktop", "status": dd_res})
        _append_log(f"docker-desktop setup -> {dd_res}", target_home)

    configured: dict[str, str] = {}
    for bid in resolved:
        configured[bid] = _configure_bundle(bid, target_home, dry_run=dry_run)
        if not dry_run:
            _append_log(f"Konfiguriert: {bid} -> {configured[bid]}", target_home)

    payload = {
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "status": "dry-run" if dry_run else "ok",
        "log_file": str(_log_file(target_home)),
        "bundles": resolved,
        "install_steps": install_steps,
        "configured": configured,
    }
    if not dry_run:
        brf = _bundles_report_file(target_home)
        brf.parent.mkdir(parents=True, exist_ok=True)
        brf.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        _clear_pending_bundles(target_home)
        _notify_user("Kosmio OS — Bundles fertig eingerichtet", f"{len(resolved)} Bundle(s) erfolgreich geladen & konfiguriert.")
    return payload


def cmd_list_bundles(as_json: bool) -> int:
    rows: list[dict[str, Any]] = []
    for bid, meta in ONDEMAND_BUNDLES.items():
        rows.append({
            "id": bid,
            "title": meta["title"],
            "category": meta["category"],
            "license": meta["license"],
            "desc": meta["desc"],
            "packages": meta["packages"],
            "installed": _bundle_is_installed(bid),
        })
    if as_json:
        print(json.dumps({"bundles": rows, "count": len(rows)}, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Slim On-Demand Nachlade-Bundles (nicht in Slim-ISO enthalten) ===")
    for r in rows:
        st = "INSTALLIERT" if r["installed"] else "NACHLADBAR"
        print(f"  • {r['id']:<18} [{st:<11}] ({r['category']}) — {r['title']} ({len(r['packages'])} Pakete)")
        print(f"      Lizenz: {r['license']} | {r['desc']}")
    return 0


def cmd_run(
    subsystems_conf: Path,
    profiles_conf: Path,
    bundles_conf: Path,
    with_online_flatpaks: bool,
    with_online_bundles: bool,
    dry_run: bool,
) -> int:
    home = Path.home()
    sel = load_selection(subsystems_conf, profiles_conf)
    results: dict[str, str] = {}

    print("=== Kosmio OS First-Run Preprovisioning ===")
    active_flags = [k for k, v in sel.items() if v]
    print(f"Ausgewählte Profile & Subsysteme ({len(active_flags)}): {', '.join(active_flags)}")

    # 0. Optional: Nicht mitverteilte Slim-Bundles aus /etc/kosmio/first-install-bundles.conf nachladen & konfigurieren
    if with_online_bundles:
        queued = parse_bundles_conf(bundles_conf)
        if queued:
            b_res = install_and_configure_bundles(queued, home=home, dry_run=dry_run, require_online=True)
            results["ondemand_bundles"] = f"{b_res.get('status', 'ok')} ({', '.join(b_res['bundles'])})"
        else:
            results["ondemand_bundles"] = "none-queued (via kosmio-first-run --gui nachladbar)"

    # 1. Core Desktop Defaults & Presets (immer)
    results["cosmic_hotkeys"] = _run_tool_if_present("kosmio-hotkeys", ["apply"], dry_run)
    results["dock_display_presets"] = _run_tool_if_present("kosmio-dock-display", ["init-presets"], dry_run)
    results["mpv_hw_av1"] = _run_tool_if_present("kosmio-peripherals", ["configure-mpv"], dry_run)
    results["easyeffects_dsp"] = _run_tool_if_present("kosmio-dsp", ["apply-preset", "--preset", "laptop-boost"], dry_run)
    results["flathub"] = _provision_flathub_and_apps(sel, with_online_flatpaks=with_online_flatpaks, dry_run=dry_run)

    # 2. Ausgewählte Workstation-Profile
    if sel.get("ENABLE_GAMING"):
        results["retroarch"] = _run_tool_if_present("kosmio-gaming", ["setup-retroarch"], dry_run)
        results["lutris_lucasarts"] = _provision_lutris_and_retro(home, dry_run)

    if sel.get("ENABLE_DOSBOX"):
        results["dosbox_scummvm"] = _provision_dosbox_and_scummvm(home, dry_run)

    if sel.get("ENABLE_CREATIVE"):
        results["obs_av1_nvenc"] = _run_tool_if_present("kosmio-obs-setup", ["configure-obs", "--encoder", "auto"], dry_run)
        results["virtual_audio_cables"] = _run_tool_if_present("kosmio-audio-cable", ["presets"], dry_run)

    if sel.get("ENABLE_PROAUDIO"):
        results["proaudio_studio"] = _run_tool_if_present("kosmio-proaudio", ["apply-profile", "--profile", "studio"], dry_run)
        results["rnnoise_ai_mic"] = _run_tool_if_present("kosmio-rnnoise", ["enable", "--vad", "50"], dry_run)

    if sel.get("ENABLE_DEV"):
        results["dev_workstation"] = _provision_dev_apps(home, dry_run)

    if sel.get("ENABLE_LOCAL_AI"):
        ai_dir = home / ".ollama"
        if not dry_run:
            ai_dir.mkdir(parents=True, exist_ok=True)
        results["local_ai_ollama"] = "dry-run" if dry_run else "ok"

    # 3. Ausgewählte Multi-OS Subsysteme
    if sel.get("ENABLE_WINDOWS"):
        results["windows_wine_prefix"] = _provision_wine_prefix(home, dry_run)

    if sel.get("ENABLE_ANDROID"):
        if not dry_run and shutil.which("waydroid") and Path("/var/lib/waydroid/waydroid.cfg").exists():
            subprocess.run(["waydroid", "prop", "set", "persist.waydroid.multi_windows", "true"], capture_output=True, check=False)
            subprocess.run(["waydroid", "prop", "set", "persist.waydroid.cursor_on_subsurface", "true"], capture_output=True, check=False)
            results["android_waydroid"] = "ok"
        else:
            results["android_waydroid"] = "dry-run" if dry_run else "ready-on-first-start"

    if sel.get("ENABLE_MACOS") or sel.get("ENABLE_CLASSIC_MACOS") or sel.get("ENABLE_IOS"):
        results["vm_subsystems"] = _provision_vm_dirs(home, sel, dry_run)

    payload = {
        "provisioned_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "selected": sel,
        "results": results,
    }
    if not dry_run:
        rf = _report_file(home)
        rf.parent.mkdir(parents=True, exist_ok=True)
        rf.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if shutil.which("notify-send") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            subprocess.run(
                [
                    "notify-send",
                    "Kosmio OS — First-Run bereit",
                    f"{len(results)} ausgewählte Apps, Profile & Subsysteme wurden automatisch vorprovisioniert.",
                ],
                capture_output=True,
                check=False,
            )

    for k, v in results.items():
        print(f"  • {k:<24} : {v}")
    print("[First-Run] Preprovisioning abgeschlossen.")
    return 0


def cmd_status(subsystems_conf: Path, profiles_conf: Path, bundles_conf: Path, as_json: bool) -> int:
    sel = load_selection(subsystems_conf, profiles_conf)
    rf = _report_file()
    report = json.loads(rf.read_text(encoding="utf-8")) if rf.exists() else None
    queued_bundles = parse_bundles_conf(bundles_conf)
    payload = {
        "tool": "Kosmio OS First-Run Preprovisioning & Slim Bundle Installer",
        "report_file": str(rf),
        "provisioned": report is not None,
        "selected": sel,
        "queued_bundles": queued_bundles,
        "available_bundles": list(ONDEMAND_BUNDLES.keys()),
        "last_report": report,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS First-Run Preprovisioning Status ===")
    print(f"Bericht-Datei   : {rf} ({'vorhanden' if report else 'noch nicht ausgeführt'})")
    print(f"Aktive Auswahl  : {', '.join(k for k, v in sel.items() if v)}")
    print(f"Nachlade-Bundles: {', '.join(queued_bundles) if queued_bundles else 'keine vorgemerkt (10 verfügbar via list-bundles)'}")
    if report:
        print(f"Stand           : {report.get('provisioned_at')}")
        for k, v in report.get("results", {}).items():
            print(f"  • {k:<24} : {v}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioFirstInstallBundlesApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.FirstInstallBundles")
            self.switches: dict[str, Any] = {}

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — First-Install Nachlade-Assistent (Slim ISO)")
            win.set_default_size(860, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="First-Install Nachlade-Assistent",
                    subtitle="Nicht mitverteilte EULA-Apps & Suiten 1-Klick laden & konfigurieren",
                )
            )
            toolbar.add_top_bar(header)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            outer.set_margin_top(16)
            outer.set_margin_bottom(16)
            outer.set_margin_start(20)
            outer.set_margin_end(20)

            intro = Gtk.Label(
                label="Wähle die Anwendungen und Suiten aus, die aus Lizenz- oder Größengründen nicht in der Slim-ISO enthalten sind. Kosmio lädt sie direkt aus den offiziellen Quellen und konfiguriert sie automatisch fertig.",
                wrap=True,
                xalign=0,
            )
            intro.add_css_class("dim-label")
            outer.append(intro)

            sc = Gtk.ScrolledWindow(vexpand=True)
            list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)

            for cat, grp_title in [
                ("proprietary", "Proprietäre EULA-Apps (nicht in Slim-ISO weiterverbreitet)"),
                ("profile", "Optionale Workstation- & Studio-Suiten"),
            ]:
                grp = Adw.PreferencesGroup(title=html.escape(grp_title, quote=False))
                for bid, meta in ONDEMAND_BUNDLES.items():
                    if meta["category"] != cat:
                        continue
                    installed = _bundle_is_installed(bid)
                    badge = "Bereits installiert" if installed else meta["license"]
                    row = Adw.ActionRow(
                        title=html.escape(str(meta["title"]), quote=False),
                        subtitle=html.escape(f"{meta['desc']} ({badge})", quote=False),
                    )
                    sw = Gtk.Switch(active=not installed and cat == "proprietary")
                    sw.set_valign(Gtk.Align.CENTER)
                    row.add_suffix(sw)
                    grp.add(row)
                    self.switches[bid] = sw
                list_box.append(grp)

            sc.set_child(list_box)
            outer.append(sc)

            self.status_lbl = Gtk.Label(label="Bereit — wähle gewünschte Bundles und klicke auf Installieren & Konfigurieren.", xalign=0, wrap=True)
            self.status_lbl.add_css_class("dim-label")
            outer.append(self.status_lbl)

            btn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            btn_bar.set_halign(Gtk.Align.END)
            btn_go = Gtk.Button(label="Ausgewählte laden & konfigurieren")
            btn_go.add_css_class("suggested-action")

            def on_run(_b: Any) -> None:
                chosen = [bid for bid, sw in self.switches.items() if sw.get_active()]
                if not chosen:
                    self.status_lbl.set_label("Bitte mindestens ein Bundle aktivieren.")
                    return
                btn_go.set_sensitive(False)
                self.status_lbl.set_label(f"Installiere & konfiguriere {len(chosen)} Bundle(s): {', '.join(chosen)} ...")

                def worker() -> None:
                    res = install_and_configure_bundles(chosen)
                    summary = ", ".join(f"{k}={v}" for k, v in res["configured"].items())
                    GLib.idle_add(lambda: (self.status_lbl.set_label(f"Fertig: {summary}"), btn_go.set_sensitive(True), False)[2])

                threading.Thread(target=worker, daemon=True).start()

            btn_go.connect("clicked", on_run)
            btn_bar.append(btn_go)
            outer.append(btn_bar)

            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

    return int(KosmioFirstInstallBundlesApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-first-run",
        description="Kosmio OS First-Run Preprovisioning & Slim On-Demand Bundle Installer",
    )
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 First-Install Nachlade-Assistent starten")
    parser.add_argument("--subsystems-conf", type=Path, default=Path("/etc/kosmio/subsystems.conf"))
    parser.add_argument("--profiles-conf", type=Path, default=Path("/etc/kosmio/profiles.conf"))
    parser.add_argument("--bundles-conf", type=Path, default=Path("/etc/kosmio/first-install-bundles.conf"))
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="First-Run Preprovisioning-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_lb = sub.add_parser("list-bundles", help="Alle nicht in der Slim-ISO enthaltenen Nachlade-Bundles auflisten")
    p_lb.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_ib = sub.add_parser("install-bundle", help="Ein oder mehrere Nachlade-Bundles installieren & fertig konfigurieren")
    p_ib.add_argument("bundles", nargs="+", help="Bundle-IDs (z. B. vivaldi discord steam-gaming docker-desktop, oder all-proprietary / all)")
    p_ib.add_argument("--home", type=Path, default=None, help="Alternatives Benutzer-Home-Verzeichnis")
    p_ib.add_argument("--configure-only", action="store_true", help="Nur Konfigurations-Routine ohne Paket-Download ausführen")
    p_ib.add_argument("--require-online", action="store_true", help="Bei Offline-Status sauber in Retry-Queue vormerken")
    p_ib.add_argument("--simulate-offline", action="store_true", help="Offline-Retry-Queue-Verhalten deterministisch testen")
    p_ib.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")

    p_rp = sub.add_parser("retry-pending", help="Offline vorgemerkte Nachlade-Bundles jetzt fortsetzen")
    p_rp.add_argument("--home", type=Path, default=None, help="Alternatives Benutzer-Home-Verzeichnis")
    p_rp.add_argument("--configure-only", action="store_true", help="Nur Konfiguration ohne Paket-Download")
    p_rp.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")

    p_run = sub.add_parser("run", help="Alle ausgewählten Apps, Profile & Subsysteme jetzt vorprovisionieren")
    p_run.add_argument("--with-online-flatpaks", action="store_true", help="Bei Internetverbindung auch Heroic Flatpak im Hintergrund laden")
    p_run.add_argument("--with-online-bundles", action="store_true", help="Vorgemerkte Nachlade-Bundles aus first-install-bundles.conf laden & konfigurieren")

    args = parser.parse_args(argv)
    if args.gui:
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            return cmd_list_bundles(as_json=False)
        return run_gtk4_gui()
    if args.command == "list-bundles":
        return cmd_list_bundles(args.json)
    if args.command == "install-bundle":
        res = install_and_configure_bundles(
            args.bundles,
            home=args.home,
            dry_run=args.dry_run,
            skip_pkg_install=args.configure_only,
            require_online=args.require_online,
            assume_offline=args.simulate_offline,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[First-Install] Bundles verarbeitet ({res.get('status')}): {', '.join(res['bundles'])}")
            for bid, st in res["configured"].items():
                print(f"  • {bid:<20} : {st}")
        return 0
    if args.command == "retry-pending":
        pf = _pending_bundles_file(args.home)
        pending = json.loads(pf.read_text(encoding="utf-8")).get("pending", []) if pf.exists() else []
        if not pending:
            out = {"status": "empty", "bundles": [], "configured": {}}
            print(json.dumps(out, indent=2) if args.json else "[First-Install] Keine offenen Bundles in der Retry-Queue.")
            return 0
        res = install_and_configure_bundles(
            pending,
            home=args.home,
            dry_run=args.dry_run,
            skip_pkg_install=args.configure_only,
            require_online=not args.configure_only,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.json else f"[First-Install] Retry-Queue verarbeitet: {', '.join(res['bundles'])}")
        return 0
    if args.command == "run":
        return cmd_run(
            args.subsystems_conf,
            args.profiles_conf,
            args.bundles_conf,
            args.with_online_flatpaks,
            args.with_online_bundles,
            args.dry_run,
        )
    return cmd_status(args.subsystems_conf, args.profiles_conf, args.bundles_conf, getattr(args, "json", False))


if __name__ == "__main__":
    raise SystemExit(main())

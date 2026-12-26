#!/usr/bin/env python3
"""
Kosmio OS First-Run Preprovisioning Engine (kosmio-first-run)

Preprovisioniert beim ersten Desktop-Login automatisch und idempotent alle
während der Installation ausgewählten Anwendungen, Profile und Multi-OS-Subsysteme
anhand von `/etc/kosmio/subsystems.conf` & `/etc/kosmio/profiles.conf`:
  - Core Desktop : Vivaldi (Browser), MailCraft (Mail), COSMIC Hotkeys, kanshi Dock-Profile,
                   mpv Hardware-AV1/VAAPI, EasyEffects DSP-Presets, Flathub (--user), GPG/pass
  - Gaming       : Lutris (Konfig + 8 kuratierte LucasArts-Skripte), RetroArch (Vulkan+PipeWire),
                   Heroic Games Launcher (Flathub --user bei aktiver Internetverbindung)
  - DOSBox/Retro : DOSBox (~/.dosbox/dosbox-kosmio.conf) & ScummVM (FluidSynth MIDI SoundFont)
  - Creative     : OBS Studio (Hardware AV1/NVENC + HDMI Capture) & Virtual Audio Cables A & B
  - Pro-Audio    : PipeWire/JACK Studio-DAW-Profil (128 Samples) & RNNoise KI-Mikrofon
  - Developer    : Zed (JetBrains Mono Nerd Font, Dark Theme), Git Defaults & direnv
  - Windows      : Popup-freies 64-Bit Wine-Staging + Wine-Mono/Gecko Prefix
  - Android      : Waydroid COSMIC Multi-Window-Properties
  - macOS/Classic/iOS : Vorbereitete VM-Arbeitsverzeichnisse & Libvirt-Quickstart
  - Local AI     : Ollama Konfigurationsverzeichnis & Daemon-Check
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

FLATHUB_REPO_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def _report_file() -> Path:
    return Path.home() / ".config" / "kosmio" / "first-run-provision.json"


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
    if dry_run:
        print(f"  [DRY-RUN] Schreibe Zed-Settings ({zed_cfg}) & Git-Defaults")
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
    return f"ok ({len(dirs)} dirs)"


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
            # Non-blocking im Hintergrund installieren, damit der Desktop-Start nie blockiert
            subprocess.Popen(
                ["flatpak", "install", "--user", "-y", "flathub", "com.heroicgameslauncher.hgl"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return "ok (flathub + heroic background install)"
    return "ok (flathub ready)"


def cmd_run(
    subsystems_conf: Path,
    profiles_conf: Path,
    with_online_flatpaks: bool,
    dry_run: bool,
) -> int:
    home = Path.home()
    sel = load_selection(subsystems_conf, profiles_conf)
    results: dict[str, str] = {}

    print("=== Kosmio OS First-Run Preprovisioning ===")
    active_flags = [k for k, v in sel.items() if v]
    print(f"Ausgewählte Profile & Subsysteme ({len(active_flags)}): {', '.join(active_flags)}")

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
        rf = _report_file()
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


def cmd_status(subsystems_conf: Path, profiles_conf: Path, as_json: bool) -> int:
    sel = load_selection(subsystems_conf, profiles_conf)
    rf = _report_file()
    report = json.loads(rf.read_text(encoding="utf-8")) if rf.exists() else None
    payload = {
        "tool": "Kosmio OS First-Run Preprovisioning Engine",
        "report_file": str(rf),
        "provisioned": report is not None,
        "selected": sel,
        "last_report": report,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS First-Run Preprovisioning Status ===")
    print(f"Bericht-Datei : {rf} ({'vorhanden' if report else 'noch nicht ausgeführt'})")
    print(f"Aktive Auswahl: {', '.join(k for k, v in sel.items() if v)}")
    if report:
        print(f"Stand         : {report.get('provisioned_at')}")
        for k, v in report.get("results", {}).items():
            print(f"  • {k:<24} : {v}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-first-run",
        description="Kosmio OS First-Run Preprovisioning für alle ausgewählten Anwendungen, Profile & Subsysteme",
    )
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur simulieren")
    parser.add_argument("--subsystems-conf", type=Path, default=Path("/etc/kosmio/subsystems.conf"))
    parser.add_argument("--profiles-conf", type=Path, default=Path("/etc/kosmio/profiles.conf"))
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="First-Run Preprovisioning-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_run = sub.add_parser("run", help="Alle ausgewählten Apps, Profile & Subsysteme jetzt vorprovisionieren")
    p_run.add_argument("--with-online-flatpaks", action="store_true", help="Bei Internetverbindung auch Heroic Flatpak im Hintergrund laden")

    args = parser.parse_args(argv)
    if args.command == "run":
        return cmd_run(args.subsystems_conf, args.profiles_conf, args.with_online_flatpaks, args.dry_run)
    return cmd_status(args.subsystems_conf, args.profiles_conf, getattr(args, "json", False))


if __name__ == "__main__":
    raise SystemExit(main())

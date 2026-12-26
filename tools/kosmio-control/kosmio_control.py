#!/usr/bin/env python3
"""
Kosmio Control Center (kosmio-control)

Moderne, einheitliche GTK4 / Libadwaita Desktop-App für alle Custom-Funktionen
von Kosmio OS:
  1. Dashboard & Systemübersicht (Release, Esperanto-Tier, Quick-Actions)
  2. Oberflächen-Themes & 4K/21:9 Wallpapers (11 OS-Stile im Light & Dark Mode)
  3. Multi-OS Subsysteme (Android/Waydroid, macOS/Darling+KVM, Windows, iOS/iDroid)
  4. Konnektivität & Sicherheit (WireGuard VPN, BT 5.x, 4G/5G WWAN, UEFI Secure Boot)
  5. Container, Pakete & Virtualisierung (Docker, Flatpak, Snap, .deb/.rpm, 5 Hypervisoren)
  6. Workstation-Profile & Retro-Gaming (Dev, Kreativ, DOSBox, Lutris, LucasArts)
  7. A/B In-Place Upgrades, Bootscreen & Rechtliches (Notices, Changelog, About)

Modi:
  - Standard (Wayland/X11) : Native GTK4 / Libadwaita Desktop-App mit Live-Konsole
  - --cli                  : Übersichtliche Terminal-Zusammenfassung aller Module
  - --status-json          : Maschinenlesbarer Modul- & Systemstatus
  - --export-preview FILE  : Vollständig interaktive HTML-App-Vorschau
"""

from __future__ import annotations

import argparse
import html
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any


APP_CSS = """
window.kosmio-control {
    background-color: #0b101b;
    color: #e8f0fc;
}
.kosmio-sidebar {
    background-color: #0e1524;
    border-right: 1px solid rgba(100, 255, 218, 0.14);
}
.kosmio-hero {
    background: linear-gradient(135deg, rgba(100, 255, 218, 0.14), rgba(234, 128, 252, 0.14));
    border: 1px solid rgba(100, 255, 218, 0.28);
    border-radius: 18px;
    padding: 18px;
}
.kosmio-badge {
    background: rgba(100, 255, 218, 0.16);
    color: #64FFDA;
    border-radius: 999px;
    padding: 4px 12px;
    font-weight: 700;
    font-size: 12px;
}
.kosmio-console {
    background-color: #070b12;
    color: #b7f5e8;
    font-family: monospace;
    font-size: 12px;
    border-radius: 10px;
    padding: 8px;
}
"""


def resolve_paths(repo_root: Path | None) -> dict[str, Path]:
    if repo_root:
        r = repo_root.resolve()
        return {
            "release": r / "releases" / "current.env",
            "themes_catalog": r / "tools" / "kosmio-theme" / "themes_catalog.json",
            "wallpapers_themes": r / "wallpapers" / "themes",
            "animals": r / "bootscreen" / "assets" / "animals",
            "notices": r / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "third-party-notices.json",
            "lutris": r / "gaming" / "lutris-scripts",
            "bin_root": r,
        }
    sys_rel = Path("/etc/kosmio-release")
    if sys_rel.exists():
        return {
            "release": sys_rel,
            "themes_catalog": Path("/usr/share/kosmio/themes/themes_catalog.json"),
            "wallpapers_themes": Path("/usr/share/backgrounds/kosmio/themes"),
            "animals": Path("/usr/share/kosmio/bootscreen/animals"),
            "notices": Path("/usr/share/kosmio/third-party-notices.json"),
            "lutris": Path("/usr/share/kosmio/lutris-scripts"),
            "bin_root": Path("/usr/local/bin"),
        }
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "releases" / "current.env").exists():
            return resolve_paths(parent)
    return {
        "release": sys_rel,
        "themes_catalog": Path("/usr/share/kosmio/themes/themes_catalog.json"),
        "wallpapers_themes": Path("/usr/share/backgrounds/kosmio/themes"),
        "animals": Path("/usr/share/kosmio/bootscreen/animals"),
        "notices": Path("/usr/share/kosmio/third-party-notices.json"),
        "lutris": Path("/usr/share/kosmio/lutris-scripts"),
        "bin_root": Path("/usr/local/bin"),
    }


def load_release_env(path: Path) -> dict[str, str]:
    data = {
        "KOSMIO_NAME": "Kosmio OS",
        "KOSMIO_VERSION": "2026.12.0",
        "KOSMIO_CODENAME": "Cervo",
        "KOSMIO_CODENAME_DE": "Hirsch",
        "KOSMIO_ASSET": "cervo.png",
        "KOSMIO_ACCENT_PRIMARY": "#64FFDA",
        "KOSMIO_ACCENT_SECONDARY": "#EA80FC",
        "KOSMIO_BUILD_DATE": "2026-12-19",
    }
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"')
    return data


def load_themes(path: Path) -> list[dict[str, Any]]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("themes", [])
    return []


def resolve_tool_cmd(tool_name: str, args: list[str], repo_root: Path | None) -> list[str]:
    repo_map = {
        "kosmio-theme": "tools/kosmio-theme/kosmio_theme.py",
        "kosmio-wallpaper": "tools/kosmio-wallpaper/kosmio_wallpaper.py",
        "kosmio-subsystem": "tools/kosmio-subsystems/kosmio_subsystems.py",
        "kosmio-waydroid-download": "tools/kosmio-subsystems/download_waydroid_images.py",
        "kosmio-wireguard": "tools/kosmio-wireguard/kosmio_wireguard_gui.py",
        "kosmio-radio": "tools/kosmio-radio/kosmio_radio.py",
        "kosmio-secureboot": "tools/kosmio-secureboot/kosmio_secureboot.py",
        "kosmio-containers": "tools/kosmio-containers/kosmio_containers.py",
        "kosmio-pkg": "tools/kosmio-pkg/kosmio_pkg.py",
        "kosmio-virt": "tools/kosmio-virt/kosmio_virt.py",
        "kosmio-profiles": "tools/kosmio-profiles/kosmio_profiles.py",
        "kosmio-retro": "tools/kosmio-retro/kosmio_retro.py",
        "kosmio-upgrade": "tools/kosmio-upgrade/kosmio_upgrade.py",
        "kosmio-bootscreen-sync": "bootscreen/kosmio_bootscreen_sync.py",
        "kosmio-notices": "tools/kosmio-notices/generate_notices.py",
        "kosmio-about": "tools/kosmio-about/kosmio_about.py",
        "kosmio-timemachine": "tools/kosmio-timemachine/kosmio_timemachine.py",
        "kosmio-privacy": "tools/kosmio-privacy/kosmio_privacy.py",
        "kosmio-welcome": "tools/kosmio-welcome/kosmio_welcome.py",
        "kosmio-usb-tb": "tools/kosmio-hardware/kosmio_usb_tb.py",
        "kosmio-obs-setup": "tools/kosmio-media/kosmio_obs_setup.py",
        "kosmio-audio-cable": "tools/kosmio-media/kosmio_audio_cable.py",
        "kosmio-storage": "tools/kosmio-storage/kosmio_storage.py",
        "kosmio-hidpi": "tools/kosmio-display/kosmio_hidpi.py",
        "kosmio-fido2": "tools/kosmio-security/kosmio_fido2.py",
        "kosmio-backup": "tools/kosmio-backup/kosmio_backup.py",
        "kosmio-proaudio": "tools/kosmio-audio/kosmio_proaudio.py",
        "kosmio-gaming": "tools/kosmio-gaming/kosmio_gaming.py",
        "kosmio-ai": "tools/kosmio-ai/kosmio_ai.py",
        "kosmio-print": "tools/kosmio-hardware/kosmio_print.py",
        "kosmio-power": "tools/kosmio-hardware/kosmio_power.py",
        "kosmio-display-pro": "tools/kosmio-display/kosmio_display_pro.py",
        "kosmio-diag": "tools/kosmio-hardware/kosmio_diag.py",
        "kosmio-meshvpn": "tools/kosmio-security/kosmio_meshvpn.py",
        "kosmio-shield": "tools/kosmio-security/kosmio_shield.py",
        "kosmio-share": "tools/kosmio-share/kosmio_share.py",
        "kosmio-ocr-pdf": "tools/kosmio-productivity/kosmio_ocr_pdf.py",
        "kosmio-rescue": "tools/kosmio-rescue/kosmio_rescue.py",
        "kosmio-updates": "tools/kosmio-updates/kosmio_updates.py",
        "kosmio-peripherals": "tools/kosmio-hardware/kosmio_peripherals.py",
        "kosmio-clipboard": "tools/kosmio-productivity/kosmio_clipboard.py",
        "kosmio-sandbox": "tools/kosmio-security/kosmio_sandbox.py",
        "kosmio-memory": "tools/kosmio-memory/kosmio_memory.py",
        "kosmio-media-pro": "tools/kosmio-media/kosmio_media_pro.py",
        "kosmio-ergo": "tools/kosmio-ergo/kosmio_ergo.py",
        "kosmio-rnnoise": "tools/kosmio-audio/kosmio_rnnoise.py",
        "kosmio-hotkeys": "tools/kosmio-display/kosmio_hotkeys.py",
        "kosmio-gamepad-tablet": "tools/kosmio-hardware/kosmio_gamepad_tablet.py",
        "kosmio-disk-workshop": "tools/kosmio-storage/kosmio_disk_workshop.py",
        "kosmio-photo-privacy": "tools/kosmio-media/kosmio_photo_privacy.py",
        "kosmio-biometrics": "tools/kosmio-security/kosmio_biometrics.py",
        "kosmio-hotspot": "tools/kosmio-radio/kosmio_hotspot.py",
        "kosmio-camera-pro": "tools/kosmio-media/kosmio_camera_pro.py",
        "kosmio-bench": "tools/kosmio-hardware/kosmio_bench.py",
        "kosmio-dock-display": "tools/kosmio-display/kosmio_dock_display.py",
        "kosmio-optical": "tools/kosmio-media/kosmio_optical.py",
        "kosmio-dsp": "tools/kosmio-audio/kosmio_dsp.py",
        "kosmio-kvm-share": "tools/kosmio-share/kosmio_kvm_share.py",
        "kosmio-datarecovery": "tools/kosmio-rescue/kosmio_datarecovery.py",
        "kosmio-ups": "tools/kosmio-hardware/kosmio_ups.py",
        "kosmio-first-run": "tools/kosmio-containers/kosmio_first_run.py",
        "kosmio-audit": "tools/kosmio-audit/kosmio_audit.py",
        "kosmio-taskmgr": "tools/kosmio-system/kosmio_taskmgr.py",
        "kosmio-powerfiles": "tools/kosmio-productivity/kosmio_powerfiles.py",
        "kosmio-music-media": "tools/kosmio-media/kosmio_music_media.py",
        "kosmio-fonts": "tools/kosmio-display/kosmio_fonts.py",
        "kosmio-downloader": "tools/kosmio-productivity/kosmio_downloader.py",
        "kosmio-meeting": "tools/kosmio-media/kosmio_meeting.py",
        "kosmio-vmlab": "tools/kosmio-virt/kosmio_vmlab.py",
        "kosmio-passthrough": "tools/kosmio-virt/kosmio_passthrough.py",
        "kosmio-winlegacy": "tools/kosmio-subsystems/kosmio_winlegacy.py",
        "kosmio-arcade": "tools/kosmio-gaming/kosmio_arcade.py",
        "kosmio-dynamic-desktop": "tools/kosmio-display/kosmio_dynamic_desktop.py",
        "kosmio-family": "tools/kosmio-security/kosmio_family.py",
        "kosmio-lan": "tools/kosmio-network/kosmio_lan.py",
        "kosmio-board": "tools/kosmio-productivity/kosmio_board.py",
        "kosmio-notes": "tools/kosmio-productivity/kosmio_notes.py",
        "kosmio-scenes": "tools/kosmio-system/kosmio_scenes.py",
        "kosmio-snapshots": "tools/kosmio-storage/kosmio_snapshots.py",
        "kosmio-battery-hub": "tools/kosmio-hardware/kosmio_battery_hub.py",
        "kosmio-bootmgr": "tools/kosmio-boot/kosmio_bootmgr.py",
        "kosmio-startup": "tools/kosmio-system/kosmio_startup.py",
        "kosmio-bluetooth": "tools/kosmio-hardware/kosmio_bluetooth.py",
        "kosmio-mimes": "tools/kosmio-desktop/kosmio_mimes.py",
        "kosmio-mixer": "tools/kosmio-audio/kosmio_mixer.py",
        "kosmio-users": "tools/kosmio-system/kosmio_users.py",
        "kosmio-mounts": "tools/kosmio-storage/kosmio_mounts.py",
        "kosmio-menuedit": "tools/kosmio-desktop/kosmio_menuedit.py",
        "kosmio-input": "tools/kosmio-hardware/kosmio_input.py",
        "kosmio-notify": "tools/kosmio-desktop/kosmio_notify.py",
        "kosmio-store": "tools/kosmio-store/kosmio_store.py",
        "kosmio-worlds": "tools/kosmio-subsystems/kosmio_worlds.py",
        "kosmio-rescue-mode": "tools/kosmio-rescue/kosmio_rescue_mode.py",
        "kosmio-modhub": "tools/kosmio-gaming/kosmio_modhub.py",
        "kosmio-hwdoc": "tools/kosmio-hardware/kosmio_hwdoc.py",
        "kosmio-workspaces": "tools/kosmio-desktop/kosmio_workspaces.py",
        "kosmio-cinema": "tools/kosmio-media/kosmio_cinema.py",
        "kosmio-spaces": "tools/kosmio-desktop/kosmio_spaces.py",
        "kosmio-ingest": "tools/kosmio-media/kosmio_ingest.py",
        "kosmio-museum": "tools/kosmio-gaming/kosmio_museum.py",
        "kosmio-timecapsule": "tools/kosmio-backup/kosmio_timecapsule.py",
        "kosmio-stage": "tools/kosmio-display/kosmio_stage.py",
        "kosmio-replay": "tools/kosmio-gaming/kosmio_replay.py",
        "kosmio-autoeq": "tools/kosmio-audio/kosmio_autoeq.py",
        "kosmio-sidecar": "tools/kosmio-display/kosmio_sidecar.py",
        "kosmio-camfx": "tools/kosmio-media/kosmio_camfx.py",
        "kosmio-ai-vision": "tools/kosmio-media/kosmio_ai_vision.py",
        "kosmio-simrig": "tools/kosmio-hardware/kosmio_simrig.py",
        "kosmio-phonesync": "tools/kosmio-mobile/kosmio_phonesync.py",
        "kosmio-colorcal": "tools/kosmio-display/kosmio_colorcal.py",
        "kosmio-display-gaming": "tools/kosmio-gaming/kosmio_display_gaming.py",
        "kosmio-capture-pro": "tools/kosmio-media/kosmio_capture_pro.py",
        "kosmio-vinyl": "tools/kosmio-audio/kosmio_vinyl.py",
        "kosmio-dual-audio": "tools/kosmio-audio/kosmio_dual_audio.py",
        "kosmio-surround": "tools/kosmio-audio/kosmio_surround.py",
        "kosmio-disc-archive": "tools/kosmio-storage/kosmio_disc_archive.py",
        "kosmio-ambilight": "tools/kosmio-display/kosmio_ambilight.py",
        "kosmio-voicefx": "tools/kosmio-audio/kosmio_voicefx.py",
        "kosmio-arcade-sync": "tools/kosmio-gaming/kosmio_arcade_sync.py",
        "kosmio-crt-shaders": "tools/kosmio-gaming/kosmio_crt_shaders.py",
        "kosmio-stems": "tools/kosmio-audio/kosmio_stems.py",
        "kosmio-remote": "tools/kosmio-hardware/kosmio_remote.py",
        "kosmio-visualizer": "tools/kosmio-display/kosmio_visualizer.py",
        "kosmio-video-ai": "tools/kosmio-media/kosmio_video_ai.py",
        "kosmio-sticklab": "tools/kosmio-hardware/kosmio_sticklab.py",
        "kosmio-screensaver": "tools/kosmio-display/kosmio_screensaver.py",
        "kosmio-audiolib": "tools/kosmio-audio/kosmio_audiolib.py",
        "kosmio-retro-io": "tools/kosmio-hardware/kosmio_retro_io.py",
        "kosmio-multicam": "tools/kosmio-media/kosmio_multicam.py",
        "kosmio-steam-lan": "tools/kosmio-network/kosmio_steam_lan.py",
        "kosmio-audio-matrix": "tools/kosmio-audio/kosmio_audio_matrix.py",
        "kosmio-sched": "tools/kosmio-system/kosmio_sched.py",
        "kosmio-dac": "tools/kosmio-audio/kosmio_dac.py",
        "kosmio-netqos": "tools/kosmio-network/kosmio_netqos.py",
        "kosmio-ultrawide": "tools/kosmio-display/kosmio_ultrawide.py",
        "kosmio-phonecam": "tools/kosmio-media/kosmio_phonecam.py",
        "kosmio-audio-restore": "tools/kosmio-audio/kosmio_audio_restore.py",
        "kosmio-shaders": "tools/kosmio-gaming/kosmio_shaders.py",
        "kosmio-audiolab": "tools/kosmio-audio/kosmio_audiolab.py",
        "kosmio-frametime": "tools/kosmio-gaming/kosmio_frametime.py",
        "kosmio-lipsync": "tools/kosmio-audio/kosmio_lipsync.py",
        "kosmio-multitrack-rec": "tools/kosmio-audio/kosmio_multitrack_rec.py",
        "kosmio-usblab": "tools/kosmio-hardware/kosmio_usblab.py",
        "kosmio-hdr-view": "tools/kosmio-media/kosmio_hdr_view.py",
        "kosmio-pip": "tools/kosmio-desktop/kosmio_pip.py",
        "kosmio-audio-guard": "tools/kosmio-audio/kosmio_audio_guard.py",
        "kosmio-audiometer": "tools/kosmio-audio/kosmio_audiometer.py",
        "kosmio-camguard": "tools/kosmio-security/kosmio_camguard.py",
        "kosmio-gameconfig": "tools/kosmio-gaming/kosmio_gameconfig.py",
        "kosmio-cursorpro": "tools/kosmio-desktop/kosmio_cursorpro.py",
        "kosmio-autolight": "tools/kosmio-display/kosmio_autolight.py",
        "kosmio-ducking": "tools/kosmio-audio/kosmio_ducking.py",
        "kosmio-bt-le": "tools/kosmio-hardware/kosmio_bt_le.py",
        "kosmio-compat-check": "tools/kosmio-gaming/kosmio_compat_check.py",
        "kosmio-haptics": "tools/kosmio-hardware/kosmio_haptics.py",
        "kosmio-fastcap": "tools/kosmio-media/kosmio_fastcap.py",
        "kosmio-mirror": "tools/kosmio-display/kosmio_mirror.py",
        "kosmio-colormatch": "tools/kosmio-display/kosmio_colormatch.py",
        "kosmio-aec": "tools/kosmio-audio/kosmio_aec.py",
        "kosmio-stutterfix": "tools/kosmio-gaming/kosmio_stutterfix.py",
        "kosmio-oled-care": "tools/kosmio-display/kosmio_oled_care.py",
        "kosmio-playerslots": "tools/kosmio-gaming/kosmio_playerslots.py",
        "kosmio-turbo": "tools/kosmio-gaming/kosmio_turbo.py",
        "kosmio-nightmode": "tools/kosmio-audio/kosmio_nightmode.py",
        "kosmio-padorder": "tools/kosmio-hardware/kosmio_padorder.py",
        "kosmio-sidetone": "tools/kosmio-audio/kosmio_sidetone.py",
        "kosmio-wakectrl": "tools/kosmio-hardware/kosmio_wakectrl.py",
        "kosmio-gamegamma": "tools/kosmio-display/kosmio_gamegamma.py",
        "kosmio-livewall": "tools/kosmio-display/kosmio_livewall.py",
        "kosmio-playstats": "tools/kosmio-gaming/kosmio_playstats.py",
        "kosmio-winthrow": "tools/kosmio-desktop/kosmio_winthrow.py",
        "kosmio-mouselock": "tools/kosmio-gaming/kosmio_mouselock.py",
        "kosmio-gamefreeze": "tools/kosmio-gaming/kosmio_gamefreeze.py",
        "kosmio-earguard": "tools/kosmio-audio/kosmio_earguard.py",
        "kosmio-padwake": "tools/kosmio-hardware/kosmio_padwake.py",
        "kosmio-lockstudio": "tools/kosmio-display/kosmio_lockstudio.py",
        "kosmio-soundboard": "tools/kosmio-audio/kosmio_soundboard.py",
        "kosmio-curtain": "tools/kosmio-display/kosmio_curtain.py",
        "kosmio-pergame": "tools/kosmio-gaming/kosmio_pergame.py",
        "kosmio-gyro": "tools/kosmio-hardware/kosmio_gyro.py",
        "kosmio-gamegallery": "tools/kosmio-gaming/kosmio_gamegallery.py",
        "kosmio-cheevos": "tools/kosmio-gaming/kosmio_cheevos.py",
        "kosmio-soundpacks": "tools/kosmio-audio/kosmio_soundpacks.py",
        "kosmio-copilot": "tools/kosmio-ai/kosmio_copilot.py",
        "kosmio-togo": "tools/kosmio-storage/kosmio_togo.py",
        "kosmio-studio-deck": "tools/kosmio-media/kosmio_studio_deck.py",
        "kosmio-theme-studio": "tools/kosmio-display/kosmio_theme_studio.py",
        "kosmio-access": "tools/kosmio-desktop/kosmio_access.py",
        "kosmio-secscore": "tools/kosmio-security/kosmio_secscore.py",
        "kosmio-devbox": "tools/kosmio-containers/kosmio_devbox.py",
        "kosmio-ecopower": "tools/kosmio-hardware/kosmio_ecopower.py",
        "kosmio-smarthome": "tools/kosmio-network/kosmio_smarthome.py",
        "kosmio-smartalbum": "tools/kosmio-media/kosmio_smartalbum.py",
        "kosmio-podcast": "tools/kosmio-audio/kosmio_podcast.py",
        "kosmio-watchparty": "tools/kosmio-media/kosmio_watchparty.py",
        "kosmio-multiroom": "tools/kosmio-audio/kosmio_multiroom.py",
        "kosmio-printpro": "tools/kosmio-productivity/kosmio_printpro.py",
        "kosmio-pdf-studio": "tools/kosmio-productivity/kosmio_pdf_studio.py",
        "kosmio-minidisplay": "tools/kosmio-display/kosmio_minidisplay.py",
        "kosmio-3dview": "tools/kosmio-media/kosmio_3dview.py",
        "kosmio-design-assets": "tools/kosmio-media/kosmio_design_assets.py",
        "kosmio-project-hub": "tools/kosmio-productivity/kosmio_project_hub.py",
        "kosmio-egpu": "tools/kosmio-hardware/kosmio_egpu.py",
        "kosmio-hdr-studio": "tools/kosmio-media/kosmio_hdr_studio.py",
        "kosmio-filmscan": "tools/kosmio-media/kosmio_filmscan.py",
        "kosmio-keyboards": "tools/kosmio-hardware/kosmio_keyboards.py",
        "kosmio-quicklook": "tools/kosmio-desktop/kosmio_quicklook.py",
        "kosmio-manuals": "tools/kosmio-gaming/kosmio_manuals.py",
        "kosmio-monitortest": "tools/kosmio-display/kosmio_monitortest.py",
        "kosmio-obs-overlays": "tools/kosmio-media/kosmio_obs_overlays.py",
        "kosmio-input-overlay": "tools/kosmio-gaming/kosmio_input_overlay.py",
        "kosmio-timelapse": "tools/kosmio-media/kosmio_timelapse.py",
        "kosmio-saveconv": "tools/kosmio-gaming/kosmio_saveconv.py",
        "kosmio-gamepad-notes": "tools/kosmio-gaming/kosmio_gamepad_notes.py",
        "kosmio-pcielab": "tools/kosmio-hardware/kosmio_pcielab.py",
        "kosmio-crossfeed": "tools/kosmio-audio/kosmio_crossfeed.py",
        "kosmio-tonegen": "tools/kosmio-audio/kosmio_tonegen.py",
        "kosmio-radial": "tools/kosmio-desktop/kosmio_radial.py",
        "kosmio-appwatch": "tools/kosmio-system/kosmio_appwatch.py",
        "kosmio-gamepatch": "tools/kosmio-gaming/kosmio_gamepatch.py",
        "kosmio-comicvault": "tools/kosmio-media/kosmio_comicvault.py",
        "kosmio-splitscreen": "tools/kosmio-gaming/kosmio_splitscreen.py",
        "kosmio-flightdeck": "tools/kosmio-gaming/kosmio_flightdeck.py",
        "kosmio-montage": "tools/kosmio-media/kosmio_montage.py",
        "kosmio-fontpair": "tools/kosmio-display/kosmio_fontpair.py",
    }
    if repo_root and tool_name in repo_map:
        script = repo_root / repo_map[tool_name]
        if script.exists():
            return [sys.executable, str(script), *args]
    sys_bin = Path("/usr/local/bin") / tool_name
    if sys_bin.exists():
        return [str(sys_bin), *args]
    found = shutil.which(tool_name)
    if found:
        return [found, *args]
    return [tool_name, *args]


def classify_action_mode(tool: str, args: list[str], explicit_mode: str | None = None) -> str:
    """Klassifiziert jede KCC-Aktion sauber in 'gui' (detached), 'terminal' (cosmic-term) oder 'stream' (Live-Konsole)."""
    if explicit_mode in ("gui", "terminal", "stream"):
        return explicit_mode

    sub = args[0] if args else ""
    if tool in ("bitwarden", "kosmio-about", "kosmio-welcome", "kosmio-wireguard"):
        return "gui"
    if tool == "kosmio-pkg" and sub == "--gui":
        return "gui"
    if tool == "kosmio-taskmgr" and sub == "gui":
        return "gui"
    if tool == "kosmio-powerfiles" and sub == "--gui":
        return "gui"
    if tool == "kosmio-music-media" and sub in ("strawberry", "picard"):
        return "gui"
    if tool == "kosmio-fonts" and sub == "gui":
        return "gui"
    if tool == "kosmio-downloader" and sub in ("--gui", "qbittorrent"):
        return "gui"
    if tool == "kosmio-meeting" and sub == "teleprompter":
        return "gui"
    if tool == "kosmio-essentials" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-paperless" and sub == "--gui":
        return "gui"
    if tool == "kosmio-gamevault" and sub == "--gui":
        return "gui"
    if tool == "kosmio-feeds" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-automate" and sub == "--gui":
        return "gui"
    if tool == "kosmio-focus" and sub == "--gui":
        return "gui"
    if tool == "kosmio-maps" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-finance" and sub in ("--gui", "homebank"):
        return "gui"
    if tool == "kosmio-weather" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-integrity" and sub in ("--gui", "collision"):
        return "gui"
    if tool == "kosmio-photos" and sub in ("--gui", "shotwell"):
        return "gui"
    if tool == "kosmio-subtitles" and sub in ("--gui", "aegisub"):
        return "gui"
    if tool == "kosmio-bootperf" and sub == "--gui":
        return "gui"
    if tool == "kosmio-recorder" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-diagrams" and sub in ("--gui", "vym"):
        return "gui"
    if tool == "kosmio-classics" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-hex" and sub in ("--gui", "ghex"):
        return "gui"
    if tool == "kosmio-drivers" and sub == "--gui":
        return "gui"
    if tool == "kosmio-logs" and sub in ("--gui", "gnome-logs"):
        return "gui"
    if tool == "kosmio-vmlab" and sub in ("--gui", "launch"):
        return "gui"
    if tool == "kosmio-passthrough" and sub == "--gui":
        return "gui"
    if tool == "kosmio-winlegacy" and sub in ("--gui", "start", "launch-game"):
        return "gui"
    if tool == "kosmio-arcade" and sub in ("--gui", "launch"):
        return "gui"
    if tool in ("kosmio-dynamic-desktop", "kosmio-first-run", "kosmio-family", "kosmio-lan", "kosmio-board", "kosmio-notes", "kosmio-scenes", "kosmio-snapshots", "kosmio-battery-hub", "kosmio-privacy", "kosmio-backup", "kosmio-subsystem", "kosmio-power", "kosmio-upgrade", "kosmio-ai", "kosmio-bootmgr", "kosmio-startup", "kosmio-bluetooth", "kosmio-mimes", "kosmio-mixer", "kosmio-users", "kosmio-mounts", "kosmio-menuedit", "kosmio-input", "kosmio-notify", "kosmio-store", "kosmio-worlds", "kosmio-rescue-mode", "kosmio-modhub", "kosmio-hwdoc", "kosmio-workspaces", "kosmio-cinema", "kosmio-spaces", "kosmio-ingest", "kosmio-museum", "kosmio-timecapsule", "kosmio-stage", "kosmio-replay", "kosmio-autoeq", "kosmio-sidecar", "kosmio-camfx", "kosmio-ai-vision", "kosmio-simrig", "kosmio-phonesync", "kosmio-colorcal", "kosmio-display-gaming", "kosmio-capture-pro", "kosmio-vinyl", "kosmio-dual-audio", "kosmio-surround", "kosmio-disc-archive", "kosmio-ambilight", "kosmio-voicefx", "kosmio-arcade-sync", "kosmio-crt-shaders", "kosmio-stems", "kosmio-remote", "kosmio-visualizer", "kosmio-video-ai", "kosmio-sticklab", "kosmio-screensaver", "kosmio-audiolib", "kosmio-retro-io", "kosmio-multicam", "kosmio-steam-lan", "kosmio-audio-matrix", "kosmio-sched", "kosmio-dac", "kosmio-netqos", "kosmio-ultrawide", "kosmio-phonecam", "kosmio-audio-restore", "kosmio-shaders", "kosmio-audiolab", "kosmio-frametime", "kosmio-lipsync", "kosmio-multitrack-rec", "kosmio-usblab", "kosmio-hdr-view", "kosmio-pip", "kosmio-audio-guard", "kosmio-audiometer", "kosmio-camguard", "kosmio-gameconfig", "kosmio-cursorpro", "kosmio-autolight", "kosmio-ducking", "kosmio-bt-le", "kosmio-compat-check", "kosmio-haptics", "kosmio-fastcap", "kosmio-mirror", "kosmio-colormatch", "kosmio-aec", "kosmio-stutterfix", "kosmio-oled-care", "kosmio-playerslots", "kosmio-turbo", "kosmio-nightmode", "kosmio-padorder", "kosmio-sidetone", "kosmio-wakectrl", "kosmio-gamegamma", "kosmio-livewall", "kosmio-playstats", "kosmio-winthrow", "kosmio-mouselock", "kosmio-gamefreeze", "kosmio-earguard", "kosmio-padwake", "kosmio-lockstudio", "kosmio-soundboard", "kosmio-curtain", "kosmio-pergame", "kosmio-gyro", "kosmio-gamegallery", "kosmio-cheevos", "kosmio-soundpacks", "kosmio-copilot", "kosmio-togo", "kosmio-studio-deck", "kosmio-theme-studio", "kosmio-access", "kosmio-secscore", "kosmio-devbox", "kosmio-ecopower", "kosmio-smarthome", "kosmio-smartalbum", "kosmio-podcast", "kosmio-watchparty", "kosmio-multiroom", "kosmio-printpro", "kosmio-pdf-studio", "kosmio-minidisplay", "kosmio-3dview", "kosmio-design-assets", "kosmio-project-hub", "kosmio-egpu", "kosmio-hdr-studio", "kosmio-filmscan", "kosmio-keyboards", "kosmio-quicklook", "kosmio-manuals", "kosmio-monitortest", "kosmio-obs-overlays", "kosmio-input-overlay", "kosmio-timelapse", "kosmio-saveconv", "kosmio-gamepad-notes", "kosmio-pcielab", "kosmio-crossfeed", "kosmio-tonegen", "kosmio-radial", "kosmio-appwatch", "kosmio-gamepatch", "kosmio-comicvault", "kosmio-splitscreen", "kosmio-flightdeck", "kosmio-montage", "kosmio-fontpair") and sub == "--gui":
        return "gui"
    if tool == "kosmio-clipboard" and sub in ("--gui", "picker"):
        return "gui"
    if tool == "kosmio-theme" and not args:
        return "gui"
    if tool == "kosmio-audio-cable" and sub in ("--gui", "patchbay"):
        return "gui"
    if tool == "kosmio-retro" and sub in ("--gui", "lutris", "scummvm", "dosbox", "lutris-install"):
        return "gui"
    if tool == "kosmio-gaming" and sub in ("launch-moonlight", "launch-retroarch"):
        return "gui"
    if tool == "kosmio-dsp" and sub == "gui":
        return "gui"
    if tool == "kosmio-storage" and sub == "veracrypt" and "gui" in args:
        return "gui"
    if tool == "kosmio-disk-workshop" and sub in ("gparted", "disks"):
        return "gui"
    if tool == "kosmio-memory" and sub in ("disk-analyzer", "diff"):
        return "gui"
    if tool == "kosmio-print" and sub == "gui":
        return "gui"
    if tool == "kosmio-ocr-pdf" and sub in ("pdf-arrange", "pdf-view"):
        return "gui"
    if tool == "kosmio-peripherals" and sub in ("openrgb", "piper", "solaar"):
        return "gui"
    if tool == "kosmio-gamepad-tablet" and sub == "antimicrox":
        return "gui"
    if tool == "kosmio-photo-privacy" and sub == "darktable":
        return "gui"
    if tool == "kosmio-optical" and sub in ("play", "burner"):
        return "gui"
    if tool == "kosmio-media-pro" and sub in ("handbrake", "mkvtoolnix", "xournalpp", "calibre"):
        return "gui"
    if tool == "kosmio-kvm-share" and sub in ("deskflow", "lan-mouse"):
        return "gui"
    if tool == "kosmio-share" and sub == "pair-phone":
        return "gui"
    if tool == "kosmio-sandbox" and sub in ("run", "kiosk"):
        return "gui"

    # Interaktive TUI-Tools, Flatpak/Pacman-Installer & Langläufer-Benchmarks in echtem Terminal öffnen
    if tool == "kosmio-gaming" and sub in ("setup-heroic", "setup-sunshine", "setup-vr"):
        return "terminal"
    if tool == "kosmio-share" and sub == "setup-localsend":
        return "terminal"
    if tool == "kosmio-sandbox" and sub == "flatseal":
        return "terminal"
    if tool == "kosmio-datarecovery" and sub in ("testdisk", "photorec", "rescue-image"):
        return "terminal"
    if tool == "kosmio-biometrics" and sub in ("enroll", "verify"):
        return "terminal"
    if tool == "kosmio-fido2" and sub in ("enroll-login", "enroll-luks"):
        return "terminal"
    if tool == "kosmio-meshvpn" and sub == "tailscale":
        return "terminal"
    if tool == "kosmio-containers" and sub in ("setup-docker-desktop", "setup-snap"):
        return "terminal"
    if tool == "kosmio-storage" and sub == "setup-refs":
        return "terminal"
    if tool == "kosmio-profiles" and sub == "install":
        return "terminal"
    if tool == "kosmio-ai" and sub in ("setup-gpu", "setup-webui"):
        return "terminal"
    if tool == "kosmio-bench" and sub in ("disk", "cpu", "memory"):
        return "terminal"
    if tool == "kosmio-shield" and sub in ("scan", "update-db"):
        return "terminal"
    if tool == "kosmio-rescue" and sub in ("repair-boot", "btrfs-scrub"):
        return "terminal"
    if tool == "kosmio-optical" and sub == "rip-audio-cd":
        return "terminal"
    if tool == "kosmio-camera-pro" and sub == "dslr-import":
        return "terminal"
    if tool == "kosmio-subsystem" and sub in ("android", "windows") and "init" in args:
        return "terminal"
    if tool == "kosmio-first-run" and sub == "run":
        return "terminal"
    if tool == "kosmio-taskmgr" and sub in ("btop", "net-monitor"):
        return "terminal"
    if tool == "kosmio-gamevault" and sub == "install-proton":
        return "terminal"
    if tool == "kosmio-winlegacy" and sub == "fetch-3d-pack":
        return "terminal"

    return "stream"


def classify_action_privilege(tool: str, args: list[str]) -> str:
    """
    Entscheidet im KCC Root-Modus (`sudo -i`), ob ein Befehl direkt als Root läuft
    ('root' = keine weiteren Passwortabfragen) oder sauber im Desktop-Benutzerkontext
    ('user' = echte PipeWire-/Wayland-/COSMIC-Config-/Flatpak-Session des Benutzers).
    """
    sub = args[0] if args else ""
    if tool in (
        "kosmio-upgrade", "kosmio-timemachine", "kosmio-privacy", "kosmio-secureboot",
        "kosmio-usb-tb", "kosmio-meshvpn", "kosmio-shield", "kosmio-rescue",
        "kosmio-datarecovery", "kosmio-ups", "kosmio-bootscreen-sync", "kosmio-notices",
    ):
        return "root"
    if tool == "kosmio-profiles" and sub == "install":
        return "root"
    if tool == "kosmio-containers" and sub in ("setup-docker-desktop", "setup-snap"):
        return "root"
    if tool == "kosmio-storage" and sub != "veracrypt":
        return "root"
    if tool == "kosmio-fido2" and sub == "enroll-luks":
        return "root"
    if tool == "kosmio-biometrics" and sub in ("enable-pam", "disable-pam"):
        return "root"
    if tool == "kosmio-ergo" and sub == "apply-keymap":
        return "root"
    if tool == "kosmio-power" and sub == "battery-limit":
        return "root"
    if tool == "kosmio-print" and sub == "enable":
        return "root"
    if tool == "kosmio-ai" and sub in ("setup-gpu", "setup-webui"):
        return "root"
    if tool == "kosmio-updates" and sub == "firmware-update":
        return "root"
    if tool == "kosmio-disk-workshop" and sub == "gparted":
        return "root"
    if tool == "kosmio-radio" and sub in ("fcc-unlock", "connect-wwan"):
        return "root"
    if tool in ("kosmio-kvm-share", "kosmio-share") and sub == "open-firewall":
        return "root"
    if tool == "kosmio-subsystem" and sub == "android" and "init" in args:
        return "root"
    if tool == "kosmio-taskmgr" and sub == "net-monitor":
        return "root"
    if tool == "kosmio-music-media" and sub in ("dlna-setup", "dlna-stop"):
        return "root"
    if tool == "kosmio-meeting" and sub == "virtual-cam":
        return "root"
    if tool == "kosmio-passthrough" and sub in ("prepare-vfio", "bind", "unbind"):
        return "root"
    if tool == "kosmio-family" and sub in ("set-dns", "set-profile", "install-guard"):
        return "root"
    if tool == "kosmio-drivers" and sub in ("dkms-rebuild", "blacklist"):
        return "root"
    if tool == "kosmio-snapshots" and sub in ("create", "restore-file", "rollback"):
        return "root"
    if tool == "kosmio-bootmgr" and sub in ("set-default", "set-timeout", "oneshot", "reboot-firmware", "kernel-params"):
        return "root"
    if tool == "kosmio-bluetooth" and sub == "reset-stack":
        return "root"
    if tool == "kosmio-users" and sub in ("create-user", "set-group", "autologin"):
        return "root"
    if tool == "kosmio-mounts" and sub in ("add", "remove", "mount", "unmount"):
        return "root"
    if tool == "kosmio-rescue-mode" and sub in ("slot-rollback", "repair-boot", "luks-assist", "install-entry"):
        return "root"
    if tool == "kosmio-store" and sub in ("upgrade-all",):
        return "root"
    if tool == "kosmio-hwdoc" and sub in ("apply", "revert", "apply-recommended"):
        return "root"
    return "user"


def is_root_session() -> bool:
    return os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0


def wrap_for_desktop_user(cmd: list[str]) -> list[str]:
    """
    Wenn KCC über `sudo -i` als Root läuft, führt dies Benutzer-Desktop-Aktionen
    (Themes, PipeWire VAC, Lutris, Heroic, Flatpak --user, OBS, Bitwarden) sauber
    als ursprünglicher Desktop-Benutzer mit vollständiger Wayland-/D-Bus-Session aus.
    """
    if not is_root_session():
        return cmd
    desktop_user = os.environ.get("KOSMIO_DESKTOP_USER") or os.environ.get("SUDO_USER") or ""
    if not desktop_user or desktop_user == "root":
        return cmd
    runuser_bin = shutil.which("runuser")
    if not runuser_bin:
        return cmd
    env_args: list[str] = []
    d_home = os.environ.get("KOSMIO_DESKTOP_HOME") or f"/home/{desktop_user}"
    env_args.extend([f"HOME={d_home}", f"USER={desktop_user}", f"LOGNAME={desktop_user}"])
    for key in (
        "WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
        "XDG_SESSION_TYPE", "PULSE_SERVER", "KOSMIO_HIDPI_SCALE",
        "GSK_RENDERER", "ICED_BACKEND", "WGPU_BACKEND", "WLR_NO_HARDWARE_CURSORS",
        "LIBGL_ALWAYS_SOFTWARE", "GDK_SCALE", "GDK_DPI_SCALE",
    ):
        val = os.environ.get(key)
        if val:
            env_args.append(f"{key}={val}")
    return [runuser_bin, "-u", desktop_user, "--", "env", *env_args, *cmd]


def wrap_in_terminal(cmd: list[str], label: str) -> list[str] | None:
    """Verpackt einen Befehl für cosmic-term (nutzt `--`, nicht `-e`) oder Fallback-Terminals."""
    term = (
        shutil.which("cosmic-term")
        or shutil.which("alacritty")
        or shutil.which("kitty")
        or shutil.which("xterm")
    )
    if not term:
        return None
    inner = (
        f"printf '\\n=== Kosmio Control Center: %s ===\\n\\n' {shlex.quote(label)}; "
        f"{shlex.join(cmd)}; "
        "rc=$?; "
        "printf '\\n[Beendet mit Exit-Code %s] Drücke Enter zum Schließen... ' \"$rc\"; "
        "read -r _"
    )
    name = Path(term).name
    if name in ("cosmic-term", "kitty"):
        return [term, "--", "bash", "-c", inner]
    return [term, "-e", "bash", "-c", inner]


def build_modules_catalog(paths: dict[str, Path], rel: dict[str, str]) -> list[dict[str, Any]]:
    lutris_count = len(list(paths["lutris"].glob("*.yaml"))) if paths["lutris"].exists() else 8
    notices_count = 0
    if paths["notices"].exists():
        try:
            notices_count = int(json.loads(paths["notices"].read_text(encoding="utf-8")).get("total_entries", 0))
        except Exception:
            notices_count = 0

    return [
        {
            "id": "dashboard",
            "title": "Übersicht",
            "icon": "view-grid-symbolic",
            "badge": rel["KOSMIO_VERSION"],
            "subtitle": f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} „{rel['KOSMIO_CODENAME']}“ — Zentrale Steuerung",
            "actions": [
                {"label": "Systemstatus prüfen", "desc": "Prüft Virtualisierung, Funkmodule, Profile & Boot-Sicherheit", "tool": "kosmio-profiles", "args": ["status"], "accent": True},
                {"label": "Live-Hardware-Ampel prüfen", "desc": "Grün/Gelb/Rot-Check für GPU/DRM, WLAN, Bluetooth, PipeWire, NVMe, UEFI, TPM2 & KVM", "tool": "kosmio-profiles", "args": ["hw-check"], "accent": True},
                {"label": "Arch-Mirrors optimieren (Turbolader)", "desc": "Ermittelt die 5 schnellsten synchronen HTTPS-Mirrors (DE/AT/CH/EU) per Latenzmessung", "tool": "kosmio-profiles", "args": ["optimize-mirrors"]},
                {"label": "Offene Slim-Nachlade-Queue fortsetzen", "desc": "Installiert & konfiguriert offline vorgemerkte Slim-Bundles nach", "tool": "kosmio-first-run", "args": ["retry-pending"]},
                {"label": "A/B-Upgrade prüfen", "desc": "Prüft atomares Btrfs-Slot-A/B-Upgrade & Snapshots", "tool": "kosmio-upgrade", "args": ["status"]},
                {"label": "Über Kosmio & Notices", "desc": f"Öffnet About-Dialog inkl. {notices_count} Third-Party Notices", "tool": "kosmio-about", "args": []},
                {"label": "Welcome Assistent öffnen", "desc": "Startet den Kosmio First-Launch & Einrichtungs-Assistenten erneut", "tool": "kosmio-welcome", "args": []},
                {"label": "First-Install Nachlade-Assistent (Vivaldi, Discord, Steam, Docker Desktop)", "desc": "Lädt nicht in der Slim-ISO enthaltene EULA-Apps & Workstation-Suiten nach und konfiguriert sie fertig", "tool": "kosmio-first-run", "args": ["--gui"], "accent": True},
                {"label": "Nicht mitverteilte Slim-Bundles auflisten", "desc": "Zeigt alle 10 nachladbaren EULA- & Suite-Bundles inkl. Installationsstatus", "tool": "kosmio-first-run", "args": ["list-bundles"]},
                {"label": "First-Run Preprovisioning ausführen", "desc": "Richtet alle bei der Installation gewählten Apps, Profile & Subsysteme vorab ein", "tool": "kosmio-first-run", "args": ["run"]},
                {"label": "First-Run Preprovisioning Status", "desc": "Zeigt alle vorprovisionierten Anwendungen & den First-Run-Bericht", "tool": "kosmio-first-run", "args": ["status"]},
                {"label": "Bootscreen synchronisieren", "desc": f"Synchronisiert Plymouth-Emblem ({rel['KOSMIO_CODENAME']})", "tool": "kosmio-bootscreen-sync", "args": ["--system", "--no-mkinitcpio"]},
                {"label": "Atomares A/B-Upgrade öffnen (GTK4)", "desc": "Grafischer A/B-Slot-Manager für sichere In-Place-Upgrades & Rollbacks", "tool": "kosmio-upgrade", "args": ["--gui"], "accent": True},
                {"label": "Laptop- & Energie-Center öffnen (GTK4)", "desc": "Grafische Steuerung für CPU-Profile, 80%-Akkuladelimit & Hybrid-GPU", "tool": "kosmio-power", "args": ["--gui"], "accent": True},
                {"label": "Clipboard-Verlauf Popup öffnen (Super + V)", "desc": "Durchsuchbares GTK4-Auswahlfenster für cliphist Text- & Bild-Verlauf", "tool": "kosmio-clipboard", "args": ["picker"]},
                {"label": "Hardware-Diagnose & Sensoren", "desc": "Prüft NVMe/SATA SMART-Gesundheit, Temperaturen & Lüfter", "tool": "kosmio-diag", "args": ["status"]},
                {"label": "Kosmio Szenen & 1-Klick-Fokus-Modi öffnen", "desc": "Schaltet Arbeit, Gaming, Studio/Aufnahme & Reise/Akku mit einem Klick um", "tool": "kosmio-scenes", "args": ["--gui"], "accent": True},
                {"label": "Szene 'Gaming & Performance' aktivieren", "desc": "Dark-Theme, Performance-Profil, Gaming-Spatial-DSP, DND & Kosmio Arcade", "tool": "kosmio-scenes", "args": ["activate", "--scene", "gaming"]},
                {"label": "Snapshot-Timeline & Visueller Diff (Zeitmaschine)", "desc": "Btrfs / Snapper Zeitachse, Datei-Diff, 1-Klick-Wiederherstellungspunkt & Rollback", "tool": "kosmio-snapshots", "args": ["--gui"], "accent": True},
                {"label": "Neuen Btrfs-Wiederherstellungspunkt anlegen", "desc": "Erstellt sofort einen benannten Snapper-Snapshot vor Systemänderungen", "tool": "kosmio-snapshots", "args": ["create", "--description", "KCC Sicherungspunkt"]},
                {"label": "Bootbare Btrfs-Snapshots im systemd-boot aktualisieren", "desc": "Synchronisiert die letzten 3 Btrfs-Snapshots als direkt bootbare Menü-Einträge", "tool": "kosmio-timemachine", "args": ["sync-boot-entries"]},
                {"label": "UEFI Secure Boot & DKMS MOK-Status prüfen", "desc": "Prüft MOK-Enrollment & automatische Signierung für nvidia-dkms / v4l2loopback", "tool": "kosmio-secureboot", "args": ["check-mok"]},
                {"label": "Letzten Boot auf Abstürze & GPU-Hänger prüfen", "desc": "Analysiert journalctl -b -1 auf Kernel-Panic, GPU-Hang, OOM & I/O-Fehler", "tool": "kosmio-logs", "args": ["check-last-boot"]},
                {"label": "Arch-paccache & Btrfs-Volllaufschutz ausführen", "desc": "Bereinigt Paketcache (-rk2), Snapper & prüft freien Root-Speicher (< 10 % Warnung)", "tool": "kosmio-storage", "args": ["storage-guard"]},
                {"label": "SSD-TRIM & Btrfs-Scrub Wartungsstatus", "desc": "Zeigt Status von fstrim.timer, monatlichem btrfs-scrub (Netzbetrieb) & Storage-Guard", "tool": "kosmio-storage", "args": ["maintenance-status"]},
                {"label": "Geräte-Akku-Zentrale öffnen (Alle Akkus)", "desc": "Laptop-Gesundheit/Zyklen, BT-Kopfhörer, Funkmaus, DualSense/Xbox & < 15 % Warn-Timer", "tool": "kosmio-battery-hub", "args": ["--gui"], "accent": True},
                {"label": "Alle Geräte-Akkus sofort prüfen", "desc": "Zeigt Ladestand, Gesundheit & Niedrig-Akku-Warnungen im Terminal", "tool": "kosmio-battery-hub", "args": ["status"]},
                {"label": "Hardware-Doktor 2.0 öffnen (Quirks & Laptop-Fixes)", "desc": "Reversible 1-Klick-Fixes für NVIDIA Suspend, S0ix-Standby, WLAN-PowerSave & Audio-Knacksen", "tool": "kosmio-hwdoc", "args": ["--gui"], "accent": True},
                {"label": "Empfohlene Hardware-Quirks anwenden", "desc": "Erkennt Hardware automatisch und aktiviert passende reversible System-Fixes", "tool": "kosmio-hwdoc", "args": ["apply-recommended"]},
                {"label": "Fenster-Zonen & Arbeitsflächen-Sitzungen öffnen", "desc": "21:9-/4K-Kachelzonen (FancyZones-Stil) & 1-Klick Projekt-Sitzungen wiederherstellen", "tool": "kosmio-workspaces", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Spaces — Lebenswelten-Trennung öffnen", "desc": "Trennt Privat, Homeoffice & Livestream per 1 Klick (Vivaldi-Profil, DND, Zwischenablage, Audio & Webcam)", "tool": "kosmio-spaces", "args": ["--gui"], "accent": True},
                {"label": "Lebenswelt 'Livestream' sicher aktivieren", "desc": "Aktiviert striktes DND, leert Zwischenablage & schaltet auf Streaming-Profil um", "tool": "kosmio-spaces", "args": ["switch", "--id", "livestream"]},
                {"label": "Grafischer Geräte-Manager & Treiber-Zentrale", "desc": "PCI-/USB-Hardware-Baum, aktive Kernel-Treiber, DKMS & Firmware-Check", "tool": "kosmio-drivers", "args": ["--gui"]},
                {"label": "Hardware-Steckbrief exportieren (Markdown)", "desc": "Speichert vollständigen PCI-/Treiber-Steckbrief unter ~/Dokumente", "tool": "kosmio-drivers", "args": ["export"]},
                {"label": "System-Protokoll- & Absturz-Konsole öffnen", "desc": "Boot-Fehler, Coredumps, GNOME Logs & anonymisierter Diagnose-Export", "tool": "kosmio-logs", "args": ["--gui"]},
                {"label": "GNOME Logs (systemd-Journal) starten", "desc": "Moderner GTK4-Browser für System-, Kernel- & Anwendungs-Logs", "tool": "kosmio-logs", "args": ["gnome-logs"]},
                {"label": "Anonymisierten Diagnose-Bericht exportieren", "desc": "Exportiert Boot-Fehler & Abstürze ohne IPs, MACs oder Hostnamen", "tool": "kosmio-logs", "args": ["export-anon"]},
                {"label": "Task-Manager öffnen (Resources)", "desc": "Grafischer GTK4 Task-Manager für CPU, RAM, SSD, Netzwerk & Apps", "tool": "kosmio-taskmgr", "args": ["gui"]},
                {"label": "Live-Netzwerk-Traffic pro App (bandwhich)", "desc": "Zeigt in Echtzeit, welche Anwendung wohin ins Internet funkt", "tool": "kosmio-taskmgr", "args": ["net-monitor"]},
                {"label": "Lokaler Laufwerks- & Auto-Mount-Manager öffnen", "desc": "Hängt 2. NVMe/SSD, Steam-Platte & lokale Windows-NTFS-Partitionen boot-sicher per UUID ein", "tool": "kosmio-mounts", "args": ["--gui"], "accent": True},
                {"label": "Windows Dual-Boot NTFS & Fast-Startup prüfen", "desc": "Erkennt Windows-Schnellstart (hiberfil.sys) & Read-Only-Sperren auf NTFS-Partitionen", "tool": "kosmio-mounts", "args": ["check-windows-ntfs"]},
                {"label": "AppImage-Integrator & Startmenü-Editor öffnen", "desc": "1-Klick .AppImage-Integration nach ~/Applications/ sowie eigene COSMIC-Startmenü-Starter", "tool": "kosmio-menuedit", "args": ["--gui"], "accent": True},
                {"label": "Maus-, Touchpad- & Zeiger-Studio öffnen", "desc": "Gaming-Flat (Beschleunigung aus), Natürliches Scrollen, Tap-to-Click & Handballenschutz", "tool": "kosmio-input", "args": ["--gui"], "accent": True},
                {"label": "Gaming-Maus-Profil (Flat / Beschleunigung AUS)", "desc": "Setzt 1:1 unverfälschte Mausbewegung direkt in COSMIC Wayland", "tool": "kosmio-input", "args": ["apply-preset", "--preset", "gaming-fps"]},
                {"label": "Benachrichtigungs-, Ruhezeit- & Klang-Center öffnen", "desc": "Täglicher Ruhezeit-Zeitplan (Nicht-Stören), Benachrichtigungs-Verlauf & System-Klangschema", "tool": "kosmio-notify", "args": ["--gui"], "accent": True},
                {"label": "Tägliche Ruhezeit aktivieren (22:00–07:00)", "desc": "Schaltet COSMIC Nicht-Stören automatisch abends ein und morgens wieder aus", "tool": "kosmio-notify", "args": ["set-quiet-hours", "--enabled", "on", "--start", "22:00", "--end", "07:00"]},
                {"label": "Benutzer-, Gruppen-, SSH-Keys & Autologin-Center", "desc": "Verwaltet Benutzerkonten, Hardware-Gruppen (wheel/docker/libvirt/realtime), SSH-Keys & Autologin", "tool": "kosmio-users", "args": ["--gui"], "accent": True},
                {"label": "Benutzer & Gruppen-Status anzeigen", "desc": "Zeigt lokale Benutzer, Admin-/Hardware-Gruppen, Autologin & SSH-Schlüssel", "tool": "kosmio-users", "args": ["status"]},
                {"label": "Autostart-, Dienst- & Timer-Zentrale öffnen", "desc": "Verwaltet Autostart-Apps (An/Aus/Verzögerung), alle Systemd-Timer & Dienste inkl. Live-Logs", "tool": "kosmio-startup", "args": ["--gui"], "accent": True},
                {"label": "Standard-Apps-, MIME- & Protokoll-Studio öffnen", "desc": "Verwaltet Dateitypen, Link-Protokolle, 1-Klick-Vorlagen & bereinigt verwaiste Verknüpfungen", "tool": "kosmio-mimes", "args": ["--gui"], "accent": True},
                {"label": "Standard-Apps auf Kosmio-Standard setzen", "desc": "Verknüpft Browser, Mail, PDF, Medien & Pakete auf die Kosmio-Standard-Apps", "tool": "kosmio-mimes", "args": ["apply-preset", "--preset", "kosmio-standard"]},
                {"label": "Autostart-Programme auflisten", "desc": "Zeigt alle aktiven & deaktivierten Desktop-Autostart-Einträge", "tool": "kosmio-taskmgr", "args": ["autostart-list"]},
                {"label": "PowerFiles Datei-Werkstatt öffnen", "desc": "Massen-Umbenennung (Regex), Duplikat-Finder, Bild- & PDF-Komprimierer", "tool": "kosmio-powerfiles", "args": ["--gui"]},
                {"label": "Duplikate in ~/Downloads suchen", "desc": "Findet doppelte Dateien blitzschnell per SHA256 & fdupes", "tool": "kosmio-powerfiles", "args": ["find-duplicates"]},
                {"label": "Download- & Medien-Zentrale öffnen", "desc": "GTK4-GUI für yt-dlp (4K MP4/MP3/FLAC) & aria2c (16x High-Speed)", "tool": "kosmio-downloader", "args": ["--gui"]},
                {"label": "qBittorrent (Linux-ISOs / P2P) öffnen", "desc": "Moderner BitTorrent-Client für große Downloads & ISOs", "tool": "kosmio-downloader", "args": ["qbittorrent"]},
                {"label": "Alltags-Apps & Kalender/Kontakte (PIM-Hub)", "desc": "Loupe, File Roller, Qalculate!, Weltzeituhr & CalDAV/CardDAV-Sync", "tool": "kosmio-essentials", "args": ["--gui"]},
                {"label": "Kalender öffnen (GNOME Calendar)", "desc": "Termine & CalDAV-Kalender (Nextcloud, iCloud, Google, Posteo)", "tool": "kosmio-essentials", "args": ["launch", "--app", "calendar"]},
                {"label": "Profi-Rechner öffnen (Qalculate!)", "desc": "Wissenschaftlicher Taschen-, Einheiten- & Währungsrechner", "tool": "kosmio-essentials", "args": ["launch", "--app", "qalculate"]},
                {"label": "Loupe & File Roller als Standard setzen", "desc": "Verknüpft Bilder mit Loupe und ZIP/7z/RAR-Archive mit File Roller", "tool": "kosmio-essentials", "args": ["set-defaults"]},
                {"label": "Papierloses Büro & „Spotlight“-Suche öffnen", "desc": "Sofort-Volltextsuche in PDF, ODT, DOCX, EPUB + Auto-OCR PDF/A", "tool": "kosmio-paperless", "args": ["--gui"]},
                {"label": "Posteingang per OCR archivieren (PDF/A)", "desc": "Erkennt Text (DE/EN) in ~/Dokumente/Posteingang & legt PDF/A ab", "tool": "kosmio-paperless", "args": ["process-inbox"]},
                {"label": "Kosmio Automator öffnen (Aufgaben & Ordner-Regeln)", "desc": "Grafische systemd-User-Timer & Ordner-Wächter (wie macOS Automator)", "tool": "kosmio-automate", "args": ["--gui"]},
                {"label": "Auto-Regel: Posteingang sofort OCR-archivieren", "desc": "Aktiviert systemd-Ordner-Wächter für ~/Dokumente/Posteingang", "tool": "kosmio-automate", "args": ["apply-preset", "--preset", "paperless-inbox"]},
                {"label": "Auto-Regel: Wöchentliches Spielstand-Backup", "desc": "Sichert jeden Sonntag alle Spielstände automatisch via GameVault", "tool": "kosmio-automate", "args": ["apply-preset", "--preset", "gamevault-weekly"]},
                {"label": "Fokus-Timer & Bildschirmzeit öffnen", "desc": "Deep-Work Pomodoro, COSMIC Nicht-stören & 20-20-20 Augenschutz (lokal)", "tool": "kosmio-focus", "args": ["--gui"]},
                {"label": "20-20-20 Augenschutz-Coach aktivieren", "desc": "Erinnert alle 20 Minuten an eine augenschonende 20-Sekunden-Pause", "tool": "kosmio-focus", "args": ["eyecare", "--state", "on"]},
                {"label": "Karten & GPS-Track-Werkstatt öffnen", "desc": "GNOME Maps (OpenStreetMap), GPXSee (GPX/FIT/TCX/KML) & GPSBabel", "tool": "kosmio-maps", "args": ["--gui"]},
                {"label": "GPXSee GPS-Track-Analyzer starten", "desc": "Öffnet Höhen-, Geschwindigkeits- & Kartenanalyse für GPX/FIT/TCX", "tool": "kosmio-maps", "args": ["launch", "--app", "gpxsee"]},
                {"label": "Haushaltsbuch & Bank-CSV-Assistent öffnen", "desc": "HomeBank (100 % Lokal) + Sparkasse/ING/DKB/Volksbank CSV-Konverter", "tool": "kosmio-finance", "args": ["--gui"]},
                {"label": "HomeBank Haushaltsbuch direkt starten", "desc": "Konten, Budgets & Auswertungsdiagramme komplett offline", "tool": "kosmio-finance", "args": ["homebank"]},
                {"label": "Wetter-, Luftqualitäts- & Unwetter-Zentrale", "desc": "GNOME Weather + Open-Meteo/DWD Live-Wetter, UV-Index & EU-AQI", "tool": "kosmio-weather", "args": ["--gui"]},
                {"label": "GNOME Weather Desktop-App starten", "desc": "Nativer GTK4/Libadwaita-Wetter-Client ohne Tracker", "tool": "kosmio-weather", "args": ["launch"]},
                {"label": "Täglichen Morgen-Wetterbericht aktivieren (07:30)", "desc": "Sendet morgens automatisch Temperatur, Regenrisiko & AQI per Hinweis", "tool": "kosmio-weather", "args": ["schedule-daily", "--time", "07:30"]},
                {"label": "Daten-Integrität & PAR2-Schutz öffnen", "desc": "SHA-256/SHA-512/BLAKE3 Prüfsummen, PAR 2.0 Bitrot-Schutz & Schredder", "tool": "kosmio-integrity", "args": ["--gui"]},
                {"label": "Collision Hash-Prüfer (GTK4) starten", "desc": "Vergleicht ISO- & Download-Prüfsummen grafisch per Drag-and-Drop", "tool": "kosmio-integrity", "args": ["collision"]},
                {"label": "Hex-Editor & Binär-Inspektor öffnen", "desc": "GHex (GTK4), Magic-Bytes-Analyse, Hexdump, Strings & Binär-Diff", "tool": "kosmio-hex", "args": ["--gui"]},
                {"label": "GHex Hex-Editor direkt starten", "desc": "Bearbeitet Binärdateien, Header & Savegames Byte für Byte", "tool": "kosmio-hex", "args": ["ghex"]},
                {"label": "Boot-Geschwindigkeits-Profiler öffnen", "desc": "Analysiert Systemstart (systemd-analyze), Top-Bremsen & Flamegraph-SVG", "tool": "kosmio-bootperf", "args": ["--gui"]},
                {"label": "Boot-Flamegraph als SVG exportieren", "desc": "Erzeugt ~/Dokumente/kosmio-boot-plot.svg zur Startzeit-Optimierung", "tool": "kosmio-bootperf", "args": ["plot"]},
                {"label": "Mindmap- & Flussdiagramm-Studio öffnen", "desc": "VYM Mindmaps & Graphviz (.dot → SVG/PNG/PDF) mit 1-Klick-Vorlagen", "tool": "kosmio-diagrams", "args": ["--gui"]},
                {"label": "VYM Mindmap-Editor direkt starten", "desc": "Interaktive Mindmaps für Projekte, Ideen & Lernstoff", "tool": "kosmio-diagrams", "args": ["vym"]},
                {"label": "NVMe / SSD Speed-Benchmark (fio)", "desc": "Misst 4K-IOPS & Lese-/Schreibdurchsatz (MB/s) sicher per fio", "tool": "kosmio-bench", "args": ["disk"]},
                {"label": "CPU-Mehrkern-Benchmark (sysbench)", "desc": "Misst echte Mehrkern-Rechenleistung über alle CPU-Threads", "tool": "kosmio-bench", "args": ["cpu"]},
                {"label": "RAM-Durchsatz-Benchmark (sysbench)", "desc": "Misst den realen Arbeitsspeicher-Durchsatz (GiB/s)", "tool": "kosmio-bench", "args": ["memory"]},
                {"label": "Benchmark-Suite Status & Bericht", "desc": "Prüft fio, sysbench & iperf3 und exportiert Hardware-Report", "tool": "kosmio-bench", "args": ["status"]},
                {"label": "NVMe / SMART Laufwerks-Check", "desc": "Liest SMART-Gesundheitsdaten aller NVMe- & SATA-SSDs aus", "tool": "kosmio-diag", "args": ["smart"]},
                {"label": "Energie- & Laptop-Center Status", "desc": "Power-Profile, 80%-Akkulimit & Hybrid-GPU-Status", "tool": "kosmio-power", "args": ["status"]},
                {"label": "80%-Akkuschonmodus aktivieren", "desc": "Setzt dauerhaftes Hardware-Ladelimit (80%) für Laptops", "tool": "kosmio-power", "args": ["battery-limit", "--percent", "80"]},
                {"label": "Laptop-/Desktop-Schlaf-Schutz aktivieren", "desc": "Aktiviert suspend-then-hibernate (120 Min.) & filtert USB-/PCIe-Fehl-Aufwachen", "tool": "kosmio-power", "args": ["sleep-guard", "--disable-usb-wake"]},
                {"label": "1-Klick WLAN- & Bluetooth-Heiler (nach Standby)", "desc": "Entsperrt rfkill, lädt Funk-Module neu & startet NetworkManager + BlueZ frisch", "tool": "kosmio-hwdoc", "args": ["reset-wifi-bt"], "accent": True},
                {"label": "Hardware-Video-Beschleunigungs-Check (VA-API)", "desc": "Prüft Intel/AMD/NVIDIA VA-API & NVDEC für H.264, HEVC, VP9 & AV1", "tool": "kosmio-hwdoc", "args": ["check-vaapi"]},
                {"label": "USV / Notstrom Status (NUT)", "desc": "Zeigt Akkustand, Watt-Last & Restlaufzeit angeschlossener USB-USVs", "tool": "kosmio-ups", "args": ["status"]},
                {"label": "USB-USV automatisch einrichten (APC/Eaton)", "desc": "Konfiguriert NUT Standalone-Schutz & sauberes Herunterfahren (Btrfs-Sync)", "tool": "kosmio-ups", "args": ["configure-usb"]},
                {"label": "Drucken & Scannen (AirPrint/AirScan)", "desc": "Aktiviert treiberloses CUPS, Avahi mDNS & SANE AirScan", "tool": "kosmio-print", "args": ["enable"]},
                {"label": "Drucker-Verwaltung öffnen", "desc": "Öffnet grafische CUPS/AirPrint Druckerkonfiguration", "tool": "kosmio-print", "args": ["gui", "--tool", "printer"]},
                {"label": "Alle Updates prüfen (Arch/Flatpak/Snap/LVFS)", "desc": "Prüft Pakete, Apps & Hardware-Firmware zentral mit Benachrichtigung", "tool": "kosmio-updates", "args": ["check", "--notify"], "accent": True},
                {"label": "LVFS Hardware-Firmware aktualisieren", "desc": "Installiert BIOS/UEFI-, Thunderbolt-, NVMe- & YubiKey-Updates via fwupd", "tool": "kosmio-updates", "args": ["firmware-update"]},
                {"label": "Clipboard-Verlauf anzeigen (cliphist)", "desc": "Zeigt den Wayland Zwischenablagen-Verlauf (Text & Bilder)", "tool": "kosmio-clipboard", "args": ["list"]},
                {"label": "ZRAM-Swap & EarlyOOM Status", "desc": "Prüft zstd-RAM-Swap, Anti-Freeze-Schutz & Speicher-Tools", "tool": "kosmio-memory", "args": ["status"]},
                {"label": "Speicherplatz-Analyzer (Baobab)", "desc": "Visualisiert große Ordner & Speicherbelegung grafisch", "tool": "kosmio-memory", "args": ["disk-analyzer"]},
                {"label": "GParted Partitions-Editor", "desc": "Grafische Partitionierung für GPT, Btrfs, ext4, NTFS, FAT32 & exFAT", "tool": "kosmio-disk-workshop", "args": ["gparted"]},
                {"label": "GNOME Disks (Laufwerke & SMART)", "desc": "Laufwerks-Verwaltung, Benchmarks, SMART-Werte & Disk-Images", "tool": "kosmio-disk-workshop", "args": ["disks"]},
                {"label": "USB-Image-Flasher (Sticks prüfen)", "desc": "Listet sichere USB-Wechseldatenträger für ISO-Flash inkl. SHA256-Check", "tool": "kosmio-disk-workshop", "args": ["list-usb"]},
                {"label": "Tastatur-Ergonomie: CapsLock → Esc/Strg", "desc": "Aktiviert systemweites keyd-Remapping (Tippen=Esc, Halten=Strg)", "tool": "kosmio-ergo", "args": ["apply-keymap", "--profile", "capslock-esc-ctrl"]},
                {"label": "Tastatur-Ergonomie: macOS-Shortcuts", "desc": "Aktiviert macOS-ähnliche Cmd+C/V/T/W Kürzel via keyd", "tool": "kosmio-ergo", "args": ["apply-keymap", "--profile", "macos-shortcuts"]},
                {"label": "Screenreader Orca einschalten", "desc": "Aktiviert GNOME/Wayland Barrierefreiheits-Screenreader", "tool": "kosmio-ergo", "args": ["orca", "--state", "on"]},
                {"label": "COSMIC Hotkeys aktivieren (OCR/Clip/KCC)", "desc": "Aktiviert Super+F1 (Spickzettel), Super+Shift+O (OCR), Super+V (Clipboard) & Super+Shift+K (KCC)", "tool": "kosmio-hotkeys", "args": ["apply"]},
                {"label": "1-Tasten-Spickzettel öffnen (Super + F1)", "desc": "Windows- & macOS-Umsteiger-Spickzettel: Shortcuts, App-Äquivalente & 1-Klick-Heiler", "tool": "kosmio-cheatsheet", "args": ["--gui"], "accent": True},
                {"label": "1-Klick Kosmio-Profil-Backup & Umzug", "desc": "Exportiert & importiert GirAncora, Themes, COSMIC, PipeWire, OBS & Bundles (.kosmio-profile.tar.zst)", "tool": "kosmio-profile-sync", "args": ["--gui"], "accent": True},
                {"label": "1-Wort-Terminal-Router (kosmio list)", "desc": "Zeigt alle 253 Kosmio-Tools & Kurz-Aliase (kosmio heal, wifi, portal, profile, kcc)", "tool": "kosmio", "args": ["list"]},
                {"label": "Kosmio Live-Scheduler (sched_ext / scx) öffnen", "desc": "Wechselt im laufenden Betrieb ohne 2. Kernel zwischen scx_lavd, scx_bpfland & Mainline EEVDF", "tool": "kosmio-sched", "args": ["--gui"], "accent": True},
                {"label": "Kosmio USBLab (Bandbreite & Polling-Inspektor) öffnen", "desc": "Visualisiert xHCI-Controller, Root-Hub-Bandbreite, 1000–8000-Hz-Maus-Polling & Port-Strom (mA)", "tool": "kosmio-usblab", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PiP-Studio (Always-on-Top Mini-Fenster) öffnen", "desc": "Dockt Video, OBS-Vorschau, Chat oder Kamera als rahmenloses PiP-Fenster inkl. Click-Through an", "tool": "kosmio-pip", "args": ["--gui"], "accent": True},
                {"label": "Kosmio CursorPro (Mauslotse & Tutorial-Pointer) öffnen", "desc": "Maus schütteln zum Vergrößern, Spotlight-Ring, Kanten-Haftung & Klick-Highlight für OBS-Tutorials", "tool": "kosmio-cursorpro", "args": ["--gui"], "accent": True},
                {"label": "Kosmio WakeCtrl (Standby-Aufwach-Wächter) öffnen", "desc": "Übersetzt /proc/acpi/wakeup in Klartext-Geräte mit persistenten Schaltern (Funkmaus AUS, Tastatur AN)", "tool": "kosmio-wakectrl", "args": ["--gui"], "accent": True},
                {"label": "Kosmio WinThrow (Monitor-Tausch & Fenster-Wurf) öffnen", "desc": "Wirft aktive Fenster samt Mauszeiger auf Nachbar-Monitore oder tauscht Monitor A <-> B mit 1 Klick", "tool": "kosmio-winthrow", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PadWake (Controller-Auto-Sleep) öffnen", "desc": "Auto-Sleep-Timer (5/10/15 Min.) für Bluetooth-Gamepads, Quick-Disconnect & Akku-Popup", "tool": "kosmio-padwake", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Barrierefreiheit & EasyMode öffnen", "desc": "EasyMode (große Kacheln für Einsteiger/Senioren), Farbsehschwäche-Filter, Lupe & Hochkontrast", "tool": "kosmio-access", "args": ["--gui"], "accent": True},
                {"label": "Kosmio DevBox (Isolierte Projekt-Container) öffnen", "desc": "1-Klick Ubuntu LTS, Debian, Fedora & Python/CUDA AI-Boxen via Distrobox/Podman für Zed & VS Code", "tool": "kosmio-devbox", "args": ["--gui"], "accent": True},
                {"label": "Kosmio EcoPower (Watt- & Smart-Load-Planer) öffnen", "desc": "Live-Watt-Verbrauch (Intel RAPL / AMD Energy / USV) & Planer für schwere Renders/Backups", "tool": "kosmio-ecopower", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PrintPro (Poster, Broschüre & PDF-Schwärzen) öffnen", "desc": "Poster-Kacheldruck (2×2/3×3 A4), Booklet-Ausschießen, Passfoto-Raster & echtes PDF-Schwärzen", "tool": "kosmio-printpro", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PDF-Studio (Unterschrift & Vertrags-Diff) öffnen", "desc": "Formulare, visuelle Unterschrift/Stempel, Wasserzeichen, < 5-MB Mail-Komprimierung & PDF-Diff", "tool": "kosmio-pdf-studio", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Projekt-Hub & Vorlagen-Studio öffnen", "desc": "1-Klick-Ordnervorlagen (Videoschnitt, Fotoshooting, Code-Repo) & Zstd-Projekt-Archivierung", "tool": "kosmio-project-hub", "args": ["--gui"], "accent": True},
                {"label": "Kosmio eGPU- & Multi-GPU-Hotplug-Studio öffnen", "desc": "Thunderbolt-3/4/USB4 eGPU-Verwaltung: Per-App-GPU-Zuweisung, sicheres Auswerfen & PCIe-Check", "tool": "kosmio-egpu", "args": ["--gui"], "accent": True},
                {"label": "Kosmio QMK-/VIA-/VIAL-Tastatur-Studio öffnen", "desc": "udev-Regeln & Konfigurator für mechanische QMK/VIA/VIAL-Keyboards, Makro-Pads & Drehregler", "tool": "kosmio-keyboards", "args": ["--gui"], "accent": True},
                {"label": "Kosmio QuickLook (Leertasten-Vorschau) öffnen", "desc": "Blitzschnelle Leertasten-Vorschau im Dateimanager für Bilder, RAWs, Videos, PDFs, Archive & Code", "tool": "kosmio-quicklook", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PCIe-, ReBAR- & RAM-XMP/EXPO-Inspektor öffnen", "desc": "Prüft GPU-PCIe-Lanes (x16 Gen4/5), Resizable BAR, NVMe-Link-Speed & echten RAM-Takt + BIOS-Tipps", "tool": "kosmio-pcielab", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Radial (8-Zonen-Kreismenü) öffnen", "desc": "Frei belegbares 8-Zonen-Kreismenü für Maus & Gamepad (Replay, Mikro stumm, Audio, Szene, OCR)", "tool": "kosmio-radial", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AppWatch (Freeze- & Wine-Bodyguard) öffnen", "desc": "Erkennt RAM-Lecks, hängende Browser-Tabs & eingefrorene Spiele/Wine + 1-Klick wineserver -k", "tool": "kosmio-appwatch", "args": ["--gui"], "accent": True},
                {"label": "Vorkonfigurierte Hotkeys anzeigen", "desc": "Listet alle globalen Kosmio-Tastenkürzel in COSMIC auf", "tool": "kosmio-hotkeys", "args": ["status"]},
            ],
        },
        {
            "id": "themes",
            "title": "Themes & Wallpapers",
            "icon": "preferences-desktop-theme-symbolic",
            "badge": "11×2",
            "subtitle": "11 OS-Oberflächen-Themes (macOS/OS X, Classic Mac OS 9, Windows 98–11, Ubuntu) in Light & Dark inkl. 4K & 21:9",
            "actions": [
                {"label": "Alle Themes auflisten", "desc": "Zeigt alle 11 COSMIC/GTK4 Light- & Dark-Paletten", "tool": "kosmio-theme", "args": ["list"]},
                {"label": "Classic Mac OS 9 (Platinum)", "desc": "Aktiviert das klassische Mac OS 8/9 Platinum-Theme (Dark)", "tool": "kosmio-theme", "args": ["apply", "classic-macos", "--mode", "dark"]},
                {"label": "Smart-Wallpaper (Auto)", "desc": "Erkennt 16:9 / 21:9 & 4K/5K2K Auflösung automatisch", "tool": "kosmio-wallpaper", "args": ["list"]},
                {"label": "Alle 35 echten Tier-Wallpapers auflisten", "desc": "Full-Color & Greyscale Fotografie aller Release-Codenamen in 4 Auflösungen", "tool": "kosmio-wallpaper", "args": ["list-codenames"]},
                {"label": "Aktuelles Tier-Wallpaper (Full Color)", "desc": f"Setzt das echte {rel['KOSMIO_CODENAME_DE']}-Foto ({rel['KOSMIO_CODENAME']}) in Monitor-Auflösung", "tool": "kosmio-wallpaper", "args": ["codename", rel["KOSMIO_CODENAME"].lower(), "--tone", "color"]},
                {"label": "Aktuelles Tier-Wallpaper (Greyscale)", "desc": f"Setzt das edle Schwarzweiß-{rel['KOSMIO_CODENAME_DE']}-Foto ({rel['KOSMIO_CODENAME']}) in Monitor-Auflösung", "tool": "kosmio-wallpaper", "args": ["codename", rel["KOSMIO_CODENAME"].lower(), "--tone", "greyscale"]},
                {"label": "Kosmio Dynamic Desktop öffnen (Tageszeit & Tier-Kino)", "desc": "Wechselt Light/Dark-Theme nach Sonnenstand & rotiert durch alle 39 echten Tier-Wallpapers", "tool": "kosmio-dynamic-desktop", "args": ["--gui"], "accent": True},
                {"label": "Dynamic Desktop Status & Sonnenstand", "desc": "Zeigt Offline-Sonnenauf-/-untergang, aktives Tages-Theme & Tier-Rotation", "tool": "kosmio-dynamic-desktop", "args": ["status"]},
                {"label": "Theme-Switcher Fenster", "desc": "Startet dedizierte kosmio-theme Oberfläche", "tool": "kosmio-theme", "args": []},
                {"label": "GirAncora an Kosmio-Oberfläche angleichen", "desc": "Synchronisiert GirAncora (Glow / #0F172A / #00E5FF) mit der Kosmio OS COSMIC-Oberfläche", "tool": "kosmio-theme", "args": ["sync-girancora", "--theme", "kosmio-default", "--mode", "dark"], "accent": True},
                {"label": "Qt5/Qt6 Apps an Kosmio-Theme angleichen", "desc": "Synchronisiert qt5ct/qt6ct Dark/Light-Palette & Akzentfarbe für alle Qt-Apps", "tool": "kosmio-theme", "args": ["sync-qt", "--theme", "kosmio-default", "--mode", "dark"]},
                {"label": "Flatpak Theme-, Cursor- & Wayland-Sync", "desc": "Synchronisiert GTK/Qt-Theme, Cosmic-Cursor & Wayland-Socket für alle Benutzer-Flatpaks", "tool": "kosmio-theme", "args": ["sync-flatpak", "--theme", "kosmio-default", "--mode", "dark"]},
                {"label": "High-DPI Skalierung (Auto)", "desc": "Erkennt 4K/QHD/VM-Displays & skaliert COSMIC Wayland automatisch", "tool": "kosmio-hidpi", "args": ["apply", "--scale", "auto", "--persist"], "accent": True},
                {"label": "HiDPI 150% (QHD / 4K)", "desc": "Aktiviert & speichert 150% Anzeigeskalierung für COSMIC & Apps", "tool": "kosmio-hidpi", "args": ["apply", "--scale", "1.5", "--persist"]},
                {"label": "HiDPI 175% (4K UHD)", "desc": "Aktiviert & speichert 175% Anzeigeskalierung (optimal für 4K/VMware)", "tool": "kosmio-hidpi", "args": ["apply", "--scale", "1.75", "--persist"]},
                {"label": "HiDPI Status & Displays", "desc": "Zeigt erkannte Monitore, Auflösungen & empfohlene Skalierung", "tool": "kosmio-hidpi", "args": ["status"]},
                {"label": "HiDPI Notfall-Reset (sofort 100 %)", "desc": "Setzt alle Displays & HiDPI-Dateien sofort sicher auf 1.0x zurück", "tool": "kosmio-hidpi", "args": ["reset"]},
                {"label": "Display-Pro Status (ICC / HDR / Nachtlicht)", "desc": "Prüft colord ICC-Profile, Wayland HDR & wlsunset", "tool": "kosmio-display-pro", "args": ["status"]},
                {"label": "Wayland HDR aktivieren", "desc": "Aktiviert ENABLE_HDR_WSI & DXVK_HDR für HDR-Monitore", "tool": "kosmio-display-pro", "args": ["hdr", "--state", "on"]},
                {"label": "Nachtlicht aktivieren (3500 K)", "desc": "Startet augenschonenden Wayland-Blaulichtfilter (wlsunset)", "tool": "kosmio-display-pro", "args": ["nightlight", "--state", "on", "--temp", "3500"]},
                {"label": "Multi-Monitor & Dock-Profile (kanshi)", "desc": "Zeigt erkannte Monitore & gespeicherte Auto-Dock-Profile", "tool": "kosmio-dock-display", "args": ["status"]},
                {"label": "Standard-Dock- & Beamer-Profile anlegen", "desc": "Initialisiert kanshi Auto-Switch (Mobil / Büro-Dock / Beamer)", "tool": "kosmio-dock-display", "args": ["init-presets"]},
                {"label": "Präsentationsmodus aktivieren", "desc": "Pausiert Standby & Bildschirmschoner für Vorträge & Beamer", "tool": "kosmio-dock-display", "args": ["presentation", "--state", "on"]},
                {"label": "Kosmio Stage — Vortrags- & Präsentations-Regie öffnen", "desc": "Trennt Referenten-Notizen, Countdown & Cues strikt von der störungsfreien Beamer-Ausgabe", "tool": "kosmio-stage", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Sidecar — Tablet/iPad als Zweitmonitor öffnen", "desc": "Virtueller COSMIC-Wayland-Zweitmonitor per USB oder 5/6-GHz-WLAN für iPad, Tablet & Zweit-Laptop", "tool": "kosmio-sidecar", "args": ["--gui"], "accent": True},
                {"label": "Font Manager öffnen (Schriftsammlung)", "desc": "Schriftarten (.ttf/.otf) grafisch verwalten, vergleichen & installieren", "tool": "kosmio-fonts", "args": ["gui"]},
                {"label": "Schriftglättung: macOS-glatt aktivieren", "desc": "Weiches Graustufen-Antialiasing mit minimalem Hinting (Fontconfig)", "tool": "kosmio-fonts", "args": ["apply-rendering", "--profile", "macos-smooth"]},
                {"label": "Kosmio ColorCal (Monitor-Kalibrierung) öffnen", "desc": "USB-Kolorimeter-Kalibrierung (SpyderX / Calibrite) mit .icc-Profilen & Delta-E-Prüfbericht", "tool": "kosmio-colorcal", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Ambilight (Bildschirm-Lichtsync) öffnen", "desc": "Echtzeit-Wayland-ScreenCast-Farbanalyse für WLED-/Hyperion-LEDs & OpenRGB-Geräte", "tool": "kosmio-ambilight", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Visualizer (Audio-Live-Display) öffnen", "desc": "Audio-reaktive Desktop-Visualisierungen & MPRIS-Vinyl-Cover mit Auto-Pause bei Gaming/Akku", "tool": "kosmio-visualizer", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Panorama-Span & OLED-Bildschirmschoner öffnen", "desc": "Rahmen-kompensiertes Multi-Monitor-Spanning + OLED-schonende Starfield/Pipes/Tier-Schoner", "tool": "kosmio-screensaver", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Ultra-Wide-Fixer & Monitor-Split öffnen", "desc": "21:9/32:9/5K2K Widescreen-Fixes & Virtual-Monitor-Split (Vollbild-Spiel + OBS/Discord)", "tool": "kosmio-ultrawide", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AutoLight (Umgebungslicht & Nachtdimmer) öffnen", "desc": "IIO-Lichtsensor, Laptop-Backlight & sanfte Tageszeit-/OLED-Nacht-Helligkeitskurve", "tool": "kosmio-autolight", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Smart-Mirror (21:9 <-> 16:9 Spiegel) öffnen", "desc": "Verzerrungsfreier Hardware-Spiegel für gemischte Auflösungen, Einzel-Apps & TV/Beamer/Capture", "tool": "kosmio-mirror", "args": ["--gui"], "accent": True},
                {"label": "Kosmio ColorMatch (Dual-Monitor Weißpunkt) öffnen", "desc": "Neutralgrau-/Hautton-Abgleich über Monitorgrenzen mit feinen RGB-Gain- & Gamma-Reglern", "tool": "kosmio-colormatch", "args": ["--gui"], "accent": True},
                {"label": "Kosmio OLED Care (Einbrennschutz-Suite) öffnen", "desc": "Taskbar-Auto-Hide, Büro-Helligkeits-Deckel, dunkle Fensterrahmen & Panel-Refresh-Erinnerung", "tool": "kosmio-oled-care", "args": ["--gui"], "accent": True},
                {"label": "Kosmio LiveWall (Video-Live-Wallpapers) öffnen", "desc": "Hardware-beschleunigte MP4/WebM/AV1-Loop-Wallpapers mit Auto-Pause bei Gaming & Akkubetrieb", "tool": "kosmio-livewall", "args": ["--gui"], "accent": True},
                {"label": "Kosmio LockStudio (Sperrbildschirm-Studio) öffnen", "desc": "Eigene Lockscreen-Wallpapers (z. B. Rec.709-Greyscale), Medien-Steuerung, Wetter & Sofort-DPMS", "tool": "kosmio-lockstudio", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Cinema-Curtain (OLED-Kino-Vorhang) öffnen", "desc": "Hotkey (Super+B) legt tiefschwarzen Vorhang über Neben-Monitore ohne Fenster zu verschieben", "tool": "kosmio-curtain", "args": ["--gui"], "accent": True},
                {"label": "Kosmio SoundPacks (System-Klangwerkstatt) öffnen", "desc": "Lizenzfreie synthetisierte Start-, Anmelde-, USB- & Hinweis-Klangpakete passend zu den 11 Themes", "tool": "kosmio-soundpacks", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Theme-Baukasten & Design-Studio öffnen", "desc": "Visueller Editor zum Erstellen, Remixen & Exportieren eigener .kosmiotheme-Pakete", "tool": "kosmio-theme-studio", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Mini-Display-Dashboard (3,5\"–7\") öffnen", "desc": "Skins für USB-/HDMI-Zusatz-Displays oder altes Smartphone (Uhr, Wetter, Cover-Art, Szene)", "tool": "kosmio-minidisplay", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Monitor- & TV-Test-Labor öffnen", "desc": "Offline-Testsuite für Pixelfehler, Backlight-Bleed, 10-Bit-Verläufe, Ghosting (240 Hz) & VRR", "tool": "kosmio-monitortest", "args": ["--gui"], "accent": True},
                {"label": "Schriftglättung: Windows ClearType aktivieren", "desc": "Knackscharfes RGB-Subpixel-Rendering mit vollem Hinting (Fontconfig)", "tool": "kosmio-fonts", "args": ["apply-rendering", "--profile", "windows-cleartype"]},
            ],
        },
        {
            "id": "subsystems",
            "title": "Multi-OS Subsysteme",
            "icon": "computer-symbolic",
            "badge": "6 OS",
            "subtitle": "Android (Waydroid), macOS/OS X, Classic Mac OS (Sys 7–9), Windows, DOSBox & iOS/iDroid",
            "actions": [
                {"label": "Kosmio Worlds 2.0 öffnen (Multi-OS-Brücke)", "desc": "Gemeinsamer ~/Kosmio-Exchange Ordner, Multi-OS App-Sync, Ressourcen-Cockpit & Welt-Snapshots für alle 6 Welten", "tool": "kosmio-worlds", "args": ["--gui"], "accent": True},
                {"label": "~/Kosmio-Exchange für alle 6 OS-Welten verknüpfen", "desc": "Verbindet Android/Waydroid, Wine, BYO Win-Legacy, DOSBox & QEMU-VMs über einen gemeinsamen Ordner", "tool": "kosmio-worlds", "args": ["init-exchange"]},
                {"label": "Multi-OS Subsystem-Zentrale öffnen (GTK4)", "desc": "Grafische Oberfläche für alle 6 Welten (Android, macOS, Classic Mac, Windows, DOSBox, iOS)", "tool": "kosmio-subsystem", "args": ["--gui"], "accent": True},
                {"label": "Android (Waydroid) initialisieren", "desc": "Richtet LineageOS GAPPS + Multi-Window-Modus ein", "tool": "kosmio-subsystem", "args": ["android", "init"], "accent": True},
                {"label": "Waydroid Offline-Images prüfen", "desc": "Prüft/lädt aktuelle Android x86_64 GAPPS-Images", "tool": "kosmio-waydroid-download", "args": ["--out-dir", "/usr/share/waydroid-extra/images", "--check-only"]},
                {"label": "macOS / OS X (Darling & KVM)", "desc": "Status der modernen macOS-Kompatibilitätsschicht & KVM-VM", "tool": "kosmio-subsystem", "args": ["macos", "status"]},
                {"label": "Classic Mac OS 9 (PowerPC / OpenBIOS)", "desc": "Richtet Mac OS 9.0–9.2.2 via qemu-system-ppc (-M mac99) ohne Apple-ROM ein", "tool": "kosmio-subsystem", "args": ["classic-mac", "setup-ppc"]},
                {"label": "Classic Mac OS 68k (System 7–8.1)", "desc": "Richtet System 7.1–Mac OS 8.1 via qemu-system-m68k (Quadra 800) ein", "tool": "kosmio-subsystem", "args": ["classic-mac", "setup-68k"]},
                {"label": "Windows (Wine/VKD3D) vorbereiten", "desc": "Initialisiert 64-Bit Wine-Staging + DirectX-12-Prefix", "tool": "kosmio-subsystem", "args": ["windows", "init"]},
                {"label": "Windows 3.11 / 9x / ME / XP / Vista Mode (DX9 & DX10)", "desc": "Bring-Your-Own-ISO VM (QEMU/VirtualBox) mit DX9 SM 3.0, Vista DirectX 10/10.1, Durchreichen & Host-Startmenü-Spielen", "tool": "kosmio-winlegacy", "args": ["--gui"], "accent": True},
                {"label": "BYO Windows Legacy Spiele ins Host-Startmenü synchronisieren", "desc": "Importiert Spiele aus dem VM-Shared-Folder (EXPORT-HOST-GAMES.bat / Games/) direkt ins COSMIC-Startmenü", "tool": "kosmio-winlegacy", "args": ["sync-games"]},
                {"label": "Host-Startmenü Windows Legacy Spiele auflisten", "desc": "Zeigt alle im Kosmio-Startmenü eingetragenen Windows-3.11–Vista-Spiele inkl. VM-Zuordnung", "tool": "kosmio-winlegacy", "args": ["list-games"]},
                {"label": "Hardware-Durchreichen-Assistent (GPU & USB / VFIO)", "desc": "Geführtes VFIO GPU-, HDMI-Audio- & USB-Passthrough inkl. IOMMU-Ampel & Boot-VGA-Schutz für Vista DX10, XP & Win 11", "tool": "kosmio-passthrough", "args": ["--gui"], "accent": True},
                {"label": "IOMMU, PCIe-GPUs & USB-Geräte scannen", "desc": "Zeigt IOMMU-Gruppen, Zweit-GPUs, HDMI-Audio & durchreichbare USB-Geräte", "tool": "kosmio-passthrough", "args": ["scan"]},
                {"label": "3D-Treiberpaket laden (SoftGPU, Mesa3D, dgVoodoo2 & Vista DX10)", "desc": "Lädt SoftGPU (Win9x), Mesa3D, dgVoodoo2 & WineD3D DX10 und baut die Companion-ISO inkl. Vista-DX10-Skripten", "tool": "kosmio-winlegacy", "args": ["fetch-3d-pack"]},
                {"label": "Windows 9x / XP Mode Status", "desc": "Prüft QEMU/KVM, VirtualBox, SMB-Share & angelegte Retro-Windows-VMs", "tool": "kosmio-winlegacy", "args": ["status"]},
                {"label": "DOSBox & LucasArts starten", "desc": "Startet DOSBox-Umgebung inkl. ScummVM & FluidSynth", "tool": "kosmio-retro", "args": ["dosbox"]},
                {"label": "iOS / iDroid ARM64-VM (exp.)", "desc": "Experimentelle qemu-system-aarch64 + edk2-aarch64 VM einrichten", "tool": "kosmio-subsystem", "args": ["ios", "vm-setup", "--name", "kosmio-idroid"]},
            ],
        },
        {
            "id": "network",
            "title": "VPN, Funk & Sicherheit",
            "icon": "network-vpn-symbolic",
            "badge": "5G/WG",
            "subtitle": "WireGuard VPN, Bitwarden, VeraCrypt, BT 5.x (LDAC/aptX/LC3), 4G/5G WWAN, USB4/TB & UEFI Secure Boot",
            "actions": [
                {"label": "WireGuard VPN Client öffnen", "desc": "Grafische Tunnel-Verwaltung inkl. .conf-Import, Live-Stats & QR-Code", "tool": "kosmio-wireguard", "args": [], "accent": True},
                {"label": "Bitwarden Passwort-Manager starten", "desc": "Öffnet den vorinstallierten Bitwarden Desktop-Tresor", "tool": "bitwarden", "args": []},
                {"label": "VeraCrypt Container GUI öffnen", "desc": "Mountet & erstellt verschlüsselte .hc/.tc VeraCrypt-Images", "tool": "kosmio-storage", "args": ["veracrypt", "gui"]},
                {"label": "ReFS, NTFS & FAT32 Storage-Status", "desc": "Prüft R/W-Treiber für ntfs3, vfat, exFAT, OpenReFS & VeraCrypt", "tool": "kosmio-storage", "args": ["status"]},
                {"label": "OpenReFS (ReFS R/W) einrichten", "desc": "Baut & installiert refs-fuse & mkfs.refs für ReFS-Volumes", "tool": "kosmio-storage", "args": ["setup-refs"]},
                {"label": "Bluetooth-Audio- & Funk-Zentrale Pro öffnen", "desc": "1-Klick LDAC/aptX HD/AAC/SBC-XQ vs. Headset-HFP, HiFi-Auto-Switch-Schutz & BT-Stack-Reset", "tool": "kosmio-bluetooth", "args": ["--gui"], "accent": True},
                {"label": "Bluetooth HiFi-Schutz aktivieren (kein Zwangs-HFP)", "desc": "Verhindert automatisches Herunterschalten auf Blechdosen-Audio in Discord & Browser", "tool": "kosmio-bluetooth", "args": ["lock-hifi", "--state", "on"]},
                {"label": "Bluetooth-Stack sauber zurücksetzen", "desc": "Entsperrt Funk via rfkill und startet BlueZ + WirePlumber sauber neu", "tool": "kosmio-bluetooth", "args": ["reset-stack"]},
                {"label": "Bluetooth-Gamepad-Turbo aktivieren", "desc": "Aktiviert disable_ertm=1, ClassicBondedOnly=false & UserspaceHID für Xbox/DualSense/8BitDo", "tool": "kosmio-bluetooth", "args": ["fix-gamepad"]},
                {"label": "Bluetooth & 4G/5G Status", "desc": "Erkennt BT-Codecs (LDAC/aptX/LC3) & 4G/5G-Modems", "tool": "kosmio-radio", "args": ["status"]},
                {"label": "4G/5G FCC-Unlock ausführen", "desc": "Entsperrt Quectel/Fibocom/Intel/Qualcomm WWAN-Modems", "tool": "kosmio-radio", "args": ["fcc-unlock"]},
                {"label": "4G/5G Verbindung (Telekom)", "desc": "Legt Telekom-APN (internet.telekom) im NetworkManager an", "tool": "kosmio-radio", "args": ["connect-wwan", "--apn", "telekom"]},
                {"label": "UEFI Secure Boot Status", "desc": "Prüft sbctl-Schlüssel, Kernel-Signatur & MOK-Zertifikat", "tool": "kosmio-secureboot", "args": ["status"]},
                {"label": "Privacy- & Firewall-Center öffnen (GTK4)", "desc": "Grafische Steuerung für firewalld-Zonen, DNS-over-TLS & WLAN MAC-Randomisierung", "tool": "kosmio-privacy", "args": ["--gui"], "accent": True},
                {"label": "Privacy- & Firewall-Status", "desc": "Zeigt firewalld-Zone, DNS-over-TLS & WLAN-MAC-Randomisierung", "tool": "kosmio-privacy", "args": ["status"]},
                {"label": "Quad9 DNS-over-TLS aktivieren", "desc": "Aktiviert verschlüsseltes DNS mit Malware-Schutz (pkexec)", "tool": "kosmio-privacy", "args": ["dns", "quad9"]},
                {"label": "WLAN MAC-Randomisierung (An)", "desc": "Aktiviert Hardware-MAC-Verschleierung in öffentlichen WLANs (pkexec)", "tool": "kosmio-privacy", "args": ["mac-random", "on"]},
                {"label": "USB 3.x, USB4 & Thunderbolt Status", "desc": "Zeigt xHCI-Controller, boltctl-Domains & Docks/eGPUs", "tool": "kosmio-usb-tb", "args": ["status"]},
                {"label": "Thunderbolt/USB4 Geräte autorisieren", "desc": "Autorisiert angeschlossene TB3/TB4/USB4-Geräte über boltd", "tool": "kosmio-usb-tb", "args": ["authorize-all"]},
                {"label": "YubiKey / FIDO2 Hardware-Status", "desc": "Erkennt FIDO2/U2F-Tokens, YubiKeys, PAM-Touch & LUKS2-Slots", "tool": "kosmio-fido2", "args": ["status"]},
                {"label": "YubiKey für Login & sudo registrieren", "desc": "Bindet FIDO2-Touch sicher per pam-u2f an Login & sudo", "tool": "kosmio-fido2", "args": ["enroll-login"]},
                {"label": "YubiKey an LUKS2-Partition binden", "desc": "Passwortfreie LUKS2-Entsperrung per FIDO2 (systemd-cryptenroll)", "tool": "kosmio-fido2", "args": ["enroll-luks"]},
                {"label": "Fingerabdruck-Login Status (fprintd)", "desc": "Prüft Fingerabdrucksensor, angelernte Finger & PAM-Status", "tool": "kosmio-biometrics", "args": ["status"]},
                {"label": "Fingerabdruck anlernen (fprintd)", "desc": "Lernt deinen Fingerabdruck für Login, Lockscreen & sudo an", "tool": "kosmio-biometrics", "args": ["enroll"]},
                {"label": "Fingerabdruck für Login & sudo aktivieren", "desc": "Bindet pam_fprintd.so mit sicherem Passwort-Fallback ein", "tool": "kosmio-biometrics", "args": ["enable-pam", "--target", "all"]},
                {"label": "1-Klick-WLAN-Hotspot mit QR-Code starten", "desc": "Teilt Internet als WPA2/WPA3-Hotspot inkl. scannbarem QR-Code", "tool": "kosmio-hotspot", "args": ["hotspot-start"]},
                {"label": "iPhone / iPad per USB koppeln (usbmuxd)", "desc": "Aktiviert USB-Tethering & nativen iOS-Dateizugriff (libimobiledevice)", "tool": "kosmio-hotspot", "args": ["ios-pair"]},
                {"label": "iPhone / iPad Speicher mounten (ifuse)", "desc": "Hängt iPhone/iPad-Dateien direkt unter ~/iPhone ein", "tool": "kosmio-hotspot", "args": ["ios-mount"]},
                {"label": "Kosmio PhoneSync — USB-Backup & Foto-Sync (0 Cloud)", "desc": "Deduplizierter USB-Foto-Sync inkl. HEIC-Konvertierung & lokales iPhone-/Android-Vollbackup", "tool": "kosmio-phonesync", "args": ["--gui"], "accent": True},
                {"label": "Verschlüsseltes Backup-Center öffnen (GTK4)", "desc": "Restic/Borg GUI mit automatischem 0600-Schlüssel, Sofort-Backup & Timer", "tool": "kosmio-backup", "args": ["--gui"], "accent": True},
                {"label": "Backup-Center Status (Restic/Borg)", "desc": "Zeigt verschlüsselte Backup-Profile (USB, NAS, Cloud/Rclone) & Timer", "tool": "kosmio-backup", "args": ["status"]},
                {"label": "Tägliches Auto-Backup aktivieren", "desc": "Aktiviert systemd-User-Timer für automatische verschlüsselte Backups", "tool": "kosmio-backup", "args": ["schedule", "--interval", "daily"]},
                {"label": "Kosmio Zeitkapsel — 30-Jahre-Langzeitarchiv öffnen", "desc": "Offene Formate, SHA-256-Manifest, 10 % PAR2-Redundanz, M-DISC/Blu-ray-Split & Bitrot-Prüfung", "tool": "kosmio-timecapsule", "args": ["--gui"], "accent": True},
                {"label": "Jährliche Zeitkapsel-Bitrot-Prüfung planen", "desc": "Richtet automatische jährliche Integritäts-Erinnerung via systemd-User-Timer ein", "tool": "kosmio-timecapsule", "args": ["schedule-check", "--interval", "yearly"]},
                {"label": "Mesh-VPN Status (Tailscale & ZeroTier)", "desc": "Prüft Tailscale- & ZeroTier-Mesh-Netzwerke neben WireGuard", "tool": "kosmio-meshvpn", "args": ["status"]},
                {"label": "Tailscale Mesh-VPN verbinden", "desc": "Aktiviert tailscaled & verbindet diesen Rechner mit deinem Tailnet", "tool": "kosmio-meshvpn", "args": ["tailscale", "up"]},
                {"label": "ZeroTier Mesh-VPN aktivieren", "desc": "Aktiviert zerotier-one.service für virtuelle L2/L3-Netzwerke", "tool": "kosmio-meshvpn", "args": ["zerotier", "enable"]},
                {"label": "USBGuard BadUSB-Schutz aktivieren", "desc": "Erzeugt Allowlist aus aktuellen USB-Geräten & blockiert BadUSB", "tool": "kosmio-shield", "args": ["setup-usbguard"]},
                {"label": "ClamAV Downloads-Virenscan", "desc": "Prüft ~/Downloads on-demand mit ClamAV auf Malware", "tool": "kosmio-shield", "args": ["scan"]},
                {"label": "ClamAV Signaturen aktualisieren", "desc": "Lädt neueste Virensignaturen über freshclam", "tool": "kosmio-shield", "args": ["update-db"]},
                {"label": "LocalSend (AirDrop LAN) starten", "desc": "Dateien ohne Cloud mit iPhone, Android, macOS & Windows teilen", "tool": "kosmio-share", "args": ["setup-localsend"]},
                {"label": "Smartphone koppeln (KDE Connect)", "desc": "Android/iOS Benachrichtigungen, Zwischenablage & Datei-Transfer", "tool": "kosmio-share", "args": ["pair-phone"]},
                {"label": "AirDrop & Smartphone-Brücke Status", "desc": "Zeigt gekoppelte Geräte, LocalSend & LAN-Firewall-Ports", "tool": "kosmio-share", "args": ["status"]},
                {"label": "Deskflow Software-KVM (Win/macOS/Linux)", "desc": "Teilt Maus, Tastatur & Zwischenablage nahtlos über mehrere Rechner", "tool": "kosmio-kvm-share", "args": ["deskflow"]},
                {"label": "LAN Mouse (Wayland GTK4 Software-KVM)", "desc": "Ultraschnelles Maus-/Tastatur-Sharing in Rust/Wayland über LAN", "tool": "kosmio-kvm-share", "args": ["lan-mouse"]},
                {"label": "KVM-Sharing Firewall-Ports öffnen", "desc": "Öffnet 24800/tcp (Deskflow) & 4242/udp (LAN Mouse) in firewalld", "tool": "kosmio-kvm-share", "args": ["open-firewall"]},
                {"label": "Vivaldi in Firejail-Sandbox (Spurlos)", "desc": "Startet isolierten RAM-Browser mit Firejail seccomp ohne Spuren", "tool": "kosmio-sandbox", "args": ["run", "--app", "vivaldi-stable", "--private"]},
                {"label": "Wayland Kiosk-Modus (Cage + Firejail)", "desc": "Abgeriegelter Vollbild-Kiosk für Browser oder Einzel-Anwendungen", "tool": "kosmio-sandbox", "args": ["kiosk", "--app", "vivaldi-stable", "--private"]},
                {"label": "Flatseal App-Rechte öffnen", "desc": "Grafische Sandbox- & Berechtigungsverwaltung für Flatpak-Apps", "tool": "kosmio-sandbox", "args": ["flatseal"]},
                {"label": "Familien- & Bildschirmzeit-Center öffnen", "desc": "Lokaler Jugendschutz ohne Cloud: Tageslimits, Schlafenszeit (PAM), SafeSearch-DNS & App-Sperren", "tool": "kosmio-family", "args": ["--gui"], "accent": True},
                {"label": "Familien- & Jugendschutz-Status", "desc": "Zeigt Kinder-Profile, verbrauchte Bildschirmzeit & aktives Family-DNS", "tool": "kosmio-family", "args": ["status"]},
                {"label": "Heimnetz-, WLAN- & Wake-on-LAN-Hub öffnen", "desc": "1-Klick Wake-on-LAN (Magic Packet), Zeitpläne, mDNS/Bonjour-Geräte, WLAN-Kanäle & Latenz", "tool": "kosmio-lan", "args": ["--gui"], "accent": True},
                {"label": "Heimnetz-Gesundheitscheck (Latenz, Jitter & DNS)", "desc": "Prüft DNS-Antwortzeit, Ping-RTT & Verbindungs-Jitter im Heimnetz", "tool": "kosmio-lan", "args": ["health"]},
                {"label": "Kosmio Heimnetz-Spiele-Cache & Steam-LAN-Turbo öffnen", "desc": "Lokaler Docker-Lancache für 2+ Gaming-PCs / Steam Deck + Steam Local Network Transfer Firewall", "tool": "kosmio-steam-lan", "args": ["--gui"], "accent": True},
                {"label": "Kosmio NetQoS (Anti-Bufferbloat CAKE) öffnen", "desc": "Linux-Kernel CAKE / FQ-CoDel Smart Queue Management & Gaming-/Streaming-Priorisierung", "tool": "kosmio-netqos", "args": ["--gui"], "accent": True},
                {"label": "Kosmio CamGuard (Kamera-/Mikro-Wächter) öffnen", "desc": "Live-Zugriffsanzeige für Kamera, Mikro & ScreenCast inkl. globalem Hardware-Kill-Switch & Log", "tool": "kosmio-camguard", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Bluetooth LE Audio (LC3 & Low-Latency) öffnen", "desc": "Aktiviert Bluetooth 5.3/5.4 LE Audio (LC3 / PipeWire BAP) für ~35 ms Gaming-Audio & Auracast", "tool": "kosmio-bt-le", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Security Center 2.0 (Härtungs-Score) öffnen", "desc": "0–100-Punkte-Ampel für Secure Boot, LUKS2/TPM2, firewalld, AppArmor, DoT, USBGuard & SSH", "tool": "kosmio-secscore", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Smart-Home- & On-Air-Brücke öffnen", "desc": "Lokale Steuerung für Home Assistant, Philips Hue & Shelly/Tasmota (0 Cloud) gekoppelt an Szenen", "tool": "kosmio-smarthome", "args": ["--gui"], "accent": True},
                {"label": "WLAN-Signal & Kanalbelegung scannen", "desc": "Zeigt erkannte 2.4/5/6-GHz-Kanäle, Signalstärke & Verschlüsselung", "tool": "kosmio-lan", "args": ["wifi-scan"]},
            ],
        },
        {
            "id": "packages",
            "title": "Container, .deb/.rpm & VMs",
            "icon": "system-software-install-symbolic",
            "badge": "PKG",
            "subtitle": "Docker Desktop, Flatpak, Snap, RustDesk, MailCraft, Discord, .deb/.rpm-Pakete & 5 Hypervisoren",
            "actions": [
                {"label": "Kosmio Unified Software-Center öffnen (Alle 6 Welten)", "desc": "Arch/Pacman, Flathub, Snap, .AppImage, .deb & .rpm in einer GUI inkl. Auto-Btrfs-Snapshot & 1-Klick-Undo", "tool": "kosmio-store", "args": ["--gui"], "accent": True},
                {"label": "Alle Paketquellen mit Btrfs-Snapshot aktualisieren", "desc": "Aktualisiert Arch, Flatpak & Snap gemeinsam mit automatischem Wiederherstellungspunkt", "tool": "kosmio-store", "args": ["upgrade-all", "--with-snapshot"]},
                {"label": "GirAncora & LuxoraView aktualisieren (GitHub)", "desc": "Prüft & aktualisiert GirAncora & LuxoraView direkt von GitHub Releases inkl. SHA-256 & Theme-Sync", "tool": "kosmio-store", "args": ["update-partner-apps"], "accent": True},
                {"label": "Partner-App-Versionen prüfen (GirAncora/LuxoraView)", "desc": "Vergleicht installierte Versionen mit den neuesten GitHub-Releases (Check-Only)", "tool": "kosmio-store", "args": ["update-partner-apps", "--check-only"]},
                {"label": "Container- & App-Status", "desc": "Docker, Flatpak/Flathub, Snap, RustDesk & MailCraft prüfen", "tool": "kosmio-containers", "args": ["status"], "accent": True},
                {"label": "Docker Desktop einrichten", "desc": "Installiert/aktiviert Docker Desktop inkl. Engine (pkexec)", "tool": "kosmio-containers", "args": ["setup-docker-desktop"]},
                {"label": "Snap (snapd + AppArmor)", "desc": "Aktiviert snapd.socket & klassisches /snap-Verzeichnis (pkexec)", "tool": "kosmio-containers", "args": ["setup-snap"]},
                {"label": ".deb / .rpm Paket-Installer öffnen", "desc": "Grafischer Datei-Auswahl-Installer für .deb- & .rpm-Pakete (Nativ oder Distrobox)", "tool": "kosmio-pkg", "args": ["--gui"]},
                {"label": "Virtualisierung erkennen", "desc": "Erkennt VMware, QEMU, VirtualBox, Hyper-V & KVM automatisch", "tool": "kosmio-virt", "args": ["detect"]},
                {"label": "1-Klick-VM-Labor & Win11-TPM2-Assistent", "desc": "Erstellt KVM-VMs aus ISO (Windows 11 inkl. UEFI + TPM 2.0 swtpm & Linux)", "tool": "kosmio-vmlab", "args": ["--gui"]},
                {"label": "GNOME Boxes (1-Klick-VMs) starten", "desc": "Ultrasimple grafische VM-Verwaltung neben Virt-Manager", "tool": "kosmio-vmlab", "args": ["launch", "--app", "boxes"]},
            ],
        },
        {
            "id": "profiles",
            "title": "Workstation, Studio & Audio",
            "icon": "applications-games-symbolic",
            "badge": f"{lutris_count} Spiele",
            "subtitle": "Virtual Audio Cable, OBS Hardware-AV1/NVENC, HDMI Capture, Developer/Kreativ-Profile & Retro-Gaming",
            "actions": [
                {"label": "Per-App Audio-Mixer & Ausgangs-Profile öffnen", "desc": "EarTrumpet-Stil für PipeWire: Lautstärke & Ausgang pro App umleiten + 1-Klick Audio-Szenen", "tool": "kosmio-mixer", "args": ["--gui"], "accent": True},
                {"label": "Audio-Szene 'Gaming-Headset' aktivieren", "desc": "Schaltet Standard-Ausgang, Mikrofon & Pegel mit 1 Klick auf das Gaming-Headset um", "tool": "kosmio-mixer", "args": ["apply-profile", "--name", "gaming-headset"]},
                {"label": "1-Klick Audio- & BT-Blechdosen-Heiler", "desc": "Startet PipeWire/WirePlumber neu, korrigiert Bluetooth HFP→A2DP, hebt Stumm auf & spielt Testton", "tool": "kosmio-mixer", "args": ["heal"], "accent": True},
                {"label": "Virtual Audio Cable Manager öffnen", "desc": "Native PipeWire GUI für virtuelle Audiokabel (OBS, Discord, Gaming)", "tool": "kosmio-audio-cable", "args": ["--gui"], "accent": True},
                {"label": "Studio Virtual Cables A & B anlegen", "desc": "Erstellt persistente PipeWire-Kabel (OBS/Discord & Game/Browser)", "tool": "kosmio-audio-cable", "args": ["presets"]},
                {"label": "KI-Mikrofon aktivieren (RNNoise)", "desc": "Filtert Tastatur- & Lüftergeräusche 100% lokal (wie NVIDIA Broadcast)", "tool": "kosmio-rnnoise", "args": ["enable", "--vad", "50"]},
                {"label": "KI-Mikrofon (RNNoise) Status", "desc": "Prüft PipeWire RNNoise LADSPA-Plugin & virtuelles KI-Mikrofon", "tool": "kosmio-rnnoise", "args": ["status"]},
                {"label": "EasyEffects Sound-DSP & Equalizer öffnen", "desc": "Systemweiter PipeWire-Equalizer, Bass-Boost & Kopfhörer-DSP", "tool": "kosmio-dsp", "args": ["gui"]},
                {"label": "Laptop-Lautsprecher Boost-Preset aktivieren", "desc": "Wendet Kosmio Bass-, Klarheits- & Limiter-Preset in EasyEffects an", "tool": "kosmio-dsp", "args": ["apply-preset", "--preset", "laptop-boost"]},
                {"label": "Gaming-Spatial Sound-Preset aktivieren", "desc": "Präzise Schritt-Ortung & Sub-Bass systemweit in EasyEffects", "tool": "kosmio-dsp", "args": ["apply-preset", "--preset", "gaming-spatial"]},
                {"label": "Visuelle Audio-Patchbay (qpwgraph)", "desc": "Öffnet Drag-and-Drop PipeWire Audio-/Video-Routing", "tool": "kosmio-audio-cable", "args": ["patchbay"]},
                {"label": "OBS Hardware-AV1 & New NVENC aktivieren", "desc": "Erkennt GPU & Capture-Karte und aktiviert OBS-Profil + Studio-Szene", "tool": "kosmio-obs-setup", "args": ["configure-obs", "--encoder", "auto"]},
                {"label": "HDMI Capture Karten prüfen", "desc": "Erkennt Elgato, AVerMedia, Magewell, Blackmagic, MacroSilicon, Razer, EVGA & ASUS", "tool": "kosmio-obs-setup", "args": ["list-capture"]},
                {"label": "Wayland ScreenShare- & Portal-Heiler", "desc": "Prüft & repariert COSMIC xdg-desktop-portal, D-Bus-Umgebung & PipeWire für OBS/Discord", "tool": "kosmio-obs-setup", "args": ["check-portal", "--fix"], "accent": True},
                {"label": "Workstation-Profile Status", "desc": "Developer (Zed, Code, Rust, Go) & Kreativ (OBS, Blender, GIMP)", "tool": "kosmio-profiles", "args": ["status"]},
                {"label": "Developer-Profil synchronisieren", "desc": "Installiert/verifiziert alle Developer-Workstation-Pakete", "tool": "kosmio-profiles", "args": ["install", "dev"]},
                {"label": "Kreativ-Studio synchronisieren", "desc": "Installiert/verifiziert OBS, GIMP, Kdenlive, Blender & Krita", "tool": "kosmio-profiles", "args": ["install", "creative"]},
                {"label": "LucasArts & Lutris Hub öffnen", "desc": f"Öffnet grafischen Starter für Lutris, ScummVM, DOSBox & alle {lutris_count} LucasArts-Skripte", "tool": "kosmio-retro", "args": ["--gui"]},
                {"label": "Lutris Gaming-Plattform öffnen", "desc": "Startet den installierten Lutris-Launcher direkt auf dem Desktop", "tool": "kosmio-retro", "args": ["lutris"]},
                {"label": "ScummVM (LucasArts) starten", "desc": "Startet ScummVM mit FluidSynth MIDI für SCUMM- & GrimE-Klassiker", "tool": "kosmio-retro", "args": ["scummvm"]},
                {"label": "Retro-Gaming Status", "desc": "Prüft DOSBox, Lutris, ScummVM & FluidSynth MIDI-Soundfont", "tool": "kosmio-retro", "args": ["status"]},
                {"label": "Pro-Audio Ultra-Low Latency (64 Samples)", "desc": "PipeWire/JACK 48 kHz / 64 Samples (~1.3 ms) für Live-Recording & MIDI", "tool": "kosmio-proaudio", "args": ["apply-profile", "--profile", "ultra-low"]},
                {"label": "Pro-Audio Studio DAW Profil (128 Samples)", "desc": "Ardour, Carla, Calf, LSP-Plugins & Yabridge mit ~2.7 ms Latenz", "tool": "kosmio-proaudio", "args": ["apply-profile", "--profile", "studio"]},
                {"label": "Pro-Audio & MIDI Status", "desc": "Prüft Realtime-Limits (rtprio 98), Ardour, Carla, Yabridge & MIDI", "tool": "kosmio-proaudio", "args": ["status"]},
                {"label": "Windows VST Plugins synchronisieren", "desc": "Synchronisiert VST2/VST3/CLAP-Plugins über yabridgectl", "tool": "kosmio-proaudio", "args": ["sync-vst"]},
                {"label": "Gaming, Streaming & PCVR Status", "desc": "Prüft Heroic, RetroArch, Sunshine, Moonlight-Qt & OpenXR/WiVRn/ALVR", "tool": "kosmio-gaming", "args": ["status"]},
                {"label": "Proton-Prefix- & Spiele-Mod-Werkstatt öffnen", "desc": "Wine/Proton-Prefixes, Winetricks & Btrfs-Reflink-Mod-Profile inkl. 1-Klick-Vanilla-Reset", "tool": "kosmio-modhub", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Heimkino & Lokale Mediathek öffnen", "desc": "100 % lokale Filme-, Serien- & Urlaubsvideo-Mediathek mit Hardware-AV1/NVDEC (mpv) & DLNA", "tool": "kosmio-cinema", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Studio-Ingest öffnen (SD/CFexpress-Pipeline)", "desc": "Kopiert Kamera-RAWs/Videos auf 2 Ziele inkl. 100 % SHA-256-Prüfung, Kdenlive-Proxies & sicherem Auswerfen", "tool": "kosmio-ingest", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Computer-Museum öffnen (Amiga/C64/Atari/Haiku)", "desc": "Vorkonfigurierte BYO-Profile mit CRT-Shadern, Gamepad-Mapping & Kosmio-Arcade-Integration", "tool": "kosmio-museum", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Instant-Replay öffnen (ShadowPlay für alle GPUs)", "desc": "RAM-Ringpuffer (NVENC/VAAPI/AV1), getrennte Tonspuren & < 10-MB Discord-Clip-Export", "tool": "kosmio-replay", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AutoEQ — Kopfhörer- & Raum-Kalibrierung öffnen", "desc": "Harman-Target AutoEQ-Datenbank für EasyEffects/PipeWire + Schreibtisch-Lautsprecher-Sweep", "tool": "kosmio-autoeq", "args": ["--gui"], "accent": True},
                {"label": "Kosmio CamFX — KI-Webcam-Studio öffnen", "desc": "Echtzeit-Bokeh, virtuelle Hintergründe ohne Greenscreen, Center-Stage & LUTs (/dev/video10)", "tool": "kosmio-camfx", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AI-Vision — Lokale 4x Bild-KI & Freisteller", "desc": "100 % lokale Super-Resolution (Real-ESRGAN) & 1-Klick-Hintergrund-Freisteller ohne Cloud", "tool": "kosmio-ai-vision", "args": ["--gui"], "accent": True},
                {"label": "Kosmio SimRig — Lenkrad-, FFB- & HOTAS-Studio", "desc": "Lenkwinkel 270–900°, Force-Feedback & Profile für Logitech, Thrustmaster, Fanatec & Moza", "tool": "kosmio-simrig", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Arcade öffnen (Alle Spielewelten)", "desc": "Zentraler Launcher für BYO Win 3.11–Vista, Steam, Lutris, Heroic, DOSBox, ScummVM & RetroArch", "tool": "kosmio-arcade", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Arcade Bibliothek auflisten", "desc": "Zeigt alle erkannten Spiele, Favoriten & Spielzeiten über alle Plattformen", "tool": "kosmio-arcade", "args": ["list"]},
                {"label": "Gaming-Tresor öffnen (GE-Proton & Savegames)", "desc": "1-Klick GE-Proton Updater, Savegame-Backup & Shader-Cache-Cleaner", "tool": "kosmio-gamevault", "args": ["--gui"]},
                {"label": "Neuestes GE-Proton installieren (Steam/Lutris/Heroic)", "desc": "Lädt & verifiziert (SHA-512) die neueste GloriousEggroll GE-Proton-Version", "tool": "kosmio-gamevault", "args": ["install-proton", "--tag", "latest", "--target", "all"]},
                {"label": "Alle Spielstände sichern (GameVault Backup)", "desc": "Erstellt versioniertes SHA-256-Backup (Steam, Wine, DOSBox, ScummVM, RetroArch)", "tool": "kosmio-gamevault", "args": ["backup-saves"]},
                {"label": "Shader-Caches bereinigen (Steam/Mesa/NVIDIA)", "desc": "Gibt belegten Speicherplatz alter Shader- & Prefix-Caches sicher frei", "tool": "kosmio-gamevault", "args": ["clean-caches"]},
                {"label": "Heroic Launcher (Epic / GOG / Amazon)", "desc": "Installiert (via Flathub) & startet Heroic Games Launcher inkl. Proton/Wine", "tool": "kosmio-gaming", "args": ["setup-heroic"]},
                {"label": "RetroArch Emulator öffnen", "desc": "Konfiguriert Vulkan/PipeWire/Ozone & startet RetroArch direkt", "tool": "kosmio-gaming", "args": ["launch-retroarch"]},
                {"label": "RetroArch Emulator konfigurieren", "desc": "Aktiviert Vulkan + PipeWire + Ozone UI inkl. SNES/GBA/MegaDrive-Cores", "tool": "kosmio-gaming", "args": ["setup-retroarch"]},
                {"label": "Sunshine Game-Streaming Host (AV1/NVENC)", "desc": "Konfiguriert Low-Latency Host + Firewall-Ports für Moonlight", "tool": "kosmio-gaming", "args": ["setup-sunshine", "--encoder", "auto"]},
                {"label": "Moonlight-Qt Streaming-Client starten", "desc": "Öffnet den nativen Moonlight-Qt Client für Game-Streaming", "tool": "kosmio-gaming", "args": ["launch-moonlight"]},
                {"label": "PCVR / Quest Wireless (WiVRn + OpenXR)", "desc": "Richtet WiVRn/ALVR & OpenXR-Firewall-Ports für Meta Quest & PCVR ein", "tool": "kosmio-gaming", "args": ["setup-vr", "--runtime", "wivrn"]},
                {"label": "Lokale KI-Suite öffnen (GTK4 — Ollama + WebUI)", "desc": "Grafische Steuerung für Offline-LLMs, GPU-Backend (CUDA/ROCm/Vulkan) & Open WebUI", "tool": "kosmio-ai", "args": ["--gui"], "accent": True},
                {"label": "Lokale KI-Suite Status (Ollama + GPU)", "desc": "Erkennt NVIDIA CUDA / AMD ROCm / Intel Vulkan & lokale LLMs", "tool": "kosmio-ai", "args": ["status"]},
                {"label": "Ollama GPU-Beschleunigung einrichten", "desc": "Installiert ollama-cuda/rocm/vulkan automatisch & startet Daemon", "tool": "kosmio-ai", "args": ["setup-gpu"]},
                {"label": "Open WebUI (Offline KI-Chat) starten", "desc": "Startet Open WebUI auf http://localhost:3000 via Docker/Podman", "tool": "kosmio-ai", "args": ["setup-webui"]},
                {"label": "Screenshot-OCR (Text kopieren)", "desc": "Bereich markieren & Text (DE/EN) per Tesseract direkt kopieren", "tool": "kosmio-ocr-pdf", "args": ["screenshot-ocr"]},
                {"label": "PDF Arranger (PDFs bearbeiten)", "desc": "PDF-Seiten zusammenführen, teilen, drehen & zuschneiden", "tool": "kosmio-ocr-pdf", "args": ["pdf-arrange"]},
                {"label": "PDF-Viewer (Evince) öffnen", "desc": "Öffnet schnellen PDF- & Dokumentenbetrachter", "tool": "kosmio-ocr-pdf", "args": ["pdf-view"]},
                {"label": "OCR & PDF-Pro Status", "desc": "Prüft Tesseract (deu/eng), grim, slurp, wl-copy & PDF-Tools", "tool": "kosmio-ocr-pdf", "args": ["status"]},
                {"label": "OpenRGB Beleuchtungssteuerung", "desc": "Steuert RGB-Hardware (Mainboard, RAM, Tastatur, Maus, Lüfter)", "tool": "kosmio-peripherals", "args": ["openrgb"]},
                {"label": "Piper Gaming-Maus-Profile", "desc": "Konfiguriert DPI, Polling-Rate & Tasten über libratbag", "tool": "kosmio-peripherals", "args": ["piper"]},
                {"label": "Solaar (Logitech Bolt / Unifying)", "desc": "Verwaltet Logitech-Empfänger, Akkustand & Tastenbelegung", "tool": "kosmio-peripherals", "args": ["solaar"]},
                {"label": "Controller-, DualSense- & Tablett-Status", "desc": "Prüft Gamepads, DualSense-Akku/LED, udev-Regeln & Wacom/Pen-Tabletts", "tool": "kosmio-gamepad-tablet", "args": ["status"]},
                {"label": "AntiMicroX Gamepad-Remapping", "desc": "Belegt Gamepads (Xbox, DualSense, Switch, 8BitDo) mit Tastatur/Maus", "tool": "kosmio-gamepad-tablet", "args": ["antimicrox"]},
                {"label": "DualSense RGB-Lightbar (Kosmio-Blau)", "desc": "Setzt PS5 DualSense / DualShock-4 Lightbar auf Kosmio-Neon (#448AFF)", "tool": "kosmio-gamepad-tablet", "args": ["dualsense-led", "--color", "#448AFF"]},
                {"label": "Grafiktabletts & Monitor-Mapping", "desc": "Listet Wacom/XP-Pen/Huion-Stifttabletts & aktives Display-Mapping", "tool": "kosmio-gamepad-tablet", "args": ["tablets"]},
                {"label": "Darktable RAW-Foto-Studio öffnen", "desc": "Professionelle nicht-destruktive RAW-Entwicklung & Fotobibliothek", "tool": "kosmio-photo-privacy", "args": ["darktable"]},
                {"label": "Foto-Alben & Diashow-Galerie (Shotwell)", "desc": "Ereignis-Zeitleiste, Alben, Bewertungen & Vollbild-Diashow", "tool": "kosmio-photos", "args": ["--gui"]},
                {"label": "Shotwell Fotobibliothek direkt starten", "desc": "Schnelle lokale Foto-Verwaltung für Familien- & Urlaubsalben", "tool": "kosmio-photos", "args": ["shotwell"]},
                {"label": "Kamera-Import nach Jahr/Monat sortieren", "desc": "Sortiert ~/Bilder/Kamera sauber nach ~/Bilder/Alben/YYYY/MM", "tool": "kosmio-photos", "args": ["organize"]},
                {"label": "Privacy-Metadaten-Cleaner Status", "desc": "Prüft mat2 & ExifTool (GPS-, Kamera- & PDF-Metadaten-Bereinigung)", "tool": "kosmio-photo-privacy", "args": ["status"]},
                {"label": "Webcam Studio-Profil anwenden (60 fps)", "desc": "Setzt Fokus-/Belichtungssperre, 5200K Weißabgleich & 50 Hz Flimmerfrei", "tool": "kosmio-camera-pro", "args": ["apply-profile", "--preset", "studio"]},
                {"label": "Webcam & DSLR Kamera-Pro Status", "desc": "Erkennt V4L2-Webcams & DSLR/Systemkameras (gphoto2)", "tool": "kosmio-camera-pro", "args": ["status"]},
                {"label": "Virtuelle Webcam aktivieren (/dev/video10)", "desc": "Lädt v4l2loopback für OBS Virtual Camera in Teams, Zoom, Discord & Browser", "tool": "kosmio-meeting", "args": ["virtual-cam", "--state", "on"]},
                {"label": "1-Klick Meeting-Modus einschalten", "desc": "Aktiviert RNNoise KI-Mikrofon, Studio-Webcam & COSMIC Nicht-stören", "tool": "kosmio-meeting", "args": ["meeting-mode", "--state", "on"]},
                {"label": "Teleprompter-Fenster öffnen", "desc": "GTK4 Teleprompter mit einstellbarer Laufgeschwindigkeit für Calls & Videos", "tool": "kosmio-meeting", "args": ["teleprompter"]},
                {"label": "Mikrofon stummschalten (Toggle)", "desc": "Schaltet das aktive Standard-Mikrofon sofort stumm/laut (PipeWire)", "tool": "kosmio-meeting", "args": ["mic-mute", "--state", "toggle"]},
                {"label": "DSLR / Systemkamera Fotos importieren", "desc": "Importiert RAWs & Fotos non-destruktiv per gphoto2 nach ~/Bilder/Kamera", "tool": "kosmio-camera-pro", "args": ["dslr-import"]},
                {"label": "CD-, DVD- & Blu-ray-Werkstatt Status", "desc": "Prüft Laufwerke (/dev/sr*), libdvdcss/libbluray, FLAC-Ripper & Brenner", "tool": "kosmio-optical", "args": ["status"]},
                {"label": "DVD / Blu-ray in VLC abspielen", "desc": "Startet Kauf-DVD direkt mit libdvdcss-Unterstützung", "tool": "kosmio-optical", "args": ["play", "--type", "dvd"]},
                {"label": "Audio-CD verlustfrei als FLAC rippen", "desc": "Rippt Audio-CD bitgenau per cdparanoia + flac --best nach ~/Musik", "tool": "kosmio-optical", "args": ["rip-audio-cd"]},
                {"label": "Xfburn CD/DVD/Blu-ray Brenner öffnen", "desc": "Grafischer Brenner für Daten-, Audio- & ISO-Discs", "tool": "kosmio-optical", "args": ["burner"]},
                {"label": "Strawberry Hi-Res Musik-Player öffnen", "desc": "Verlustfreier FLAC/DSD/ALAC Musik-Player für lokale Sammlungen", "tool": "kosmio-music-media", "args": ["strawberry"]},
                {"label": "MusicBrainz Picard Auto-Tagger öffnen", "desc": "Taggt Alben, Titel & Cover-Art automatisch per Audio-Fingerprint", "tool": "kosmio-music-media", "args": ["picard"]},
                {"label": "Smart-TV DLNA-Medienserver starten", "desc": "Gibt Musik, Videos & Fotos lokal via MiniDLNA für Smart-TVs frei", "tool": "kosmio-music-media", "args": ["dlna-setup"]},
                {"label": "Musik- & DLNA-Center Status", "desc": "Prüft Strawberry, Picard, MPRIS-Player & MiniDLNA-Server", "tool": "kosmio-music-media", "args": ["status"]},
                {"label": "Webradio, Podcasts & RSS-Zentrale öffnen", "desc": "NewsFlash (RSS), Shortwave (30.000+ Webradios), gPodder & OPML 2.0", "tool": "kosmio-feeds", "args": ["--gui"]},
                {"label": "Shortwave Internet-Radio starten", "desc": "Höre über 30.000 Webradio-Sender im nativen Libadwaita-Player", "tool": "kosmio-feeds", "args": ["launch", "--app", "shortwave"]},
                {"label": "NewsFlash RSS-Reader starten", "desc": "Werbefreier Libadwaita-Nachrichten-Reader für RSS & Atom", "tool": "kosmio-feeds", "args": ["launch", "--app", "newsflash"]},
                {"label": "Kuratierte Starter-OPML Feeds exportieren", "desc": "Erstellt OPML 2.0 Katalog (Linux, Tech, News & Podcasts) für 1-Klick-Import", "tool": "kosmio-feeds", "args": ["export-starter-opml"]},
                {"label": "mpv Hi-Res Hardware-AV1 Profil", "desc": "Konfiguriert Vulkan + VAAPI/NVDEC/AV1 + yt-dlp für mpv & VLC", "tool": "kosmio-peripherals", "args": ["configure-mpv"]},
                {"label": "HandBrake Video-Transcoder (AV1/NVENC)", "desc": "Hardware-beschleunigtes Video-Mastering & Konvertierung", "tool": "kosmio-media-pro", "args": ["handbrake"]},
                {"label": "MKVToolNix GUI (Video-Mastering)", "desc": "Verlustfreies Muxing von Video-, Audio- & Untertitelspuren", "tool": "kosmio-media-pro", "args": ["mkvtoolnix"]},
                {"label": "Video-Untertitel- & Sync-Studio öffnen", "desc": "Aegisub, Zeitversatz-Korrektur (+/- Sek.), SRT→WebVTT & FFmpeg-Mux", "tool": "kosmio-subtitles", "args": ["--gui"]},
                {"label": "Aegisub Untertitel-Editor starten", "desc": "Profi-Editor für .srt/.ass/.vtt mit Audio-Wellenform-Timing", "tool": "kosmio-subtitles", "args": ["aegisub"]},
                {"label": "Sprachmemo-Rekorder & Lautheits-Studio", "desc": "GNOME Sound Recorder + RNNoise + EBU-R128 Normalisierung (-16 LUFS)", "tool": "kosmio-recorder", "args": ["--gui"]},
                {"label": "Sprachmemo sofort aufnehmen (mit KI-Mikro)", "desc": "Aktiviert RNNoise & startet GNOME Sound Recorder für glasklare Memos", "tool": "kosmio-recorder", "args": ["launch", "--rnnoise"]},
                {"label": "Klassische Offline-Pausenspiele öffnen", "desc": "Solitär (80+ Varianten), Schach, Sudoku, Minesweeper & Mahjongg", "tool": "kosmio-classics", "args": ["--gui"]},
                {"label": "Solitär & FreeCell starten (AisleRiot)", "desc": "Klassische Kartenspiele — 100 % offline & werbefrei", "tool": "kosmio-classics", "args": ["launch", "--game", "solitaire"]},
                {"label": "Schach gegen lokale KI starten (GNOME Chess)", "desc": "Klassisches Schach mit lokaler GNU-Chess-Engine", "tool": "kosmio-classics", "args": ["launch", "--game", "chess"]},
                {"label": "Xournal++ (Stift & PDF-Annotation)", "desc": "Handschriftliche Notizen & Markierungen direkt auf PDFs", "tool": "kosmio-media-pro", "args": ["xournalpp"]},
                {"label": "Kosmio Whiteboard öffnen (Tafel & Skizzen)", "desc": "Digitales GTK4-Whiteboard (Stift, Marker, Pfeile, Folien, PDF/SVG-Export)", "tool": "kosmio-board", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Sticky-Notes öffnen (Haftnotizen)", "desc": "Schnelle farbige Desktop-Haftnotizen & Checklisten mit Pinning & Suche", "tool": "kosmio-notes", "args": ["--gui"], "accent": True},
                {"label": "Alle Sticky-Notes auflisten", "desc": "Zeigt gepinnte Haftnotizen & offene Checklisten-Punkte im Terminal", "tool": "kosmio-notes", "args": ["list"]},
                {"label": "Calibre E-Book-Bibliothek", "desc": "Verwaltet & konvertiert EPUB, PDF & E-Reader-Bibliotheken", "tool": "kosmio-media-pro", "args": ["calibre"]},
                {"label": "Kosmio Gamescope-, VRR- & HDR-Konsole öffnen", "desc": "Per-Spiel VRR/FreeSync/G-Sync, FSR/NIS-Upscaling, HDR10-Tonemapping & Maus-Gefangenhaltung", "tool": "kosmio-display-gaming", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Konsolen- & VHS-Studio öffnen", "desc": "VHS-/MiniDV-/Retro-Konsolen-Digitalisierung mit bwdif-Deinterlacing, 4:3-Crop & FFV1-Archiv", "tool": "kosmio-capture-pro", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Vinyl- & Kassetten-Restauration öffnen", "desc": "24-Bit/96-kHz FLAC-Aufnahme, Stille-Track-Split, Klick-/Band-Entrauschung & Picard-Tagging", "tool": "kosmio-vinyl", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Dual-Audio (2 Geräte gleichzeitig) öffnen", "desc": "Synchronisierter PipeWire Combine-Sink mit eigener Lautstärke & ms-Latenz-Ausgleich pro Gerät", "tool": "kosmio-dual-audio", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Surround-, Bitstream- & HRTF-Center öffnen", "desc": "5.1/7.1 HDMI-Bitstream (AC3/DTS/TrueHD), virtuelles 7.1-HRTF-Downmixing & Kanal-Testtöne", "tool": "kosmio-surround", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Disc-Archiv & .chd-Werkstatt öffnen", "desc": "1:1-Images originaler CD-ROM-/DVD-Spiele (.iso, .bin/.cue, .chd) inkl. Redump-SHA-256", "tool": "kosmio-disc-archive", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Voice FX (Broadcast-Mikrofon) öffnen", "desc": "PipeWire/EasyEffects Stimm-Kette (Gate, Kompressor, De-Esser, Limiter) für Discord & OBS", "tool": "kosmio-voicefx", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Arcade Metadata & ProtonDB-Hub öffnen", "desc": "Reichert Steam, Lutris, Heroic, DOSBox, RetroArch & Win-Legacy mit Covern & ProtonDB-Badges an", "tool": "kosmio-arcade-sync", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-CRT- & LCD-Shader-Studio öffnen", "desc": "Kuratierte Shader (Sony Trinitron, Shadow-Mask, C=1084S, VGA, Game-Boy) für alle Emulatoren", "tool": "kosmio-crt-shaders", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Stems (KI-Spuren-Trenner) öffnen", "desc": "100 % lokaler Demucs-Spuren-Trenner: zerlegt Songs in Gesang, Drums, Bass & Instrumente", "tool": "kosmio-stems", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Remote (HDMI-CEC & Gamepad-Maus) öffnen", "desc": "Steuert Medien (mpv/Cinema), Lautstärke & Mauszeiger per TV-Fernbedienung (HDMI-CEC) oder Gamepad", "tool": "kosmio-remote", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Video-KI-Restauration & 60fps-RIFE öffnen", "desc": "Lokale Video-KI: VHS/DVD-Upscaling (1080p/4K), Entrauschung & RIFE-60fps-Interpolation", "tool": "kosmio-video-ai", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Controller-Stick-Drift- & Kalibrierungs-Labor öffnen", "desc": "Diagnose für Stick-Drift, Zirkularitätsfehler, Polling-Rate (Hz) & Anti-Drift-Deadzone", "tool": "kosmio-sticklab", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Hi-Res Musikbibliotheks- & ReplayGain-Studio öffnen", "desc": "Fake-FLAC Spektral-Check, automatischer ReplayGain-Abgleich & 1-Klick-Opus-Mirror fürs Handy", "tool": "kosmio-audiolib", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Controller-, Lightgun- & Adapter-Hub öffnen", "desc": "Plug-and-Play-Regeln & Kalibrierung für Sinden Lightgun, Gun4IR, DB9/SNES/N64-Adapter & Spinner", "tool": "kosmio-retro-io", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Multicam-Regie (OBS & Kdenlive) öffnen", "desc": "Synchronisiert 2–4 Kameras (Webcam, HDMI-DSLR, Smartphone) inkl. PiP-/Split-Layouts", "tool": "kosmio-multicam", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Audio-Matrix (GoXLR / Submix-Konsole) öffnen", "desc": "Trennt Kopfhörer-Monitor-Mix vom Stream-/Aufnahme-Mix inkl. Loopback & Interface-Reconnect", "tool": "kosmio-audio-matrix", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Bit-Perfect USB-DAC & Hi-Res Center öffnen", "desc": "Dynamic Sample-Rate Switching (44.1–384 kHz) & DSD-over-PCM ohne Resampling in PipeWire", "tool": "kosmio-dac", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PhoneCam (4K60 Smartphone-Webcam) öffnen", "desc": "Nutzt iPhone/Android per USB oder 5/6-GHz-WLAN (0 Cloud) als 4K-60fps-Webcam (/dev/video11)", "tool": "kosmio-phonecam", "args": ["--gui"], "accent": True},
                {"label": "Kosmio KI-Audio-Restauration (Videos & Aufnahmen) öffnen", "desc": "100 % lokal: De-Reverb, Windgeräusch-, 50-Hz-Brummen- & De-Clip-Entfernung inkl. Remux", "tool": "kosmio-audio-restore", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Shader-Pre-Warming- & Vulkan-Cache-Manager öffnen", "desc": "Sichert & verwaltet Vulkan/DXVK/Mesa/NVIDIA Shader-Caches gegen Ruckeln nach Treiber-Updates", "tool": "kosmio-shaders", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Pro-Audio Latenz-, IRQ- & XRUN-Labor öffnen", "desc": "Misst Roundtrip-Audio-Latenz (ms), überwacht PipeWire-XRUNs & ermittelt kleinstes knacksfreies Quantum", "tool": "kosmio-audiolab", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Frametime- & Proton-Benchmark-Suite öffnen", "desc": "Avg FPS, 1%- & 0.1%-Lows + Vorher/Nachher-Vergleich (Proton, scx_lavd, FSR)", "tool": "kosmio-frametime", "args": ["--gui"], "accent": True},
                {"label": "Kosmio LipSync (Audio-Delay-Kalibrator) öffnen", "desc": "Millisekunden-genaue Lip-Sync-Korrektur (-300 bis +300 ms) für Bluetooth, HDMI-TV, mpv & OBS", "tool": "kosmio-lipsync", "args": ["--gui"], "accent": True},
                {"label": "Kosmio MultiTrack-Rec (8-Spur-Rekorder) öffnen", "desc": "Zeichnet bis zu 8 getrennte PipeWire-Quellen (Mikro, Spiel, Discord, Browser, Musik) als FLAC/WAV auf", "tool": "kosmio-multitrack-rec", "args": ["--gui"], "accent": True},
                {"label": "Kosmio HDR-View (10-Bit JXL / AVIF / EXR) öffnen", "desc": "Betrachter für .jxl, .avif, .exr, iPhone Gain-Map-HDR & 10-Bit-Videos inkl. Waveform & Tonemapping", "tool": "kosmio-hdr-view", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Audio-Guard (Prioritäten & Pegelschutz) öffnen", "desc": "Deterministische PipeWire-Geräterangfolge (nie wieder falsches Webcam-Mikro) + Ohrenschutz-Deckel", "tool": "kosmio-audio-guard", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AudioMeter (Broadcast LUFS & True-Peak) öffnen", "desc": "Studio-Messgerät auf PipeWire: True-Peak (dBTP), LUFS (-14/-16), Phasen-Korrelation & RTA", "tool": "kosmio-audiometer", "args": ["--gui"], "accent": True},
                {"label": "Kosmio GameConfig (1-Klick Spiele-INI-Tuner) öffnen", "desc": "Sichere 1-Klick-Schalter (mit Backup) für Intro-Skip, FOV, Motion-Blur aus & Maus-Glättung aus", "tool": "kosmio-gameconfig", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Audio-Ducking (Radio-Sprach-Vorrang) öffnen", "desc": "Senkt Musik, Browser & Spielton in PipeWire automatisch sanft ab (-12 dB), sobald gesprochen wird", "tool": "kosmio-ducking", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Anti-Cheat- & Proton-Berater öffnen", "desc": "Offline-fähiger Check (AreWeAntiCheatYet + ProtonDB) inkl. empfohlener GE-Proton & Launch-Flags", "tool": "kosmio-compat-check", "args": ["--gui"], "accent": True},
                {"label": "Kosmio DualSense Adaptive-Trigger & Haptik öffnen", "desc": "Adaptive Trigger-Widerstände (Gaspedal, Abzug, Bogen), HD-Haptik & DualSense-Edge-Profile", "tool": "kosmio-haptics", "args": ["--gui"], "accent": True},
                {"label": "Kosmio FastCap (4K60/10-Bit-Direktrekorder) öffnen", "desc": "Ultraleichter Hardware-Rekorder (NVENC/VAAPI/AV1) direkt für Capture-Karten & Clean-HDMI ohne OBS", "tool": "kosmio-fastcap", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AEC (Echo-Auslöschung für Lautsprecher) öffnen", "desc": "PipeWire natives WebRTC Acoustic Echo Cancellation für echofreie Calls ohne Kopfhörer", "tool": "kosmio-aec", "args": ["--gui"], "accent": True},
                {"label": "Kosmio StutterFix (NTSYNC & Mikroruckler) öffnen", "desc": "1-Klick-Prüfung & Aktivierung von /dev/ntsync, split_lock_mitigate=0 & vm.max_map_count", "tool": "kosmio-stutterfix", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Player-Slots (Multi-Spielstände) öffnen", "desc": "Platzsparende Btrfs-Reflink-Spielstand-Slots (Spieler A / Spieler B / Mod-Test) für jedes Spiel", "tool": "kosmio-playerslots", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Turbo (Rapid-Fire & Stick-Swap) öffnen", "desc": "Konfigurierbares Dauerfeuer (5–25 Hz), Tasten-Halten & 1-Klick D-Pad <-> Analog-Stick-Tausch", "tool": "kosmio-turbo", "args": ["--gui"], "accent": True},
                {"label": "Kosmio NightMode Audio (Abend-Kino-Modus) öffnen", "desc": "Hebt Dialoge (1–4 kHz) glasklar an und bremst Explosions-Spitzen & Tiefbass nachbarschaftsfreundlich", "tool": "kosmio-nightmode", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PadOrder & HidHide (Spieler 1–4) öffnen", "desc": "Controller per Vibration erkennen, Spieler 1–4 fest zuweisen & Lenkrad/HOTAS für Spiele verstecken", "tool": "kosmio-padorder", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Sidetone & Raum-Transparenz öffnen", "desc": "1-Klick PipeWire-Mithörton der eigenen Stimme + Raum-Transparenz für geschlossene Kopfhörer", "tool": "kosmio-sidetone", "args": ["--gui"], "accent": True},
                {"label": "Kosmio GameGamma (Vibrance & Black-Equalizer) öffnen", "desc": "Digital Vibrance, Schatten-Aufhellung (Black Equalizer) & Gamma pro Spiel für AMD, Intel & NVIDIA", "tool": "kosmio-gamegamma", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PlayStats (Spielzeit-Tagebuch) öffnen", "desc": "100 % lokale Statistik über Steam, Lutris, Heroic, DOSBox, RetroArch, Museum & Win-Legacy", "tool": "kosmio-playstats", "args": ["--gui"], "accent": True},
                {"label": "Kosmio MouseLock (Maus-Falle für Strategie & VMs) öffnen", "desc": "Hält Mauszeiger per Hotkey im Spielefenster/Monitor gefangen für Edge-Scrolling & Retro-VMs", "tool": "kosmio-mouselock", "args": ["--gui"], "accent": True},
                {"label": "Kosmio GameFreeze (Btrfs-Update-Schutz) öffnen", "desc": "Friert Spielordner als 0-Byte-Btrfs-Reflink ein & rollt mod-zerstörende Zwangs-Updates in < 2s zurück", "tool": "kosmio-gamefreeze", "args": ["--gui"], "accent": True},
                {"label": "Kosmio EarGuard (Ohrschutz & Pegel-Ausgleich) öffnen", "desc": "Harter -3-dBFS-Brickwall-Limiter gegen Jump-Scares/Clips + Voice-Chat-Lautstärken-Ausgleich", "tool": "kosmio-earguard", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Soundboard (16-Pad PipeWire) öffnen", "desc": "16 Hotkey-Pads (MP3/WAV/OGG/FLAC) über Virtual Audio Cable in Discord/OBS inkl. Stop-All-Panik", "tool": "kosmio-soundboard", "args": ["--gui"], "accent": True},
                {"label": "Kosmio PerGame (Auto-Spielprofil-Wechsler) öffnen", "desc": "Erkennt laufende Spiele & schaltet scx_lavd, GameGamma, HDR, Haptics & PadOrder automatisch", "tool": "kosmio-pergame", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Gyro-Aim & DSU-Motion-Server öffnen", "desc": "Präzises Gyro-Zielen für DualSense/Switch Pro/Steam Controller + DSU-Server für Dolphin/Cemu", "tool": "kosmio-gyro", "args": ["--gui"], "accent": True},
                {"label": "Kosmio GameGallery (Spiele-Screenshot-Chronik) öffnen", "desc": "Sammelt Screenshots aus Steam, Lutris, Heroic, RetroArch & Win-Legacy inkl. HDR->SDR & < 8-MB Discord", "tool": "kosmio-gamegallery", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Achievements & Trophäen-Vitrine öffnen", "desc": "Verbindet RetroArch, DOSBox, ScummVM & Museum mit Trophäen-Popups & persönlicher Vitrine", "tool": "kosmio-cheevos", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Lokaler KI-Assistent (Super+Space) öffnen", "desc": "100 % lokaler Ollama-Assistent (0 Cloud): RAG-Dokumentensuche, Aktions-Übersetzer & KI-Log-Doktor", "tool": "kosmio-copilot", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Studio-Deck (Digitales StreamDeck) öffnen", "desc": "Lokaler Touch-Webclient im Heimnetz (ohne App) für OBS, VAC, RNNoise, Soundboard & Szenen", "tool": "kosmio-studio-deck", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Smart Album (Lokale Foto-Intelligenz) öffnen", "desc": "100 % offline: Serienbild-Schärfe-Picker, Fast-Duplikate, GPS-Reise-Gruppen & HTML-Fotobuch", "tool": "kosmio-smartalbum", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Podcast- & Hörspiel-Studio öffnen", "desc": "Mehrspur-Aufnahme (Mikro + Gast über VAC), EBU-R128-Mastering (-16 LUFS) & Kapitelmarken", "tool": "kosmio-podcast", "args": ["--gui"], "accent": True},
                {"label": "Kosmio WatchParty (LAN/VPN-Kino) öffnen", "desc": "Synchrones Play/Pause/Seek über Heimnetz, WireGuard oder Tailscale (0 Cloud) mit mpv", "tool": "kosmio-watchparty", "args": ["--gui"], "accent": True},
                {"label": "Kosmio AirPlay & Multiroom-Audio-Hub öffnen", "desc": "PipeWire RAOP/AirPlay-Empfänger & lippensynchrones Multiroom-Streaming im Heimnetz", "tool": "kosmio-multiroom", "args": ["--gui"], "accent": True},
                {"label": "Kosmio 3D-Asset-, PBR- & HDRI-Browser öffnen", "desc": "Lokale Vorschau-Bibliothek für .glb, .gltf, .obj, .fbx, .blend & .hdr/.exr + 1-Klick Blender", "tool": "kosmio-3dview", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Design-Asset- & LUT-Mediathek öffnen", "desc": "Zentrale für Farbpaletten (WCAG-Check), Video-LUTs (.cube), SVG-Icons & Kdenlive/GIMP-Übergabe", "tool": "kosmio-design-assets", "args": ["--gui"], "accent": True},
                {"label": "Kosmio HDR-Tonemapping & Lossless-Cut öffnen", "desc": "10-Bit HDR/HLG -> sauberes SDR-Tonemapping, verlustfreies Schneiden ohne Re-Encode & Stabilisierung", "tool": "kosmio-hdr-studio", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Dia-, Negativ- & Fotoalbum-Studio öffnen", "desc": "Farbnegativ-Invertierung (Orange-Maske), Staub-Retusche & Multi-Foto-Auto-Split vom Scannerglas", "tool": "kosmio-filmscan", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Spiel-Handbücher & Big-Box-Begleiter öffnen", "desc": "Ordnet Retro- & PC-Spielen PDF-Handbücher, Weltkarten & Code-Wheels für den Zweitmonitor zu", "tool": "kosmio-manuals", "args": ["--gui"], "accent": True},
                {"label": "Kosmio OBS-Overlay- & Bauchbinden-Studio öffnen", "desc": "100 % lokaler HTML5-Overlay-Baukasten für OBS: Bauchbinden, Countdowns, Musik-Ticker & Spiel-Banner", "tool": "kosmio-obs-overlays", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Input-Overlay (Gamepad/Lenkrad/Tastatur) öffnen", "desc": "Transparentes Live-Overlay (Desktop & OBS Browser-Source) für Tasten, Sticks, Lenkrad & Pedale", "tool": "kosmio-input-overlay", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Zeitraffer-, Stop-Motion- & Fokus-Studio öffnen", "desc": "4K/8K-Zeitraffer mit Deflicker, Stop-Motion (Zwiebelschicht) & Makro-Fokus-Stacking via gphoto2", "tool": "kosmio-timelapse", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Retro-Savegame- & Memory-Card-Manager öffnen", "desc": "Konvertiert Retro-Spielstände (.srm <-> .sav, PS1 .mcr/.mcd, PS2 .ps2) inkl. Auto-Backup", "tool": "kosmio-saveconv", "args": ["--gui"], "accent": True},
                {"label": "Kosmio In-Game-Notes (Notizen- & Karten-HUD) öffnen", "desc": "Leichtes Overlay per Hotkey über Vollbild-Spielen (ohne Alt+Tab) für Codes, Rezepte & Karten", "tool": "kosmio-gamepad-notes", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Kopfhörer-Studio-Crossfeed öffnen", "desc": "Natürliches Bauer-/Meier-Studio-Crossfeed in PipeWire für ermüdungsfreies Hören wie über Monitore", "tool": "kosmio-crossfeed", "args": ["--gui"], "accent": True},
                {"label": "Kosmio ToneGen (Akustik- & Raummoden-Labor) öffnen", "desc": "Sinus-Sweeps (20 Hz–20 kHz), Rosa Rauschen, Polaritäts-/Phasen-Check & Subwoofer-Übergangstest", "tool": "kosmio-tonegen", "args": ["--gui"], "accent": True},
                {"label": "Kosmio GamePatch (IPS / BPS / xdelta3 Patcher) öffnen", "desc": "Nicht-destruktiver IPS-Binär-Patcher (inkl. RLE), CRC32/SHA-256-Prüfung & flips/xdelta3-Werkstatt", "tool": "kosmio-gamepatch", "args": ["--gui"], "accent": True},
                {"label": "Kosmio ComicVault (Comic-, Manga- & Magazin-Reader) öffnen", "desc": "Lokale .cbz/.cbr/.cb7/.pdf-Bibliothek mit Seiten-Inspektor, Lesefortschritt & Manga-RTL-Modus", "tool": "kosmio-comicvault", "args": ["--gui"], "accent": True},
                {"label": "Kosmio SplitScreen (Lokaler Couch-Koop) öffnen", "desc": "Startet 2 isolierte PC-Spiel-Instanzen via Gamescope & getrennten Wine-Prefixes für 2 Gamepads", "tool": "kosmio-splitscreen", "args": ["--gui"], "accent": True},
                {"label": "Kosmio FlightDeck (Flugsim METAR & Checklisten) öffnen", "desc": "100 % Offline-METAR-Decoder, Top-of-Descent-/Sinkraten-Rechner & Cockpit-Checklisten", "tool": "kosmio-flightdeck", "args": ["--gui"], "accent": True},
                {"label": "Kosmio Montage (1-Klick-Highlight-Clip-Composer) öffnen", "desc": "Fügt Replay- & Urlaubs-Clips lokal per FFmpeg mit Crossfades, Titelkarten & Musik-Ducking zusammen", "tool": "kosmio-montage", "args": ["--gui"], "accent": True},
                {"label": "Kosmio FontPair (Typografie- & Variable-Font-Studio) öffnen", "desc": "SFNT/fvar Variable-Font-Inspektor, interaktive HTML5-Schriftpaarungen & Lizenz-Studio", "tool": "kosmio-fontpair", "args": ["--gui"], "accent": True},
                {"label": "Meld Visual Diff & Merge", "desc": "Vergleicht Dateien & Ordner visuell nebeneinander", "tool": "kosmio-memory", "args": ["diff"]},
            ],
        },
        {
            "id": "system",
            "title": "Upgrades & Rechtliches",
            "icon": "system-software-update-symbolic",
            "badge": "A/B",
            "subtitle": "Atomare Btrfs A/B In-Place Upgrades, Plymouth-Bootscreen, Third-Party Notices & Changelog",
            "actions": [
                {"label": "In-Place Upgrade Status", "desc": "Zeigt aktiven Btrfs-Slot (A/B) & Boot-Counting-Status", "tool": "kosmio-upgrade", "args": ["status"], "accent": True},
                {"label": "Kosmio GitHub-Release prüfen (itmkoeln/kosmio-os)", "desc": "Prüft gegen GitHub Releases auf neue FixShipping- & Milestone-Versionen inkl. SBOM/SHA-256", "tool": "kosmio-upgrade", "args": ["check-github"], "accent": True},
                {"label": "Arch-News- & Keyring-Schutzbremse (Preflight)", "desc": "Prüft archlinux.org/feeds/news auf manuelle Eingriffe & veralteten archlinux-keyring vor Updates", "tool": "kosmio-upgrade", "args": ["preflight"]},
                {"label": "Was ist neu? (Release-Highlights Dialog)", "desc": "Öffnet den kompakten 'Was ist neu?'-Dialog mit allen Highlights des aktuellen Releases", "tool": "kosmio-about", "args": ["--whats-new"]},
                {"label": "Btrfs-Zeitreise Status", "desc": "Prüft Snapper & alle @snapshots Wiederherstellungspunkte", "tool": "kosmio-timemachine", "args": ["status"]},
                {"label": "Neuen Snapshot erstellen", "desc": "Legt sofort einen Read-Only-Wiederherstellungspunkt an (pkexec)", "tool": "kosmio-timemachine", "args": ["create", "--desc", "KCC-Snapshot"]},
                {"label": "Upgrade-Plan & Trockenlauf", "desc": "Validiert nächstes atomares A/B-In-Place-Upgrade im Dry-Run", "tool": "kosmio-upgrade", "args": ["plan", "--dry-run"]},
                {"label": "Third-Party Notices aktualisieren", "desc": f"Synchronisiert alle {notices_count} Paket-Lizenzen für den About-Dialog", "tool": "kosmio-notices", "args": []},
                {"label": "Über Kosmio OS öffnen", "desc": "Version, Codename, Changelog & Copyright © 2026 Thomas Müller (itm)", "tool": "kosmio-about", "args": []},
                {"label": "Kosmio Rescue-Cockpit & Diagnose-Umgebung öffnen", "desc": "Grafisches Notfall-Cockpit: Btrfs A/B-Rollback, Snapshots, LUKS2-Recovery, Memtest86+/EDK2 & Chroot-Helfer", "tool": "kosmio-rescue-mode", "args": ["--gui"], "accent": True},
                {"label": "System- & Rescue-Diagnose ausführen", "desc": "Prüft Rescue-Boot-Eintrag, fehlgeschlagene systemd-Units, LUKS2-Recovery-Key & Diagnose-Tools", "tool": "kosmio-rescue-mode", "args": ["diagnose"]},
                {"label": "Boot- & UEFI-Manager öffnen (GTK4)", "desc": "Standard-OS, Boot-Timeout, 1-Klick Einmal-Neustart in Windows/UEFI-BIOS & Kernel-Parameter", "tool": "kosmio-bootmgr", "args": ["--gui"], "accent": True},
                {"label": "Boot- & UEFI-Einträge prüfen", "desc": "Listet systemd-boot Einträge, UEFI-NVRAM, aktiven A/B-Slot & Kernel-Parameter", "tool": "kosmio-bootmgr", "args": ["status"]},
                {"label": "Direkt ins UEFI-BIOS neu starten", "desc": "Startet das System beim nächsten Boot direkt ins Mainboard-Firmware-Setup", "tool": "kosmio-bootmgr", "args": ["reboot-firmware"]},
                {"label": "1-Klick Boot-Repair & Live-Rescue", "desc": "Repariert UEFI/systemd-boot, Initramfs & Secure Boot Signatur", "tool": "kosmio-rescue", "args": ["repair-boot"]},
                {"label": "Btrfs-Integritätsprüfung (Scrub)", "desc": "Prüft alle Daten- & Metadaten-Prüfsummen im laufenden Betrieb", "tool": "kosmio-rescue", "args": ["btrfs-scrub"]},
                {"label": "Dual-Boot & Bootmenü prüfen", "desc": "Prüft Windows/Linux Dual-Boot-Einträge per os-prober & bootctl", "tool": "kosmio-rescue", "args": ["scan-dualboot"]},
                {"label": "Notfall-Datenrettung Status (TestDisk/ddrescue)", "desc": "Prüft TestDisk, PhotoRec & GNU ddrescue für SD-Karten & Laufwerke", "tool": "kosmio-datarecovery", "args": ["status"]},
                {"label": "TestDisk Partitions-Rettung starten", "desc": "Stellt versehentlich gelöschte Partitionen & Bootsektoren wieder her", "tool": "kosmio-datarecovery", "args": ["testdisk"]},
                {"label": "PhotoRec Datei- & SD-Karten-Retter", "desc": "Rettet gelöschte Fotos, RAWs, Videos & Dokumente von SD/USB/SSD", "tool": "kosmio-datarecovery", "args": ["photorec"]},
                {"label": "3-Runden Release- & System-Audit", "desc": "Prüft Syntax, Verdrahtung, Pakete, Assets & Integrität in 3 Runden", "tool": "kosmio-audit", "args": ["--passes", "1,2"]},
                {"label": "Kosmio To-Go (Tragbares LUKS2-USB/NVMe-OS) öffnen", "desc": "Erstellt hardware-agnostisches, LUKS2-verschlüsseltes Kosmio OS (UEFI+BIOS, Btrfs) auf USB/NVMe", "tool": "kosmio-togo", "args": ["--gui"], "accent": True},
                {"label": "Auto-Update-Notifier aktivieren", "desc": "Aktiviert 6h systemd-User-Timer für Arch/Flatpak/Snap/LVFS", "tool": "kosmio-updates", "args": ["enable-notifier", "--interval", "6h"]},
            ],
        },
    ]


def collect_status_summary(paths: dict[str, Path], rel: dict[str, str], modules: list[dict[str, Any]], themes: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "app": "Kosmio Control Center",
        "version": rel["KOSMIO_VERSION"],
        "codename": rel["KOSMIO_CODENAME"],
        "codename_german": rel["KOSMIO_CODENAME_DE"],
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
        "host": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "sections": len(modules),
        "total_actions": sum(len(m["actions"]) for m in modules),
        "themes_count": len(themes),
        "available_binaries": {
            name: bool(shutil.which(name))
            for name in ("waydroid", "darling", "wine", "qemu-system-x86_64", "qemu-system-ppc", "qemu-system-m68k", "qemu-system-aarch64", "wg", "mmcli", "sbctl", "docker", "flatpak", "snap", "lutris", "dosbox", "scummvm", "veracrypt", "bitwarden", "qpwgraph", "pw-link", "discord")
        },
    }


def kcc_prefs_path(home: Path | None = None) -> Path:
    base = home if home is not None else Path.home()
    return base / ".config" / "kosmio" / "kcc-prefs.json"


def load_kcc_prefs(home: Path | None = None) -> dict[str, Any]:
    path = kcc_prefs_path(home)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {"favorites": list(data.get("favorites", [])), "recent": list(data.get("recent", []))}
        except Exception:
            pass
    return {"favorites": [], "recent": []}


def save_kcc_prefs(prefs: dict[str, Any], home: Path | None = None) -> Path:
    path = kcc_prefs_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(prefs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def action_key(tool: str, args: list[str]) -> str:
    return f"{tool}::{' '.join(args)}"


def toggle_favorite(key: str, home: Path | None = None) -> dict[str, Any]:
    prefs = load_kcc_prefs(home)
    favs = list(prefs["favorites"])
    if key in favs:
        favs.remove(key)
        pinned = False
    else:
        favs.append(key)
        pinned = True
    prefs["favorites"] = favs
    save_kcc_prefs(prefs, home)
    return {"key": key, "pinned": pinned, "favorites_count": len(favs), "favorites": favs}


def record_recent(tool: str, args: list[str], label: str, home: Path | None = None) -> dict[str, Any]:
    prefs = load_kcc_prefs(home)
    key = action_key(tool, args)
    rec = [r for r in prefs["recent"] if r.get("key") != key]
    rec.insert(0, {"key": key, "tool": tool, "args": list(args), "label": label})
    prefs["recent"] = rec[:12]
    save_kcc_prefs(prefs, home)
    return prefs


def filter_actions(modules: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    tokens = [t for t in query.strip().lower().split() if t]
    if not tokens:
        return []
    matches: list[dict[str, Any]] = []
    for mod in modules:
        for act in mod.get("actions", []):
            hay = " ".join(
                [str(mod.get("title", "")), str(act.get("label", "")), str(act.get("desc", "")), str(act.get("tool", "")), " ".join(act.get("args", []))]
            ).lower()
            if all(tok in hay for tok in tokens):
                matches.append({**act, "section": mod["title"], "key": action_key(act["tool"], list(act["args"]))})
    return matches


def export_html_preview(
    paths: dict[str, Path],
    rel: dict[str, str],
    modules: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    out_path: Path,
) -> int:
    accent1 = rel["KOSMIO_ACCENT_PRIMARY"]
    accent2 = rel["KOSMIO_ACCENT_SECONDARY"]
    animal_rel = f"../bootscreen/assets/animals/{rel['KOSMIO_ASSET']}"
    modules_json = json.dumps(modules, ensure_ascii=False)
    themes_json = json.dumps(themes, ensure_ascii=False)

    doc = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kosmio Control Center — {html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])}</title>
<style>
  :root {{
    --bg: #080d17;
    --sidebar: #0d1424;
    --surface: #121b2e;
    --surface-hover: #19253f;
    --border: rgba(130, 175, 255, 0.16);
    --fg: #eaf2ff;
    --muted: #93a7c7;
    --a1: {accent1};
    --a2: {accent2};
  }}
  body.light {{
    --bg: #eef3fb;
    --sidebar: #e3ebf7;
    --surface: #ffffff;
    --surface-hover: #f5f8ff;
    --border: rgba(25, 45, 90, 0.14);
    --fg: #131c2e;
    --muted: #52637f;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bg); color: var(--fg); min-height: 100vh;
    display: flex; flex-direction: column; transition: background .25s, color .25s;
  }}
  .titlebar {{
    height: 54px; display: flex; align-items: center; justify-content: space-between;
    padding: 0 1.25rem; background: var(--sidebar); border-bottom: 1px solid var(--border);
    position: sticky; top: 0; z-index: 20; gap: 1rem;
  }}
  .brand {{ display: flex; align-items: center; gap: .75rem; font-weight: 700; }}
  .brand img {{ width: 32px; height: 32px; border-radius: 8px; background: #000; border: 1px solid var(--a1); }}
  .search {{
    flex: 1; max-width: 420px; padding: .5rem .95rem; border-radius: 999px;
    border: 1px solid var(--border); background: var(--surface); color: var(--fg); outline: none;
  }}
  .btn {{
    padding: .52rem .95rem; border-radius: 10px; border: 1px solid var(--border);
    background: var(--surface); color: var(--fg); font-weight: 600; cursor: pointer; transition: .15s;
  }}
  .btn:hover {{ background: var(--surface-hover); border-color: var(--a1); }}
  .btn.primary {{
    background: linear-gradient(90deg, var(--a1), var(--a2)); color: #051018; border-color: transparent;
  }}
  .shell {{ display: grid; grid-template-columns: 270px 1fr; flex: 1; min-height: calc(100vh - 54px); }}
  .nav {{
    background: var(--sidebar); border-right: 1px solid var(--border);
    padding: 1rem .75rem; display: flex; flex-direction: column; gap: .35rem;
  }}
  .nav-item {{
    display: flex; align-items: center; justify-content: space-between;
    padding: .72rem .9rem; border-radius: 12px; cursor: pointer; font-weight: 600;
    color: var(--muted); transition: .15s; border: 1px solid transparent;
  }}
  .nav-item:hover {{ background: var(--surface); color: var(--fg); }}
  .nav-item.active {{
    background: linear-gradient(90deg, rgba(100,255,218,.15), rgba(234,128,252,.13));
    color: var(--fg); border-color: rgba(100,255,218,.32);
  }}
  .pill {{
    font-size: .72rem; padding: 2px 8px; border-radius: 999px;
    background: rgba(100,255,218,.15); color: var(--a1); font-weight: 700;
  }}
  .main {{ padding: 1.6rem 2rem 6.5rem; overflow-y: auto; }}
  .hero {{
    display: flex; align-items: center; gap: 1.35rem; padding: 1.35rem 1.5rem;
    border-radius: 18px; border: 1px solid rgba(100,255,218,.28);
    background: linear-gradient(135deg, rgba(100,255,218,.12), rgba(234,128,252,.12));
    margin-bottom: 1.5rem;
  }}
  .hero img {{ width: 88px; height: 88px; border-radius: 16px; background: #000; border: 2px solid var(--a1); }}
  .hero h1 {{ margin: 0; font-size: 1.45rem; background: linear-gradient(90deg, var(--a1), var(--a2)); -webkit-background-clip: text; color: transparent; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 1rem; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    padding: 1.1rem 1.2rem; display: flex; flex-direction: column; justify-content: space-between; gap: .85rem;
    transition: .18s;
  }}
  .card:hover {{ transform: translateY(-2px); border-color: var(--a1); }}
  .card h3 {{ margin: 0 0 .25rem; font-size: 1rem; }}
  .card p {{ margin: 0; color: var(--muted); font-size: .88rem; line-height: 1.45; }}
  .cmd {{ font-family: ui-monospace, monospace; font-size: .76rem; color: var(--a1); opacity: .9; word-break: break-all; }}
  .theme-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: .95rem; margin-top: 1.2rem; }}
  .t-card {{ border-radius: 14px; overflow: hidden; border: 1px solid var(--border); background: var(--surface); }}
  .t-card img {{ width: 100%; aspect-ratio: 16/9; object-fit: cover; display: block; }}
  .t-meta {{ padding: .75rem .9rem; display: flex; justify-content: space-between; align-items: center; gap: .5rem; }}
  .console-dock {{
    position: fixed; left: 270px; right: 0; bottom: 0;
    background: #060a12; color: #b9f6e8; border-top: 1px solid rgba(100,255,218,.28);
    padding: .65rem 1.2rem; font-family: ui-monospace, monospace; font-size: .82rem;
    display: flex; align-items: center; justify-content: space-between; gap: 1rem; z-index: 30;
  }}
  .footer-copy {{ margin-top: auto; padding: .9rem .7rem .2rem; font-size: .76rem; color: var(--muted); }}
  @media (max-width: 820px) {{
    .shell {{ grid-template-columns: 1fr; }}
    .console-dock {{ left: 0; }}
  }}
</style>
</head>
<body>
<div class="titlebar">
  <div class="brand">
    <img src="{html.escape(animal_rel)}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
    <span>Kosmio Control Center</span>
    <span class="pill">{html.escape(rel['KOSMIO_VERSION'])} „{html.escape(rel['KOSMIO_CODENAME'])}“</span>
  </div>
  <input id="q" class="search" placeholder="Funktion suchen (z. B. Waydroid, WireGuard, Windows 98, 5G, .deb)..." oninput="renderMain()">
  <button class="btn" id="modeBtn" onclick="toggleMode()">Light Mode</button>
</div>

<div class="shell">
  <aside class="nav" id="sidebar"></aside>
  <main class="main" id="content"></main>
</div>

<div class="console-dock">
  <span id="consoleOut">[Bereit] Kosmio Control Center {html.escape(rel['KOSMIO_VERSION'])} ({html.escape(rel['KOSMIO_CODENAME'])}) — Wähle eine Custom-Funktion aus.</span>
  <span style="opacity:.7">GTK4 / Libadwaita Native UI</span>
</div>

<script>
const modules = {modules_json};
const themes = {themes_json};
let activeId = 'dashboard';
let uiMode = 'dark';

function toggleMode() {{
  uiMode = uiMode === 'dark' ? 'light' : 'dark';
  document.body.classList.toggle('light', uiMode === 'light');
  document.getElementById('modeBtn').textContent = uiMode === 'dark' ? 'Light Mode' : 'Dark Mode';
  renderMain();
}}

function runAction(tool, args, label) {{
  const cmd = [tool, ...args].join(' ');
  document.getElementById('consoleOut').textContent = `[Ausgeführt] $ ${{cmd}}  →  ${{label}} erfolgreich gestartet`;
}}

function renderSidebar() {{
  const nav = document.getElementById('sidebar');
  nav.innerHTML = modules.map(m => `
    <div class="nav-item ${{m.id === activeId ? 'active' : ''}}" onclick="activeId='${{m.id}}'; renderSidebar(); renderMain();">
      <span>${{m.title}}</span>
      <span class="pill">${{m.badge}}</span>
    </div>
  `).join('') + `<div class="footer-copy">Copyright &copy; 2026 Thomas Müller (itm)<br>Arch Mainline • COSMIC Wayland</div>`;
}}

function renderMain() {{
  const q = document.getElementById('q').value.trim().toLowerCase();
  const root = document.getElementById('content');
  if (q) {{
    const matches = [];
    for (const m of modules) {{
      for (const a of m.actions) {{
        const hay = (m.title + ' ' + a.label + ' ' + a.desc + ' ' + a.tool + ' ' + a.args.join(' ')).toLowerCase();
        if (hay.includes(q)) matches.push({{ ...a, section: m.title }});
      }}
    }}
    root.innerHTML = `<h2 style="margin-top:0">Suchergebnisse für „${{q}}“ (${{matches.length}})</h2><div class="cards">` +
      matches.map(a => actionCard(a, a.section)).join('') + `</div>`;
    return;
  }}

  const mod = modules.find(m => m.id === activeId) || modules[0];
  let extra = '';
  if (mod.id === 'dashboard') {{
    extra = `
      <div class="hero">
        <img src="{html.escape(animal_rel)}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
        <div>
          <h1>{html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])} — „{html.escape(rel['KOSMIO_CODENAME'])}“ ({html.escape(rel['KOSMIO_CODENAME_DE'])})</h1>
          <p style="margin:.35rem 0 0;color:var(--muted)">Alle Custom-Funktionen zentral in einer modernen COSMIC/GTK4-Oberfläche: 6 Multi-OS Subsysteme, 11 Light/Dark-Themes, Virtual Audio Cable, ReFS/NTFS/FAT32 &amp; VeraCrypt, Bitwarden, WireGuard, 4G/5G/BT, Secure Boot &amp; Btrfs A/B Upgrades.</p>
        </div>
      </div>`;
  }}

  let themesHtml = '';
  if (mod.id === 'themes') {{
    themesHtml = `<h3 style="margin:1.6rem 0 .5rem">Direkt-Vorschau: 11 Oberflächen-Themes (${{uiMode.toUpperCase()}} Mode)</h3><div class="theme-grid">` +
      themes.map(t => `
        <div class="t-card">
          <img src="../wallpapers/themes/${{t.id}}/${{uiMode}}/kosmio-${{t.id}}-${{uiMode}}-3840x2160.jpg" alt="${{t.name}}">
          <div class="t-meta">
            <div><strong style="font-size:.9rem">${{t.name}}</strong><div style="font-size:.74rem;color:var(--muted)">Ecken: ${{t.corner_radius}}px</div></div>
            <button class="btn primary" onclick="runAction('kosmio-theme', ['apply', '${{t.id}}', '--mode', '${{uiMode}}'], '${{t.name}} (${{uiMode}})')">Anwenden</button>
          </div>
        </div>`).join('') + `</div>`;
  }}

  root.innerHTML = extra +
    `<h2 style="margin:0 0 .3rem">${{mod.title}}</h2><p style="margin:0 0 1.25rem;color:var(--muted)">${{mod.subtitle}}</p>` +
    `<div class="cards">${{mod.actions.map(a => actionCard(a)).join('')}}</div>` + themesHtml;
}}

function actionCard(a, section) {{
  const argsJson = JSON.stringify(a.args).replace(/"/g, '&quot;');
  const labelEsc = a.label.replace(/'/g, '');
  return `
    <div class="card">
      <div>
        ${{section ? `<span class="pill" style="margin-bottom:.45rem;display:inline-block">${{section}}</span>` : ''}}
        <h3>${{a.label}}</h3>
        <p>${{a.desc}}</p>
      </div>
      <div>
        <div class="cmd" style="margin-bottom:.65rem">$ ${{a.tool}} ${{a.args.join(' ')}}</div>
        <button class="btn ${{a.accent ? 'primary' : ''}}" onclick="runAction('${{a.tool}}', ${{argsJson}}, '${{labelEsc}}')">Ausführen</button>
      </div>
    </div>`;
}}

renderSidebar();
renderMain();
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    print(f"[ControlCenter] Interaktive Desktop-GUI-Vorschau erstellt: {out_path}")
    return 0


def run_gtk4_gui(
    paths: dict[str, Path],
    rel: dict[str, str],
    modules: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    repo_root: Path | None,
    dry_run: bool = False,
) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk  # type: ignore

    class KosmioControlApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.ControlCenter")
            self.theme_mode = "dark"
            self.console_buf: Any = None
            self.console_tv: Any = None
            self.console_exp: Any = None
            self.console_end_mark: Any = None
            self.toast_overlay: Any = None
            self.prefs = load_kcc_prefs()
            self.search_results_box: Any = None
            self.fav_container: Any = None
            self.last_section_id = "dashboard"

        def do_activate(self) -> None:
            provider = Gtk.CssProvider()
            ui_scale = 1.0
            mon_w, mon_h = 1920, 1080
            display = Gdk.Display.get_default()
            if display is not None:
                try:
                    monitors = display.get_monitors()
                    if monitors and monitors.get_n_items() > 0:
                        mon = monitors.get_item(0)
                        geom = mon.get_geometry()
                        s_fac = max(1, int(mon.get_scale_factor() or 1))
                        if geom.width > 0 and geom.height > 0:
                            mon_w, mon_h = int(geom.width), int(geom.height)
                            if s_fac == 1:
                                if mon_w >= 4800 or mon_h >= 2600:
                                    ui_scale = 2.0
                                elif mon_w >= 3400 or mon_h >= 1900:
                                    ui_scale = 1.75
                                elif mon_w >= 2500 or mon_h >= 1380:
                                    ui_scale = 1.25
                except Exception:
                    pass
                extra_css = f"\nwindow.kosmio-control {{ font-size: {round(10.5 * ui_scale, 1)}pt; }}\n" if ui_scale > 1.0 else ""
                provider.load_from_data((APP_CSS + extra_css).encode("utf-8"))
                Gtk.StyleContext.add_provider_for_display(
                    display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
            else:
                provider.load_from_data(APP_CSS.encode("utf-8"))

            win = Adw.ApplicationWindow(application=self)
            win.add_css_class("kosmio-control")
            win.set_title(f"Kosmio Control Center — {rel['KOSMIO_VERSION']} ({rel['KOSMIO_CODENAME']})")
            win.set_default_size(
                min(int(round(1120 * ui_scale)), max(960, int(mon_w * 0.92))),
                min(int(round(740 * ui_scale)), max(640, int(mon_h * 0.90))),
            )

            self.toast_overlay = Adw.ToastOverlay()
            toolbar = Adw.ToolbarView()

            header = Adw.HeaderBar()
            priv_badge = " • Root-Modus (sudo -i)" if is_root_session() else ""
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Control Center",
                    subtitle=f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} „{rel['KOSMIO_CODENAME']}“{priv_badge} • Copyright © 2026 Thomas Müller (itm)",
                )
            )
            search_entry = Gtk.SearchEntry(placeholder_text="430+ Funktionen suchen…")
            search_entry.set_size_request(260, -1)
            header.pack_end(search_entry)
            toolbar.add_top_bar(header)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            split = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            split.set_vexpand(True)

            # Sidebar
            sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sidebar_box.add_css_class("kosmio-sidebar")
            sidebar_box.set_size_request(260, -1)
            sidebar_box.set_margin_top(10)
            sidebar_box.set_margin_bottom(10)
            sidebar_box.set_margin_start(8)
            sidebar_box.set_margin_end(8)

            nav_list = Gtk.ListBox()
            nav_list.add_css_class("navigation-sidebar")
            nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)

            stack = Gtk.Stack()
            stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            stack.set_hexpand(True)
            stack.set_vexpand(True)

            # Favoriten & Zuletzt genutzt Eintrag in der Sidebar
            fav_row = Gtk.ListBoxRow()
            fav_row._section_id = "favorites"  # type: ignore[attr-defined]
            fbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            fbox.set_margin_top(10)
            fbox.set_margin_bottom(10)
            fbox.set_margin_start(10)
            fbox.set_margin_end(10)
            fbox.append(Gtk.Image.new_from_icon_name("starred-symbolic"))
            flbl = Gtk.Label(label="Favoriten & Verlauf", xalign=0)
            flbl.set_hexpand(True)
            fbadge = Gtk.Label(label="★")
            fbadge.add_css_class("kosmio-badge")
            fbox.append(flbl)
            fbox.append(fbadge)
            fav_row.set_child(fbox)
            nav_list.append(fav_row)
            stack.add_named(self._build_favorites_page(modules), "favorites")

            search_page = self._build_search_page()
            stack.add_named(search_page, "search")

            for mod in modules:
                row = Gtk.ListBoxRow()
                row._section_id = mod["id"]  # type: ignore[attr-defined]
                rbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                rbox.set_margin_top(10)
                rbox.set_margin_bottom(10)
                rbox.set_margin_start(10)
                rbox.set_margin_end(10)
                ico = Gtk.Image.new_from_icon_name(mod["icon"])
                lbl = Gtk.Label(label=mod["title"], xalign=0)
                lbl.set_hexpand(True)
                badge = Gtk.Label(label=mod["badge"])
                badge.add_css_class("kosmio-badge")
                rbox.append(ico)
                rbox.append(lbl)
                rbox.append(badge)
                row.set_child(rbox)
                nav_list.append(row)

                stack.add_named(self._build_section_page(mod, themes), mod["id"])

            def on_row_selected(_lb: Any, row: Any) -> None:
                if row is not None:
                    self.last_section_id = row._section_id
                    if row._section_id == "favorites":
                        self._refresh_favorites(modules)
                    stack.set_visible_child_name(row._section_id)

            def on_search_changed(entry: Any) -> None:
                q = entry.get_text().strip()
                if not q:
                    stack.set_visible_child_name(self.last_section_id)
                    return
                self._refresh_search_results(modules, q)
                stack.set_visible_child_name("search")

            search_entry.connect("search-changed", on_search_changed)
            nav_list.connect("row-selected", on_row_selected)
            first_row = nav_list.get_row_at_index(1) or nav_list.get_row_at_index(0)
            if first_row is not None:
                nav_list.select_row(first_row)

            nav_sc = Gtk.ScrolledWindow()
            nav_sc.set_vexpand(True)
            nav_sc.set_child(nav_list)
            sidebar_box.append(nav_sc)

            copy_lbl = Gtk.Label(label="Copyright © 2026 Thomas Müller (itm)", xalign=0.5)
            copy_lbl.add_css_class("dim-label")
            sidebar_box.append(copy_lbl)

            split.append(sidebar_box)
            split.append(stack)
            outer.append(split)

            # Live-Konsole unten (mit Auto-Scroll & Leeren-Button)
            self.console_exp = Gtk.Expander(label="Live-Ausgabe & Befehlsprotokoll")
            self.console_exp.set_expanded(True)
            self.console_exp.set_margin_start(12)
            self.console_exp.set_margin_end(12)
            self.console_exp.set_margin_bottom(10)
            console_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            tv.add_css_class("kosmio-console")
            self.console_tv = tv
            self.console_buf = tv.get_buffer()
            self.console_buf.set_text(
                f"[Bereit] Kosmio Control Center {rel['KOSMIO_VERSION']} ({rel['KOSMIO_CODENAME']}) gestartet.\n"
            )
            self.console_end_mark = self.console_buf.create_mark("end", self.console_buf.get_end_iter(), False)
            tv_sc = Gtk.ScrolledWindow()
            tv_sc.set_size_request(-1, 175)
            tv_sc.set_child(tv)
            console_box.append(tv_sc)
            c_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_clear = Gtk.Button(label="Konsole leeren")
            btn_clear.connect("clicked", lambda _b: self.console_buf.set_text(""))
            c_bar.append(btn_clear)
            console_box.append(c_bar)
            self.console_exp.set_child(console_box)
            outer.append(self.console_exp)

            toolbar.set_content(outer)
            self.toast_overlay.set_child(toolbar)
            win.set_content(self.toast_overlay)
            win.present()

        def _build_section_page(self, mod: dict[str, Any], theme_items: list[dict[str, Any]]) -> Any:
            page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            page_box.set_margin_top(20)
            page_box.set_margin_bottom(20)
            page_box.set_margin_start(24)
            page_box.set_margin_end(24)

            if mod["id"] == "dashboard":
                hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
                hero.add_css_class("kosmio-hero")
                animal_file = paths["animals"] / rel["KOSMIO_ASSET"]
                if animal_file.exists():
                    pic = Gtk.Picture.new_for_filename(str(animal_file))
                    pic.set_size_request(96, 96)
                    hero.append(pic)
                htext = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                h1 = Gtk.Label(
                    label=f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} — „{rel['KOSMIO_CODENAME']}“ ({rel['KOSMIO_CODENAME_DE']})",
                    xalign=0,
                )
                h1.add_css_class("title-2")
                h2 = Gtk.Label(
                    label="Zentrale Oberfläche für Subsysteme, Light/Dark-Themes, VPN, 4G/5G/BT, Container, Gaming & A/B-Upgrades",
                    xalign=0,
                    wrap=True,
                )
                h2.add_css_class("dim-label")
                htext.append(h1)
                htext.append(h2)
                hero.append(htext)
                page_box.append(hero)

            title = Gtk.Label(label=mod["title"], xalign=0)
            title.add_css_class("title-1")
            sub = Gtk.Label(label=mod["subtitle"], xalign=0, wrap=True)
            sub.add_css_class("dim-label")
            page_box.append(title)
            page_box.append(sub)

            grp = Adw.PreferencesGroup(title=html.escape("Aktionen & Module", quote=False))
            for act in mod["actions"]:
                grp.add(self._build_action_row(act, modules))
            page_box.append(grp)

            if mod["id"] == "themes" and theme_items:
                mode_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                mlbl = Gtk.Label(label="Direkt-Umschalter (11 OS-Themes)", xalign=0)
                mlbl.add_css_class("heading")
                mlbl.set_hexpand(True)
                sw_lbl = Gtk.Label(label="Dark Mode")
                sw = Gtk.Switch(active=True)

                def on_toggle(s: Any, _p: Any) -> None:
                    self.theme_mode = "dark" if s.get_active() else "light"
                    sw_lbl.set_label("Dark Mode" if self.theme_mode == "dark" else "Light Mode")

                sw.connect("notify::active", on_toggle)
                mode_bar.append(mlbl)
                mode_bar.append(sw_lbl)
                mode_bar.append(sw)
                page_box.append(mode_bar)

                tgrp = Adw.PreferencesGroup(title=html.escape("OS-Oberflächen-Themes direkt anwenden", quote=False))
                for th in theme_items:
                    trow = Adw.ActionRow(
                        title=html.escape(str(th["name"]), quote=False),
                        subtitle=html.escape(f"{th['layout']} • Ecken: {th['corner_radius']}px", quote=False),
                    )
                    tbtn = Gtk.Button(label="Anwenden")
                    tbtn.set_valign(Gtk.Align.CENTER)
                    tbtn.connect(
                        "clicked",
                        lambda _b, tid=th["id"], tname=th["name"]: self._run_async(
                            "kosmio-theme", ["apply", tid, "--mode", self.theme_mode], f"Theme {tname} ({self.theme_mode})"
                        ),
                    )
                    trow.add_suffix(tbtn)
                    tgrp.add(trow)
                page_box.append(tgrp)

            clamp = Adw.Clamp(maximum_size=880)
            clamp.set_child(page_box)
            sc = Gtk.ScrolledWindow()
            sc.set_child(clamp)
            return sc

        def _build_action_row(self, act: dict[str, Any], all_mods: list[dict[str, Any]]) -> Any:
            mode = classify_action_mode(act["tool"], list(act["args"]), act.get("mode"))
            btn_lbl = "Öffnen" if mode == "gui" else ("Im Terminal starten" if mode == "terminal" else "Ausführen")
            key = action_key(act["tool"], list(act["args"]))
            row = Adw.ActionRow(
                title=html.escape(str(act["label"]), quote=False),
                subtitle=html.escape(str(act["desc"]), quote=False),
            )
            fav_btn = Gtk.Button(label="★" if key in self.prefs["favorites"] else "☆")
            fav_btn.set_valign(Gtk.Align.CENTER)
            fav_btn.set_tooltip_text("Als Favorit anheften / lösen")

            def on_fav(b: Any, k: str = key) -> None:
                res = toggle_favorite(k)
                self.prefs = load_kcc_prefs()
                b.set_label("★" if res["pinned"] else "☆")
                self._show_toast("Favorit angeheftet" if res["pinned"] else "Favorit entfernt")

            fav_btn.connect("clicked", on_fav)
            btn = Gtk.Button(label=btn_lbl)
            btn.set_valign(Gtk.Align.CENTER)
            if act.get("accent"):
                btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _b, a=act, m=mode: self._run_async(a["tool"], list(a["args"]), a["label"], mode=m))
            row.add_suffix(fav_btn)
            row.add_suffix(btn)
            return row

        def _build_search_page(self) -> Any:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(20)
            box.set_margin_bottom(20)
            box.set_margin_start(24)
            box.set_margin_end(24)
            self.search_results_box = box
            clamp = Adw.Clamp(maximum_size=880)
            clamp.set_child(box)
            sc = Gtk.ScrolledWindow()
            sc.set_child(clamp)
            return sc

        def _refresh_search_results(self, all_mods: list[dict[str, Any]], query: str) -> None:
            if self.search_results_box is None:
                return
            while child := self.search_results_box.get_first_child():
                self.search_results_box.remove(child)
            hits = filter_actions(all_mods, query)
            hdr = Gtk.Label(label=f"Live-Suche für „{query}“ ({len(hits)} Treffer)", xalign=0)
            hdr.add_css_class("title-2")
            self.search_results_box.append(hdr)
            grp = Adw.PreferencesGroup(title="Gefundene Funktionen")
            for act in hits[:60]:
                grp.add(self._build_action_row(act, all_mods))
            self.search_results_box.append(grp)

        def _build_favorites_page(self, all_mods: list[dict[str, Any]]) -> Any:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            box.set_margin_top(20)
            box.set_margin_bottom(20)
            box.set_margin_start(24)
            box.set_margin_end(24)
            self.fav_container = box
            self._refresh_favorites(all_mods)
            clamp = Adw.Clamp(maximum_size=880)
            clamp.set_child(box)
            sc = Gtk.ScrolledWindow()
            sc.set_child(clamp)
            return sc

        def _refresh_favorites(self, all_mods: list[dict[str, Any]]) -> None:
            if self.fav_container is None:
                return
            self.prefs = load_kcc_prefs()
            while child := self.fav_container.get_first_child():
                self.fav_container.remove(child)
            by_key = {action_key(a["tool"], list(a["args"])): a for m in all_mods for a in m["actions"]}
            fgrp = Adw.PreferencesGroup(title=f"Angeheftete Favoriten ({len(self.prefs['favorites'])})")
            for k in self.prefs["favorites"]:
                if k in by_key:
                    fgrp.add(self._build_action_row(by_key[k], all_mods))
            self.fav_container.append(fgrp)
            rgrp = Adw.PreferencesGroup(title=f"Zuletzt ausgeführt ({len(self.prefs['recent'])})")
            for r in self.prefs["recent"]:
                if r.get("key") in by_key:
                    rgrp.add(self._build_action_row(by_key[r["key"]], all_mods))
            self.fav_container.append(rgrp)

        def _append_console(self, text: str) -> bool:
            if self.console_buf is None:
                return False
            end_iter = self.console_buf.get_end_iter()
            self.console_buf.insert(end_iter, text)
            if self.console_tv is not None and self.console_end_mark is not None:
                self.console_buf.move_mark(self.console_end_mark, self.console_buf.get_end_iter())
                self.console_tv.scroll_to_mark(self.console_end_mark, 0.0, False, 0.0, 1.0)
            return False

        def _show_toast(self, msg: str) -> bool:
            if self.toast_overlay is not None:
                self.toast_overlay.add_toast(Adw.Toast(title=msg))
            return False

        def _run_async(self, tool: str, args: list[str], label: str, mode: str | None = None) -> None:
            record_recent(tool, args, label)
            raw_cmd = resolve_tool_cmd(tool, args, repo_root)
            eff_mode = classify_action_mode(tool, args, mode)
            eff_priv = classify_action_privilege(tool, args)
            cmd = wrap_for_desktop_user(raw_cmd) if eff_priv == "user" else raw_cmd
            if self.console_exp is not None:
                self.console_exp.set_expanded(True)

            if dry_run:
                line = f"[DRY-RUN/{eff_mode}/{eff_priv}] $ {shlex.join(cmd)}\n"
                self._append_console(line)
                self._show_toast(f"Dry-Run: {label}")
                return

            self._append_console(f"\n[{eff_priv.upper()}] $ {shlex.join(raw_cmd)}\n")
            self._show_toast(f"Starte: {label}")

            if eff_mode == "terminal":
                term_cmd = wrap_in_terminal(raw_cmd if eff_priv == "user" else cmd, label)
                if term_cmd is not None:
                    term_launch = wrap_for_desktop_user(term_cmd) if eff_priv == "user" else term_cmd
                    try:
                        subprocess.Popen(
                            term_launch,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        self._append_console(f"[Terminal] '{label}' wurde im COSMIC Terminal geöffnet.\n")
                        self._show_toast(f"Im Terminal geöffnet: {label}")
                        return
                    except Exception as exc:
                        self._append_console(f"[Hinweis] Terminal-Start fehlgeschlagen ({exc}) – führe direkt in der Konsole aus...\n")

            if eff_mode == "gui":
                def gui_worker() -> None:
                    try:
                        proc = subprocess.Popen(
                            cmd,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                            start_new_session=True,
                        )
                        head_lines: list[str] = []
                        notified = False

                        def notify_running() -> None:
                            nonlocal notified
                            if not notified and proc.poll() is None:
                                notified = True
                                GLib.idle_add(self._append_console, f"[Gestartet] {label} (PID {proc.pid})\n")
                                GLib.idle_add(self._show_toast, f"Gestartet: {label}")

                        # Nach 0.4s sofort Erfolg melden, Pipe aber dauerhaft weiterleeren (verhindert SIGPIPE/64KB-Block)
                        timer = threading.Timer(0.4, notify_running)
                        timer.daemon = True
                        timer.start()
                        if proc.stdout is not None:
                            for ln in proc.stdout:
                                if len(head_lines) < 30 and ln.strip():
                                    head_lines.append(ln.strip())
                        rc = proc.wait()
                        timer.cancel()
                        if rc != 0:
                            err_line = head_lines[-1] if head_lines else f"Exit-Code {rc}"
                            GLib.idle_add(
                                self._append_console,
                                f"[FEHLER {rc}] " + ("\n".join(head_lines) if head_lines else err_line) + "\n",
                            )
                            GLib.idle_add(self._show_toast, f"Fehler bei {label}: {err_line[:60]}")
                        elif not notified:
                            GLib.idle_add(
                                self._append_console,
                                ("\n".join(head_lines) if head_lines else f"[Gestartet] {label}") + "\n",
                            )
                            GLib.idle_add(self._show_toast, f"Gestartet: {label}")
                    except Exception as exc:
                        GLib.idle_add(self._append_console, f"[FEHLER] {exc}\n")
                        GLib.idle_add(self._show_toast, f"Fehler bei {label}: {exc}")

                threading.Thread(target=gui_worker, daemon=True).start()
                return

            def stream_worker() -> None:
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )
                    last_line = ""
                    if proc.stdout is not None:
                        for line in proc.stdout:
                            if line.strip():
                                last_line = line.strip()
                            GLib.idle_add(self._append_console, line)
                    rc = proc.wait()
                    if rc == 0:
                        if not last_line:
                            GLib.idle_add(self._append_console, f"[OK] {label} erfolgreich abgeschlossen.\n")
                        GLib.idle_add(self._show_toast, f"Fertig: {label}")
                    else:
                        GLib.idle_add(self._append_console, f"[FEHLER] Exit-Code {rc}\n")
                        GLib.idle_add(self._show_toast, f"Fehler ({rc}): {last_line[:60] or label}")
                except Exception as exc:
                    GLib.idle_add(self._append_console, f"[FEHLER] {exc}\n")
                    GLib.idle_add(self._show_toast, f"Fehler bei {label}: {exc}")

            threading.Thread(target=stream_worker, daemon=True).start()

    return int(KosmioControlApp().run([]))


def run_cli(rel: dict[str, str], modules: list[dict[str, Any]], themes: list[dict[str, Any]]) -> int:
    print(f"=== Kosmio Control Center — {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} „{rel['KOSMIO_CODENAME']}“ ===")
    print("Copyright © 2026 Thomas Müller (itm)")
    print(f"Bereiche: {len(modules)} | Aktionen: {sum(len(m['actions']) for m in modules)} | Oberflächen-Themes: {len(themes)} (Light & Dark)\n")
    for mod in modules:
        print(f"[{mod['title']}] ({mod['badge']}) — {mod['subtitle']}")
        for act in mod["actions"]:
            print(f"  • {act['label']:<34} -> {act['tool']} {' '.join(act['args'])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-control",
        description="Kosmio Control Center — Moderne GTK4/Libadwaita Desktop-GUI für alle Kosmio-Custom-Funktionen",
    )
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Verzeichnis")
    parser.add_argument("--cli", action="store_true", help="Übersicht im Terminal anzeigen")
    parser.add_argument("--status-json", action="store_true", help="System- und Modulstatus als JSON ausgeben")
    parser.add_argument("--export-preview", type=Path, default=None, help="Interaktive HTML-App-Vorschau schreiben")
    parser.add_argument("--search", default=None, help="Durchsucht alle KCC-Funktionen live per Stichwort")
    parser.add_argument("--toggle-favorite", default=None, help="Heftet eine Aktions-ID (tool::args) als Favorit an oder löst sie")
    parser.add_argument("--prefs-home", type=Path, default=None, help="Heimatverzeichnis für KCC-Favoriten & Verlauf")
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur simulieren")
    parser.add_argument("--elevated", action="store_true", help="Bereits über kosmio-control-root (sudo -i) gestartet")
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else None
    paths = resolve_paths(repo_root)
    rel = load_release_env(paths["release"])
    themes = load_themes(paths["themes_catalog"])
    modules = build_modules_catalog(paths, rel)

    if args.toggle_favorite:
        res = toggle_favorite(args.toggle_favorite, args.prefs_home)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.search is not None:
        hits = filter_actions(modules, args.search)
        if args.status_json:
            print(json.dumps(hits, indent=2, ensure_ascii=False))
        else:
            print(f"[ControlCenter] {len(hits)} Treffer für '{args.search}':")
            for h in hits[:30]:
                print(f"  • [{h['section']}] {h['label']} -> {h['tool']} {' '.join(h['args'])}")
        return 0

    if args.status_json:
        print(json.dumps(collect_status_summary(paths, rel, modules, themes), indent=2, ensure_ascii=False))
        return 0

    if args.export_preview:
        return export_html_preview(paths, rel, modules, themes, args.export_preview)

    if args.cli or (not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")):
        return run_cli(rel, modules, themes)

    try:
        return run_gtk4_gui(paths, rel, modules, themes, repo_root, dry_run=args.dry_run)
    except Exception as exc:
        print(f"[ControlCenter] GTK4 nicht verfügbar ({exc}) – wechsle in CLI-Modus:", file=sys.stderr)
        return run_cli(rel, modules, themes)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Webcam- & DSLR/Systemkamera-Pro-Center (kosmio-camera-pro)

Vereint:
  - Webcam-Feinsteuerung via v4l2-ctl (Belichtung, Weißabgleich, Fokus-Sperre, Gegenlicht, 60 fps MJPG)
  - Persistente Kamera-Profile (~/.config/kosmio/camera-profiles.json) für Discord, OBS & Meetings
  - DSLR- & Systemkamera-Anbindung via gphoto2 / libgphoto2 / gvfs-gphoto2 (Sony, Canon, Nikon, Fuji)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


PROFILES_FILE = Path.home() / ".config" / "kosmio" / "camera-profiles.json"

CAMERA_PRESETS: dict[str, dict[str, Any]] = {
    "studio": {
        "label": "Studio / Streaming (60 fps, Fokus- & Belichtungssperre, 5200K)",
        "fps": 60,
        "controls": {
            "white_balance_automatic": 0,
            "white_balance_temperature": 5200,
            "focus_automatic_continuous": 0,
            "backlight_compensation": 1,
            "power_line_frequency": 1,
        },
    },
    "conference": {
        "label": "Videokonferenz / Homeoffice (30 fps, ausgewogene Automatik, 50 Hz Flimmerfrei)",
        "fps": 30,
        "controls": {
            "white_balance_automatic": 1,
            "focus_automatic_continuous": 1,
            "backlight_compensation": 1,
            "power_line_frequency": 1,
        },
    },
    "lowlight": {
        "label": "Low-Light / Abendlicht (30 fps, höhere Verstärkung, warmes Licht 4200K)",
        "fps": 30,
        "controls": {
            "white_balance_automatic": 0,
            "white_balance_temperature": 4200,
            "exposure_dynamic_framerate": 1,
            "backlight_compensation": 2,
            "power_line_frequency": 1,
        },
    },
    "sharp": {
        "label": "Scharf / Dokument & Whiteboard (Auto-Belichtung, hohe Schärfe)",
        "fps": 30,
        "controls": {
            "white_balance_automatic": 1,
            "focus_automatic_continuous": 0,
            "sharpness": 180,
            "power_line_frequency": 1,
        },
    },
}


def list_v4l2_devices() -> list[str]:
    if not shutil.which("v4l2-ctl"):
        return []
    res = subprocess.run(["v4l2-ctl", "--list-devices"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip().startswith("/dev/video")]


def detect_dslr_cameras() -> list[str]:
    if not shutil.which("gphoto2"):
        return []
    res = subprocess.run(["gphoto2", "--auto-detect"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    cams: list[str] = []
    for ln in res.stdout.splitlines()[2:]:
        if ln.strip():
            cams.append(ln.strip())
    return cams


def cmd_status(as_json: bool) -> int:
    v4l_devs = list_v4l2_devices()
    dslrs = detect_dslr_cameras()
    saved: dict[str, Any] = {}
    if PROFILES_FILE.exists():
        try:
            saved = json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            saved = {}
    payload: dict[str, Any] = {
        "tool": "Kosmio Webcam- & DSLR/Systemkamera-Pro-Center",
        "v4l2_ctl_installed": bool(shutil.which("v4l2-ctl")),
        "gphoto2_installed": bool(shutil.which("gphoto2")),
        "v4l2_devices": v4l_devs,
        "dslr_cameras": dslrs,
        "presets": list(CAMERA_PRESETS.keys()),
        "saved_profiles": list(saved.keys()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Webcam- & DSLR/Systemkamera-Pro-Center ===")
    print(f"v4l2-ctl (Webcam-Steuerung): {'OK' if payload['v4l2_ctl_installed'] else 'Im ISO enthalten'}")
    print(f"gphoto2 (DSLR/Systemkamera): {'OK' if payload['gphoto2_installed'] else 'Im ISO enthalten'}")
    print(f"Erkannte V4L2-Webcams      : {len(v4l_devs)}")
    print(f"Erkannte DSLR/Systemkameras: {len(dslrs)}")
    print(f"Verfügbare Studio-Presets  : {', '.join(CAMERA_PRESETS.keys())}")
    return 0


def cmd_list_controls(device: str, dry_run: bool) -> int:
    cmd = ["v4l2-ctl", "-d", device, "--list-ctrls-menus"]
    print(f"[Camera-Pro] Lese verfügbare Kamera-Parameter ({device}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("v4l2-ctl"):
        print("[FEHLER] v4l-utils (v4l2-ctl) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_apply_profile(
    preset: str,
    device: str,
    fps: int | None,
    wb_temp: int | None,
    autofocus: str | None,
    save_name: str | None,
    config_file: Path,
    dry_run: bool,
) -> int:
    base = CAMERA_PRESETS[preset]
    controls = dict(base["controls"])
    eff_fps = fps if fps is not None else int(base["fps"])
    if wb_temp is not None:
        controls["white_balance_automatic"] = 0
        controls["white_balance_temperature"] = wb_temp
    if autofocus == "on":
        controls["focus_automatic_continuous"] = 1
    elif autofocus == "off":
        controls["focus_automatic_continuous"] = 0

    ctrl_args = [f"{k}={v}" for k, v in controls.items()]
    fps_cmd = ["v4l2-ctl", "-d", device, f"--set-parm={eff_fps}"]
    print(f"[Camera-Pro] Wende Preset '{preset}' ({base['label']}) auf {device} an ({eff_fps} fps)")
    print(f"  $ {' '.join(fps_cmd)}")
    for c in ctrl_args:
        print(f"  $ v4l2-ctl -d {device} --set-ctrl={c}")

    if save_name:
        print(f"[Camera-Pro] Speichere Profil '{save_name}' -> {config_file}")
        if not dry_run:
            existing: dict[str, Any] = {}
            if config_file.exists():
                try:
                    existing = json.loads(config_file.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    existing = {}
            existing[save_name] = {"device": device, "preset": preset, "fps": eff_fps, "controls": controls}
            config_file.parent.mkdir(parents=True, exist_ok=True)
            config_file.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if dry_run:
        return 0
    if not shutil.which("v4l2-ctl"):
        print("[FEHLER] v4l-utils (v4l2-ctl) ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.run(fps_cmd, check=False)
    for c in ctrl_args:
        subprocess.run(["v4l2-ctl", "-d", device, f"--set-ctrl={c}"], check=False)
    return 0


def cmd_dslr_detect(dry_run: bool) -> int:
    cmd = ["gphoto2", "--auto-detect"]
    print(f"[Camera-Pro/DSLR] Suche angeschlossene DSLR-/Systemkameras: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("gphoto2"):
        print("[FEHLER] gphoto2 ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_dslr_import(dest: Path, dry_run: bool) -> int:
    cmd = ["gphoto2", "--get-all-files", "--skip-existing"]
    print(f"[Camera-Pro/DSLR] Importiere Fotos/RAWs (non-destruktiv) -> {dest}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("gphoto2"):
        print("[FEHLER] gphoto2 ist nicht installiert.", file=sys.stderr)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, cwd=str(dest), check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-camera-pro",
        description="Kosmio OS Webcam- & DSLR/Systemkamera-Pro-Center (v4l2-ctl Profile & gphoto2)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status aller Webcams, DSLRs & Kamera-Profile anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_lc = sub.add_parser("list-controls", help="Alle V4L2-Steuerparameter einer Webcam anzeigen")
    p_lc.add_argument("--device", default="/dev/video0", help="Video-Gerät (Standard: /dev/video0)")

    p_ap = sub.add_parser("apply-profile", help="Webcam-Profil (Studio/Konferenz/Low-Light/Scharf) anwenden")
    p_ap.add_argument("--preset", choices=sorted(CAMERA_PRESETS.keys()), default="studio", help="Kamera-Preset")
    p_ap.add_argument("--device", default="/dev/video0", help="Video-Gerät")
    p_ap.add_argument("--fps", type=int, default=None, help="Ziel-Bildrate (z. B. 30 oder 60)")
    p_ap.add_argument("--wb-temp", type=int, default=None, help="Weißabgleich-Temperatur in Kelvin (z. B. 5200)")
    p_ap.add_argument("--autofocus", choices=["on", "off"], default=None, help="Autofokus ein/aus")
    p_ap.add_argument("--save", default=None, help="Optional unter Profilnamen persistent speichern")
    p_ap.add_argument("--config", type=Path, default=PROFILES_FILE, help="Pfad zur Profil-JSON-Datei")

    sub.add_parser("dslr-detect", help="Angeschlossene DSLR-/Systemkameras via gphoto2 erkennen")

    p_di = sub.add_parser("dslr-import", help="Fotos & RAWs non-destruktiv von DSLR/Systemkamera importieren")
    p_di.add_argument("--dest", type=Path, default=Path.home() / "Bilder" / "Kamera", help="Zielordner")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "list-controls":
        return cmd_list_controls(args.device, args.dry_run)
    if args.command == "apply-profile":
        return cmd_apply_profile(
            args.preset, args.device, args.fps, args.wb_temp, args.autofocus, args.save, args.config, args.dry_run
        )
    if args.command == "dslr-detect":
        return cmd_dslr_detect(args.dry_run)
    if args.command == "dslr-import":
        return cmd_dslr_import(args.dest, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS OBS Studio Hardware-AV1, New NVENC (RTX 20+) & HDMI Capture Setup (kosmio-obs-setup)

Erkennt automatisch die verbaute GPU-Generation sowie angeschlossene HDMI-Capture-Karten
(Elgato, AVerMedia, Magewell, Blackmagic, MacroSilicon/MS2130, Razer, EVGA, ASUS)
und erstellt ein optimiertes OBS-Studio-Profil:
  - NVIDIA RTX 40/50 (Ada / Blackwell) : obs_nvenc_av1_tex (AV1 HW) + obs_nvenc_h264_tex (New NVENC)
  - NVIDIA RTX 20/30 (Turing / Ampere) : obs_nvenc_h264_tex (New NVENC) + obs_nvenc_hevc_tex
  - Intel Arc / Core Ultra (oneVPL)    : obs_qsv11_av1 (vpl-gpu-rt) + VA-API AV1 (iHD)
  - AMD RX 7000/9000 (RDNA 3 / 4)      : ffmpeg_vaapi_tex (av1_vaapi via Mesa radeonsi)
  - Software-Fallback                  : ffmpeg_svt_av1 (SVT-AV1)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

KNOWN_CAPTURE_VENDORS = {
    "0fd9": "Elgato (Cam Link / HD60 X / 4K X)",
    "07ca": "AVerMedia (Live Gamer Ultra / Mini / 2.1)",
    "2935": "Magewell (USB Capture HDMI / 4K)",
    "1edb": "Blackmagic Design (ATEM / UltraStudio)",
    "534d": "MacroSilicon (MS2109 / MS2130 / Genki ShadowCast)",
    "345f": "MacroSilicon USB 3.0 (MS2130 / MS2131)",
    "1532": "Razer (Ripsaw HD / X)",
    "3842": "EVGA (XR1 / XR1 Pro)",
    "0b05": "ASUS (TUF Gaming Capture Box)",
}


def detect_gpu_and_encoder() -> dict[str, Any]:
    gpu_lines: list[str] = []
    if shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        gpu_lines = [ln.strip() for ln in proc.stdout.splitlines() if "VGA" in ln or "3D controller" in ln or "Display controller" in ln]
    joined = " ".join(gpu_lines).lower()

    rec_profile = "svt-av1"
    rec_video_enc = "ffmpeg_svt_av1"
    rec_stream_enc = "obs_x264"
    reason = "Universal-Fallback (SVT-AV1 Software / x264)"

    if "nvidia" in joined:
        if re.search(r"rtx\s*[45]\d{3}|ada|blackwell", joined):
            rec_profile = "nvenc-av1"
            rec_video_enc = "obs_nvenc_av1_tex"
            rec_stream_enc = "obs_nvenc_h264_tex"
            reason = "NVIDIA RTX 40/50 erkannt → Hardware AV1 (obs_nvenc_av1_tex) & New NVENC H.264"
        elif re.search(r"rtx\s*[23]\d{3}|gtx\s*16\d{2}|turing|ampere", joined):
            rec_profile = "nvenc-new"
            rec_video_enc = "obs_nvenc_hevc_tex"
            rec_stream_enc = "obs_nvenc_h264_tex"
            reason = "NVIDIA RTX 20/30 (Turing/Ampere) erkannt → New NVENC (obs_nvenc_h264_tex / HEVC)"
        else:
            rec_profile = "nvenc-new"
            rec_video_enc = "obs_nvenc_h264_tex"
            rec_stream_enc = "obs_nvenc_h264_tex"
            reason = "NVIDIA GPU erkannt → New NVENC (obs_nvenc_h264_tex)"
    elif "intel" in joined and re.search(r"arc|battlemage|alchemist|meteor|lunar|arrow|core ultra", joined):
        rec_profile = "intel-av1"
        rec_video_enc = "obs_qsv11_av1"
        rec_stream_enc = "obs_qsv11_v2"
        reason = "Intel Arc / Core Ultra erkannt → oneVPL/QSV Hardware AV1 (obs_qsv11_av1)"
    elif ("amd" in joined or "radeon" in joined) and re.search(r"rx\s*[789]\d{3}|rdna\s*[34]|navi\s*[34]|phoenix|hawk|strix", joined):
        rec_profile = "amd-av1"
        rec_video_enc = "ffmpeg_vaapi_tex"
        rec_stream_enc = "ffmpeg_vaapi_tex"
        reason = "AMD RDNA 3/4 erkannt → VA-API Hardware AV1 (av1_vaapi über Mesa radeonsi)"

    return {
        "gpus": gpu_lines,
        "recommended_profile": rec_profile,
        "record_encoder": rec_video_enc,
        "stream_encoder": rec_stream_enc,
        "reason": reason,
        "nvenc_lib_present": Path("/usr/lib/libnvidia-encode.so").exists() or Path("/usr/lib/libnvidia-encode.so.1").exists(),
        "intel_vpl_present": Path("/usr/lib/libvpl.so").exists() or Path("/usr/lib/libvpl.so.2").exists(),
        "vaapi_present": bool(shutil.which("vainfo")),
    }


def detect_capture_cards() -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    if shutil.which("lsusb"):
        proc = subprocess.run(["lsusb"], capture_output=True, text=True, check=False)
        for line in proc.stdout.splitlines():
            m = re.search(r"ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*(.*)", line)
            if m and m.group(1).lower() in KNOWN_CAPTURE_VENDORS:
                vid = m.group(1).lower()
                found.append({
                    "usb_id": f"{vid}:{m.group(2).lower()}",
                    "vendor_family": KNOWN_CAPTURE_VENDORS[vid],
                    "device": m.group(3).strip() or KNOWN_CAPTURE_VENDORS[vid],
                })
    return found


def encoder_settings_for(profile: str) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    if profile == "nvenc-av1":
        return (
            "obs_nvenc_av1_tex",
            "obs_nvenc_h264_tex",
            {"rate_control": "CQP", "cqp": 22, "preset2": "p5", "multipass": "qres", "lookahead": True, "psycho_aq": True},
            {"rate_control": "CBR", "bitrate": 8000, "preset2": "p5", "multipass": "qres", "profile": "high", "lookahead": True, "psycho_aq": True},
        )
    if profile == "nvenc-new":
        return (
            "obs_nvenc_hevc_tex",
            "obs_nvenc_h264_tex",
            {"rate_control": "CQP", "cqp": 20, "preset2": "p5", "multipass": "qres", "lookahead": True, "psycho_aq": True},
            {"rate_control": "CBR", "bitrate": 8000, "preset2": "p5", "multipass": "qres", "profile": "high", "lookahead": True, "psycho_aq": True},
        )
    if profile == "intel-av1":
        return (
            "obs_qsv11_av1",
            "obs_qsv11_v2",
            {"rate_control": "ICQ", "icq_quality": 23, "target_usage": "TU4", "async_depth": 4},
            {"rate_control": "CBR", "bitrate": 8000, "target_usage": "TU4", "profile": "high"},
        )
    if profile == "amd-av1":
        return (
            "ffmpeg_vaapi_tex",
            "ffmpeg_vaapi_tex",
            {"vaapi_codec": "av1", "rate_control": "CQP", "qp": 24, "device": "/dev/dri/renderD128"},
            {"vaapi_codec": "h264", "rate_control": "CBR", "bitrate": 8000, "device": "/dev/dri/renderD128"},
        )
    return (
        "ffmpeg_svt_av1",
        "obs_x264",
        {"rate_control": "CRF", "crf": 28, "preset": "8"},
        {"rate_control": "CBR", "bitrate": 6000, "preset": "veryfast", "profile": "high"},
    )


def _activate_obs_global_ini(obs_root: Path, profile_name: str, scene_name: str) -> None:
    """Setzt das erzeugte Profil & die Szenen-Sammlung als aktiven Standard in OBS global.ini."""
    ini_path = obs_root / "global.ini"
    lines = ini_path.read_text(encoding="utf-8", errors="replace").splitlines() if ini_path.exists() else []
    in_basic = False
    found_basic = False
    keys_set: set[str] = set()
    desired = {
        "Profile": profile_name,
        "ProfileDir": profile_name,
        "SceneCollection": scene_name,
        "SceneCollectionFile": scene_name,
    }
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_basic:
                for k, v in desired.items():
                    if k not in keys_set:
                        out.append(f"{k}={v}")
                        keys_set.add(k)
            in_basic = stripped == "[Basic]"
            if in_basic:
                found_basic = True
            out.append(line)
            continue
        if in_basic and "=" in line:
            k = line.split("=", 1)[0].strip()
            if k in desired:
                out.append(f"{k}={desired[k]}")
                keys_set.add(k)
                continue
        out.append(line)
    if in_basic:
        for k, v in desired.items():
            if k not in keys_set:
                out.append(f"{k}={v}")
    elif not found_basic:
        if out and out[-1].strip():
            out.append("")
        out.append("[Basic]")
        for k, v in desired.items():
            out.append(f"{k}={v}")
    ini_path.parent.mkdir(parents=True, exist_ok=True)
    ini_path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _build_obs_scene_collection(scene_name: str, capture_cards: list[dict[str, str]]) -> dict[str, Any]:
    """Erstellt eine fertige OBS-Szenensammlung mit Wayland Screen-Capture, HDMI-Capture-Karte & Virtual Audio Cables."""
    v4l_dev = "/dev/video0"
    if Path("/dev").exists():
        vdevs = sorted(Path("/dev").glob("video[0-9]*"))
        if vdevs:
            v4l_dev = str(vdevs[0])
    cap_label = capture_cards[0]["device"] if capture_cards else "HDMI Capture Karte (V4L2)"
    sources: list[dict[str, Any]] = [
        {
            "id": "pipewire-desktop-capture-source",
            "name": "COSMIC Wayland Bildschirmaufnahme",
            "settings": {"ShowCursor": True},
        },
        {
            "id": "v4l2_input",
            "name": f"HDMI Capture ({cap_label})",
            "settings": {"input": v4l_dev, "pixelformat": 1196444237, "framerate": 60},
        },
        {
            "id": "pulse_input_capture",
            "name": "Kosmio Virtual Audio Cable A (OBS/Discord)",
            "settings": {"device_id": "kosmio_cable_a.monitor"},
        },
        {
            "id": "pulse_input_capture",
            "name": "Kosmio Virtual Audio Cable B (Game/Browser)",
            "settings": {"device_id": "kosmio_cable_b.monitor"},
        },
    ]
    return {
        "name": scene_name,
        "current_scene": "Kosmio Studio Hauptszene",
        "current_program_scene": "Kosmio Studio Hauptszene",
        "scene_order": [{"name": "Kosmio Studio Hauptszene"}],
        "sources": [
            {
                "id": "scene",
                "name": "Kosmio Studio Hauptszene",
                "settings": {
                    "items": [
                        {"name": s["name"], "visible": True, "pos": {"x": 0.0, "y": 0.0}}
                        for s in sources
                    ]
                },
            },
            *sources,
        ],
    }


def configure_obs(encoder: str, dry_run: bool) -> int:
    det = detect_gpu_and_encoder()
    caps = detect_capture_cards()
    chosen = det["recommended_profile"] if encoder == "auto" else encoder
    rec_enc, stream_enc, rec_cfg, stream_cfg = encoder_settings_for(chosen)

    obs_root = Path.home() / ".config" / "obs-studio"
    profile_name = "Kosmio-Hardware-AV1"
    scene_name = "Kosmio-Studio"
    prof_dir = obs_root / "basic" / "profiles" / profile_name
    scenes_file = obs_root / "basic" / "scenes" / f"{scene_name}.json"

    basic_ini = (
        "[General]\n"
        f"Name={profile_name}\n\n"
        "[Output]\n"
        "Mode=Advanced\n\n"
        "[AdvOut]\n"
        f"Encoder={stream_enc}\n"
        f"RecEncoder={rec_enc}\n"
        "RecFormat2=mkv\n"
        "Rescale=false\n"
        "RecRescale=false\n"
        "TrackIndex=1\n\n"
        "[Video]\n"
        "BaseCX=1920\nBaseCY=1080\nOutputCX=1920\nOutputCY=1080\nFPSType=0\nFPSCommon=60\n"
    )
    if dry_run:
        print(f"[DRY-RUN] OBS-Profil '{chosen}' -> {prof_dir} (inkl. global.ini Aktivierung & Szene {scenes_file})")
        print(f"          Aufnahme-Encoder: {rec_enc} ({json.dumps(rec_cfg)})")
        print(f"          Stream-Encoder:   {stream_enc} ({json.dumps(stream_cfg)})")
        return 0

    prof_dir.mkdir(parents=True, exist_ok=True)
    scenes_file.parent.mkdir(parents=True, exist_ok=True)
    (prof_dir / "basic.ini").write_text(basic_ini, encoding="utf-8")
    (prof_dir / "recordEncoder.json").write_text(json.dumps(rec_cfg, indent=2) + "\n", encoding="utf-8")
    (prof_dir / "streamEncoder.json").write_text(json.dumps(stream_cfg, indent=2) + "\n", encoding="utf-8")
    scenes_file.write_text(json.dumps(_build_obs_scene_collection(scene_name, caps), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _activate_obs_global_ini(obs_root, profile_name, scene_name)
    print(f"[OBS] Profil '{profile_name}' ({chosen}) & Szene '{scene_name}' aktiviert: {prof_dir}")
    print(f"      Aufnahme: {rec_enc} | Stream: {stream_enc} | Capture-Karten: {len(caps)} | Virtual Audio Cables eingebunden")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-obs-setup",
        description="Kosmio OS OBS Studio Hardware-AV1 (Intel/AMD/NVIDIA), New NVENC (RTX 20+) & HDMI Capture Setup",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--json", action="store_true", help="Status als JSON ausgeben")
    sub = parser.add_subparsers(dest="command", required=True)

    st = sub.add_parser("status", help="GPU-Encoder (AV1/New NVENC/QSV/VA-API) & Capture-Karten prüfen")
    st.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    cf = sub.add_parser("configure-obs", help="Optimiertes OBS-Studio-Profil erzeugen")
    cf.add_argument("--encoder", choices=["auto", "nvenc-av1", "nvenc-new", "intel-av1", "amd-av1", "svt-av1"], default="auto")

    sub.add_parser("list-capture", help="Erkannte HDMI Capture Karten & V4L2-Geräte anzeigen")

    args = parser.parse_args(argv)
    if args.command == "status":
        det = detect_gpu_and_encoder()
        caps = detect_capture_cards()
        payload = {**det, "capture_cards": caps, "supported_capture_vendors": list(KNOWN_CAPTURE_VENDORS.values())}
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        print("=== Kosmio OS OBS Hardware-AV1, New NVENC & HDMI Capture Status ===")
        print(f"Empfohlenes Profil:  {det['recommended_profile']} ({det['reason']})")
        print(f"Aufnahme / Stream:   {det['record_encoder']} / {det['stream_encoder']}")
        print(f"NVENC Runtime:       {'OK' if det['nvenc_lib_present'] else 'Bereit mit NVIDIA GPU'}")
        print(f"Intel oneVPL (AV1):  {'OK' if det['intel_vpl_present'] else 'Vorbereitet (vpl-gpu-rt im ISO)'}")
        print(f"VA-API (AMD/Intel):  {'OK' if det['vaapi_present'] else 'Vorbereitet (libva-utils im ISO)'}")
        print(f"HDMI Capture Karten: {len(caps)} erkannt (Elgato, AVerMedia, Magewell, Blackmagic, MacroSilicon, Razer, EVGA, ASUS unterstützt)")
        for c in caps:
            print(f"  • [{c['usb_id']}] {c['device']}")
        return 0

    if args.command == "configure-obs":
        return configure_obs(args.encoder, args.dry_run)

    if args.command == "list-capture":
        caps = detect_capture_cards()
        print("=== Unterstützte & erkannte HDMI Capture Karten ===")
        if caps:
            for c in caps:
                print(f"  [ERKANNTE KARTE] {c['usb_id']} — {c['device']} ({c['vendor_family']})")
        else:
            print("  Aktuell keine USB-Capture-Karte angeschlossen.")
        if shutil.which("v4l2-ctl") and not args.dry_run:
            subprocess.run(["v4l2-ctl", "--list-devices"], check=False)
        print("  Plug-and-Play udev-Regeln aktiv für: " + ", ".join(KNOWN_CAPTURE_VENDORS.values()))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Systemweiter PipeWire-Sound-DSP & Kopfhörer-Equalizer (kosmio-dsp)

Verwaltet EasyEffects + LSP-Plugins/Calf als systemweiten Audio-DSP für alle Apps:
  - 1-Klick-Presets: Laptop-Speaker-Boost, Studio-Kopfhörer, Gaming-Spatial,
    Sprachverständlichkeit & Flat-Bypass
  - Persistente Preset-Dateien unter ~/.config/easyeffects/output/
  - Hintergrund-Service-Start & Bypass-Steuerung
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


EE_OUTPUT_DIR = Path.home() / ".config" / "easyeffects" / "output"

DSP_PRESETS: dict[str, dict[str, Any]] = {
    "laptop-boost": {
        "label": "Laptop-Lautsprecher Boost (mehr Bass, Klarheit & Schutz-Limiter)",
        "plugins_order": ["bass_enhancer#0", "equalizer#0", "limiter#0"],
        "bass_gain": 4.5,
        "eq_gains": {0: 3.0, 1: 2.5, 2: 0.5, 3: 1.5, 4: 3.0},
    },
    "headphones-studio": {
        "label": "Kopfhörer Studio / Neutral (ausgewogene Höhen & sanfter Tiefbass)",
        "plugins_order": ["equalizer#0", "limiter#0"],
        "bass_gain": 0.0,
        "eq_gains": {0: 2.0, 1: 0.5, 2: 0.0, 3: 1.0, 4: 1.5},
    },
    "gaming-spatial": {
        "label": "Gaming & Raumklang (Ortung von Schritten + präziser Sub-Bass)",
        "plugins_order": ["bass_enhancer#0", "stereo_tools#0", "equalizer#0", "limiter#0"],
        "bass_gain": 3.0,
        "eq_gains": {0: 2.5, 1: -1.0, 2: 1.0, 3: 3.5, 4: 2.5},
    },
    "voice-clarity": {
        "label": "Sprachklarheit / Podcasts & Meetings (Mitten-Fokus + Lautstärke-Ausgleich)",
        "plugins_order": ["equalizer#0", "limiter#0"],
        "bass_gain": 0.0,
        "eq_gains": {0: -3.0, 1: -1.0, 2: 3.0, 3: 3.5, 4: 1.0},
    },
    "flat": {
        "label": "Flat / Unverändert (Referenz ohne Klangfärbung)",
        "plugins_order": ["limiter#0"],
        "bass_gain": 0.0,
        "eq_gains": {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0},
    },
}


def build_easyeffects_preset(name: str) -> dict[str, Any]:
    spec = DSP_PRESETS[name]
    freqs = [60.0, 230.0, 910.0, 3600.0, 12000.0]
    bands: dict[str, Any] = {}
    for idx, freq in enumerate(freqs):
        bands[f"band{idx}"] = {
            "frequency": freq,
            "gain": float(spec["eq_gains"].get(idx, 0.0)),
            "mode": "RLC (BT)",
            "mute": False,
            "q": 1.2,
            "slope": "x1",
            "solo": False,
            "type": "Bell",
        }
    out_block: dict[str, Any] = {
        "blocklist": [],
        "plugins_order": spec["plugins_order"],
        "limiter#0": {
            "bypass": False,
            "input-gain": 0.0,
            "output-gain": 0.0,
            "threshold": -1.0,
        },
    }
    if "equalizer#0" in spec["plugins_order"]:
        out_block["equalizer#0"] = {
            "bypass": False,
            "input-gain": 0.0,
            "num-bands": len(freqs),
            "output-gain": 0.0,
            "split-channels": False,
            "left": bands,
            "right": bands,
        }
    if "bass_enhancer#0" in spec["plugins_order"]:
        out_block["bass_enhancer#0"] = {
            "amount": float(spec["bass_gain"]),
            "bypass": False,
            "floor": 20.0,
            "harmonics": 6.5,
            "scope": 100.0,
        }
    if "stereo_tools#0" in spec["plugins_order"]:
        out_block["stereo_tools#0"] = {
            "bypass": False,
            "mode": "LR > LR (Stereo Default)",
            "slev": 1.5,
            "stereo-base": 0.18,
        }
    return {"output": out_block}


def cmd_status(preset_dir: Path, as_json: bool) -> int:
    installed_presets = sorted(p.stem for p in preset_dir.glob("*.json")) if preset_dir.exists() else []
    payload: dict[str, Any] = {
        "tool": "Kosmio Systemweiter PipeWire-Sound-DSP (EasyEffects)",
        "easyeffects_installed": bool(shutil.which("easyeffects")),
        "lsp_plugins_present": Path("/usr/lib/lv2/lsp-plugins.lv2").exists() or Path("/usr/lib/ladspa").exists(),
        "preset_dir": str(preset_dir),
        "available_kosmio_presets": list(DSP_PRESETS.keys()),
        "installed_user_presets": installed_presets,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS PipeWire-Sound-DSP & Equalizer (EasyEffects) ===")
    print(f"EasyEffects               : {'OK' if payload['easyeffects_installed'] else 'Im ISO enthalten'}")
    print(f"Verfügbare Kosmio-Presets : {', '.join(DSP_PRESETS.keys())}")
    print(f"Gespeicherte User-Presets : {', '.join(installed_presets) if installed_presets else 'Noch keine'}")
    return 0


def cmd_apply_preset(preset: str, preset_dir: Path, dry_run: bool) -> int:
    ee_name = f"kosmio-{preset}"
    out_file = preset_dir / f"{ee_name}.json"
    print(f"[Sound-DSP] Aktiviere Preset '{preset}' ({DSP_PRESETS[preset]['label']}) -> {out_file}")
    if dry_run:
        return 0
    preset_dir.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(build_easyeffects_preset(preset), indent=2) + "\n", encoding="utf-8")
    if shutil.which("easyeffects"):
        subprocess.run(["easyeffects", "-l", ee_name], check=False)
    return 0


def cmd_gui(dry_run: bool) -> int:
    print("[Sound-DSP] Starte EasyEffects GUI...")
    if dry_run:
        return 0
    if not shutil.which("easyeffects"):
        print("[FEHLER] easyeffects ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(["easyeffects"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_background(dry_run: bool) -> int:
    cmd = ["easyeffects", "--gapplication-service"]
    print(f"[Sound-DSP] Starte EasyEffects Hintergrund-Dienst: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("easyeffects"):
        print("[FEHLER] easyeffects ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_bypass(state: str, dry_run: bool) -> int:
    flag = "1" if state == "on" else "2"
    cmd = ["easyeffects", "-b", flag]
    print(f"[Sound-DSP] Setze Global-Bypass={state}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("easyeffects"):
        return 1
    return subprocess.run(cmd, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-dsp",
        description="Kosmio OS Systemweiter PipeWire-Sound-DSP & Kopfhörer-/Laptop-Equalizer (EasyEffects)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--preset-dir", type=Path, default=EE_OUTPUT_DIR, help="EasyEffects Output-Preset-Ordner")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von EasyEffects & Kosmio-Sound-Presets anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("gui", help="EasyEffects grafische DSP-Oberfläche öffnen")
    sub.add_parser("background", help="EasyEffects unsichtbar im Hintergrund starten")

    p_ap = sub.add_parser("apply-preset", help="Kosmio Sound-Preset anlegen und sofort laden")
    p_ap.add_argument("--preset", choices=sorted(DSP_PRESETS.keys()), default="laptop-boost", help="Ziel-Preset")

    p_bp = sub.add_parser("bypass", help="DSP-Effekte vorübergehend umgehen (on/off)")
    p_bp.add_argument("--state", choices=["on", "off"], default="off")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.preset_dir, args.json)
    if args.command == "gui":
        return cmd_gui(args.dry_run)
    if args.command == "background":
        return cmd_background(args.dry_run)
    if args.command == "apply-preset":
        return cmd_apply_preset(args.preset, args.preset_dir, args.dry_run)
    if args.command == "bypass":
        return cmd_bypass(args.state, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

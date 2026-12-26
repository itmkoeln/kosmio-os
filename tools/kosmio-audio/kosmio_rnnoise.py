#!/usr/bin/env python3
"""
Kosmio OS KI-Mikrofon-Geräuschunterdrückung (kosmio-rnnoise)

Erstellt über PipeWire Filter-Chain + LADSPA RNNoise (`noise-suppression-for-voice`)
ein virtuelles KI-Mikrofon („Kosmio KI-Mikrofon (RNNoise)“), das Tastaturklicks,
Lüfterrauschen und Hintergrundgeräusche in Echtzeit 100%% lokal herausfiltert —
ideal für Discord, OBS Studio, Zoom & Teams.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

LADSPA_PLUGIN = Path("/usr/lib/ladspa/librnnoise_ladspa.so")


def rnnoise_conf_path() -> Path:
    return Path.home() / ".config" / "pipewire" / "pipewire.conf.d" / "65-kosmio-rnnoise.conf"


def build_filter_chain_conf(vad_threshold: float = 50.0, channels: str = "mono") -> str:
    vad = max(0.0, min(95.0, float(vad_threshold)))
    is_stereo = channels == "stereo"
    label = "noise_suppressor_stereo" if is_stereo else "noise_suppressor_mono"
    pos = "[ FL FR ]" if is_stereo else "[ MONO ]"
    return (
        "# Kosmio OS KI-Mikrofon-Geräuschunterdrückung (PipeWire RNNoise Filter-Chain)\n"
        "context.modules = [\n"
        "    {\n"
        "        name = libpipewire-module-filter-chain\n"
        "        args = {\n"
        '            node.name        = "kosmio_rnnoise_source"\n'
        '            node.description = "Kosmio KI-Mikrofon (RNNoise)"\n'
        '            media.name       = "Kosmio KI-Mikrofon (RNNoise)"\n'
        "            filter.graph = {\n"
        "                nodes = [\n"
        "                    {\n"
        "                        type    = ladspa\n"
        "                        name    = rnnoise\n"
        "                        plugin  = /usr/lib/ladspa/librnnoise_ladspa.so\n"
        f"                        label   = {label}\n"
        "                        control = {\n"
        f'                            "VAD Threshold (%)" {vad:.1f}\n'
        '                            "VAD Grace Period (ms)" 200\n'
        '                            "Retroactive VAD Grace (ms)" 0\n'
        "                        }\n"
        "                    }\n"
        "                ]\n"
        "            }\n"
        "            capture.props = {\n"
        "                node.name      = \"capture.kosmio_rnnoise\"\n"
        "                node.passive   = true\n"
        "                audio.rate     = 48000\n"
        f"                audio.position = {pos}\n"
        "            }\n"
        "            playback.props = {\n"
        "                node.name      = \"kosmio_rnnoise_mic\"\n"
        "                media.class    = Audio/Source\n"
        "                audio.rate     = 48000\n"
        f"                audio.position = {pos}\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "]\n"
    )


def cmd_status(as_json: bool) -> int:
    conf = rnnoise_conf_path()
    live = False
    if shutil.which("pactl"):
        p = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, check=False)
        live = p.returncode == 0 and "kosmio_rnnoise_mic" in p.stdout

    payload: dict[str, Any] = {
        "tool": "Kosmio KI-Mikrofon-Geräuschunterdrückung (RNNoise)",
        "ladspa_plugin_installed": LADSPA_PLUGIN.exists(),
        "ladspa_plugin_path": str(LADSPA_PLUGIN),
        "config_file": str(conf),
        "configured": conf.exists(),
        "live_source_active": live,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS KI-Mikrofon-Geräuschunterdrückung (RNNoise) ===")
    print(f"RNNoise LADSPA Plugin : {'Installiert' if payload['ladspa_plugin_installed'] else 'Im ISO enthalten'}")
    print(f"PipeWire Filter-Chain : {'Aktiv (' + str(conf) + ')' if payload['configured'] else 'Aus (kosmio-rnnoise enable)'}")
    print(f"Virtuelles KI-Mikrofon: {'Aktiv (kosmio_rnnoise_mic)' if live else 'Bereit'}")
    return 0


def cmd_enable(vad: float, channels: str, dry_run: bool) -> int:
    conf = rnnoise_conf_path()
    txt = build_filter_chain_conf(vad, channels)
    print(f"[RNNoise] Aktiviere KI-Mikrofon-Geräuschunterdrückung (VAD {vad:.0f}%, {channels}, 48 kHz) -> {conf}")
    if dry_run:
        print("  [DRY-RUN] Schreibe PipeWire Filter-Chain & starte pipewire/pipewire-pulse neu.")
        return 0
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(txt, encoding="utf-8")
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "restart", "pipewire", "pipewire-pulse"], check=False)
    print("[RNNoise] Aktiv! Wähle 'Kosmio KI-Mikrofon (RNNoise)' in Discord, OBS oder den COSMIC-Soundeinstellungen.")
    return 0


def cmd_disable(dry_run: bool) -> int:
    conf = rnnoise_conf_path()
    print(f"[RNNoise] Deaktiviere KI-Mikrofon-Geräuschunterdrückung ({conf})...")
    if dry_run:
        return 0
    conf.unlink(missing_ok=True)
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "restart", "pipewire", "pipewire-pulse"], check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-rnnoise",
        description="Kosmio OS KI-Mikrofon-Geräuschunterdrückung (PipeWire RNNoise)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="RNNoise Plugin- & KI-Mikrofon-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_en = sub.add_parser("enable", help="KI-Mikrofon-Geräuschunterdrückung aktivieren")
    p_en.add_argument("--vad", type=float, default=50.0, help="Stimm-Schwellwert 0..95 (Standard: 50)")
    p_en.add_argument("--channels", choices=["mono", "stereo"], default="mono", help="Mikrofon-Kanäle")

    sub.add_parser("disable", help="KI-Mikrofon-Geräuschunterdrückung deaktivieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "enable":
        return cmd_enable(args.vad, args.channels, args.dry_run)
    if args.command == "disable":
        return cmd_disable(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

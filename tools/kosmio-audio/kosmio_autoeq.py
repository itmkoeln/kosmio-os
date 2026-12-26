#!/usr/bin/env python3
"""
Kosmio AutoEQ — Kopfhörer- & Raum-Klangkalibrierung für EasyEffects / PipeWire DSP
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

# Kuratierte Harman-Target Parametric-EQ-Profile (Hz, Gain dB, Q)
AUTOEQ_PROFILES: dict[str, dict[str, Any]] = {
    "sony-wh-1000xm5": {
        "brand": "Sony",
        "model": "WH-1000XM5 (ANC On)",
        "preamp_db": -5.8,
        "bands": [(32, -2.5, 0.8), (64, -4.1, 1.1), (125, -3.2, 1.2), (250, -1.8, 1.4), (1000, 1.4, 1.6), (3200, 4.8, 2.0), (6400, 2.2, 2.4), (12000, 1.5, 1.2)],
    },
    "sony-wh-1000xm4": {
        "brand": "Sony",
        "model": "WH-1000XM4 (ANC On)",
        "preamp_db": -6.2,
        "bands": [(35, -3.0, 0.9), (80, -4.8, 1.0), (200, -2.9, 1.2), (900, 1.2, 1.5), (3000, 5.1, 2.1), (6000, 2.8, 2.2), (10000, 1.0, 1.5)],
    },
    "beyerdynamic-dt-770-pro-80": {
        "brand": "Beyerdynamic",
        "model": "DT 770 Pro 80 Ohm",
        "preamp_db": -5.4,
        "bands": [(45, 2.8, 0.9), (120, -1.2, 1.2), (210, 3.6, 2.4), (1500, 1.5, 1.8), (4200, 4.2, 2.6), (8200, -5.5, 3.8), (12500, -1.8, 1.5)],
    },
    "beyerdynamic-dt-990-pro": {
        "brand": "Beyerdynamic",
        "model": "DT 990 Pro 250 Ohm",
        "preamp_db": -5.6,
        "bands": [(32, 4.6, 0.7), (105, -2.4, 1.1), (250, -2.1, 1.3), (2000, 1.9, 1.7), (5800, -3.5, 3.0), (8500, -6.8, 3.5), (12000, -2.5, 1.8)],
    },
    "beyerdynamic-dt-1990-pro": {
        "brand": "Beyerdynamic",
        "model": "DT 1990 Pro (Analytical Pads)",
        "preamp_db": -4.9,
        "bands": [(35, 4.1, 0.7), (140, -1.5, 1.2), (2400, 2.1, 1.9), (8100, -6.2, 4.2), (11500, -1.4, 2.0)],
    },
    "sennheiser-hd-600": {
        "brand": "Sennheiser",
        "model": "HD 600",
        "preamp_db": -5.2,
        "bands": [(30, 5.0, 0.7), (75, 2.4, 0.9), (190, -1.6, 1.2), (1200, -1.2, 1.8), (3400, -1.5, 2.4), (6500, 1.8, 2.0)],
    },
    "sennheiser-hd-650": {
        "brand": "Sennheiser",
        "model": "HD 650 / HD 6XX",
        "preamp_db": -5.5,
        "bands": [(30, 5.3, 0.7), (80, 1.9, 0.9), (210, -2.2, 1.1), (3200, 1.4, 2.0), (6200, 2.5, 2.1), (11000, 1.8, 1.4)],
    },
    "sennheiser-hd-560s": {
        "brand": "Sennheiser",
        "model": "HD 560S",
        "preamp_db": -3.8,
        "bands": [(32, 3.4, 0.7), (120, 0.8, 1.0), (1400, -1.3, 2.2), (4600, -2.4, 3.2), (8200, 1.5, 2.5)],
    },
    "apple-airpods-pro-2": {
        "brand": "Apple",
        "model": "AirPods Pro 2 (USB-C / Lightning)",
        "preamp_db": -3.2,
        "bands": [(40, 1.2, 0.8), (150, -1.8, 1.2), (800, 1.1, 1.6), (2900, 2.6, 2.2), (6500, -1.9, 2.8), (11000, 1.4, 1.5)],
    },
    "steelseries-arctis-nova-pro": {
        "brand": "SteelSeries",
        "model": "Arctis Nova Pro Wireless",
        "preamp_db": -4.6,
        "bands": [(45, 2.0, 0.9), (160, -2.3, 1.2), (1000, -1.5, 1.8), (3600, 4.1, 2.3), (7500, -2.6, 3.0)],
    },
    "hyperx-cloud-ii": {
        "brand": "HyperX",
        "model": "Cloud II / Cloud III",
        "preamp_db": -5.0,
        "bands": [(40, -1.4, 0.9), (140, -2.6, 1.1), (450, 2.1, 1.8), (2200, 3.5, 2.0), (5400, -3.2, 3.2), (9000, -2.1, 2.5)],
    },
    "audio-technica-ath-m50x": {
        "brand": "Audio-Technica",
        "model": "ATH-M50x",
        "preamp_db": -4.8,
        "bands": [(45, -1.8, 0.9), (120, -3.1, 1.1), (320, 1.8, 1.5), (1700, 2.2, 1.8), (4500, -2.9, 2.8), (9500, 2.4, 2.2)],
    },
    "desk-monitors-neutral": {
        "brand": "Studio",
        "model": "Schreibtisch-Lautsprecher (Desk-Bounce Korrektur)",
        "preamp_db": -2.5,
        "bands": [(60, 1.8, 1.2), (160, -3.8, 2.2), (320, -1.5, 1.8), (2500, 1.0, 1.5), (10000, 1.2, 1.0)],
    },
}


def build_easyeffects_preset(profile_id: str) -> dict[str, Any]:
    if profile_id not in AUTOEQ_PROFILES:
        raise ValueError(f"Unbekanntes AutoEQ-Profil: '{profile_id}'")
    prof = AUTOEQ_PROFILES[profile_id]
    band_cfg: dict[str, Any] = {}
    for idx, (freq, gain, q_val) in enumerate(prof["bands"]):
        band_cfg[f"band{idx}"] = {
            "frequency": float(freq),
            "gain": float(gain),
            "mode": "RLC (BT)",
            "mute": False,
            "q": float(q_val),
            "slope": "x1",
            "solo": False,
            "type": "Bell",
            "width": 4.0,
        }
    return {
        "output": {
            "blocklist": [],
            "equalizer#0": {
                "balance": 0.0,
                "bypass": False,
                "input-gain": float(prof["preamp_db"]),
                "left": band_cfg,
                "mode": "IIR",
                "num-bands": len(prof["bands"]),
                "output-gain": 0.0,
                "pitch-left": 0.0,
                "pitch-right": 0.0,
                "right": band_cfg,
                "split-channels": False,
            },
            "plugins_order": ["equalizer#0"],
        }
    }


def apply_profile(home: Path, profile_id: str, dry_run: bool) -> dict[str, Any]:
    preset_data = build_easyeffects_preset(profile_id)
    preset_name = f"kosmio-autoeq-{profile_id}"
    preset_dir = home / ".config" / "easyeffects" / "output"
    preset_file = preset_dir / f"{preset_name}.json"
    if not dry_run:
        preset_dir.mkdir(parents=True, exist_ok=True)
        preset_file.write_text(json.dumps(preset_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    load_status = "dry-run"
    if not dry_run and shutil.which("easyeffects"):
        proc = subprocess.run(["easyeffects", "-l", preset_name], capture_output=True, text=True, check=False)
        load_status = "ok" if proc.returncode == 0 else f"rc={proc.returncode}"
    elif not dry_run:
        load_status = "preset-written-no-easyeffects"
    return {
        "profile_id": profile_id,
        "model": f"{AUTOEQ_PROFILES[profile_id]['brand']} {AUTOEQ_PROFILES[profile_id]['model']}",
        "preset_file": str(preset_file),
        "bands": len(AUTOEQ_PROFILES[profile_id]["bands"]),
        "preamp_db": AUTOEQ_PROFILES[profile_id]["preamp_db"],
        "easyeffects_status": load_status,
    }


def generate_sweep_wav(out_path: Path, seconds: float = 3.0, f_start: float = 40.0, f_end: float = 16000.0, sample_rate: int = 48000) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = max(1000, int(seconds * sample_rate))
    k = math.log(f_end / f_start) / seconds
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for n in range(total_samples):
            t = n / sample_rate
            phase = 2.0 * math.pi * f_start * (math.exp(k * t) - 1.0) / k
            val = int(0.35 * 32767.0 * math.sin(phase))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return out_path


def launch_gui(home: Path, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[AutoEQ] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioAutoEQApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.AutoEQ")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio AutoEQ — Kopfhörer- & Raum-Kalibrierung")
            win.set_default_size(800, 600)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio AutoEQ",
                    subtitle="Harman-Target Datenbank für EasyEffects / PipeWire — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)
            lbl = Gtk.Label(label=f"{len(AUTOEQ_PROFILES)} kalibrierte Kopfhörer- & Lautsprecher-Profile bereit.", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Kopfhörer- & Raum-Profile")
            for pid, prof in AUTOEQ_PROFILES.items():
                row = Adw.ActionRow(
                    title=f"{prof['brand']} {prof['model']}",
                    subtitle=f"{len(prof['bands'])} Parametric-EQ-Bänder • Preamp: {prof['preamp_db']} dB",
                )
                btn = Gtk.Button(label="Anwenden")
                btn.set_valign(Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, k=pid: lbl.set_text(f"Aktiviert: {apply_profile(home, k, dry_run)['model']}"))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

    return int(KosmioAutoEQApp().run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kosmio-autoeq", description="Kosmio AutoEQ — Kopfhörer- & Raum-Klangkalibrierung für EasyEffects")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--dry-run", action="store_true", help="Simuliert das Anwenden")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4 AutoEQ-Datenbank")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt Datenbankgröße & EasyEffects-Status")
    st.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ls = sub.add_parser("list", help="Sucht und listet Kopfhörer-Profile")
    ls.add_argument("--query", default="", help="Suchbegriff (z. B. sony, beyer, sennheiser)")
    ls.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ap = sub.add_parser("apply", help="Exportiert & aktiviert ein AutoEQ-Profil in EasyEffects")
    ap.add_argument("--profile", required=True, choices=sorted(AUTOEQ_PROFILES), help="Profil-ID")
    ap.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    sw = sub.add_parser("generate-sweep", help="Erzeugt einen logarithmischen Lautsprecher-Test-Sweep (WAV)")
    sw.add_argument("--output", type=Path, required=True, help="Ziel-WAV-Datei")
    sw.add_argument("--seconds", type=float, default=2.0, help="Sweep-Dauer in Sekunden")
    sw.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.dry_run)
    if not args.cmd or args.cmd == "status":
        payload = {
            "profiles_count": len(AUTOEQ_PROFILES),
            "easyeffects_installed": bool(shutil.which("easyeffects")),
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[AutoEQ] {payload['profiles_count']} Profile | EasyEffects={payload['easyeffects_installed']}")
        return 0
    if args.cmd == "list":
        q = args.query.strip().lower()
        hits = [
            {"id": k, "brand": v["brand"], "model": v["model"], "bands": len(v["bands"])}
            for k, v in AUTOEQ_PROFILES.items()
            if not q or q in k or q in v["brand"].lower() or q in v["model"].lower()
        ]
        print(json.dumps(hits, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" - {h['id']}: {h['brand']} {h['model']}" for h in hits))
        return 0
    if args.cmd == "apply":
        res = apply_profile(args.home, args.profile, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[AutoEQ] Aktiviert: {res['model']} -> {res['preset_file']}")
        return 0
    if args.cmd == "generate-sweep":
        out = generate_sweep_wav(args.output, args.seconds)
        res = {"output": str(out), "bytes": out.stat().st_size}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[AutoEQ] Sweep erstellt: {out}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

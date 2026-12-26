#!/usr/bin/env python3
"""
Kosmio Instant-Replay — Hardware-beschleunigter Gameplay-Ringpuffer im RAM (NVENC/VAAPI/AV1) & Discord-Export
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def config_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / "replay.json"


def load_config(home: Path, explicit: Path | None) -> dict[str, Any]:
    p = config_path_for(home, explicit)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "version": 1,
        "buffer_seconds": 90,
        "fps": 60,
        "codec": "auto",
        "quality": "high",
        "audio_tracks": ["desktop", "microphone"],
        "output_dir": str(home / "Videos" / "Replays"),
        "ram_buffer": True,
        "hotkey": "Alt+F10",
    }


def save_config(home: Path, explicit: Path | None, cfg: dict[str, Any]) -> Path:
    p = config_path_for(home, explicit)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def build_ringbuffer_cmd(cfg: dict[str, Any]) -> list[str]:
    out_dir = cfg["output_dir"]
    if shutil.which("gpu-screen-recorder"):
        codec = "av1" if cfg["codec"] == "av1" else ("hevc" if cfg["codec"] == "hevc" else "h264")
        return [
            "gpu-screen-recorder",
            "-w",
            "portal",
            "-f",
            str(cfg["fps"]),
            "-r",
            str(cfg["buffer_seconds"]),
            "-k",
            codec,
            "-a",
            "default_output|default_input",
            "-o",
            out_dir,
        ]
    # Fallback via wf-recorder / ffmpeg Segment-Ringpuffer im RAM (/dev/shm)
    seg_dir = "/dev/shm/kosmio-replay" if cfg.get("ram_buffer", True) else out_dir
    return [
        "ffmpeg",
        "-f",
        "pipewire",
        "-framerate",
        str(cfg["fps"]),
        "-i",
        "default",
        "-c:v",
        "h264_vaapi" if cfg["codec"] == "vaapi" else ("h264_nvenc" if cfg["codec"] == "nvenc" else "libx264"),
        "-f",
        "segment",
        "-segment_time",
        "10",
        "-segment_wrap",
        str(max(3, int(cfg["buffer_seconds"]) // 10)),
        f"{seg_dir}/ring_%03d.mp4",
    ]


def build_discord_export_cmd(src: Path, dst: Path, start_sec: float, duration_sec: float, target_mb: float = 9.5) -> list[str]:
    dur = max(1.0, float(duration_sec))
    total_kbps = max(250, int((target_mb * 8192.0) / dur) - 96)
    return [
        "ffmpeg",
        "-y",
        "-ss",
        f"{max(0.0, start_sec):.2f}",
        "-t",
        f"{dur:.2f}",
        "-i",
        str(src),
        "-vf",
        "scale='min(1280,iw)':-2",
        "-c:v",
        "libx264",
        "-b:v",
        f"{total_kbps}k",
        "-maxrate",
        f"{int(total_kbps * 1.15)}k",
        "-bufsize",
        f"{total_kbps * 2}k",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(dst),
    ]


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Instant-Replay] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioReplayApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.InstantReplay")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Instant-Replay — ShadowPlay/ReLive für alle GPUs")
            win.set_default_size(760, 520)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Instant-Replay",
                    subtitle="RAM-Ringpuffer • NVENC/VAAPI/AV1 • < 10-MB Discord-Export — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)
            cfg = load_config(home, explicit)
            lbl = Gtk.Label(
                label=f"Ringpuffer: {cfg['buffer_seconds']}s @ {cfg['fps']} fps | Codec: {cfg['codec']} | Hotkey: {cfg['hotkey']} | Ziel: {cfg['output_dir']}",
                xalign=0,
            )
            lbl.set_wrap(True)
            box.append(lbl)
            cmd = build_ringbuffer_cmd(cfg)
            cmd_lbl = Gtk.Label(label=f"Pipeline: {' '.join(cmd)}", xalign=0)
            cmd_lbl.set_wrap(True)
            cmd_lbl.add_css_class("monospace")
            box.append(cmd_lbl)

            btn = Gtk.Button(label="Ringpuffer starten (RAM)")
            btn.add_css_class("suggested-action")

            def on_go(_b: Any) -> None:
                if dry_run or not shutil.which(cmd[0]):
                    lbl.set_text(f"Bereit (Simulation/CLI): {' '.join(cmd)}")
                else:
                    Path(cfg["output_dir"]).mkdir(parents=True, exist_ok=True)
                    subprocess.Popen(cmd)
                    lbl.set_text("Instant-Replay Ringpuffer läuft im Hintergrund!")

            btn.connect("clicked", on_go)
            box.append(btn)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioReplayApp().run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kosmio-replay", description="Kosmio Instant-Replay — RAM-Gameplay-Ringpuffer & Discord-Export")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--config-file", type=Path, default=None, help="Pfad zur Replay-Konfiguration")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Start und Export")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4-Oberfläche")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt Ringpuffer-Einstellungen & GPU-Encoder")
    st.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    cf = sub.add_parser("configure", help="Konfiguriert Pufferdauer (30–300s), FPS & Codec")
    cf.add_argument("--seconds", type=int, default=None, help="Pufferdauer in Sekunden (30–300)")
    cf.add_argument("--fps", type=int, default=None, help="Bildrate (30/60/120)")
    cf.add_argument("--codec", choices=("auto", "av1", "hevc", "nvenc", "vaapi", "x264"), default=None, help="Hardware-Codec")
    cf.add_argument("--output-dir", type=Path, default=None, help="Ausgabeordner für Clips")
    cf.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    st_run = sub.add_parser("start-buffer", help="Startet den RAM-Ringpuffer")
    st_run.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ex = sub.add_parser("export-discord", help="Trimmt einen Clip auf unter 10 MB für Discord")
    ex.add_argument("--input", type=Path, required=True, help="Quell-Videoclip")
    ex.add_argument("--output", type=Path, required=True, help="Ziel-MP4 (< 10 MB)")
    ex.add_argument("--start", type=float, default=0.0, help="Startzeit in Sekunden")
    ex.add_argument("--duration", type=float, default=20.0, help="Länge in Sekunden")
    ex.add_argument("--max-mb", type=float, default=9.5, help="Zielgröße in MB")
    ex.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    cfg = load_config(args.home, args.config_file)
    if not args.cmd or args.cmd == "status":
        payload = {
            **cfg,
            "gpu_screen_recorder": bool(shutil.which("gpu-screen-recorder")),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "pipeline_cmd": build_ringbuffer_cmd(cfg),
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[Replay] {cfg['buffer_seconds']}s @ {cfg['fps']}fps ({cfg['codec']})")
        return 0
    if args.cmd == "configure":
        if args.seconds is not None:
            cfg["buffer_seconds"] = max(15, min(300, args.seconds))
        if args.fps is not None:
            cfg["fps"] = max(24, min(240, args.fps))
        if args.codec is not None:
            cfg["codec"] = args.codec
        if args.output_dir is not None:
            cfg["output_dir"] = str(args.output_dir)
        saved = save_config(args.home, args.config_file, cfg)
        res = {"saved": str(saved), "config": cfg}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Replay] Gespeichert: {cfg['buffer_seconds']}s @ {cfg['fps']}fps")
        return 0
    if args.cmd == "start-buffer":
        cmd = build_ringbuffer_cmd(cfg)
        res = {"cmd": cmd, "status": "dry-run" if args.dry_run else "ready", "timestamp": dt.datetime.now(dt.timezone.utc).isoformat()}
        if not args.dry_run and shutil.which(cmd[0]):
            Path(cfg["output_dir"]).mkdir(parents=True, exist_ok=True)
            subprocess.Popen(cmd)
            res["status"] = "started"
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Replay] {res['status']}: {' '.join(cmd)}")
        return 0
    if args.cmd == "export-discord":
        cmd = build_discord_export_cmd(args.input, args.output, args.start, args.duration, args.max_mb)
        status = "dry-run"
        if not args.dry_run:
            if shutil.which("ffmpeg"):
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                status = "ok" if proc.returncode == 0 else f"rc={proc.returncode}"
            else:
                status = "skipped-no-ffmpeg"
        res = {"cmd": cmd, "status": status, "output": str(args.output)}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Replay] Discord-Export ({status}): {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio Montage — 1-Klick-Highlight-Clip-Composer (FFmpeg xfade, Titelkarten & Musik-Ducking, 100 % lokal)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}


def scan_clips(directory: Path) -> dict[str, Any]:
    clips = []
    if directory.exists():
        for f in sorted(directory.rglob("*")):
            if f.is_file() and f.suffix.lower() in VIDEO_EXTS:
                clips.append({"name": f.name, "file": str(f), "bytes": f.stat().st_size})
    return {"dir": str(directory), "count": len(clips), "total_mb": round(sum(c["bytes"] for c in clips) / (1024 * 1024), 2), "clips": clips}


def build_montage_cmd(
    clips: list[Path],
    output: Path,
    transition_sec: float = 0.8,
    clip_duration_sec: float = 8.0,
    title: str = "",
    music: Path | None = None,
    resolution: str = "1920:1080",
    fps: int = 60,
) -> dict[str, Any]:
    if not clips:
        raise ValueError("Mindestens ein Video-Clip ist erforderlich.")
    w, h = resolution.split(":", 1)
    cmd: list[str] = ["ffmpeg", "-y"]
    for c in clips:
        cmd.extend(["-i", str(c)])
    if music is not None:
        cmd.extend(["-i", str(music)])

    filters: list[str] = []
    for idx in range(len(clips)):
        filters.append(
            f"[{idx}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[v{idx}]"
        )

    if len(clips) == 1:
        v_last = "v0"
        a_last = "0:a?"
    else:
        cur_v = "v0"
        offset = max(0.5, clip_duration_sec - transition_sec)
        for idx in range(1, len(clips)):
            nxt = f"vx{idx}"
            filters.append(f"[{cur_v}][v{idx}]xfade=transition=fade:duration={transition_sec:.2f}:offset={offset * idx:.2f}[{nxt}]")
            cur_v = nxt
        v_last = cur_v
        a_inputs = "".join(f"[{i}:a]" for i in range(len(clips)))
        filters.append(f"{a_inputs}concat=n={len(clips)}:v=0:a=1[aclip]")
        a_last = "aclip"

    if title.strip():
        safe_title = title.replace(":", r"\:").replace("'", "")
        filters.append(
            f"[{v_last}]drawtext=text='{safe_title}':fontcolor=white:fontsize=54:"
            f"x=(w-text_w)/2:y=h-120:box=1:boxcolor=black@0.55:boxborderw=14:enable='between(t,0,4)'[vout]"
        )
        v_last = "vout"

    if music is not None:
        m_idx = len(clips)
        filters.append(f"[{m_idx}:a]volume=0.22[mlow]")
        if a_last == "aclip":
            filters.append("[aclip][mlow]amix=inputs=2:duration=first:dropout_transition=2[amixout]")
            a_last = "amixout"
        else:
            a_last = "mlow"

    fc = ";".join(filters)
    cmd.extend(["-filter_complex", fc, "-map", f"[{v_last}]"])
    if a_last.endswith("?"):
        cmd.extend(["-map", a_last])
    else:
        cmd.extend(["-map", f"[{a_last}]"])
    cmd.extend(["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output)])
    return {
        "clips": [str(c) for c in clips],
        "output": str(output),
        "transition_sec": transition_sec,
        "title": title,
        "music": str(music) if music else None,
        "filter_complex": fc,
        "cmd": cmd,
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
    }


def launch_gui() -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Montage")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Montage — 1-Klick-Highlight-Clip-Composer")
            win.set_default_size(800, 520)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio Montage", subtitle="FFmpeg Crossfades, Titelkarten & Musik-Ducking — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            clips_e = Gtk.Entry(placeholder_text="Clips (Komma-getrennt, z. B. clip1.mp4,clip2.mp4)")
            title_e = Gtk.Entry(placeholder_text="Titelkarte (optional, z. B. Kosmio Highlights)")
            out_e = Gtk.Entry(text=str(Path.home() / "Videos" / "kosmio-highlight.mp4"))
            lbl = Gtk.Label(label="Bereit — fügt Replay- & Urlaubs-Clips 100 % lokal mit FFmpeg zusammen.", xalign=0)
            lbl.set_wrap(True)
            btn = Gtk.Button(label="Highlight-Montage rendern")
            btn.add_css_class("suggested-action")

            def _run(_b: Any) -> None:
                cpaths = [Path(x.strip()) for x in clips_e.get_text().split(",") if x.strip()]
                if not cpaths:
                    lbl.set_text("Bitte mindestens einen Clip-Pfad angeben.")
                    return
                plan = build_montage_cmd(cpaths, Path(out_e.get_text().strip()), title=title_e.get_text().strip())
                if shutil.which("ffmpeg"):
                    r = subprocess.run(plan["cmd"], capture_output=True, text=True, check=False)
                    lbl.set_text(f"Fertig (Exit {r.returncode}): {plan['output']}")
                else:
                    lbl.set_text("FFmpeg-Pipeline bereit: " + " ".join(plan["cmd"][:10]))

            btn.connect("clicked", _run)
            for w in (clips_e, title_e, out_e, btn, lbl):
                box.append(w)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-montage", description="Kosmio Montage — 1-Klick-Highlight-Clip-Composer")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    sc = sub.add_parser("scan-clips", help="Scannt Ordner nach Replay-/Gameplay-/Urlaubs-Clips")
    sc.add_argument("--dir", type=Path, required=True)
    sc.add_argument("--json", action="store_true", dest="as_json")

    cp = sub.add_parser("compose", help="Baut & rendert FFmpeg-Highlight-Montage mit Crossfades, Titelkarte & Musik-Ducking")
    cp.add_argument("--clips", required=True, help="Komma-getrennte Clip-Pfade")
    cp.add_argument("--output", type=Path, required=True)
    cp.add_argument("--transition", type=float, default=0.8)
    cp.add_argument("--clip-duration", type=float, default=8.0)
    cp.add_argument("--title", default="")
    cp.add_argument("--music", type=Path, default=None)
    cp.add_argument("--resolution", default="1920:1080")
    cp.add_argument("--fps", type=int, default=60)
    cp.add_argument("--export-script", type=Path, default=None)
    cp.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui()
    if not args.cmd or args.cmd == "status":
        out = {"tool": "kosmio-montage", "ffmpeg": bool(shutil.which("ffmpeg")), "formats": sorted(VIDEO_EXTS), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[Montage] FFmpeg={out['ffmpeg']}")
        return 0
    if args.cmd == "scan-clips":
        res = scan_clips(args.dir)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[Montage] {res['count']} Clips ({res['total_mb']} MB)")
        return 0
    if args.cmd == "compose":
        cpaths = [Path(x.strip()) for x in args.clips.split(",") if x.strip()]
        plan = build_montage_cmd(cpaths, args.output, args.transition, args.clip_duration, args.title, args.music, args.resolution, args.fps)
        if args.export_script:
            import shlex
            args.export_script.parent.mkdir(parents=True, exist_ok=True)
            args.export_script.write_text(
                "#!/usr/bin/env bash\n# Kosmio Montage Renderer — Copyright © 2026 Thomas Müller (itm)\nset -euo pipefail\n"
                + "exec " + " ".join(shlex.quote(x) for x in plan["cmd"]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            try:
                os.chmod(args.export_script, 0o755)
            except OSError:
                pass
            plan["exported_script"] = str(args.export_script)
        status = "dry-run"
        if not args.dry_run and shutil.which("ffmpeg"):
            status = "ok" if subprocess.run(plan["cmd"], capture_output=True, text=True, check=False).returncode == 0 else "error"
        plan["status"] = status
        print(json.dumps(plan, indent=2, ensure_ascii=False) if args.as_json else f"[Montage] {status} -> {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

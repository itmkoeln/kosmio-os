#!/usr/bin/env python3
"""
Kosmio OS Videokonferenz-, Virtuelle-Kamera- & Meeting-Studio (kosmio-meeting)

Macht professionelle Video-Calls & Präsentationen mit 1 Klick einsatzbereit:
  - Echte virtuelle Webcam (`v4l2loopback` -> /dev/video10 'Kosmio Virtual Camera' mit exclusive_caps=1
    für OBS Virtual Camera, Teams, Zoom, Discord & Vivaldi/Chromium WebRTC)
  - 1-Klick Meeting-Modus (RNNoise KI-Mikrofon + Webcam-Studio-Profil + COSMIC Nicht-stören)
  - Globaler Mikrofon-Stummschalter (`wpctl` / `pactl`)
  - Eingebautes GTK4/Libadwaita Teleprompter-Fenster mit anpassbarer Laufgeschwindigkeit & Schriftgröße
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


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def _dnd_file() -> Path:
    return Path.home() / ".config" / "cosmic" / "com.system76.CosmicNotifications" / "v1" / "do_not_disturb"


def _state_file() -> Path:
    return Path.home() / ".config" / "kosmio" / "meeting-mode.json"


def cmd_status(as_json: bool) -> int:
    dnd = _dnd_file()
    dnd_active = dnd.exists() and dnd.read_text(encoding="utf-8", errors="ignore").strip().lower() == "true"
    payload: dict[str, Any] = {
        "tool": "Kosmio Videokonferenz-, Virtuelle-Kamera- & Meeting-Studio",
        "virtual_cam_device_active": Path("/dev/video10").exists(),
        "v4l2loopback_modprobe_conf": Path("/etc/modprobe.d/kosmio-v4l2loopback.conf").exists(),
        "obs_installed": bool(shutil.which("obs")),
        "wpctl_installed": bool(shutil.which("wpctl")),
        "do_not_disturb_active": dnd_active,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Videokonferenz- & Meeting-Studio ===")
    print(f"Virtuelle Kamera (/dev/video10): {'AKTIV' if payload['virtual_cam_device_active'] else 'Bereit (via virtual-cam --state on)'}")
    print(f"OBS Virtual Camera             : {'OK' if payload['obs_installed'] else 'Im ISO enthalten'}")
    print(f"COSMIC Nicht-stören (DND)      : {'AN' if dnd_active else 'AUS'}")
    return 0


def cmd_virtual_cam(enable: bool, video_nr: int, label: str, dry_run: bool) -> int:
    if enable:
        cmd = elevate_cmd([
            "modprobe", "v4l2loopback",
            "devices=1",
            f"video_nr={video_nr}",
            f"card_label={label}",
            "exclusive_caps=1",
        ])
        print(f"[Meeting/VirtualCam] Aktiviere virtuelle Kamera '/dev/video{video_nr}' ({label}): {' '.join(cmd)}")
    else:
        cmd = elevate_cmd(["modprobe", "-r", "v4l2loopback"])
        print(f"[Meeting/VirtualCam] Entlade virtuelle Kamera: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("modprobe"):
        print("[FEHLER] modprobe nicht gefunden.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_meeting_mode(enable: bool, dry_run: bool) -> int:
    dnd_path = _dnd_file()
    print(f"[Meeting] Schalte Meeting-Modus {'EIN (KI-Mikrofon + Studio-Webcam + Nicht-stören)' if enable else 'AUS (Standardbetrieb)'}...")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe {dnd_path} = {'true' if enable else 'false'}")
        if enable:
            print("  [DRY-RUN] $ kosmio-rnnoise enable --vad 50")
            print("  [DRY-RUN] $ kosmio-camera-pro apply-profile --preset studio")
        return 0

    dnd_path.parent.mkdir(parents=True, exist_ok=True)
    dnd_path.write_text("true\n" if enable else "false\n", encoding="utf-8", newline="\n")

    if enable:
        for tool, targs in (
            ("kosmio-rnnoise", ["enable", "--vad", "50"]),
            ("kosmio-camera-pro", ["apply-profile", "--preset", "studio"]),
        ):
            exe = shutil.which(tool) or (f"/usr/local/bin/{tool}" if Path(f"/usr/local/bin/{tool}").exists() else None)
            if exe:
                subprocess.run([exe, *targs], capture_output=True, check=False)

    sf = _state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps({"meeting_mode": enable, "do_not_disturb": enable}, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"[Meeting] Meeting-Modus ist jetzt {'AKTIV' if enable else 'DEAKTIVIERT'}.")
    return 0


def cmd_mic_mute(state: str, dry_run: bool) -> int:
    if shutil.which("wpctl") or dry_run:
        val = "toggle" if state == "toggle" else ("1" if state == "on" else "0")
        cmd = ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", val]
    else:
        val = "toggle" if state == "toggle" else ("1" if state == "on" else "0")
        cmd = ["pactl", "set-source-mute", "@DEFAULT_SOURCE@", val]
    print(f"[Meeting/Mic] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(cmd[0]):
        print(f"[FEHLER] {cmd[0]} nicht gefunden.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def run_teleprompter_gui(initial_text: str) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioTeleprompterApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Teleprompter")
            self.playing = False
            self.speed_px = 1.5

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Meeting & Video Teleprompter")
            win.set_default_size(760, 420)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Teleprompter", subtitle="Direkt unter der Webcam platzieren"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12, margin_start=16, margin_end=16)

            ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_play = Gtk.ToggleButton(label="Start / Pause")
            btn_play.add_css_class("suggested-action")
            btn_play.connect("toggled", lambda b: setattr(self, "playing", b.get_active()))
            btn_slower = Gtk.Button(label="Langsamer")
            btn_slower.connect("clicked", lambda _b: setattr(self, "speed_px", max(0.5, self.speed_px - 0.5)))
            btn_faster = Gtk.Button(label="Schneller")
            btn_faster.connect("clicked", lambda _b: setattr(self, "speed_px", min(8.0, self.speed_px + 0.5)))
            for w in (btn_play, btn_slower, btn_faster):
                ctrl.append(w)
            box.append(ctrl)

            tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
            tv.get_buffer().set_text(initial_text)
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            def tick() -> bool:
                if self.playing:
                    adj = sc.get_vadjustment()
                    adj.set_value(min(adj.get_upper(), adj.get_value() + self.speed_px))
                return True

            GLib.timeout_add(40, tick)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioTeleprompterApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-meeting",
        description="Kosmio OS Videokonferenz-, Virtuelle-Kamera- (v4l2loopback) & Meeting-Studio",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Virtueller Kamera, OBS & Nicht-stören anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_vc = sub.add_parser("virtual-cam", help="Virtuelle Webcam (v4l2loopback /dev/video10) aktivieren/deaktivieren")
    p_vc.add_argument("--state", choices=["on", "off"], default="on")
    p_vc.add_argument("--video-nr", type=int, default=10)
    p_vc.add_argument("--label", default="Kosmio Virtual Camera")

    p_mm = sub.add_parser("meeting-mode", help="1-Klick Meeting-Modus (KI-Mikrofon + Studio-Cam + DND) umschalten")
    p_mm.add_argument("--state", choices=["on", "off"], default="on")

    p_mu = sub.add_parser("mic-mute", help="Standard-Mikrofon stummschalten / umschalten")
    p_mu.add_argument("--state", choices=["toggle", "on", "off"], default="toggle")

    p_tp = sub.add_parser("teleprompter", help="Natives GTK4 Teleprompter-Fenster öffnen")
    p_tp.add_argument("--file", type=Path, default=None, help="Optionale Textdatei für den Teleprompter")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "virtual-cam":
        return cmd_virtual_cam(args.state == "on", args.video_nr, args.label, args.dry_run)
    if args.command == "meeting-mode":
        return cmd_meeting_mode(args.state == "on", args.dry_run)
    if args.command == "mic-mute":
        return cmd_mic_mute(args.state, args.dry_run)
    if args.command == "teleprompter":
        txt = (
            args.file.read_text(encoding="utf-8")
            if (args.file and args.file.exists())
            else "Willkommen im Kosmio OS Teleprompter!\n\nFüge hier dein Skript oder deine Stichpunkte ein und klicke oben auf 'Start / Pause'."
        )
        if args.dry_run or (not os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY")):
            print(f"[Teleprompter] Bereit ({len(txt)} Zeichen).")
            return 0
        return run_teleprompter_gui(txt)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

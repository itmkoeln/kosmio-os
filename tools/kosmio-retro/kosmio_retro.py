#!/usr/bin/env python3
"""
Kosmio OS Retro-Gaming & LucasArts Manager (kosmio-retro)

Bündelt DOSBox (SoundBlaster 16 + FluidSynth MIDI), ScummVM (SCUMM & GrimE 3D
für alle LucasArts-Klassiker) und kuratierte Lutris-Installationsskripte inkl.
nativer GTK4 / Libadwaita Starter-Oberfläche (`kosmio-retro --gui`).
"""

from __future__ import annotations

import argparse
import html
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def resolve_gaming_dirs(repo_root: Path | None) -> tuple[Path, Path]:
    if repo_root:
        return (repo_root / "gaming" / "lutris-scripts", repo_root / "gaming" / "dosbox" / "dosbox-kosmio.conf")
    sys_lutris = Path("/usr/share/kosmio/lutris-scripts")
    sys_dosbox = Path("/usr/share/kosmio/dosbox/dosbox-kosmio.conf")
    if sys_lutris.exists():
        return (sys_lutris, sys_dosbox)
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "gaming" / "lutris-scripts").exists():
            return (parent / "gaming" / "lutris-scripts", parent / "gaming" / "dosbox" / "dosbox-kosmio.conf")
    return (sys_lutris, sys_dosbox)


def _launch_detached(cmd: list[str]) -> None:
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def list_scripts(scripts_dir: Path) -> list[Path]:
    if not scripts_dir.exists():
        return []
    return sorted(scripts_dir.glob("*.yaml"))


def read_script_summary(path: Path) -> tuple[str, str]:
    name = path.stem
    runner = "unknown"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("runner:"):
            runner = line.split(":", 1)[1].strip()
    return name, runner


def cmd_status(scripts_dir: Path, dosbox_conf: Path) -> int:
    print("=== Kosmio OS Retro-Gaming, DOSBox, Lutris & LucasArts Status ===")
    for label, binary in [
        ("DOSBox", "dosbox"),
        ("ScummVM (SCUMM + GrimE)", "scummvm"),
        ("Lutris", "lutris"),
        ("FluidSynth MIDI", "fluidsynth"),
        ("Wine-Staging", "wine"),
    ]:
        state = f"Installiert ({shutil.which(binary)})" if shutil.which(binary) else "Vorbereitet (im ISO-Manifest)"
        print(f"  - {label:<26} {state}")
    print(f"  - DOSBox-Konfiguration:    {dosbox_conf} ({'vorhanden' if dosbox_conf.exists() else 'fehlt'})")
    print(f"  - Lutris-Skripte:          {len(list_scripts(scripts_dir))} Skripte in {scripts_dir}")
    return 0


def cmd_list(scripts_dir: Path) -> int:
    scripts = list_scripts(scripts_dir)
    print(f"{'ID':<42} {'Runner':<10} {'Titel'}")
    print("-" * 92)
    for sc in scripts:
        name, runner = read_script_summary(sc)
        print(f"{sc.stem:<42} {runner:<10} {name}")
    return 0


def cmd_lutris(dry_run: bool) -> int:
    cmd = ["lutris"]
    print("[Retro/Lutris] Starte Lutris Gaming-Plattform:", " ".join(cmd))
    if dry_run:
        return 0
    if not shutil.which("lutris"):
        print("[FEHLER] lutris ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached(cmd)
    return 0


def cmd_lutris_install(scripts_dir: Path, script_id: str, dry_run: bool) -> int:
    candidate = scripts_dir / (script_id if script_id.endswith(".yaml") else f"{script_id}.yaml")
    if not candidate.exists():
        print(f"[FEHLER] Lutris-Skript nicht gefunden: {candidate}", file=sys.stderr)
        return 2
    cmd = ["lutris", "-i", str(candidate)]
    print(f"[Retro/Lutris] Starte Lutris-Installer für '{candidate.stem}':", " ".join(cmd))
    if dry_run:
        return 0
    if not shutil.which("lutris"):
        print("[FEHLER] lutris ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached(cmd)
    return 0


def cmd_dosbox(dosbox_conf: Path, target: str | None, dry_run: bool) -> int:
    cmd = ["dosbox", "-conf", str(dosbox_conf)]
    if target:
        cmd.append(target)
    print("[Retro/DOSBox] Starte DOSBox mit Kosmio FluidSynth/OpenGL-Profil:", " ".join(cmd))
    if dry_run:
        return 0
    if not shutil.which("dosbox"):
        print("[FEHLER] dosbox ist nicht installiert.", file=sys.stderr)
        return 1
    _launch_detached(cmd)
    return 0


def cmd_scummvm(add_dir: str | None, dry_run: bool) -> int:
    if add_dir:
        cmd = ["scummvm", "--path", add_dir, "--add", "--recursive"]
        print("[Retro/ScummVM] Scanne LucasArts-/SCUMM-/GrimE-Spiele:", " ".join(cmd))
    else:
        cmd = ["scummvm", "--music-driver=fluidsynth", "--soundfont=/usr/share/soundfonts/FluidR3_GM.sf2"]
        print("[Retro/ScummVM] Starte ScummVM (LucasArts SCUMM & GrimE 3D):", " ".join(cmd))
    if dry_run:
        return 0
    if not shutil.which("scummvm"):
        print("[FEHLER] scummvm ist nicht installiert.", file=sys.stderr)
        return 1
    if add_dir:
        return subprocess.run(cmd, check=False).returncode
    _launch_detached(cmd)
    return 0


def run_gtk4_gui(scripts_dir: Path, dosbox_conf: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioRetroApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.RetroGaming")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Lutris, LucasArts & Retro-Gaming Hub")
            win.set_default_size(840, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Retro & LucasArts Hub",
                    subtitle="Lutris Installer • ScummVM (SCUMM & GrimE) • DOSBox + FluidSynth MIDI",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=12,
                margin_top=16,
                margin_bottom=16,
                margin_start=20,
                margin_end=20,
            )

            self.status_lbl = Gtk.Label(
                label="Starte Lutris, ScummVM oder DOSBox direkt oder wähle unten eines der kuratierten LucasArts-/Retro-Skripte.",
                xalign=0,
                wrap=True,
            )
            self.status_lbl.add_css_class("dim-label")
            box.append(self.status_lbl)

            top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_lutris = Gtk.Button(label="Lutris öffnen")
            btn_lutris.add_css_class("suggested-action")
            btn_lutris.connect("clicked", lambda _b: self._launch("Lutris", lambda: cmd_lutris(False)))

            btn_scumm = Gtk.Button(label="ScummVM (LucasArts)")
            btn_scumm.connect("clicked", lambda _b: self._launch("ScummVM", lambda: cmd_scummvm(None, False)))

            btn_dos = Gtk.Button(label="DOSBox (FluidSynth)")
            btn_dos.connect("clicked", lambda _b: self._launch("DOSBox", lambda: cmd_dosbox(dosbox_conf, None, False)))

            for w in (btn_lutris, btn_scumm, btn_dos):
                top_bar.append(w)
            box.append(top_bar)

            grp = Adw.PreferencesGroup(
                title=html.escape(f"Kuratierte Lutris-Installationsskripte ({len(list_scripts(scripts_dir))})", quote=False)
            )
            for sc in list_scripts(scripts_dir):
                title, runner = read_script_summary(sc)
                row = Adw.ActionRow(
                    title=html.escape(title, quote=False),
                    subtitle=html.escape(f"Runner: {runner} • Skript: {sc.name}", quote=False),
                )
                btn_inst = Gtk.Button(label="In Lutris installieren")
                btn_inst.set_valign(Gtk.Align.CENTER)
                btn_inst.connect(
                    "clicked",
                    lambda _b, sid=sc.stem, t=title: self._launch(f"Lutris ({t})", lambda: cmd_lutris_install(scripts_dir, sid, False)),
                )
                row.add_suffix(btn_inst)
                grp.add(row)

            sc_win = Gtk.ScrolledWindow(vexpand=True)
            sc_win.set_child(grp)
            box.append(sc_win)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _launch(self, label: str, fn: Any) -> None:
            rc = fn()
            if rc == 0:
                self.status_lbl.set_label(f"[Gestartet] {label} wurde erfolgreich geöffnet.")
            else:
                self.status_lbl.set_label(f"[Fehler] {label} konnte nicht gestartet werden (Paket prüfen).")

    return int(KosmioRetroApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-retro",
        description="Kosmio OS Retro-Gaming Manager (DOSBox, ScummVM, Lutris & LucasArts Klassiker)",
    )
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Pfad")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="Native GTK4/Libadwaita Retro- & Lutris-Oberfläche öffnen")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="Status von DOSBox, ScummVM, Lutris & Skripten anzeigen")
    sub.add_parser("list", help="Alle mitgelieferten Lutris-Installationsskripte anzeigen")
    sub.add_parser("lutris", help="Lutris Gaming-Plattform direkt starten")

    li = sub.add_parser("lutris-install", help="Mitgeliefertes Lutris-Skript starten")
    li.add_argument("script_id", help="ID des Lutris-Skripts (siehe 'kosmio-retro list')")

    db = sub.add_parser("dosbox", help="DOSBox mit Kosmio OpenGL/FluidSynth-Konfiguration starten")
    db.add_argument("target", nargs="?", default=None, help="Optionales DOS-Verzeichnis oder .EXE")

    sv = sub.add_parser("scummvm", help="ScummVM für LucasArts SCUMM & GrimE starten oder Spieleordner scannen")
    sv.add_argument("--add-dir", default=None, help="Verzeichnis mit eigenen LucasArts-Spieldaten scannen")

    args = parser.parse_args(argv)
    scripts_dir, dosbox_conf = resolve_gaming_dirs(args.repo_root.resolve() if args.repo_root else None)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(scripts_dir, dosbox_conf)
        except Exception as exc:
            print(f"[Retro] GTK4 nicht verfügbar ({exc}), wechsle auf Liste:", file=sys.stderr)
            return cmd_list(scripts_dir)

    if args.command in (None, "status"):
        return cmd_status(scripts_dir, dosbox_conf)
    if args.command == "list":
        return cmd_list(scripts_dir)
    if args.command == "lutris":
        return cmd_lutris(args.dry_run)
    if args.command == "lutris-install":
        return cmd_lutris_install(scripts_dir, args.script_id, args.dry_run)
    if args.command == "dosbox":
        return cmd_dosbox(dosbox_conf, args.target, args.dry_run)
    if args.command == "scummvm":
        return cmd_scummvm(args.add_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

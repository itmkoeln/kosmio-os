#!/usr/bin/env python3
"""
Kosmio Retro-Computer-Museum — Vorkonfigurierte BYO-Profile für Amiga, C64, Atari ST, MSX2 & Haiku/BeOS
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

CRT_SHADERS: dict[str, dict[str, str]] = {
    "trinitron": {
        "name": "Sony Trinitron Aperture Grille",
        "slang": "crt/crt-royale.slangp",
        "desc": "Warme RGB-Streifenmaske mit subtiler Scanline-Schärfe für Amiga & 16-Bit.",
    },
    "scanlines": {
        "name": "Klassische 15-kHz-Scanlines",
        "slang": "crt/crt-geom.slangp",
        "desc": "Authentische Röhren-Scanlines für C64, MSX2 & klassische Heimcomputer.",
    },
    "amber-mono": {
        "name": "Bernstein-Monochrom-Monitor",
        "slang": "crt/crt-aperture.slangp",
        "desc": "Retro-Bernstein-Look für Atari ST SM124 & klassische Text-/Terminal-Ära.",
    },
    "clean": {
        "name": "Pixel-Sharp (Integer Scale)",
        "slang": "interpolation/sharp-bilinear-simple.slangp",
        "desc": "Messerscharfe Pixel ohne Unschärfe für moderne 4K/5K-Displays.",
    },
}

MUSEUM_SYSTEMS: dict[str, dict[str, Any]] = {
    "amiga500": {
        "id": "amiga500",
        "name": "Commodore Amiga 500 (OCS/ECS)",
        "era": "1987",
        "cpu": "Motorola 68000 @ 7.09 MHz",
        "ram": "512 KB Chip + 512 KB Slow",
        "runner": "retroarch",
        "core": "puae_libretro.so",
        "alt_bin": "fs-uae",
        "media_exts": [".adf", ".ipf", ".lha", ".hdf"],
        "requires_byo_rom": "Kickstart 1.3 ROM (BYO — nicht enthalten)",
        "default_shader": "trinitron",
    },
    "amiga1200": {
        "id": "amiga1200",
        "name": "Commodore Amiga 1200 (AGA)",
        "era": "1992",
        "cpu": "Motorola 68EC020 @ 14.18 MHz",
        "ram": "2 MB Chip + 8 MB Fast",
        "runner": "retroarch",
        "core": "puae_libretro.so",
        "alt_bin": "fs-uae",
        "media_exts": [".adf", ".hdf", ".lha", ".cue"],
        "requires_byo_rom": "Kickstart 3.1 ROM (BYO — nicht enthalten)",
        "default_shader": "trinitron",
    },
    "c64": {
        "id": "c64",
        "name": "Commodore 64 (SID 6581/8580)",
        "era": "1982",
        "cpu": "MOS 6510 @ 0.985 MHz",
        "ram": "64 KB RAM",
        "runner": "retroarch",
        "core": "vice_x64sc_libretro.so",
        "alt_bin": "x64sc",
        "media_exts": [".d64", ".t64", ".prg", ".crt", ".tap"],
        "requires_byo_rom": "Eigene Disk-Images (.d64/.prg) — 100 % BYO",
        "default_shader": "scanlines",
    },
    "atari-st": {
        "id": "atari-st",
        "name": "Atari 1040ST / STE (MIDI Ready)",
        "era": "1986",
        "cpu": "Motorola 68000 @ 8 MHz",
        "ram": "1–4 MB RAM",
        "runner": "retroarch",
        "core": "hatari_libretro.so",
        "alt_bin": "hatari",
        "media_exts": [".st", ".msa", ".stx", ".hd"],
        "requires_byo_rom": "EmuTOS (Open Source) oder eigenes TOS-ROM (BYO)",
        "default_shader": "amber-mono",
    },
    "msx2": {
        "id": "msx2",
        "name": "MSX2 / MSX2+ Homecomputer",
        "era": "1985",
        "cpu": "Zilog Z80A @ 3.58 MHz",
        "ram": "128 KB RAM + 128 KB VRAM",
        "runner": "retroarch",
        "core": "bluemsx_libretro.so",
        "alt_bin": "openmsx",
        "media_exts": [".rom", ".dsk", ".cas", ".mx2"],
        "requires_byo_rom": "C-BIOS (Open Source) oder eigene MSX2-ROMs (BYO)",
        "default_shader": "scanlines",
    },
    "haiku-beos": {
        "id": "haiku-beos",
        "name": "Haiku / BeOS Desktop VM (QEMU KVM)",
        "era": "1995–2026",
        "cpu": "x86_64 KVM (4 vCPUs, 4 GB RAM)",
        "ram": "4096 MB",
        "runner": "qemu",
        "core": "qemu-system-x86_64",
        "alt_bin": "qemu-system-x86_64",
        "media_exts": [".iso", ".qcow2", ".img"],
        "requires_byo_rom": "Offizielles Haiku Anyboot-ISO oder eigenes BeOS-ISO (BYO)",
        "default_shader": "clean",
    },
}


def state_path_for(home: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit
    return home / ".config" / "kosmio" / "museum.json"


def load_config(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("profiles"), dict):
                return data
        except Exception:
            pass
    return {"version": 1, "profiles": {}}


def save_config(home: Path, explicit: Path | None, data: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def build_launch_command(system_id: str, profile: dict[str, Any], media_override: str | None = None) -> list[str]:
    if system_id not in MUSEUM_SYSTEMS:
        raise ValueError(f"Unbekanntes Museum-System: {system_id}")
    spec = MUSEUM_SYSTEMS[system_id]
    media = media_override or str(profile.get("media") or "")
    shader = str(profile.get("shader") or spec["default_shader"])

    if spec["runner"] == "qemu":
        disk = str(profile.get("disk") or f"~/.local/share/kosmio/museum/{system_id}.qcow2")
        cmd = [
            "qemu-system-x86_64",
            "-enable-kvm",
            "-m",
            "4096",
            "-smp",
            "4",
            "-vga",
            "virtio",
            "-device",
            "intel-hda",
            "-device",
            "hda-duplex",
            "-nic",
            "user,model=e1000",
            "-drive",
            f"file={disk},if=virtio",
        ]
        if media:
            cmd.extend(["-cdrom", media, "-boot", "d"])
        return cmd

    core_path = f"/usr/lib/libretro/{spec['core']}"
    cmd = ["retroarch", "-L", core_path]
    if shader in CRT_SHADERS:
        cmd.extend(["--set-shader", CRT_SHADERS[shader]["slang"]])
    if media:
        cmd.append(media)
    return cmd


def configure_system(
    home: Path,
    explicit: Path | None,
    system_id: str,
    rom: str,
    media: str,
    shader: str,
    gamepad: str,
    export_desktop: bool,
) -> dict[str, Any]:
    if system_id not in MUSEUM_SYSTEMS:
        raise ValueError(f"Unbekanntes Museum-System: {system_id}")
    if shader not in CRT_SHADERS:
        raise ValueError(f"Unbekannter CRT-Shader: {shader}")

    cfg = load_config(home, explicit)
    profile = {
        "system": system_id,
        "rom": rom,
        "media": media,
        "shader": shader,
        "gamepad": gamepad,
        "disk": str(home / ".local" / "share" / "kosmio" / "museum" / f"{system_id}.qcow2"),
    }
    cfg["profiles"][system_id] = profile
    saved = save_config(home, explicit, cfg)

    desktop_path: Path | None = None
    if export_desktop:
        desktop_path = export_desktop_entry(home, system_id)

    return {
        "system": MUSEUM_SYSTEMS[system_id]["name"],
        "profile": profile,
        "launch_cmd": build_launch_command(system_id, profile),
        "state_file": str(saved),
        "desktop_file": str(desktop_path) if desktop_path else None,
    }


def export_desktop_entry(home: Path, system_id: str) -> Path:
    spec = MUSEUM_SYSTEMS[system_id]
    app_dir = home / ".local" / "share" / "applications"
    app_dir.mkdir(parents=True, exist_ok=True)
    desk = app_dir / f"kosmio-museum-{system_id}.desktop"
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name=Museum: {spec['name']}\n"
        f"Comment=Kosmio Retro-Computer-Museum ({spec['era']} • {spec['cpu']})\n"
        f"Exec=/usr/local/bin/kosmio-museum launch --system {system_id}\n"
        "Icon=input-gaming-symbolic\n"
        "Terminal=false\n"
        "Categories=Game;Emulator;\n"
    )
    desk.write_text(content, encoding="utf-8", newline="\n")
    return desk


def sync_arcade(home: Path, explicit: Path | None) -> list[str]:
    cfg = load_config(home, explicit)
    created: list[str] = []
    for sid in cfg.get("profiles", {}):
        if sid in MUSEUM_SYSTEMS:
            created.append(str(export_desktop_entry(home, sid)))
    return created


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Museum] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioMuseumApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.RetroMuseum")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Retro-Computer-Museum")
            win.set_default_size(820, 600)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Retro-Computer-Museum",
                    subtitle="Amiga • C64 • Atari ST • MSX2 • Haiku/BeOS (100 % BYO) — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            cfg = load_config(home, explicit)
            status_lbl = Gtk.Label(
                label="Wähle ein klassisches System — eigene ROMs/ISOs (BYO) werden sauber mit CRT-Shader & Gamepad gestartet.",
                xalign=0,
            )
            status_lbl.set_wrap(True)
            box.append(status_lbl)

            grp = Adw.PreferencesGroup(title="Historische Systeme (1982–2026)")
            for sid, spec in MUSEUM_SYSTEMS.items():
                prof = cfg["profiles"].get(sid, {})
                shader = prof.get("shader", spec["default_shader"])
                row = Adw.ActionRow(
                    title=f"{spec['name']} ({spec['era']})",
                    subtitle=f"{spec['cpu']} • {spec['ram']} • Shader: {shader} • {spec['requires_byo_rom']}",
                )
                btn = Gtk.Button(label="Starten")
                btn.set_valign(Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")

                def on_launch(_b: Any, sys_id: str = sid) -> None:
                    cmd = build_launch_command(sys_id, cfg["profiles"].get(sys_id, {}))
                    if dry_run or not shutil.which(cmd[0]):
                        status_lbl.set_text(f"Startbefehl bereit: {' '.join(cmd)}")
                    else:
                        subprocess.Popen(cmd)
                        status_lbl.set_text(f"Gestartet: {MUSEUM_SYSTEMS[sys_id]['name']}")

                btn.connect("clicked", on_launch)
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

    app = KosmioMuseumApp()
    return int(app.run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kosmio-museum",
        description="Kosmio Retro-Computer-Museum — BYO-Profile für Amiga, C64, Atari ST, MSX2 & Haiku/BeOS",
    )
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--state-file", type=Path, default=None, help="Pfad zur Museum-Konfigurationsdatei")
    p.add_argument("--dry-run", action="store_true", help="Gibt Startbefehle aus ohne den Emulator zu starten")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4-Oberfläche")

    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt verfügbare Emulatoren, Systeme & konfigurierte BYO-Profile")
    st.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    ls = sub.add_parser("list-systems", help="Listet alle 6 Retro-Computer-Profile & CRT-Shader auf")
    ls.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    cf = sub.add_parser("configure", help="Konfiguriert ein BYO-System inkl. CRT-Shader & Gamepad-Profil")
    cf.add_argument("--system", required=True, choices=sorted(MUSEUM_SYSTEMS), help="System-ID")
    cf.add_argument("--rom", default="", help="Pfad zum eigenen BYO-ROM/Kickstart/BIOS")
    cf.add_argument("--media", default="", help="Pfad zu Disk-Image / ISO (.adf, .d64, .st, .iso)")
    cf.add_argument("--shader", choices=sorted(CRT_SHADERS), default="trinitron", help="CRT-Shader-Preset")
    cf.add_argument("--gamepad", default="auto-sdl", help="Gamepad-Belegungsprofil")
    cf.add_argument("--export-desktop", action="store_true", help="Erstellt Startmenü-/Arcade-.desktop-Eintrag")
    cf.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    ln = sub.add_parser("launch", help="Startet ein Retro-Computer-System")
    ln.add_argument("--system", required=True, choices=sorted(MUSEUM_SYSTEMS), help="System-ID")
    ln.add_argument("--media", default=None, help="Optionales Disk-Image / ISO für diesen Start")
    ln.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    sy = sub.add_parser("sync-arcade", help="Synchronisiert konfigurierte Systeme ins Startmenü & Kosmio Arcade")
    sy.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        return launch_gui(args.home, args.state_file, args.dry_run)

    if not args.cmd or args.cmd == "status":
        cfg = load_config(args.home, args.state_file)
        payload = {
            "systems_total": len(MUSEUM_SYSTEMS),
            "configured_profiles": sorted(cfg.get("profiles", {}).keys()),
            "shaders_available": sorted(CRT_SHADERS.keys()),
            "runners": {
                bin_name: bool(shutil.which(bin_name))
                for bin_name in ("retroarch", "fs-uae", "x64sc", "hatari", "openmsx", "qemu-system-x86_64")
            },
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        if getattr(args, "as_json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"[Museum] Systeme: {payload['systems_total']} | Konfiguriert: {len(payload['configured_profiles'])} | Shader: {len(payload['shaders_available'])}")
        return 0

    if args.cmd == "list-systems":
        payload = {"systems": list(MUSEUM_SYSTEMS.values()), "shaders": CRT_SHADERS}
        if args.as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            for s in MUSEUM_SYSTEMS.values():
                print(f" - {s['id']:<12} {s['name']} ({s['era']}) [{s['default_shader']}]")
        return 0

    if args.cmd == "configure":
        res = configure_system(
            args.home,
            args.state_file,
            args.system,
            args.rom,
            args.media,
            args.shader,
            args.gamepad,
            args.export_desktop,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Museum] {res['system']} konfiguriert (Shader: {res['profile']['shader']}).")
        return 0

    if args.cmd == "launch":
        cfg = load_config(args.home, args.state_file)
        prof = cfg.get("profiles", {}).get(args.system, {})
        cmd = build_launch_command(args.system, prof, args.media)
        if args.dry_run:
            payload = {"system": args.system, "cmd": cmd, "status": "dry-run"}
            if args.as_json:
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                print(f"[Museum Dry-Run] {' '.join(cmd)}")
            return 0
        exe = shutil.which(cmd[0])
        if not exe:
            print(f"[Museum] Runner '{cmd[0]}' nicht installiert — Befehl: {' '.join(cmd)}", file=sys.stderr)
            return 1
        subprocess.Popen([exe, *cmd[1:]])
        return 0

    if args.cmd == "sync-arcade":
        created = sync_arcade(args.home, args.state_file)
        payload = {"synced_desktop_files": created, "count": len(created)}
        if args.as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"[Museum] {len(created)} Einträge mit Startmenü & Kosmio Arcade synchronisiert.")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

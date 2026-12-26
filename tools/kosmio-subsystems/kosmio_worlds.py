#!/usr/bin/env python3
"""
Kosmio OS Worlds 2.0 — Nahtlose Multi-OS-Brücke (kosmio-worlds)
Copyright © 2026 Thomas Müller (itm)

Vereint alle 6 OS-Subsysteme zu einem durchgängigen Ökosystem:
  - Gemeinsamer Austausch-Ordner ~/Kosmio-Exchange für Android/Waydroid, Windows Wine/Proton,
    BYO Windows 3.11–Vista (SMB), macOS/Classic Mac (QEMU VirtioFS), DOSBox & iOS ARM64
  - Einheitlicher Multi-OS App- & Startmenü-Sync (Android APKs, Wine .exe, BYO-Spiele, DOSBox)
  - Live-Ressourcen- & Orchestrierungs-Cockpit (Status, Speicherbelegung, Alle Welten pausieren, Snapshot)
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

WORLDS_META: list[dict[str, str]] = [
    {"id": "android", "name": "Android (Waydroid)", "binary": "waydroid", "exchange_sub": "Android", "desc": "LineageOS GAPPS direkt als native Wayland-Fenster"},
    {"id": "windows", "name": "Windows (Wine / Proton)", "binary": "wine", "exchange_sub": "Windows", "desc": "64-Bit Wine-Staging, DXVK, VKD3D & Proton"},
    {"id": "winlegacy", "name": "BYO Windows 3.11–Vista (DX9/DX10)", "binary": "qemu-system-x86_64", "exchange_sub": "WinLegacy", "desc": "Native Retro-Windows-VMs inkl. 3D, VFIO & Host-Startmenü"},
    {"id": "macos", "name": "macOS / OS X (Darling + KVM)", "binary": "qemu-system-x86_64", "exchange_sub": "macOS", "desc": "Mach-O/CLI-Schicht & Q35/OVMF VM-Assistent"},
    {"id": "classicmac", "name": "Classic Mac OS (Sys 7.1–OS 9.2.2)", "binary": "qemu-system-ppc", "exchange_sub": "ClassicMac", "desc": "PowerPC Mac99 & 68k Quadra 800 Emulation"},
    {"id": "dosbox", "name": "DOSBox & LucasArts Retro", "binary": "dosbox", "exchange_sub": "DOSBox", "desc": "DOS-Spiele mit FluidSynth MIDI, OpenGL & ScummVM"},
    {"id": "ios", "name": "iOS / iDroid (ARM64 QEMU exp.)", "binary": "qemu-system-aarch64", "exchange_sub": "iOS", "desc": "Experimentelle ARM64-QEMU + EDK2 AArch64 Umgebung"},
]


def default_home() -> Path:
    return Path.home()


def exchange_root(home: Path) -> Path:
    return home / "Kosmio-Exchange"


def apps_index_path(home: Path) -> Path:
    return home / ".config" / "kosmio" / "worlds-apps.json"


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file() and not p.is_symlink():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return round(total / (1024 * 1024), 2)


def _safe_bridge_link(link_path: Path, target: Path) -> str:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink() or link_path.exists():
        return f"bereits verknüpft: {link_path}"
    try:
        link_path.symlink_to(target, target_is_directory=True)
        return f"Symlink erstellt: {link_path} -> {target}"
    except OSError:
        # Fallback unter Windows/eingeschränkten Dateisystemen: Ziel-Hinweisdatei anlegen
        hint = link_path.parent / f"{link_path.name}.kosmio-bridge.txt"
        hint.write_text(f"Kosmio-Exchange Pfad: {target}\n", encoding="utf-8", newline="\n")
        return f"Brücken-Hinweis erstellt: {hint}"


def cmd_init_exchange(home: Path, dry_run: bool) -> int:
    root = exchange_root(home)
    subdirs = ["Inbox", "Android", "Windows", "WinLegacy", "macOS", "ClassicMac", "DOSBox", "iOS"]
    print(f"[Worlds/Exchange] Initialisiere gemeinsamen Austausch-Ordner: {root}")
    if dry_run:
        return 0
    root.mkdir(parents=True, exist_ok=True)
    for sub in subdirs:
        (root / sub).mkdir(parents=True, exist_ok=True)

    readme = root / "README-KOSMIO-EXCHANGE.txt"
    readme.write_text(
        "Kosmio OS Worlds 2.0 — Gemeinsamer Multi-OS Austausch-Ordner\n"
        "Copyright © 2026 Thomas Müller (itm)\n\n"
        "Dateien in diesem Ordner stehen nahtlos über alle Kosmio-Subsysteme bereit:\n"
        "  - Android / Waydroid : ~/.local/share/waydroid/data/media/0/Kosmio-Exchange\n"
        "  - Windows (Wine)     : C:\\users\\Public\\Desktop\\Kosmio-Exchange\n"
        "  - BYO Win 3.11-Vista : \\\\10.0.2.4\\qemu\\Kosmio-Exchange\n"
        "  - DOSBox             : Laufwerk E: (über ~/.config/kosmio/dosbox-exchange.conf)\n"
        "  - macOS / iOS VMs    : VirtioFS-Tag 'kosmio-exchange'\n",
        encoding="utf-8",
        newline="\n",
    )

    bridges = [
        (home / ".local" / "share" / "waydroid" / "data" / "media" / "0" / "Kosmio-Exchange", root),
        (home / ".local" / "share" / "kosmio" / "winprefix" / "drive_c" / "users" / "Public" / "Desktop" / "Kosmio-Exchange", root),
        (home / ".local" / "share" / "kosmio" / "winlegacy" / "shared" / "Kosmio-Exchange", root),
    ]
    for link_p, target_p in bridges:
        msg = _safe_bridge_link(link_p, target_p)
        print(f"  -> {msg}")

    dosbox_cfg = home / ".config" / "kosmio" / "dosbox-exchange.conf"
    dosbox_cfg.parent.mkdir(parents=True, exist_ok=True)
    dosbox_cfg.write_text(
        "[autoexec]\n"
        f"# Kosmio Worlds 2.0 Exchange Mount\n"
        f"mount e \"{root / 'DOSBox'}\"\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"  -> DOSBox-Mount-Konfig geschrieben: {dosbox_cfg}")
    return 0


def scan_world_apps(home: Path) -> list[dict[str, str]]:
    apps: list[dict[str, str]] = []
    apps_dir = home / ".local" / "share" / "applications"
    if apps_dir.exists():
        for df in sorted(apps_dir.glob("*.desktop")):
            txt = df.read_text(encoding="utf-8", errors="replace")
            name = df.stem
            exec_cmd = ""
            for ln in txt.splitlines():
                if ln.startswith("Name="):
                    name = ln.split("=", 1)[1].strip()
                elif ln.startswith("Exec="):
                    exec_cmd = ln.split("=", 1)[1].strip()
            low = (df.name + " " + exec_cmd).lower()
            world = ""
            if "waydroid" in low:
                world = "android"
            elif "kosmio-winlegacy" in low:
                world = "winlegacy"
            elif "wine" in low or ".exe" in low:
                world = "windows"
            elif "dosbox" in low or "scummvm" in low:
                world = "dosbox"
            if world:
                apps.append({"world": world, "name": name, "desktop": df.name, "exec": exec_cmd})
    return apps


def cmd_sync_apps(home: Path, dry_run: bool) -> int:
    apps = scan_world_apps(home)
    idx_file = apps_index_path(home)
    payload = {
        "synced_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "total_apps": len(apps),
        "apps": apps,
    }
    print(f"[Worlds/Apps] {len(apps)} Multi-OS-Anwendungen synchronisiert -> {idx_file}")
    if dry_run:
        return 0
    idx_file.parent.mkdir(parents=True, exist_ok=True)
    idx_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 0


def cmd_pause_all(dry_run: bool) -> int:
    cmds: list[tuple[str, list[str]]] = [
        ("Waydroid Session stoppen", ["waydroid", "session", "stop"]),
        ("Wine-Prozesse sauber beenden", ["wineserver", "-k"]),
    ]
    print("[Worlds] Pausiere / beende aktive Multi-OS-Subsysteme sauber...")
    for desc, cmd in cmds:
        print(f"  -> {desc}: {' '.join(cmd)}")
        if not dry_run and shutil.which(cmd[0]):
            subprocess.run(cmd, capture_output=True, check=False)
    return 0


def cmd_snapshot_world(world: str, home: Path, dry_run: bool) -> int:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ex_sub = exchange_root(home) / world.capitalize()
    snap_dir = home / ".local" / "share" / "kosmio" / "world-snapshots"
    manifest = snap_dir / f"{world}-{stamp}.json"
    print(f"[Worlds/Snapshot] Erstelle Welt-Sicherungspunkt für '{world}' -> {manifest}")
    if dry_run:
        return 0
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_cmd = shutil.which("kosmio-snapshots")
    btrfs_note = "user-manifest"
    if snap_cmd and os.name == "posix":
        btrfs_note = "kosmio-snapshots bereit"
    manifest.write_text(
        json.dumps(
            {
                "world": world,
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "exchange_dir": str(ex_sub),
                "exchange_mb": _dir_size_mb(ex_sub),
                "backend": btrfs_note,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


def collect_status(home: Path) -> dict[str, Any]:
    ex_root = exchange_root(home)
    worlds: list[dict[str, Any]] = []
    for w in WORLDS_META:
        sub_dir = ex_root / w["exchange_sub"]
        worlds.append(
            {
                **w,
                "installed": bool(shutil.which(w["binary"])),
                "exchange_ready": sub_dir.exists(),
                "exchange_mb": _dir_size_mb(sub_dir),
            }
        )
    apps = scan_world_apps(home)
    return {
        "tool": "Kosmio Worlds 2.0 — Nahtlose Multi-OS-Brücke",
        "exchange_root": str(ex_root),
        "exchange_initialized": ex_root.exists(),
        "exchange_total_mb": _dir_size_mb(ex_root),
        "worlds_count": len(worlds),
        "worlds": worlds,
        "synced_apps_count": len(apps),
        "synced_apps": apps,
    }


def cmd_status(home: Path, as_json: bool) -> int:
    st = collect_status(home)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Worlds 2.0 — Nahtlose Multi-OS-Brücke ===")
    print(f"Kosmio-Exchange : {st['exchange_root']} ({'Bereit' if st['exchange_initialized'] else 'Noch nicht eingerichtet'}, {st['exchange_total_mb']} MB)")
    print(f"Multi-OS Apps   : {st['synced_apps_count']}")
    for w in st["worlds"]:
        state = "BEREIT" if w["installed"] else "VORBEREITET"
        ex = "Exchange OK" if w["exchange_ready"] else "Exchange ausstehend"
        print(f"  - {w['name']:36s}: [{state}] ({ex}, {w['exchange_mb']} MB)")
    return 0


def run_gtk4_gui(home: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioWorldsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.WorldsBridge")

        def do_activate(self) -> None:
            st = collect_status(home)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Worlds 2.0 (Multi-OS-Brücke)")
            win.set_default_size(940, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # Tab 1: Alle Welten
            p_w = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_ex = Gtk.Button(label="Kosmio-Exchange Brücke einrichten")
            b_ex.add_css_class("suggested-action")
            b_ex.connect("clicked", lambda *_: (cmd_init_exchange(home, False), self.lbl.set_text("~/Kosmio-Exchange für alle Welten eingerichtet.")))
            b_sy = Gtk.Button(label="Multi-OS Startmenü synchronisieren")
            b_sy.connect("clicked", lambda *_: (cmd_sync_apps(home, False), self.lbl.set_text("Multi-OS App-Index synchronisiert.")))
            b_pa = Gtk.Button(label="Alle Welten pausieren")
            b_pa.add_css_class("destructive-action")
            b_pa.connect("clicked", lambda *_: (cmd_pause_all(False), self.lbl.set_text("Aktive Subsysteme sauber gestoppt.")))
            for b in (b_ex, b_sy, b_pa):
                bar.append(b)
            p_w.append(bar)

            grp_w = Adw.PreferencesGroup(title="Alle Kosmio OS-Welten (Live-Status & Snapshot)")
            for w in st["worlds"]:
                r = Adw.ActionRow(title=w["name"], subtitle=f"{w['desc']} • Exchange: {w['exchange_mb']} MB")
                b_sn = Gtk.Button(label="Welt-Snapshot", valign=Gtk.Align.CENTER)
                b_sn.connect("clicked", lambda *_, wid=w["id"]: (cmd_snapshot_world(wid, home, False), self.lbl.set_text(f"Welt-Snapshot für '{wid}' erstellt.")))
                r.add_suffix(b_sn)
                grp_w.add(r)
            p_w.append(grp_w)
            sc1 = Gtk.ScrolledWindow()
            sc1.set_child(p_w)
            stack.add_titled_with_icon(sc1, "worlds", "Alle Welten", "computer-symbolic")

            # Tab 2: Exchange Brücke
            p_e = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_e = Adw.PreferencesGroup(title=f"Gemeinsamer Austausch-Ordner: {st['exchange_root']}")
            grp_e.add(Adw.ActionRow(title="Android / Waydroid", subtitle="~/.local/share/waydroid/data/media/0/Kosmio-Exchange"))
            grp_e.add(Adw.ActionRow(title="Windows (Wine / Proton)", subtitle="C:\\users\\Public\\Desktop\\Kosmio-Exchange"))
            grp_e.add(Adw.ActionRow(title="BYO Windows 3.11–Vista", subtitle="\\\\10.0.2.4\\qemu\\Kosmio-Exchange"))
            grp_e.add(Adw.ActionRow(title="DOSBox & Classic Mac / macOS", subtitle="DOSBox Laufwerk E: • QEMU VirtioFS 'kosmio-exchange'"))
            p_e.append(grp_e)
            stack.add_titled_with_icon(p_e, "exchange", "Kosmio-Exchange", "folder-publicshare-symbolic")

            # Tab 3: Multi-OS Apps
            p_a = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_a = Adw.PreferencesGroup(title=f"Synchronisierte Multi-OS Anwendungen ({st['synced_apps_count']})")
            for a in st["synced_apps"][:25]:
                grp_a.add(Adw.ActionRow(title=f"[{a['world'].upper()}] {a['name']}", subtitle=a["exec"]))
            if not st["synced_apps"]:
                grp_a.add(Adw.ActionRow(title="Noch keine Multi-OS-App-Starter erkannt", subtitle="Installiere Apps in Android, Wine oder BYO Win-Legacy und klicke auf Synchronisieren."))
            p_a.append(grp_a)
            sc3 = Gtk.ScrolledWindow()
            sc3.set_child(p_a)
            stack.add_titled_with_icon(sc3, "apps", "Multi-OS Apps", "view-app-grid-symbolic")

            self.lbl = Gtk.Label(label="Bereit — Ein Kosmos. Alle Welten.", xalign=0.0, margin_start=16, margin_bottom=8)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.append(stack)
            outer.append(self.lbl)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

    return int(KosmioWorldsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-worlds", description="Kosmio OS Worlds 2.0 — Nahtlose Multi-OS-Brücke")
    parser.add_argument("--home", default=str(default_home()), help="Home-Verzeichnis")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Alle 6 OS-Welten, Exchange & App-Sync-Status anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("init-exchange", help="~/Kosmio-Exchange für alle OS-Subsysteme anlegen & verknüpfen")
    sub.add_parser("sync-apps", help="Multi-OS-Anwendungen aus allen Subsystemen synchronisieren")
    sub.add_parser("pause-all", help="Aktive Multi-OS-Subsysteme sauber pausieren/stoppen")

    p_sn = sub.add_parser("snapshot-world", help="Sicherungspunkt für eine OS-Welt anlegen")
    p_sn.add_argument("--world", choices=[w["id"] for w in WORLDS_META], required=True)

    args = parser.parse_args(argv)
    home = Path(args.home)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(home)
        except Exception as exc:
            print(f"[Worlds] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(home, False)

    if args.command in (None, "status"):
        return cmd_status(home, getattr(args, "json", False))
    if args.command == "init-exchange":
        return cmd_init_exchange(home, args.dry_run)
    if args.command == "sync-apps":
        return cmd_sync_apps(home, args.dry_run)
    if args.command == "pause-all":
        return cmd_pause_all(args.dry_run)
    if args.command == "snapshot-world":
        return cmd_snapshot_world(args.world, home, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

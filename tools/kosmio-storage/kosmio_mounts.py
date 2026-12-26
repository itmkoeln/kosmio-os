#!/usr/bin/env python3
"""
Kosmio OS Lokaler Laufwerks- & Auto-Mount-Manager (kosmio-mounts)
Copyright © 2026 Thomas Müller (itm)

Ausschließlich für lokale physische Laufwerke (2. NVMe/SSD, Steam-Platte, NTFS/exFAT/Btrfs):
  - Listet lokale Partitionen via lsblk (UUID, Dateisystem, Größe, Label, Mountpoint)
  - Schreibt boot-sichere /etc/fstab-Einträge per UUID mit nofail,x-systemd.automount + .bak-Backup
  - 1-Klick-Presets: Steam-/Gaming-SSD (Btrfs zstd / ext4) & Windows-Datenlaufwerk (ntfs3)
  - Direktes Ein- & Aushängen über mount/umount + systemctl daemon-reload
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MOUNT_PRESETS: dict[str, dict[str, str]] = {
    "gaming-btrfs": {
        "label": "Steam- / Gaming-SSD (Btrfs + zstd)",
        "fstype": "btrfs",
        "options": "defaults,noatime,compress=zstd:3,nofail,x-systemd.automount,x-systemd.device-timeout=5s",
    },
    "gaming-ext4": {
        "label": "Steam- / Gaming-SSD (ext4)",
        "fstype": "ext4",
        "options": "defaults,noatime,nofail,x-systemd.automount,x-systemd.device-timeout=5s",
    },
    "windows-ntfs": {
        "label": "Lokales Windows-Datenlaufwerk (ntfs3)",
        "fstype": "ntfs3",
        "options": "uid=1000,gid=1000,iocharset=utf8,windows_names,nofail,x-systemd.automount,x-systemd.device-timeout=5s",
    },
    "exfat-data": {
        "label": "Austausch-Laufwerk (exFAT / FAT32)",
        "fstype": "exfat",
        "options": "uid=1000,gid=1000,umask=0022,nofail,x-systemd.automount,x-systemd.device-timeout=5s",
    },
}


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def parse_lsblk_json(text: str) -> list[dict[str, Any]]:
    partitions: list[dict[str, Any]] = []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return partitions

    def walk(nodes: list[dict[str, Any]], parent_model: str = "", parent_tran: str = "") -> None:
        for n in nodes:
            model = str(n.get("model") or parent_model or "").strip()
            tran = str(n.get("tran") or parent_tran or "").strip()
            uuid = str(n.get("uuid") or "").strip()
            fstype = str(n.get("fstype") or "").strip()
            if uuid and fstype and fstype not in ("swap", "crypto_LUKS", "LVM2_member"):
                partitions.append(
                    {
                        "name": str(n.get("name") or ""),
                        "path": str(n.get("path") or f"/dev/{n.get('name', '')}"),
                        "uuid": uuid,
                        "fstype": fstype,
                        "size": str(n.get("size") or ""),
                        "label": str(n.get("label") or ""),
                        "mountpoint": str(n.get("mountpoint") or ""),
                        "model": model,
                        "transport": tran,
                    }
                )
            if isinstance(n.get("children"), list):
                walk(n["children"], model, tran)

    walk(data.get("blockdevices", []))
    return partitions


def parse_fstab(fstab_path: Path) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    if not fstab_path.exists():
        return entries
    for raw in fstab_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 4:
            entries.append(
                {
                    "spec": parts[0],
                    "mountpoint": parts[1],
                    "fstype": parts[2],
                    "options": parts[3],
                    "dump": parts[4] if len(parts) > 4 else "0",
                    "passno": parts[5] if len(parts) > 5 else "0",
                }
            )
    return entries


def discover_local_partitions() -> list[dict[str, Any]]:
    if not shutil.which("lsblk"):
        return []
    p = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,PATH,UUID,FSTYPE,SIZE,LABEL,MOUNTPOINT,MODEL,TRAN"],
        capture_output=True,
        text=True,
        check=False,
    )
    if p.returncode != 0:
        return []
    return parse_lsblk_json(p.stdout)


def _write_fstab_safe(fstab_path: Path, content: str) -> int:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    if os.access(fstab_path.parent, os.W_OK) or not fstab_path.parent.exists():
        try:
            fstab_path.parent.mkdir(parents=True, exist_ok=True)
            if fstab_path.exists():
                shutil.copy2(fstab_path, fstab_path.with_name(f"{fstab_path.name}.{stamp}.bak"))
            fstab_path.write_text(content, encoding="utf-8", newline="\n")
            return 0
        except OSError:
            pass
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        if fstab_path.exists():
            subprocess.run(elevate_cmd(["cp", "-a", str(fstab_path), f"{fstab_path}.{stamp}.bak"]), check=False)
        return subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(fstab_path)]), check=False).returncode
    finally:
        tmp_path.unlink(missing_ok=True)


def build_fstab_line(uuid: str, mountpoint: str, fstype: str, options: str) -> str:
    safe_opts = options
    if "nofail" not in safe_opts:
        safe_opts = f"{safe_opts},nofail"
    return f"UUID={uuid}  {mountpoint}  {fstype}  {safe_opts}  0  0"


def cmd_add_mount(uuid: str, mountpoint: str, fstype: str, preset: str, options: str, fstab_path: Path, dry_run: bool) -> int:
    if not re.match(r"^[A-Za-z0-9_-]{4,64}$", uuid):
        print(f"[FEHLER] Ungültige Partitions-UUID: {uuid}", file=sys.stderr)
        return 1
    if not mountpoint.startswith("/") or " " in mountpoint:
        print(f"[FEHLER] Ungültiger Mountpoint (absolut, ohne Leerzeichen): {mountpoint}", file=sys.stderr)
        return 1
    if preset and preset in MOUNT_PRESETS:
        fstype = fstype or MOUNT_PRESETS[preset]["fstype"]
        options = options or MOUNT_PRESETS[preset]["options"]
    fstype = fstype or "auto"
    options = options or "defaults,noatime,nofail,x-systemd.automount,x-systemd.device-timeout=5s"

    new_line = build_fstab_line(uuid, mountpoint, fstype, options)
    existing = fstab_path.read_text(encoding="utf-8", errors="replace").splitlines() if fstab_path.exists() else []
    filtered = [ln for ln in existing if not ln.strip().startswith(f"UUID={uuid}") and (len(ln.split()) < 2 or ln.split()[1] != mountpoint)]
    filtered.append(f"# Kosmio Auto-Mount ({preset or fstype})")
    filtered.append(new_line)
    rendered = "\n".join(filtered).rstrip() + "\n"

    print(f"[Mounts] Trage lokalen Auto-Mount ein -> {fstab_path}")
    print(f"  {new_line}")
    if dry_run:
        return 0
    rc = _write_fstab_safe(fstab_path, rendered)
    if rc == 0 and fstab_path == Path("/etc/fstab"):
        subprocess.run(elevate_cmd(["mkdir", "-p", mountpoint]), check=False)
        if shutil.which("systemctl"):
            subprocess.run(elevate_cmd(["systemctl", "daemon-reload"]), check=False)
        if shutil.which("mount"):
            subprocess.run(elevate_cmd(["mount", mountpoint]), check=False)
    return rc


def cmd_remove_mount(uuid: str, fstab_path: Path, dry_run: bool) -> int:
    if not fstab_path.exists():
        print(f"[Mounts] Datei nicht vorhanden: {fstab_path}")
        return 0
    lines = fstab_path.read_text(encoding="utf-8", errors="replace").splitlines()
    kept = [ln for ln in lines if f"UUID={uuid}" not in ln]
    print(f"[Mounts] Entferne UUID={uuid} aus {fstab_path}")
    if dry_run:
        return 0
    rc = _write_fstab_safe(fstab_path, ("\n".join(kept).rstrip() + "\n") if kept else "")
    if rc == 0 and fstab_path == Path("/etc/fstab") and shutil.which("systemctl"):
        subprocess.run(elevate_cmd(["systemctl", "daemon-reload"]), check=False)
    return rc


def cmd_mount_action(action: str, mountpoint: str, dry_run: bool) -> int:
    cmd = ["mount", mountpoint] if action == "mount" else ["umount", mountpoint]
    print(f"[Mounts] {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(elevate_cmd(cmd), check=False).returncode


def collect_status(fstab_path: Path) -> dict[str, Any]:
    parts = discover_local_partitions()
    fstab = parse_fstab(fstab_path)
    return {
        "tool": "Kosmio Lokaler Laufwerks- & Auto-Mount-Manager",
        "fstab_path": str(fstab_path),
        "lsblk_available": bool(shutil.which("lsblk")),
        "partitions": parts,
        "fstab_entries": fstab,
        "presets": MOUNT_PRESETS,
    }


def cmd_status(fstab_path: Path, as_json: bool) -> int:
    st = collect_status(fstab_path)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Lokaler Laufwerks- & Auto-Mount-Manager ===")
    print(f"Erkannte lokale Partitionen: {len(st['partitions'])}")
    for p in st["partitions"]:
        print(f"  - {p['path']} ({p['size']} {p['fstype']}, Label={p['label'] or '-'}, UUID={p['uuid']}) -> {p['mountpoint'] or '(nicht eingehängt)'}")
    print(f"fstab-Einträge ({fstab_path}): {len(st['fstab_entries'])}")
    for e in st["fstab_entries"]:
        print(f"  - {e['spec']} -> {e['mountpoint']} ({e['fstype']})")
    return 0


def run_gtk4_gui(fstab_path: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioMountsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.LocalMounts")

        def do_activate(self) -> None:
            st = collect_status(fstab_path)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Lokaler Laufwerks- & Auto-Mount-Manager")
            win.set_default_size(880, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Lokale Auto-Mounts", subtitle="2. NVMe/SSD • Steam-Spieleplatte • Windows NTFS/exFAT • Boot-sicher (nofail + automount)"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_p = Adw.PreferencesGroup(title=f"Lokale Partitionen ({len(st['partitions'])})")
            self.uuids = [p["uuid"] for p in st["partitions"]] or [""]
            labels = [f"{p['path']} — {p['size']} {p['fstype']} ({p['label'] or p['model'] or p['uuid'][:8]})" for p in st["partitions"]] or ["Keine lokalen Partitionen über lsblk erkannt"]
            self.dd_part = Gtk.DropDown.new_from_strings(labels)
            r_p = Adw.ActionRow(title="Partition auswählen")
            r_p.add_suffix(self.dd_part)
            self.ent_mp = Adw.EntryRow(title="Ziel-Mountpoint (z. B. /mnt/games oder /mnt/windows-daten)")
            self.ent_mp.set_text("/mnt/games")
            self.preset_keys = list(MOUNT_PRESETS.keys())
            self.dd_pre = Gtk.DropDown.new_from_strings([MOUNT_PRESETS[k]["label"] for k in self.preset_keys])
            r_pre = Adw.ActionRow(title="Mount-Profil (immer mit nofail & automount)")
            r_pre.add_suffix(self.dd_pre)
            for w in (r_p, self.ent_mp, r_pre):
                grp_p.add(w)
            box.append(grp_p)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_add = Gtk.Button(label="Dauerhaft in /etc/fstab eintragen & einhängen")
            b_add.add_css_class("suggested-action")
            b_add.connect("clicked", self._on_add)
            b_rem = Gtk.Button(label="Aus fstab entfernen")
            b_rem.connect("clicked", self._on_rem)
            btn_row.append(b_add)
            btn_row.append(b_rem)
            box.append(btn_row)

            grp_f = Adw.PreferencesGroup(title=f"Aktive /etc/fstab-Einträge ({len(st['fstab_entries'])})")
            for e in st["fstab_entries"][:20]:
                r = Adw.ActionRow(title=f"{e['mountpoint']} ({e['fstype']})", subtitle=f"{e['spec']} • {e['options'][:80]}")
                b_m = Gtk.Button(label="Mount", valign=Gtk.Align.CENTER)
                b_m.connect("clicked", lambda *_, mp=e["mountpoint"]: (cmd_mount_action("mount", mp, False), self.lbl.set_text(f"Eingehängt: {mp}")))
                b_u = Gtk.Button(label="Unmount", valign=Gtk.Align.CENTER)
                b_u.connect("clicked", lambda *_, mp=e["mountpoint"]: (cmd_mount_action("unmount", mp, False), self.lbl.set_text(f"Ausgehängt: {mp}")))
                r.add_suffix(b_m)
                r.add_suffix(b_u)
                grp_f.add(r)
            box.append(grp_f)

            self.lbl = Gtk.Label(label="Bereit. Vor jeder Änderung an /etc/fstab wird ein .bak-Backup angelegt.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _on_add(self, *_: object) -> None:
            uuid = self.uuids[min(int(self.dd_part.get_selected()), len(self.uuids) - 1)]
            mp = self.ent_mp.get_text().strip()
            pre = self.preset_keys[min(int(self.dd_pre.get_selected()), len(self.preset_keys) - 1)]
            rc = cmd_add_mount(uuid, mp, "", pre, "", fstab_path, False)
            self.lbl.set_text(f"Auto-Mount {mp} gespeichert (Exit {rc}).")

        def _on_rem(self, *_: object) -> None:
            uuid = self.uuids[min(int(self.dd_part.get_selected()), len(self.uuids) - 1)]
            rc = cmd_remove_mount(uuid, fstab_path, False)
            self.lbl.set_text(f"Auto-Mount entfernt (Exit {rc}).")

    return int(KosmioMountsApp().run([]))


def check_windows_ntfs(mount_roots: list[Path] | None = None) -> dict[str, Any]:
    """Prüft gemountete NTFS-Laufwerke auf Windows Schnellstart (hiberfil.sys) & Read-Only-Sperre."""
    targets: list[tuple[str, Path, bool]] = []
    if mount_roots:
        for p in mount_roots:
            targets.append((str(p), p, False))
    else:
        proc_mounts = Path("/proc/mounts")
        if proc_mounts.exists():
            for ln in proc_mounts.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = ln.split()
                if len(parts) >= 4 and parts[2] in ("ntfs", "ntfs3", "fuseblk"):
                    opts = parts[3].split(",")
                    targets.append((parts[0], Path(parts[1]), "ro" in opts))
    findings: list[dict[str, Any]] = []
    for dev, mp, is_ro in targets:
        hiber = False
        if mp.exists():
            hiber = (mp / "hiberfil.sys").exists() or (mp / "HIBERFIL.SYS").exists()
        status = "warning" if (hiber or is_ro) else "ok"
        findings.append({
            "device": dev,
            "mountpoint": str(mp),
            "hiberfil_detected": hiber,
            "read_only": is_ro,
            "status": status,
            "fix_hint": "In Windows als Admin 'powercfg /h off' ausführen (oder unter Linux 'sudo ntfsfix -d <dev>') — verhindert NTFS-Sperren bei Dual-Boot." if (hiber or is_ro) else "Sauber beschreibbar (kein Windows Fast Startup aktiv).",
        })
    return {
        "tool": "Kosmio Dual-Boot NTFS Fast-Startup Check",
        "checked_count": len(findings),
        "warnings": sum(1 for f in findings if f["status"] != "ok"),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-mounts", description="Kosmio OS Lokaler Laufwerks- & Auto-Mount-Manager")
    parser.add_argument("--fstab", default="/etc/fstab", help="Pfad zu fstab (Standard: /etc/fstab)")
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Laufwerks-Auto-Mount-Manager öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Lokale Partitionen & fstab-Einträge anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ad = sub.add_parser("add", help="Lokale Partition boot-sicher per UUID in fstab eintragen")
    p_ad.add_argument("--uuid", required=True)
    p_ad.add_argument("--mountpoint", required=True)
    p_ad.add_argument("--fstype", default="")
    p_ad.add_argument("--preset", choices=list(MOUNT_PRESETS.keys()), default="")
    p_ad.add_argument("--options", default="")

    p_rm = sub.add_parser("remove", help="UUID-Eintrag aus fstab entfernen")
    p_rm.add_argument("--uuid", required=True)

    p_mo = sub.add_parser("mount", help="Mountpoint einhängen")
    p_mo.add_argument("--mountpoint", required=True)

    p_um = sub.add_parser("unmount", help="Mountpoint sicher aushängen")
    p_um.add_argument("--mountpoint", required=True)

    p_win = sub.add_parser("check-windows-ntfs", help="Prüft NTFS-Partitionen auf Windows Fast Startup (hiberfil.sys)")
    p_win.add_argument("--mount-root", type=Path, action="append", default=None, help="Expliziter Mount-Ordner zum Prüfen")
    p_win.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    args = parser.parse_args(argv)
    if args.command == "check-windows-ntfs":
        res = check_windows_ntfs(args.mount_root)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"=== Kosmio Windows NTFS Fast-Startup Prüfung ({res['checked_count']} geprüft, {res['warnings']} Warnungen) ===")
            for f in res["findings"]:
                print(f"  • {f['mountpoint']} [{f['status'].upper()}] hiberfil={f['hiberfil_detected']} — {f['fix_hint']}")
        return 0
    fstab_path = Path(args.fstab)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(fstab_path)
        except Exception as exc:
            print(f"[Mounts] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(fstab_path, False)

    if args.command in (None, "status"):
        return cmd_status(fstab_path, getattr(args, "json", False))
    if args.command == "add":
        return cmd_add_mount(args.uuid, args.mountpoint, args.fstype, args.preset, args.options, fstab_path, args.dry_run)
    if args.command == "remove":
        return cmd_remove_mount(args.uuid, fstab_path, args.dry_run)
    if args.command == "mount":
        return cmd_mount_action("mount", args.mountpoint, args.dry_run)
    if args.command == "unmount":
        return cmd_mount_action("unmount", args.mountpoint, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

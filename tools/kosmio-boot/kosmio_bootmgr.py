#!/usr/bin/env python3
"""
Kosmio OS Boot- & UEFI-Manager (kosmio-bootmgr)
Copyright © 2026 Thomas Müller (itm)

Grafische & CLI-Steuerung für systemd-boot & UEFI-NVRAM:
  - Standard-OS & Boot-Timeout in /boot/loader/loader.conf verwalten
  - 1-Klick „Einmalig neu starten in …“ (bootctl set-oneshot / efibootmgr -n)
  - 1-Klick Neustart direkt ins UEFI-BIOS (systemctl reboot --firmware-setup)
  - Kernel-Bootparameter pro Eintrag sicher hinzufügen/entfernen (inkl. .bak-Backup)
  - Kosmio Btrfs A/B-Slot-Status-Übersicht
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

DEFAULT_BOOT_DIR = Path("/boot")


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def parse_loader_conf(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            result[parts[0].strip()] = parts[1].strip()
    return result


def parse_boot_entry_file(path: Path) -> dict[str, Any]:
    title = path.stem
    linux = ""
    options: list[str] = []
    version = ""
    try:
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            key, val = parts[0].strip().lower(), parts[1].strip()
            if key == "title":
                title = val
            elif key == "version":
                version = val
            elif key == "linux":
                linux = val
            elif key == "options":
                options.extend(val.split())
    except OSError:
        pass
    return {
        "id": path.name,
        "title": title,
        "version": version,
        "linux": linux,
        "options": options,
        "path": str(path),
        "is_kosmio_slot_a": "root-a" in " ".join(options).lower() or "slot-a" in path.name.lower(),
        "is_kosmio_slot_b": "root-b" in " ".join(options).lower() or "slot-b" in path.name.lower(),
    }


def parse_efibootmgr_output(text: str) -> dict[str, Any]:
    boot_current = ""
    boot_next = ""
    boot_order: list[str] = []
    entries: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("BootCurrent:"):
            boot_current = line.split(":", 1)[1].strip()
        elif line.startswith("BootNext:"):
            boot_next = line.split(":", 1)[1].strip()
        elif line.startswith("BootOrder:"):
            boot_order = [x.strip() for x in line.split(":", 1)[1].split(",") if x.strip()]
        else:
            m = re.match(r"^Boot([0-9A-Fa-f]{4})(\*)?\s+(.+?)(?:\t.*)?$", line)
            if m:
                entries.append(
                    {
                        "num": m.group(1).upper(),
                        "active": bool(m.group(2)),
                        "label": m.group(3).strip(),
                    }
                )
    return {
        "boot_current": boot_current,
        "boot_next": boot_next,
        "boot_order": boot_order,
        "entries": entries,
    }


def discover_boot_entries(boot_dir: Path = DEFAULT_BOOT_DIR) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    entries_dir = boot_dir / "loader" / "entries"
    if entries_dir.exists():
        for p in sorted(entries_dir.glob("*.conf")):
            entries.append(parse_boot_entry_file(p))
    if not entries and boot_dir == DEFAULT_BOOT_DIR and shutil.which("bootctl"):
        p = subprocess.run(["bootctl", "list", "--json=short"], capture_output=True, text=True, check=False)
        if p.returncode == 0 and p.stdout.strip().startswith("["):
            try:
                raw_list = json.loads(p.stdout)
                for item in raw_list:
                    opts = item.get("options", [])
                    if isinstance(opts, str):
                        opts = opts.split()
                    entries.append(
                        {
                            "id": str(item.get("id", "")),
                            "title": str(item.get("showTitle") or item.get("title") or item.get("id") or "Unbekannt"),
                            "version": str(item.get("version", "")),
                            "linux": str(item.get("linux", "")),
                            "options": list(opts),
                            "path": str(item.get("path", "")),
                            "is_default": bool(item.get("isDefault", False)),
                            "is_selected": bool(item.get("isSelected", False)),
                        }
                    )
            except json.JSONDecodeError:
                pass
    return entries


def read_uefi_state() -> dict[str, Any]:
    if shutil.which("efibootmgr"):
        p = subprocess.run(["efibootmgr"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return parse_efibootmgr_output(p.stdout)
    return {"boot_current": "", "boot_next": "", "boot_order": [], "entries": []}


def read_active_cmdline() -> str:
    cmdline_path = Path("/proc/cmdline")
    if cmdline_path.exists():
        try:
            return cmdline_path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""
    return ""


def collect_status(boot_dir: Path = DEFAULT_BOOT_DIR) -> dict[str, Any]:
    loader_path = boot_dir / "loader" / "loader.conf"
    loader_cfg: dict[str, str] = {}
    if loader_path.exists():
        try:
            loader_cfg = parse_loader_conf(loader_path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    entries = discover_boot_entries(boot_dir)
    uefi = read_uefi_state()
    cmdline = read_active_cmdline()
    active_slot = "A" if "@root-a" in cmdline else ("B" if "@root-b" in cmdline else "Unbekannt / Live")
    return {
        "tool": "Kosmio Boot- & UEFI-Manager",
        "boot_dir": str(boot_dir),
        "uefi_firmware": Path("/sys/firmware/efi").exists(),
        "bootctl_available": bool(shutil.which("bootctl")),
        "efibootmgr_available": bool(shutil.which("efibootmgr")),
        "active_ab_slot": active_slot,
        "default_entry": loader_cfg.get("default", ""),
        "timeout": loader_cfg.get("timeout", "5"),
        "loader_conf": loader_cfg,
        "entries": entries,
        "uefi": uefi,
        "active_cmdline": cmdline,
    }


def _write_privileged_file(target: Path, content: str, backup: bool = True) -> int:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    if os.access(target.parent, os.W_OK) and (not target.exists() or os.access(target, os.W_OK)):
        if backup and target.exists():
            shutil.copy2(target, target.with_suffix(target.suffix + f".{stamp}.bak"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        return 0
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        if backup and target.exists():
            subprocess.run(elevate_cmd(["cp", "-a", str(target), f"{target}.{stamp}.bak"]), check=False)
        res = subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(target)]), check=False)
        return res.returncode
    finally:
        tmp_path.unlink(missing_ok=True)


def update_loader_key(boot_dir: Path, key: str, value: str, dry_run: bool) -> int:
    loader_path = boot_dir / "loader" / "loader.conf"
    existing = loader_path.read_text(encoding="utf-8", errors="replace").splitlines() if loader_path.exists() else []
    new_lines: list[str] = []
    replaced = False
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and stripped.split(None, 1)[0] == key:
            new_lines.append(f"{key} {value}")
            replaced = True
        else:
            new_lines.append(line)
    if not replaced:
        new_lines.append(f"{key} {value}")
    new_text = "\n".join(new_lines).rstrip() + "\n"
    print(f"[BootMgr] Setze {key}={value} in {loader_path}")
    if dry_run:
        return 0
    return _write_privileged_file(loader_path, new_text, backup=True)


def cmd_set_default(entry: str, boot_dir: Path, dry_run: bool) -> int:
    if boot_dir == DEFAULT_BOOT_DIR and shutil.which("bootctl") and not dry_run:
        rc = subprocess.run(elevate_cmd(["bootctl", "set-default", entry]), check=False).returncode
        if rc == 0:
            print(f"[BootMgr] Standard-Boot-Eintrag über bootctl gesetzt: {entry}")
            return 0
    return update_loader_key(boot_dir, "default", entry, dry_run)


def cmd_set_timeout(seconds: int, boot_dir: Path, dry_run: bool) -> int:
    sec = max(0, min(60, int(seconds)))
    if boot_dir == DEFAULT_BOOT_DIR and shutil.which("bootctl") and not dry_run:
        rc = subprocess.run(elevate_cmd(["bootctl", "set-timeout", str(sec)]), check=False).returncode
        if rc == 0:
            print(f"[BootMgr] Boot-Timeout über bootctl gesetzt: {sec} s")
            return 0
    return update_loader_key(boot_dir, "timeout", str(sec), dry_run)


def cmd_oneshot(entry: str, uefi_num: str, reboot_now: bool, dry_run: bool) -> int:
    if uefi_num:
        cmd = ["efibootmgr", "-n", uefi_num.upper()]
        print(f"[BootMgr] Einmaliger UEFI-NVRAM-Boot (BootNext={uefi_num.upper()}): {' '.join(cmd)}")
        if not dry_run:
            if not shutil.which("efibootmgr"):
                print("[FEHLER] efibootmgr nicht installiert.", file=sys.stderr)
                return 1
            rc = subprocess.run(elevate_cmd(cmd), check=False).returncode
            if rc != 0:
                return rc
    elif entry:
        cmd = ["bootctl", "set-oneshot", entry]
        print(f"[BootMgr] Einmaliger systemd-boot-Eintrag: {' '.join(cmd)}")
        if not dry_run:
            if not shutil.which("bootctl"):
                print("[FEHLER] bootctl nicht installiert.", file=sys.stderr)
                return 1
            rc = subprocess.run(elevate_cmd(cmd), check=False).returncode
            if rc != 0:
                return rc
    else:
        print("[FEHLER] Bitte --entry oder --uefi-num angeben.", file=sys.stderr)
        return 1

    if reboot_now:
        print("[BootMgr] Starte System jetzt neu (systemctl reboot)...")
        if not dry_run:
            return subprocess.run(elevate_cmd(["systemctl", "reboot"]), check=False).returncode
    return 0


def cmd_reboot_firmware(dry_run: bool) -> int:
    cmd = ["systemctl", "reboot", "--firmware-setup"]
    print(f"[BootMgr] Neustart direkt ins UEFI-BIOS/Firmware-Setup: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(elevate_cmd(cmd), check=False).returncode


def cmd_kernel_params(entry: str, add_params: list[str], remove_params: list[str], boot_dir: Path, dry_run: bool) -> int:
    entry_path = boot_dir / "loader" / "entries" / (entry if entry.endswith(".conf") else f"{entry}.conf")
    if not entry_path.exists():
        print(f"[FEHLER] Boot-Eintrag nicht gefunden: {entry_path}", file=sys.stderr)
        return 1
    lines = entry_path.read_text(encoding="utf-8", errors="replace").splitlines()
    new_lines: list[str] = []
    updated = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("options ") and not updated:
            tokens = stripped.split()[1:]
            for rem in remove_params:
                tokens = [t for t in tokens if t != rem and not t.startswith(rem + "=")]
            for add in add_params:
                if add and add not in tokens:
                    tokens.append(add)
            new_lines.append("options " + " ".join(tokens))
            updated = True
        else:
            new_lines.append(line)
    if not updated and add_params:
        new_lines.append("options " + " ".join(add_params))
    new_text = "\n".join(new_lines).rstrip() + "\n"
    print(f"[BootMgr] Aktualisiere Kernel-Parameter in {entry_path} (+{add_params} / -{remove_params})")
    if dry_run:
        print(new_text)
        return 0
    return _write_privileged_file(entry_path, new_text, backup=True)


def cmd_status(boot_dir: Path, as_json: bool) -> int:
    st = collect_status(boot_dir)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Boot- & UEFI-Manager ===")
    print(f"UEFI-Modus      : {'Aktiv' if st['uefi_firmware'] else 'BIOS / Testumgebung'}")
    print(f"Aktiver A/B-Slot: {st['active_ab_slot']}")
    print(f"Standard-OS     : {st['default_entry'] or '(automatisch)'}")
    print(f"Boot-Timeout    : {st['timeout']} s")
    print(f"systemd-boot    : {len(st['entries'])} Einträge")
    for e in st["entries"]:
        print(f"  - {e['id']}: {e['title']} ({' '.join(e['options'][:4])})")
    if st["uefi"]["entries"]:
        print(f"UEFI-NVRAM      : {len(st['uefi']['entries'])} Einträge (Current: {st['uefi']['boot_current']})")
        for u in st["uefi"]["entries"]:
            print(f"  - Boot{u['num']}: {u['label']}")
    return 0


def run_gtk4_gui(boot_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBootMgrApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.BootMgr")

        def do_activate(self) -> None:
            st = collect_status(boot_dir)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Boot- & UEFI-Manager")
            win.set_default_size(840, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Boot- & UEFI-Manager", subtitle="systemd-boot • Dual-Boot • Einmal-Neustart • UEFI-BIOS • Kernel-Parameter"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_info = Adw.PreferencesGroup(title="System- & Bootloader-Status")
            grp_info.add(Adw.ActionRow(title="Aktiver Kosmio Btrfs A/B-Slot", subtitle=str(st["active_ab_slot"])))
            grp_info.add(Adw.ActionRow(title="Aktuelle Kernel-Befehlszeile", subtitle=str(st["active_cmdline"] or "Keine (/proc/cmdline nicht lesbar)")[:140]))
            box.append(grp_info)

            grp_boot = Adw.PreferencesGroup(title="Standard-Betriebssystem & Einmaliger Neustart")
            self.entry_ids = [e["id"] for e in st["entries"]] or ["kosmio-slot-a.conf"]
            labels = [f"{e['title']} ({e['id']})" for e in st["entries"]] or ["Keine Einträge in /boot/loader/entries gefunden"]
            self.dd_entry = Gtk.DropDown.new_from_strings(labels)
            r_ent = Adw.ActionRow(title="Boot-Eintrag (systemd-boot)")
            r_ent.add_suffix(self.dd_entry)
            grp_boot.add(r_ent)

            self.spin_to = Adw.SpinRow.new_with_range(0, 60, 1)
            self.spin_to.set_title("Boot-Menü Timeout (Sekunden)")
            try:
                self.spin_to.set_value(float(st["timeout"]))
            except ValueError:
                self.spin_to.set_value(5.0)
            grp_boot.add(self.spin_to)
            box.append(grp_boot)

            act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_def = Gtk.Button(label="Als Standard setzen")
            b_def.add_css_class("suggested-action")
            b_def.connect("clicked", self._on_set_default)
            b_to = Gtk.Button(label="Timeout speichern")
            b_to.connect("clicked", self._on_set_timeout)
            b_one = Gtk.Button(label="Einmalig beim nächsten Start")
            b_one.connect("clicked", self._on_oneshot)
            b_fw = Gtk.Button(label="Jetzt ins UEFI-BIOS neu starten")
            b_fw.add_css_class("destructive-action")
            b_fw.connect("clicked", lambda *_: (cmd_reboot_firmware(False), self.lbl.set_text("UEFI-Firmware-Neustart angefordert.")))
            for b in (b_def, b_to, b_one, b_fw):
                act_row.append(b)
            box.append(act_row)

            grp_k = Adw.PreferencesGroup(title="Kernel-Parameter-Editor (mit automatischem .bak-Backup)")
            self.ent_param = Adw.EntryRow(title="Kernel-Parameter (z. B. amd_iommu=on oder quiet)")
            grp_k.add(self.ent_param)
            box.append(grp_k)

            k_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_add = Gtk.Button(label="Parameter hinzufügen")
            b_add.connect("clicked", self._on_add_param)
            b_rem = Gtk.Button(label="Parameter entfernen")
            b_rem.connect("clicked", self._on_rem_param)
            k_row.append(b_add)
            k_row.append(b_rem)
            box.append(k_row)

            self.lbl = Gtk.Label(label="Bereit. Änderungen an /boot werden über pkexec mit Backup geschrieben.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _selected_entry(self) -> str:
            idx = int(self.dd_entry.get_selected())
            return self.entry_ids[min(idx, len(self.entry_ids) - 1)]

        def _on_set_default(self, *_: object) -> None:
            rc = cmd_set_default(self._selected_entry(), boot_dir, False)
            self.lbl.set_text(f"Standard-Eintrag gesetzt (Exit {rc}).")

        def _on_set_timeout(self, *_: object) -> None:
            rc = cmd_set_timeout(int(self.spin_to.get_value()), boot_dir, False)
            self.lbl.set_text(f"Boot-Timeout gespeichert (Exit {rc}).")

        def _on_oneshot(self, *_: object) -> None:
            rc = cmd_oneshot(self._selected_entry(), "", False, False)
            self.lbl.set_text(f"Einmal-Boot vorgemerkt (Exit {rc}).")

        def _on_add_param(self, *_: object) -> None:
            val = self.ent_param.get_text().strip()
            if not val:
                return
            rc = cmd_kernel_params(self._selected_entry(), [val], [], boot_dir, False)
            self.lbl.set_text(f"Parameter '{val}' hinzugefügt (Exit {rc}).")

        def _on_rem_param(self, *_: object) -> None:
            val = self.ent_param.get_text().strip()
            if not val:
                return
            rc = cmd_kernel_params(self._selected_entry(), [], [val], boot_dir, False)
            self.lbl.set_text(f"Parameter '{val}' entfernt (Exit {rc}).")

    return int(KosmioBootMgrApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-bootmgr", description="Kosmio OS Boot- & UEFI-Manager")
    parser.add_argument("--boot-dir", default=str(DEFAULT_BOOT_DIR), help="Boot-Verzeichnis (Standard: /boot)")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Boot-Manager öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Boot-Einträge, UEFI-NVRAM & A/B-Slot anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_def = sub.add_parser("set-default", help="Standard-Betriebssystem setzen")
    p_def.add_argument("--entry", required=True, help="Eintrags-ID (z. B. kosmio-slot-a.conf)")

    p_to = sub.add_parser("set-timeout", help="Boot-Menü Timeout in Sekunden setzen")
    p_to.add_argument("--seconds", type=int, required=True, help="Timeout (0-60 Sekunden)")

    p_one = sub.add_parser("oneshot", help="Einmaligen Boot-Eintrag für nächsten Neustart vormerken")
    p_one.add_argument("--entry", default="", help="systemd-boot Eintrag")
    p_one.add_argument("--uefi-num", default="", help="4-stellige UEFI-Boot-Nummer (z. B. 0002)")
    p_one.add_argument("--reboot", action="store_true", help="Direkt neu starten")

    sub.add_parser("reboot-firmware", help="Direkt ins UEFI-BIOS/Firmware-Setup neu starten")

    p_kp = sub.add_parser("kernel-params", help="Kernel-Parameter eines Boot-Eintrags bearbeiten")
    p_kp.add_argument("--entry", required=True, help="Boot-Eintragsdatei")
    p_kp.add_argument("--add", action="append", default=[], help="Parameter hinzufügen")
    p_kp.add_argument("--remove", action="append", default=[], help="Parameter entfernen")

    args = parser.parse_args(argv)
    boot_dir = Path(args.boot_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(boot_dir)
        except Exception as exc:
            print(f"[BootMgr] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(boot_dir, False)

    if args.command in (None, "status"):
        return cmd_status(boot_dir, getattr(args, "json", False))
    if args.command == "set-default":
        return cmd_set_default(args.entry, boot_dir, args.dry_run)
    if args.command == "set-timeout":
        return cmd_set_timeout(args.seconds, boot_dir, args.dry_run)
    if args.command == "oneshot":
        return cmd_oneshot(args.entry, args.uefi_num, args.reboot, args.dry_run)
    if args.command == "reboot-firmware":
        return cmd_reboot_firmware(args.dry_run)
    if args.command == "kernel-params":
        return cmd_kernel_params(args.entry, args.add, args.remove, boot_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Rescue-Boot-Modus & Diagnose-Umgebung (kosmio-rescue-mode)
Copyright © 2026 Thomas Müller (itm)

Dediziertes grafisches & TTY-Notfall-Cockpit für den 2. Boot-Eintrag (kosmio.rescue=1):
  - 1-Klick Btrfs A/B-Slot-Rollback (Slot A <-> Slot B via kosmio-upgrade / bootctl)
  - 1-Klick Snapper Snapshot-Übersicht & Wiederherstellung
  - LUKS2-Recovery-Key-Assistent & /root/kosmio-luks-recovery.txt Prüfung
  - UEFI-/Bootloader- & Secure-Boot-Reparatur (kosmio-rescue repair-boot)
  - Hardware-, SMART-, systemd-Failed- & Memtest86+/EDK2-Shell Diagnose
  - Sicherer Btrfs-@root-a Chroot-Reparatur-Planer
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


def is_rescue_boot_cmdline(cmdline: str | None = None) -> bool:
    if cmdline is None:
        p = Path("/proc/cmdline")
        cmdline = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    return "kosmio.rescue=1" in cmdline or "systemd.unit=rescue.target" in cmdline


def build_chroot_plan(btrfs_device: str, efi_device: str, subvol: str = "@root-a") -> list[str]:
    return [
        f"mount -o subvol={subvol},compress=zstd:3 {btrfs_device} /mnt",
        f"mount {efi_device} /mnt/boot",
        "arch-chroot /mnt /bin/bash",
    ]


def collect_diagnostics(root_dir: Path = Path("/")) -> dict[str, Any]:
    cmdline_p = Path("/proc/cmdline")
    cmdline = cmdline_p.read_text(encoding="utf-8", errors="replace").strip() if cmdline_p.exists() else ""
    failed_units: list[str] = []
    if shutil.which("systemctl"):
        p = subprocess.run(["systemctl", "--failed", "--no-legend", "--plain"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            failed_units = [ln.split()[0] for ln in p.stdout.splitlines() if ln.strip()]

    boot_entries_dir = root_dir / "boot" / "loader" / "entries"
    rescue_entry_present = (boot_entries_dir / "kosmio-rescue.conf").exists()
    luks_recovery_file = root_dir / "root" / "kosmio-luks-recovery.txt"

    return {
        "tool": "Kosmio Rescue-Boot-Modus & Diagnose-Umgebung",
        "rescue_boot_active": is_rescue_boot_cmdline(cmdline),
        "uefi_firmware": Path("/sys/firmware/efi").exists(),
        "rescue_boot_entry_installed": rescue_entry_present,
        "luks_recovery_key_present": luks_recovery_file.exists(),
        "memtest86_efi_available": (root_dir / "boot" / "memtest86+" / "memtest.efi").exists() or (root_dir / "usr" / "share" / "memtest86+" / "memtest.efi").exists(),
        "edk2_shell_available": (root_dir / "usr" / "share" / "edk2-shell" / "x64" / "Shell.efi").exists(),
        "failed_systemd_units": failed_units,
        "tools_available": {
            name: bool(shutil.which(name))
            for name in ("kosmio-upgrade", "kosmio-snapshots", "kosmio-rescue", "kosmio-bootmgr", "cryptsetup", "smartctl", "btrfs", "sbctl")
        },
    }


def cmd_diagnose(root_dir: Path, as_json: bool) -> int:
    diag = collect_diagnostics(root_dir)
    if as_json:
        print(json.dumps(diag, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Rescue-Boot-Modus & Diagnose-Umgebung ===")
    print(f"Rescue-Kernel-Modus : {'AKTIV (kosmio.rescue=1)' if diag['rescue_boot_active'] else 'Normaler Desktop-Boot'}")
    print(f"Rescue-Boot-Eintrag : {'Installiert' if diag['rescue_boot_entry_installed'] else 'Optional (ISO/Neuinstallation)'}")
    print(f"Memtest86+ / EDK2   : Memtest={'OK' if diag['memtest86_efi_available'] else 'im ISO'} | UEFI-Shell={'OK' if diag['edk2_shell_available'] else 'im ISO'}")
    print(f"LUKS2 Recovery-Key  : {'Gefunden (/root/kosmio-luks-recovery.txt)' if diag['luks_recovery_key_present'] else 'Kein LUKS2-Recovery-Key abgelegt'}")
    print(f"Fehlgeschlagene Units: {len(diag['failed_systemd_units'])} ({', '.join(diag['failed_systemd_units']) or 'Keine'})")
    return 0


def cmd_slot_rollback(dry_run: bool) -> int:
    cmd = elevate_cmd([shutil.which("kosmio-upgrade") or "kosmio-upgrade", "rollback"])
    print(f"[Rescue/Slot] Btrfs A/B-Slot-Rollback: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def cmd_repair_boot(dry_run: bool) -> int:
    cmd = elevate_cmd([shutil.which("kosmio-rescue") or "kosmio-rescue", "repair-boot"])
    print(f"[Rescue/Boot] UEFI-/Bootloader- & Secure-Boot-Reparatur: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def cmd_luks_assist(device: str, dry_run: bool) -> int:
    cmd = elevate_cmd(["cryptsetup", "open", device, "kosmio-crypt"])
    print("[Rescue/LUKS2] LUKS2-Recovery-Key Entsperr-Assistent:")
    print(f"  1) Recovery-Key bereithalten (z. B. aus /root/kosmio-luks-recovery.txt oder Ausdruck)")
    print(f"  2) Befehl: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def cmd_install_rescue_entry(boot_dir: Path, root_opts: str, dry_run: bool) -> int:
    target = boot_dir / "loader" / "entries" / "kosmio-rescue.conf"
    content = (
        "title   Kosmio OS — Notfall- & Diagnose-Modus (Rescue)\n"
        "linux   /vmlinuz-linux\n"
        "initrd  /initramfs-linux-fallback.img\n"
        f"options {root_opts} rootflags=subvol=@root-a rw kosmio.rescue=1 loglevel=5 systemd.show_status=true\n"
    )
    print(f"[Rescue/BootEntry] Schreibe Rescue-Boot-Eintrag -> {target}")
    if dry_run:
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    return 0


def run_gtk4_gui(root_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioRescueModeApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.RescueMode")

        def do_activate(self) -> None:
            diag = collect_diagnostics(root_dir)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Notfall- & Diagnose-Cockpit (Rescue Mode)")
            win.set_default_size(900, 660)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Rescue-Cockpit", subtitle="Btrfs A/B-Rollback • Snapshots • LUKS2-Recovery • Bootloader-Reparatur • Diagnose"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_st = Adw.PreferencesGroup(title="System-Diagnose auf einen Blick")
            grp_st.add(Adw.ActionRow(title="Boot-Modus", subtitle="Rescue-Boot-Modus aktiv (kosmio.rescue=1)" if diag["rescue_boot_active"] else "Normaler Desktop-Modus (Notfall-Tools einsatzbereit)"))
            grp_st.add(Adw.ActionRow(title="Fehlgeschlagene Systemd-Dienste", subtitle=", ".join(diag["failed_systemd_units"]) or "Keine fehlgeschlagenen Dienste"))
            grp_st.add(Adw.ActionRow(title="UEFI-Diagnose-Werkzeuge", subtitle="Memtest86+ (UEFI & BIOS) sowie EDK2 UEFI-Shell im ISO-Bootmenü enthalten"))
            box.append(grp_st)

            grp_act = Adw.PreferencesGroup(title="1-Klick-Notfall- & Wiederherstellungs-Aktionen")
            actions = [
                ("Btrfs A/B-Slot-Rollback ausführen", "Wechselt sofort auf den letzten funktionierenden System-Slot (A ↔ B)", lambda *_: (cmd_slot_rollback(False), self.lbl.set_text("A/B-Slot-Rollback ausgelöst."))),
                ("Snapshot-Zeitmaschine öffnen (Snapper)", "Einzelne Dateien oder komplettes System auf einen früheren Zeitpunkt zurückrollen", lambda *_: subprocess.Popen([shutil.which("kosmio-snapshots") or "kosmio-snapshots", "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) if shutil.which("kosmio-snapshots") else None),
                ("UEFI-Bootloader & Secure Boot reparieren", "Stellt systemd-boot, initramfs & Secure-Boot-Signatur sauber wieder her", lambda *_: (cmd_repair_boot(False), self.lbl.set_text("Boot-Reparatur gestartet."))),
                ("Boot- & UEFI-Manager öffnen", "Einmal-Neustart in UEFI-BIOS, Windows oder anderen Slot konfigurieren", lambda *_: subprocess.Popen([shutil.which("kosmio-bootmgr") or "kosmio-bootmgr", "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) if shutil.which("kosmio-bootmgr") else None),
            ]
            for title, sub, cb in actions:
                r = Adw.ActionRow(title=title, subtitle=sub)
                b = Gtk.Button(label="Starten", valign=Gtk.Align.CENTER)
                b.add_css_class("suggested-action")
                b.connect("clicked", cb)
                r.add_suffix(b)
                grp_act.add(r)
            box.append(grp_act)

            grp_ch = Adw.PreferencesGroup(title="Chroot- & LUKS2-Reparatur-Helfer")
            self.ent_btrfs = Adw.EntryRow(title="Btrfs-Gerät (z. B. /dev/mapper/kosmio-crypt oder /dev/nvme0n1p2)")
            self.ent_btrfs.set_text("/dev/mapper/kosmio-crypt")
            self.ent_efi = Adw.EntryRow(title="EFI-Partition (z. B. /dev/nvme0n1p1)")
            self.ent_efi.set_text("/dev/nvme0n1p1")
            grp_ch.add(self.ent_btrfs)
            grp_ch.add(self.ent_efi)
            box.append(grp_ch)

            b_plan = Gtk.Button(label="Chroot-Reparatur-Befehle anzeigen")
            b_plan.connect("clicked", lambda *_: self.lbl.set_text(" | ".join(build_chroot_plan(self.ent_btrfs.get_text().strip(), self.ent_efi.get_text().strip()))))
            box.append(b_plan)

            self.lbl = Gtk.Label(label="Bereit. Alle Notfall-Aktionen arbeiten mit dem einen Arch-Mainline-Kernel.", xalign=0.0, wrap=True)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioRescueModeApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-rescue-mode", description="Kosmio OS Rescue-Boot-Modus & Diagnose-Umgebung")
    parser.add_argument("--root-dir", default="/", help="System-Root (Standard: /)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_dg = sub.add_parser("diagnose", help="System-, Boot-, Failed-Unit- & Diagnose-Status anzeigen")
    p_dg.add_argument("--json", action="store_true")

    sub.add_parser("slot-rollback", help="Auf vorherigen Btrfs A/B-Slot zurückrollen")
    sub.add_parser("repair-boot", help="UEFI-Bootloader, Initramfs & Secure Boot reparieren")

    p_lk = sub.add_parser("luks-assist", help="LUKS2-Partition mit Recovery-Key entsperren")
    p_lk.add_argument("--device", required=True)

    p_ch = sub.add_parser("chroot-plan", help="Sichere Btrfs-@root-a Chroot-Mount-Befehle ausgeben")
    p_ch.add_argument("--btrfs-device", default="/dev/mapper/kosmio-crypt")
    p_ch.add_argument("--efi-device", default="/dev/nvme0n1p1")
    p_ch.add_argument("--subvol", default="@root-a")

    p_in = sub.add_parser("install-entry", help="systemd-boot Rescue-Eintrag kosmio-rescue.conf schreiben")
    p_in.add_argument("--boot-dir", default="/boot")
    p_in.add_argument("--root-opts", default="root=UUID=0000-0000")

    args = parser.parse_args(argv)
    root_dir = Path(args.root_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(root_dir)
        except Exception as exc:
            print(f"[RescueMode] GTK4 nicht verfügbar ({exc}), wechsle auf Diagnose:", file=sys.stderr)
            return cmd_diagnose(root_dir, False)

    if args.command in (None, "diagnose"):
        return cmd_diagnose(root_dir, getattr(args, "json", False))
    if args.command == "slot-rollback":
        return cmd_slot_rollback(args.dry_run)
    if args.command == "repair-boot":
        return cmd_repair_boot(args.dry_run)
    if args.command == "luks-assist":
        return cmd_luks_assist(args.device, args.dry_run)
    if args.command == "chroot-plan":
        for step in build_chroot_plan(args.btrfs_device, args.efi_device, args.subvol):
            print(step)
        return 0
    if args.command == "install-entry":
        return cmd_install_rescue_entry(Path(args.boot_dir), args.root_opts, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Grafischer Geräte-Manager & Treiber-Zentrale (kosmio-drivers)

Das Linux-Gegenstück zum Windows Geräte-Manager (0 Zusatzpakete im ISO):
  - Listet alle PCI-Geräte inkl. aktivem Kernel-Treiber (`lspci -k`)
  - Listet USB-Topologie (`lsusb -t`), DKMS-Module (`dkms status`) & Thunderbolt (`boltctl`)
  - Erkennt fehlende Firmware-Meldungen aus dem Kernel-Log (`dmesg`)
  - 1-Klick-Export eines vollständigen Hardware-Steckbriefs (Markdown / JSON) + GTK4 GUI
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def parse_lspci_k(text: str) -> list[dict[str, str]]:
    devices: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for raw in text.splitlines():
        if not raw.strip():
            continue
        if not raw.startswith((" ", "\t")):
            if cur:
                devices.append(cur)
            parts = raw.split(" ", 1)
            slot = parts[0]
            rest = parts[1] if len(parts) > 1 else ""
            if ":" in rest:
                dev_class, dev_name = rest.split(":", 1)
            else:
                dev_class, dev_name = "PCI", rest
            cur = {
                "slot": slot.strip(),
                "class": dev_class.strip(),
                "device": dev_name.strip(),
                "driver": "-",
                "modules": "-",
            }
        elif cur is not None:
            line = raw.strip()
            if line.startswith("Kernel driver in use:"):
                cur["driver"] = line.split(":", 1)[1].strip()
            elif line.startswith("Kernel modules:"):
                cur["modules"] = line.split(":", 1)[1].strip()
    if cur:
        devices.append(cur)
    return devices


def _run_out(cmd: list[str]) -> str:
    if not shutil.which(cmd[0]):
        return ""
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", check=False)
    return res.stdout if res.returncode == 0 else ""


def collect_hardware_inventory() -> dict[str, Any]:
    pci_raw = _run_out(["lspci", "-k"])
    pci_devs = parse_lspci_k(pci_raw)
    usb_tree = _run_out(["lsusb", "-t"]).strip()
    dkms_out = _run_out(["dkms", "status"]).strip()
    bolt_out = _run_out(["boltctl", "list"]).strip()
    dmesg_out = _run_out(["dmesg", "--level=err,warn"])
    missing_fw = sorted(
        set(re.findall(r"firmware[: ]+failed to load ([^\s]+)", dmesg_out, flags=re.IGNORECASE))
    )

    return {
        "tool": "Kosmio Grafischer Geräte-Manager & Treiber-Zentrale",
        "system": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "pci_count": len(pci_devs),
        "pci_devices": pci_devs,
        "usb_tree": usb_tree,
        "thunderbolt": bolt_out,
        "dkms_modules": [ln.strip() for ln in dkms_out.splitlines() if ln.strip()],
        "missing_firmware": missing_fw,
    }


def cmd_dkms_rebuild(dry_run: bool) -> int:
    cmd = ["dkms", "autoinstall"]
    print(f"[Drivers/DKMS] Baue alle DKMS-Kernelmodule neu: $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("dkms"):
        print("[FEHLER] dkms ist nicht installiert.", file=sys.stderr)
        return 1
    run_cmd = cmd if (os.name == "posix" and os.geteuid() == 0) else (["pkexec", *cmd] if shutil.which("pkexec") else cmd)
    return subprocess.run(run_cmd, check=False).returncode


def cmd_blacklist_module(module: str, remove: bool, root_dir: Path, dry_run: bool) -> int:
    mod = re.sub(r"[^A-Za-z0-9_-]", "", module.strip())
    if not mod:
        print("[FEHLER] Ungültiger Kernel-Modulname.", file=sys.stderr)
        return 1
    conf = root_dir / "etc" / "modprobe.d" / "kosmio-blacklist.conf"
    entry = f"blacklist {mod}"
    print(f"[Drivers/Blacklist] {'Entferne' if remove else 'Sperre'} Kernel-Modul '{mod}' -> {conf}")
    if dry_run:
        return 0
    conf.parent.mkdir(parents=True, exist_ok=True)
    lines = conf.read_text(encoding="utf-8", errors="ignore").splitlines() if conf.exists() else ["# Kosmio OS Kernel-Modul-Blacklist"]
    lines = [ln for ln in lines if ln.strip() != entry]
    if not remove:
        lines.append(entry)
    conf.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    return 0


def render_markdown_report(inv: dict[str, Any]) -> str:
    lines = [
        "# Kosmio OS — Hardware- & Treiber-Steckbrief",
        "",
        f"- **System:** `{inv['system']}`",
        f"- **Erkannte PCI-Geräte:** `{inv['pci_count']}`",
        f"- **DKMS-Module:** `{len(inv['dkms_modules'])}`",
        f"- **Fehlende Firmware-Dateien:** `{len(inv['missing_firmware'])}`",
        "",
        "## PCI-Geräte & aktive Kernel-Treiber",
        "",
        "| Slot | Klasse | Gerät | Aktiver Treiber |",
        "| --- | --- | --- | --- |",
    ]
    for d in inv["pci_devices"]:
        lines.append(f"| `{d['slot']}` | {d['class']} | {d['device']} | `{d['driver']}` |")
    if inv["dkms_modules"]:
        lines.extend(["", "## DKMS-Module", ""])
        for m in inv["dkms_modules"]:
            lines.append(f"- `{m}`")
    if inv.get("thunderbolt"):
        lines.extend(["", "## Thunderbolt / USB4 (boltctl)", "", "```text", str(inv["thunderbolt"]), "```"])
    if inv["missing_firmware"]:
        lines.extend(["", "## Fehlende Firmware-Hinweise", ""])
        for fw in inv["missing_firmware"]:
            lines.append(f"- `{fw}`")
    return "\n".join(lines) + "\n"


def cmd_export(out_path: Path, as_json: bool) -> int:
    inv = collect_hardware_inventory()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if as_json or out_path.suffix.lower() == ".json":
        out_path.write_text(json.dumps(inv, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    else:
        out_path.write_text(render_markdown_report(inv), encoding="utf-8", newline="\n")
    print(f"[Drivers] Hardware-Steckbrief exportiert: {out_path}")
    return 0


def cmd_status(as_json: bool) -> int:
    inv = collect_hardware_inventory()
    if as_json:
        print(json.dumps(inv, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Geräte-Manager & Treiber-Zentrale ===")
    print(f"System            : {inv['system']}")
    print(f"PCI-Geräte        : {inv['pci_count']}")
    print(f"DKMS-Module       : {len(inv['dkms_modules'])}")
    print(f"Fehlende Firmware : {len(inv['missing_firmware'])}")
    for d in inv["pci_devices"][:12]:
        print(f"  [{d['slot']}] {d['class']}: {d['device'][:48]} -> Treiber: {d['driver']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioDriversApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Drivers")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Geräte-Manager & Treiber-Zentrale")
            win.set_default_size(900, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Geräte-Manager",
                    subtitle="PCI-/USB-Hardware • Aktive Kernel-Treiber • DKMS • Firmware-Check",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_ref = Gtk.Button(label="Hardware neu einlesen")
            b_ref.add_css_class("suggested-action")
            b_ref.connect("clicked", lambda _b: self._refresh())
            b_exp = Gtk.Button(label="Steckbrief exportieren (Markdown)")
            b_exp.connect("clicked", lambda _b: self._export())
            b_dkms = Gtk.Button(label="DKMS-Module neu bauen")
            b_dkms.connect("clicked", lambda _b: (cmd_dkms_rebuild(False), self._refresh()))
            row.append(b_ref)
            row.append(b_exp)
            row.append(b_dkms)
            box.append(row)

            grp_bl = Adw.PreferencesGroup(title="Kernel-Modul sperren / entsperren (Blacklist)")
            self.en_mod = Adw.EntryRow(title="Kernel-Modulname (z. B. nouveau oder pcspkr)")
            b_bl = Gtk.Button(label="Auf Blacklist setzen", valign=Gtk.Align.CENTER)
            b_bl.connect("clicked", self._on_blacklist)
            self.en_mod.add_suffix(b_bl)
            grp_bl.add(self.en_mod)
            box.append(grp_bl)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            self._refresh()
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _refresh(self) -> None:
            inv = collect_hardware_inventory()
            self.buf.set_text(render_markdown_report(inv))

        def _export(self) -> None:
            out = Path.home() / "Dokumente" / "kosmio-hardware-steckbrief.md"
            cmd_export(out, False)
            self.buf.insert(self.buf.get_end_iter(), f"\n[OK] Exportiert nach {out}\n")

        def _on_blacklist(self, _b: Any) -> None:
            mod = self.en_mod.get_text().strip()
            if not mod:
                return
            if os.geteuid() == 0:
                cmd_blacklist_module(mod, False, Path("/"), False)
            elif shutil.which("pkexec"):
                subprocess.run(["pkexec", sys.executable, str(Path(__file__).resolve()), "blacklist", "--module", mod], check=False)
            self.buf.insert(self.buf.get_end_iter(), f"\n[OK] Blacklist-Eintrag für '{mod}' geschrieben.\n")

    return int(KosmioDriversApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-drivers",
        description="Kosmio OS Grafischer Geräte-Manager & Treiber-Zentrale",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Geräte-Manager öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Hardware-Baum, Treiber, Thunderbolt & DKMS-Status anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ex = sub.add_parser("export", help="Hardware-Steckbrief als Markdown oder JSON exportieren")
    p_ex.add_argument("--output", type=Path, default=Path.home() / "Dokumente" / "kosmio-hardware-steckbrief.md")
    p_ex.add_argument("--json", action="store_true")

    sub.add_parser("dkms-rebuild", help="Alle DKMS-Treiber-Module für den aktuellen Kernel neu bauen")

    p_bl = sub.add_parser("blacklist", help="Kernel-Modul in /etc/modprobe.d/kosmio-blacklist.conf sperren/entsperren")
    p_bl.add_argument("--module", required=True)
    p_bl.add_argument("--remove", action="store_true")
    p_bl.add_argument("--root-dir", type=Path, default=Path("/"))

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Drivers] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "export":
        return cmd_export(args.output.expanduser(), args.json)
    if args.command == "dkms-rebuild":
        return cmd_dkms_rebuild(args.dry_run)
    if args.command == "blacklist":
        return cmd_blacklist_module(args.module, args.remove, args.root_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

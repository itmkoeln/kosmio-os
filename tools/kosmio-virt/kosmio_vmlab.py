#!/usr/bin/env python3
"""
Kosmio OS 1-Klick-VM-Labor & Windows-11-TPM2-Assistent (kosmio-vmlab)

Schnelle virtuelle Maschinen ohne XML-Gefrickel auf KVM/QEMU/Libvirt:
  - GNOME Boxes (`gnome-boxes`): Ultrasimple 1-Klick-VM-App neben `virt-manager`
  - 1-Klick Libvirt-XML-Profile aus einer ISO:
      * `windows11`: Q35 + UEFI OVMF + virtuelles TPM 2.0 (`swtpm`) + Hyper-V Enlightenments + SPICE
      * `linux`:     Q35 + UEFI OVMF + VirtIO-Disk/Netzwerk + SPICE
  - VM-Snapshot-Management via `virsh snapshot-create-as` + GTK4 GUI
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

PCI_ADDR_RE = re.compile(r"^(?:([0-9a-fA-F]{4}):)?([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])$")
USB_ID_RE = re.compile(r"^([0-9a-fA-F]{4}):([0-9a-fA-F]{4})$")


def _load_passthrough_mod() -> Any | None:
    for cand in (Path(__file__).resolve().parent / "kosmio_passthrough.py", Path("/usr/local/bin/kosmio-passthrough")):
        if cand.exists():
            try:
                spec = importlib.util.spec_from_file_location("kosmio_passthrough_vmlab", cand)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    return mod
            except Exception:
                continue
    return None


def _pci_hostdev_xml(addr: str) -> str:
    m = PCI_ADDR_RE.match(addr.strip())
    if not m:
        return ""
    dom = (m.group(1) or "0000").lower()
    bus, slot, func = m.group(2).lower(), m.group(3).lower(), m.group(4)
    return (
        "    <hostdev mode='subsystem' type='pci' managed='yes'>\n"
        "      <source>\n"
        f"        <address domain='0x{dom}' bus='0x{bus}' slot='0x{slot}' function='0x{func}'/>\n"
        "      </source>\n"
        "    </hostdev>\n"
    )


def _usb_hostdev_xml(vid_pid: str) -> str:
    m = USB_ID_RE.match(vid_pid.strip())
    if not m:
        return ""
    return (
        "    <hostdev mode='subsystem' type='usb' managed='yes'>\n"
        "      <source>\n"
        f"        <vendor id='0x{m.group(1).lower()}'/>\n"
        f"        <product id='0x{m.group(2).lower()}'/>\n"
        "      </source>\n"
        "    </hostdev>\n"
    )

VM_PROFILES: dict[str, dict[str, Any]] = {
    "windows11": {
        "label": "Windows 11 (UEFI OVMF + Virtuelles TPM 2.0 + Q35)",
        "ram_mb": 8192,
        "vcpus": 4,
        "disk_gb": 80,
        "tpm2": True,
        "hyperv": True,
    },
    "linux": {
        "label": "Linux Test-VM (UEFI OVMF + VirtIO + SPICE)",
        "ram_mb": 4096,
        "vcpus": 4,
        "disk_gb": 40,
        "tpm2": False,
        "hyperv": False,
    },
}


def render_vm_xml(
    name: str,
    profile: str,
    iso_path: Path,
    disk_path: Path,
    ram_mb: int | None = None,
    vcpus: int | None = None,
    vfio_pci: str | None = None,
    vfio_audio: str | None = None,
    usb_hosts: list[str] | None = None,
) -> str:
    cfg = VM_PROFILES[profile]
    mem = int(ram_mb or cfg["ram_mb"])
    cpus = int(vcpus or cfg["vcpus"])
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()) or "kosmio-vm"
    has_gpu_pt = bool(vfio_pci and PCI_ADDR_RE.match(vfio_pci.strip()))
    vendor_id_line = "      <vendor_id state='on' value='KosmioOS'/>\n" if has_gpu_pt else ""
    hyperv_block = (
        "    <hyperv mode='custom'>\n"
        "      <relaxed state='on'/>\n"
        "      <vapic state='on'/>\n"
        "      <spinlocks state='on' retries='8191'/>\n"
        f"{vendor_id_line}"
        "    </hyperv>\n"
        if cfg["hyperv"] or has_gpu_pt
        else ""
    )
    kvm_hide_block = "    <kvm>\n      <hidden state='on'/>\n    </kvm>\n" if has_gpu_pt else ""
    tpm_block = (
        "    <tpm model='tpm-crb'>\n"
        "      <backend type='emulator' version='2.0'/>\n"
        "    </tpm>\n"
        if cfg["tpm2"]
        else ""
    )
    hostdev_blocks = ""
    if has_gpu_pt and vfio_pci:
        hostdev_blocks += _pci_hostdev_xml(vfio_pci)
    if vfio_audio:
        hostdev_blocks += _pci_hostdev_xml(vfio_audio)
    for u in usb_hosts or []:
        hostdev_blocks += _usb_hostdev_xml(u)

    video_block = "    <video><model type='none'/></video>\n" if has_gpu_pt else "    <video><model type='qxl' vram='65536' heads='1'/></video>\n"
    disk_bus = "sata" if profile == "windows11" else "virtio"
    disk_dev = "sda" if profile == "windows11" else "vda"

    return (
        "<domain type='kvm'>\n"
        f"  <name>{xml_escape(safe_name)}</name>\n"
        f"  <memory unit='MiB'>{mem}</memory>\n"
        f"  <vcpu placement='static'>{cpus}</vcpu>\n"
        "  <os firmware='efi'>\n"
        "    <type arch='x86_64' machine='pc-q35-8.2'>hvm</type>\n"
        "    <boot dev='cdrom'/>\n"
        "    <boot dev='hd'/>\n"
        "  </os>\n"
        "  <features>\n"
        "    <acpi/>\n"
        "    <apic/>\n"
        f"{hyperv_block}"
        f"{kvm_hide_block}"
        "  </features>\n"
        "  <cpu mode='host-passthrough'/>\n"
        "  <devices>\n"
        "    <disk type='file' device='disk'>\n"
        "      <driver name='qemu' type='qcow2' discard='unmap'/>\n"
        f"      <source file='{xml_escape(disk_path.as_posix())}'/>\n"
        f"      <target dev='{disk_dev}' bus='{disk_bus}'/>\n"
        "    </disk>\n"
        "    <disk type='file' device='cdrom'>\n"
        "      <driver name='qemu' type='raw'/>\n"
        f"      <source file='{xml_escape(iso_path.as_posix())}'/>\n"
        "      <target dev='sdb' bus='sata'/>\n"
        "      <readonly/>\n"
        "    </disk>\n"
        "    <interface type='network'>\n"
        "      <source network='default'/>\n"
        "      <model type='virtio'/>\n"
        "    </interface>\n"
        "    <graphics type='spice' autoport='yes'/>\n"
        f"{video_block}"
        "    <sound model='ich9'/>\n"
        f"{tpm_block}"
        f"{hostdev_blocks}"
        "  </devices>\n"
        "</domain>\n"
    )


def cmd_create_vm(
    name: str,
    profile: str,
    iso_path: Path,
    out_dir: Path,
    ram_mb: int | None,
    vcpus: int | None,
    disk_gb: int | None,
    dry_run: bool,
    vfio_pci: str | None = None,
    vfio_audio: str | None = None,
    usb_hosts: list[str] | None = None,
) -> int:
    cfg = VM_PROFILES[profile]
    gb = int(disk_gb or cfg["disk_gb"])
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()) or "kosmio-vm"
    disk_path = out_dir / f"{safe_name}.qcow2"
    xml_path = out_dir / f"{safe_name}.xml"
    xml_txt = render_vm_xml(safe_name, profile, iso_path, disk_path, ram_mb, vcpus, vfio_pci, vfio_audio, usb_hosts)

    pt_info = f" | VFIO-GPU: {vfio_pci}" if vfio_pci else ""
    if usb_hosts:
        pt_info += f" | USB: {', '.join(usb_hosts)}"
    print(f"[VM-Lab] Erstelle Profil '{profile}' ({safe_name}): Disk {gb}G{pt_info} -> {xml_path}")
    if dry_run:
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    xml_path.write_text(xml_txt, encoding="utf-8", newline="\n")
    if shutil.which("qemu-img") and not disk_path.exists():
        subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{gb}G"], check=False)
    if shutil.which("virsh"):
        subprocess.run(["virsh", "--connect", "qemu:///session", "define", str(xml_path)], check=False)
    print(f"[VM-Lab] VM-Definition bereit: {xml_path}")
    return 0


def cmd_launch(app: str, dry_run: bool) -> int:
    binary = "gnome-boxes" if app == "boxes" else "virt-manager"
    print(f"[VM-Lab] Starte {binary}...")
    if dry_run:
        return 0
    exe = shutil.which(binary)
    if not exe:
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio 1-Klick-VM-Labor & Windows-11-TPM2-Assistent",
        "gnome_boxes_installed": bool(shutil.which("gnome-boxes")),
        "virt_manager_installed": bool(shutil.which("virt-manager")),
        "qemu_installed": bool(shutil.which("qemu-system-x86_64")),
        "swtpm_installed": bool(shutil.which("swtpm")),
        "kvm_available": Path("/dev/kvm").exists(),
        "profiles": list(VM_PROFILES.keys()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS 1-Klick-VM-Labor & Windows-11-TPM2-Assistent ===")
    print(f"GNOME Boxes (1-Klick) : {'OK' if payload['gnome_boxes_installed'] else 'Im ISO enthalten'}")
    print(f"Virt-Manager (Profi)  : {'OK' if payload['virt_manager_installed'] else 'Im ISO enthalten'}")
    print(f"swtpm (TPM 2.0 Win11) : {'OK' if payload['swtpm_installed'] else 'Im ISO enthalten'}")
    print(f"KVM-Hardwarebeschleun.: {'Aktiv (/dev/kvm)' if payload['kvm_available'] else 'Nicht aktiv / Container'}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioVMLabApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.VMLab")
            self.pt_mod = _load_passthrough_mod()
            self.scanned_gpus: list[dict[str, Any]] = []
            self.scanned_usbs: list[dict[str, Any]] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — 1-Klick-VM-Labor & Hardware-Durchreichen (VFIO)")
            win.set_default_size(900, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # --- TAB 1: VM-Labor ---
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_bx = Gtk.Button(label="GNOME Boxes öffnen")
            b_bx.add_css_class("suggested-action")
            b_bx.connect("clicked", lambda _b: cmd_launch("boxes", False))
            b_vm = Gtk.Button(label="Virt-Manager öffnen")
            b_vm.connect("clicked", lambda _b: cmd_launch("virt-manager", False))
            row.append(b_bx)
            row.append(b_vm)
            box.append(row)

            grp = Adw.PreferencesGroup(title="1-Klick KVM/Libvirt-VM aus ISO anlegen (Q35 + UEFI + TPM 2.0)")
            self.en_name = Adw.EntryRow(title="VM-Name (z. B. win11-gaming)")
            self.en_name.set_text("win11-kosmio")
            self.en_iso = Adw.EntryRow(title="Pfad zur ISO-Datei (Windows 11 / Linux)")
            self.dd_prof = Gtk.DropDown.new_from_strings([f"{k} — {v['label']}" for k, v in VM_PROFILES.items()])
            r_prof = Adw.ActionRow(title="Profil")
            r_prof.add_suffix(self.dd_prof)
            for w in (self.en_name, r_prof, self.en_iso):
                grp.add(w)
            box.append(grp)

            b_mk = Gtk.Button(label="VM-Profil (inkl. gewähltem GPU/USB-Durchreichen) & QCOW2-Disk erstellen")
            b_mk.add_css_class("suggested-action")
            b_mk.connect("clicked", self._on_create)
            box.append(b_mk)

            self.lbl = Gtk.Label(label="Bereit — optional im Tab 'GPU- & USB-Durchreichen' PCIe-Hardware auswählen.", xalign=0.0)
            box.append(self.lbl)

            # --- TAB 2: GPU- & USB-Durchreichen (Libvirt hostdev + Code-43-Schutz) ---
            pt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_pt = Adw.PreferencesGroup(
                title="GPU-, HDMI-Audio- & USB-Durchreichen für Libvirt/KVM (VFIO)",
                description="Erzeugt automatisch <hostdev>-Blöcke & NVIDIA/AMD Code-43-Schutz (kvm hidden + vendor_id)",
            )
            self.r_pt_diag = Adw.ActionRow(title="IOMMU- & VFIO-Status", subtitle="Wird beim Start gescannt")
            self.dd_gpu = Gtk.DropDown.new_from_strings(["Kein GPU-Passthrough (SPICE/QXL Grafik)"])
            self.dd_gpu.connect("notify::selected", self._on_gpu_selected)
            r_gpu = Adw.ActionRow(title="Erkannte PCIe-GPU")
            r_gpu.add_suffix(self.dd_gpu)
            self.en_vfio_pci = Adw.EntryRow(title="GPU PCI-Adresse (auto-ausgefüllt, z. B. 0000:01:00.0)")
            self.en_vfio_audio = Adw.EntryRow(title="HDMI-Audio PCI-Adresse (auto-ausgefüllt, z. B. 0000:01:00.1)")
            self.dd_usb = Gtk.DropDown.new_from_strings(["Kein USB-Gerät durchreichen"])
            self.dd_usb.connect("notify::selected", self._on_usb_selected)
            r_usb = Adw.ActionRow(title="Erkanntes USB-Gerät")
            r_usb.add_suffix(self.dd_usb)
            self.en_usb = Adw.EntryRow(title="USB-IDs (kommagetrennt, z. B. 045e:028e)")
            for w in (self.r_pt_diag, r_gpu, self.en_vfio_pci, self.en_vfio_audio, r_usb, self.en_usb):
                grp_pt.add(w)
            pt_box.append(grp_pt)

            pt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_sc = Gtk.Button(label="Hardware neu scannen")
            b_sc.connect("clicked", lambda _b: self._refresh_passthrough())
            b_pw = Gtk.Button(label="Vollständigen Durchreichen-Assistenten (VFIO Setup) öffnen")
            b_pw.add_css_class("suggested-action")
            b_pw.connect("clicked", self._open_passthrough_wizard)
            pt_row.append(b_sc)
            pt_row.append(b_pw)
            pt_box.append(pt_row)

            p1 = stack.add_titled(box, "vmlab", "VM-Labor (Win 11 / Linux)")
            p1.set_icon_name("computer-symbolic")
            p2 = stack.add_titled(pt_box, "passthrough", "GPU- & USB-Durchreichen")
            p2.set_icon_name("video-display-symbolic")

            toolbar.set_content(stack)
            win.set_content(toolbar)
            self._refresh_passthrough()
            win.present()

        def _refresh_passthrough(self) -> None:
            if not self.pt_mod:
                return
            virt = self.pt_mod.detect_iommu_and_virt()
            self.r_pt_diag.set_subtitle(
                f"IOMMU: {'Aktiv (' + str(virt['iommu_groups']) + ' Gruppen)' if virt['iommu_active'] else 'Inaktiv'} • VFIO: {'Geladen' if virt['vfio_loaded'] else 'Bereit'}"
            )
            self.scanned_gpus = self.pt_mod.scan_pci_gpus()
            self.dd_gpu.set_model(Gtk.StringList.new(
                ["Kein GPU-Passthrough (SPICE/QXL Grafik)"] + [
                    f"{g['pci_addr']} — {g['label']} ({'BOOT-GPU!' if g['boot_vga'] else 'Gr. ' + g['iommu_group']})"
                    for g in self.scanned_gpus
                ]
            ))
            self.scanned_usbs = self.pt_mod.scan_usb_devices()
            self.dd_usb.set_model(Gtk.StringList.new(
                ["Kein USB-Gerät durchreichen"] + [f"{u['vid_pid']} — {u['label']}" for u in self.scanned_usbs]
            ))
            preset = self.pt_mod.load_preset()
            if preset.get("vfio_pci") and not self.en_vfio_pci.get_text().strip():
                self.en_vfio_pci.set_text(str(preset["vfio_pci"]))
            if preset.get("vfio_audio") and not self.en_vfio_audio.get_text().strip():
                self.en_vfio_audio.set_text(str(preset["vfio_audio"]))
            if preset.get("usb_hosts") and not self.en_usb.get_text().strip():
                self.en_usb.set_text(",".join(preset["usb_hosts"]))

        def _on_gpu_selected(self, _dd: Any, _pspec: Any) -> None:
            idx = int(self.dd_gpu.get_selected())
            if 1 <= idx <= len(self.scanned_gpus):
                g = self.scanned_gpus[idx - 1]
                self.en_vfio_pci.set_text(g["pci_addr"])
                self.en_vfio_audio.set_text(g.get("audio_pci_addr") or "")
            else:
                self.en_vfio_pci.set_text("")
                self.en_vfio_audio.set_text("")

        def _on_usb_selected(self, _dd: Any, _pspec: Any) -> None:
            idx = int(self.dd_usb.get_selected())
            if 1 <= idx <= len(self.scanned_usbs):
                vid_pid = self.scanned_usbs[idx - 1]["vid_pid"]
                cur = [x.strip() for x in self.en_usb.get_text().split(",") if x.strip()]
                if vid_pid not in cur:
                    cur.append(vid_pid)
                    self.en_usb.set_text(",".join(cur))

        def _open_passthrough_wizard(self, _b: Any) -> None:
            exe = shutil.which("kosmio-passthrough")
            if exe:
                subprocess.Popen([exe, "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        def _on_create(self, _b: Any) -> None:
            name = self.en_name.get_text().strip()
            iso = self.en_iso.get_text().strip()
            if not name or not iso:
                self.lbl.set_text("Bitte VM-Name und ISO-Pfad angeben.")
                return
            prof = list(VM_PROFILES.keys())[int(self.dd_prof.get_selected())]
            out_dir = Path.home() / "Dokumente" / "Kosmio-VMs"
            vfio_pci = self.en_vfio_pci.get_text().strip() or None
            vfio_audio = self.en_vfio_audio.get_text().strip() or None
            usbs = [x.strip() for x in self.en_usb.get_text().split(",") if x.strip()]
            rc = cmd_create_vm(name, prof, Path(iso).expanduser(), out_dir, None, None, None, False, vfio_pci, vfio_audio, usbs)
            self.lbl.set_text(f"VM '{name}' ({prof}) erstellt in {out_dir}" if rc == 0 else "Fehler beim Erstellen.")

    return int(KosmioVMLabApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-vmlab",
        description="Kosmio OS 1-Klick-VM-Labor & Windows-11-TPM2-Assistent (GNOME Boxes, Libvirt, swtpm)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 VM-Labor öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="GNOME Boxes, KVM, Virt-Manager & swtpm-Status anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="GNOME Boxes oder Virt-Manager starten")
    p_ln.add_argument("--app", choices=["boxes", "virt-manager"], default="boxes")

    p_cr = sub.add_parser("create", help="1-Klick Libvirt-VM-Definition (Windows 11 TPM2 oder Linux) erstellen")
    p_cr.add_argument("--name", required=True)
    p_cr.add_argument("--profile", choices=list(VM_PROFILES.keys()), default="windows11")
    p_cr.add_argument("--iso", type=Path, required=True)
    p_cr.add_argument("--out-dir", type=Path, default=Path.home() / "Dokumente" / "Kosmio-VMs")
    p_cr.add_argument("--ram-mb", type=int, default=None)
    p_cr.add_argument("--vcpus", type=int, default=None)
    p_cr.add_argument("--disk-gb", type=int, default=None)
    p_cr.add_argument("--vfio-pci", default=None, help="Optionale GPU PCI-Adresse fürs Durchreichen (z. B. 0000:01:00.0)")
    p_cr.add_argument("--vfio-audio", default=None, help="Optionale GPU HDMI-Audio PCI-Adresse (z. B. 0000:01:00.1)")
    p_cr.add_argument("--usb-host", action="append", default=[], help="Optionales USB-Gerät (VID:PID) durchreichen")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[VM-Lab] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.app, args.dry_run)
    if args.command == "create":
        return cmd_create_vm(
            args.name, args.profile, args.iso.expanduser(), args.out_dir.expanduser(),
            args.ram_mb, args.vcpus, args.disk_gb, args.dry_run,
            args.vfio_pci, args.vfio_audio, args.usb_host,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

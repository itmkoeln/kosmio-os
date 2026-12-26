#!/usr/bin/env python3
"""
Kosmio OS Hardware-Durchreichen-Assistent (kosmio-passthrough)

Geführter VFIO GPU-, HDMI-Audio- & USB-Passthrough-Assistent für:
  - Windows Vista SP2 DirectX 10 / 10.1 (QEMU Q35 PCIe + x-vga=on) & Win XP/2000 (`kosmio-winlegacy`)
  - Windows 11 & Linux KVM-VMs (`kosmio-vmlab` / Libvirt)

Funktionen:
  - Live-Diagnose: CPU-Virtualisierung (Intel VT-x / AMD-V), IOMMU-Gruppen (VT-d / AMD-Vi), VFIO-Module
  - Automatischer PCIe-GPU-Scanner inkl. Boot-VGA-Schutz & gekoppeltem GPU-HDMI-Audio-Gerät (gleicher Slot)
  - Automatischer USB-Geräte-Scanner (Gamepads, Lenkräder, USB-Audio, Capture-Sticks)
  - 1-Klick VFIO-Konfiguration (`/etc/modprobe.d/kosmio-vfio.conf`, `modules-load.d`, `cmdline.d`)
  - Live-Bind & Zurückgeben an den Host (`bind` / `unbind`) mit Sicherheitsabfrage gegen Boot-VGA-Verlust
  - Moderne GTK4 / Libadwaita Schritt-für-Schritt-GUI mit direkter Übergabe an WinLegacy & VM-Labor
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PCI_ADDR_RE = re.compile(r"^(?:([0-9a-fA-F]{4}):)?([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])$")
USB_ID_RE = re.compile(r"^([0-9a-fA-F]{4}):([0-9a-fA-F]{4})$")


def normalize_pci_addr(addr: str) -> str | None:
    cleaned = addr.strip().replace("_", ":")
    m = PCI_ADDR_RE.match(cleaned)
    if not m:
        return None
    dom = (m.group(1) or "0000").lower()
    return f"{dom}:{m.group(2).lower()}:{m.group(3).lower()}.{m.group(4)}"


def parse_pci_addr(addr: str) -> tuple[str, str, str, str] | None:
    norm = normalize_pci_addr(addr)
    if not norm:
        return None
    dom, rest = norm.split(":", 1)
    bus, sf = rest.split(":", 1)
    slot, func = sf.split(".", 1)
    return dom, bus, slot, func


def parse_usb_id(vid_pid: str) -> tuple[str, str] | None:
    m = USB_ID_RE.match(vid_pid.strip())
    if not m:
        return None
    return m.group(1).lower(), m.group(2).lower()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _read_link_name(path: Path) -> str:
    try:
        if path.is_symlink():
            return path.resolve().name
    except OSError:
        return ""
    return ""


def detect_iommu_and_virt(sysfs_root: Path = Path("/sys"), proc_root: Path = Path("/proc")) -> dict[str, Any]:
    cpuinfo = _read_text(proc_root / "cpuinfo")
    cmdline = _read_text(proc_root / "cmdline")

    cpu_vendor = "unknown"
    if "GenuineIntel" in cpuinfo:
        cpu_vendor = "intel"
    elif "AuthenticAMD" in cpuinfo:
        cpu_vendor = "amd"

    virt_ext = bool(re.search(r"\b(vmx|svm)\b", cpuinfo))
    iommu_dir = sysfs_root / "kernel" / "iommu_groups"
    iommu_groups = 0
    if iommu_dir.exists():
        try:
            iommu_groups = sum(1 for p in iommu_dir.iterdir() if p.is_dir())
        except OSError:
            iommu_groups = 0

    iommu_cmdline = any(tok in cmdline for tok in ("intel_iommu=on", "amd_iommu=on", "iommu=pt"))
    iommu_active = iommu_groups > 0
    vfio_loaded = (sysfs_root / "module" / "vfio_pci").exists() or (sysfs_root / "bus" / "pci" / "drivers" / "vfio-pci").exists()
    kvm_ready = Path("/dev/kvm").exists()

    rec_param = "intel_iommu=on iommu=pt" if cpu_vendor == "intel" else ("amd_iommu=on iommu=pt" if cpu_vendor == "amd" else "intel_iommu=on amd_iommu=on iommu=pt")

    warnings: list[str] = []
    if not virt_ext and cpuinfo:
        warnings.append("Intel VT-x / AMD-V ist im UEFI/BIOS nicht aktiviert.")
    if not iommu_active:
        warnings.append(f"IOMMU (VT-d / AMD-Vi) ist nicht aktiv — im BIOS aktivieren und Kernel-Parameter '{rec_param}' setzen.")
    if not vfio_loaded:
        warnings.append("Kernel-Modul vfio-pci ist noch nicht geladen (wird über 'VFIO vorbereiten' automatisch eingerichtet).")

    return {
        "cpu_vendor": cpu_vendor,
        "virt_ext_available": virt_ext,
        "kvm_available": kvm_ready,
        "iommu_active": iommu_active,
        "iommu_groups": iommu_groups,
        "iommu_cmdline_present": iommu_cmdline,
        "vfio_loaded": vfio_loaded,
        "recommended_kernel_param": rec_param,
        "ready": bool(iommu_active and vfio_loaded),
        "warnings": warnings,
    }


def _lspci_name(addr: str) -> str:
    if not shutil.which("lspci"):
        return ""
    try:
        res = subprocess.run(["lspci", "-s", addr], capture_output=True, text=True, check=False, timeout=4)
        line = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
        if ": " in line:
            return line.split(": ", 1)[1].strip()
        return line
    except Exception:
        return ""


def scan_pci_gpus(sysfs_root: Path = Path("/sys")) -> list[dict[str, Any]]:
    pci_root = sysfs_root / "bus" / "pci" / "devices"
    if not pci_root.exists():
        return []

    raw_devices: dict[str, dict[str, Any]] = {}
    for dev_dir in sorted(pci_root.iterdir()):
        addr = normalize_pci_addr(dev_dir.name)
        if not addr:
            continue
        cls_hex = _read_text(dev_dir / "class").lower()
        vendor = _read_text(dev_dir / "vendor").lower().removeprefix("0x")
        device = _read_text(dev_dir / "device").lower().removeprefix("0x")
        driver = _read_link_name(dev_dir / "driver") or _read_text(dev_dir / "driver")
        iommu_group = _read_link_name(dev_dir / "iommu_group") or _read_text(dev_dir / "iommu_group")
        boot_vga = _read_text(dev_dir / "boot_vga") == "1"
        label = _read_text(dev_dir / "label") or _lspci_name(addr) or f"PCI {vendor}:{device}"
        raw_devices[addr] = {
            "pci_addr": addr,
            "slot_prefix": addr.rsplit(".", 1)[0],
            "class_hex": cls_hex,
            "vendor_id": vendor,
            "device_id": device,
            "vid_did": f"{vendor}:{device}" if vendor and device else "",
            "driver": driver or "ungebunden",
            "iommu_group": iommu_group or "?",
            "boot_vga": boot_vga,
            "label": label,
        }

    gpus: list[dict[str, Any]] = []
    for addr, info in raw_devices.items():
        if not info["class_hex"].startswith(("0x0300", "0x0302", "0x0380")):
            continue
        # Zugehöriges HDMI-Audio-Gerät am gleichen PCIe-Slot suchen (z. B. 0000:01:00.1, Klasse 0x0403xx)
        audio_match: dict[str, Any] | None = None
        for other_addr, other in raw_devices.items():
            if other_addr != addr and other["slot_prefix"] == info["slot_prefix"] and other["class_hex"].startswith("0x0403"):
                audio_match = other
                break
        group_peers = [
            oa for oa, oi in raw_devices.items()
            if oi["iommu_group"] != "?" and oi["iommu_group"] == info["iommu_group"] and oa != addr
        ]
        safe_passthrough = (not info["boot_vga"]) and (info["iommu_group"] != "?")
        gpus.append(
            {
                "pci_addr": addr,
                "vid_did": info["vid_did"],
                "label": info["label"],
                "driver": info["driver"],
                "iommu_group": info["iommu_group"],
                "boot_vga": info["boot_vga"],
                "audio_pci_addr": audio_match["pci_addr"] if audio_match else None,
                "audio_vid_did": audio_match["vid_did"] if audio_match else None,
                "audio_label": audio_match["label"] if audio_match else None,
                "iommu_group_peers": group_peers,
                "safe_for_passthrough": safe_passthrough,
                "warning": "Primäre Boot-GPU des Hosts — nur mit 2. GPU oder Single-GPU-Skript durchreichen!" if info["boot_vga"] else "",
            }
        )
    return gpus


def scan_usb_devices(sysfs_root: Path = Path("/sys")) -> list[dict[str, Any]]:
    usb_root = sysfs_root / "bus" / "usb" / "devices"
    devices: list[dict[str, Any]] = []
    seen: set[str] = set()
    if usb_root.exists():
        for dev_dir in sorted(usb_root.iterdir()):
            vid = _read_text(dev_dir / "idVendor").lower()
            pid = _read_text(dev_dir / "idProduct").lower()
            if not (vid and pid) or vid == "1d6b":
                continue  # Linux Root-Hubs ausblenden
            key = f"{vid}:{pid}"
            if key in seen:
                continue
            seen.add(key)
            mfg = _read_text(dev_dir / "manufacturer")
            prod = _read_text(dev_dir / "product")
            label = " ".join(x for x in (mfg, prod) if x).strip() or f"USB-Gerät {key}"
            devices.append({"vid_pid": key, "vendor_id": vid, "product_id": pid, "label": label})
    if not devices and shutil.which("lsusb"):
        try:
            res = subprocess.run(["lsusb"], capture_output=True, text=True, check=False, timeout=4)
            for line in res.stdout.splitlines():
                m = re.search(r"ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*(.*)", line)
                if not m:
                    continue
                vid, pid = m.group(1).lower(), m.group(2).lower()
                if vid == "1d6b":
                    continue
                key = f"{vid}:{pid}"
                if key in seen:
                    continue
                seen.add(key)
                devices.append({"vid_pid": key, "vendor_id": vid, "product_id": pid, "label": m.group(3).strip() or f"USB {key}"})
        except Exception:
            pass
    return devices


def preset_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "passthrough-preset.json"


def load_preset(home: Path | None = None) -> dict[str, Any]:
    p = preset_path(home)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_preset(
    vfio_pci: str | None,
    vfio_audio: str | None,
    usb_hosts: list[str],
    home: Path | None = None,
) -> Path:
    p = preset_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "vfio_pci": normalize_pci_addr(vfio_pci) if vfio_pci else None,
        "vfio_audio": normalize_pci_addr(vfio_audio) if vfio_audio else None,
        "usb_hosts": [u for u in usb_hosts if parse_usb_id(u)],
    }
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return p


def cmd_scan(as_json: bool, sysfs_root: Path = Path("/sys"), proc_root: Path = Path("/proc"), home: Path | None = None) -> int:
    virt = detect_iommu_and_virt(sysfs_root, proc_root)
    gpus = scan_pci_gpus(sysfs_root)
    usbs = scan_usb_devices(sysfs_root)
    payload: dict[str, Any] = {
        "tool": "Kosmio OS Hardware-Durchreichen-Assistent (VFIO GPU / PCIe / USB)",
        "readiness": virt,
        "gpus": gpus,
        "usb_devices": usbs,
        "saved_preset": load_preset(home),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Hardware-Durchreichen-Assistent (VFIO GPU & USB) ===")
    print(f"CPU / Virtualisierung : {virt['cpu_vendor'].upper()} | VT-x/AMD-V: {'OK' if virt['virt_ext_available'] else 'Prüfen'} | KVM: {'Aktiv' if virt['kvm_available'] else 'Inaktiv'}")
    print(f"IOMMU (VT-d / AMD-Vi) : {'AKTIV (' + str(virt['iommu_groups']) + ' Gruppen)' if virt['iommu_active'] else 'NICHT AKTIV'} | VFIO-Modul: {'Geladen' if virt['vfio_loaded'] else 'Bereit zur Einrichtung'}")
    if virt["warnings"]:
        for w in virt["warnings"]:
            print(f"  [HINWEIS] {w}")
    print(f"\nErkannte PCIe-GPUs ({len(gpus)}):")
    for g in gpus:
        flag = "BOOT-VGA (Host!)" if g["boot_vga"] else "Zweit-GPU (Ideal für Durchreichen)"
        aud = f" + HDMI-Audio {g['audio_pci_addr']} [{g['audio_vid_did']}]" if g["audio_pci_addr"] else ""
        print(f"  - {g['pci_addr']} [{g['vid_did']}] {g['label']} | IOMMU-Gr. {g['iommu_group']} | Treiber: {g['driver']} | {flag}{aud}")
    print(f"\nErkannte USB-Geräte ({len(usbs)}):")
    for u in usbs[:15]:
        print(f"  - {u['vid_pid']}  {u['label']}")
    return 0


def cmd_prepare_vfio(
    ids: list[str],
    cpu_vendor: str | None,
    root_dir: Path,
    dry_run: bool,
    vfio_pci: str | None = None,
    vfio_audio: str | None = None,
    usb_hosts: list[str] | None = None,
    home: Path | None = None,
) -> int:
    clean_ids = [i.strip().lower() for i in ids if USB_ID_RE.match(i.strip())]
    if not clean_ids:
        print("[FEHLER] Mindestens eine gültige Vendor:Device-ID (z. B. 10de:1b80) angeben.", file=sys.stderr)
        return 1

    virt = detect_iommu_and_virt()
    vendor = (cpu_vendor or virt["cpu_vendor"] or "intel").lower()
    iommu_opt = "amd_iommu=on iommu=pt" if vendor == "amd" else "intel_iommu=on iommu=pt"

    modprobe_path = root_dir / "etc" / "modprobe.d" / "kosmio-vfio.conf"
    modules_path = root_dir / "etc" / "modules-load.d" / "kosmio-vfio.conf"
    cmdline_path = root_dir / "etc" / "kernel" / "cmdline.d" / "60-kosmio-iommu.conf"

    modprobe_txt = (
        "# Generiert vom Kosmio OS Hardware-Durchreichen-Assistenten (kosmio-passthrough)\n"
        f"options vfio-pci ids={','.join(clean_ids)}\n"
        "softdep nvidia pre: vfio-pci\n"
        "softdep nouveau pre: vfio-pci\n"
        "softdep amdgpu pre: vfio-pci\n"
        "softdep radeon pre: vfio-pci\n"
        "softdep snd_hda_intel pre: vfio-pci\n"
    )
    modules_txt = "vfio\nvfio_iommu_type1\nvfio_pci\n"
    cmdline_txt = f"{iommu_opt}\n"

    print(f"[Passthrough] Konfiguriere VFIO für PCI-IDs: {', '.join(clean_ids)}")
    print(f"  -> {modprobe_path}")
    print(f"  -> {modules_path}")
    print(f"  -> {cmdline_path} ({iommu_opt})")

    if dry_run:
        return 0

    for path, content in ((modprobe_path, modprobe_txt), (modules_path, modules_txt), (cmdline_path, cmdline_txt)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    if vfio_pci or usb_hosts:
        p = save_preset(vfio_pci, vfio_audio, usb_hosts or [], home=home)
        print(f"  -> Standard-Preset für WinLegacy & VM-Labor gespeichert: {p}")

    if root_dir == Path("/") and shutil.which("mkinitcpio"):
        print("[Passthrough] Aktualisiere initramfs (mkinitcpio -P)...")
        subprocess.run(["mkinitcpio", "-P"], check=False)

    print("[Passthrough] VFIO-Konfiguration erfolgreich geschrieben. Nach einem Neustart ist die GPU dauerhaft für VMs reserviert.")
    return 0


def cmd_bind_unbind(pci_addrs: list[str], bind: bool, force: bool, dry_run: bool, sysfs_root: Path = Path("/sys")) -> int:
    norm_addrs: list[str] = []
    for raw in pci_addrs:
        n = normalize_pci_addr(raw)
        if not n:
            print(f"[FEHLER] Ungültige PCI-Adresse: '{raw}' (Format: 0000:01:00.0)", file=sys.stderr)
            return 1
        norm_addrs.append(n)

    action = "BIND -> vfio-pci" if bind else "UNBIND -> Host-Treiber"
    for addr in norm_addrs:
        dev_dir = sysfs_root / "bus" / "pci" / "devices" / addr
        if not dev_dir.exists():
            alt_dir = sysfs_root / "bus" / "pci" / "devices" / addr.replace(":", "_")
            if alt_dir.exists():
                dev_dir = alt_dir
        if bind and not force and _read_text(dev_dir / "boot_vga") == "1":
            print(f"[SCHUTZ] {addr} ist die aktive Boot-GPU des Hosts! Abgebrochen (nutze --force nur mit zweitem Display/Single-GPU-Setup).", file=sys.stderr)
            return 2
        print(f"[Passthrough] {action}: {addr}")
        if dry_run:
            continue
        if bind and shutil.which("modprobe"):
            subprocess.run(["modprobe", "vfio-pci"], check=False)
        try:
            unbind_file = dev_dir / "driver" / "unbind"
            if unbind_file.exists():
                unbind_file.write_text(addr, encoding="ascii")
            override_file = dev_dir / "driver_override"
            if override_file.exists():
                override_file.write_text("vfio-pci" if bind else "", encoding="ascii")
            probe_target = (sysfs_root / "bus" / "pci" / "drivers" / "vfio-pci" / "bind") if bind else (sysfs_root / "bus" / "pci" / "drivers_probe")
            if probe_target.exists():
                probe_target.write_text(addr, encoding="ascii")
        except OSError as exc:
            print(f"[FEHLER] Live-{action} für {addr} fehlgeschlagen (Root/pkexec nötig?): {exc}", file=sys.stderr)
            return 1
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioPassthroughApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Passthrough")
            self.gpus: list[dict[str, Any]] = []
            self.usbs: list[dict[str, Any]] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Hardware-Durchreichen-Assistent (GPU & USB)")
            win.set_default_size(940, 720)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Durchreichen-Assistent (VFIO)",
                    subtitle="Geführtes GPU-, HDMI-Audio- & USB-Passthrough für Windows Vista DX10, XP, Win 11 & Linux VMs",
                )
            )
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            # Schritt 1: Ampel-Diagnose
            grp_diag = Adw.PreferencesGroup(
                title="Schritt 1 — System- & IOMMU-Diagnose",
                description="Prüft VT-x/AMD-V, IOMMU-Gruppen (VT-d/AMD-Vi) und VFIO-Kernelmodule automatisch",
            )
            self.r_virt = Adw.ActionRow(title="CPU-Virtualisierung & KVM")
            self.r_iommu = Adw.ActionRow(title="IOMMU-Gruppen & VFIO-Treiber")
            grp_diag.add(self.r_virt)
            grp_diag.add(self.r_iommu)
            box.append(grp_diag)

            # Schritt 2: GPU & HDMI-Audio Auswahl
            grp_gpu = Adw.PreferencesGroup(
                title="Schritt 2 — Grafikkarte (PCIe) & gekoppeltes HDMI-Audio wählen",
                description="Erkannte Zweit-GPUs lassen sich direkt an Windows Vista (DirectX 10/10.1 Q35), XP oder Windows 11 durchreichen",
            )
            self.dd_gpu = Gtk.DropDown.new_from_strings(["Noch nicht gescannt"])
            self.dd_gpu.connect("notify::selected", self._on_gpu_changed)
            r_gpu = Adw.ActionRow(title="Erkannte Grafikkarte")
            r_gpu.add_suffix(self.dd_gpu)
            self.r_gpu_info = Adw.ActionRow(title="IOMMU-Gruppe & Boot-VGA-Schutz", subtitle="Wähle eine GPU aus")
            self.sw_audio = Adw.SwitchRow(
                title="Gekoppeltes GPU-HDMI-Audio automatisch mit durchreichen",
                subtitle="Verhindert IOMMU-Gruppenfehler & liefert nativen Sound am Monitor/TV",
            )
            self.sw_audio.set_active(True)
            for w in (r_gpu, self.r_gpu_info, self.sw_audio):
                grp_gpu.add(w)
            box.append(grp_gpu)

            # Schritt 3: USB-Gerät durchreichen
            grp_usb = Adw.PreferencesGroup(
                title="Schritt 3 — Optionales USB-Gerät durchreichen (Gamepad, Lenkrad, DAC, Capture)",
                description="Direkter 1:1-USB-Zugriff in QEMU/KVM & VirtualBox ohne Host-Treiberkonflikte",
            )
            self.dd_usb = Gtk.DropDown.new_from_strings(["Kein USB-Gerät durchreichen"])
            r_usb = Adw.ActionRow(title="USB-Gerät")
            r_usb.add_suffix(self.dd_usb)
            grp_usb.add(r_usb)
            box.append(grp_usb)

            # Schritt 4: Aktionen & Übergabe an VM-Assistenten
            row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_scan = Gtk.Button(label="Hardware neu scannen")
            b_scan.connect("clicked", lambda _b: self._refresh_scan())
            b_bind = Gtk.Button(label="GPU jetzt an VFIO binden (Live)")
            b_bind.connect("clicked", lambda _b: self._do_bind(True))
            b_unbind = Gtk.Button(label="GPU an Host zurückgeben")
            b_unbind.connect("clicked", lambda _b: self._do_bind(False))
            b_prep = Gtk.Button(label="VFIO dauerhaft einrichten & Preset speichern")
            b_prep.add_css_class("suggested-action")
            b_prep.connect("clicked", self._do_prepare)
            for b in (b_scan, b_bind, b_unbind, b_prep):
                row1.append(b)
            box.append(row1)

            row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_wl = Gtk.Button(label="Preset speichern & Windows 3.11–Vista Assistent (DX9/DX10) öffnen")
            b_wl.connect("clicked", lambda _b: self._launch_vm_wizard("kosmio-winlegacy"))
            b_vl = Gtk.Button(label="Preset speichern & Windows 11 / Linux VM-Labor öffnen")
            b_vl.connect("clicked", lambda _b: self._launch_vm_wizard("kosmio-vmlab"))
            row2.append(b_wl)
            row2.append(b_vl)
            box.append(row2)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            sc_log = Gtk.ScrolledWindow(min_content_height=160, vexpand=True)
            sc_log.set_child(tv)
            box.append(sc_log)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh_scan()
            win.present()

        def _log(self, msg: str) -> None:
            self.buf.insert(self.buf.get_end_iter(), msg + "\n")

        def _refresh_scan(self) -> None:
            virt = detect_iommu_and_virt()
            self.r_virt.set_subtitle(
                f"CPU: {virt['cpu_vendor'].upper()} • VT-x/AMD-V: {'OK' if virt['virt_ext_available'] else 'Prüfen'} • KVM: {'Aktiv' if virt['kvm_available'] else 'Inaktiv'}"
            )
            self.r_iommu.set_subtitle(
                f"IOMMU: {'Aktiv (' + str(virt['iommu_groups']) + ' Gruppen)' if virt['iommu_active'] else 'Nicht aktiv (' + virt['recommended_kernel_param'] + ')'} • vfio-pci: {'Geladen' if virt['vfio_loaded'] else 'Bereit'}"
            )
            self.gpus = scan_pci_gpus()
            gpu_labels = [
                f"{g['pci_addr']} — {g['label']} ({'BOOT-GPU!' if g['boot_vga'] else 'Zweit-GPU, Gr. ' + g['iommu_group']})"
                for g in self.gpus
            ] or ["Keine PCIe-GPU erkannt (VM/Container-Umgebung)"]
            self.dd_gpu.set_model(Gtk.StringList.new(gpu_labels))

            self.usbs = scan_usb_devices()
            usb_labels = ["Kein USB-Gerät durchreichen"] + [f"{u['vid_pid']} — {u['label']}" for u in self.usbs]
            self.dd_usb.set_model(Gtk.StringList.new(usb_labels))
            self._on_gpu_changed(self.dd_gpu, None)
            self._log(f"[Scan] {len(self.gpus)} GPU(s), {len(self.usbs)} USB-Gerät(e), IOMMU-Gruppen: {virt['iommu_groups']}.")

        def _selected_gpu(self) -> dict[str, Any] | None:
            idx = int(self.dd_gpu.get_selected())
            return self.gpus[idx] if 0 <= idx < len(self.gpus) else None

        def _selected_usb(self) -> list[str]:
            idx = int(self.dd_usb.get_selected())
            return [self.usbs[idx - 1]["vid_pid"]] if 1 <= idx <= len(self.usbs) else []

        def _on_gpu_changed(self, _dd: Any, _pspec: Any) -> None:
            g = self._selected_gpu()
            if not g:
                self.r_gpu_info.set_subtitle("Keine GPU ausgewählt")
                return
            aud = f"HDMI-Audio: {g['audio_pci_addr']} ({g['audio_vid_did']})" if g["audio_pci_addr"] else "Kein separates HDMI-Audio"
            warn = f" | WARNUNG: {g['warning']}" if g["warning"] else " | Ideal für Durchreichen!"
            self.r_gpu_info.set_subtitle(f"ID: {g['vid_did']} • IOMMU-Gruppe: {g['iommu_group']} • Treiber: {g['driver']} • {aud}{warn}")

        def _do_bind(self, bind: bool) -> None:
            g = self._selected_gpu()
            if not g:
                self._log("[HINWEIS] Keine GPU ausgewählt.")
                return
            addrs = [g["pci_addr"]]
            if self.sw_audio.get_active() and g.get("audio_pci_addr"):
                addrs.append(g["audio_pci_addr"])
            rc = cmd_bind_unbind(addrs, bind=bind, force=False, dry_run=False)
            self._log(f"[{'OK' if rc == 0 else 'HINWEIS'}] {'VFIO-Bind' if bind else 'Host-Rückgabe'} für {', '.join(addrs)} (Exit {rc}).")
            self._refresh_scan()

        def _do_prepare(self, _b: Any) -> None:
            g = self._selected_gpu()
            usbs = self._selected_usb()
            if not g:
                save_preset(None, None, usbs)
                self._log("[OK] USB-Durchreichen-Preset gespeichert.")
                return
            ids = [g["vid_did"]]
            aud_addr = g["audio_pci_addr"] if self.sw_audio.get_active() else None
            if aud_addr and g.get("audio_vid_did"):
                ids.append(g["audio_vid_did"])
            save_preset(g["pci_addr"], aud_addr, usbs)
            if os.geteuid() == 0:
                rc = cmd_prepare_vfio(ids, None, Path("/"), False, g["pci_addr"], aud_addr, usbs)
                self._log(f"[{'OK' if rc == 0 else 'FEHLER'}] VFIO dauerhaft eingerichtet (Exit {rc}).")
            elif shutil.which("pkexec"):
                cmd = ["pkexec", sys.executable, str(Path(__file__).resolve()), "prepare-vfio", "--ids", ",".join(ids), "--vfio-pci", g["pci_addr"]]
                if aud_addr:
                    cmd.extend(["--vfio-audio", aud_addr])
                rc = subprocess.run(cmd, check=False).returncode
                self._log(f"[{'OK' if rc == 0 else 'HINWEIS'}] VFIO-Konfiguration über pkexec (Exit {rc}).")
            else:
                self._log("[OK] Preset gespeichert. Für dauerhafte System-Konfiguration als Root ausführen: kosmio-passthrough prepare-vfio --ids " + ",".join(ids))

        def _launch_vm_wizard(self, tool: str) -> None:
            g = self._selected_gpu()
            aud_addr = g["audio_pci_addr"] if (g and self.sw_audio.get_active()) else None
            save_preset(g["pci_addr"] if g else None, aud_addr, self._selected_usb())
            exe = shutil.which(tool)
            if exe:
                subprocess.Popen([exe, "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self._log(f"[OK] Durchreichen-Preset gespeichert & {tool} geöffnet.")
            else:
                self._log(f"[OK] Durchreichen-Preset gespeichert ({preset_path()}). Starte '{tool} --gui'.")

    return int(KosmioPassthroughApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-passthrough",
        description="Kosmio OS Hardware-Durchreichen-Assistent (VFIO GPU, HDMI-Audio & USB-Passthrough)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Durchreichen-Assistent öffnen")
    sub = parser.add_subparsers(dest="command")

    p_sc = sub.add_parser("scan", help="IOMMU, PCIe-GPUs, HDMI-Audio & USB-Geräte erkennen")
    p_sc.add_argument("--json", action="store_true")
    p_sc.add_argument("--sysfs", type=Path, default=Path("/sys"))
    p_sc.add_argument("--procfs", type=Path, default=Path("/proc"))
    p_sc.add_argument("--home", type=Path, default=None)

    p_pr = sub.add_parser("prepare-vfio", help="VFIO modprobe/modules-load/IOMMU-Konfiguration schreiben")
    p_pr.add_argument("--ids", required=True, help="Kommagetrennte Vendor:Device-IDs (z. B. 10de:1b80,10de:10f0)")
    p_pr.add_argument("--cpu-vendor", choices=["intel", "amd"], default=None)
    p_pr.add_argument("--root-dir", type=Path, default=Path("/"))
    p_pr.add_argument("--vfio-pci", default=None)
    p_pr.add_argument("--vfio-audio", default=None)
    p_pr.add_argument("--usb-host", action="append", default=[])
    p_pr.add_argument("--home", type=Path, default=None)

    p_bn = sub.add_parser("bind", help="PCIe-Gerät(e) live an vfio-pci binden")
    p_bn.add_argument("--pci", action="append", required=True, help="PCI-Adresse (z. B. 0000:01:00.0)")
    p_bn.add_argument("--force", action="store_true", help="Auch Boot-VGA erzwingen")
    p_bn.add_argument("--sysfs", type=Path, default=Path("/sys"))

    p_ub = sub.add_parser("unbind", help="PCIe-Gerät(e) von vfio-pci an den Host zurückgeben")
    p_ub.add_argument("--pci", action="append", required=True, help="PCI-Adresse (z. B. 0000:01:00.0)")
    p_ub.add_argument("--sysfs", type=Path, default=Path("/sys"))

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Passthrough] GTK4 nicht verfügbar ({exc}), wechsle auf Scan:", file=sys.stderr)
            return cmd_scan(False)

    if args.command in (None, "scan"):
        return cmd_scan(
            getattr(args, "json", False),
            getattr(args, "sysfs", Path("/sys")),
            getattr(args, "procfs", Path("/proc")),
            getattr(args, "home", None),
        )
    if args.command == "prepare-vfio":
        return cmd_prepare_vfio(
            [x for x in args.ids.split(",") if x.strip()],
            args.cpu_vendor,
            args.root_dir,
            args.dry_run,
            args.vfio_pci,
            args.vfio_audio,
            args.usb_host,
            args.home,
        )
    if args.command == "bind":
        return cmd_bind_unbind(args.pci, bind=True, force=args.force, dry_run=args.dry_run, sysfs_root=args.sysfs)
    if args.command == "unbind":
        return cmd_bind_unbind(args.pci, bind=False, force=True, dry_run=args.dry_run, sysfs_root=args.sysfs)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

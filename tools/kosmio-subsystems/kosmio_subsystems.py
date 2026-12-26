#!/usr/bin/env python3
"""
Kosmio OS Unified Multi-OS Subsystem Manager (kosmio-subsystem)

Verwaltet alle drei integrierten OS-Subsysteme unter einer einheitlichen Oberfläche:
  1. Android-Subsystem : Waydroid + LXC + Arch Mainline BinderFS (Multi-Window auf COSMIC Wayland)
  2. macOS-Subsystem   : Darling (Open-Source Mach-O/Darwin-Kompatibilitätsschicht)
                         + KVM/QEMU macOS VM-Assistent (Q35 + OVMF + Libvirt)
  3. Windows-Subsystem : Wine-Staging + DXVK + VKD3D + Valve Proton + Bottles + .exe-Integration
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

DEFAULT_WIN_PREFIX = Path.home() / ".local" / "share" / "kosmio" / "winprefix"
DEFAULT_VM_DIR = Path.home() / ".local" / "share" / "kosmio" / "vms" / "macos"
DEFAULT_CLASSIC_MAC_DIR = Path.home() / ".local" / "share" / "kosmio" / "vms" / "classic-macos"
DEFAULT_IOS_VM_DIR = Path.home() / ".local" / "share" / "kosmio" / "vms" / "ios"


def find_template_xml(filename: str = "macos-vm-template.xml") -> Path:
    candidates = [
        Path(__file__).resolve().parent / filename,
        Path("/usr/share/kosmio/subsystems") / filename,
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def check_cmd(name: str) -> str:
    return "OK (" + str(shutil.which(name)) + ")" if shutil.which(name) else "Nicht installiert"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def cmd_status() -> int:
    binderfs = Path("/dev/binderfs").exists()
    kvm_dev = Path("/dev/kvm").exists()
    wayland = bool(os.environ.get("WAYLAND_DISPLAY"))

    print("=== Kosmio OS Multi-OS Subsystem Status ===")
    print("\n[1] Android-Subsystem (Waydroid / LXC / BinderFS)")
    print(f"    waydroid:      {check_cmd('waydroid')}")
    print(f"    lxc:           {check_cmd('lxc-info')}")
    print(f"    BinderFS:      {'Aktiv (/dev/binderfs)' if binderfs else 'Nicht gemountet (dev-binderfs.mount aktivieren)'}")
    print(f"    Wayland:       {'Aktiv' if wayland else 'Nicht in Wayland-Sitzung'}")

    print("\n[2] macOS-Subsystem (Darling + KVM/QEMU VM-Assistent)")
    print(f"    darling:       {check_cmd('darling')}")
    print(f"    qemu-x86_64:   {check_cmd('qemu-system-x86_64')}")
    print(f"    virsh/libvirt: {check_cmd('virsh')}")
    print(f"    KVM Hardware:  {'Verfügbar (/dev/kvm)' if kvm_dev else 'Nicht verfügbar (VT-x/AMD-V im BIOS aktivieren)'}")

    print("\n[2b] Classic Mac OS Subsystem (System 7–Mac OS 9.2.2 via QEMU PPC & m68k)")
    print(f"    qemu-ppc:      {check_cmd('qemu-system-ppc')} (Mac99 + OpenBIOS für Mac OS 9.0–9.2.2)")
    print(f"    qemu-m68k:     {check_cmd('qemu-system-m68k')} (Quadra 800 für System 7.1–Mac OS 8.1)")
    print(f"    SheepShaver:   {check_cmd('SheepShaver')} (optional)")
    print(f"    BasiliskII:    {check_cmd('BasiliskII')} (optional)")

    print("\n[3] Windows-Subsystem (Wine-Staging / DXVK / VKD3D / Proton / Bottles)")
    print(f"    wine:          {check_cmd('wine')}")
    print(f"    winetricks:    {check_cmd('winetricks')}")
    print(f"    steam/proton:  {check_cmd('steam')}")
    print(f"    flatpak:       {check_cmd('flatpak')}")
    print(f"    Kosmio Prefix: {DEFAULT_WIN_PREFIX} ({'vorhanden' if DEFAULT_WIN_PREFIX.exists() else 'nicht initialisiert'})")

    print("\n[4] iOS / iDroid-Subsystem (Experimentell: qemu-system-aarch64 + edk2-aarch64 + VirGL)")
    print(f"    qemu-aarch64:  {check_cmd('qemu-system-aarch64')}")
    aavmf = Path("/usr/share/edk2/aarch64/QEMU_EFI.fd")
    print(f"    AAVMF UEFI:    {'Vorhanden (' + str(aavmf) + ')' if aavmf.exists() else 'Vorbereitet (edk2-aarch64)'}")
    print(f"    VM-Ordner:     {DEFAULT_IOS_VM_DIR} ({'vorhanden' if DEFAULT_IOS_VM_DIR.exists() else 'noch nicht eingerichtet'})")
    return 0


# ---------------------------------------------------------------------------
# 1. Android Subsystem (Waydroid)
# ---------------------------------------------------------------------------
def handle_android(args: argparse.Namespace) -> int:
    action = args.action
    if action == "status":
        print(f"Waydroid: {check_cmd('waydroid')} | BinderFS: {Path('/dev/binderfs').exists()}")
        if shutil.which("waydroid") and not args.dry_run:
            subprocess.run(["waydroid", "status"], check=False)
        return 0

    if action == "init":
        variant = "GAPPS" if args.gapps else "VANILLA"
        cmds = [
            elevate_cmd(["systemctl", "start", "dev-binderfs.mount"]),
            elevate_cmd(["waydroid", "init", "-s", variant]),
            elevate_cmd(["systemctl", "enable", "--now", "waydroid-container.service"]),
            ["waydroid", "prop", "set", "persist.waydroid.multi_windows", "true"],
            ["waydroid", "prop", "set", "persist.waydroid.cursor_on_subsurface", "true"],
        ]
        print(f"[Android] Initialisiere Waydroid ({variant}) mit COSMIC Wayland Multi-Window-Modus...")
        for c in cmds:
            print("  $", " ".join(c))
            if not args.dry_run:
                subprocess.run(c, check=True)
        print("[Android] Bereit! Starte Apps mit 'kosmio-subsystem android start' oder im COSMIC App-Starter.")
        return 0

    if action == "start":
        cmd = ["waydroid", "show-full-ui"]
        print("[Android] Starte Waydroid UI:", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)
        return 0

    if action == "stop":
        cmd = ["waydroid", "session", "stop"]
        print("[Android] Stoppe Waydroid-Sitzung:", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)
        return 0

    if action == "install-apk":
        if not args.apk:
            print("[FEHLER] Bitte APK-Pfad angeben: kosmio-subsystem android install-apk <datei.apk>", file=sys.stderr)
            return 2
        cmd = ["waydroid", "app", "install", str(args.apk)]
        print("[Android] Installiere APK:", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)
        return 0

    return 1


# ---------------------------------------------------------------------------
# 2. macOS Subsystem (Darling + KVM/QEMU VM Assistant)
# ---------------------------------------------------------------------------
def render_macos_vm_xml(
    vm_name: str,
    disk_path: Path,
    recovery_img: Path,
    ram_mb: int,
    cpus: int,
    ovmf_code: str = "/usr/share/edk2/x64/OVMF_CODE.4m.fd",
    ovmf_vars: str = "/usr/share/edk2/x64/OVMF_VARS.4m.fd",
) -> str:
    template = find_template_xml().read_text(encoding="utf-8")
    replacements = {
        "{{VM_NAME}}": vm_name,
        "{{VM_UUID}}": str(uuid.uuid4()),
        "{{RAM_KIB}}": str(ram_mb * 1024),
        "{{VCPUS}}": str(cpus),
        "{{DISK_PATH}}": str(disk_path),
        "{{RECOVERY_IMG}}": str(recovery_img),
        "{{OVMF_CODE}}": ovmf_code,
        "{{OVMF_VARS}}": ovmf_vars,
    }
    for k, v in replacements.items():
        template = template.replace(k, v)
    return template


def handle_macos(args: argparse.Namespace) -> int:
    action = args.action
    if action == "status":
        print("=== Kosmio OS macOS / OS X Subsystem Status ===")
        print(f"darling:       {check_cmd('darling')}")
        print(f"qemu-x86_64:   {check_cmd('qemu-system-x86_64')}")
        print(f"virsh/libvirt: {check_cmd('virsh')}")
        print(f"VM-Ordner:     {args.vm_dir or DEFAULT_VM_DIR}")
        return 0

    if action == "darling-run":
        if not args.command:
            print("[FEHLER] Bitte Befehl für Darling angeben, z. B.: kosmio-subsystem macos darling-run sw_vers", file=sys.stderr)
            return 2
        cmd = ["darling", "shell", *args.command]
        print("[macOS/Darling] Starte in Darwin-Kompatibilitätsschicht:", " ".join(cmd))
        if not args.dry_run:
            if not shutil.which("darling"):
                print("[FEHLER] Darling ist nicht installiert. Installiere es via 'kosmio-subsystem macos darling-install'.", file=sys.stderr)
                return 1
            subprocess.run(cmd, check=True)
        return 0

    if action == "darling-install":
        print("[macOS/Darling] Installiere Darling macOS-Kompatibilitätsschicht...")
        print("  Hinweis: Nutzt bevorzugt das lokale [kosmio-local] Paket oder baut pkgbuilds/kosmio-darling/PKGBUILD.")
        if not args.dry_run:
            if subprocess.run(["pacman", "-Si", "darling"], capture_output=True).returncode == 0:
                subprocess.run(elevate_cmd(["pacman", "-S", "--noconfirm", "darling"]), check=True)
            else:
                pkg_dir = Path("/usr/share/kosmio/pkgbuilds/kosmio-darling")
                subprocess.run(["makepkg", "-si", "--noconfirm"], cwd=str(pkg_dir), check=True)
        return 0

    if action == "vm-setup":
        vm_dir = (args.vm_dir or DEFAULT_VM_DIR).resolve()
        vm_name = args.name
        disk_path = vm_dir / f"{vm_name}.qcow2"
        xml_path = vm_dir / f"{vm_name}.xml"
        recovery_path = Path(args.recovery_img).resolve()

        print(f"=== Kosmio OS macOS KVM/QEMU VM-Assistent ===")
        print(f"VM-Name:         {vm_name}")
        print(f"RAM / vCPUs:     {args.ram} MiB / {args.cpus} Kerne")
        print(f"Disk-Größe:      {args.disk_gb} GiB ({disk_path})")
        print(f"Recovery-Image:  {recovery_path}")
        print(f"Hinweis Lizenz:  Bitte ausschließlich ein eigenes, rechtmäßig erworbenes macOS Recovery/BaseSystem-Image verwenden.")

        xml_content = render_macos_vm_xml(
            vm_name=vm_name,
            disk_path=disk_path,
            recovery_img=recovery_path,
            ram_mb=args.ram,
            cpus=args.cpus,
        )

        if args.dry_run:
            print(f"\n[DRY-RUN] Libvirt-XML würde unter {xml_path} generiert werden ({len(xml_content)} Bytes).")
            return 0

        vm_dir.mkdir(parents=True, exist_ok=True)
        if not disk_path.exists():
            subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{args.disk_gb}G"], check=True)
        xml_path.write_text(xml_content, encoding="utf-8")
        print(f"[macOS/KVM] Libvirt-Profil geschrieben: {xml_path}")

        if shutil.which("virsh"):
            subprocess.run(["virsh", "--connect", "qemu:///system", "define", str(xml_path)], check=False)
            print(f"[macOS/KVM] VM '{vm_name}' in Libvirt registriert. Startbar via 'virt-manager' oder 'virsh start {vm_name}'.")
        return 0

    return 1


# ---------------------------------------------------------------------------
# 3. Windows Subsystem (Wine-Staging + DXVK + VKD3D + Proton + Bottles)
# ---------------------------------------------------------------------------
def handle_windows(args: argparse.Namespace) -> int:
    prefix = (args.prefix or DEFAULT_WIN_PREFIX).resolve()
    env = dict(os.environ)
    env["WINEPREFIX"] = str(prefix)
    env["WINEARCH"] = "win64"

    action = args.action
    if action == "init":
        print(f"[Windows] Initialisiere Kosmio Windows-Subsystem Prefix: {prefix}")
        boot_env = dict(env)
        boot_env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
        boot_env["DISPLAY"] = ""
        boot_env["WAYLAND_DISPLAY"] = ""
        cmds = [
            (["wineboot", "-u"], boot_env),
            (["winetricks", "-q", "win11", "dxvk", "vkd3d", "corefonts"], env),
        ]
        for c, c_env in cmds:
            print("  $", f"WINEPREFIX={prefix}", " ".join(c))
            if not args.dry_run:
                prefix.mkdir(parents=True, exist_ok=True)
                subprocess.run(c, env=c_env, check=True)
        print("[Windows] Windows-Subsystem (Wine-Staging + Wine-Mono/Gecko + DXVK + VKD3D) ist einsatzbereit!")
        return 0

    if action == "run":
        if not args.target:
            print("[FEHLER] Bitte .exe oder .msi angeben: kosmio-subsystem windows run <app.exe>", file=sys.stderr)
            return 2
        if not prefix.exists():
            print(f"[Windows] First-Launch Auto-Init: Erstelle Kosmio Windows-Prefix {prefix}...")
            if not args.dry_run:
                prefix.mkdir(parents=True, exist_ok=True)
                boot_env = dict(env)
                boot_env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
                boot_env["DISPLAY"] = ""
                boot_env["WAYLAND_DISPLAY"] = ""
                subprocess.run(["wineboot", "-u"], env=boot_env, check=False)
                if shutil.which("winetricks"):
                    subprocess.run(["winetricks", "-q", "win11", "dxvk", "vkd3d"], env=env, check=False)
        cmd = ["wine", *args.target]
        print(f"[Windows] Starte Anwendung in Prefix {prefix}:", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, env=env, check=True)
        return 0

    if action == "bottles":
        print("[Windows] Starte Bottles (GUI für isolierte Windows-Prefixe & Proton-Runner)...")
        if not args.dry_run:
            if shutil.which("bottles"):
                subprocess.Popen(["bottles"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif shutil.which("flatpak"):
                app_id = "com.usebottles.bottles"
                chk = subprocess.run(["flatpak", "info", app_id], capture_output=True, check=False)
                if chk.returncode != 0:
                    subprocess.run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"], check=False)
                    subprocess.run(["flatpak", "install", "--user", "-y", "flathub", app_id], check=False)
                subprocess.Popen(["flatpak", "run", app_id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return 0

    return 1


# ---------------------------------------------------------------------------
# 4. iOS / iDroid Subsystem (Experimentell via qemu-system-aarch64 + VirGL)
# ---------------------------------------------------------------------------
def render_idroid_vm_xml(
    vm_name: str,
    disk_path: Path,
    arm64_iso: Path,
    ram_mb: int,
    cpus: int,
    aavmf_code: str = "/usr/share/edk2/aarch64/QEMU_EFI.fd",
) -> str:
    template = find_template_xml("idroid-arm64-vm-template.xml").read_text(encoding="utf-8")
    replacements = {
        "{{VM_NAME}}": vm_name,
        "{{VM_UUID}}": str(uuid.uuid4()),
        "{{RAM_KIB}}": str(ram_mb * 1024),
        "{{VCPUS}}": str(cpus),
        "{{DISK_PATH}}": str(disk_path),
        "{{ARM64_ISO}}": str(arm64_iso),
        "{{AAVMF_CODE}}": aavmf_code,
    }
    for k, v in replacements.items():
        template = template.replace(k, v)
    return template


def handle_ios(args: argparse.Namespace) -> int:
    action = args.action
    vm_dir = (args.vm_dir or DEFAULT_IOS_VM_DIR).resolve()
    vm_name = args.name
    disk_path = vm_dir / f"{vm_name}.qcow2"
    xml_path = vm_dir / f"{vm_name}.xml"
    launch_sh = vm_dir / f"launch-{vm_name}.sh"
    arm64_iso = Path(args.arm64_iso).resolve()

    if action == "status":
        print(f"qemu-system-aarch64: {check_cmd('qemu-system-aarch64')}")
        print(f"EDK2 AArch64 UEFI:   {Path('/usr/share/edk2/aarch64/QEMU_EFI.fd').exists()}")
        print(f"VM-Verzeichnis:      {vm_dir}")
        return 0

    if action == "vm-setup":
        print("=== Kosmio OS Experimentelles iOS / iDroid ARM64-QEMU Setup ===")
        print(f"VM-Name:         {vm_name} (arch: aarch64, machine: virt, cpu: max)")
        print(f"RAM / vCPUs:     {args.ram} MiB / {args.cpus} Kerne")
        print(f"Disk-Größe:      {args.disk_gb} GiB ({disk_path})")
        print(f"ARM64 Linux ISO: {arm64_iso}")
        print("Grafik:          virtio-gpu + VirGL 3D (für iDroid reims-vgpu / Metal->Vulkan)")
        print("Hinweis:         Experimentell auf x86_64 (Software-TCG ARM64-Emulation). Eigene iOS-IPSW erforderlich.")

        xml_content = render_idroid_vm_xml(
            vm_name=vm_name,
            disk_path=disk_path,
            arm64_iso=arm64_iso,
            ram_mb=args.ram,
            cpus=args.cpus,
        )
        launch_script = "\n".join(
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                "exec qemu-system-aarch64 \\",
                "  -M virt,gic-version=3 \\",
                "  -cpu max \\",
                f"  -smp {args.cpus} \\",
                f"  -m {args.ram} \\",
                "  -bios /usr/share/edk2/aarch64/QEMU_EFI.fd \\",
                f"  -drive file='{disk_path}',if=virtio,format=qcow2 \\",
                f"  -cdrom '{arm64_iso}' \\",
                "  -device virtio-gpu-gl-pci \\",
                "  -display gtk,gl=on \\",
                "  -device qemu-xhci -device usb-kbd -device usb-tablet \\",
                "  -nic user,model=virtio-net-pci,hostfwd=tcp::2222-:22",
            ]
        ) + "\n"

        if args.dry_run:
            print(f"\n[DRY-RUN] Libvirt-XML ({len(xml_content)} Bytes) & Startskript {launch_sh} würden erzeugt werden.")
            return 0

        vm_dir.mkdir(parents=True, exist_ok=True)
        if not disk_path.exists():
            subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{args.disk_gb}G"], check=True)
        xml_path.write_text(xml_content, encoding="utf-8")
        launch_sh.write_text(launch_script, encoding="utf-8")
        os.chmod(launch_sh, 0o755)
        bootstrap_src = find_template_xml("idroid-guest-bootstrap.sh")
        if bootstrap_src.exists():
            shutil.copy2(bootstrap_src, vm_dir / "idroid-guest-bootstrap.sh")
        if shutil.which("virsh"):
            subprocess.run(["virsh", "--connect", "qemu:///system", "define", str(xml_path)], check=False)
        print(f"[iOS/iDroid] Fertig! Startbar via '{launch_sh}' oder 'virt-manager'.")
        return 0

    if action == "launch":
        if not launch_sh.exists():
            print(f"[FEHLER] Startskript nicht gefunden ({launch_sh}). Zuerst 'kosmio-subsystem ios vm-setup' ausführen.", file=sys.stderr)
            return 2
        print(f"[iOS/iDroid] Starte ARM64-QEMU-VM: {launch_sh}")
        if not args.dry_run:
            subprocess.run([str(launch_sh)], check=True)
        return 0

    return 1


# ---------------------------------------------------------------------------
# 5. Classic Mac OS Subsystem (System 7.1–Mac OS 9.2.2 via QEMU PPC & m68k)
# ---------------------------------------------------------------------------
def render_classic_mac_ppc_xml(
    vm_name: str,
    disk_path: Path,
    macos9_iso: Path,
    ram_mb: int = 512,
) -> str:
    template = find_template_xml("classic-mac-ppc-template.xml").read_text(encoding="utf-8")
    replacements = {
        "{{VM_NAME}}": vm_name,
        "{{VM_UUID}}": str(uuid.uuid4()),
        "{{RAM_KIB}}": str(ram_mb * 1024),
        "{{DISK_PATH}}": str(disk_path),
        "{{MACOS9_ISO}}": str(macos9_iso),
    }
    for k, v in replacements.items():
        template = template.replace(k, v)
    return template


def handle_classic_mac(args: argparse.Namespace) -> int:
    action = args.action
    vm_dir = (args.vm_dir or DEFAULT_CLASSIC_MAC_DIR).resolve()
    vm_name = args.name
    disk_path = vm_dir / f"{vm_name}.qcow2"
    launch_sh = vm_dir / f"launch-{vm_name}.sh"

    if action == "status":
        print("=== Kosmio OS Classic Mac OS Subsystem (System 7 – Mac OS 9.2.2) ===")
        print(f"PowerPC (Mac OS 9.0–9.2.2):   {check_cmd('qemu-system-ppc')} (-M mac99,via=pmu + OpenBIOS)")
        print(f"68k (System 7.1–Mac OS 8.1):  {check_cmd('qemu-system-m68k')} (-M q800 Quadra 800)")
        print(f"Optional JIT (SheepShaver):   {check_cmd('SheepShaver')}")
        print(f"Optional JIT (BasiliskII):    {check_cmd('BasiliskII')}")
        print(f"VM-Verzeichnis:               {vm_dir}")
        return 0

    if action == "setup-ppc":
        iso_path = Path(args.iso).resolve()
        xml_path = vm_dir / f"{vm_name}.xml"
        xml_content = render_classic_mac_ppc_xml(vm_name=vm_name, disk_path=disk_path, macos9_iso=iso_path, ram_mb=args.ram)
        launch_script = "\n".join(
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                "exec qemu-system-ppc \\",
                "  -L pc-bios \\",
                "  -M mac99,via=pmu \\",
                f"  -m {args.ram} \\",
                "  -boot d \\",
                f"  -drive file='{iso_path}',format=raw,media=cdrom \\",
                f"  -drive file='{disk_path}',format=qcow2,media=disk \\",
                "  -g 1280x800x32 \\",
                "  -netdev user,id=net0 -device sungem,netdev=net0 \\",
                "  -device usb-mouse -device usb-kbd \\",
                "  -display gtk",
            ]
        ) + "\n"
        print("=== Kosmio OS Classic Mac OS 9 (PowerPC Mac99 / OpenBIOS) Setup ===")
        print(f"VM-Name:     {vm_name} (PowerPC G4, OpenBIOS integriert — kein Apple-ROM nötig)")
        print(f"RAM / Disk:  {args.ram} MiB / {args.disk_gb} GiB ({disk_path})")
        print(f"Mac OS ISO:  {iso_path}")
        if args.dry_run:
            print(f"[DRY-RUN] Libvirt-XML ({len(xml_content)} Bytes) & Startskript {launch_sh} würden erzeugt werden.")
            return 0
        vm_dir.mkdir(parents=True, exist_ok=True)
        if not disk_path.exists():
            subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{args.disk_gb}G"], check=True)
        xml_path.write_text(xml_content, encoding="utf-8")
        launch_sh.write_text(launch_script, encoding="utf-8")
        os.chmod(launch_sh, 0o755)
        print(f"[Classic Mac PPC] Bereit! Starten mit: {launch_sh}")
        return 0

    if action == "setup-68k":
        iso_path = Path(args.iso).resolve()
        rom_path = Path(args.rom).resolve()
        pram_path = vm_dir / f"{vm_name}-pram.img"
        launch_script = "\n".join(
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                "exec qemu-system-m68k \\",
                "  -M q800 \\",
                f"  -m {args.ram} \\",
                f"  -bios '{rom_path}' \\",
                "  -g 1024x768x24 \\",
                f"  -drive file='{pram_path}',format=raw,if=mtd \\",
                "  -device scsi-hd,scsi-id=0,drive=hd0 \\",
                f"  -drive file='{disk_path}',media=disk,format=qcow2,if=none,id=hd0 \\",
                "  -device scsi-cd,scsi-id=3,drive=cd0 \\",
                f"  -drive file='{iso_path}',media=cdrom,format=raw,if=none,id=cd0 \\",
                "  -display gtk",
            ]
        ) + "\n"
        print("=== Kosmio OS Classic Mac OS 68k (System 7.1–Mac OS 8.1 / Quadra 800) Setup ===")
        print(f"VM-Name:     {vm_name} (Motorola 68040 Quadra 800)")
        print(f"RAM / Disk:  {args.ram} MiB / {args.disk_gb} GiB ({disk_path})")
        print(f"Quadra ROM:  {rom_path}")
        print(f"System ISO:  {iso_path}")
        if args.dry_run:
            print(f"[DRY-RUN] PRAM-Image {pram_path} & Startskript {launch_sh} würden erzeugt werden.")
            return 0
        vm_dir.mkdir(parents=True, exist_ok=True)
        if not pram_path.exists():
            pram_path.write_bytes(b"\x00" * 256)
        if not disk_path.exists():
            subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{args.disk_gb}G"], check=True)
        launch_sh.write_text(launch_script, encoding="utf-8")
        os.chmod(launch_sh, 0o755)
        print(f"[Classic Mac 68k] Bereit! Starten mit: {launch_sh}")
        return 0

    if action == "launch":
        if not launch_sh.exists():
            print(f"[FEHLER] Startskript nicht gefunden ({launch_sh}). Zuerst 'setup-ppc' oder 'setup-68k' ausführen.", file=sys.stderr)
            return 2
        print(f"[Classic Mac OS] Starte VM: {launch_sh}")
        if not args.dry_run:
            subprocess.run([str(launch_sh)], check=True)
        return 0

    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kosmio-subsystem",
        description="Kosmio OS Subsystem-Manager für Android, macOS und Windows",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen, nicht ausführen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Multi-OS Subsystem-Zentrale öffnen")
    sub = parser.add_subparsers(dest="subsystem")

    sub.add_parser("status", help="Status aller Subsysteme (Android, macOS, Windows) anzeigen")

    # Android
    and_p = sub.add_parser("android", help="Android-Subsystem (Waydroid) verwalten")
    and_p.add_argument("action", choices=["status", "init", "start", "stop", "install-apk"])
    and_p.add_argument("--gapps", action="store_true", help="Android-Image mit Google Apps initialisieren")
    and_p.add_argument("apk", nargs="?", default=None, help="APK-Datei für install-apk")

    # macOS
    mac_p = sub.add_parser("macos", help="macOS-Subsystem (Darling + KVM/QEMU VM-Assistent)")
    mac_p.add_argument("action", choices=["status", "darling-run", "darling-install", "vm-setup"])
    mac_p.add_argument("--name", default="kosmio-macos", help="Name der KVM/QEMU macOS-VM")
    mac_p.add_argument("--recovery-img", default="/var/lib/kosmio/vms/macos/BaseSystem.img", help="Pfad zum eigenen macOS Recovery-Image")
    mac_p.add_argument("--ram", type=int, default=8192, help="RAM in MiB (Standard: 8192)")
    mac_p.add_argument("--cpus", type=int, default=4, help="Anzahl vCPUs (Standard: 4)")
    mac_p.add_argument("--disk-gb", type=int, default=80, help="Virtuelle Festplatte in GiB (Standard: 80)")
    mac_p.add_argument("--vm-dir", type=Path, default=None, help="Zielverzeichnis für VM-Dateien")
    mac_p.add_argument("command", nargs="*", help="Befehl/Binary für darling-run")

    # Classic Mac OS (System 7.1–Mac OS 9.2.2 via QEMU PPC & m68k)
    cmac_p = sub.add_parser("classic-mac", help="Classic Mac OS Subsystem (System 7–Mac OS 9.2.2 via QEMU PPC/m68k)")
    cmac_p.add_argument("action", choices=["status", "setup-ppc", "setup-68k", "launch"])
    cmac_p.add_argument("--name", default="kosmio-macos9", help="Name der Classic-Mac-VM")
    cmac_p.add_argument("--iso", default="/var/lib/kosmio/vms/classic-macos/MacOS922.iso", help="Pfad zum eigenen Classic Mac OS ISO (z. B. Mac OS 9.2.2 oder System 7.5.5)")
    cmac_p.add_argument("--rom", default="/var/lib/kosmio/vms/classic-macos/Quadra800.rom", help="Pfad zum Quadra-800-ROM (nur für setup-68k)")
    cmac_p.add_argument("--ram", type=int, default=512, help="RAM in MiB (Standard: 512 für PPC, 128 für 68k)")
    cmac_p.add_argument("--disk-gb", type=int, default=8, help="Virtuelle Festplatte in GiB (Standard: 8)")
    cmac_p.add_argument("--vm-dir", type=Path, default=None, help="Zielverzeichnis für Classic-Mac-VM-Dateien")

    # Windows
    win_p = sub.add_parser("windows", help="Windows-Subsystem (Wine-Staging / DXVK / VKD3D / Proton)")
    win_p.add_argument("action", choices=["init", "run", "bottles"])
    win_p.add_argument("--prefix", type=Path, default=None, help="Benutzerdefinierter WINEPREFIX-Pfad")
    win_p.add_argument("target", nargs="*", help=".exe/.msi und Argumente für run")

    # iOS / iDroid (Experimentell via qemu-system-aarch64)
    ios_p = sub.add_parser("ios", help="Experimentelles iOS / iDroid-Subsystem (qemu-system-aarch64 + VirGL)")
    ios_p.add_argument("action", choices=["status", "vm-setup", "launch"])
    ios_p.add_argument("--name", default="kosmio-idroid-arm64", help="Name der ARM64-QEMU-VM")
    ios_p.add_argument("--arm64-iso", default="/var/lib/kosmio/vms/ios/ubuntu-arm64.iso", help="Pfad zu einem ARM64-Linux-ISO (z. B. Ubuntu/Debian ARM64)")
    ios_p.add_argument("--ram", type=int, default=8192, help="RAM in MiB (Standard: 8192)")
    ios_p.add_argument("--cpus", type=int, default=4, help="Anzahl vCPUs (Standard: 4)")
    ios_p.add_argument("--disk-gb", type=int, default=48, help="Virtuelle Festplatte in GiB (Standard: 48)")
    ios_p.add_argument("--vm-dir", type=Path, default=None, help="Zielverzeichnis für ARM64-VM-Dateien")

    return parser


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioSubsystemsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Subsystems")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Multi-OS Subsystem-Zentrale (6 Welten)")
            win.set_default_size(880, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Multi-OS Subsysteme", subtitle="Android • macOS / OS X • Classic Mac OS • Windows (Wine & 3.11–Vista) • DOSBox • iOS"))
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Alle 6 Betriebssystem-Welten verwalten")
            rows_spec = [
                ("Android (Waydroid + GAPPS)", "LineageOS Multi-Window-Apps direkt auf Wayland", "Initialisieren", ["android", "init", "--gapps"]),
                ("macOS / OS X (Darling + KVM)", "Darwin CLI-Schicht & Q35/OVMF VM-Assistent", "Status", ["macos", "status"]),
                ("Classic Mac OS (System 7–9.2.2)", "PowerPC (mac99) & 68k (Quadra 800) QEMU-VM", "PPC einrichten", ["classic-mac", "setup-ppc"]),
                ("Windows Modern (Wine-Staging / VKD3D)", "64-Bit Wine-Prefix für .exe/.msi & DirectX 12", "Vorbereiten", ["windows", "init"]),
                ("iOS / iDroid ARM64 (Experimentell)", "qemu-system-aarch64 + EDK2 + VirGL 3D", "Status", ["ios", "status"]),
            ]
            for title, sub_t, btn_lbl, sub_args in rows_spec:
                r = Adw.ActionRow(title=title, subtitle=sub_t)
                b = Gtk.Button(label=btn_lbl, valign=Gtk.Align.CENTER)
                b.connect("clicked", lambda _b, _a=sub_args: self._run_sub(_a))
                r.add_suffix(b)
                grp.add(r)
            box.append(grp)

            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_wl = Gtk.Button(label="Windows 3.11–Vista 3D/DX10 Assistent öffnen")
            b_wl.add_css_class("suggested-action")
            b_wl.connect("clicked", lambda *_: self._launch("kosmio-winlegacy"))
            b_pt = Gtk.Button(label="GPU- & USB-Durchreichen-Assistent")
            b_pt.connect("clicked", lambda *_: self._launch("kosmio-passthrough"))
            b_rt = Gtk.Button(label="DOSBox & LucasArts Hub")
            b_rt.connect("clicked", lambda *_: self._launch("kosmio-retro"))
            for b in (b_wl, b_pt, b_rt):
                bar.append(b)
            box.append(bar)

            self.lbl = Gtk.Label(label="Bereit — wähle eine Betriebssystem-Welt.", xalign=0.0)
            box.append(self.lbl)
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _launch(self, tool: str) -> None:
            exe = shutil.which(tool)
            if exe:
                subprocess.Popen([exe, "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        def _run_sub(self, sub_args: list[str]) -> None:
            rc = main(sub_args)
            self.lbl.set_text(f"Aktion '{' '.join(sub_args)}' beendet (Exit {rc}).")

    return int(KosmioSubsystemsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.gui or (args.subsystem is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Subsystems] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status()
    if args.subsystem in (None, "status"):
        return cmd_status()
    if args.subsystem == "android":
        return handle_android(args)
    if args.subsystem == "macos":
        return handle_macos(args)
    if args.subsystem == "classic-mac":
        return handle_classic_mac(args)
    if args.subsystem == "windows":
        return handle_windows(args)
    if args.subsystem == "ios":
        return handle_ios(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

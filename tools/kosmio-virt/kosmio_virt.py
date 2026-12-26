#!/usr/bin/env python3
"""
Kosmio OS Virtualization & Guest Tools Manager (kosmio-virt)

Erkennt automatisch den aktiven Hypervisor via `systemd-detect-virt` und
aktiviert genau die passenden Gast-Dienste für:
  - VMware      : open-vm-tools (vmtoolsd, vmware-vmblock-fuse)
  - QEMU / KVM  : qemu-guest-agent, spice-vdagentd (VirtIO-GPU / SPICE)
  - VirtualBox  : virtualbox-guest-utils (vboxservice, vboxsf)
  - Hyper-V     : hyperv (hv_kvp_daemon, hv_vss_daemon, hv_fcopy_daemon, hyperv_drm)
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

VM_COSMIC_ENV_FILE = Path("/run/kosmio-vm-cosmic.env")
ETC_ENVIRONMENT_FILE = Path("/etc/environment")
VM_ENV_BEGIN = "# BEGIN KOSMIO-VM-COSMIC"
VM_ENV_END = "# END KOSMIO-VM-COSMIC"


def sync_etc_environment(env_lines: list[str] | None, target_file: Path = ETC_ENVIRONMENT_FILE) -> None:
    """Spiegelt VM-Grafik-Variablen in /etc/environment für PAM/greetd (oder entfernt sie auf Bare Metal)."""
    try:
        existing = target_file.read_text(encoding="utf-8", errors="ignore").splitlines() if target_file.exists() else []
        cleaned: list[str] = []
        skip = False
        for ln in existing:
            if ln.strip() == VM_ENV_BEGIN:
                skip = True
                continue
            if ln.strip() == VM_ENV_END:
                skip = False
                continue
            if not skip:
                cleaned.append(ln)
        if env_lines:
            cleaned.extend([VM_ENV_BEGIN, *env_lines, VM_ENV_END])
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text("\n".join(cleaned).rstrip() + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"  -> Hinweis: Konnte {target_file} nicht aktualisieren ({exc})")

HYPERVISOR_MAP: dict[str, dict[str, object]] = {
    "vmware": {
        "label": "VMware (Workstation / Player / ESXi)",
        "services": ["vmtoolsd.service", "vmware-vmblock-fuse.service"],
        "modules": ["vmwgfx", "vmw_balloon", "vmw_vmci"],
    },
    "kvm": {
        "label": "KVM / QEMU (Hardware-beschleunigt)",
        "services": ["qemu-guest-agent.service", "spice-vdagentd.service"],
        "modules": ["virtio_gpu", "virtio_balloon", "virtio_console"],
    },
    "qemu": {
        "label": "QEMU",
        "services": ["qemu-guest-agent.service", "spice-vdagentd.service"],
        "modules": ["virtio_gpu", "virtio_console"],
    },
    "oracle": {
        "label": "Oracle VirtualBox",
        "services": ["vboxservice.service"],
        "modules": ["vboxguest", "vboxsf", "vboxvideo"],
    },
    "microsoft": {
        "label": "Microsoft Hyper-V",
        "services": ["hv_kvp_daemon.service", "hv_vss_daemon.service", "hv_fcopy_daemon.service"],
        "modules": ["hyperv_drm", "hv_vmbus", "hv_utils"],
    },
}


def detect_hypervisor() -> str:
    if shutil.which("systemd-detect-virt"):
        proc = subprocess.run(
            ["systemd-detect-virt", "--vm"],
            capture_output=True,
            text=True,
            check=False,
        )
        virt = proc.stdout.strip().lower()
        if virt and virt != "none":
            return virt
    return "none"


def cmd_status() -> int:
    hv = detect_hypervisor()
    info = HYPERVISOR_MAP.get(hv)
    print("=== Kosmio OS Virtualisierungs- & Gast-Tools Status ===")
    if info:
        print(f"Erkannter Hypervisor: {info['label']} ({hv})")
    else:
        print("Erkannter Hypervisor: Bare Metal (kein Hypervisor erkannt)")

    print("\nUnterstützte Gast-Tools:")
    checks = [
        ("VMware", "vmtoolsd"),
        ("QEMU / KVM (Guest Agent)", "qemu-ga"),
        ("QEMU / KVM (SPICE)", "spice-vdagent"),
        ("VirtualBox", "VBoxService"),
        ("Hyper-V", "hv_kvp_daemon"),
        ("KVM / QEMU (Host)", "qemu-system-x86_64"),
    ]
    for label, binary in checks:
        state = f"Installiert ({shutil.which(binary)})" if shutil.which(binary) else "Vorbereitet (im ISO-Manifest)"
        print(f"  - {label:<26} {state}")
    return 0


def cmd_auto_start(dry_run: bool, force_hv: str | None) -> int:
    hv = (force_hv or detect_hypervisor()).lower()
    if hv not in HYPERVISOR_MAP:
        print(f"[Virt] Umgebung '{hv}' -> Bare Metal oder nicht-VM, keine Gast-Daemons erforderlich.")
        if not dry_run:
            sync_etc_environment(None)
        return 0

    info = HYPERVISOR_MAP[hv]
    print(f"[Virt] Hypervisor erkannt: {info['label']} ({hv})")
    for mod in info["modules"]:  # type: ignore[attr-defined]
        print(f"  -> modprobe {mod}")
        if not dry_run and shutil.which("modprobe"):
            subprocess.run(["modprobe", str(mod)], check=False)

    for svc in info["services"]:  # type: ignore[attr-defined]
        print(f"  -> systemctl start --no-block {svc}")
        if not dry_run and shutil.which("systemctl"):
            # --no-block verhindert systemd-Deadlock mit Before=cosmic-greeter.service!
            subprocess.run(["systemctl", "start", "--no-block", str(svc)], check=False)

    # COSMIC Wayland / Smithay / Iced VM-Rendering-Kompatibilität (verhindert schwarzen Bildschirm in VMware/VBox/Hyper-V/QEMU)
    drm_drivers: set[str] = set()
    drm_root = Path("/sys/class/drm")
    if drm_root.exists():
        for drv_link in drm_root.glob("card*/device/driver"):
            try:
                drm_drivers.add(drv_link.resolve().name)
            except OSError:
                pass
    env_lines = [
        "ICED_BACKEND=tiny-skia",
        "WGPU_BACKEND=gl",
        "WLR_NO_HARDWARE_CURSORS=1",
        "COSMIC_DATA_CONTROL_ENABLED=1",
    ]
    needs_sw = (
        not Path("/dev/dri/renderD128").exists()
        or hv in ("microsoft", "oracle")
        or bool(drm_drivers & {"hyperv_drm", "qxl", "bochs", "bochs-drm", "vboxvideo"})
    )
    if needs_sw:
        env_lines.extend(["LIBGL_ALWAYS_SOFTWARE=1", "GALLIUM_DRIVER=llvmpipe"])
    print(f"  -> Schreibe VM-COSMIC-Grafikumgebung nach {VM_COSMIC_ENV_FILE}: {', '.join(env_lines)}")
    if not dry_run:
        env_payload = "\n".join(env_lines) + "\n"
        for target_env in (VM_COSMIC_ENV_FILE, Path("/etc/environment.d/60-kosmio-vm-cosmic.conf")):
            try:
                target_env.parent.mkdir(parents=True, exist_ok=True)
                target_env.write_text(env_payload, encoding="utf-8")
            except OSError as exc:
                print(f"  -> Hinweis: Konnte {target_env} nicht schreiben ({exc})")
        # PAM/greetd liest /etc/environment (wichtig für cosmic-greeter auf installierten VMs!)
        sync_etc_environment(env_lines)

    print(f"[Virt] Gast-Tools für {info['label']} erfolgreich aktiviert.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-virt",
        description="Kosmio OS Virtualization & Guest Tools Manager (VMware, QEMU, VirtualBox, Hyper-V, KVM)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Erkannten Hypervisor & installierte Gast-Tools anzeigen")
    sub.add_parser("detect", help="Alias für status: aktiven Hypervisor erkennen")

    as_p = sub.add_parser("auto-start", help="Passende Gast-Tools für erkannten Hypervisor starten")
    as_p.add_argument(
        "--hypervisor",
        choices=sorted(HYPERVISOR_MAP.keys()),
        default=None,
        help="Hypervisor manuell überschreiben (z. B. für Tests)",
    )

    args = parser.parse_args(argv)
    if args.command in ("status", "detect"):
        return cmd_status()
    if args.command == "auto-start":
        return cmd_auto_start(args.dry_run, args.hypervisor)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Automated Third-Party Notices Generator (kosmio-notices)

Hält die Third-Party Notices für den grafischen About-Dialog jederzeit aktuell:
- Auf einem laufenden Kosmio-/Arch-System:
  1. Liest live alle installierten Arch-Pakete via `pacman -Qi` inkl. Lizenztexten aus `/usr/share/licenses/<pkg>/`
  2. Liest live alle installierten Flatpak-Apps via `flatpak list --app`
- Im ISO-Build- & Repo-Modus:
  1. Kombiniert alle kuratierten Kernkomponenten (Kernel, COSMIC, Vivaldi, Steam/Proton,
     GPU/WLAN-Treiber, UEFI Secure Boot, Virtualisierungs-Tools, Docker Desktop, Flatpak, Subsysteme)
  2. Nutzt exakte Paketversionen aus `/usr/share/kosmio/build-package-snapshot.json` (falls vorhanden)
     oder `archiso/packages.x86_64`
- Wird automatisch ausgeführt durch:
  - Pacman-Hook `99-kosmio-notices.hook` (nach jedem Install/Upgrade/Remove)
  - Systemd Path-Unit `kosmio-notices-sync.path` (bei Flatpak-/Docker-Desktop-Änderungen)
  - `kosmio-release ship` (bei jedem FixShipping / Milestone-Release)
  - `kosmio-upgrade` (in jedem neuen A/B-Upgrade-Slot)
  - `docker/build-iso.sh` (nach dem Build-Time-Paket-Snapshot)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

CORE_COMPONENTS: list[dict[str, str]] = [
    {
        "name": "Linux Kernel (Arch Mainline)",
        "category": "Kernel & Basis",
        "license": "GPL-2.0-only",
        "url": "https://www.kernel.org/",
        "notice": "Linux kernel contributors; distributed under GNU General Public License v2.0.",
    },
    {
        "name": "Arch Linux Base, Pacman & Archiso",
        "category": "Kernel & Basis",
        "license": "GPL-2.0-or-later",
        "url": "https://archlinux.org/",
        "notice": "Arch Linux Developers, Pacman & Archiso teams.",
    },
    {
        "name": "COSMIC Desktop Environment & COSMIC Store (System76)",
        "category": "Desktop (Wayland)",
        "license": "GPL-3.0-only / MPL-2.0",
        "url": "https://github.com/pop-os/cosmic-epoch",
        "notice": "Copyright System76, Inc. and COSMIC contributors (Wayland compositor, panel, files, settings, store).",
    },
    {
        "name": "PipeWire, WirePlumber, BlueZ (OBEX), Blueman & Hi-Res/LE Audio (LDAC, aptX, LC3)",
        "category": "Audio & Konnektivität",
        "license": "MIT / GPL-2.0-or-later / GPL-3.0-or-later / Apache-2.0 / LGPL-2.1-or-later",
        "url": "https://pipewire.org/",
        "notice": "PipeWire, WirePlumber, BlueZ/OBEX, Blueman, libldac, libfreeaptx, and liblc3 Bluetooth LE Audio contributors.",
    },
    {
        "name": "Vivaldi Browser & FFmpeg Codecs (nur lokale Full-ISO / optional via kosmio-store)",
        "category": "Anwendungen",
        "license": "Proprietary (Vivaldi EULA) + Chromium BSD-3-Clause",
        "url": "https://vivaldi.com/",
        "notice": "Copyright Vivaldi Technologies AS. Excluded from redistributable Slim ISOs; installable on demand via kosmio-store.",
    },
    {
        "name": "Mozilla Firefox (Open-Source Standardbrowser der redistribuierbaren Slim-ISO)",
        "category": "Anwendungen",
        "license": "MPL-2.0",
        "url": "https://www.mozilla.org/firefox/",
        "notice": "Mozilla Foundation & Contributors — open-source web browser pre-installed in redistributable Kosmio OS Slim ISOs.",
    },
    {
        "name": "GirAncora v1.23.0 (Kreisförmiger Programmstarter mit Kosmio-Oberflächen-Sync)",
        "category": "Kosmio OS & Partner-Apps",
        "license": "MIT",
        "url": "https://github.com/itmkoeln/GirAncora-Releases",
        "notice": "Copyright © 2026 Thomas Müller (itm). Pre-installed circular launcher (Avalonia/.NET) visually synced to the active Kosmio OS desktop theme.",
    },
    {
        "name": "LuxoraView v1.33.0 (Moderner Foto-, RAW-, PSD- & Affinity-Viewer)",
        "category": "Kosmio OS & Partner-Apps",
        "license": "MIT",
        "url": "https://github.com/itmkoeln/LuxoraView-Linux",
        "notice": "Copyright © 2026 Thomas Müller (itm). Pre-installed fast photo viewer (Avalonia/.NET) supporting JPEG, PNG, WebP, AVIF, HEIC, JXL, RAW, PSD & Affinity.",
    },
    {
        "name": "RustDesk Remote Desktop",
        "category": "Anwendungen",
        "license": "AGPL-3.0-only",
        "url": "https://rustdesk.com/",
        "notice": "RustDesk open-source remote desktop client and server with Wayland/PipeWire screen sharing.",
    },
    {
        "name": "LibreOffice Fresh & Hunspell Dictionaries",
        "category": "Anwendungen",
        "license": "MPL-2.0 / LGPL-3.0-or-later",
        "url": "https://www.libreoffice.org/",
        "notice": "The Document Foundation — complete office suite (Writer, Calc, Impress, Draw, Base, Math) with German & English spellchecking.",
    },
    {
        "name": "Bitwarden Desktop Password Manager",
        "category": "Sicherheit & Anwendungen",
        "license": "GPL-3.0-only",
        "url": "https://bitwarden.com/",
        "notice": "Bitwarden, Inc. — open-source cross-platform password manager and encrypted vault.",
    },
    {
        "name": "VeraCrypt Volume Encryption & Storage Filesystems (NTFS3, NTFS-3G, FAT32/mtools, exFAT, OpenReFS)",
        "category": "Dateisysteme & Verschlüsselung",
        "license": "Apache-2.0 / TrueCrypt-3.0 / GPL-2.0-or-later",
        "url": "https://veracrypt.fr/",
        "notice": "IDRIX (VeraCrypt), Paragon/Linux ntfs3, Tuxera ntfs-3g, dosfstools/mtools, Samsung exfatprogs, and OpenReFS (refs-fuse) contributors.",
    },
    {
        "name": "qpwgraph & PipeWire Virtual Audio Cable Routing",
        "category": "Audio & Konnektivität",
        "license": "GPL-2.0-or-later / MIT",
        "url": "https://gitlab.freedesktop.org/rncbc/qpwgraph",
        "notice": "Rui Nuno Capela (qpwgraph) and PipeWire contributors for zero-latency virtual audio cable & graph routing.",
    },
    {
        "name": "MailCraft (Rust Email, Calendar & Contacts Client)",
        "category": "Anwendungen",
        "license": "MIT OR Apache-2.0",
        "url": "https://github.com/UCS-Care-Group/mailcraft",
        "notice": "UCS Care Group / MailCraft contributors — local-first Rust email, calendar, and contacts client supporting IMAP, SMTP, JMAP, and Microsoft 365.",
    },
    {
        "name": "Developer Workstation Stack (Zed, Code - OSS, Neovim, Rust, Node.js/pnpm, Go, uv, GitHub CLI, Lazygit)",
        "category": "Entwicklung",
        "license": "GPL-3.0 / Apache-2.0 / MIT / BSD-3-Clause",
        "url": "https://zed.dev/",
        "notice": "Zed Industries, Code - OSS, Neovim, Rust Foundation, OpenJS Foundation, Go Authors, Astral (uv), GitHub CLI, and Lazygit contributors.",
    },
    {
        "name": "Creative & Media Studio (OBS Studio, GIMP, Inkscape, Kdenlive, FFmpeg, Audacity, Blender, Krita)",
        "category": "Kreativ & Medien",
        "license": "GPL-2.0-or-later / GPL-3.0-or-later / LGPL-2.1-or-later",
        "url": "https://obsproject.com/",
        "notice": "OBS Project, GIMP, Inkscape, KDE Kdenlive & Krita, FFmpeg, Audacity, and Blender Foundation contributors.",
    },
    {
        "name": "Remmina, FreeRDP, libvncserver & TigerVNC (RDP & VNC Clients)",
        "category": "Remote Desktop",
        "license": "GPL-2.0-or-later / Apache-2.0",
        "url": "https://remmina.org/",
        "notice": "Remmina multi-protocol remote desktop client, FreeRDP (RDP), libvncserver, and TigerVNC (VNC).",
    },
    {
        "name": "Steam Client, Valve Proton, Gamescope, GameMode & MangoHud",
        "category": "Gaming & Kompatibilität",
        "license": "Proprietary (Steam Subscriber Agreement) / BSD-3-Clause / MIT / LGPL-2.1",
        "url": "https://store.steampowered.com/",
        "notice": "Copyright Valve Corporation, Feral Interactive (GameMode), and MangoHud contributors.",
    },
    {
        "name": "DOSBox, ScummVM (SCUMM & GrimE), Lutris & FluidSynth (LucasArts & Retro-Gaming)",
        "category": "Gaming & Kompatibilität",
        "license": "GPL-2.0-or-later / GPL-3.0-only / LGPL-2.1-or-later / MIT",
        "url": "https://www.scummvm.org/",
        "notice": "DOSBox Team, ScummVM Team (SCUMM & GrimE engines for LucasArts classics), Lutris Open Gaming Platform, and FluidSynth/FluidR3 SoundFont contributors.",
    },
    {
        "name": "NVIDIA Linux Graphics Driver (nvdriver / nvidia-open)",
        "category": "Grafiktreiber",
        "license": "Dual MIT/GPLv2 (Kernel Open Modules) & NVIDIA Proprietary (Userspace)",
        "url": "https://www.nvidia.com/",
        "notice": "Copyright NVIDIA Corporation.",
    },
    {
        "name": "Mesa 3D Graphics Library (Intel ANV/Iris & AMD RADV/RadeonSI)",
        "category": "Grafiktreiber",
        "license": "MIT",
        "url": "https://www.mesa3d.org/",
        "notice": "Copyright Mesa 3D Graphics Library contributors, Intel Corporation, and AMD.",
    },
    {
        "name": "Linux Firmware (Intel iwlwifi, AMD/MediaTek mt792x, Qualcomm ath10k/11k/12k)",
        "category": "WLAN & Firmware",
        "license": "Redistributable Binary Firmware Licenses (WHENCE)",
        "url": "https://git.kernel.org/pub/scm/linux/kernel/git/firmware/linux-firmware.git",
        "notice": "Includes redistributable 802.11n-be WLAN firmware from Intel, AMD/MediaTek, and Qualcomm Atheros.",
    },
    {
        "name": "NetworkManager, iwd & wireless-regdb",
        "category": "WLAN & Firmware",
        "license": "GPL-2.0-or-later / LGPL-2.1-or-later / ISC",
        "url": "https://networkmanager.dev/",
        "notice": "NetworkManager, Intel iwd, and Linux wireless regulatory database contributors.",
    },
    {
        "name": "ModemManager, libqmi, libmbim, libqrtr-glib, usb_modeswitch & Mobile Broadband APN DB (4G/5G WWAN)",
        "category": "WLAN & Mobilfunk (4G/5G)",
        "license": "GPL-2.0-or-later / LGPL-2.1-or-later / CC0-1.0",
        "url": "https://www.freedesktop.org/wiki/Software/ModemManager/",
        "notice": "FreeDesktop ModemManager, QMI/MBIM/QRTR 4G/5G modem stacks, usb_modeswitch, and GNOME mobile-broadband-provider-info contributors.",
    },
    {
        "name": "WireGuard, wireguard-tools & libqrencode (VPN Client)",
        "category": "System & Sicherheit",
        "license": "GPL-2.0-only / LGPL-2.1-or-later",
        "url": "https://www.wireguard.com/",
        "notice": "Jason A. Donenfeld and WireGuard contributors (in-kernel VPN & wireguard-tools), plus Kentaro Fukuchi (qrencode).",
    },
    {
        "name": "Plymouth Graphical Boot Splash",
        "category": "Bootscreen & UI",
        "license": "GPL-2.0-or-later",
        "url": "https://www.freedesktop.org/wiki/Software/Plymouth/",
        "notice": "Copyright Red Hat, Inc. and freedesktop.org contributors.",
    },
    {
        "name": "GTK4, Libadwaita & PyGObject",
        "category": "Bootscreen & UI",
        "license": "LGPL-2.1-or-later",
        "url": "https://www.gtk.org/",
        "notice": "The GTK Team and GNOME Project (powers Kosmio About Dialog & Guided Graphical Installer).",
    },
    {
        "name": "Kosmio Profi-Font-Sammlung (Noto, Inter, Carlito/Caladea, Croscore, JetBrains/Fira/Cascadia Nerd, Ubuntu, Roboto, IBM Plex, Font Awesome, Terminus)",
        "category": "Bootscreen & UI",
        "license": "OFL-1.1 / Apache-2.0 / UFL-1.0 / MIT",
        "url": "https://fonts.google.com/",
        "notice": "Open-source Office metric-compatible, UI, Developer Nerd Fonts, and international Unicode typefaces.",
    },
    {
        "name": "Waydroid, LXC, libgbinder/python-gbinder & LineageOS Android Images (Android Subsystem)",
        "category": "Subsysteme",
        "license": "GPL-3.0-only / LGPL-2.1-or-later / BSD-3-Clause / Apache-2.0",
        "url": "https://waydro.id/",
        "notice": "Waydroid container-based Android subsystem, SailfishOS libgbinder/libglibutil, and LineageOS x86_64 pre-seeded system/vendor images.",
    },
    {
        "name": "Chaotic-AUR Binary Packaging Infrastructure",
        "category": "Kernel & Basis",
        "license": "GPL-3.0-only",
        "url": "https://aur.chaotic.cx/",
        "notice": "Chaotic-AUR automated prebuilt binary packages for Arch Linux (Waydroid & Darling integration).",
    },
    {
        "name": "Darling (macOS Compatibility Layer)",
        "category": "Subsysteme",
        "license": "GPL-3.0-only / APSL-2.0 (Darwin components)",
        "url": "https://www.darlinghq.org/",
        "notice": "Darling HQ contributors; includes Apple Public Source License 2.0 Darwin components.",
    },
    {
        "name": "QEMU / KVM / Libvirt / EDK2 OVMF & AArch64 / swtpm",
        "category": "Subsysteme & Virtualisierung",
        "license": "GPL-2.0-only / LGPL-2.1-or-later / BSD-2-Clause-Patent",
        "url": "https://www.qemu.org/",
        "notice": "QEMU (x86_64, ppc, m68k & aarch64), OpenBIOS, Libvirt, swtpm, and TianoCore EDK2 OVMF/AAVMF contributors. Users supply their own lawful macOS/Classic Mac OS/iOS media.",
    },
    {
        "name": "OpenBIOS & QEMU PowerPC/m68k (Classic Mac OS Subsystem)",
        "category": "Subsysteme",
        "license": "GPL-2.0-only",
        "url": "https://www.openfirmware.info/OpenBIOS",
        "notice": "OpenBIOS IEEE 1275 Open Firmware and QEMU Mac99 (PowerPC) / Quadra 800 (m68k) emulation for Classic Mac OS (System 7.1–Mac OS 9.2.2).",
    },
    {
        "name": "cryptsetup (LUKS2) & tpm2-tss (Hardware Disk Encryption)",
        "category": "Sicherheit",
        "license": "GPL-2.0-or-later / BSD-2-Clause",
        "url": "https://gitlab.com/cryptsetup/cryptsetup",
        "notice": "LUKS2 Argon2id full-disk encryption and TCG TPM2 Software Stack (systemd-cryptenroll auto-unlock).",
    },
    {
        "name": "Snapper & firewalld (Btrfs-Zeitreise & Privacy-Center)",
        "category": "Sicherheit",
        "license": "GPL-2.0-only / GPL-2.0-or-later",
        "url": "http://snapper.io/",
        "notice": "SUSE Snapper Btrfs snapshot manager and firewalld dynamic firewall daemon.",
    },
    {
        "name": "bolt (Thunderbolt 3/4 & USB4 Device Manager), udisks2, ntfs-3g & os-prober",
        "category": "Hardware & Dual-Boot",
        "license": "LGPL-2.1-or-later / GPL-2.0-or-later",
        "url": "https://gitlab.freedesktop.org/bolt/bolt",
        "notice": "freedesktop.org bolt Thunderbolt/USB4 daemon, UDisks2, Tuxera NTFS-3G, and Debian os-prober for multi-OS coexistence.",
    },
    {
        "name": "Discord Desktop Client",
        "category": "Kommunikation",
        "license": "Proprietary (Discord Terms of Service)",
        "url": "https://discord.com/",
        "notice": "Copyright Discord Inc. Redistributed via Arch Linux extra repository.",
    },
    {
        "name": "Intel oneVPL (vpl-gpu-rt/libvpl), SVT-AV1, dav1d, AOM & V4L2/PipeWire HDMI Capture",
        "category": "Medien & Streaming",
        "license": "MIT / BSD-3-Clause-Clear / LGPL-2.1-or-later",
        "url": "https://obsproject.com/",
        "notice": "Hardware AV1 & New NVENC encoding libraries for Intel Arc/Core Ultra, AMD RDNA 3/4, NVIDIA RTX 20–50, plus Video4Linux2/UVC HDMI capture support.",
    },
    {
        "name": "iDroid (tiann/iDroid — Experimental iOS ARM64 Compatibility Layer)",
        "category": "Subsysteme",
        "license": "GPL-3.0-only / Apache-2.0",
        "url": "https://github.com/tiann/iDroid",
        "notice": "Tian Weishu & iDroid contributors (ikernel XNU syscall translation & Metal-to-Vulkan integration via experimental qemu-system-aarch64 VM).",
    },
    {
        "name": "Wine-Staging, Wine-Mono, Wine-Gecko, DXVK, VKD3D & Winetricks (Windows Subsystem)",
        "category": "Subsysteme",
        "license": "LGPL-2.1-or-later / MIT / MPL-2.0 / Zlib",
        "url": "https://www.winehq.org/",
        "notice": "WineHQ (including offline Wine-Mono .NET & Wine-Gecko HTML engines), DXVK, VKD3D, and Winetricks contributors.",
    },
    {
        "name": "VMware open-vm-tools & gtkmm3",
        "category": "Virtualisierung",
        "license": "GPL-2.0-only / LGPL-2.1-only",
        "url": "https://github.com/vmware/open-vm-tools",
        "notice": "VMware open-vm-tools guest agents for clipboard, resolution, shared folders, and time sync.",
    },
    {
        "name": "QEMU Guest Agent & SPICE vdagent",
        "category": "Virtualisierung",
        "license": "GPL-2.0-only / GPL-3.0-or-later",
        "url": "https://www.spice-space.org/",
        "notice": "QEMU Guest Agent and SPICE vdagent contributors for KVM/QEMU virtual machines.",
    },
    {
        "name": "Oracle VirtualBox Guest Utilities (virtualbox-guest-utils)",
        "category": "Virtualisierung",
        "license": "GPL-3.0-only / CDDL",
        "url": "https://www.virtualbox.org/",
        "notice": "Oracle Corporation and VirtualBox open-source guest utilities contributors.",
    },
    {
        "name": "Microsoft Hyper-V Linux Integration Services (hyperv)",
        "category": "Virtualisierung",
        "license": "GPL-2.0-only",
        "url": "https://www.kernel.org/",
        "notice": "Linux Hyper-V hv_kvp_daemon, hv_vss_daemon, hv_fcopy_daemon, and hyperv_drm contributors.",
    },
    {
        "name": "Docker Engine, Docker Compose, Docker Buildx & Docker Desktop",
        "category": "Container & Apps",
        "license": "Apache-2.0 (Engine/Compose/Buildx) / Docker Subscription Service Agreement (Desktop)",
        "url": "https://www.docker.com/products/docker-desktop/",
        "notice": "Docker Inc. and Moby Project contributors. Includes pass & gnome-keyring credential integration.",
    },
    {
        "name": "Flatpak & Flathub",
        "category": "Container & Apps",
        "license": "LGPL-2.1-or-later",
        "url": "https://flatpak.org/",
        "notice": "Flatpak and freedesktop.org sandboxed desktop application ecosystem with Flathub repository.",
    },
    {
        "name": "Snap & snapd (Canonical) + AppArmor",
        "category": "Container & Apps",
        "license": "GPL-3.0-only / GPL-2.0-only",
        "url": "https://snapcraft.io/",
        "notice": "Canonical Ltd. snapd universal Linux package manager and AppArmor confinement.",
    },
    {
        "name": "Debian dpkg, RPM Tools, Podman & Distrobox (.deb & .rpm Support)",
        "category": "Container & Apps",
        "license": "GPL-2.0-or-later / GPL-3.0-only / Apache-2.0",
        "url": "https://distrobox.it/",
        "notice": "Enables native conversion and containerized installation of .deb (Debian/Ubuntu) and .rpm (Fedora/openSUSE/RHEL) packages on Kosmio OS.",
    },
    {
        "name": "sbctl, sbsigntools, mokutil, efitools & OpenSSL (UEFI Secure Boot)",
        "category": "System & Sicherheit",
        "license": "MIT / GPL-3.0-only / Apache-2.0",
        "url": "https://github.com/Foxboron/sbctl",
        "notice": "UEFI Secure Boot key management, kernel/bootloader signing, MOK enrollment, and OpenSSL.",
    },
    {
        "name": "Yubico pam-u2f, libfido2, yubikey-manager, pcsc-lite & CCID (Hardware-Sicherheit)",
        "category": "System & Sicherheit",
        "license": "BSD-2-Clause / LGPL-2.1-or-later",
        "url": "https://developers.yubico.com/",
        "notice": "FIDO2/U2F hardware authentication for PAM login/sudo, LUKS2 FIDO2 unlock (systemd-cryptenroll), and PC/SC smartcards.",
    },
    {
        "name": "Restic, BorgBackup & Rclone (Verschlüsseltes Backup-Center)",
        "category": "System & Sicherheit",
        "license": "BSD-2-Clause / BSD-3-Clause / MIT",
        "url": "https://restic.net/",
        "notice": "Encrypted, deduplicated backups to USB, NAS (SMB/NFS/SFTP), and cloud storage providers.",
    },
    {
        "name": "Ardour, Carla, Calf, LSP-Plugins, Yabridge & realtime-privileges (Pro-Audio / DAW)",
        "category": "Medien & Audio",
        "license": "GPL-2.0-or-later / LGPL-3.0-or-later",
        "url": "https://ardour.org/",
        "notice": "Low-latency PipeWire/JACK digital audio workstation, LV2/VST plugin hosts, and Windows VST2/VST3/CLAP bridge.",
    },
    {
        "name": "Heroic Games Launcher, RetroArch/Libretro, Sunshine, Moonlight-Qt & OpenXR (WiVRn / ALVR)",
        "category": "Gaming & VR",
        "license": "GPL-3.0-only / Apache-2.0",
        "url": "https://heroicgameslauncher.com/",
        "notice": "Epic/GOG/Amazon launcher, multi-system libretro emulation, ultra-low-latency AV1/NVENC game streaming, and wireless PCVR/OpenXR.",
    },
    {
        "name": "Ollama & Open WebUI (Lokale Offline KI-Suite)",
        "category": "KI & Entwicklung",
        "license": "MIT",
        "url": "https://ollama.com/",
        "notice": "Local LLM inference runtime (CUDA/ROCm/Vulkan/CPU) and Open WebUI self-hosted chat interface.",
    },
    {
        "name": "OpenPrinting CUPS, cups-browsed, Avahi mDNS, SANE & sane-airscan (AirPrint / AirScan)",
        "category": "Hardware & Peripherie",
        "license": "Apache-2.0 / LGPL-2.1-or-later / GPL-2.0-or-later",
        "url": "https://openprinting.github.io/cups/",
        "notice": "Driverless IPP Everywhere / AirPrint printing, zero-conf mDNS discovery, and eSCL/WSD scanning.",
    },
    {
        "name": "power-profiles-daemon, UPower, colord, wlsunset, smartmontools, nvme-cli & lm_sensors",
        "category": "System & Hardware",
        "license": "GPL-2.0-or-later / GPL-3.0-only / MIT",
        "url": "https://gitlab.freedesktop.org/upower/power-profiles-daemon",
        "notice": "Laptop power profiles, battery charge limits, ICC color calibration, Wayland night light, and NVMe/SMART hardware diagnostics.",
    },
    {
        "name": "Tailscale, ZeroTier One, USBGuard & ClamAV (Mesh-VPN & Schutzschild)",
        "category": "Netzwerk & Sicherheit",
        "license": "BSD-3-Clause / BSL-1.1 / GPL-2.0-or-later",
        "url": "https://tailscale.com/",
        "notice": "Zero-config WireGuard mesh VPN, virtual Ethernet overlay, BadUSB authorization daemon, and on-demand antivirus scanner.",
    },
    {
        "name": "LocalSend & KDE Connect (AirDrop- & Smartphone-Brücke)",
        "category": "Konnektivität & Teilen",
        "license": "Apache-2.0 / GPL-2.0-or-later",
        "url": "https://localsend.org/",
        "notice": "Cross-platform local LAN file transfer (AirDrop alternative) and Android/iOS desktop integration.",
    },
    {
        "name": "Tesseract OCR (DE/EN), PDF Arranger, Evince, grim, slurp & wl-clipboard",
        "category": "Produktivität & PDF",
        "license": "Apache-2.0 / GPL-3.0-only / GPL-2.0-or-later / MIT",
        "url": "https://github.com/tesseract-ocr/tesseract",
        "notice": "Offline optical character recognition for Wayland screenshot text extraction plus PDF editing and viewing tools.",
    },
    {
        "name": "LVFS fwupd (Hardware Firmware Updates) & Kosmio Update-Notifier",
        "category": "System & Firmware",
        "license": "LGPL-2.1-or-later",
        "url": "https://fwupd.org/",
        "notice": "Linux Vendor Firmware Service daemon for BIOS/UEFI, Thunderbolt docks, NVMe drives, and YubiKeys.",
    },
    {
        "name": "OpenRGB, Piper, libratbag & Solaar (Eingabe- & Gaming-Peripherie)",
        "category": "Hardware & Peripherie",
        "license": "GPL-2.0-only / MIT",
        "url": "https://openrgb.org/",
        "notice": "Open-source RGB lighting control, gaming mouse configuration daemon, and Logitech Unifying/Bolt device manager.",
    },
    {
        "name": "cliphist, mpv, VLC & yt-dlp (Wayland Clipboard & Hi-Res Media Suite)",
        "category": "Medien & Komfort",
        "license": "BSD-3-Clause / GPL-2.0-or-later / Unlicense",
        "url": "https://mpv.io/",
        "notice": "Wayland clipboard history manager and hardware-accelerated Vulkan/AV1/VAAPI/NVDEC media players.",
    },
    {
        "name": "Firejail, Cage & Flatseal (App-Sandboxing & Wayland Kiosk-Modus)",
        "category": "System & Sicherheit",
        "license": "GPL-2.0-only / MIT / GPL-3.0-or-later",
        "url": "https://firejail.wordpress.com/",
        "notice": "Linux namespace/seccomp application sandboxing, single-app Wayland kiosk compositor, and Flatpak permission manager.",
    },
    {
        "name": "zram-generator, EarlyOOM, 7-Zip, UnRAR, btop, Baobab & Meld",
        "category": "System & Performance",
        "license": "MIT / LGPL-2.1-or-later / GPL-2.0-or-later / Apache-2.0",
        "url": "https://github.com/systemd/zram-generator",
        "notice": "zstd compressed ZRAM swap, anti-freeze EarlyOOM daemon, archive extractors, disk analyzer, and visual diff tools.",
    },
    {
        "name": "HandBrake, MKVToolNix, MediaInfo, Xournal++ & Calibre",
        "category": "Medien & Produktivität",
        "license": "GPL-2.0-only / GPL-3.0-only / BSD-2-Clause",
        "url": "https://handbrake.fr/",
        "notice": "Hardware-accelerated AV1/NVENC/QSV video transcoding, Matroska mastering, PDF handwriting annotation, and e-book management.",
    },
    {
        "name": "keyd & GNOME Orca (Input-Ergonomie & Barrierefreiheit)",
        "category": "Barrierefreiheit & Eingabe",
        "license": "MIT / LGPL-2.1-or-later",
        "url": "https://github.com/rvaiya/keyd",
        "notice": "System-wide hardware keyboard remapping daemon and AT-SPI Wayland screen reader.",
    },
    {
        "name": "noise-suppression-for-voice (RNNoise LADSPA KI-Mikrofon-Filter)",
        "category": "Medien & Audio",
        "license": "GPL-3.0-only / BSD-3-Clause",
        "url": "https://github.com/werman/noise-suppression-for-voice",
        "notice": "Real-time neural network voice noise suppression (Xiph RNNoise) integrated via PipeWire filter-chain.",
    },
    {
        "name": "AntiMicroX, libwacom & evtest (Controller-, DualSense- & Grafiktablett-Hub)",
        "category": "Gaming & Eingabe",
        "license": "GPL-3.0-only / MIT / GPL-2.0-or-later",
        "url": "https://github.com/AntiMicroX/antimicrox",
        "notice": "Gamepad keyboard/mouse remapping, Wacom/pen tablet database (libwacom), and Linux evdev diagnostics.",
    },
    {
        "name": "GParted & GNOME Disks / gnome-disk-utility (Laufwerks- & Partitions-Werkstatt)",
        "category": "System & Speicher",
        "license": "GPL-2.0-or-later",
        "url": "https://gparted.org/",
        "notice": "Graphical partition editor, SMART/benchmark manager, and disk image utilities.",
    },
    {
        "name": "Darktable, mat2 & ExifTool (RAW-Foto-Studio & Privacy-Metadaten-Cleaner)",
        "category": "Kreativ-Studio & Datenschutz",
        "license": "GPL-3.0-or-later / LGPL-3.0-or-later / Artistic-1.0-Perl",
        "url": "https://www.darktable.org/",
        "notice": "Non-destructive RAW photography workflow and comprehensive EXIF/XMP/PDF metadata anonymisation toolkit.",
    },
    {
        "name": "fprintd & libfprint (Fingerabdruck- & Biometrie-Login)",
        "category": "System & Sicherheit",
        "license": "GPL-2.0-or-later / LGPL-2.1-or-later",
        "url": "https://fprint.freedesktop.org/",
        "notice": "freedesktop.org fingerprint reader library and D-Bus/PAM authentication daemon.",
    },
    {
        "name": "usbmuxd, libimobiledevice, iFuse & gvfs-afc (iPhone/iPad USB-Bridge)",
        "category": "Hardware & Netzwerk",
        "license": "GPL-2.0-or-later / LGPL-2.1-or-later",
        "url": "https://libimobiledevice.org/",
        "notice": "Native Linux USB multiplexing, pairing, tethering, and filesystem mounting for Apple iOS devices.",
    },
    {
        "name": "gPhoto2, libgphoto2 & gvfs-gphoto2 (DSLR-/Systemkamera-Bridge)",
        "category": "Kreativ-Studio & Hardware",
        "license": "GPL-2.0-or-later / LGPL-2.1-or-later",
        "url": "http://www.gphoto.org/",
        "notice": "Digital camera access library and PTP/MTP desktop integration for DSLR and mirrorless cameras.",
    },
    {
        "name": "fio, sysbench & iPerf3 (Hardware-Benchmark- & Durchsatz-Suite)",
        "category": "Diagnose & Performance",
        "license": "GPL-2.0-only / BSD-3-Clause",
        "url": "https://github.com/axboe/fio",
        "notice": "Flexible I/O storage tester (fio), multi-threaded CPU/RAM benchmark (sysbench), and active network throughput tester (iperf3).",
    },
    {
        "name": "kanshi & wlr-randr (Automatisches Wayland Multi-Monitor- & Dock-Profil-Management)",
        "category": "Display & Ergonomie",
        "license": "MIT",
        "url": "https://sr.ht/~emersion/kanshi/",
        "notice": "Dynamic Wayland output configuration daemon and randr utility for automatic dock and projector profile switching.",
    },
    {
        "name": "libdvdcss, libbluray, libaacs, cdrtools, dvd+rw-tools, cdparanoia, FLAC & Xfburn (Optische Medien-Werkstatt)",
        "category": "Medien & Hardware",
        "license": "GPL-2.0-or-later / LGPL-2.1-only / CDDL / BSD-3-Clause",
        "url": "https://www.videolan.org/developers/libdvdcss.html",
        "notice": "Optical disc playback (DVD/Blu-ray), lossless FLAC audio-CD ripping, and CD/DVD/Blu-ray authoring and burning tools.",
    },
    {
        "name": "EasyEffects (Systemweiter PipeWire Audio-DSP & Equalizer)",
        "category": "Medien & Audio",
        "license": "GPL-3.0-or-later",
        "url": "https://github.com/wwmm/easyeffects",
        "notice": "System-wide PipeWire audio effects, equalizer, bass enhancement, and limiter suite.",
    },
    {
        "name": "Deskflow & LAN Mouse (Nahtloses Software-KVM Maus-/Tastatur-Sharing)",
        "category": "Produktivität & Netzwerk",
        "license": "GPL-2.0-only / GPL-3.0-or-later",
        "url": "https://deskflow.org/",
        "notice": "Cross-platform and native Wayland software KVM suites for sharing keyboard, mouse, and clipboard over LAN.",
    },
    {
        "name": "TestDisk, PhotoRec & GNU ddrescue (Notfall-Datenrettungs-Labor)",
        "category": "Rettung & Speicher",
        "license": "GPL-2.0-or-later",
        "url": "https://www.cgsecurity.org/wiki/TestDisk",
        "notice": "Partition recovery, deleted photo/file carving, and resilient sector-level disk image recovery tools.",
    },
    {
        "name": "Network UPS Tools / NUT (USV- & Notstrom-Schutz)",
        "category": "Hardware & Energie",
        "license": "GPL-2.0-or-later",
        "url": "https://networkupstools.org/",
        "notice": "Universal USB/SNMP UPS monitoring and safe automatic shutdown daemon for APC, Eaton, CyberPower, and HID UPS devices.",
    },
    {
        "name": "Resources (GTK4 Task-Manager), btop & bandwhich (Live-Prozess-Netzwerk-Wächter)",
        "category": "System & Diagnose",
        "license": "GPL-3.0-or-later / Apache-2.0 / MIT",
        "url": "https://apps.gnome.org/Resources/",
        "notice": "Resources (nokyan), btop (aristocratos), and bandwhich contributors for modern system resource & per-process network monitoring.",
    },
    {
        "name": "ImageMagick, Ghostscript & fdupes (PowerFiles Datei-Werkstatt)",
        "category": "Produktivität",
        "license": "ImageMagick / AGPL-3.0-or-later / MIT",
        "url": "https://imagemagick.org/",
        "notice": "ImageMagick Studio LLC, Artifex Ghostscript, and Adrian Lopez (fdupes) for batch image conversion, PDF compression, and duplicate detection.",
    },
    {
        "name": "Strawberry Music Player, MusicBrainz Picard, playerctl & MiniDLNA",
        "category": "Medien & Audio",
        "license": "GPL-3.0-or-later / GPL-2.0-or-later / LGPL-3.0-or-later",
        "url": "https://www.strawberrymusicplayer.org/",
        "notice": "Strawberry Music Player, MetaBrainz (Picard), Tony Crisci (playerctl), and Justin Maggard (ReadyMedia/MiniDLNA) contributors.",
    },
    {
        "name": "Font Manager & Fontconfig (Schriftarten- & Glättungs-Studio)",
        "category": "Bootscreen & UI",
        "license": "GPL-3.0-or-later / MIT",
        "url": "https://fontmanager.github.io/",
        "notice": "Font Manager and freedesktop.org Fontconfig contributors for graphical font management and subpixel rendering profiles.",
    },
    {
        "name": "aria2 & qBittorrent (Download- & Medien-Archivierungs-Zentrale)",
        "category": "Produktivität",
        "license": "GPL-2.0-or-later",
        "url": "https://aria2.github.io/",
        "notice": "Tatsuhiro Tsujikawa (aria2 multi-connection downloader) and qBittorrent contributors.",
    },
    {
        "name": "v4l2loopback & DKMS (Virtuelle Webcam & Meeting-Studio)",
        "category": "Medien & Streaming",
        "license": "GPL-2.0-or-later",
        "url": "https://github.com/umlaeute/v4l2loopback",
        "notice": "v4l2loopback kernel module and DKMS contributors enabling virtual webcams for OBS, Teams, Zoom, Discord, and WebRTC browsers.",
    },
    {
        "name": "Loupe, File Roller, Qalculate!, GNOME Clocks, Calendar, Contacts & Evolution Data Server",
        "category": "Alltags-Apps & PIM",
        "license": "GPL-3.0-or-later / GPL-2.0-or-later / LGPL-2.1-or-later",
        "url": "https://apps.gnome.org/",
        "notice": "GNOME Core Apps (Loupe image viewer, File Roller archive manager, Clocks, Calendar, Contacts, Evolution Data Server for CalDAV/CardDAV) and Hanna Knutsson (Qalculate!).",
    },
    {
        "name": "Poppler & ripgrep-all (Papierloses Büro & Dokumenten-Volltextsuche)",
        "category": "Produktivität",
        "license": "GPL-2.0-or-later / AGPL-3.0-only",
        "url": "https://github.com/phiresky/ripgrep-all",
        "notice": "Freedesktop Poppler PDF library and phiresky (ripgrep-all) for instant local full-text search across PDF, Office, EPUB, and text archives.",
    },
    {
        "name": "GE-Proton (GloriousEggroll) Kompatibilitäts-Integration (Kosmio GameVault)",
        "category": "Gaming & Kompatibilität",
        "license": "BSD-3-Clause / LGPL-2.1-or-later / MIT",
        "url": "https://github.com/GloriousEggroll/proton-ge-custom",
        "notice": "On-demand user downloader and SHA-512 verifier for GloriousEggroll GE-Proton releases and versioned local savegame vaults.",
    },
    {
        "name": "NewsFlash (RSS), Shortwave (Webradio) & gPodder (Podcasts)",
        "category": "Medien & Nachrichten",
        "license": "GPL-3.0-or-later",
        "url": "https://apps.gnome.org/Shortwave/",
        "notice": "NewsFlash RSS/Atom reader, Felix Häcker (Shortwave internet radio), and gPodder contributors.",
    },
    {
        "name": "GNOME Maps, GPXSee & GPSBabel (Karten- & GPS-Track-Werkstatt)",
        "category": "Reise & Navigation",
        "license": "GPL-2.0-or-later / GPL-3.0-only",
        "url": "https://www.gpxsee.org/",
        "notice": "GNOME Maps (OpenStreetMap), Martin Tuma (GPXSee GPS/FIT/TCX/KML viewer), and GPSBabel contributors.",
    },
    {
        "name": "HomeBank (Privates Haushaltsbuch & Finanz-Übersicht)",
        "category": "Produktivität & Finanzen",
        "license": "GPL-2.0-or-later",
        "url": "https://www.gethomebank.org/",
        "notice": "Maxime Doyen (HomeBank) — free, local personal accounting and budgeting software.",
    },
    {
        "name": "GNOME Weather & Open-Meteo / DWD ICON Integration (Wetter & Luftqualität)",
        "category": "Alltags-Apps & PIM",
        "license": "GPL-2.0-or-later / CC-BY-4.0",
        "url": "https://apps.gnome.org/Weather/",
        "notice": "GNOME Weather contributors and Open-Meteo / Deutscher Wetterdienst (DWD ICON) open weather & air-quality APIs.",
    },
    {
        "name": "Collision & par2cmdline (Prüfsummen & PAR 2.0 Bitrot-Schutz)",
        "category": "Speicher & Integrität",
        "license": "GPL-3.0-only / GPL-2.0-or-later",
        "url": "https://collision.geopjr.dev/",
        "notice": "Evangelos Paterakis (Collision hash verifier) and Parchive (par2cmdline) contributors.",
    },
    {
        "name": "Shotwell (Foto-Alben-Verwaltung & Diashow-Galerie)",
        "category": "Medien & Fotografie",
        "license": "LGPL-2.1-or-later",
        "url": "https://wiki.gnome.org/Apps/Shotwell",
        "notice": "GNOME Shotwell contributors — local photo organizer, timeline, albums, and slideshow viewer.",
    },
    {
        "name": "Aegisub (Video-Untertitel- & Synchronisations-Editor)",
        "category": "Kreativ & Medien",
        "license": "BSD-3-Clause",
        "url": "https://aegisub.org/",
        "notice": "Aegisub contributors — advanced subtitle authoring and waveform timing editor for SRT, ASS, and WebVTT.",
    },
    {
        "name": "GNOME Sound Recorder (Sprachmemo-Rekorder)",
        "category": "Medien & Audio",
        "license": "GPL-2.0-or-later",
        "url": "https://apps.gnome.org/SoundRecorder/",
        "notice": "GNOME Sound Recorder contributors for lightweight local voice memo recording.",
    },
    {
        "name": "VYM (View Your Mind) & Graphviz (Mindmap- & Flussdiagramm-Studio)",
        "category": "Produktivität",
        "license": "GPL-2.0-only / EPL-1.0",
        "url": "https://graphviz.org/",
        "notice": "Uwe Drechsel (VYM mindmapping) and AT&T / Graphviz contributors.",
    },
    {
        "name": "AisleRiot, GNOME Chess, GNU Chess, GNOME Sudoku, Mines & Mahjongg",
        "category": "Gaming & Kompatibilität",
        "license": "GPL-3.0-or-later / GPL-2.0-or-later",
        "url": "https://wiki.gnome.org/Apps/Games",
        "notice": "GNOME Games and GNU Chess contributors — ad-free offline classic desktop games.",
    },
    {
        "name": "Kosmio OS Real-Animal Codename Wallpaper Pack (Wikimedia Commons Wildlife Photography)",
        "category": "Bootscreen & UI",
        "license": "CC0-1.0 / CC-BY / CC-BY-SA (per wallpapers/codenames/codenames-wallpapers.json)",
        "url": "https://commons.wikimedia.org/",
        "notice": "Full-color and greyscale real-animal wallpapers for all Kosmio OS release codenames; per-photo artist and Creative Commons attribution stored in /usr/share/backgrounds/kosmio/codenames/codenames-wallpapers.json.",
    },
    {
        "name": "GHex (GTK4 Hex-Editor & Binär-Inspektor)",
        "category": "Entwicklung & Diagnose",
        "license": "GPL-2.0-or-later",
        "url": "https://wiki.gnome.org/Apps/Ghex",
        "notice": "GNOME GHex contributors — modern GTK4 hex editor for binary files, firmware headers, and savegame inspection.",
    },
    {
        "name": "GNOME Logs (GTK4 systemd-Journal-Konsole)",
        "category": "System & Diagnose",
        "license": "GPL-3.0-only",
        "url": "https://apps.gnome.org/Logs/",
        "notice": "GNOME Logs contributors — graphical systemd journal viewer for kernel, hardware, and application diagnostics.",
    },
    {
        "name": "GNOME Boxes (1-Klick-VM-Labor für KVM/Libvirt)",
        "category": "Virtualisierung",
        "license": "LGPL-2.0-or-later",
        "url": "https://apps.gnome.org/Boxes/",
        "notice": "GNOME Boxes contributors — simplified 1-click KVM/QEMU virtual machine manager.",
    },
    {
        "name": "Kosmio Windows 9x / 2000 / XP Mode 3D Companion (SoftGPU & Mesa3D/WineD3D On-Demand)",
        "category": "Subsysteme & Retro-Gaming",
        "license": "MIT / LGPL-2.1-or-later",
        "url": "https://github.com/JHRobotics/softgpu",
        "notice": "On-demand user integration for SoftGPU (JHRobotics, MIT) and Mesa3D/WineD3D for DirectX 9.0c / Shader Model 3.0 & 3dfx Glide inside bring-your-own-ISO Windows 9x/2000/XP VMs.",
    },
    {
        "name": "Btrfs-Progs, Snapper, Parted & Cryptsetup (Atomic A/B Upgrade)",
        "category": "System & Upgrade",
        "license": "GPL-2.0-only / GPL-3.0-or-later",
        "url": "https://btrfs.readthedocs.io/",
        "notice": "Btrfs, SUSE Snapper, GNU Parted, and cryptsetup/LUKS contributors.",
    },
    {
        "name": "Kosmio OS Eigenentwicklungen (250 Tools, Control Center, Guided Installer, Themes & Build-System)",
        "category": "Kosmio OS (Eigenentwicklung)",
        "license": "MIT",
        "url": "https://github.com/itmkoeln/kosmio-os",
        "notice": "Copyright © 2026 Thomas Müller (itm). Original Kosmio OS source code, scripts, installer, PKGBUILDs, and docs licensed under the MIT License.",
    },
    {
        "name": "Native-Engine CLI-Suite (scx-scheds, ArgyllCMS, MAME chdman, CAVA, libcec, wl-mirror, swayidle, brightnessctl, SoX, xdelta3, alsa-utils, cdrdao, gptfdisk, psmisc)",
        "category": "System, Audio, Display & Retro",
        "license": "GPL-2.0-only / GPL-2.0-or-later / GPL-3.0-or-later / AGPL-3.0-only (ArgyllCMS) / Apache-2.0 / MIT",
        "url": "https://archlinux.org/packages/",
        "notice": "sched_ext (scx-scheds), ArgyllCMS (AGPL-3.0), MAME tools (chdman), CAVA, libcec, wl-mirror, swayidle, brightnessctl, SoX, xdelta3, ALSA utils, cdrdao, GPT fdisk, and psmisc contributors.",
    },
    {
        "name": "Wikimedia Commons Naturfotografie (Codename-Tier-Wallpapers)",
        "category": "Medien & Wallpapers",
        "license": "CC0-1.0 / Public Domain / CC-BY / CC-BY-SA",
        "url": "https://commons.wikimedia.org/",
        "notice": "Wildlife photographs used as codename wallpaper sources under wallpapers/codenames/ retain their respective Wikimedia Commons CC0, Public Domain, CC-BY, or CC-BY-SA licenses and attribution requirements.",
    },
]


def query_pacman_packages() -> list[dict[str, Any]]:
    if not shutil.which("pacman"):
        return []
    proc = subprocess.run(
        ["pacman", "-Qi"],
        capture_output=True,
        text=True,
        check=False,
        env={"LC_ALL": "C"},
    )
    if proc.returncode != 0:
        return []

    packages: list[dict[str, Any]] = []
    current: dict[str, str] = {}
    last_key = ""
    for line in proc.stdout.splitlines():
        if not line.strip():
            if current.get("Name"):
                packages.append(_normalize_pkg(current))
            current = {}
            last_key = ""
            continue
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            last_key = k.strip()
            current[last_key] = v.strip()
        elif last_key:
            current[last_key] = f"{current.get(last_key, '')} {line.strip()}".strip()

    if current.get("Name"):
        packages.append(_normalize_pkg(current))
    return packages


def query_flatpak_apps() -> list[dict[str, Any]]:
    if not shutil.which("flatpak"):
        return []
    proc = subprocess.run(
        ["flatpak", "list", "--app", "--columns=name,application,version,origin"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    apps: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) >= 2 and parts[1]:
            name = parts[0] or parts[1]
            app_id = parts[1]
            ver = parts[2] if len(parts) > 2 and parts[2] else "flatpak"
            origin = parts[3] if len(parts) > 3 and parts[3] else "flathub"
            apps.append(
                {
                    "name": f"{name} ({app_id})",
                    "version": ver,
                    "license": f"Flatpak ({origin}) — siehe App-Metadaten",
                    "url": f"https://flathub.org/apps/{app_id}",
                    "description": f"Installierte Flatpak-Anwendung aus {origin}",
                    "category": "Installierte Flatpak-Apps",
                    "notice": f"Automatisch erfasst aus Flatpak-Remote '{origin}'.",
                    "featured": False,
                }
            )
    return apps


def query_snap_packages() -> list[dict[str, Any]]:
    if not shutil.which("snap"):
        return []
    proc = subprocess.run(["snap", "list"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return []
    snaps: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            name, ver = parts[0], parts[1]
            snaps.append(
                {
                    "name": f"{name} (Snap)",
                    "version": ver,
                    "license": "Snapcraft — siehe Snap-Metadaten",
                    "url": f"https://snapcraft.io/{name}",
                    "description": f"Installiertes Snap-Paket ({name})",
                    "category": "Installierte Snap-Pakete",
                    "notice": "Automatisch aus snapd erfasst.",
                    "featured": False,
                }
            )
    return snaps


def _read_license_snippet(pkg_name: str) -> str:
    lic_dir = Path("/usr/share/licenses") / pkg_name
    if not lic_dir.is_dir():
        return ""
    snippets: list[str] = []
    for entry in sorted(lic_dir.iterdir()):
        if entry.is_file():
            try:
                text = entry.read_text(encoding="utf-8", errors="replace").strip()
                snippets.append(f"--- {entry.name} ---\n{text[:1800]}")
            except OSError:
                continue
        if len(snippets) >= 2:
            break
    return "\n\n".join(snippets)


def _normalize_pkg(raw: dict[str, str]) -> dict[str, Any]:
    name = raw.get("Name", "unknown")
    return {
        "name": name,
        "version": raw.get("Version", "unknown"),
        "license": raw.get("Licenses", "Unknown"),
        "url": raw.get("URL", ""),
        "description": raw.get("Description", ""),
        "category": "Installierte Arch-Pakete",
        "notice": _read_license_snippet(name) or raw.get("Description", ""),
        "featured": False,
    }


def load_snapshot_versions(repo_root: Path | None) -> dict[str, str]:
    candidates = [Path("/usr/share/kosmio/build-package-snapshot.json")]
    if repo_root:
        candidates.insert(0, repo_root / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "build-package-snapshot.json")
    for p in candidates:
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                return {pkg["name"]: pkg["version"] for pkg in data.get("packages", []) if "name" in pkg and "version" in pkg}
            except Exception:
                continue
    return {}


def parse_manifest_packages(manifest_path: Path, snap_versions: dict[str, str]) -> list[dict[str, Any]]:
    if not manifest_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for raw_line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        ver = snap_versions.get(line, "arch-mainline-latest")
        entries.append(
            {
                "name": line,
                "version": ver,
                "license": "Siehe Arch-Paketmetadaten (live via pacman -Qi synchronisiert)",
                "url": f"https://archlinux.org/packages/?q={line}",
                "description": f"Vorkonfiguriertes Kosmio OS Paket ({line})",
                "category": "Manifest-Pakete (ISO)",
                "notice": "Automatisch beim System-Build, Release-Shipping und jedem pacman-Update synchronisiert.",
                "featured": False,
            }
        )
    return entries


def read_kosmio_release(repo_root: Path | None) -> dict[str, str]:
    candidates = [Path("/etc/kosmio-release")]
    if repo_root:
        candidates.insert(0, repo_root / "releases" / "current.env")
    for path in candidates:
        if path.exists():
            data: dict[str, str] = {}
            for line in path.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    data[k.strip()] = v.strip().strip('"')
            return data
    return {"KOSMIO_VERSION": "2026.1.1", "KOSMIO_CODENAME": "Lupo"}


def generate_notices(repo_root: Path | None, output_json: Path, output_md: Path) -> dict[str, Any]:
    rel = read_kosmio_release(repo_root)
    live_pkgs = query_pacman_packages()
    flatpak_apps = query_flatpak_apps()
    snap_pkgs = query_snap_packages()
    snap_versions = load_snapshot_versions(repo_root)

    if live_pkgs:
        extras = [t for t, lst in (("flatpak", flatpak_apps), ("snap", snap_pkgs)) if lst]
        source_mode = "live-pacman" + ("+" + "+".join(extras) if extras else "")
    else:
        source_mode = "iso-manifest+snapshot" if snap_versions else "iso-manifest"

    items: list[dict[str, Any]] = []
    for comp in CORE_COMPONENTS:
        items.append(
            {
                "name": comp["name"],
                "version": rel.get("KOSMIO_VERSION", "2026.1.1"),
                "license": comp["license"],
                "url": comp["url"],
                "description": comp["notice"],
                "category": comp["category"],
                "notice": comp["notice"],
                "featured": True,
            }
        )

    if live_pkgs:
        items.extend(live_pkgs)
    elif repo_root:
        manifest = repo_root / "archiso" / "packages.x86_64"
        items.extend(parse_manifest_packages(manifest, snap_versions))

    if flatpak_apps:
        items.extend(flatpak_apps)
    if snap_pkgs:
        items.extend(snap_pkgs)

    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).isoformat(timespec="seconds")
    payload = {
        "schema_version": 1,
        "os_name": "Kosmio OS",
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
        "os_version": rel.get("KOSMIO_VERSION", "2026.1.1"),
        "os_codename": rel.get("KOSMIO_CODENAME", "Lupo"),
        "generated_at": now_iso,
        "source_mode": source_mode,
        "total_entries": len(items),
        "featured_count": sum(1 for i in items if i.get("featured")),
        "flatpak_count": len(flatpak_apps),
        "entries": items,
    }

    digest = hashlib.sha256(
        json.dumps(items, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    payload["sha256"] = digest

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md_lines = [
        f"# Kosmio OS {payload['os_version']} ({payload['os_codename']}) — Third-Party Notices",
        "",
        f"- **Copyright:** `{payload['copyright']}`",
        f"- **Aktualisiert am:** `{now_iso}`",
        f"- **Quelle:** `{source_mode}`",
        f"- **Einträge gesamt:** `{len(items)}` (davon `{payload['featured_count']}` Kernkomponenten, `{len(flatpak_apps)}` Flatpak-Apps)",
        f"- **Integritäts-SHA256:** `{digest[:16]}…`",
        "",
        "## Kernkomponenten, Treiber, Virtualisierung, Container & Subsysteme",
        "",
        "| Komponente | Kategorie | Lizenz | Website |",
        "| --- | --- | --- | --- |",
    ]
    for item in items:
        if item.get("featured"):
            md_lines.append(
                f"| {item['name']} | {item['category']} | {item['license']} | {item['url']} |"
            )

    md_lines.extend(["", "## Paket- & App-Inventory", ""])
    for item in items:
        if not item.get("featured"):
            md_lines.append(f"- **{item['name']}** (`{item['version']}`) — {item['license']}")

    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # Im Repo-Modus zusätzlich Root-THIRD_PARTY_NOTICES.md aktuell halten
    if repo_root and (repo_root / "README.md").exists():
        root_md = repo_root / "THIRD_PARTY_NOTICES.md"
        if root_md.resolve() != output_md.resolve():
            root_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return payload


def export_spdx_sbom(payload: dict[str, Any], output_spdx: Path) -> Path:
    """Exportiert ein standardkonformes SPDX-2.3-JSON-SBOM aus den gesammelten Notices."""
    ver = str(payload.get("os_version", "2026.79.4"))
    code = str(payload.get("os_codename", "Erinaco"))
    created = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    packages: list[dict[str, Any]] = [
        {
            "SPDXID": "SPDXRef-KosmioOS",
            "name": f"Kosmio OS ({code})",
            "versionInfo": ver,
            "supplier": "Person: Thomas Müller (itm)",
            "downloadLocation": "https://github.com/itmkoeln/kosmio-os",
            "filesAnalyzed": False,
            "licenseConcluded": "MIT",
            "licenseDeclared": "MIT",
            "copyrightText": "Copyright © 2026 Thomas Müller (itm)",
        }
    ]
    relationships: list[dict[str, str]] = [
        {
            "spdxElementId": "SPDXRef-DOCUMENT",
            "relationshipType": "DESCRIBES",
            "relatedSpdxElement": "SPDXRef-KosmioOS",
        }
    ]
    for idx, entry in enumerate(payload.get("entries", []), 1):
        safe_id = f"SPDXRef-Pkg-{idx}"
        lic = str(entry.get("license") or "NOASSERTION").strip() or "NOASSERTION"
        url = str(entry.get("url") or "NOASSERTION").strip() or "NOASSERTION"
        packages.append({
            "SPDXID": safe_id,
            "name": str(entry.get("name", f"pkg-{idx}")),
            "versionInfo": str(entry.get("version", "mainline")),
            "downloadLocation": url,
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": lic,
            "copyrightText": str(entry.get("notice") or "NOASSERTION")[:240],
        })
        relationships.append({
            "spdxElementId": "SPDXRef-KosmioOS",
            "relationshipType": "CONTAINS",
            "relatedSpdxElement": safe_id,
        })
    sbom = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"kosmio-os-{ver}-{code.lower()}-sbom",
        "documentNamespace": f"https://github.com/itmkoeln/kosmio-os/releases/tag/v{ver}#spdx",
        "creationInfo": {
            "created": created,
            "creators": [
                "Person: Thomas Müller (itm)",
                "Tool: kosmio-notices-spdx-2.3",
            ],
            "licenseListVersion": "3.25",
        },
        "packages": packages,
        "relationships": relationships,
    }
    output_spdx.parent.mkdir(parents=True, exist_ok=True)
    output_spdx.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return output_spdx


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Third-Party Notices & SPDX-2.3 SBOM Generator")
    parser.add_argument("--repo-root", type=Path, default=None, help="Pfad zum Kosmio-Repository")
    parser.add_argument("--output-json", type=Path, default=None, help="Zielpfad für JSON")
    parser.add_argument("--output-md", type=Path, default=None, help="Zielpfad für Markdown")
    parser.add_argument("--export-spdx", type=Path, default=None, help="Optionales SPDX-2.3-JSON-SBOM schreiben")
    parser.add_argument("--quiet", action="store_true", help="Nur bei Fehlern ausgeben")
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else None
    if repo_root is None:
        here = Path(__file__).resolve()
        for parent in [here.parent, *here.parents]:
            if (parent / "releases" / "current.env").exists():
                repo_root = parent
                break

    if args.output_json:
        out_json = args.output_json
    elif Path("/etc/kosmio-release").exists() and repo_root is None:
        out_json = Path("/usr/share/kosmio/third-party-notices.json")
    else:
        base = repo_root / "archiso" / "airootfs" / "usr" / "share" / "kosmio" if repo_root else Path(".")
        out_json = base / "third-party-notices.json"

    out_md = args.output_md or out_json.with_name("THIRD_PARTY_NOTICES.md")
    result = generate_notices(repo_root, out_json, out_md)
    if args.export_spdx:
        export_spdx_sbom(result, args.export_spdx)
    if not args.quiet:
        print(
            f"[Notices] {result['total_entries']} Einträge synchronisiert "
            f"(Version: {result['os_version']}, Modus: {result['source_mode']}, Stand: {result['generated_at']}) -> {out_json}"
        )
        if args.export_spdx:
            print(f"[SBOM] SPDX-2.3 SBOM geschrieben -> {args.export_spdx}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

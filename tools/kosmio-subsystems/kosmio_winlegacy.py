#!/usr/bin/env python3
"""
Kosmio OS Windows 3.11 / 9x / ME / 2000 / XP / Vista Mode mit 3D-Grafik (DirectX 9.0c SM 3.0 & Vista DirectX 10 / 10.1 SM 4.0/4.1)

Native VM-Unterstützung für klassische Windows-Spiele (1992–2010), die unter Wine, Proton oder
Lutris nicht sauber laufen — vollständig Bring-Your-Own-ISO (Win 3.11/DOS, 95/98SE/ME, 2000, XP SP3, Vista SP2):
  - Primär-Hypervisor: QEMU/KVM (`qemu-system-x86_64` / `qemu-system-i386`) — stabil auf Arch Mainline
  - Alternativ-Hypervisor: VirtualBox (`VBoxManage`, falls auf dem Host installiert)
  - Echtes 3D bis DirectX 9.0c (Shader Model 3.0), DirectX 10 / 10.1 (Shader Model 4.0/4.1) & 3dfx Glide:
      * Windows 98SE / ME (`win98se`, `winme`): QEMU `vmware-svga` (128 MB VRAM) + Sound Blaster 16 + ES1370 +
        SoftGPU-Treiber-Companion-ISO (DirectX 9.0c / SM 3.0, DirectDraw, D3D 5–9, OpenGL & Glide)
      * Windows 2000 / XP SP3 (`win2000`, `winxp`): QEMU `vmware-svga` (128 MB VRAM) + AC97 + E1000 +
        Mesa3D/WineD3D-SM3.0 Companion-ISO (DirectX 9.0c / Shader Model 3.0 via Multi-Core LLVMpipe)
        + dgVoodoo2 für DirectX 1–8 & 3dfx Glide
      * Windows Vista SP2 (`winvista` — DirectX 10 / 10.1, Shader Model 4.0/4.1, WDDM 1.0):
        Penryn SSE4.1 CPU + 256 MB VRAM + Intel HD Audio + 4 DirectX-10-Pfade:
        WineD3D DX10 (`d3d10.dll`/`d3d10_1.dll`/`dxgi.dll`) + Mesa3D, Microsoft KB971644 WARP10 (`d3d10warp.dll`),
        VirtualBox `VBoxSVGA` WDDM (`VBoxWindowsAdditions.exe /with_wddm`) sowie Q35 PCIe VFIO GPU-Passthrough
      * Optionales Hardware-VFIO-GPU-Passthrough (`--vfio-pci`, optional `--vfio-audio`) für 100 % native Hardware-3D-GPU
  - Automatischer Shared Folder (`~/Dokumente/Kosmio-WinLegacy-Share`) via QEMU SMB (`\\\\10.0.2.4\\qemu`)
  - QCOW2-Snapshots (speichern & wiederherstellen) + native GTK4/Libadwaita-GUI
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "Kosmio-OS-WinLegacy/2026"
USB_ID_RE = re.compile(r"^([0-9a-fA-F]{4}):([0-9a-fA-F]{4})$")


def _load_passthrough_mod() -> Any | None:
    candidates = [
        Path(__file__).resolve().parent.parent / "kosmio-virt" / "kosmio_passthrough.py",
        Path("/usr/local/bin/kosmio-passthrough"),
    ]
    for cand in candidates:
        if cand.exists():
            try:
                spec = importlib.util.spec_from_file_location("kosmio_passthrough_mod", cand)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    return mod
            except Exception:
                continue
    return None

OS_MODES: dict[str, dict[str, Any]] = {
    "win311": {
        "label": "Windows 3.11 / DOS Mode (Prä-95 • 16/32-Bit • Cirrus SVGA • SB16 + AdLib)",
        "arch": "i386",
        "ram_mb": 32,
        "max_ram_mb": 64,
        "vcpus": 1,
        "disk_gb": 2,
        "cpu_model": "486",
        "audio": ("sb16", "adlib"),
        "nic": "ne2k_pci",
        "vga": "cirrus-vga",
        "vram_mb": 4,
        "vbox_ostype": "Windows31",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "Cirrus Logic CLGD 5446 SVGA (1024×768, 256/65k Farben, WinG / Win32s)",
        "notes": "486-CPU, 32 MB RAM & optionales Bootdisketten-Image (--floppy) für DOS 6.22 + Windows 3.11 for Workgroups.",
    },
    "win95": {
        "label": "Windows 95 OSR2 Mode (DirectDraw / DirectX 5–7 / 3dfx Glide • SB16)",
        "arch": "i386",
        "ram_mb": 256,
        "max_ram_mb": 384,
        "vcpus": 1,
        "disk_gb": 8,
        "cpu_model": "pentium2",
        "audio": ("sb16",),
        "nic": "pcnet",
        "vga": "vmware-svga",
        "vram_mb": 64,
        "vbox_ostype": "Windows95",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "SoftGPU / SciTech Display Doctor (DirectDraw / Direct3D 5–7 / Glide)",
        "notes": "ACPI deaktiviert & Pentium-II-Profil für maximale Windows-95-Kompatibilität.",
    },
    "win98se": {
        "label": "Windows 98 SE Mode (DirectX 5–9.0c • SM 3.0 via SoftGPU • SB16 + ES1370)",
        "arch": "i386",
        "ram_mb": 512,
        "max_ram_mb": 512,
        "vcpus": 1,
        "disk_gb": 16,
        "cpu_model": "pentium3",
        "audio": ("sb16", "ES1370"),
        "nic": "pcnet",
        "vga": "vmware-svga",
        "vram_mb": 128,
        "vbox_ostype": "Windows98",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "SoftGPU (DirectX 9.0c / Shader Model 3.0 + D3D 5–8 + OpenGL + 3dfx Glide)",
        "notes": "RAM auf 512 MB begrenzt & Pentium-III-CPU-Profil verhindert Win9x IOS.VXD/NDIS-Abstürze.",
    },
    "winme": {
        "label": "Windows ME Mode (DirectX 7–9.0c • SM 3.0 via SoftGPU • SB16 + USB)",
        "arch": "i386",
        "ram_mb": 512,
        "max_ram_mb": 512,
        "vcpus": 1,
        "disk_gb": 20,
        "cpu_model": "pentium3",
        "audio": ("sb16", "ES1370"),
        "nic": "pcnet",
        "vga": "vmware-svga",
        "vram_mb": 128,
        "vbox_ostype": "WindowsMe",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "SoftGPU (DirectX 9.0c / Shader Model 3.0 + D3D 5–9 + OpenGL + 3dfx Glide)",
        "notes": "512-MB-RAM-Grenze, Pentium-III-Profil & nativer USB-HID-Support für Windows Millennium Edition.",
    },
    "win2000": {
        "label": "Windows 2000 Pro Mode (DirectX 9.0c • Shader Model 3.0 • AC97)",
        "arch": "x86_64",
        "ram_mb": 1536,
        "max_ram_mb": 3072,
        "vcpus": 2,
        "disk_gb": 32,
        "cpu_model": "core2duo",
        "audio": ("AC97",),
        "nic": "e1000",
        "vga": "vmware-svga",
        "vram_mb": 128,
        "vbox_ostype": "Windows2000",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "Mesa3D LLVMpipe + WineD3D (DirectX 9.0c / Shader Model 3.0) + dgVoodoo2 (DX1–8/Glide)",
        "notes": "IDE-Controller benötigt keine F6-Treiberdiskette beim Windows-2000-Setup.",
    },
    "winxp": {
        "label": "Windows XP SP3 Mode (DirectX 9.0c • Shader Model 3.0 • AC97 + USB2)",
        "arch": "x86_64",
        "ram_mb": 2048,
        "max_ram_mb": 3072,
        "vcpus": 4,
        "disk_gb": 40,
        "cpu_model": "core2duo",
        "audio": ("AC97",),
        "nic": "e1000",
        "vga": "vmware-svga",
        "vram_mb": 128,
        "vbox_ostype": "WindowsXP",
        "vbox_vga": "vboxvga",
        "vbox_3d": False,
        "gpu_stack": "Mesa3D LLVMpipe + WineD3D (DirectX 9.0c / Shader Model 3.0) + dgVoodoo2 (DX1–8/Glide) / VFIO",
        "notes": "4 Kerne + 2–3 GB RAM + USB-Tablet + SMB-Share (\\\\10.0.2.4\\qemu) — ideal für 1998–2008 PC-Spiele.",
    },
    "winvista": {
        "label": "Windows Vista SP2 Mode (DirectX 10 / 10.1 SM 4.0/4.1 + DX9 SM 3.0 • WDDM • HDA)",
        "arch": "x86_64",
        "ram_mb": 4096,
        "max_ram_mb": 8192,
        "vcpus": 4,
        "disk_gb": 50,
        "cpu_model": "Penryn",
        "audio": ("intel-hda",),
        "nic": "e1000",
        "vga": "vmware-svga",
        "vram_mb": 256,
        "vbox_ostype": "WindowsVista_64",
        "vbox_vga": "vboxsvga",
        "vbox_3d": True,
        "dx10_capable": True,
        "gpu_stack": "DirectX 10 / 10.1 (Shader Model 4.0/4.1) + WDDM 1.0 (WineD3D DX10 + Mesa3D, KB971644 WARP10, VBoxSVGA /with_wddm oder Q35 VFIO PCIe)",
        "notes": "Penryn SSE4.1 CPU, Intel HD Audio, 4–8 GB RAM, 256 MB VRAM & 4 DirectX-10-Pfade (WineD3D DX10, WARP10, VBoxSVGA WDDM & Q35 VFIO).",
    },
}

VISTA_DX10_MODES: dict[str, str] = {
    "auto": "Automatisch (VFIO bei PCI-ID, VBoxSVGA WDDM bei VirtualBox, sonst WineD3D DX10 + WARP10)",
    "wined3d-dx10": "WineD3D DX10/10.1 (d3d10.dll / d3d10_1.dll / dxgi.dll -> OpenGL + Mesa3D LLVMpipe)",
    "vbox-wddm": "VirtualBox VBoxSVGA 3D + WDDM 1.0 (VBoxWindowsAdditions.exe /with_wddm + Aero Glass)",
    "warp": "Microsoft Vista SP2 Platform Update KB971644 WARP10 (d3d10warp.dll Feature Level 10_1 / SM 4.1)",
    "vfio": "QEMU Q35 PCIe Hardware-GPU-Passthrough (100 % natives Hardware DirectX 10 / 10.1 & Aero)",
}

DRIVER_DOWNLOAD_SOURCES: dict[str, dict[str, str]] = {
    "softgpu": {
        "name": "SoftGPU (Windows 9x/ME DirectX 9.0c / Shader Model 3.0 + Glide)",
        "kind": "github_release",
        "api": "https://api.github.com/repos/JHRobotics/softgpu/releases/latest",
        "asset_suffix": ".iso",
        "filename": "softgpu-win9x-sm3.iso",
    },
    "mesa_win": {
        "name": "Mesa3D for Windows (OpenGL 3.3+/4.5 Gallium LLVMpipe für Win XP/2000/Vista)",
        "kind": "github_release",
        "api": "https://api.github.com/repos/pal1000/mesa-dist-win/releases/latest",
        "asset_suffix": "-release-msvc.7z",
        "filename": "mesa3d-win-sm3.7z",
    },
    "dgvoodoo2": {
        "name": "dgVoodoo2 (DirectX 1–9 & 3dfx Glide Wrapper für XP / Vista)",
        "kind": "github_release",
        "api": "https://api.github.com/repos/dege-diosg/dgVoodoo2/releases/latest",
        "asset_suffix": ".zip",
        "filename": "dgVoodoo2-latest.zip",
    },
    "wined3d_dx10": {
        "name": "WineD3D For Windows (Vista DirectX 10 / 10.1 / SM 4.0-4.1 -> OpenGL)",
        "kind": "html_zip",
        "url": "https://fdossena.com/wined3d/",
        "pattern": r'href="([^"]*WineD3DForWindows[^"]*\.zip)"',
        "filename": "wined3d-vista-dx10.zip",
    },
}


def resolve_vista_dx10_mode(mode: str, backend: str, vfio_pci: str | None, requested: str = "auto") -> str | None:
    if mode != "winvista":
        return None
    req = (requested or "auto").strip().lower()
    if req != "auto" and req in VISTA_DX10_MODES:
        return req
    if vfio_pci:
        return "vfio"
    if backend == "virtualbox":
        return "vbox-wddm"
    return "wined3d-dx10"


def default_base_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "share" / "kosmio" / "winlegacy"


def default_share_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Dokumente" / "Kosmio-WinLegacy-Share"


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()).strip("-")
    return cleaned or "kosmio-winxp"


def _vm_dir(name: str, home: Path | None = None) -> Path:
    return default_base_dir(home) / _safe_name(name)


def _companion_iso_path(home: Path | None = None) -> Path:
    return default_base_dir(home) / "drivers" / "kosmio-winlegacy-3d-drivers.iso"


def build_companion_readme(mode: str) -> str:
    m = OS_MODES.get(mode, OS_MODES["winxp"])
    return (
        "=====================================================================\n"
        "  Kosmio OS — Windows 3.11 / 9x / ME / 2000 / XP / Vista (3D SM 3.0)\n"
        "=====================================================================\n\n"
        f"Aktives Profil : {m['label']}\n"
        f"3D-Grafikstack : {m['gpu_stack']}\n"
        f"Hinweis        : {m['notes']}\n\n"
        "0) WINDOWS 3.11 / DOS (Prae-95):\n"
        "   - Cirrus CLGD 5446 SVGA (bis 1024x768) + Sound Blaster 16 + AdLib FM.\n"
        "   - Bootdiskette (.img/.ima) optional ueber --floppy einbindbar.\n\n"
        "1) WINDOWS 95 / 98 SE / ME (SoftGPU — DirectX 9.0c + Shader Model 3.0):\n"
        "   - Falls 'softgpu-win9x-sm3.iso' per 'kosmio-winlegacy fetch-3d-pack'\n"
        "     heruntergeladen wurde, liegt sie im Treiber-Ordner und wird direkt\n"
        "     als CD-Laufwerk D: eingebunden -> einfach softgpu.exe starten!\n"
        "   - Aktiviert: DirectX 9.0c, Shader Model 3.0, DirectDraw, D3D 5-9,\n"
        "     OpenGL & 3dfx Glide auf der virtuellen 128-MB-SVGA-Grafikkarte.\n\n"
        "2) WINDOWS 2000 / XP SP3 (DirectX 9.0c SM 3.0 + Glide):\n"
        "   - Empfohlener Treiber-Ablauf nach der Windows-Installation:\n"
        "     a) DirectX 9.0c End-User Runtime (Juni 2010) installieren\n"
        "     b) Fuer Shader Model 3.0 ohne GPU-Passthrough: WineD3D (d3d9.dll,\n"
        "        wined3d.dll) + Mesa3D LLVMpipe (opengl32.dll) in den Spielordner\n"
        "        oder C:\\WINDOWS\\system32 legen (nutzt alle Host-CPU-Kerne!).\n"
        "     c) Fuer sehr alte DirectX 1-8 & 3dfx-Glide-Spiele: dgVoodoo2 DLLs\n"
        "        (DDraw.dll, D3DImm.dll, D3D8.dll, Glide*.dll) in den Spielordner.\n\n"
        "3) WINDOWS VISTA SP2 — DIRECTX 10 / 10.1 (SHADER MODEL 4.0 / 4.1):\n"
        "   - Starte 'SETUP-VISTA-DX10.bat' auf dieser Companion-CD oder lies\n"
        "     'VISTA-DX10-README.txt' fuer alle 4 DirectX-10-Pfade:\n"
        "     a) WineD3D DX10 (dxgi.dll, d3d10.dll, d3d10_1.dll, d3d10core.dll,\n"
        "        wined3d.dll) per 'DEPLOY-VISTA-DX10-GAME.bat <Spielordner>'\n"
        "     b) VirtualBox VBoxSVGA WDDM 1.0: Guest Additions zwingend mit\n"
        "        'VBoxWindowsAdditions.exe /with_wddm' installieren (fuer Aero/DX10)\n"
        "     c) Microsoft Vista SP2 Platform Update (KB971644) -> aktiviert\n"
        "        WARP10 (d3d10warp.dll, Direct3D 10.1 / Shader Model 4.1 per CPU)\n"
        "     d) 100% natives Hardware-DX10/10.1: QEMU Q35 PCIe GPU-Passthrough\n"
        "        via 'kosmio-winlegacy create --mode winvista --vfio-pci 0000:XX:00.0'\n\n"
        "4) DATEIAUSTAUSCH MIT KOSMIO OS:\n"
        "   - Im Windows-Explorer oeffnen: \\\\10.0.2.4\\qemu\n"
        "   - Entspricht auf Kosmio OS: ~/Dokumente/Kosmio-WinLegacy-Share\n"
    )


def build_vista_dx10_readme() -> str:
    return (
        "=====================================================================\n"
        "  Kosmio OS — Windows Vista SP2 DirectX 10 / 10.1 (SM 4.0 / 4.1)\n"
        "=====================================================================\n\n"
        "Diese Companion-CD enthaelt Hilfsskripte fuer echten DirectX 10 / 10.1\n"
        "Support unter Windows Vista SP2 (32-Bit & 64-Bit):\n\n"
        "PFAD 1 — VirtualBox VBoxSVGA + WDDM 1.0 (Aero Glass & DX10):\n"
        "  WICHTIG: Das normale VirtualBox Guest Additions Setup installiert\n"
        "  unter Vista standardmaessig nur den alten XPDM-Treiber (ohne Aero/DX10).\n"
        "  Nutze daher 'SETUP-VISTA-DX10.bat' oder fuehre manuell aus:\n"
        "    VBoxWindowsAdditions.exe /with_wddm\n\n"
        "PFAD 2 — WineD3D DX10 / 10.1 Wrapper (QEMU/KVM ohne zweite GPU):\n"
        "  Uebersetzt Direct3D 10 / 10.1 (Shader Model 4.0 / 4.1) + DXGI nach\n"
        "  OpenGL 3.3+ / 4.x (mit Multi-Core CPU-Rendering ueber Penryn SSE4.1).\n"
        "  Entpacke 'wined3d-vista-dx10.zip' (via 'kosmio-winlegacy fetch-3d-pack')\n"
        "  in den Ordner 'wined3d-dx10' neben dieser Datei und starte:\n"
        "    DEPLOY-VISTA-DX10-GAME.bat \"C:\\Spiele\\MeinDX10Spiel\"\n\n"
        "PFAD 3 — Microsoft Vista SP2 Platform Update (KB971644) / WARP10:\n"
        "  Installiere Windows Vista SP2 + Platform Update KB971644.\n"
        "  Dadurch wird 'd3d10warp.dll' (Direct3D Feature Level 10_1 / SM 4.1\n"
        "  Software-Rasterizer) verfuegbar und kann fuer DX10-Spiele ueber\n"
        "  dxcpl.exe (DirectX Control Panel -> Force WARP) aktiviert werden.\n\n"
        "PFAD 4 — 100% Natives Hardware DirectX 10 / 10.1 (QEMU Q35 + VFIO):\n"
        "  Starte die Vista-VM unter Kosmio OS mit einer dedizierten GPU:\n"
        "    kosmio-winlegacy create --name vista-dx10 --mode winvista \\\n"
        "      --iso ~/Vista_SP2.iso --vfio-pci 0000:01:00.0 --vfio-audio 0000:01:00.1\n"
        "  Kosmio OS aktiviert automatisch QEMU Q35 PCIe Root-Port + x-vga=on.\n"
    )


def build_vista_dx10_setup_bat() -> str:
    return (
        "@echo off\r\n"
        "setlocal\r\n"
        "echo ============================================================\r\n"
        "echo   Kosmio OS - Windows Vista SP2 DirectX 10 / 10.1 Setup\r\n"
        "echo ============================================================\r\n"
        "echo.\r\n"
        "echo [1/3] Pruefe Windows Vista DirectX 10 / 10.1 System-DLLs...\r\n"
        "for %%F in (dxgi.dll d3d10.dll d3d10_1.dll d3d10core.dll d3d10warp.dll) do (\r\n"
        "  if exist \"%SystemRoot%\\System32\\%%F\" (\r\n"
        "    echo   [OK] %%F gefunden\r\n"
        "  ) else (\r\n"
        "    echo   [INFO] %%F fehlt (fuer d3d10warp.dll: Vista SP2 Platform Update KB971644)\r\n"
        "  )\r\n"
        ")\r\n"
        "echo.\r\n"
        "echo [2/3] Suche VirtualBox Guest Additions fuer WDDM 1.0 / DX10 (/with_wddm)...\r\n"
        "set VBOX_FOUND=0\r\n"
        "for %%D in (D E F G H) do (\r\n"
        "  if exist \"%%D:\\VBoxWindowsAdditions.exe\" (\r\n"
        "    set VBOX_FOUND=1\r\n"
        "    echo   -> Gefunden auf %%D:\\VBoxWindowsAdditions.exe\r\n"
        "    echo   -> Starte Installation mit /with_wddm (WDDM 1.0, Aero Glass & DirectX 10)...\r\n"
        "    \"%%D:\\VBoxWindowsAdditions.exe\" /with_wddm\r\n"
        "  )\r\n"
        ")\r\n"
        "if \"%VBOX_FOUND%\"==\"0\" echo   [INFO] Keine VirtualBox Guest Additions CD gemountet (QEMU/VFIO Modus aktiv).\r\n"
        "echo.\r\n"
        "echo [3/3] Oeffne DirectX-Diagnose (dxdiag) zur Pruefung von D3D10 / WDDM...\r\n"
        "start dxdiag\r\n"
        "type VISTA-DX10-README.txt\r\n"
        "pause\r\n"
    )


def build_vista_dx10_deploy_bat() -> str:
    return (
        "@echo off\r\n"
        "setlocal\r\n"
        "if \"%~1\"==\"\" (\r\n"
        "  echo Verwendung: DEPLOY-VISTA-DX10-GAME.bat \"C:\\Pfad\\Zum\\DX10-Spielordner\"\r\n"
        "  echo Kopiert WineD3D DirectX 10/10.1 DLLs (dxgi, d3d10, d3d10_1, d3d10core, wined3d) lokal ins Spiel.\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "set \"TARGET=%~1\"\r\n"
        "set \"SRC=%~dp0wined3d-dx10\"\r\n"
        "if not exist \"%TARGET%\" (\r\n"
        "  echo [FEHLER] Zielordner existiert nicht: %TARGET%\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "if not exist \"%SRC%\" (\r\n"
        "  echo [HINWEIS] Bitte zuerst wined3d-vista-dx10.zip nach %SRC% entpacken.\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "for %%F in (dxgi.dll d3d10.dll d3d10_1.dll d3d10core.dll wined3d.dll libwine.dll opengl32.dll) do (\r\n"
        "  if exist \"%SRC%\\%%F\" (\r\n"
        "    copy /Y \"%SRC%\\%%F\" \"%TARGET%\\%%F\" >nul\r\n"
        "    echo   [OK] %%F -> %TARGET%\r\n"
        "  )\r\n"
        ")\r\n"
        "echo [FERTIG] DirectX 10 / 10.1 Wrapper fuer Vista im Spielordner eingerichtet.\r\n"
    )


def build_export_host_games_bat() -> str:
    return (
        "@echo off\r\n"
        "setlocal enabledelayedexpansion\r\n"
        "echo ============================================================\r\n"
        "echo   Kosmio OS - Spiele ins Host-Startmenue exportieren\r\n"
        "echo ============================================================\r\n"
        "set \"OUT_DIR=\\\\10.0.2.4\\qemu\\host-menu\"\r\n"
        "if not exist \"%OUT_DIR%\" mkdir \"%OUT_DIR%\" 2>nul\r\n"
        "set \"VM_TAG=%COMPUTERNAME%\"\r\n"
        "if \"%VM_TAG%\"==\"\" set \"VM_TAG=winlegacy\"\r\n"
        "set \"OUT_FILE=%OUT_DIR%\\%VM_TAG%.tsv\"\r\n"
        "echo # title^<TAB^>exe_path^<TAB^>args^<TAB^>workdir > \"%OUT_FILE%\"\r\n"
        "for %%R in (\"C:\\Spiele\" \"C:\\Games\" \"D:\\Games\") do (\r\n"
        "  if exist %%R (\r\n"
        "    for /R %%R %%F in (*.exe) do (\r\n"
        "      echo %%~nF\t%%~fF\t\t%%~dpF>> \"%OUT_FILE%\"\r\n"
        "    )\r\n"
        "  )\r\n"
        ")\r\n"
        "echo [OK] Spieleliste exportiert nach: %OUT_FILE%\r\n"
        "echo Starte nun auf Kosmio OS: kosmio-winlegacy sync-games\r\n"
        "pause\r\n"
    )


def build_install_host_autolaunch_bat() -> str:
    return (
        "@echo off\r\n"
        "setlocal\r\n"
        "echo ============================================================\r\n"
        "echo   Kosmio OS - 1-Klick Host-Startmenue Auto-Launcher Setup\r\n"
        "echo ============================================================\r\n"
        "set \"STARTUP=%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\"\r\n"
        "if not exist \"%STARTUP%\" set \"STARTUP=C:\\WINDOWS\\Start Menu\\Programs\\StartUp\"\r\n"
        "if not exist \"%STARTUP%\" set \"STARTUP=C:\\WINDOWS\\Startmenue\\Programme\\Autostart\"\r\n"
        "set \"HOOK=%STARTUP%\\Kosmio-Host-Launch.bat\"\r\n"
        "(\r\n"
        "  echo @echo off\r\n"
        "  echo for /D %%%%V in (\"\\\\10.0.2.4\\qemu\\launch\\*\"^) do (\r\n"
        "  echo   if exist \"%%%%V\\autolaunch.bat\" (\r\n"
        "  echo     call \"%%%%V\\autolaunch.bat\"\r\n"
        "  echo     del /F /Q \"%%%%V\\autolaunch.bat\" 2^>nul\r\n"
        "  echo   ^)\r\n"
        "  echo ^)\r\n"
        ") > \"%HOOK%\"\r\n"
        "echo [OK] Host-Startmenue Auto-Launcher eingerichtet: %HOOK%\r\n"
        "pause\r\n"
    )


def build_companion_bat() -> str:
    return (
        "@echo off\r\n"
        "echo ============================================================\r\n"
        "echo   Kosmio OS Windows 9x / XP Mode - 3D Shader Model 3.0 Info\r\n"
        "echo ============================================================\r\n"
        "echo.\r\n"
        "echo Shared Folder (Kosmio OS): \\\\10.0.2.4\\qemu\r\n"
        "echo Pruefe DirectX & Shader Model 3.0 Status via dxdiag...\r\n"
        "start dxdiag\r\n"
        "type README-DE.txt\r\n"
        "pause\r\n"
    )


def cmd_build_3d_iso(mode: str, out_iso: Path, dry_run: bool, home: Path | None = None) -> int:
    print(f"[WinLegacy/3D-ISO] Erzeuge 3D-Treiber-Companion-ISO ({mode}) -> {out_iso}")
    if dry_run:
        return 0
    drivers_dir = default_base_dir(home) / "drivers"
    drivers_dir.mkdir(parents=True, exist_ok=True)
    out_iso.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="kosmio-winlegacy-iso-") as td:
        stage = Path(td)
        (stage / "README-DE.txt").write_text(build_companion_readme(mode), encoding="utf-8", newline="\r\n")
        (stage / "CHECK-3D-SM3.bat").write_text(build_companion_bat(), encoding="ascii")
        (stage / "VISTA-DX10-README.txt").write_text(build_vista_dx10_readme(), encoding="utf-8", newline="\r\n")
        (stage / "SETUP-VISTA-DX10.bat").write_text(build_vista_dx10_setup_bat(), encoding="ascii")
        (stage / "DEPLOY-VISTA-DX10-GAME.bat").write_text(build_vista_dx10_deploy_bat(), encoding="ascii")
        (stage / "EXPORT-HOST-GAMES.bat").write_text(build_export_host_games_bat(), encoding="ascii")
        (stage / "INSTALL-HOST-AUTOLAUNCH.bat").write_text(build_install_host_autolaunch_bat(), encoding="ascii")
        # Bereits heruntergeladene Treiber-Archive (SoftGPU, Mesa3D, WineD3D DX10, dgVoodoo2) automatisch mit in die ISO packen
        for extra in sorted(drivers_dir.iterdir()):
            if extra.is_file() and extra.resolve() != out_iso.resolve() and extra.suffix.lower() in (".7z", ".zip", ".exe", ".dll", ".cab"):
                shutil.copy2(extra, stage / extra.name)

        mkiso = shutil.which("mkisofs") or shutil.which("genisoimage")
        if mkiso:
            cmd = [mkiso, "-J", "-r", "-V", "KOSMIO_3D_DX10", "-o", str(out_iso), str(stage)]
            rc = subprocess.run(cmd, check=False).returncode
            if rc != 0:
                return rc
            print(f"[WinLegacy/3D-ISO] Boot-/Mount-fähige Companion-ISO erstellt: {out_iso}")
            return 0

        # Fallback (z. B. Windows-Testumgebung ohne mkisofs): saubere Stage-Metadaten + Demo-ISO-Marker schreiben
        fallback_dir = drivers_dir / "companion-stage"
        fallback_dir.mkdir(parents=True, exist_ok=True)
        for fname in (
            "README-DE.txt", "CHECK-3D-SM3.bat", "VISTA-DX10-README.txt",
            "SETUP-VISTA-DX10.bat", "DEPLOY-VISTA-DX10-GAME.bat",
            "EXPORT-HOST-GAMES.bat", "INSTALL-HOST-AUTOLAUNCH.bat",
        ):
            shutil.copy2(stage / fname, fallback_dir / fname)
        out_iso.write_bytes(b"KOSMIO-WINLEGACY-3D-STAGE\x00" + build_companion_readme(mode).encode("utf-8"))
        print(f"[WinLegacy/3D-ISO] Companion-Daten bereitgestellt ({fallback_dir}; mkisofs erzeugt im ISO-System volle ISO9660).")
        return 0


def cmd_fetch_3d_pack(dry_run: bool, home: Path | None = None) -> int:
    drivers_dir = default_base_dir(home) / "drivers"
    print(f"[WinLegacy/3D-Pack] Lade Open-Source 3D-Treiber (SoftGPU SM 3.0, Mesa3D, dgVoodoo2 & WineD3D Vista DX10) nach {drivers_dir}")
    if dry_run:
        for key, meta in DRIVER_DOWNLOAD_SOURCES.items():
            print(f"  [Dry-Run] {key}: {meta['name']} -> {drivers_dir / meta['filename']}")
        return 0

    drivers_dir.mkdir(parents=True, exist_ok=True)
    ok_count = 0
    for key, meta in DRIVER_DOWNLOAD_SOURCES.items():
        try:
            dl_url = ""
            tag_label = ""
            if meta.get("kind") == "html_zip":
                req = urllib.request.Request(meta["url"], headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    page_html = resp.read().decode("utf-8", errors="replace")
                m = re.search(meta["pattern"], page_html, flags=re.IGNORECASE)
                if m:
                    href = m.group(1)
                    dl_url = href if href.startswith("http") else f"{meta['url'].rstrip('/')}/{href.lstrip('/')}"
                    tag_label = Path(dl_url).name
            else:
                req = urllib.request.Request(meta["api"], headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    rel = json.loads(resp.read().decode("utf-8"))
                tag_label = str(rel.get("tag_name", ""))
                for asset in rel.get("assets", []):
                    aname = str(asset.get("name", ""))
                    if aname.lower().endswith(meta["asset_suffix"]):
                        dl_url = str(asset.get("browser_download_url", ""))
                        break
            if not dl_url:
                print(f"  [WARNUNG] Kein passendes Asset für {key} gefunden.")
                continue
            dest = drivers_dir / meta["filename"]
            print(f"  -> Lade {meta['name']} ({tag_label})...")
            dreq = urllib.request.Request(dl_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(dreq, timeout=180) as dresp, dest.open("wb") as fh:
                shutil.copyfileobj(dresp, fh)
            print(f"  -> Gespeichert: {dest} ({dest.stat().st_size // 1024} KB)")
            ok_count += 1
        except Exception as exc:
            print(f"  [WARNUNG] Download für {key} fehlgeschlagen: {exc}")
    cmd_build_3d_iso("winvista", _companion_iso_path(home), dry_run=False, home=home)
    print(f"[WinLegacy/3D-Pack] {ok_count}/{len(DRIVER_DOWNLOAD_SOURCES)} Treiberpakete geladen & Companion-ISO aktualisiert.")
    return 0


def build_qemu_command(cfg: dict[str, Any], boot_iso: bool = True) -> list[str]:
    mode = str(cfg["mode"])
    spec = OS_MODES[mode]
    qemu_bin = "qemu-system-i386" if spec["arch"] == "i386" else "qemu-system-x86_64"
    ram = min(int(cfg.get("ram_mb", spec["ram_mb"])), int(spec["max_ram_mb"]))
    cpus = max(1, min(8, int(cfg.get("vcpus", spec["vcpus"]))))
    vfio_pci = cfg.get("vfio_pci")
    vfio_audio = cfg.get("vfio_audio")
    use_q35_pcie = bool(mode == "winvista" and vfio_pci)
    machine = "q35" if use_q35_pcie else "pc-i440fx"

    cmd: list[str] = [qemu_bin, "-name", f"Kosmio-WinLegacy-{cfg['name']}", "-M", machine]
    if Path("/dev/kvm").exists() and mode != "win311":
        cmd.extend(["-enable-kvm"])
    if mode in ("win311", "win95"):
        cmd.append("-no-acpi")

    cpu_arg = str(spec["cpu_model"])
    if mode == "winvista":
        if Path("/dev/kvm").exists():
            cpu_arg = f"{cpu_arg},hv_relaxed,hv_vapic,hv_spinlocks=0x1fff,hv_time"
            if vfio_pci:
                cpu_arg = f"{cpu_arg},hv_vendor_id=KosmioOS,kvm=off"
        elif vfio_pci:
            cpu_arg = f"{cpu_arg},hv_vendor_id=KosmioOS,kvm=off"
    elif mode in ("winxp", "win2000"):
        if Path("/dev/kvm").exists():
            cpu_arg = f"{cpu_arg},hv_relaxed,hv_vapic,hv_spinlocks=0x1fff"
            if vfio_pci:
                cpu_arg = f"{cpu_arg},hv_vendor_id=KosmioOS,kvm=off"
        elif vfio_pci:
            cpu_arg = f"{cpu_arg},hv_vendor_id=KosmioOS,kvm=off"
    cmd.extend(["-cpu", cpu_arg, "-smp", str(cpus), "-m", f"{ram}M", "-rtc", "base=localtime"])

    # Grafik: Cirrus SVGA (Win 3.11), VMware SVGA-II (Win 9x/ME/2000/XP/Vista) oder PCIe/VFIO GPU-Passthrough
    if vfio_pci:
        if use_q35_pcie:
            cmd.extend([
                "-vga", "none",
                "-device", "pcie-root-port,id=pcie.1,slot=1,chassis=1",
                "-device", f"vfio-pci,host={vfio_pci},bus=pcie.1,multifunction=on,x-vga=on",
            ])
            if vfio_audio:
                cmd.extend(["-device", f"vfio-pci,host={vfio_audio},bus=pcie.1"])
        else:
            cmd.extend(["-vga", "none", "-device", f"vfio-pci,host={vfio_pci},multifunction=on"])
            if vfio_audio:
                cmd.extend(["-device", f"vfio-pci,host={vfio_audio}"])
    else:
        vram = int(cfg.get("vram_mb", spec["vram_mb"]))
        vga_dev = str(spec.get("vga", "vmware-svga"))
        cmd.extend(["-device", f"{vga_dev},vgamem_mb={vram}", "-display", "gtk,gl=on"])

    # Festplatte (IDE für 100 % treiberfreies Win 3.11 / 9x / ME / 2000 / XP / Vista Setup)
    cmd.extend(["-drive", f"file={cfg['disk_path']},format=qcow2,if=ide,index=0,media=disk"])

    # Optionales Bootdisketten-Image (DOS 6.22 / Windows 3.11 / Windows 95)
    floppy_path = cfg.get("floppy_path")
    if floppy_path:
        cmd.extend(["-fda", str(floppy_path)])

    # Bring-Your-Own Windows ISO (CD-ROM 1)
    iso_path = cfg.get("iso_path")
    if iso_path and boot_iso:
        cmd.extend(["-drive", f"file={iso_path},if=ide,index=2,media=cdrom,readonly=on"])

    # 3D-Treiber Companion ISO (SoftGPU für Win9x/ME, sonst Kosmio 3D Companion ISO)
    companion = cfg.get("companion_iso")
    if companion:
        cmd.extend(["-drive", f"file={companion},if=ide,index=3,media=cdrom,readonly=on"])

    if floppy_path and boot_iso:
        boot_order = "adc"
    elif iso_path and boot_iso:
        boot_order = "dc"
    else:
        boot_order = "cd"
    cmd.extend(["-boot", f"order={boot_order},menu=on"])

    # Klassische Audio-Hardware (SB16 + AdLib für Win3.11, SB16 + ES1370 für Win9x/ME, AC97 für Win2000/XP, Intel-HDA für Vista)
    cmd.extend(["-audiodev", "pa,id=snd0"])
    for dev in spec["audio"]:
        if dev == "sb16":
            cmd.extend(["-device", "sb16,audiodev=snd0"])
        elif dev == "adlib":
            cmd.extend(["-device", "adlib,audiodev=snd0"])
        elif dev == "ES1370":
            cmd.extend(["-device", "ES1370,audiodev=snd0"])
        elif dev == "intel-hda":
            cmd.extend(["-device", "intel-hda", "-device", "hda-duplex,audiodev=snd0"])
        else:
            cmd.extend(["-device", "AC97,audiodev=snd0"])

    # Netzwerk + automatischer Shared Folder via QEMU User-SMB (\\10.0.2.4\qemu)
    share_dir = str(cfg.get("share_dir") or default_share_dir())
    net_opt = f"user,id=net0,smb={share_dir}" if shutil.which("smbd") else "user,id=net0"
    cmd.extend(["-netdev", net_opt, "-device", f"{spec['nic']},netdev=net0"])

    # USB-Maus/Tablet & optionales direktes USB-Geräte-Durchreichen (Gamepads, Lenkräder, USB-DACs)
    usb_hosts: list[str] = [str(u).strip().lower() for u in (cfg.get("usb_hosts") or []) if USB_ID_RE.match(str(u).strip())]
    has_usb_bus = mode in ("winme", "win2000", "winxp", "winvista") or bool(usb_hosts)
    if has_usb_bus:
        cmd.extend(["-device", "usb-ehci,id=usb"])
    if mode in ("winme", "win2000", "winxp", "winvista"):
        cmd.extend(["-device", "usb-tablet,bus=usb.0"])
    for vid_pid in usb_hosts:
        vid, pid = vid_pid.split(":", 1)
        cmd.extend(["-device", f"usb-host,bus=usb.0,vendorid=0x{vid},productid=0x{pid}"])

    return cmd


def build_vbox_commands(cfg: dict[str, Any]) -> list[list[str]]:
    spec = OS_MODES[str(cfg["mode"])]
    name = str(cfg["name"])
    vdi_path = str(Path(cfg["disk_path"]).with_suffix(".vdi"))
    ram = min(int(cfg.get("ram_mb", spec["ram_mb"])), int(spec["max_ram_mb"]))
    vram = int(cfg.get("vram_mb", spec["vram_mb"]))
    audio_ctrl = "sb16" if cfg["mode"] in ("win311", "win95", "win98se", "winme") else ("hda" if cfg["mode"] == "winvista" else "ac97")
    modify_cmd = [
        "VBoxManage", "modifyvm", name,
        "--memory", str(ram),
        "--cpus", str(cfg.get("vcpus", spec["vcpus"])),
        "--vram", str(vram),
        "--graphicscontroller", str(spec.get("vbox_vga", "vboxvga")),
        "--audio-enabled", "on",
        "--audio-controller", audio_ctrl,
        "--nic1", "nat",
        "--boot1", "floppy" if cfg.get("floppy_path") else "dvd",
        "--boot2", "dvd" if cfg.get("floppy_path") else "disk",
        "--boot3", "disk",
    ]
    if spec.get("vbox_3d"):
        modify_cmd.extend(["--accelerate-3d", "on"])
    if cfg["mode"] == "winvista":
        modify_cmd.extend(["--ioapic", "on", "--hpet", "on"])
    cmds: list[list[str]] = [
        ["VBoxManage", "createvm", "--name", name, "--ostype", str(spec["vbox_ostype"]), "--register"],
        modify_cmd,
        ["VBoxManage", "createmedium", "disk", "--filename", vdi_path, "--size", str(int(cfg.get("disk_gb", spec["disk_gb"])) * 1024)],
        ["VBoxManage", "storagectl", name, "--name", "IDE", "--add", "ide", "--controller", "PIIX4"],
        ["VBoxManage", "storageattach", name, "--storagectl", "IDE", "--port", "0", "--device", "0", "--type", "hdd", "--medium", vdi_path],
    ]
    if cfg.get("floppy_path"):
        cmds.append(["VBoxManage", "storagectl", name, "--name", "Floppy", "--add", "floppy"])
        cmds.append(["VBoxManage", "storageattach", name, "--storagectl", "Floppy", "--port", "0", "--device", "0", "--type", "fdd", "--medium", str(cfg["floppy_path"])])
    if cfg.get("iso_path"):
        cmds.append(["VBoxManage", "storageattach", name, "--storagectl", "IDE", "--port", "1", "--device", "0", "--type", "dvddrive", "--medium", str(cfg["iso_path"])])
    if cfg.get("companion_iso"):
        cmds.append(["VBoxManage", "storageattach", name, "--storagectl", "IDE", "--port", "1", "--device", "1", "--type", "dvddrive", "--medium", str(cfg["companion_iso"])])
    if cfg.get("share_dir"):
        cmds.append(["VBoxManage", "sharedfolder", "add", name, "--name", "KosmioShare", "--hostpath", str(cfg["share_dir"]), "--automount"])
    usb_hosts: list[str] = [str(u).strip().lower() for u in (cfg.get("usb_hosts") or []) if USB_ID_RE.match(str(u).strip())]
    if usb_hosts:
        modify_cmd.extend(["--usb-ehci", "on"])
        for idx, vid_pid in enumerate(usb_hosts):
            vid, pid = vid_pid.split(":", 1)
            cmds.append([
                "VBoxManage", "usbfilter", "add", str(idx),
                "--target", name,
                "--name", f"KosmioUSB-{idx}",
                "--vendorid", vid,
                "--productid", pid,
            ])
    return cmds


def cmd_create(
    name: str,
    mode: str,
    iso_path: Path,
    backend: str,
    ram_mb: int | None,
    vcpus: int | None,
    disk_gb: int | None,
    vfio_pci: str | None,
    dry_run: bool,
    home: Path | None = None,
    floppy_path: Path | None = None,
    dx10_mode: str = "auto",
    vfio_audio: str | None = None,
    usb_hosts: list[str] | None = None,
) -> int:
    spec = OS_MODES[mode]
    safe = _safe_name(name)
    vdir = _vm_dir(safe, home)
    disk_path = vdir / f"{safe}.qcow2"
    share_dir = default_share_dir(home)
    drivers_dir = default_base_dir(home) / "drivers"

    # Bei Win9x/ME direkt SoftGPU-ISO einhängen falls heruntergeladen, sonst Kosmio Companion ISO
    softgpu_iso = drivers_dir / "softgpu-win9x-sm3.iso"
    comp_iso = softgpu_iso if (mode in ("win95", "win98se", "winme") and softgpu_iso.exists()) else _companion_iso_path(home)
    resolved_dx10 = resolve_vista_dx10_mode(mode, backend, vfio_pci, dx10_mode)
    clean_usb = [u.strip().lower() for u in (usb_hosts or []) if USB_ID_RE.match(u.strip())]

    cfg: dict[str, Any] = {
        "name": safe,
        "mode": mode,
        "backend": backend,
        "label": spec["label"],
        "gpu_stack": spec["gpu_stack"],
        "dx10_mode": resolved_dx10,
        "iso_path": str(iso_path),
        "floppy_path": str(floppy_path) if floppy_path else None,
        "companion_iso": str(comp_iso),
        "disk_path": str(disk_path),
        "share_dir": str(share_dir),
        "ram_mb": min(int(ram_mb or spec["ram_mb"]), int(spec["max_ram_mb"])),
        "vcpus": int(vcpus or spec["vcpus"]),
        "disk_gb": int(disk_gb or spec["disk_gb"]),
        "vram_mb": int(spec["vram_mb"]),
        "vfio_pci": vfio_pci,
        "vfio_audio": vfio_audio,
        "usb_hosts": clean_usb,
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }

    print(f"[WinLegacy] Erstelle '{safe}' ({spec['label']}) via {backend.upper()}")
    print(f"  BYO-ISO      : {iso_path}")
    sm_label = "DirectX 10 / 10.1 (Shader Model 4.0/4.1) & SM 3.0" if mode == "winvista" else "Shader Model 3.0 fähig"
    print(f"  3D-Grafik    : {spec['gpu_stack']} (VRAM: {cfg['vram_mb']} MB, {sm_label})")
    if resolved_dx10:
        print(f"  Vista DX10   : {resolved_dx10} — {VISTA_DX10_MODES[resolved_dx10]}")
    if clean_usb:
        print(f"  USB-Passthr. : {', '.join(clean_usb)}")
    print(f"  Disk / Share : {disk_path} ({cfg['disk_gb']} GB) | Share: {share_dir}")
    if backend == "qemu":
        print(f"  Startbefehl  : {' '.join(build_qemu_command(cfg, boot_iso=True))}")
    else:
        for c in build_vbox_commands(cfg):
            print(f"  $ {' '.join(c)}")

    if dry_run:
        return 0

    vdir.mkdir(parents=True, exist_ok=True)
    share_dir.mkdir(parents=True, exist_ok=True)
    if not comp_iso.exists():
        cmd_build_3d_iso(mode, comp_iso, dry_run=False, home=home)

    if backend == "qemu":
        if shutil.which("qemu-img") and not disk_path.exists():
            subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{cfg['disk_gb']}G"], check=False)
    else:
        if not shutil.which("VBoxManage"):
            print("[HINWEIS] VBoxManage ist nicht installiert — Profil gespeichert; für sofortigen Start nutze --backend qemu oder installiere VirtualBox.")
        else:
            for c in build_vbox_commands(cfg):
                subprocess.run(c, check=False)

    cfg_path = vdir / "vm-config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"[WinLegacy] Konfiguration gespeichert: {cfg_path}")
    return 0


def cmd_start(name: str, no_iso: bool, dry_run: bool, home: Path | None = None) -> int:
    cfg_path = _vm_dir(name, home) / "vm-config.json"
    if not cfg_path.exists():
        print(f"[FEHLER] VM '{name}' nicht gefunden ({cfg_path}).", file=sys.stderr)
        return 1
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("backend") == "virtualbox":
        cmd = ["VBoxManage", "startvm", cfg["name"], "--type", "gui"]
    else:
        cmd = build_qemu_command(cfg, boot_iso=not no_iso)
    print(f"[WinLegacy] Starte '{cfg['name']}':\n  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(cmd[0]):
        print(f"[FEHLER] Hypervisor '{cmd[0]}' ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_snapshot(name: str, action: str, snap_name: str, dry_run: bool, home: Path | None = None) -> int:
    cfg_path = _vm_dir(name, home) / "vm-config.json"
    if not cfg_path.exists():
        print(f"[FEHLER] VM '{name}' nicht gefunden.", file=sys.stderr)
        return 1
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    disk = cfg["disk_path"]
    if action == "create":
        cmd = ["qemu-img", "snapshot", "-c", snap_name, disk]
    elif action == "apply":
        cmd = ["qemu-img", "snapshot", "-a", snap_name, disk]
    else:
        cmd = ["qemu-img", "snapshot", "-l", disk]
    print(f"[WinLegacy/Snapshot] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("qemu-img"):
        print("[FEHLER] qemu-img ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def list_vms(home: Path | None = None) -> list[dict[str, Any]]:
    base = default_base_dir(home)
    if not base.exists():
        return []
    vms: list[dict[str, Any]] = []
    for cfg_file in sorted(base.glob("*/vm-config.json")):
        try:
            vms.append(json.loads(cfg_file.read_text(encoding="utf-8")))
        except Exception:
            continue
    return vms


def games_catalog_path(home: Path | None = None) -> Path:
    return default_base_dir(home) / "games.json"


def host_applications_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local" / "share" / "applications"


def _slugify_game_id(vm_name: str, title: str) -> str:
    raw = f"{vm_name}-{title}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    return slug[:64] or "winlegacy-game"


def game_desktop_path(game_id: str, home: Path | None = None) -> Path:
    return host_applications_dir(home) / f"kosmio-winlegacy-game-{game_id}.desktop"


def load_games(home: Path | None = None) -> list[dict[str, Any]]:
    p = games_catalog_path(home)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data.get("games", [])) if isinstance(data, dict) else []
    except Exception:
        return []


def save_games(games: list[dict[str, Any]], home: Path | None = None) -> None:
    p = games_catalog_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"games": games}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _short_era_label(mode: str) -> str:
    short = {
        "win311": "Win 3.11 / DOS",
        "win95": "Windows 95",
        "win98se": "Windows 98 SE",
        "winme": "Windows ME",
        "win2000": "Windows 2000",
        "winxp": "Windows XP SP3",
        "winvista": "Windows Vista • DX10",
    }
    return short.get(mode, "Windows Legacy")


def render_game_desktop_entry(entry: dict[str, Any]) -> str:
    era = _short_era_label(str(entry.get("mode", "winxp")))
    title = str(entry["title"]).replace("\n", " ").strip()
    vm = str(entry["vm"])
    exe = str(entry["exe"]).replace("\n", " ").strip()
    icon = str(entry.get("icon") or "applications-games")
    gid = str(entry["id"])
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={title} ({era})\n"
        f"Comment=Startet '{title}' in Kosmio Windows Legacy VM '{vm}' ({exe})\n"
        f"Exec=/usr/local/bin/kosmio-winlegacy launch-game --id {gid}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Game;Emulator;X-Kosmio-WinLegacy;\n"
        f"Keywords=Windows;Legacy;Retro;BYO;{vm};{entry.get('mode', 'winxp')};{title};\n"
        "StartupNotify=true\n"
        f"X-Kosmio-WinLegacy-ID={gid}\n"
        f"X-Kosmio-WinLegacy-VM={vm}\n"
        f"X-Kosmio-WinLegacy-Exe={exe}\n"
    )


def _refresh_host_desktop_db(home: Path | None = None) -> None:
    app_dir = host_applications_dir(home)
    upd = shutil.which("update-desktop-database")
    if upd and app_dir.exists():
        subprocess.run([upd, str(app_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def cmd_add_game(
    vm_name: str,
    title: str,
    exe_path: str,
    args_str: str = "",
    workdir: str = "",
    icon: str = "applications-games",
    dry_run: bool = False,
    home: Path | None = None,
) -> int:
    safe_vm = _safe_name(vm_name)
    vm_cfg_path = _vm_dir(safe_vm, home) / "vm-config.json"
    mode = "winxp"
    if vm_cfg_path.exists():
        try:
            mode = str(json.loads(vm_cfg_path.read_text(encoding="utf-8")).get("mode", "winxp"))
        except Exception:
            mode = "winxp"

    gid = _slugify_game_id(safe_vm, title)
    if not workdir and "\\" in exe_path:
        workdir = exe_path.rsplit("\\", 1)[0]
    entry: dict[str, Any] = {
        "id": gid,
        "vm": safe_vm,
        "mode": mode,
        "title": title.strip(),
        "exe": exe_path.strip(),
        "args": args_str.strip(),
        "workdir": workdir.strip(),
        "icon": icon.strip() or "applications-games",
        "desktop_file": str(game_desktop_path(gid, home)),
        "added_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    desk_path = game_desktop_path(gid, home)
    print(f"[WinLegacy/Startmenü] Registriere '{entry['title']}' (VM: {safe_vm} / {_short_era_label(mode)}) -> {desk_path}")
    if dry_run:
        return 0

    games = [g for g in load_games(home) if g.get("id") != gid]
    games.append(entry)
    save_games(games, home)
    desk_path.parent.mkdir(parents=True, exist_ok=True)
    desk_path.write_text(render_game_desktop_entry(entry), encoding="utf-8", newline="\n")
    _refresh_host_desktop_db(home)
    return 0


def cmd_list_games(as_json: bool, vm_filter: str | None = None, home: Path | None = None) -> int:
    games = load_games(home)
    if vm_filter:
        sf = _safe_name(vm_filter)
        games = [g for g in games if g.get("vm") == sf]
    enriched: list[dict[str, Any]] = []
    for g in games:
        dp = Path(g.get("desktop_file") or game_desktop_path(str(g["id"]), home))
        enriched.append({**g, "in_host_startmenu": dp.exists()})
    if as_json:
        print(json.dumps({"count": len(enriched), "applications_dir": str(host_applications_dir(home)), "games": enriched}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio OS Windows Legacy Spiele im Host-Startmenü ({len(enriched)}) ===")
    print(f"Startmenü-Ordner : {host_applications_dir(home)}")
    for g in enriched:
        state = "OK" if g["in_host_startmenu"] else "Fehlt (sync-games ausführen)"
        print(f"  - [{g['id']}] {g['title']} ({_short_era_label(str(g.get('mode', 'winxp')))} | VM: {g['vm']}) -> {g['exe']} [{state}]")
    return 0


def cmd_remove_game(game_id: str, dry_run: bool = False, home: Path | None = None) -> int:
    games = load_games(home)
    target = [g for g in games if g.get("id") == game_id]
    if not target:
        print(f"[FEHLER] Spiel-ID '{game_id}' nicht gefunden.", file=sys.stderr)
        return 1
    desk = game_desktop_path(game_id, home)
    print(f"[WinLegacy/Startmenü] Entferne '{target[0]['title']}' ({desk})")
    if dry_run:
        return 0
    save_games([g for g in games if g.get("id") != game_id], home)
    if desk.exists():
        desk.unlink()
    _refresh_host_desktop_db(home)
    return 0


def cmd_sync_games(vm_override: str | None = None, dry_run: bool = False, home: Path | None = None) -> int:
    share_root = default_share_dir(home)
    menu_dir = share_root / "host-menu"
    imported = 0
    existing_vms = {v["name"]: v for v in list_vms(home)}
    fallback_vm = _safe_name(vm_override) if vm_override else (next(iter(existing_vms.keys()), "winxp-gaming"))

    if menu_dir.exists():
        for mf in sorted(menu_dir.iterdir()):
            if not mf.is_file():
                continue
            vm_name = _safe_name(vm_override or mf.stem)
            if mf.suffix.lower() == ".json":
                try:
                    raw = json.loads(mf.read_text(encoding="utf-8"))
                    items = raw.get("games", raw) if isinstance(raw, dict) else raw
                    for item in items:
                        if isinstance(item, dict) and item.get("title") and item.get("exe"):
                            cmd_add_game(
                                str(item.get("vm") or vm_name),
                                str(item["title"]),
                                str(item["exe"]),
                                str(item.get("args", "")),
                                str(item.get("workdir", "")),
                                str(item.get("icon", "applications-games")),
                                dry_run=dry_run,
                                home=home,
                            )
                            imported += 1
                except Exception as exc:
                    print(f"[WARNUNG] Konnte {mf} nicht lesen: {exc}")
            elif mf.suffix.lower() == ".tsv":
                for line in mf.read_text(encoding="utf-8", errors="ignore").splitlines():
                    ln = line.strip()
                    if not ln or ln.startswith("#"):
                        continue
                    parts = line.split("\t")
                    if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
                        cmd_add_game(
                            vm_name,
                            parts[0].strip(),
                            parts[1].strip(),
                            parts[2].strip() if len(parts) > 2 else "",
                            parts[3].strip() if len(parts) > 3 else "",
                            dry_run=dry_run,
                            home=home,
                        )
                        imported += 1

    # Auch direkt im Shared Folder abgelegte Spiele unter Games/*.exe optional erkennen
    shared_games_dir = share_root / "Games"
    if shared_games_dir.exists():
        for exe_file in sorted(shared_games_dir.rglob("*.exe")):
            if exe_file.name.lower().startswith(("unins", "setup", "install")):
                continue
            rel = exe_file.relative_to(share_root)
            win_rel = "\\\\10.0.2.4\\qemu\\" + "\\".join(rel.parts)
            title = exe_file.parent.name if exe_file.parent != shared_games_dir else exe_file.stem
            cmd_add_game(fallback_vm, title, win_rel, dry_run=dry_run, home=home)
            imported += 1

    # Bestehende Katalog-Einträge sicher im Host-Startmenü nachziehen
    if not dry_run:
        for g in load_games(home):
            dp = game_desktop_path(str(g["id"]), home)
            if not dp.exists():
                dp.parent.mkdir(parents=True, exist_ok=True)
                dp.write_text(render_game_desktop_entry(g), encoding="utf-8", newline="\n")
        _refresh_host_desktop_db(home)

    print(f"[WinLegacy/Startmenü] Synchronisation abgeschlossen: {imported} neue/aktualisierte Spiele aus {menu_dir} im Host-Startmenü.")
    return 0


def cmd_launch_game(game_id: str, dry_run: bool = False, home: Path | None = None) -> int:
    games = [g for g in load_games(home) if g.get("id") == game_id]
    if not games:
        print(f"[FEHLER] Registriertes Spiel '{game_id}' nicht gefunden.", file=sys.stderr)
        return 1
    g = games[0]
    vm = str(g["vm"])
    launch_dir = default_share_dir(home) / "launch" / vm
    bat_path = launch_dir / "autolaunch.bat"
    meta_path = launch_dir / "autolaunch.json"
    workdir = str(g.get("workdir") or "")
    exe = str(g["exe"])
    args_str = str(g.get("args") or "")
    start_line = f'start "" /D "{workdir}" "{exe}" {args_str}'.strip() if workdir else f'start "" "{exe}" {args_str}'.strip()
    bat_content = (
        "@echo off\r\n"
        f"rem Kosmio OS Host-Startmenue Auto-Launch: {g['title']}\r\n"
        f"{start_line}\r\n"
    )
    print(f"[WinLegacy/Launch] Starte Host-Startmenü-Spiel '{g['title']}' in VM '{vm}' ({exe})")
    if not dry_run:
        launch_dir.mkdir(parents=True, exist_ok=True)
        bat_path.write_text(bat_content, encoding="utf-8")
        meta_path.write_text(
            json.dumps({"id": game_id, "vm": vm, "title": g["title"], "exe": exe, "args": args_str, "workdir": workdir}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    else:
        print(f"  [Auto-Launch-Skript] {bat_path}: {start_line}")
    return cmd_start(vm, no_iso=True, dry_run=dry_run, home=home)


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    vms = list_vms(home)
    games = load_games(home)
    payload: dict[str, Any] = {
        "tool": "Kosmio Windows 3.11 / 9x / ME / 2000 / XP / Vista Mode (DirectX 9.0c SM 3.0 & Vista DirectX 10 / 10.1)",
        "qemu_x86_64_installed": bool(shutil.which("qemu-system-x86_64")),
        "qemu_i386_installed": bool(shutil.which("qemu-system-i386")),
        "virtualbox_installed": bool(shutil.which("VBoxManage")),
        "kvm_available": Path("/dev/kvm").exists(),
        "mkisofs_installed": bool(shutil.which("mkisofs") or shutil.which("genisoimage")),
        "samba_share_ready": bool(shutil.which("smbd")),
        "supported_modes": list(OS_MODES.keys()),
        "vista_dx10_modes": list(VISTA_DX10_MODES.keys()),
        "vm_count": len(vms),
        "vms": [{"name": v["name"], "mode": v["mode"], "backend": v["backend"], "dx10_mode": v.get("dx10_mode")} for v in vms],
        "host_menu_games_count": len(games),
        "host_applications_dir": str(host_applications_dir(home)),
        "share_dir": str(default_share_dir(home)),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Windows 9x / 2000 / XP Mode (3D Shader Model 3.0) ===")
    print(f"QEMU/KVM (x86_64/i386) : {'OK' if payload['qemu_x86_64_installed'] else 'Im ISO enthalten'} (KVM: {'Aktiv' if payload['kvm_available'] else 'TCG-Fallback'})")
    print(f"VirtualBox (Optional)  : {'Installiert' if payload['virtualbox_installed'] else 'Optional (QEMU ist Standard)'}")
    print(f"3D-Companion-ISO Tools : {'OK' if payload['mkisofs_installed'] else 'Im ISO enthalten'} | SMB-Share: {'OK' if payload['samba_share_ready'] else 'Im ISO enthalten'}")
    print(f"Angelegte Legacy-VMs   : {len(vms)}")
    for v in vms:
        print(f"  - {v['name']} [{v['mode']} | {v['backend']}] -> {v.get('gpu_stack', '')}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioWinLegacyApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.WinLegacy")
            self.pt_mod = _load_passthrough_mod()
            self.scanned_gpus: list[dict[str, Any]] = []
            self.scanned_usbs: list[dict[str, Any]] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Windows 3.11 / 9x / XP / Vista Mode (DX9 SM 3.0 & Vista DX10)")
            win.set_default_size(960, 740)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # --- TAB 1: Windows-VM & 3D / DX10 ---
            sc_vm = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp = Adw.PreferencesGroup(
                title="Windows 3.11 / 9x / ME / 2000 / XP / Vista Gaming-VM (Bring-Your-Own-ISO)",
                description="SVGA-3D (SM 3.0), Vista DirectX 10 / 10.1 (WineD3D DX10 / WARP10 / VBoxSVGA WDDM / Q35 VFIO) & Shared Folder",
            )
            self.en_name = Adw.EntryRow(title="VM-Name (z. B. winvista-dx10, winxp-gaming oder win98se-retro)")
            self.en_name.set_text("winvista-dx10")
            self.mode_keys = list(OS_MODES.keys())
            self.dd_mode = Gtk.DropDown.new_from_strings([OS_MODES[k]["label"] for k in self.mode_keys])
            self.dd_mode.set_selected(self.mode_keys.index("winxp"))
            r_mode = Adw.ActionRow(title="Windows-Modus")
            r_mode.add_suffix(self.dd_mode)

            self.dd_backend = Gtk.DropDown.new_from_strings(["qemu — QEMU/KVM (Empfohlen, Arch Mainline)", "virtualbox — VirtualBox (VBoxManage)"])
            r_back = Adw.ActionRow(title="Hypervisor-Backend")
            r_back.add_suffix(self.dd_backend)

            self.dx10_keys = list(VISTA_DX10_MODES.keys())
            self.dd_dx10 = Gtk.DropDown.new_from_strings([f"{k} — {VISTA_DX10_MODES[k]}" for k in self.dx10_keys])
            r_dx10 = Adw.ActionRow(title="Windows Vista DirectX 10 / 10.1 Modus")
            r_dx10.add_suffix(self.dd_dx10)

            self.en_iso = Adw.EntryRow(title="Pfad zur eigenen Windows-ISO (Win 3.11 / 95 / 98SE / ME / 2000 / XP / Vista)")
            self.en_floppy = Adw.EntryRow(title="Optional: Bootdiskette (.img/.ima für DOS 6.22 / Win 3.11 / Win 95)")
            for w in (self.en_name, r_mode, r_back, r_dx10, self.en_iso, self.en_floppy):
                grp.add(w)
            box.append(grp)

            row_btn = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_dl = Gtk.Button(label="1. 3D/DX10-Treiberpaket laden")
            b_dl.connect("clicked", self._on_fetch_pack)
            b_mk = Gtk.Button(label="2. VM anlegen")
            b_mk.add_css_class("suggested-action")
            b_mk.connect("clicked", self._on_create)
            b_go = Gtk.Button(label="3. VM starten")
            b_go.connect("clicked", self._on_start)
            for b in (b_dl, b_mk, b_go):
                row_btn.append(b)
            box.append(row_btn)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            self.buf.set_text(
                "Bereit — wähle deine eigene Windows 3.11–Vista ISO aus.\n"
                "Tipp: Wechsle oben auf 'Hardware-Durchreichen', um erkannte PCIe-GPUs (für natives Vista DX10)\n"
                "und USB-Gamepads/Soundkarten per Klick statt Handeingabe auszuwählen.\n"
            )
            sc_log = Gtk.ScrolledWindow(min_content_height=180, vexpand=True)
            sc_log.set_child(tv)
            box.append(sc_log)
            sc_vm.set_child(box)

            # --- TAB 2: Geführtes Hardware-Durchreichen (GPU & USB) ---
            sc_pt = Gtk.ScrolledWindow()
            pt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_pt_diag = Adw.PreferencesGroup(
                title="Geführtes GPU-, HDMI-Audio- & USB-Durchreichen (VFIO / Q35 PCIe)",
                description="Erkennt IOMMU-Gruppen, Zweit-GPUs, HDMI-Audio & USB-Geräte automatisch (inkl. Boot-VGA- & Code-43-Schutz)",
            )
            self.r_pt_status = Adw.ActionRow(title="IOMMU- & VFIO-Bereitschaft", subtitle="Klicke auf 'Hardware scannen'")
            self.dd_pt_gpu = Gtk.DropDown.new_from_strings(["Kein GPU-Passthrough (Virtuelle 3D/DX10-GPU)"])
            self.dd_pt_gpu.connect("notify::selected", self._on_pt_gpu_selected)
            r_pt_gpu = Adw.ActionRow(title="Erkannte PCIe-GPU durchreichen")
            r_pt_gpu.add_suffix(self.dd_pt_gpu)
            self.r_pt_gpu_warn = Adw.ActionRow(title="GPU-Details & Boot-VGA-Schutz", subtitle="Virtuelle 3D/DX10-Grafik aktiv")
            self.en_vfio = Adw.EntryRow(title="GPU PCI-Adresse (auto-ausgefüllt, z. B. 0000:01:00.0)")
            self.en_vfio_audio = Adw.EntryRow(title="Gekoppelte GPU HDMI-Audio PCI-Adresse (auto-ausgefüllt, z. B. 0000:01:00.1)")
            self.dd_pt_usb = Gtk.DropDown.new_from_strings(["Kein USB-Gerät durchreichen"])
            self.dd_pt_usb.connect("notify::selected", self._on_pt_usb_selected)
            r_pt_usb = Adw.ActionRow(title="Erkanntes USB-Gerät (Gamepad, Lenkrad, DAC)")
            r_pt_usb.add_suffix(self.dd_pt_usb)
            self.en_usb_hosts = Adw.EntryRow(title="USB-Geräte-IDs zum Durchreichen (kommagetrennt, z. B. 045e:028e)")
            for w in (self.r_pt_status, r_pt_gpu, self.r_pt_gpu_warn, self.en_vfio, self.en_vfio_audio, r_pt_usb, self.en_usb_hosts):
                grp_pt_diag.add(w)
            pt_box.append(grp_pt_diag)

            pt_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_pt_scan = Gtk.Button(label="Hardware neu scannen")
            b_pt_scan.connect("clicked", lambda _b: self._refresh_passthrough())
            b_pt_wiz = Gtk.Button(label="Vollständigen Durchreichen-Assistenten (VFIO Setup) öffnen")
            b_pt_wiz.add_css_class("suggested-action")
            b_pt_wiz.connect("clicked", self._open_passthrough_wizard)
            pt_btns.append(b_pt_scan)
            pt_btns.append(b_pt_wiz)
            pt_box.append(pt_btns)
            sc_pt.set_child(pt_box)

            # --- TAB 3: Host-Startmenü-Spiele ---
            sc_gm = Gtk.ScrolledWindow()
            gm_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_gm_add = Adw.PreferencesGroup(
                title="BYO Windows Legacy Spiel ins Kosmio-Startmenü eintragen",
                description="Erzeugt echte COSMIC-Startmenü-Einträge (~/.local/share/applications) inkl. 1-Klick-Autostart in der VM",
            )
            self.en_gm_vm = Adw.EntryRow(title="Ziel-VM-Name (z. B. winvista-dx10 oder win98-retro)")
            self.en_gm_vm.set_text("winvista-dx10")
            self.en_gm_title = Adw.EntryRow(title="Spieltitel im Host-Startmenü (z. B. Crysis oder Age of Empires II)")
            self.en_gm_exe = Adw.EntryRow(title="Windows-Pfad zur .exe in der VM (z. B. C:\\Spiele\\Crysis\\Bin32\\Crysis.exe)")
            self.en_gm_args = Adw.EntryRow(title="Optionale Startparameter (z. B. -dx10 -fullscreen)")
            for w in (self.en_gm_vm, self.en_gm_title, self.en_gm_exe, self.en_gm_args):
                grp_gm_add.add(w)
            gm_box.append(grp_gm_add)

            gm_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_gm_add = Gtk.Button(label="Ins Host-Startmenü aufnehmen")
            b_gm_add.add_css_class("suggested-action")
            b_gm_add.connect("clicked", self._on_add_game)
            b_gm_sync = Gtk.Button(label="Aus Gast-Share (EXPORT-HOST-GAMES.bat) synchronisieren")
            b_gm_sync.connect("clicked", self._on_sync_games)
            gm_btns.append(b_gm_add)
            gm_btns.append(b_gm_sync)
            gm_box.append(gm_btns)

            self.grp_gm_list = Adw.PreferencesGroup(
                title="Im Host-Startmenü registrierte Windows Legacy Spiele",
                description="Direkt über COSMIC App-Library, Launcher oder hier mit einem Klick startbar",
            )
            self.gm_rows: list[Any] = []
            gm_box.append(self.grp_gm_list)
            sc_gm.set_child(gm_box)

            p1 = stack.add_titled(sc_vm, "vm", "Windows-VM & 3D / DX10")
            p1.set_icon_name("computer-symbolic")
            p2 = stack.add_titled(sc_pt, "passthrough", "Hardware-Durchreichen")
            p2.set_icon_name("video-display-symbolic")
            p3 = stack.add_titled(sc_gm, "games", "Startmenü-Spiele")
            p3.set_icon_name("applications-games-symbolic")

            toolbar.set_content(stack)
            win.set_content(toolbar)
            self._refresh_passthrough()
            self._refresh_games_list()
            win.present()

        def _refresh_games_list(self) -> None:
            for row in self.gm_rows:
                self.grp_gm_list.remove(row)
            self.gm_rows.clear()
            games = load_games()
            if not games:
                r = Adw.ActionRow(
                    title="Noch keine Windows Legacy Spiele im Host-Startmenü",
                    subtitle="Oben ein Spiel eintragen oder in der VM 'EXPORT-HOST-GAMES.bat' ausführen & synchronisieren",
                )
                self.grp_gm_list.add(r)
                self.gm_rows.append(r)
                return
            for g in games:
                gid = str(g["id"])
                r = Adw.ActionRow(
                    title=f"{g['title']} ({_short_era_label(str(g.get('mode', 'winxp')))})",
                    subtitle=f"VM: {g['vm']} • {g['exe']}",
                )
                b_play = Gtk.Button(label="Starten", valign=Gtk.Align.CENTER)
                b_play.add_css_class("suggested-action")
                b_play.connect("clicked", lambda _b, _gid=gid: self._on_launch_game(_gid))
                b_del = Gtk.Button(label="Entfernen", valign=Gtk.Align.CENTER)
                b_del.connect("clicked", lambda _b, _gid=gid: self._on_remove_game(_gid))
                r.add_suffix(b_play)
                r.add_suffix(b_del)
                self.grp_gm_list.add(r)
                self.gm_rows.append(r)

        def _on_add_game(self, _b: Any) -> None:
            vm = self.en_gm_vm.get_text().strip() or self.en_name.get_text().strip()
            title = self.en_gm_title.get_text().strip()
            exe = self.en_gm_exe.get_text().strip()
            args_str = self.en_gm_args.get_text().strip()
            if not vm or not title or not exe:
                self._log("[HINWEIS] Bitte VM-Name, Spieltitel und Windows-EXE-Pfad angeben.")
                return
            rc = cmd_add_game(vm, title, exe, args_str=args_str, dry_run=False)
            self._log(f"[OK] '{title}' im Kosmio Host-Startmenü eingetragen!" if rc == 0 else f"[FEHLER] Exit {rc}")
            self._refresh_games_list()

        def _on_sync_games(self, _b: Any) -> None:
            rc = cmd_sync_games(dry_run=False)
            self._log("[OK] Gast-Spiele ins Host-Startmenü synchronisiert!" if rc == 0 else f"[FEHLER] Exit {rc}")
            self._refresh_games_list()

        def _on_launch_game(self, game_id: str) -> None:
            rc = cmd_launch_game(game_id, dry_run=False)
            self._log(f"[OK] Spiel '{game_id}' gestartet." if rc == 0 else f"[FEHLER] Spiel '{game_id}' konnte nicht gestartet werden.")

        def _on_remove_game(self, game_id: str) -> None:
            cmd_remove_game(game_id, dry_run=False)
            self._refresh_games_list()

        def _refresh_passthrough(self) -> None:
            if not self.pt_mod:
                self.r_pt_status.set_subtitle("Passthrough-Scanner im ISO verfügbar (manuelle PCI-/USB-Eingabe aktiv)")
                return
            virt = self.pt_mod.detect_iommu_and_virt()
            self.r_pt_status.set_subtitle(
                f"IOMMU: {'Aktiv (' + str(virt['iommu_groups']) + ' Gruppen)' if virt['iommu_active'] else 'Inaktiv (' + virt['recommended_kernel_param'] + ')'} • VFIO: {'Geladen' if virt['vfio_loaded'] else 'Bereit'}"
            )
            self.scanned_gpus = self.pt_mod.scan_pci_gpus()
            gpu_items = ["Kein GPU-Passthrough (Virtuelle 3D/DX10-GPU)"] + [
                f"{g['pci_addr']} — {g['label']} ({'BOOT-GPU!' if g['boot_vga'] else 'Gr. ' + g['iommu_group']})"
                for g in self.scanned_gpus
            ]
            self.dd_pt_gpu.set_model(Gtk.StringList.new(gpu_items))
            self.scanned_usbs = self.pt_mod.scan_usb_devices()
            usb_items = ["Kein USB-Gerät durchreichen"] + [f"{u['vid_pid']} — {u['label']}" for u in self.scanned_usbs]
            self.dd_pt_usb.set_model(Gtk.StringList.new(usb_items))

            preset = self.pt_mod.load_preset()
            if preset.get("vfio_pci") and not self.en_vfio.get_text().strip():
                self.en_vfio.set_text(str(preset["vfio_pci"]))
            if preset.get("vfio_audio") and not self.en_vfio_audio.get_text().strip():
                self.en_vfio_audio.set_text(str(preset["vfio_audio"]))
            if preset.get("usb_hosts") and not self.en_usb_hosts.get_text().strip():
                self.en_usb_hosts.set_text(",".join(preset["usb_hosts"]))

        def _on_pt_gpu_selected(self, _dd: Any, _pspec: Any) -> None:
            idx = int(self.dd_pt_gpu.get_selected())
            if idx <= 0 or idx - 1 >= len(self.scanned_gpus):
                self.en_vfio.set_text("")
                self.en_vfio_audio.set_text("")
                self.r_pt_gpu_warn.set_subtitle("Virtuelle 3D/DX10-Grafik aktiv (kein Passthrough)")
                return
            g = self.scanned_gpus[idx - 1]
            self.en_vfio.set_text(g["pci_addr"])
            self.en_vfio_audio.set_text(g.get("audio_pci_addr") or "")
            warn = g.get("warning") or f"Zweit-GPU in IOMMU-Gruppe {g['iommu_group']} — ideal für Q35 DirectX 10 / SM 3.0!"
            self.r_pt_gpu_warn.set_subtitle(f"ID {g['vid_did']} • {warn}")

        def _on_pt_usb_selected(self, _dd: Any, _pspec: Any) -> None:
            idx = int(self.dd_pt_usb.get_selected())
            if 1 <= idx <= len(self.scanned_usbs):
                vid_pid = self.scanned_usbs[idx - 1]["vid_pid"]
                cur = [x.strip() for x in self.en_usb_hosts.get_text().split(",") if x.strip()]
                if vid_pid not in cur:
                    cur.append(vid_pid)
                    self.en_usb_hosts.set_text(",".join(cur))

        def _open_passthrough_wizard(self, _b: Any) -> None:
            exe = shutil.which("kosmio-passthrough")
            if exe:
                subprocess.Popen([exe, "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                self._log("[HINWEIS] kosmio-passthrough wird im installierten Kosmio OS direkt geöffnet.")

        def _log(self, msg: str) -> bool:
            self.buf.insert(self.buf.get_end_iter(), msg + "\n")
            return False

        def _on_fetch_pack(self, _b: Any) -> None:
            self._log("[WinLegacy] Lade SoftGPU, Mesa3D, dgVoodoo2 & WineD3D Vista DX10 im Hintergrund...")

            def worker() -> None:
                rc = cmd_fetch_3d_pack(False)
                GLib.idle_add(self._log, "[OK] 3D/DX10-Treiberpaket & Companion-ISO bereit!" if rc == 0 else f"[FEHLER] Exit {rc}")

            threading.Thread(target=worker, daemon=True).start()

        def _on_create(self, _b: Any) -> None:
            name = self.en_name.get_text().strip()
            iso = self.en_iso.get_text().strip()
            if not name or not iso:
                self._log("[HINWEIS] Bitte VM-Name und Pfad zur eigenen Windows-ISO angeben.")
                return
            mode = self.mode_keys[int(self.dd_mode.get_selected())]
            backend = "virtualbox" if int(self.dd_backend.get_selected()) == 1 else "qemu"
            dx10_mode = self.dx10_keys[int(self.dd_dx10.get_selected())]
            vfio = self.en_vfio.get_text().strip() or None
            vfio_audio = self.en_vfio_audio.get_text().strip() or None
            usb_hosts = [x.strip() for x in self.en_usb_hosts.get_text().split(",") if x.strip()]
            floppy_raw = self.en_floppy.get_text().strip()
            floppy = Path(floppy_raw).expanduser() if floppy_raw else None
            rc = cmd_create(
                name, mode, Path(iso).expanduser(), backend, None, None, None, vfio, False,
                floppy_path=floppy, dx10_mode=dx10_mode, vfio_audio=vfio_audio, usb_hosts=usb_hosts,
            )
            self._log(f"[OK] VM '{name}' ({mode}, {backend}) angelegt." if rc == 0 else f"[FEHLER] Exit {rc}")

        def _on_start(self, _b: Any) -> None:
            name = self.en_name.get_text().strip()
            if not name:
                return
            rc = cmd_start(name, False, False)
            self._log(f"[OK] VM '{name}' gestartet." if rc == 0 else f"[FEHLER] VM '{name}' konnte nicht gestartet werden.")

    return int(KosmioWinLegacyApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-winlegacy",
        description="Kosmio OS Windows 9x / 2000 / XP Mode mit 3D (DirectX 9.0c / Shader Model 3.0 & älter)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Windows 9x / XP Mode Assistent öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Hypervisor-, 3D- & VM-Status anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_cr = sub.add_parser("create", help="Neue Windows 3.11 / 95 / 98SE / ME / 2000 / XP / Vista VM aus eigener ISO anlegen")
    p_cr.add_argument("--name", required=True)
    p_cr.add_argument("--mode", choices=list(OS_MODES.keys()), default="winxp")
    p_cr.add_argument("--iso", type=Path, required=True, help="Pfad zur eigenen Windows-Installations-ISO")
    p_cr.add_argument("--floppy", type=Path, default=None, help="Optionales Bootdisketten-Image (.img/.ima für DOS/Win 3.11/95)")
    p_cr.add_argument("--backend", choices=["qemu", "virtualbox"], default="qemu")
    p_cr.add_argument("--ram-mb", type=int, default=None)
    p_cr.add_argument("--vcpus", type=int, default=None)
    p_cr.add_argument("--disk-gb", type=int, default=None)
    p_cr.add_argument("--dx10-mode", choices=list(VISTA_DX10_MODES.keys()), default="auto", help="DirectX 10 / 10.1 Modus für Windows Vista")
    p_cr.add_argument("--vfio-pci", default=None, help="Optionale PCI-ID für echtes Hardware-GPU-Passthrough")
    p_cr.add_argument("--vfio-audio", default=None, help="Optionale HDMI-Audio PCI-ID der durchgereichten GPU")
    p_cr.add_argument("--usb-host", action="append", default=[], help="Optionales USB-Gerät (VID:PID, mehrfach möglich) direkt durchreichen")
    p_cr.add_argument("--home", type=Path, default=None)

    p_pt = sub.add_parser("scan-passthrough", help="Erkannte PCIe-GPUs, IOMMU-Gruppen & USB-Geräte fürs Durchreichen auflisten")
    p_pt.add_argument("--json", action="store_true")
    p_pt.add_argument("--sysfs", type=Path, default=Path("/sys"))
    p_pt.add_argument("--procfs", type=Path, default=Path("/proc"))
    p_pt.add_argument("--home", type=Path, default=None)

    p_go = sub.add_parser("start", help="Bestehende Windows 9x / 2000 / XP VM starten")
    p_go.add_argument("--name", required=True)
    p_go.add_argument("--no-iso", action="store_true", help="Direkt von Festplatte ohne Installations-ISO booten")
    p_go.add_argument("--home", type=Path, default=None)

    p_3d = sub.add_parser("build-3d-iso", help="3D-Treiber-Companion-ISO (Shader Model 3.0) erzeugen")
    p_3d.add_argument("--mode", choices=list(OS_MODES.keys()), default="winxp")
    p_3d.add_argument("--output", type=Path, default=None)
    p_3d.add_argument("--home", type=Path, default=None)

    p_ft = sub.add_parser("fetch-3d-pack", help="SoftGPU (Win9x SM 3.0) & Mesa3D (XP/2000) herunterladen & ISO bauen")
    p_ft.add_argument("--home", type=Path, default=None)

    p_sn = sub.add_parser("snapshot", help="QCOW2-Spielstand-/System-Snapshot erstellen, anwenden oder auflisten")
    p_sn.add_argument("--name", required=True)
    p_sn.add_argument("--action", choices=["create", "apply", "list"], default="list")
    p_sn.add_argument("--snap", default="clean-install")
    p_sn.add_argument("--home", type=Path, default=None)

    p_ag = sub.add_parser("add-game", help="BYO Windows Legacy Spiel ins Host-Startmenü (~/.local/share/applications) aufnehmen")
    p_ag.add_argument("--vm", required=True, help="Name der Windows-Legacy-VM")
    p_ag.add_argument("--title", required=True, help="Anzeigename im Host-Startmenü")
    p_ag.add_argument("--exe", required=True, help="Windows-Pfad zur Spiel-.exe innerhalb der VM")
    p_ag.add_argument("--args", default="", help="Optionale Startparameter")
    p_ag.add_argument("--workdir", default="", help="Optionales Windows-Arbeitsverzeichnis")
    p_ag.add_argument("--icon", default="applications-games", help="Icon-Name oder Pfad")
    p_ag.add_argument("--home", type=Path, default=None)

    p_lg = sub.add_parser("list-games", help="Alle im Host-Startmenü registrierten Windows Legacy Spiele auflisten")
    p_lg.add_argument("--json", action="store_true")
    p_lg.add_argument("--vm", default=None)
    p_lg.add_argument("--home", type=Path, default=None)

    p_rg = sub.add_parser("remove-game", help="Windows Legacy Spiel aus dem Host-Startmenü entfernen")
    p_rg.add_argument("--id", required=True, help="Spiel-ID aus list-games")
    p_rg.add_argument("--home", type=Path, default=None)

    p_sg = sub.add_parser("sync-games", help="Spiele aus dem VM-Shared-Folder (host-menu/*.json|*.tsv & Games/) ins Host-Startmenü synchronisieren")
    p_sg.add_argument("--vm", default=None, help="Optionaler Standard-VM-Name")
    p_sg.add_argument("--home", type=Path, default=None)

    p_ln = sub.add_parser("launch-game", help="Registriertes Windows Legacy Spiel direkt aus dem Host-Startmenü starten")
    p_ln.add_argument("--id", required=True, help="Spiel-ID")
    p_ln.add_argument("--home", type=Path, default=None)

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    known_flags = {"--vm", "--title", "--exe", "--args", "--workdir", "--icon", "--home", "--dry-run", "--gui", "--help", "-h"}
    norm_argv: list[str] = []
    i = 0
    while i < len(raw_argv):
        tok = raw_argv[i]
        if tok == "--args" and i + 1 < len(raw_argv) and raw_argv[i + 1].startswith("-") and raw_argv[i + 1] not in known_flags:
            norm_argv.append(f"--args={raw_argv[i + 1]}")
            i += 2
            continue
        norm_argv.append(tok)
        i += 1

    args = parser.parse_args(norm_argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[WinLegacy] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "create":
        return cmd_create(
            args.name, args.mode, args.iso.expanduser(), args.backend,
            args.ram_mb, args.vcpus, args.disk_gb, args.vfio_pci, args.dry_run, args.home,
            args.floppy.expanduser() if args.floppy else None,
            dx10_mode=args.dx10_mode,
            vfio_audio=args.vfio_audio,
            usb_hosts=args.usb_host,
        )
    if args.command == "scan-passthrough":
        pt_mod = _load_passthrough_mod()
        if not pt_mod:
            print("[FEHLER] Passthrough-Scanner nicht gefunden.", file=sys.stderr)
            return 1
        return int(pt_mod.cmd_scan(args.json, args.sysfs, args.procfs, args.home))
    if args.command == "start":
        return cmd_start(args.name, args.no_iso, args.dry_run, args.home)
    if args.command == "build-3d-iso":
        out = args.output.expanduser() if args.output else _companion_iso_path(args.home)
        return cmd_build_3d_iso(args.mode, out, args.dry_run, args.home)
    if args.command == "fetch-3d-pack":
        return cmd_fetch_3d_pack(args.dry_run, args.home)
    if args.command == "snapshot":
        return cmd_snapshot(args.name, args.action, args.snap, args.dry_run, args.home)
    if args.command == "add-game":
        return cmd_add_game(args.vm, args.title, args.exe, args.args, args.workdir, args.icon, args.dry_run, args.home)
    if args.command == "list-games":
        return cmd_list_games(args.json, args.vm, args.home)
    if args.command == "remove-game":
        return cmd_remove_game(args.id, args.dry_run, args.home)
    if args.command == "sync-games":
        return cmd_sync_games(args.vm, args.dry_run, args.home)
    if args.command == "launch-game":
        return cmd_launch_game(args.id, args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

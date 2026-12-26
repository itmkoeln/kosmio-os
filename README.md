# Kosmio OS — *Ein Kosmos. Alle Welten.*

[![Mainline ISO Build & Audit](https://github.com/itmkoeln/kosmio-os/actions/workflows/build-iso-mainline.yml/badge.svg)](https://github.com/itmkoeln/kosmio-os/actions/workflows/build-iso-mainline.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-00E5FF.svg)](LICENSE)

**Aktuelles Release:** `2026.79.3` — Esperanto-Codename **„Erinaco“** *(Igel)*  
**Copyright © 2026 Thomas Müller (itm)**

**Kosmio OS** ist ein modernes Linux-Derivat auf Basis von **Arch Mainline** und der **COSMIC Desktop-Umgebung (Wayland)** mit 462 verifizierten offiziellen Arch-Paketen, vorinstalliertem **GirAncora v1.23.0** (MIT, optisch live an alle Kosmio-Oberflächen-Themes angeglichen) & **LuxoraView v1.33.0** (MIT, Standard-Fotoviewer), First-Install On-Demand-Nachlade-Assistent (`kosmio-first-run --gui`) für alle nicht mitverteilten EULA-Apps & Suiten (Vivaldi, Discord, Steam, Docker Desktop, Creative/Dev/Office/Pro-Audio/QEMU/Ollama), 250 eigenen System- & Studio-Werkzeugen, 437 Aktionen im GTK4/Libadwaita **Kosmio Control Center** (inkl. Live-Suche & Favoriten), 5 vorkonfigurierten COSMIC-Startmenü-App-Ordnern, 11 OS-Oberflächen-Themes (Light & Dark), 79 Esperanto-Tier-Bootscreens & 632 echten Tier-Wallpapers, atomarem Btrfs A/B In-Place-Upgrade, 3-Runden-Audit-Gate (`0` Stubs, `110/110` Tests) sowie integrierten Subsystemen für **Android (Waydroid)**, **macOS (Darling + KVM)**, **Classic Mac OS (PPC/68k)**, **iOS/iDroid (ARM64)**, **DOSBox/ScummVM/RetroArch** und **Windows (Wine/Proton + BYO Win 3.11–Vista 3D/DX10)**.

---

## Highlights & Architektur

- **Basis:** Arch Linux Mainline (`linux`), COSMIC Desktop (Wayland), PipeWire/WirePlumber, Btrfs mit Snapper-Zeitreise, LUKS2 + TPM2, UEFI Secure Boot (`sbctl`), AppArmor & `firewalld`
- **Kosmio Control Center (`kosmio-control`):** Zentrale GTK4/Libadwaita-Steuerung mit Live-Suche, Favoriten (★), Verlauf & 434 verdrahteten Aktionen
- **Multi-OS-Welten (`kosmio-worlds`):** Android, macOS, Classic Mac OS, Windows (Wine/Proton/DXVK/VKD3D & BYO Legacy 3.11–Vista mit 3D/DX9/DX10 & GPU-/USB-Passthrough), iOS/iDroid & DOS/Retro
- **Unified Software-Center (`kosmio-store`):** Arch/Pacman, Flathub, Snap, `.AppImage`, `.deb` & `.rpm` mit automatischem Pre-Install Btrfs-Snapshot & 1-Klick-Undo
- **Permanent 3-Round Release Audit (`kosmio-audit`):** Prüft Syntax, LF-Zeilenenden, 0 Stubs/Mockups, 0 Dummy-Commands, Paket-Integrität, KCC-/ISO-Verdrahtung und alle **110 Regressionstests** ([docs/AUDIT_REPORT.md](docs/AUDIT_REPORT.md))
- **First-Install Nachlade-Assistent (`kosmio-first-run --gui`):** Lädt alle nicht mitverteilten EULA-Apps (`vivaldi`, `discord`, `steam-gaming`, `docker-desktop`) und optionalen Workstation-Suiten nach und konfiguriert sie automatisch fertig (Wayland/VA-API, `SKIP_HOST_UPDATE`, Proton/Lutris/Wine, GPG/`pass`, OBS/PipeWire/Zed/Code-OSS)
- **Vorinstallierte MIT-Apps:** **GirAncora v1.23.0** (kreisförmiger Launcher, automatisch optisch an die Kosmio-Oberfläche & alle 11 Light/Dark-Themes angeglichen) und **LuxoraView v1.33.0** (Fotoviewer für Standard-, RAW-, PSD- & Affinity-Bilder)

---

## Bootfähige ISO bauen

### Automatisch auf GitHub Actions (Redistribuierbare Arch Mainline Slim-ISO)
Über den Tab **Actions → „Kosmio OS — Mainline Slim ISO Build & Audit“ → Run workflow** lässt sich jederzeit eine frische, **redistribuierbare Arch-Mainline Slim-ISO** (ohne proprietäre EULA-Pakete wie Discord, Vivaldi, Steam oder Docker Desktop; stattdessen mit Firefox MPL-2.0, GirAncora v1.23.0 & LuxoraView v1.33.0) direkt in der Cloud bauen und herunterladen (oder automatisch wöchentlich sonntags um 03:00 UTC bzw. bei `v2026.*`-Tags).

### Lokal unter Windows (Docker Desktop + PowerShell)
```powershell
# Validierung ohne Paket-Download
.\build-iso.ps1 -CheckOnly

# Schlanke Mainline-ISO (~4 GB)
.\build-iso.ps1 -Edition slim

# Vollständige All-in-One ISO inkl. Offline-Repo
.\build-iso.ps1 -Edition full
```

### 3-Runden-Audit lokal ausführen
```bash
python3 tools/kosmio-audit/kosmio_audit.py --repo-root . --passes 1,2,3 --strict-warnings
```

---

## Lizenz & Urheberrecht

- **Kosmio OS Quellcode, Tools, Installer, Konfigurationen & Dokumentation:** [MIT License](LICENSE) — **Copyright © 2026 Thomas Müller (itm)**
- **Aggregierte Drittpakete & Medien-Assets:** Siehe vollständige Übersicht & rechtliche Einordnung in [docs/LICENSES.md](docs/LICENSES.md) sowie [third-party-notices.json](archiso/airootfs/usr/share/kosmio/third-party-notices.json).

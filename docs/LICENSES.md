# Kosmio OS — Vollständige Lizenz-Übersicht & MIT-Veröffentlichungsprüfung

*Copyright © 2026 Thomas Müller (itm) • Stand: Kosmio OS 2026.82.0 („Mustelo“)*

---

## 1. Ergebnis der MIT-Kompatibilitätsprüfung (Kann man das unter MIT veröffentlichen?)

**Kurzantwort: JA — für das Kosmio-OS-GitHub-Repository (dein eigener Quellcode, Tools, Installer, Build-Rezepte, Konfigurationen & Dokumentation), mit klarer Abgrenzung zu Drittpaketen und Wikimedia-Fotos:**

| Bereich | MIT möglich? | Begründung & Pflichten |
| --- | --- | --- |
| **Eigener Quellcode (`tools/`, `installer/`, `bootscreen/*.script`, `docker/`, `archiso/`-Configs, `pkgbuilds/*/PKGBUILD`, `tests/`, `docs/`, `gaming/`)** | **JA — 100 % MIT** | Vollständig eigenständig erstellter Code (`Copyright © 2026 Thomas Müller (itm)`), enthält keinen einkompilierten GPL-Fremdcode; ruft externe Linux-Tools nur lose per CLI/Konfiguration auf. |
| **Aggregierte Arch-/OS-Pakete im fertigen ISO (`562` Einträge in `third-party-notices.json`)** | **Eigene Lizenzen bleiben bestehen** | Ein ISO ist eine *Aggregation / Collective Work*: Jedes Paket behält seine Original-Lizenz (GPL-2.0/3.0, AGPL-3.0, LGPL, MPL-2.0, Apache-2.0, BSD, MIT). Das Git-Repo speichert nur Paketnamen (`packages.x86_64`) und Build-Skripte — **keine** Binärpakete. |
| **Proprietäre EULA-Pakete (`vivaldi`, `vivaldi-ffmpeg-codecs`, `steam`, `discord`, `docker-desktop`)** | **In öffentlichen Slim-ISOs ausgeschlossen** | Das Git-Repo enthält keine proprietären Binärdateien. Öffentliche GitHub-Actions-Builds erzeugen ausschließlich **redistribuierbare `slim`-ISOs**: `discord`, `vivaldi`, `vivaldi-ffmpeg-codecs`, `steam` und `docker-desktop` werden automatisch ausgeschlossen, stattdessen sind **Firefox** (`MPL-2.0`), **GirAncora v1.23.0** (`MIT`) & **LuxoraView v1.33.0** (`MIT`) vorinstalliert. Proprietäre Apps bleiben nutzerseitig via `kosmio-store` / `kosmio-first-run` nachinstallierbar. |
| **Tier-Wallpapers (`wallpapers/codenames/`)** | **Separate Medien-Lizenzen (CC0/PD/CC-BY/CC-BY-SA)** | Die gerenderten Tier-Wallpapers basieren teilweise auf Wikimedia-Commons-Naturfotos (CC0, Public Domain, CC-BY, CC-BY-SA). Sie sind in `LICENSE` ausdrücklich vom MIT-Quellcode getrennt und behalten ihre jeweiligen Creative-Commons-/PD-Lizenzen. |

---

## 2. Lizenz-Zusammenfassung der 108 Haupt-Stacks & 462 Arch-Pakete

- **Gesamt in `third-party-notices.json`:** **570** Einträge (`108` kuratierte Haupt-Stacks + `462` automatisch synchronisierte Arch-Mainline-Pakete via `pacman -Qi`)
- **GPL (Copyleft):** 85 Stacks
- **Permissiv (MIT / BSD / Apache / OFL / CC0 / MPL):** 14 Stacks (inkl. Kosmio OS, GirAncora v1.23.0 MIT, LuxoraView v1.33.0 MIT, Firefox MPL-2.0)
- **Proprietär / EULA / Custom:** 5 Stacks (davon `discord`, `vivaldi`, `steam`, `docker-desktop` in `slim`-ISOs ausgeschlossen!)
- **AGPL (Starkes Netzwerk-Copyleft):** 4 Stacks

### Lokale PKGBUILD-Rezepte in `pkgbuilds/` (9 Rezepte — Skripte MIT, Zielsoftware unter eigener Lizenz)
| Paket | Upstream-Lizenz der Zielsoftware |
| --- | --- |
| `kosmio-darling` | `('GPL-3.0-only' 'APSL-2.0')` |
| `kosmio-docker-desktop` | `('custom:Docker Subscription Service Agreement')` *(nur lokal in Full-ISO)* |
| `kosmio-girancora` | `('MIT')` — Copyright © 2026 Thomas Müller (itm) (`v1.23.0`) |
| `kosmio-luxoraview` | `('MIT')` — Copyright © 2026 Thomas Müller (itm) (`v1.33.0`) |
| `kosmio-mailcraft` | `('MIT' 'Apache-2.0')` |
| `kosmio-refs` | `('GPL-2.0-or-later')` |
| `kosmio-rustdesk` | `('AGPL-3.0-only')` |
| `kosmio-snapd` | `('GPL-3.0-only')` |
| `kosmio-waydroid` | `('GPL-3.0-only')` |

### Proprietäre / EULA-gebundene Komponenten im ISO-Stack (besondere Beachtung bei ISO-Redistribution)
| Komponente | Lizenz | Hinweis |
| --- | --- | --- |
| **Vivaldi Browser & FFmpeg Codecs** | `Proprietary (Vivaldi EULA) + Chromium BSD-3-Clause` | https://vivaldi.com/ |
| **Steam Client, Valve Proton, Gamescope, GameMode & MangoHud** | `Proprietary (Steam Subscriber Agreement) / BSD-3-Clause / MIT / LGPL-2.1` | https://store.steampowered.com/ |
| **NVIDIA Linux Graphics Driver (nvdriver / nvidia-open)** | `Dual MIT/GPLv2 (Kernel Open Modules) & NVIDIA Proprietary (Userspace)` | https://www.nvidia.com/ |
| **Discord Desktop Client** | `Proprietary (Discord Terms of Service)` | https://discord.com/ |
| **Docker Engine, Docker Compose, Docker Buildx & Docker Desktop** | `Apache-2.0 (Engine/Compose/Buildx) / Docker Subscription Service Agreement (Desktop)` | https://www.docker.com/products/docker-desktop/ |

---

## 3. Vollständige Liste aller 102 Haupt-Stacks & Lizenzen

| # | Kategorie | Komponente | Lizenz |
| ---: | --- | --- | --- |
| 1 | Kernel & Basis | Linux Kernel (Arch Mainline) | `GPL-2.0-only` |
| 2 | Kernel & Basis | Arch Linux Base, Pacman & Archiso | `GPL-2.0-or-later` |
| 3 | Desktop (Wayland) | COSMIC Desktop Environment & COSMIC Store (System76) | `GPL-3.0-only / MPL-2.0` |
| 4 | Audio & Konnektivität | PipeWire, WirePlumber, BlueZ (OBEX), Blueman & Hi-Res/LE Audio (LDAC, aptX, LC3) | `MIT / GPL-2.0-or-later / GPL-3.0-or-later / Apache-2.0 / LGPL-2.1-or-later` |
| 5 | Anwendungen | Vivaldi Browser & FFmpeg Codecs | `Proprietary (Vivaldi EULA) + Chromium BSD-3-Clause` |
| 6 | Anwendungen | RustDesk Remote Desktop | `AGPL-3.0-only` |
| 7 | Anwendungen | LibreOffice Fresh & Hunspell Dictionaries | `MPL-2.0 / LGPL-3.0-or-later` |
| 8 | Sicherheit & Anwendungen | Bitwarden Desktop Password Manager | `GPL-3.0-only` |
| 9 | Dateisysteme & Verschlüsselung | VeraCrypt Volume Encryption & Storage Filesystems (NTFS3, NTFS-3G, FAT32/mtools, exFAT, OpenReFS) | `Apache-2.0 / TrueCrypt-3.0 / GPL-2.0-or-later` |
| 10 | Audio & Konnektivität | qpwgraph & PipeWire Virtual Audio Cable Routing | `GPL-2.0-or-later / MIT` |
| 11 | Anwendungen | MailCraft (Rust Email, Calendar & Contacts Client) | `MIT OR Apache-2.0` |
| 12 | Entwicklung | Developer Workstation Stack (Zed, Code - OSS, Neovim, Rust, Node.js/pnpm, Go, uv, GitHub CLI, Lazygit) | `GPL-3.0 / Apache-2.0 / MIT / BSD-3-Clause` |
| 13 | Kreativ & Medien | Creative & Media Studio (OBS Studio, GIMP, Inkscape, Kdenlive, FFmpeg, Audacity, Blender, Krita) | `GPL-2.0-or-later / GPL-3.0-or-later / LGPL-2.1-or-later` |
| 14 | Remote Desktop | Remmina, FreeRDP, libvncserver & TigerVNC (RDP & VNC Clients) | `GPL-2.0-or-later / Apache-2.0` |
| 15 | Gaming & Kompatibilität | Steam Client, Valve Proton, Gamescope, GameMode & MangoHud | `Proprietary (Steam Subscriber Agreement) / BSD-3-Clause / MIT / LGPL-2.1` |
| 16 | Gaming & Kompatibilität | DOSBox, ScummVM (SCUMM & GrimE), Lutris & FluidSynth (LucasArts & Retro-Gaming) | `GPL-2.0-or-later / GPL-3.0-only / LGPL-2.1-or-later / MIT` |
| 17 | Grafiktreiber | NVIDIA Linux Graphics Driver (nvdriver / nvidia-open) | `Dual MIT/GPLv2 (Kernel Open Modules) & NVIDIA Proprietary (Userspace)` |
| 18 | Grafiktreiber | Mesa 3D Graphics Library (Intel ANV/Iris & AMD RADV/RadeonSI) | `MIT` |
| 19 | WLAN & Firmware | Linux Firmware (Intel iwlwifi, AMD/MediaTek mt792x, Qualcomm ath10k/11k/12k) | `Redistributable Binary Firmware Licenses (WHENCE)` |
| 20 | WLAN & Firmware | NetworkManager, iwd & wireless-regdb | `GPL-2.0-or-later / LGPL-2.1-or-later / ISC` |
| 21 | WLAN & Mobilfunk (4G/5G) | ModemManager, libqmi, libmbim, libqrtr-glib, usb_modeswitch & Mobile Broadband APN DB (4G/5G WWAN) | `GPL-2.0-or-later / LGPL-2.1-or-later / CC0-1.0` |
| 22 | System & Sicherheit | WireGuard, wireguard-tools & libqrencode (VPN Client) | `GPL-2.0-only / LGPL-2.1-or-later` |
| 23 | Bootscreen & UI | Plymouth Graphical Boot Splash | `GPL-2.0-or-later` |
| 24 | Bootscreen & UI | GTK4, Libadwaita & PyGObject | `LGPL-2.1-or-later` |
| 25 | Bootscreen & UI | Kosmio Profi-Font-Sammlung (Noto, Inter, Carlito/Caladea, Croscore, JetBrains/Fira/Cascadia Nerd, Ubuntu, Roboto, IBM Plex, Font Awesome, Terminus) | `OFL-1.1 / Apache-2.0 / UFL-1.0 / MIT` |
| 26 | Subsysteme | Waydroid, LXC, libgbinder/python-gbinder & LineageOS Android Images (Android Subsystem) | `GPL-3.0-only / LGPL-2.1-or-later / BSD-3-Clause / Apache-2.0` |
| 27 | Kernel & Basis | Chaotic-AUR Binary Packaging Infrastructure | `GPL-3.0-only` |
| 28 | Subsysteme | Darling (macOS Compatibility Layer) | `GPL-3.0-only / APSL-2.0 (Darwin components)` |
| 29 | Subsysteme & Virtualisierung | QEMU / KVM / Libvirt / EDK2 OVMF & AArch64 / swtpm | `GPL-2.0-only / LGPL-2.1-or-later / BSD-2-Clause-Patent` |
| 30 | Subsysteme | OpenBIOS & QEMU PowerPC/m68k (Classic Mac OS Subsystem) | `GPL-2.0-only` |
| 31 | Sicherheit | cryptsetup (LUKS2) & tpm2-tss (Hardware Disk Encryption) | `GPL-2.0-or-later / BSD-2-Clause` |
| 32 | Sicherheit | Snapper & firewalld (Btrfs-Zeitreise & Privacy-Center) | `GPL-2.0-only / GPL-2.0-or-later` |
| 33 | Hardware & Dual-Boot | bolt (Thunderbolt 3/4 & USB4 Device Manager), udisks2, ntfs-3g & os-prober | `LGPL-2.1-or-later / GPL-2.0-or-later` |
| 34 | Kommunikation | Discord Desktop Client | `Proprietary (Discord Terms of Service)` |
| 35 | Medien & Streaming | Intel oneVPL (vpl-gpu-rt/libvpl), SVT-AV1, dav1d, AOM & V4L2/PipeWire HDMI Capture | `MIT / BSD-3-Clause-Clear / LGPL-2.1-or-later` |
| 36 | Subsysteme | iDroid (tiann/iDroid — Experimental iOS ARM64 Compatibility Layer) | `GPL-3.0-only / Apache-2.0` |
| 37 | Subsysteme | Wine-Staging, Wine-Mono, Wine-Gecko, DXVK, VKD3D & Winetricks (Windows Subsystem) | `LGPL-2.1-or-later / MIT / MPL-2.0 / Zlib` |
| 38 | Virtualisierung | VMware open-vm-tools & gtkmm3 | `GPL-2.0-only / LGPL-2.1-only` |
| 39 | Virtualisierung | QEMU Guest Agent & SPICE vdagent | `GPL-2.0-only / GPL-3.0-or-later` |
| 40 | Virtualisierung | Oracle VirtualBox Guest Utilities (virtualbox-guest-utils) | `GPL-3.0-only / CDDL` |
| 41 | Virtualisierung | Microsoft Hyper-V Linux Integration Services (hyperv) | `GPL-2.0-only` |
| 42 | Container & Apps | Docker Engine, Docker Compose, Docker Buildx & Docker Desktop | `Apache-2.0 (Engine/Compose/Buildx) / Docker Subscription Service Agreement (Desktop)` |
| 43 | Container & Apps | Flatpak & Flathub | `LGPL-2.1-or-later` |
| 44 | Container & Apps | Snap & snapd (Canonical) + AppArmor | `GPL-3.0-only / GPL-2.0-only` |
| 45 | Container & Apps | Debian dpkg, RPM Tools, Podman & Distrobox (.deb & .rpm Support) | `GPL-2.0-or-later / GPL-3.0-only / Apache-2.0` |
| 46 | System & Sicherheit | sbctl, sbsigntools, mokutil, efitools & OpenSSL (UEFI Secure Boot) | `MIT / GPL-3.0-only / Apache-2.0` |
| 47 | System & Sicherheit | Yubico pam-u2f, libfido2, yubikey-manager, pcsc-lite & CCID (Hardware-Sicherheit) | `BSD-2-Clause / LGPL-2.1-or-later` |
| 48 | System & Sicherheit | Restic, BorgBackup & Rclone (Verschlüsseltes Backup-Center) | `BSD-2-Clause / BSD-3-Clause / MIT` |
| 49 | Medien & Audio | Ardour, Carla, Calf, LSP-Plugins, Yabridge & realtime-privileges (Pro-Audio / DAW) | `GPL-2.0-or-later / LGPL-3.0-or-later` |
| 50 | Gaming & VR | Heroic Games Launcher, RetroArch/Libretro, Sunshine, Moonlight-Qt & OpenXR (WiVRn / ALVR) | `GPL-3.0-only / Apache-2.0` |
| 51 | KI & Entwicklung | Ollama & Open WebUI (Lokale Offline KI-Suite) | `MIT` |
| 52 | Hardware & Peripherie | OpenPrinting CUPS, cups-browsed, Avahi mDNS, SANE & sane-airscan (AirPrint / AirScan) | `Apache-2.0 / LGPL-2.1-or-later / GPL-2.0-or-later` |
| 53 | System & Hardware | power-profiles-daemon, UPower, colord, wlsunset, smartmontools, nvme-cli & lm_sensors | `GPL-2.0-or-later / GPL-3.0-only / MIT` |
| 54 | Netzwerk & Sicherheit | Tailscale, ZeroTier One, USBGuard & ClamAV (Mesh-VPN & Schutzschild) | `BSD-3-Clause / BSL-1.1 / GPL-2.0-or-later` |
| 55 | Konnektivität & Teilen | LocalSend & KDE Connect (AirDrop- & Smartphone-Brücke) | `Apache-2.0 / GPL-2.0-or-later` |
| 56 | Produktivität & PDF | Tesseract OCR (DE/EN), PDF Arranger, Evince, grim, slurp & wl-clipboard | `Apache-2.0 / GPL-3.0-only / GPL-2.0-or-later / MIT` |
| 57 | System & Firmware | LVFS fwupd (Hardware Firmware Updates) & Kosmio Update-Notifier | `LGPL-2.1-or-later` |
| 58 | Hardware & Peripherie | OpenRGB, Piper, libratbag & Solaar (Eingabe- & Gaming-Peripherie) | `GPL-2.0-only / MIT` |
| 59 | Medien & Komfort | cliphist, mpv, VLC & yt-dlp (Wayland Clipboard & Hi-Res Media Suite) | `BSD-3-Clause / GPL-2.0-or-later / Unlicense` |
| 60 | System & Sicherheit | Firejail, Cage & Flatseal (App-Sandboxing & Wayland Kiosk-Modus) | `GPL-2.0-only / MIT / GPL-3.0-or-later` |
| 61 | System & Performance | zram-generator, EarlyOOM, 7-Zip, UnRAR, btop, Baobab & Meld | `MIT / LGPL-2.1-or-later / GPL-2.0-or-later / Apache-2.0` |
| 62 | Medien & Produktivität | HandBrake, MKVToolNix, MediaInfo, Xournal++ & Calibre | `GPL-2.0-only / GPL-3.0-only / BSD-2-Clause` |
| 63 | Barrierefreiheit & Eingabe | keyd & GNOME Orca (Input-Ergonomie & Barrierefreiheit) | `MIT / LGPL-2.1-or-later` |
| 64 | Medien & Audio | noise-suppression-for-voice (RNNoise LADSPA KI-Mikrofon-Filter) | `GPL-3.0-only / BSD-3-Clause` |
| 65 | Gaming & Eingabe | AntiMicroX, libwacom & evtest (Controller-, DualSense- & Grafiktablett-Hub) | `GPL-3.0-only / MIT / GPL-2.0-or-later` |
| 66 | System & Speicher | GParted & GNOME Disks / gnome-disk-utility (Laufwerks- & Partitions-Werkstatt) | `GPL-2.0-or-later` |
| 67 | Kreativ-Studio & Datenschutz | Darktable, mat2 & ExifTool (RAW-Foto-Studio & Privacy-Metadaten-Cleaner) | `GPL-3.0-or-later / LGPL-3.0-or-later / Artistic-1.0-Perl` |
| 68 | System & Sicherheit | fprintd & libfprint (Fingerabdruck- & Biometrie-Login) | `GPL-2.0-or-later / LGPL-2.1-or-later` |
| 69 | Hardware & Netzwerk | usbmuxd, libimobiledevice, iFuse & gvfs-afc (iPhone/iPad USB-Bridge) | `GPL-2.0-or-later / LGPL-2.1-or-later` |
| 70 | Kreativ-Studio & Hardware | gPhoto2, libgphoto2 & gvfs-gphoto2 (DSLR-/Systemkamera-Bridge) | `GPL-2.0-or-later / LGPL-2.1-or-later` |
| 71 | Diagnose & Performance | fio, sysbench & iPerf3 (Hardware-Benchmark- & Durchsatz-Suite) | `GPL-2.0-only / BSD-3-Clause` |
| 72 | Display & Ergonomie | kanshi & wlr-randr (Automatisches Wayland Multi-Monitor- & Dock-Profil-Management) | `MIT` |
| 73 | Medien & Hardware | libdvdcss, libbluray, libaacs, cdrtools, dvd+rw-tools, cdparanoia, FLAC & Xfburn (Optische Medien-Werkstatt) | `GPL-2.0-or-later / LGPL-2.1-only / CDDL / BSD-3-Clause` |
| 74 | Medien & Audio | EasyEffects (Systemweiter PipeWire Audio-DSP & Equalizer) | `GPL-3.0-or-later` |
| 75 | Produktivität & Netzwerk | Deskflow & LAN Mouse (Nahtloses Software-KVM Maus-/Tastatur-Sharing) | `GPL-2.0-only / GPL-3.0-or-later` |
| 76 | Rettung & Speicher | TestDisk, PhotoRec & GNU ddrescue (Notfall-Datenrettungs-Labor) | `GPL-2.0-or-later` |
| 77 | Hardware & Energie | Network UPS Tools / NUT (USV- & Notstrom-Schutz) | `GPL-2.0-or-later` |
| 78 | System & Diagnose | Resources (GTK4 Task-Manager), btop & bandwhich (Live-Prozess-Netzwerk-Wächter) | `GPL-3.0-or-later / Apache-2.0 / MIT` |
| 79 | Produktivität | ImageMagick, Ghostscript & fdupes (PowerFiles Datei-Werkstatt) | `ImageMagick / AGPL-3.0-or-later / MIT` |
| 80 | Medien & Audio | Strawberry Music Player, MusicBrainz Picard, playerctl & MiniDLNA | `GPL-3.0-or-later / GPL-2.0-or-later / LGPL-3.0-or-later` |
| 81 | Bootscreen & UI | Font Manager & Fontconfig (Schriftarten- & Glättungs-Studio) | `GPL-3.0-or-later / MIT` |
| 82 | Produktivität | aria2 & qBittorrent (Download- & Medien-Archivierungs-Zentrale) | `GPL-2.0-or-later` |
| 83 | Medien & Streaming | v4l2loopback & DKMS (Virtuelle Webcam & Meeting-Studio) | `GPL-2.0-or-later` |
| 84 | Alltags-Apps & PIM | Loupe, File Roller, Qalculate!, GNOME Clocks, Calendar, Contacts & Evolution Data Server | `GPL-3.0-or-later / GPL-2.0-or-later / LGPL-2.1-or-later` |
| 85 | Produktivität | Poppler & ripgrep-all (Papierloses Büro & Dokumenten-Volltextsuche) | `GPL-2.0-or-later / AGPL-3.0-only` |
| 86 | Gaming & Kompatibilität | GE-Proton (GloriousEggroll) Kompatibilitäts-Integration (Kosmio GameVault) | `BSD-3-Clause / LGPL-2.1-or-later / MIT` |
| 87 | Medien & Nachrichten | NewsFlash (RSS), Shortwave (Webradio) & gPodder (Podcasts) | `GPL-3.0-or-later` |
| 88 | Reise & Navigation | GNOME Maps, GPXSee & GPSBabel (Karten- & GPS-Track-Werkstatt) | `GPL-2.0-or-later / GPL-3.0-only` |
| 89 | Produktivität & Finanzen | HomeBank (Privates Haushaltsbuch & Finanz-Übersicht) | `GPL-2.0-or-later` |
| 90 | Alltags-Apps & PIM | GNOME Weather & Open-Meteo / DWD ICON Integration (Wetter & Luftqualität) | `GPL-2.0-or-later / CC-BY-4.0` |
| 91 | Speicher & Integrität | Collision & par2cmdline (Prüfsummen & PAR 2.0 Bitrot-Schutz) | `GPL-3.0-only / GPL-2.0-or-later` |
| 92 | Medien & Fotografie | Shotwell (Foto-Alben-Verwaltung & Diashow-Galerie) | `LGPL-2.1-or-later` |
| 93 | Kreativ & Medien | Aegisub (Video-Untertitel- & Synchronisations-Editor) | `BSD-3-Clause` |
| 94 | Medien & Audio | GNOME Sound Recorder (Sprachmemo-Rekorder) | `GPL-2.0-or-later` |
| 95 | Produktivität | VYM (View Your Mind) & Graphviz (Mindmap- & Flussdiagramm-Studio) | `GPL-2.0-only / EPL-1.0` |
| 96 | Gaming & Kompatibilität | AisleRiot, GNOME Chess, GNU Chess, GNOME Sudoku, Mines & Mahjongg | `GPL-3.0-or-later / GPL-2.0-or-later` |
| 97 | Bootscreen & UI | Kosmio OS Real-Animal Codename Wallpaper Pack (Wikimedia Commons Wildlife Photography) | `CC0-1.0 / CC-BY / CC-BY-SA (per wallpapers/codenames/codenames-wallpapers.json)` |
| 98 | Entwicklung & Diagnose | GHex (GTK4 Hex-Editor & Binär-Inspektor) | `GPL-2.0-or-later` |
| 99 | System & Diagnose | GNOME Logs (GTK4 systemd-Journal-Konsole) | `GPL-3.0-only` |
| 100 | Virtualisierung | GNOME Boxes (1-Klick-VM-Labor für KVM/Libvirt) | `LGPL-2.0-or-later` |
| 101 | Subsysteme & Retro-Gaming | Kosmio Windows 9x / 2000 / XP Mode 3D Companion (SoftGPU & Mesa3D/WineD3D On-Demand) | `MIT / LGPL-2.1-or-later` |
| 102 | System & Upgrade | Btrfs-Progs, Snapper, Parted & Cryptsetup (Atomic A/B Upgrade) | `GPL-2.0-only / GPL-3.0-or-later` |
| 103 | Kosmio OS (Eigenentwicklung) | Kosmio OS Eigenentwicklungen (250 Tools, Control Center, Guided Installer, Themes & Build-System) | `MIT` |
| 104 | System, Audio, Display & Retro | Native-Engine CLI-Suite (scx-scheds, ArgyllCMS, MAME chdman, CAVA, libcec, wl-mirror, swayidle, brightnessctl, SoX, xdelta3, alsa-utils, cdrdao, gptfdisk, psmisc) | `GPL-2.0-only / GPL-2.0-or-later / GPL-3.0-or-later / AGPL-3.0-only (ArgyllCMS) / Apache-2.0 / MIT` |
| 105 | Medien & Wallpapers | Wikimedia Commons Naturfotografie (Codename-Tier-Wallpapers) | `CC0-1.0 / Public Domain / CC-BY / CC-BY-SA` |
| 106 | Anwendungen | Mozilla Firefox (Standardbrowser der redistribuierbaren Slim-ISO) | `MPL-2.0` |
| 107 | Kosmio OS & Partner-Apps | GirAncora v1.23.0 (Kreisförmiger Programmstarter mit Kosmio-Oberflächen-Sync) | `MIT` |
| 108 | Kosmio OS & Partner-Apps | LuxoraView v1.33.0 (Moderner Foto-, RAW-, PSD- & Affinity-Viewer) | `MIT` |

---

## 4. Alle 462 Arch-Mainline-Pakete (`archiso/packages.x86_64`)

Jedes der 462 Pakete (bzw. das redistribuierbare Slim-Subset inkl. `firefox`, `girancora`, `luxoraview`) wird beim ISO-Build live über `pacman -Qi` mit seiner exakten SPDX-Lizenz & Versionsnummer in `third-party-notices.json` (abrufbar im GTK4-Dialog *Über Kosmio OS*) eingetragen.


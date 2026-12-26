# Kosmio OS — Changelog

- **Aktuelles Release:** `2026.84.0` — Esperanto-Codename **„Kukolo“**
- **Versionsschema:** `Jahr.NewFeature.Fix` (neues Feature = neuer Esperanto-Tiername & Bootscreen; Fix = gleicher Tiername, Fix + 1)
- **Copyright:** `Copyright © 2026 Thomas Müller (itm)`

---

## 2026.84.0 — „Kukolo“ (Kuckuck) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kukolo.png` (`#7C4DFF` / `#00E5FF`)

- Generation 3 Milestone 5 (Kukolo / Kuckuck — Generation-3-Abschluss): Updates, GitHub-Ökosystem, CI & Community-Release (#4 Automatischer GitHub-Release-Updater für GirAncora & LuxoraView inkl. SHA-256 & Theme-Sync, #9 Kosmio GitHub-Release-Sync im kosmio-upgrade, #12 Öffentliche Repo-Politur mit Issue-Templates, CONTRIBUTING.md & SECURITY.md, #48 ISO-Größen- & Top-15-Tabelle in GITHUB_STEP_SUMMARY, #52 Kompakter Was-ist-neu-Dialog kosmio-about --whats-new, #30 Arch-News- & archlinux-keyring-Schutzbremse kosmio-upgrade preflight, #20 Interaktive GitHub-Pages-Landingpage docs/index.html + pages.yml + Kukolo Bootscreen & 8 echte Kuckuck-Wallpapers)

## 2026.83.0 — „Struto“ (Strauß) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `struto.png` (`#FF4081` / `#00E5FF`)

- Generation 3 Milestone 4 (Struto / Strauß): Desktop-Politur, Themes, Umsteiger-UX & Profil-Backup (#14 1-Tasten-Umsteiger-Spickzettel Super+F1, #25 1-Klick Profil-Export/-Import .kosmio-profile.tar.zst inkl. SHA-256 & Backup, #28 Einheitlicher 1-Wort-Terminal-Router /usr/local/bin/kosmio, #41 /etc/skel/.zshrc mit Git-Prompt & Completion, #42 1:1 Windows-Office-Schriftmetrik Calibri/Cambria/Liberation, #45 konsistente deutsche XDG-Standardordner, #46 Qt5/Qt6 Theme-Sync in kosmio-theme, #49 Flatpak Theme-/Cursor-/Wayland-Sync, #54 Laptop-Touchpad-Defaults Tap-to-Click & Handballenschutz + Struto Bootscreen & 8 echte Strauß-Wallpapers)

## 2026.82.0 — „Mustelo“ (Wiesel) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `mustelo.png` (`#FFB300` / `#00E5FF`)

- Generation 3 Milestone 3 (Mustelo / Wiesel): Hardware, Wayland, Audio, Funk & Treiber-Heiler (#24 15s HiDPI-Bestätigung & Notfall-Reset, #26 1-Klick Audio-/Bluetooth-Blechdosen-Heiler, #32 Wayland ScreenShare- & Portal-Heiler, #33 NVIDIA-Wayland-Suspend/Resume-Härtung ab Werk, #34 Bluetooth-Gamepad- & Kopfhörer-Turbo, #36 Datenschutz-Netzwerk-Defaults, #51 1-Klick WLAN-/BT-Standby-Heiler, #55 VA-API Hardware-Video-Check, #27 Laptop-/Desktop-Schlaf-Schutz mit suspend-then-hibernate & ACPI-Wakeup-Filter + Mustelo Bootscreen & 8 echte Wiesel-Wallpapers)

## 2026.81.0 — „Fureto“ (Frettchen) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `fureto.png` (`#00E676` / `#00E5FF`)

- Generation 3 Milestone 2 (Fureto / Frettchen): Boot-Sicherheit, Btrfs-Langlebigkeit & Kernel-Schutz (#17 bootbare Btrfs-Snapshots in systemd-boot, #18 DKMS Secure-Boot-Signierung, #19 Letzter-Absturz-Diagnose, #22 paccache/Btrfs-Volllaufschutz, #35 fstrim + monatlicher btrfs-scrub AC-only, #39 SteamOS max_map_count + inotify, #44 Safe-Graphics nomodeset, #47 USB Dirty-Cache-Schutz, #50 VM-nodatacow chattr +C, #53 Journald/Coredump-Limits + Fureto Bootscreen & 8 echte Frettchen-Wallpapers)

## 2026.80.0 — „Sciuro“ (Eichhörnchen) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `sciuro.png` (`#FF8F00` / `#FFD54F`)

- Generation 3 Milestone 1 (Sciuro / Eichhörnchen): Installer, Dual-Boot, Sicherheit & Live-Medium (#21 opt. LUKS2-Recovery-Key-Export, #23 Vollbild-Installer-WLAN nmcli, #29 Dual-Boot RTC & NTFS Fast-Startup-Check, #31 Ventoy- & Live-ISO-Guard, #40 Zielsystem-pacman.conf, #43 Passwort-Stärke & faillock, #56 CMOS/NTP-Schutz + Sciuro Bootscreen & 8 echte Eichhörnchen-Wallpapers)

## 2026.79.4 — „Erinaco“ (Igel) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `erinaco.png` (`#00E5FF` / `#76FF03`)

- Installations- & First-Boot-Vereinfachungspaket (12 echte Backend-Features): Slim-Verschlankung (54 Pakete) + merge-iso.ps1/.sh, Guided Installer EULA-Nachlade-Switches + Live-Hardware-Ampel (Schritt 1), harter Pre-Flight-Schutz (--validate-config + 3 JSON-Profile), Arch-Mirror-Turbolader, GirAncora Autostart + Live-Reload, Firefox/LuxoraView Theme- & Wayland-Sync, First-Run Live-Log + Offline-Retry-Queue, VM-Blackscreen-Schutz, Autostart-Staffelung, SPDX-2.3-SBOM & CI Node 24 + Docker GHA Cache

## 2026.79.3 — „Erinaco“ (Igel) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `erinaco.png` (`#00E5FF` / `#76FF03`)

- First-Install On-Demand Bundle Installer (kosmio-first-run --gui / install-bundle / list-bundles): 100 %-Abdeckung aller 48 nicht mitverteilten Slim-Pakete + Docker Desktop (Vivaldi, Discord, Steam/Proton/Lutris/Wine/RetroArch, Docker Desktop, Creative, Office, Dev, Pro-Audio, QEMU-Full, Ollama/ClamAV) inkl. automatischer Nachkonfiguration, /etc/kosmio/first-install-bundles.conf & Firefox/Vivaldi Auto-Erkennung beim First-Login

## 2026.79.2 — „Erinaco“ (Igel) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `erinaco.png` (`#00E5FF` / `#76FF03`)

- Redistribuierbare Slim-ISO (ohne Discord/Vivaldi/Steam/Docker Desktop, mit Firefox MPL-2.0) + automatische Vorinstallation von GirAncora v1.23.0 (MIT) & LuxoraView v1.33.0 (MIT) inkl. Live-Synchronisation der GirAncora-Oberfläche an alle 11 Kosmio OS Light/Dark-Themes

## 2026.79.1 — „Erinaco“ (Igel) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `erinaco.png` (`#00E5FF` / `#76FF03`)

- Adversarial No-Stubs & No-Dummy-Commands Abschluss (2026.79.1 Erinaco): Alle 12 Dummy-Dateinamen (in.mp4, song.flac, neg.tif...) und 44 --version/status-Probes aus PRESETS bereinigt, echte wireplumber/udev-Reloads + chmod +x fuer Skript-Artefakte aktiviert & harten [Pass1/NoDummyPresetCmds]-Gate in kosmio-audit verankert (108/108 Tests)

## 2026.79.0 — „Erinaco“ (Igel) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `erinaco.png` (`#00E5FF` / `#76FF03`)

- Milestone 2026.79.0 Erinaco (Igel, 632 echte Tier-Wallpapers fuer 79 Codenames, 0 Stubs im gesamten OS): (1) GTK4 Domain-Aktions-Panel & Live-Config-Vorschau in allen 100 gehaerteten Tools; (2) +14 verifizierte Arch-extra-Pakete (alsa-utils, argyllcms, brightnessctl, cava, cdrdao, gptfdisk, libcec, mame-tools, psmisc, scx-scheds, sox, swayidle, wl-mirror, xdelta3) & Binary-Vollstaendigkeitsbericht; (3) Wallpaper-Symlink-Deduplizierung (>500 MB ISO-Ersparnis) & Slim-Pruning; (4) Generation-2-Abschluss (100%): kosmio-montage (FFmpeg xfade/Titel/Ducking) & kosmio-fontpair (SFNT/fvar Variable-Font-Inspektor)

## 2026.78.4 — „Kojoto“ (Kojote) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kojoto.png` (`#00E5FF` / `#FFAB00`)

- Block D & 0-Stubs-Gesamtabschluss (2026.78.4 Kojoto): Alle letzten 35 Tools (Display, Desktop, AI, Container, Netzwerk, Productivity, Security, Storage, System) auf echte native Engines umgestellt — wave_generic_configs=0 im gesamten OS + dauerhafter harter [Pass2/NoGenericStubs]-Gate in kosmio-audit aktiviert (106/106 Tests)

## 2026.78.3 — „Kojoto“ (Kojote) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kojoto.png` (`#00E5FF` / `#FFAB00`)

- Block C Tiefen-Haertung (2026.78.3 Kojoto): Alle 28 Gaming- & Hardware-Tools (16 Gaming, 12 Hardware) auf echte RetroArch-/Gamescope-/INI-Patcher-/SaveConv-/udev-/BlueZ5-LE-/Drift-/USB-Sysfs-Engines umgestellt (wave_generic_configs: 63 -> 35, 105/105 Tests)

## 2026.78.2 — „Kojoto“ (Kojote) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kojoto.png` (`#00E5FF` / `#FFAB00`)

- Block B Tiefen-Haertung (2026.78.2 Kojoto): Alle 31 Audio- & Media-Tools (17 Audio, 14 Media) auf echte native PipeWire-/WirePlumber-/EasyEffects-/FFmpeg-/mpv-/OBS-/WAV-/3D-/WCAG-/PhotoBook-Engines umgestellt (wave_generic_configs: 94 -> 63, 104/104 Tests)

## 2026.78.1 — „Kojoto“ (Kojote) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kojoto.png` (`#00E5FF` / `#FFAB00`)

- Block A No-Stub-Haertung (2026.78.1 Kojoto): Alle 100 Wave-Tools von status='ready'-Attrappen auf echte subprocess.run/Popen-Ausfuehrung umgestellt + dauerhafter No-Stub-Audit-Gate ([Pass1/NoStubExec]) in kosmio-audit verankert (103/103 Tests)

## 2026.78.0 — „Kojoto“ (Kojote) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kojoto.png` (`#00E5FF` / `#FFAB00`)

- Milestone 2026.78.0 Kojoto (Kojote, 0 neue Arch-Pakete, 624 echte Tier-Wallpapers fuer 78 Codenames): (1) KCC GTK4 Live-Suche, Favoriten & Zuletzt-genutzt fuer alle 432 Aktionen; (2) 5 vorkonfigurierte COSMIC Startmenue-App-Ordner fuer 166 Kosmio-Apps; (3) Tiefen-Haertung Welle 2 fuer 10 Engines (native PipeWire Drop-ins, sysctl/ntsync, MangoHud, HTML5 OBS-Overlays & Monitor-Testsuite, Projekt-Scaffolding, 48-kHz-WAV-Synthese); (4) Generation 2 Backlog #94-#97: kosmio-gamepatch (IPS/CRC32), kosmio-comicvault (CBZ/Manga), kosmio-splitscreen (Couch-Koop) & kosmio-flightdeck (METAR/TOD)

## 2026.77.1 — „Cikonio“ (Storch) · `FIX SHIPPING` · 2026-12-26

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `cikonio.png` (`#00E5FF` / `#FF6E40`)

- Fix-Shipping 2026.77.1 Cikonio — Tiefen-Haertung von 10 Flaggschiff-Engines: (1) kosmio-playerslots echtes Btrfs-Reflink-Snapshot & atomares Slot-Wechseln; (2) kosmio-gamefreeze echtes Reflink-Einfrieren, Steam-AppManifest-Schreibschutz & SHA-256-verifiziertes Rollback; (3) kosmio-wakectrl echter /proc/acpi/wakeup-Parser & systemd-tmpfiles.d-Generator; (4) kosmio-secscore echter 0-100-Punkte Haertungs-Scanner; (5) kosmio-pcielab echter lspci -vv PCIe-Lane- & ReBAR-Inspektor; (6) kosmio-studio-deck lokaler HTML5-Touch-Webserver mit strikter Allowlist; (7) Native EasyEffects DSP-JSON-Ketten fuer kosmio-voicefx, kosmio-nightmode, kosmio-earguard & kosmio-crossfeed (101/101 Tests)

## 2026.77.0 — „Cikonio“ (Storch) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `cikonio.png` (`#00E5FF` / `#FF6E40`)

- Milestone 2026.77.0 Cikonio (Storch, 0 neue Arch-Pakete, 100% Roadmap-Abschluss — Vielleicht #35-#36): (1) Kosmio Radial 8-Zonen-Kreismenue fuer Maus & Gamepad (kosmio-radial); (2) Kosmio AppWatch RAM-Leak-, Freeze- & wineserver-k-Bodyguard (kosmio-appwatch)

## 2026.76.0 — „Pufino“ (Papageitaucher) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pufino.png` (`#FF5252` / `#00E5FF`)

- Milestone 2026.76.0 Pufino (Papageitaucher, 0 neue Arch-Pakete, Vielleicht #31-#34): (1) Kosmio In-Game-Notes Transparentes Notizen-HUD (kosmio-gamepad-notes); (2) Kosmio PCIe-, ReBAR- & RAM-XMP/EXPO-Inspektor (kosmio-pcielab); (3) Kosmio Kopfhörer-Studio-Crossfeed (kosmio-crossfeed); (4) Kosmio ToneGen Lautsprecher- & Raummoden-Labor (kosmio-tonegen)

## 2026.75.0 — „Marmoto“ (Murmeltier) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `marmoto.png` (`#FFB300` / `#26C6DA`)

- Milestone 2026.75.0 Marmoto (Murmeltier, 0 neue Arch-Pakete, Vielleicht #27-#30): (1) Kosmio OBS-Overlay- & Bauchbinden-Studio (kosmio-obs-overlays); (2) Kosmio Input-Overlay Gamepad/Lenkrad/Tastatur (kosmio-input-overlay); (3) Kosmio Zeitraffer-, Stop-Motion- & Fokus-Stacking-Studio (kosmio-timelapse); (4) Kosmio Retro-Savegame- & Memory-Card-Manager (kosmio-saveconv)

## 2026.74.0 — „Kivio“ (Kiwi) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kivio.png` (`#76FF03` / `#FFD600`)

- Milestone 2026.74.0 Kivio (Kiwi, 0 neue Arch-Pakete, Vielleicht #23-#26): (1) Kosmio QMK-/VIA-/VIAL-Tastatur- & Drehregler-Studio (kosmio-keyboards); (2) Kosmio QuickLook Leertasten-Vorschau (kosmio-quicklook); (3) Kosmio Spiel-Handbuecher & Big-Box-Begleiter (kosmio-manuals); (4) Kosmio Monitor- & TV-Test-Labor (kosmio-monitortest)

## 2026.73.0 — „Belugo“ (Weißwal) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `belugo.png` (`#80D8FF` / `#E040FB`)

- Milestone 2026.73.0 Belugo (Weisswal, 0 neue Arch-Pakete, Vielleicht #19-#22): (1) Kosmio Projekt-Hub & Vorlagen-Studio (kosmio-project-hub); (2) Kosmio eGPU- & Multi-GPU-Hotplug-Studio (kosmio-egpu); (3) Kosmio HDR-Tonemapping & Lossless-Cut Video-Werkstatt (kosmio-hdr-studio); (4) Kosmio Dia-, Negativ- & Fotoalbum-Digitalisierungs-Studio (kosmio-filmscan)

## 2026.72.0 — „Ibekso“ (Steinbock) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `ibekso.png` (`#7C4DFF` / `#64FFDA`)

- Milestone 2026.72.0 Ibekso (Steinbock, 0 neue Arch-Pakete, Vielleicht #15-#18): (1) Kosmio PDF-Formular-, Unterschrifts- & Vertrags-Diff-Studio (kosmio-pdf-studio); (2) Kosmio Mini-Display-Dashboard (kosmio-minidisplay); (3) Kosmio 3D-Asset-, PBR- & HDRI-Browser (kosmio-3dview); (4) Kosmio Design-Asset- & LUT-Mediathek (kosmio-design-assets)

## 2026.71.0 — „Marteso“ (Marder) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `marteso.png` (`#FF9100` / `#00E5FF`)

- Milestone 2026.71.0 Marteso (Marder, 0 neue Arch-Pakete, Vielleicht #11-#14): (1) Kosmio Podcast- & Hoerspiel-Studio (kosmio-podcast); (2) Kosmio WatchParty Synchrones LAN/VPN-Kino (kosmio-watchparty); (3) Kosmio AirPlay & Multiroom-Audio-Hub (kosmio-multiroom); (4) Kosmio PrintPro Broschueren, Poster & PDF-Schwaerzen (kosmio-printpro)

## 2026.70.0 — „Melo“ (Dachs) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `melo.png` (`#00E676` / `#FFAB40`)

- Milestone 2026.70.0 Melo (Dachs, 0 neue Arch-Pakete, Vielleicht #7-#10): (1) Kosmio DevBox Isolierte Projekt-Container (kosmio-devbox); (2) Kosmio EcoPower Energie- & Smart-Load-Planer (kosmio-ecopower); (3) Kosmio Smart-Home- & On-Air-Bruecke (kosmio-smarthome); (4) Kosmio Smart Album Lokale Foto-Intelligenz (kosmio-smartalbum)

## 2026.69.0 — „Reno“ (Rentier) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `reno.png` (`#40C4FF` / `#FFD54F`)

- Milestone 2026.69.0 Reno (Rentier, 0 neue Arch-Pakete, Vielleicht #3-#6): (1) Kosmio Studio-Deck Digitales StreamDeck (kosmio-studio-deck); (2) Kosmio Theme-Baukasten & Design-Studio (kosmio-theme-studio); (3) Kosmio Barrierefreiheit & EasyMode (kosmio-access); (4) Kosmio Security Center 2.0 & Haertungs-Score (kosmio-secscore)

## 2026.68.0 — „Ardeo“ (Reiher) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `ardeo.png` (`#00E5FF` / `#64FFDA`)

- Milestone 2026.68.0 Ardeo (Reiher, 0 neue Arch-Pakete, Backlog #92-#93 & Vielleicht #1-#2): (1) Kosmio Retro-Achievements & Trophaeen-Vitrine (kosmio-cheevos); (2) Kosmio SoundPacks System-Klangwerkstatt (kosmio-soundpacks); (3) Kosmio Lokaler KI-Desktop-Assistent & Semantische Suche (kosmio-copilot); (4) Kosmio To-Go Tragbares LUKS2-USB/NVMe-OS (kosmio-togo)

## 2026.67.0 — „Antilopo“ (Antilope) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `antilopo.png` (`#00E5FF` / `#FF4081`)

- Milestone 2026.67.0 Antilopo (Antilope, 0 neue Arch-Pakete, Backlog #88-#91): (1) Kosmio Cinema-Curtain OLED-Vorhang fuer Neben-Monitore (kosmio-curtain); (2) Kosmio PerGame Vollautomatischer Per-Spiel-Wechsler (kosmio-pergame); (3) Kosmio Gyro-Aim & DSU-Motion-Server (kosmio-gyro); (4) Kosmio GameGallery Zentrale Spiele-Screenshot- & HDR-Chronik (kosmio-gamegallery)

## 2026.66.0 — „Surikato“ (Erdmännchen) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `surikato.png` (`#FF9100` / `#1DE9B6`)

- Milestone 2026.66.0 Surikato (Erdmaennchen, 0 neue Arch-Pakete, Backlog #84-#87): (1) Kosmio EarGuard Brickwall-Ohrschutz & Discord-Ausgleich (kosmio-earguard); (2) Kosmio PadWake Controller-Auto-Sleep (kosmio-padwake); (3) Kosmio LockStudio Multi-Monitor-Sperrbildschirm (kosmio-lockstudio); (4) Kosmio Soundboard 16-Pad PipeWire-Soundboard (kosmio-soundboard)

## 2026.65.0 — „Lemuro“ (Lemur) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `lemuro.png` (`#FFD600` / `#00B0FF`)

- Milestone 2026.65.0 Lemuro (Lemur, 0 neue Arch-Pakete, Backlog #80-#83): (1) Kosmio PlayStats Plattformuebergreifendes Spielzeit-Tagebuch (kosmio-playstats); (2) Kosmio WinThrow Monitor-Tausch & Fenster-Wurf (kosmio-winthrow); (3) Kosmio MouseLock Maus-Falle fuer Strategie & Retro-VMs (kosmio-mouselock); (4) Kosmio GameFreeze Btrfs-Update-Schutz (kosmio-gamefreeze)

## 2026.64.0 — „Tapiro“ (Tapir) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `tapiro.png` (`#B388FF` / `#64FFDA`)

- Milestone 2026.64.0 Tapiro (Tapir, 0 neue Arch-Pakete, Backlog #76-#79): (1) Kosmio Sidetone Low-Latency-Mithoerton & Raum-Transparenz (kosmio-sidetone); (2) Kosmio WakeCtrl ACPI-Standby-Waechter (kosmio-wakectrl); (3) Kosmio GameGamma Digital Vibrance & Black-Equalizer (kosmio-gamegamma); (4) Kosmio LiveWall Hardware-Video-Wallpapers (kosmio-livewall)

## 2026.63.0 — „Kapibaro“ (Wasserschwein) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kapibaro.png` (`#FFD54F` / `#26C6DA`)

- Milestone 2026.63.0 Kapibaro (Wasserschwein, 0 neue Arch-Pakete, Backlog #72-#75): (1) Kosmio Player-Slots Btrfs-Spielstand-Profile (kosmio-playerslots); (2) Kosmio Retro-Turbo Rapid-Fire & Stick-Swap (kosmio-turbo); (3) Kosmio NightMode Audio Dialog-Boost (kosmio-nightmode); (4) Kosmio PadOrder & HidHide Controller-Sortierer (kosmio-padorder)

## 2026.62.0 — „Vombato“ (Wombat) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `vombato.png` (`#80D8FF` / `#FFAB40`)

- Milestone 2026.62.0 Vombato (Wombat, 0 neue Arch-Pakete, Backlog #68-#71): (1) Kosmio ColorMatch Visueller Weisspunkt-Abgleich (kosmio-colormatch); (2) Kosmio AEC WebRTC Echo-Ausloeschung (kosmio-aec); (3) Kosmio StutterFix NTSYNC & split_lock Inspektor (kosmio-stutterfix); (4) Kosmio OLED Care Einbrennschutz (kosmio-oled-care)

## 2026.61.0 — „Iguano“ (Leguan) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `iguano.png` (`#69F0AE` / `#FFEA00`)

- Milestone 2026.61.0 Iguano (Leguan, 0 neue Arch-Pakete, Backlog #64-#67): (1) Kosmio Anti-Cheat- & Proton-Kompatibilitaets-Berater (kosmio-compat-check); (2) Kosmio DualSense Adaptive-Trigger- & Haptik-Studio (kosmio-haptics); (3) Kosmio FastCap 4K60/10-Bit-Direktrekorder (kosmio-fastcap); (4) Kosmio Smart-Mirror 21:9/16:9 Spiegel (kosmio-mirror)

## 2026.60.0 — „Kormorano“ (Kormoran) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kormorano.png` (`#26C6DA` / `#76FF03`)

- Milestone 2026.60.0 Kormorano (Kormoran, 0 neue Arch-Pakete, Backlog #60-#63): (1) Kosmio CursorPro Multi-Monitor-Mauslotse (kosmio-cursorpro); (2) Kosmio AutoLight Umgebungslicht-Automatik (kosmio-autolight); (3) Kosmio Audio-Ducking Sprach-Vorrang (kosmio-ducking); (4) Kosmio Bluetooth LE Audio LC3 & Low-Latency (kosmio-bt-le)

## 2026.59.0 — „Hieno“ (Hyäne) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `hieno.png` (`#FFAB40` / `#D500F9`)

- Milestone 2026.59.0 Hieno (Hyaene, 0 neue Arch-Pakete, Backlog #56-#59): (1) Kosmio Audio-Guard Prioritaets-Kaskade & Pegelschutz (kosmio-audio-guard); (2) Kosmio AudioMeter Broadcast-LUFS & Phasen-Dock (kosmio-audiometer); (3) Kosmio CamGuard Kamera-/Mikro-Kill-Switch (kosmio-camguard); (4) Kosmio GameConfig 1-Klick Spiele-INI-Tuner (kosmio-gameconfig)

## 2026.58.0 — „Lamo“ (Lama) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `lamo.png` (`#FF80AB` / `#00E5FF`)

- Milestone 2026.58.0 Lamo (Lama, 0 neue Arch-Pakete, Backlog #52-#55): (1) Kosmio MultiTrack-Rec 8-Spur-PipeWire-Rekorder (kosmio-multitrack-rec); (2) Kosmio USBLab Bandbreiten- & Polling-Inspektor (kosmio-usblab); (3) Kosmio HDR-View 10-Bit-JXL/AVIF/EXR-Viewer (kosmio-hdr-view); (4) Kosmio PiP-Studio Universelles Mini-Fenster (kosmio-pip)

## 2026.57.0 — „Kamelo“ (Kamel) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kamelo.png` (`#FFB300` / `#FF6D00`)

- Milestone 2026.57.0 Kamelo (Kamel, 0 neue Arch-Pakete, Backlog #48-#51): (1) Kosmio Shader-Pre-Warming- & Vulkan-Cache-Manager (kosmio-shaders); (2) Kosmio Pro-Audio Latenz-, IRQ- & XRUN-Labor (kosmio-audiolab); (3) Kosmio Frametime- & Proton-Benchmark-Suite (kosmio-frametime); (4) Kosmio LipSync Audio-Verzoegerungs-Kalibrator (kosmio-lipsync)

## 2026.56.0 — „Oceloto“ (Ozelot) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `oceloto.png` (`#FFAB00` / `#00E676`)

- Milestone 2026.56.0 Oceloto (Ozelot, 0 neue Arch-Pakete, Backlog #44-#47): (1) Kosmio NetQoS Anti-Bufferbloat CAKE (kosmio-netqos); (2) Kosmio Ultra-Wide-Gaming-Fixer & Monitor-Split (kosmio-ultrawide); (3) Kosmio PhoneCam 4K-60fps-Webcam (kosmio-phonecam); (4) Kosmio KI-Audio-Restauration (kosmio-audio-restore)

## 2026.55.0 — „Manto“ (Mantarochen) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `manto.png` (`#18FFFF` / `#2979FF`)

- Milestone 2026.55.0 Manto (Mantarochen, 0 neue Arch-Pakete, Backlog #40-#43): (1) Kosmio Heimnetz-Spiele-Cache & Steam-LAN-Turbo (kosmio-steam-lan); (2) Kosmio Audio-Matrix Submix-Konsole (kosmio-audio-matrix); (3) Kosmio Live-Scheduler sched_ext/scx (kosmio-sched); (4) Kosmio Bit-Perfect USB-DAC Center (kosmio-dac)

## 2026.54.0 — „Skorpio“ (Skorpion) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `skorpio.png` (`#FF5252` / `#FFD740`)

- Milestone 2026.54.0 Skorpio (Skorpion, 0 neue Arch-Pakete, Backlog #36-#39): (1) Kosmio Multi-Monitor-Panorama-Span & OLED-Schoner (kosmio-screensaver); (2) Kosmio Hi-Res Musikbibliotheks- & ReplayGain-Studio (kosmio-audiolib); (3) Kosmio Retro-Controller-, Lightgun- & Adapter-Hub (kosmio-retro-io); (4) Kosmio Multicam-Regie fuer OBS & Kdenlive (kosmio-multicam)

## 2026.53.0 — „Meduzo“ (Qualle) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `meduzo.png` (`#E040FB` / `#00E5FF`)

- Milestone 2026.53.0 Meduzo (Qualle, 0 neue Arch-Pakete, Backlog #32-#35): (1) Kosmio Remote HDMI-CEC & Gamepad-Maus (kosmio-remote); (2) Kosmio Visualizer Audio-Live-Hintergruende (kosmio-visualizer); (3) Kosmio Video-KI-Restauration & 60fps-RIFE (kosmio-video-ai); (4) Kosmio Controller-Stick-Drift- & Kalibrierungs-Labor (kosmio-sticklab)

## 2026.52.0 — „Foko“ (Seehund) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `foko.png` (`#00B0FF` / `#64FFDA`)

- Milestone 2026.52.0 Foko (Seehund, 0 neue Arch-Pakete, Backlog #28-#31): (1) Kosmio Voice FX Broadcast-Mikrofon-Kette (kosmio-voicefx); (2) Kosmio Arcade Metadata & ProtonDB-Hub (kosmio-arcade-sync); (3) Kosmio Retro-CRT- & LCD-Shader-Studio (kosmio-crt-shaders); (4) Kosmio Stems Lokaler KI-Spuren-Trenner (kosmio-stems)

## 2026.51.0 — „Hipopotamo“ (Nilpferd) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `hipopotamo.png` (`#7C4DFF` / `#18FFFF`)

- Milestone 2026.51.0 Hipopotamo (Nilpferd, 0 neue Arch-Pakete, Backlog #24-#27): (1) Kosmio Dual-Audio PipeWire Combine-Sink (kosmio-dual-audio); (2) Kosmio Surround/Bitstream/HRTF-Center (kosmio-surround); (3) Kosmio Retro-Disc-Archiv & CHD-Werkstatt (kosmio-disc-archive); (4) Kosmio Ambilight Echtzeit-Lichtsync (kosmio-ambilight)

## 2026.50.0 — „Rinoceronto“ (Nashorn) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `rinoceronto.png` (`#40C4FF` / `#FF6E40`)

- Milestone 2026.50.0 Rinoceronto (Nashorn, 0 neue Arch-Pakete, Backlog #20-#23): (1) Kosmio ColorCal USB-Kolorimeter-Kalibrierung (kosmio-colorcal); (2) Kosmio Gamescope/VRR/HDR-Gaming-Konsole (kosmio-display-gaming); (3) Kosmio Retro-Konsolen- & VHS-Digitalisierungs-Studio (kosmio-capture-pro); (4) Kosmio Vinyl- & Kassetten-Restaurations-Studio (kosmio-vinyl)

## 2026.49.0 — „Krokodilo“ (Krokodil) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `krokodilo.png` (`#00E676` / `#FFD600`)

- Milestone 2026.49.0 Krokodilo (Krokodil, 0 neue Arch-Pakete, 536 echte Tier-Wallpapers fuer 67 Codenames, Backlog #16-#19): (1) Kosmio CamFX KI-Webcam-Studio (kosmio-camfx) mit Bokeh, Center-Stage & LUTs auf /dev/video10; (2) Kosmio AI-Vision (kosmio-ai-vision) mit lokaler 4x Real-ESRGAN Hochskalierung & Freisteller; (3) Kosmio SimRig (kosmio-simrig) fuer Lenkraeder (270-900 Grad), FFB & HOTAS; (4) Kosmio PhoneSync (kosmio-phonesync) fuer deduplizierten USB-Foto-Sync & lokales iPhone-/Android-Backup

## 2026.48.0 — „Alko“ (Elch) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `alko.png` (`#00E5FF` / `#FF7043`)

- Milestone 2026.48.0 Alko (Elch, 0 neue Arch-Pakete, 384 echte Tier-Wallpapers fuer 48 Codenames, Backlog #12-#15): (1) Kosmio Stage Vortrags-Regie (kosmio-stage) mit Referenten-Notizen, Countdown, Cues & stoerungsfreiem Beamer-Schutz; (2) Kosmio Instant-Replay (kosmio-replay) mit Hardware-RAM-Ringpuffer (NVENC/VAAPI/AV1) & <10-MB Discord-Clip-Export; (3) Kosmio AutoEQ (kosmio-autoeq) mit Harman-Target Kopfhörer-Datenbank fuer EasyEffects/PipeWire & Lautsprecher-Sweep; (4) Kosmio Sidecar (kosmio-sidecar) fuer iPad/Tablet/Zweit-Laptop als virtuellen Wayland-Zweitmonitor per USB oder WLAN

## 2026.47.0 — „Leopardo“ (Leopard) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `leopardo.png` (`#00E5FF` / `#FFAB00`)

- Milestone 2026.47.0 Leopardo (Leopard, 0 neue Arch-Pakete, 376 echte Tier-Wallpapers fuer 47 Codenames, Backlog #8-#11): (1) Kosmio Spaces Lebenswelten-Trennung (kosmio-spaces) fuer Privat, Homeoffice & Livestream per 1 Klick (Vivaldi-Profil, DND, Zwischenablage-Reset, Audio/Webcam); (2) Kosmio Studio-Ingest (kosmio-ingest) fuer SD-/CFexpress-Kamerakarten mit paralleler Doppel-Kopie, 100%-SHA-256-Verifikation, Kdenlive-Proxies & sicherem Auswerfen; (3) Kosmio Retro-Computer-Museum (kosmio-museum) mit BYO-Profilen fuer Amiga 500/1200, C64, Atari ST, MSX2 & Haiku/BeOS-VM inkl. CRT-Shadern & Kosmio-Arcade-Sync; (4) Kosmio Zeitkapsel 30-Jahre-Langzeitarchiv (kosmio-timecapsule) mit offenen Formaten, SHA-256-Manifest, PAR2-/Block-Paritaet, M-DISC/Blu-ray-Volumenplaner & jaehrlicher Bitrot-Prueferinnerung

## 2026.46.0 — „Pelikano“ (Pelikan) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pelikano.png` (`#00E5FF` / `#FFB300`)

- Milestone 2026.46.0 Pelikano (Pelikan, 0 neue Arch-Pakete, 368 echte Tier-Wallpapers fuer 46 Codenames, Backlog #4-#7): (1) Kosmio Proton-/Wine-Prefix- & Spiele-Mod-Werkstatt (kosmio-modhub) mit Winetricks, Launch-Env & Btrfs-Reflink-Mod-Profilen inkl. 1-Klick-Vanilla-Reset; (2) Kosmio Hardware-Quirks & Laptop-Doktor 2.0 (kosmio-hwdoc) mit reversiblen 1-Klick-Fixes fuer NVIDIA Suspend, S0ix-Standby, WLAN-PowerSave, HDA-Audio-Knacksen & Laptop-EC-Sensoren; (3) Kosmio Fenster-Zonen & Arbeitsflaechen-Sitzungen (kosmio-workspaces) mit 21:9-/4K-Kachelzonen & 1-Klick Projekt-Session-Restore; (4) Kosmio Heimkino- & Lokale Mediathek (kosmio-cinema) mit SxxExx-Erkennung, Weiterschauen, Hardware-AV1/NVDEC via mpv & Smart-TV-DLNA

## 2026.45.0 — „Zebro“ (Zebra) · `NEW FEATURE / MILESTONE` · 2026-12-26

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `zebro.png` (`#00E5FF` / `#E040FB`)

- Milestone 2026.45.0 Zebro (Zebra, 0 neue Arch-Pakete, 360 echte Tier-Wallpapers fuer 45 Codenames, Top-3 Architektur-Builds aus ROADMAP_BACKLOG.md): (1) Kosmio Unified Software-Center (kosmio-store) vereint alle 6 Paketwelten (Arch/Pacman, Flathub, Snap, .AppImage, .deb & .rpm) inkl. Suche, Update-Warteschlange, Pre-Install Btrfs-Snapshot & 1-Klick-Undo; (2) Kosmio Worlds 2.0 (kosmio-worlds) als nahtlose Multi-OS-Bruecke ueber alle 6 Subsysteme inkl. gemeinsamem ~/Kosmio-Exchange, Multi-OS Startmenue-Sync, Alle-Welten-Pause & Welt-Snapshots; (3) Kosmio Rescue-Boot-Modus & Diagnose-Umgebung (kosmio-rescue-mode) mit eigenem 2. Boot-Eintrag auf ISO (04-kosmio-rescue.conf) & installiertem System (kosmio-rescue.conf / Syslinux LABEL kosmio-rescue), grafischem Notfall-Cockpit, A/B-Rollback, LUKS2-Assistent, Chroot-Planer & Diagnose-Integration (memtest86+, memtest86+-efi, edk2-shell); (4) Docker-Staging Audit-Fix fuer tote systemd-Symlinks in kosmio-audit

## 2026.44.0 — „Kanguruo“ (Känguru) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kanguruo.png` (`#00E5FF` / `#FF6E40`)

- Milestone 2026.44.0 Kanguruo (Kaenguru, 0 neue Arch-Pakete, 352 echte Tier-Wallpapers fuer 44 Codenames): (1) Kosmio Lokaler Laufwerks- & Auto-Mount-Manager (kosmio-mounts) fuer 2. NVMe/SSD, Steam-Spieleplatten & lokale Windows-NTFS-/exFAT-Partitionen mit boot-sicherem UUID/nofail/x-systemd.automount & .bak-Backup; (2) Kosmio AppImage-Integrator & Startmenue-Editor (kosmio-menuedit) mit 1-Klick .AppImage-Integration nach ~/Applications/, eigenem Starter-Editor & NoDisplay-Ausblenden; (3) Kosmio Maus-, Touchpad- & Zeiger-Studio (kosmio-input) mit Gaming-Flat (Beschleunigung aus), Natuerlichem Scrollen, Tap-to-Click & Handballenschutz direkt fuer COSMIC Wayland; (4) Kosmio Benachrichtigungs-, Ruhezeit- & Klang-Center (kosmio-notify) mit systemd-Ruhezeit-Timer, DND, Verlauf & System-Klangschemata; (5) Copyright-Notice repo-weit auf Copyright © 2026 Thomas Mueller (itm) aktualisiert

## 2026.43.0 — „Elefanto“ (Elefant) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `elefanto.png` (`#00E5FF` / `#FFC107`)

- Milestone 2026.43.0 Elefanto (Elefant, 0 neue Arch-Pakete, 344 echte Tier-Wallpapers fuer 43 Codenames): (1) Kosmio Per-App Audio-Mixer & Ausgangs-Profile (kosmio-mixer) im EarTrumpet-Stil fuer PipeWire mit Live-Ausgangs-Umleitung pro App, Pegelreglern & 1-Klick Audio-Szenen (Desktop-Boxen, Gaming-Headset, Wohnzimmer-TV, Studio); (2) Kosmio Benutzer-, Gruppen-, SSH-Keys & Autologin-Center (kosmio-users) fuer lokale Benutzerkonten, 9 Kosmio-Hardware-Gruppen (wheel/docker/libvirt/kvm/realtime/video/audio/input/plugdev), SSH authorized_keys & cosmic-greeter/greetd Autologin; (3) WONT_DO.md um #27 (kosmio-snippets) & #28 (kosmio-netprofiles) erweitert

## 2026.42.0 — „Baleno“ (Wal) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `baleno.png` (`#00E5FF` / `#536DFE`)

- Milestone 2026.42.0 Baleno (Wal, 0 neue Arch-Pakete, 336 echte Tier-Wallpapers fuer 42 Codenames): (1) Kosmio Boot- & UEFI-Manager (kosmio-bootmgr) fuer systemd-boot & UEFI-NVRAM inkl. Standard-OS, Timeout, 1-Klick Einmal-Neustart in Windows/UEFI-BIOS & Kernel-Parameter-Editor mit .bak-Backup; (2) Kosmio Autostart-, Dienst- & Timer-Zentrale (kosmio-startup) fuer ~/.config/autostart, alle systemd User-/System-Timer & Dienste inkl. Live-journalctl-Logs; (3) Kosmio Bluetooth-Audio- & Funk-Zentrale Pro (kosmio-bluetooth) fuer 1-Klick LDAC/aptX HD/AAC/SBC-XQ vs. HFP/mSBC, WirePlumber HiFi-Auto-Switch-Schutz & BT-Stack-Reset; (4) Kosmio Standard-Apps-, MIME- & Protokoll-Studio (kosmio-mimes) fuer Dateitypen, Link-Protokolle, 1-Klick-Vorlagen & Bereinigung verwaister .desktop-Verknuepfungen

## 2026.41.1 — „Koalo“ (Koala) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `koalo.png` (`#40C4FF` / `#69F0AE`)

- Block 1 & Block 3 Vollhaertung (2026.41.1 Koalo): Super+V GTK4 Clipboard-Picker Popup, firewalld & systemd-resolved ab Werk im ISO & Installer (+ /etc/resolv.conf Stub & Snapper Timeline/ALLOW_USERS), kosmio-family mit pam_time.so + 5-Min.-Guard-Timer + Prozess-App-Blocker, kosmio-backup 0600-Schluessel/Keyring fuer unbeaufsichtigte Timer, kosmio-snapshots GUI-Buttons fuer Einzeldatei- & System-Rollback, sauberes systemd Timer Enable/Disable (lan/dynamic-desktop/battery-hub), cosmic-randr Live-Parser & Live-HDR, Drivers DKMS-Rebuild/Blacklist/boltctl, Photos EXIF DateTimeOriginal + Privacy-Clean-Button, Recorder Gtk.FileDialog sowie 6 neue native GTK4-GUIs (privacy, backup, subsystem, power, upgrade, ai)

## 2026.41.0 — „Koalo“ (Koala) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `koalo.png` (`#40C4FF` / `#69F0AE`)

- Milestone 2026.41.0 Koalo (Koala, 0 neue Arch-Pakete, 328 echte Tier-Wallpapers fuer 41 Codenames): (1) Kosmio Szenen & 1-Klick-Fokus-Modi (kosmio-scenes) fuer Arbeit, Gaming, Studio/Aufnahme, Reise/Akku & eigene Workflows; (2) Kosmio Snapshot-Timeline & Visueller Diff (kosmio-snapshots) als Btrfs/Snapper Zeitmaschine mit Datei-Diff & Einzeldatei-/System-Rollback; (3) Kosmio Geraete-Akku-Zentrale (kosmio-battery-hub) fuer Laptop-Gesundheit/Zyklen, BT-Kopfhoerer, Funkmaus, Gamepads & < 15 % Warn-Timer; (4) WONT_DO.md um #26 (kosmio-letters) erweitert

## 2026.40.0 — „Pando“ (Panda) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pando.png` (`#00E676` / `#00E5FF`)

- Milestone 2026.40.0 Pando (Panda, 0 neue Arch-Pakete, 320 echte Tier-Wallpapers fuer 40 Codenames): (1) Kosmio Whiteboard (kosmio-board) als GTK4/Cairo-Skizzenbrett mit Stift, Marker, Pfeilen, Rahmen, Text, Hell-/Dunkel-/Punkt-/Karoraster, Multi-Folien & nativem SVG-/Mehrseiten-PDF-Export; (2) Kosmio Sticky-Notes (kosmio-notes) als schnelle farbige Desktop-Haftnotizen & abhakbare Checklisten mit Pinning, Sofort-Suche & Markdown-Export; (3) WONT_DO.md um #24 (kosmio-renamer) & #25 (kosmio-audiobook) erweitert

## 2026.39.0 — „Tukano“ (Tukan) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `tukano.png` (`#00E5FF` / `#FFD600`)

- Milestone 2026.39.0 Tukano (Tukan, 0 neue Arch-Pakete, 312 echte Tier-Wallpapers): (1) Kosmio Arcade (kosmio-arcade) vereint BYO Windows 3.11-Vista, Steam, Lutris, Heroic, DOSBox, ScummVM & RetroArch inkl. Favoriten, Spielzeit & Pre-Launch-Backup/Snapshot; (2) Kosmio Dynamic Desktop (kosmio-dynamic-desktop) mit Offline-Sonnenstand, automatischem Light/Dark-Theme-Wechsel & 39-Tiere-Wallpaper-Rotation per systemd Timer; (3) Kosmio Familien- & Bildschirmzeit-Center (kosmio-family) mit Tageslimits, PAM time.conf Schlafenszeit, SafeSearch-DNS & App-Sperren; (4) Kosmio Heimnetz- & Wake-on-LAN-Hub (kosmio-lan) mit Magic-Packet, WoL-Zeitplaenen, avahi mDNS, WLAN-Kanaelen & Latenz-/Jitter-Check

## 2026.38.4 — „Salamandro“ (Salamander) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `salamandro.png` (`#FFC400` / `#FF3D00`)

- Host-Startmenue-Integration fuer BYO Windows Legacy Spiele in kosmio-winlegacy: add-game, list-games, remove-game, sync-games (automatischer Import aus Gast-Share host-menu/*.tsv|*.json & Games/) & launch-game (schreibt autolaunch.bat + bootet VM ohne Setup-ISO), erzeugt echte COSMIC .desktop-Starter in ~/.local/share/applications/, neuer 3. GTK4-Tab 'Startmenue-Spiele', KCC-Aktionen sowie EXPORT-HOST-GAMES.bat & INSTALL-HOST-AUTOLAUNCH.bat auf der Companion-ISO

## 2026.38.3 — „Salamandro“ (Salamander) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `salamandro.png` (`#FFC400` / `#FF3D00`)

- Gefuehrte Hardware-Durchreichen-Assistenten (VFIO GPU, HDMI-Audio & USB-Passthrough) ausgebaut: neuer kosmio-passthrough GTK4-Assistent mit IOMMU-Ampel, automatischem GPU-/HDMI-Audio-/USB-Scanner, Boot-VGA-Schutz, Live-Bind/Unbind & 1-Klick VFIO-Setup; 2-Tab Durchreichen-UI, Code-43-Schutz (hv_vendor_id/kvm hidden) & USB-Passthrough direkt in kosmio-winlegacy (QEMU/VirtualBox) & kosmio-vmlab (Libvirt hostdev XML) integriert

## 2026.38.2 — „Salamandro“ (Salamander) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `salamandro.png` (`#FFC400` / `#FF3D00`)

- Windows Vista SP2 DirectX 10 / 10.1 (Shader Model 4.0 / 4.1) Support in kosmio-winlegacy ausgebaut: Penryn SSE4.1 CPU + Hyper-V Time Counter, Q35 PCIe Root-Port + x-vga=on VFIO GPU/HDMI-Audio Passthrough (--vfio-audio), VirtualBox VBoxSVGA WDDM 1.0 (--ioapic/--hpet + VBoxWindowsAdditions /with_wddm), WineD3D DX10 + dgVoodoo2 Download-Quellen, --dx10-mode Auswahl (auto/wined3d-dx10/vbox-wddm/warp/vfio) sowie SETUP-VISTA-DX10.bat, DEPLOY-VISTA-DX10-GAME.bat & VISTA-DX10-README.txt auf der Companion-ISO

## 2026.38.1 — „Salamandro“ (Salamander) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `salamandro.png` (`#FFC400` / `#FF3D00`)

- Windows 3.11 / DOS (Prae-95), Windows ME & Windows Vista SP2 (DX10/WDDM/Aero) im Bring-Your-Own-ISO Modus (kosmio-winlegacy) ergaenzt: 486 + Cirrus SVGA + SB16/AdLib + Floppy-Boot (--floppy) fuer Win 3.11, Pentium III + SoftGPU SM 3.0 + USB-Tablet fuer Win ME, Intel HD Audio + 256 MB VRAM + VirtualBox VBoxSVGA 3D/Aero fuer Vista (gesamt 7 Windows-Epochen)

## 2026.38.0 — „Salamandro“ (Salamander) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `salamandro.png` (`#FFC400` / `#FF3D00`)

- Native Windows 9x / 2000 / XP Mode Unterstützung mit 3D (kosmio-winlegacy): Bring-Your-Own-ISO (Win 95, 98SE/ME, 2000, XP SP3) auf QEMU/KVM (Primär) & VirtualBox (Optional) mit DirectX 9.0c / Shader Model 3.0 & älter + 3dfx Glide (SoftGPU, Mesa3D/WineD3D Companion-ISO, dgVoodoo2-Support & optionales VFIO-GPU-Passthrough), SB16/ES1370/AC97, SMB-Share (\\\\10.0.2.4\\qemu), QCOW2-Snapshots & GTK4-GUI
- Neues Esperanto-Tieremblem Salamandro (Salamander, #FFC400/#FF3D00) & 8 neue echte Feuersalamander-Wallpapers (Full Color & Greyscale in allen 4 Auflösungen -> 304 Tier-Wallpapers für 38 Codenames) inkl. Desktop-App, KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.37.0 — „Bizono“ (Bison) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `bizono.png` (`#FF7043` / `#40C4FF`)

- Grafischer Geräte-Manager & Treiber-Zentrale (kosmio-drivers): PCI-/USB-Hardware-Baum (lspci -k, lsusb -t), aktive Kernel-Treiber, DKMS-Status, Firmware-Check & 1-Klick Hardware-Steckbrief (Markdown/JSON) in nativer GTK4-GUI (0 Zusatzpakete)
- System-Protokoll-, Kernel- & Absturz-Konsole (kosmio-logs): GNOME Logs (Arch extra, GTK4) + Boot-Fehlerfilter (journalctl -b -p err), coredumpctl-Absturz-Übersicht & anonymisierter Diagnose-Export (maskiert IPs, MACs & Hostnamen)
- 1-Klick-VM-Labor & Windows-11-TPM2-Assistent (kosmio-vmlab): GNOME Boxes (Arch extra) + 1-Klick Libvirt/KVM XML-Profile aus ISO inkl. Windows 11 (UEFI OVMF + virtuelles TPM 2.0 swtpm + Q35 + SPICE) & Linux Test-VMs
- Won't-Do-Liste (#23) ergänzt: System-Pflege & Intelligenter Speicher-Aufräumer (bleachbit, kosmio-cleaner) dauerhaft als Out-of-Scope dokumentiert
- Neues Esperanto-Tieremblem Bizono (Bison, #FF7043/#40C4FF) & 8 neue echte Bison-Wallpapers (Full Color & Greyscale in allen 4 Auflösungen -> 296 Tier-Wallpapers für 37 Codenames) inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.36.0 — „Gazelo“ (Gazelle) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `gazelo.png` (`#FFAB00` / `#00E5FF`)

- Hex-Editor & Binär-/Savegame-Inspektor (kosmio-hex): GHex (offizielles Arch extra, GTK4) + Magic-Bytes-Format-Erkennung (16 Signaturen), Hex+ASCII-Dump, Strings-Extraktion, Byte-für-Byte Binär-Diff & GTK4-GUI
- Won't-Do-Liste (#20–#22) ergänzt: Projekt-Zeiterfassung (kosmio-timetrack), 3D-Planetarium (stellarium) & 10-Finger-Schreibtrainer (klavaro) dauerhaft als Out-of-Scope dokumentiert
- Neues Esperanto-Tieremblem Gazelo (Gazelle, #FFAB00/#00E5FF) & 8 neue echte Gazelo-Wildtier-Wallpapers (Full Color & Greyscale in allen 4 Auflösungen -> 288 Tier-Wallpapers für 36 Codenames) inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.35.0 — „Pavo“ (Pfau) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pavo.png` (`#00D4FF` / `#00E676`)

- 280 echte Wildtier-Codename-Wallpapers (Full Color & Rec.709 Greyscale) für alle 35 Build-Codenamen (Lupo bis Pavo) in allen 4 Kosmio-Auflösungen (1920x1080, 3840x2160, 3440x1440, 5120x2160) inkl. kosmio-wallpaper codename-Selektor & COSMIC-Picker-Integration
- Boot-Geschwindigkeits-Profiler & Startzeit-Optimierer (kosmio-bootperf): GTK4-Dashboard für systemd-analyze (time, blame, critical-chain), 1-Klick Boot-Flamegraph-SVG & sichere Optimierungshinweise
- Sprachmemo-Rekorder & EBU-R128-Lautheits-Studio (kosmio-recorder): GNOME Sound Recorder (FLAC/Opus/MP3) + optionales RNNoise-KI-Mikrofon + FFmpeg loudnorm (-16 LUFS)
- Mindmap- & Flussdiagramm-Studio (kosmio-diagrams): VYM (View Your Mind) & Graphviz (dot -> SVG/PNG/PDF) inkl. 1-Klick-Vorlagen & GTK4-GUI
- Klassische Offline-Pausenspiele (kosmio-classics): AisleRiot Solitär (80+ Varianten), GNOME Chess + GNU Chess, Sudoku, Minesweeper & Mahjongg — 100% offline & werbefrei
- Neues Esperanto-Tieremblem Pavo (Pfau, #00D4FF/#00E676) & 9 verifizierte offizielle Arch extra-Pakete inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.34.0 — „Testudo“ (Schildkröte) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `testudo.png` (`#00E5A0` / `#FFB74D`)

- Daten-Integritäts-, Prüfsummen- & Langzeit-Archiv-Schutz (kosmio-integrity): Collision (GTK4 Hash-Prüfer für SHA-256/SHA-512/BLAKE3/MD5), par2cmdline (PAR 2.0 Bitrot-Reparaturblöcke), nativer Hash-Vergleich & sicheres Überschreiben (shred)
- Foto-Alben-Verwaltung & Diashow-Galerie (kosmio-photos): Shotwell (Zeitleiste, Alben, Bewertungen & Diashow) + automatische Jahr/Monat-Sortierung für Kamera-Importe (~/Bilder/Kamera -> ~/Bilder/Alben/YYYY/MM)
- Video-Untertitel- & Synchronisations-Studio (kosmio-subtitles): Aegisub (.srt/.ass/.vtt Editor mit Wellenform-Timing), 1-Klick-Zeitversatz-Korrektur (+/- Sek.), SRT->WebVTT-Konverter & verlustfreies FFmpeg-Muxing
- Won't-Do-Liste (#19) ergänzt: Notensatz-, Stimmgerät- & Rhythmus-Studio (musescore, hydrogen) dauerhaft als Out-of-Scope dokumentiert
- Neues Esperanto-Tieremblem Testudo (Schildkröte, #00E5A0/#FFB74D) & 4 verifizierte offizielle Arch extra-Pakete inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.33.0 — „Hirundo“ (Schwalbe) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `hirundo.png` (`#00B0FF` / `#FFEA00`)

- Wetter-, Luftqualitäts- & Unwetter-Zentrale (kosmio-weather): GNOME Weather (offizielles Arch extra) + API-Key-freie Open-Meteo / DWD ICON Integration für Temperatur, Regenrisiko, UV-Index, EU-AQI, Unwetter-Warnhinweise, GTK4-GUI & täglichen Morgen-Timer (systemd)
- Won't-Do-Liste (#16–#18) aktualisiert: Lokaler 2FA-Authenticator, QR-/Barcode-/SEPA-GiroCode-Studio und Desktop-Übersetzer dauerhaft als Out-of-Scope dokumentiert
- Neues Esperanto-Tieremblem Hirundo (Schwalbe, #00B0FF/#FFEA00) inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.32.0 — „Narvalo“ (Narwal) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `narvalo.png` (`#1DE9B6` / `#7C4DFF`)

- Kosmio Automator (kosmio-automate): Grafische GTK4 Aufgabenplanung & Ordner-Regeln auf nativen systemd-User-Timern & systemd.path-Units inkl. 1-Klick-Vorlagen (Paperless-Posteingang, GameVault-Wochenbackup, Shader-Cleanup)
- Bildschirmzeit, Fokus-Sitzungen & 20-20-20-Augenschutz (kosmio-focus): Deep-Work Pomodoro-Timer mit automatischem COSMIC Nicht-stören, 20-20-20 Augenpausen-Coach & 100% lokaler Nutzungszeit-Statistik
- Karten-, GPS-Track- & Reise-Werkstatt (kosmio-maps): GNOME Maps (OpenStreetMap), GPXSee (GPX/FIT/TCX/KML mit Höhen-/Geschwindigkeitsprofilen) & GPSBabel-Konverter + GPX-Analyse
- Privates Haushaltsbuch & Bank-CSV-Assistent (kosmio-finance): HomeBank (100% lokal & offline) + Konverter für Sparkasse, ING, DKB & Volksbank CSV-Exporte ins HomeBank-Format
- Neues Esperanto-Tieremblem Narvalo (Narwal, #1DE9B6/#7C4DFF) & 4 verifizierte offizielle Arch extra-Pakete inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.31.0 — „Pingveno“ (Pinguin) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pingveno.png` (`#00E5FF` / `#FFCA28`)

- Desktop-Grundausstattung & PIM-Hub (kosmio-essentials): Loupe Bildbetrachter, File Roller Archiv-Manager, Qalculate! Profi-Rechner, GNOME Clocks, Calendar, Contacts & Evolution Data Server inkl. 1-Klick CalDAV/CardDAV-Assistent (Nextcloud, iCloud, Google, Posteo, Mailbox.org)
- Papierloses Büro & Spotlight-Volltextsuche (kosmio-paperless): 100% lokale durchsuchbare PDF/A-Archivierung (Poppler + Tesseract DE/EN + Ghostscript), Posteingangs-Automatik & Blitz-Volltextsuche über PDF, ODT, DOCX, EPUB & Text (ripgrep-all) in nativer GTK4-GUI
- Gaming-Tresor (kosmio-gamevault): SHA-512-verifizierter 1-Klick GE-Proton Updater für Steam, Lutris & Heroic, versioniertes SHA-256 Savegame-Backup & Restore (Steam/Wine/DOSBox/ScummVM/RetroArch) sowie Shader-Cache-Bereinigung
- Webradio-, Podcast- & RSS-Zentrale (kosmio-feeds): NewsFlash (Libadwaita RSS), Shortwave (30.000+ Webradios), gPodder (Podcasts) & kuratierter OPML 2.0 Import/Export
- Neues Esperanto-Tieremblem Pingveno (Pinguin, #00E5FF/#FFCA28) & 12 verifizierte offizielle Arch extra-Pakete inkl. KCC-, Notices- & 3-Runden-Audit-Vollverdrahtung

## 2026.30.0 — „Flamingo“ (Flamingo) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `flamingo.png` (`#FF5E99` / `#FFB74D`)

- Font- & Schriftglättungs-Studio (kosmio-fonts: Font Manager GUI + 1-Klick Fontconfig-Profile macOS-glatt, Windows-ClearType & HiDPI-Standard + lokaler Font-Installer)
- Download- & Medien-Archivierungs-Zentrale (kosmio-downloader: native GTK4-GUI für yt-dlp 4K-MP4/MP3/FLAC/Opus, aria2c 16x High-Speed-Download & qBittorrent)
- Videokonferenz-, Virtuelle-Kamera- & Meeting-Studio (kosmio-meeting: v4l2loopback-dkms /dev/video10 mit exclusive_caps=1 für OBS/Teams/Zoom/Discord, 1-Klick Meeting-Modus inkl. RNNoise+Studio-Cam+COSMIC-DND, Mikrofon-Mute-Toggle & GTK4 Teleprompter)
- Neues Esperanto-Tier-Emblem Flamingo (flamingo.png) & WONT_DO #15 (DBeaver/SQLiteBrowser/HTTPie ausgeschlossen)

## 2026.29.0 — „Oktopo“ (Oktopus) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `oktopo.png` (`#FF4081` / `#00E5FF`)

- Moderner Task-Manager, Autostart- & Live-Prozess-Netzwerk-Wächter (kosmio-taskmgr: Resources GTK4, btop, bandwhich & XDG-Autostart-Manager)
- PowerFiles Datei-Werkstatt (kosmio-powerfiles: GTK4 GUI + CLI für Regex-Massen-Umbenennung mit Kollisionsschutz, SHA256/fdupes Duplikat-Finder, ImageMagick WebP/AVIF/JPEG-Konverter & Ghostscript PDF-Komprimierer)
- Hi-Res Musik-Bibliothek, Auto-Tagging & Smart-TV DLNA-Center (kosmio-music-media: Strawberry Hi-Res Player, MusicBrainz Picard Auto-Tagger, playerctl MPRIS & MiniDLNA 1-Klick-WLAN-Medienserver)
- Neues Esperanto-Tier-Emblem Oktopo (Oktopus, oktopo.png) & WONT_DO #14 (Obsidian/Typst/Pandoc/Age/Seahorse ausgeschlossen)

## 2026.28.4 — „Albatroso“ (Albatros) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `albatroso.png` (`#00BFA5` / `#FFD180`)

- Permanentes 3-Runden Release-, Build- & Regressions-Audit-Gate (kosmio-audit) für jedes zukünftige Shipment in kosmio-release ship, docker/build-iso.sh und KCC integriert
- Audit-Fixes: newline=LF-Schutz in build_offline_repo.py & kosmio_bootscreen_sync.py (0 CRLF-Regressionen), wine-mono/wine-gecko in archiso/slim-exclude.txt, byte-genaue SHA256-Plymouth-Emblem-Prüfung, automatische HTML-Preview-Synchronisierung bei jedem Shipping sowie vollständiger Fehler- & Fix-Bericht (docs/AUDIT_REPORT_2026_28_4.md & docs/AUDIT_REPORT.md)

## 2026.28.3 — „Albatroso“ (Albatros) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `albatroso.png` (`#00BFA5` / `#FFD180`)

- KCC Komplett-Audit (0 unverdrahtete Aktionen): Neue native GTK4/Libadwaita .deb/.rpm Paket-Installer-GUI (kosmio-pkg --gui) statt --help-Platzhalter, Flathub-Auto-Init in Bottles & Auto-Browser-Start für Open WebUI
- KCC im Root-Modus via sudo -i (kosmio-control-root + org.kosmio.control.policy): Startet KCC über sudo --preserve-env=... -i mit voller Wayland-Session; Systemaktionen laufen direkt als Root ohne Passwort-Dialog-Kaskaden, während Benutzer-Apps (Themes, PipeWire VAC, Lutris, Heroic, Flatpak, OBS, Bitwarden) sauber per runuser im echten Desktop-Benutzerkontext laufen
- First-Run Preprovisioning Engine (kosmio-first-run): Preprovisioniert beim ersten Desktop-Login anhand von /etc/kosmio/subsystems.conf & /etc/kosmio/profiles.conf alle ausgewählten Apps, Profile & Subsysteme (Lutris+8 LucasArts-Skripte, RetroArch, Heroic/Flathub, DOSBox/ScummVM FluidSynth, OBS AV1/NVENC, VAC A&B, Pro-Audio/RNNoise, Zed/Git, popup-freies Wine-Prefix, Waydroid Multi-Window, macOS/Classic-Mac/iOS VM-Ordner & Ollama) inkl. JSON-Bericht & Desktop-Benachrichtigung

## 2026.28.2 — „Albatroso“ (Albatros) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `albatroso.png` (`#00BFA5` / `#FFD180`)

- Kosmio Control Center (KCC) Launcher-Engine Fix: Live-Streaming-Konsole mit Auto-Scroll & Leeren-Button, 3 Ausführungsmodi (GUI detached ohne SIGPIPE, interaktives cosmic-term Terminal mit -- für Installer/TUI/Benchmarks & Echtzeit-Stream) sowie Fehler-/Erfolgs-Toasts
- Lutris, ScummVM, DOSBox & RetroArch Fix: Neue native GTK4/Libadwaita Retro- & LucasArts-Hub-GUI (kosmio-retro --gui) inkl. 1-Klick Lutris-Skript-Starter sowie direkte KCC-Buttons zum Starten von Lutris, ScummVM & RetroArch
- Heroic, Sunshine, WiVRn, LocalSend & Flatseal Fix: Automatische --user Flathub-Registrierung (flatpak remote-add --user --if-not-exists flathub) + direkter App-Start nach Installation + gebündelte Einzel-pkexec-Firewall-Aufrufe + non-blocking Flathub-Init beim First-Login

## 2026.28.1 — „Albatroso“ (Albatros) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `albatroso.png` (`#00BFA5` / `#FFD180`)

- Wine-Subsystem Fix: Offizielle Arch-Pakete wine-mono & wine-gecko im ISO + WINEDLLOVERRIDES=mscoree,mshtml= & WAYLAND_DISPLAY= beim First-Login-wineboot verhindern Wine-Mono-Download-Popups & Download-failed-Fehler vollständig
- Oberflächen-Themes Fix (kosmio-theme & kosmio-wallpaper): Echtes COSMIC Theme-Builder-Schema (v1 Option<Srgb>/Option<Srgba> + v2 Hex), Bereinigung kaputter Alt-v1/accent-Dateien, same-on-all=true + output.*-Sync für cosmic-bg, authentisches COSMIC Panel-/Taskleisten-Layout (Taskleiste unten für Windows 98–11, Top+Dock für macOS, Links-Dock für Ubuntu) sowie GTK3/GTK4 settings.ini & gsettings color-scheme
- Virtual Audio Cable Fix (kosmio-audio-cable): Korrektes pipewire-pulse pactl-Quoting für Beschreibungen mit Leerzeichen, unabhängige Live-Prüfung von Sink & Virtual Mic, persistente libpipewire-module-loopback-Konfiguration (Audio/Sink -> Audio/Source), Live-Mithören (monitor on/off), 440-Hz-Test-Ton, Sync- & Mixer-Buttons in der GTK4-GUI

## 2026.28.0 — „Albatroso“ (Albatros) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `albatroso.png` (`#00BFA5` / `#FFD180`)

- Systemweiter PipeWire-Sound-DSP & Kopfhörer-/Laptop-Equalizer (EasyEffects mit 5 Kosmio-Presets), Nahtloses Maus- & Tastatur-Sharing über PC/Mac/Linux (Deskflow & LAN Mouse inkl. Firewall-Ports), Notfall-Datenrettungs- & SD-Karten-Labor (TestDisk, PhotoRec & GNU ddrescue) sowie USV-/Notstrom-Manager für Workstations (NUT für APC/Eaton/CyberPower inkl. Btrfs-Sync Auto-Shutdown) + handgefertigtes Albatroso-Artwork

## 2026.27.0 — „Kameleono“ (Chamäleon) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kameleono.png` (`#76FF03` / `#00E5FF`)

- Automatisches Multi-Monitor- & Dock-Profil-Management + 1-Klick-Präsentationsmodus (kanshi & wlr-randr) sowie CD-, DVD- & Blu-ray-Werkstatt (libdvdcss, libbluray, libaacs, cdparanoia/FLAC Audio-CD-Ripper, cdrtools, dvd+rw-tools & Xfburn) + handgefertigtes Kameleono-Artwork

## 2026.26.0 — „Gepardo“ (Gepard) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `gepardo.png` (`#FFD740` / `#00E5FF`)

- Fingerabdruck- & Biometrie-Login (fprintd/libfprint + PAM mit Passwort-Fallback), iPhone/iPad USB-Bridge & 1-Klick-WLAN-Hotspot mit QR-Code (usbmuxd/libimobiledevice/ifuse/gvfs-afc), Webcam- & DSLR/Systemkamera-Pro-Center (v4l2-ctl Profile & gphoto2/gvfs-gphoto2) sowie Hardware-Benchmark- & Durchsatz-Suite (fio NVMe/SSD, sysbench CPU/RAM, iperf3 LAN/VPN) + handgefertigtes Gepardo-Artwork

## 2026.25.1 — „Korvo“ (Rabe) · `FIX SHIPPING` · 2026-12-20

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `korvo.png` (`#448AFF` / `#64FFDA`)

- 3-Pass Boot-Blocker Audit: VMware/VM PAM /etc/environment Greeter-Fix, LUKS2 TPM2_ENROLLED-Guard, Dual-Boot ESP <260MiB ENOSPC-Schutz, UEFI NVRAM-Fallback + Legacy BIOS Syslinux-Support, sicheres useradd + input/render, Btrfs-UUID/Bootloader-Check, A/B fstab & bootctl set-default, LUKS2 Boot-Rescue, Syslinux Memtest-Pfad, archiso -T0, BinderFS-Order & NM-wait-online Maskierung

## 2026.25.0 — „Korvo“ (Rabe) · `NEW FEATURE / MILESTONE` · 2026-12-20

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `korvo.png` (`#448AFF` / `#64FFDA`)

- Controller-/DualSense-/Grafiktablett-Hub (AntiMicroX, libwacom, evtest & udev), Laufwerks-/Partitions-/USB-Image-Werkstatt (GParted, GNOME Disks & SHA256 USB-Flasher), RAW-Foto-Studio & Privacy-Metadaten-Cleaner (Darktable, mat2 & ExifTool), Vollbild-Installer mit Live-ETA/Paket-MB-Zähler & Full-SSD-Vorschlag, GTK4/Pango-Markup-Fix, Deutsch-UTF8/QWERTZ, sichtbarer Plymouth-LUKS2-Prompt & 10x schnelleres Multithread-Post-Install (-T0 + Btrfs Reflink)

## 2026.24.0 — „Cigno“ (Schwan) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `cigno.png` (`#80D8FF` / `#E040FB`)

- KI-Mikrofon-Geräuschunterdrückung (PipeWire RNNoise / noise-suppression-for-voice), vorkonfigurierte COSMIC-Hotkeys (Super+Shift+O OCR, Super+V Clipboard, Super+Shift+K Control Center, Super+Shift+S Sandbox), WONT_DO-Update & handgefertigtes Cigno Neon-Artwork

## 2026.23.0 — „Pegazo“ (Pegasus) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `pegazo.png` (`#40C4FF` / `#FF80AB`)

- ZRAM-Swap (zstd) + EarlyOOM Anti-Freeze, Speicher-/Archiv-Pro (7zip, unrar, btop, Baobab, Meld), Video-Mastering (HandBrake AV1/NVENC, MKVToolNix, MediaInfo), PDF-Annotation & E-Book (Xournal++, Calibre), Input-Ergonomie & Barrierefreiheit (keyd + Orca), plus 4 handgefertigte Neon-Artworks (Pegazo, Kastoro, Lutro, Kolibro)

## 2026.22.0 — „Drako“ (Drache) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `drako.png` (`#00E676` / `#FF3D00`)

- 1-Klick Boot-Repair & Live-Rescue Toolkit (UEFI/Dual-Boot/LUKS2/Btrfs-Scrub), LVFS Firmware-Updates (fwupd) & Update-Notifier, Gaming-/Eingabe-Peripherie (OpenRGB, Piper/libratbag, Solaar), Wayland Clipboard-History (cliphist), Hi-Res Media (mpv AV1/Vulkan, VLC, yt-dlp), 1-Klick App-Sandboxing & Kiosk-Modus (Firejail/Cage/Flatseal) & handgefertigtes Drako Neon-Artwork

## 2026.21.0 — „Papilio“ (Schmetterling) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `papilio.png` (`#E040FB` / `#00E5FF`)

- AirDrop- & Smartphone-Brücke (LocalSend + KDE Connect + LAN-Firewall-Freigaben), Screenshot-OCR (Tesseract DE/EN + slurp/grim/wl-copy) & PDF-Pro-Suite (PDF Arranger + Evince), WONT_DO-Dokumentation & handgefertigtes Papilio Neon-Artwork

## 2026.20.0 — „Fenikso“ (Phönix) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `fenikso.png` (`#FF6D00` / `#00E5FF`)

- Lokale KI-Suite (Ollama + Open WebUI + CUDA/ROCm/Vulkan Auto-Setup), Drucken & Scannen Out-of-the-Box (CUPS/AirPrint/mDNS/SANE AirScan), Laptop- & Energie-Center (Power-Profile, 80%-Akkulimit, Hybrid-GPU), Display-Pro (ICC/HDR/Nachtlicht), Hardware-Diagnose (NVMe/SMART/lm_sensors), Mesh-VPN (Tailscale & ZeroTier), USBGuard + ClamAV Shield & handgefertigtes Fenikso Neon-Artwork

## 2026.19.0 — „Kolibro“ (Kolibri) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `kolibro.png` (`#00E5FF` / `#FF4081`)

- Hardware-Sicherheit (YubiKey/FIDO2 PAM & LUKS2), verschlüsseltes Backup-Center (Restic/Borg/Rclone + Timer), Pro-Audio/DAW Low-Latency Studio (PipeWire Realtime, Ardour, Carla, Yabridge), plus Gaming/Streaming/PCVR Hub (Heroic, RetroArch, Sunshine/Moonlight AV1 & WiVRn/ALVR OpenXR)

## 2026.18.1 — „Lutro“ (Otter) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `lutro.png` (`#26C6DA` / `#FFD54F`)

- 3-Pass-Skript-Audit & Bugfixes: Systemd Ordering-Cycles (healthcheck + waydroid-firstboot), mkinitcpio Fallback-Preset, deterministisches LUKS2-Recovery-Keyfile, A/B-Upgrade --bind=/boot & ucode-Guard, FAT32 sbctl-Deduplizierung, ISO-Repack Version-Glob & Container/Storage/Audio-Fixes

## 2026.18.0 — „Lutro“ (Otter) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Explizit als neues Milestone-Release angefordert.

*Bootscreen-Tier:* `lutro.png` (`#26C6DA` / `#FFD54F`)

- High-DPI Auto-Scaling & Live-Zoom (A-/A+/Ctrl+Zoom) im grafischen Installer, kosmio-hidpi Engine + Autostart für COSMIC Wayland/4K/VMs, Persistenz ins Zielsystem & Control-Center-Integration

## 2026.17.4 — „Kastoro“ (Biber) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kastoro.png` (`#8D6E63` / `#64FFDA`)

- Behebt fehlenden Boot-Eintrag nach UEFI-Installation (systemd-boot zeigte nur Reboot Into Firmware Interface): kopiert vmlinuz-linux aus /usr/lib/modules/*/vmlinuz bzw. bootmnt nach /mnt/boot, baut & verifiziert initramfs-linux.img inkl. Plymouth+sd-encrypt, legt Fallback-Eintrag an und führt sync + umount -R /mnt aus

## 2026.17.3 — „Kastoro“ (Biber) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kastoro.png` (`#8D6E63` / `#64FFDA`)

- Live-ISO Auto-Login (greetd [initial_session] direkt in COSMIC & Installer) sowie automatische passwortlose sudo -i / Polkit-Autorisierung für die Installation (werden im installierten Zielsystem durch kosmio-install sauber wieder entfernt)

## 2026.17.2 — „Kastoro“ (Biber) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kastoro.png` (`#8D6E63` / `#64FFDA`)

- Behebt systemd-Boot-Deadlock (cosmic-greeter.service hing inaktiv auf Job 228): systemctl start --no-block in kosmio-virt, TimeoutStartSec + .live-initialized Marker im Chroot, Entfernen von After=plymouth-quit.service & blockierendem snapd.seeded, Waydroid First-Boot erst nach graphical.target sowie video/render-Gruppen für cosmic-greeter

## 2026.17.1 — „Kastoro“ (Biber) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kastoro.png` (`#8D6E63` / `#64FFDA`)

- BIOS/UEFI Bootloader-Fix gegen ISOLINUX-6.04-ETCD-Hänger: offizielles releng Syslinux-Menü (whichsys.c32 + UI menu.c32 + Diagnose/Safe-Graphics), UEFI systemd-boot console-mode keep + Diagnose-Eintrag, exakter mkarchiso Repack-Fix (build._build_buildmode_iso + iso._build_iso_image) sowie case-insensitive .EFI-Signierung inkl. Kernel in efiboot.img

## 2026.17.0 — „Kastoro“ (Biber) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `kastoro.png` (`#8D6E63` / `#64FFDA`)

- ReFS/NTFS/FAT32/exFAT R/W Storage & VeraCrypt Manager (kosmio-storage + OpenReFS), Bitwarden Desktop, PipeWire Virtual Audio Cable Engine + qpwgraph (kosmio-audio-cable), UEFI Secure Boot ISO-Repack Fix (*._build_iso_image* + Kernel in efiboot.img + memtest86+/edk2-shell) sowie Vollverdrahtung von Installer, KCC, pkexec, WireGuard Live-Stats/QR, OBS global.ini/Szenen, Thunderbolt authorize-all & A/B-Upgrade

## 2026.16.0 — „Pumo“ (Puma) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `pumo.png` (`#FFAB40` / `#18FFFF`)

- Discord Desktop, Plug-and-Play HDMI Capture Karten Support (Elgato, AVerMedia, Magewell, Blackmagic, MacroSilicon, Razer, EVGA, ASUS), Hardware-AV1 (Intel Arc/Core Ultra oneVPL, AMD RDNA 3/4 VA-API, NVIDIA RTX 40/50 NVENC) & New NVENC (ab RTX 20 Turing+) OBS-Auto-Konfigurator (kosmio-obs-setup) sowie pv-Paket

## 2026.15.1 — „Kondoro“ (Kondor) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `kondoro.png` (`#FF6E40` / `#B388FF`)

- COSMIC Greeter Autostart-Fix: fehlenden systemd-Symlink /etc/systemd/system/graphical.target.wants/cosmic-greeter.service sowie PAM-Fallback (/etc/pam.d/cosmic-greeter) ergänzt, sodass der grafische Login-Bildschirm direkt nach Terminate Plymouth Boot Screen startet

## 2026.15.0 — „Kondoro“ (Kondor) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `kondoro.png` (`#FF6E40` / `#B388FF`)

- Dual-Boot / Koexistenz-Installation (Ubuntu-Stil mit bestehender EFI-Partition, Speicher-Schieberegler, ntfs-3g & os-prober), explizite Auswahl aller 6 OS-Subsysteme im Installer (Android, macOS/OS X, Classic Mac OS, Windows, DOSBox & iOS/iDroid) sowie vollständiger USB 3.x (xHCI/UAS), Thunderbolt 3/4 & USB4 Support (bolt/boltd, udev-Regeln, Initramfs-Boot & kosmio-usb-tb)

## 2026.14.6 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- Profi-Font-Sammlung (14 offizielle Arch-[extra]-Font-Pakete) ins ISO aufgenommen: Carlito/Caladea/Croscore (MS-Office-Kompatibilität), JetBrains/Fira/Cascadia Nerd Fonts, Font Awesome, Inter, Ubuntu, Roboto, Open Sans, IBM Plex, Noto Extra & Terminus

## 2026.14.5 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- VMware/VM Black-Screen-Fix für COSMIC Wayland: cosmic-greeter Drop-In (plymouth quit + Conflicts=getty@tty1), automatische VM-Grafik-Umgebung (/run/kosmio-vm-cosmic.env mit tiny-skia/gl/llvmpipe via kosmio-virt), cosmic-icon-theme ergänzt und moderne archiso bootmodes (bios.syslinux + uefi.systemd-boot)

## 2026.14.4 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- Live-Boot FixShipping: systemd-firstboot.service maskiert + /etc/localtime (Europe/Berlin) vorbesetzt, kosmio-live-setup.service wartet auf systemd-sysusers.service, fehlertolerante Gruppen-Zuweisung (getent group) in customize_airootfs.sh sowie cosmic-greeter-daemon.service & graphical.target aktiviert

## 2026.14.3 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- Adaptives mksquashfs-RAM-Limit aus /proc/meminfo (50% RAM, 256M..1024M) mit -b 512K -processors 4 -small-readers 1 -block-readers 1 — verhindert sowohl 'Insufficient memory' als auch 'Requested memory size too large' auf jeder Docker-VM

## 2026.14.2 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- mksquashfs Speicherlimit für Multi-Core-CPUs (24+ Threads) in archiso/profiledef.sh behoben: -mem 2G -processors 8 -Xcompression-level 12

## 2026.14.1 — „Orko“ (Orca) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- Docker-ISO-Build FixShipping: Dateikonflikt zwischen docker-desktop und docker-compose/docker-buildx behoben (werden bei gebündeltem docker-desktop automatisch aus packages.x86_64 entfernt) sowie OPTIONS+=(!debug) und -debug-Paketfilter für saubere AUR-Builds (libglibutil/libgbinder/snapd/mailcraft)

## 2026.14.0 — „Orko“ (Orca) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `orko.png` (`#40C4FF` / `#E0F7FA`)

- Dual-Edition ISO-Builder (full & slim ~4 GB), LUKS2-Vollverschlüsselung mit TPM2-Auto-Unlock & Recovery-Key im Guided Installer, Btrfs-Zeitreise (kosmio-timemachine), Privacy-/Firewall-Center (kosmio-privacy), Kosmio Welcome Assistent (First-Launch & Startmenü neben KCC) sowie Waydroid-Downloader mit curl-Fortschritt, Stall-Erkennung & persistentem Cache

## 2026.13.0 — „Jaguaro“ (Jaguar) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `jaguaro.png` (`#00E676` / `#FFD600`)

- Classic Mac OS Vollunterstützung (System 7.1–Mac OS 9.2.2): PowerPC Mac99 + OpenBIOS (qemu-system-ppc) & 68k Quadra 800 (qemu-system-m68k), 11. Oberflächen-Theme 'Classic Mac OS 9 (Platinum)' im Light- & Dark-Mode (4K & 21:9) sowie Integration in Kosmio Control Center, About-Dialog & Third-Party Notices

## 2026.12.1 — „Cervo“ (Hirsch) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `cervo.png` (`#64FFDA` / `#EA80FC`)

- Alle verbleibenden Build- und kosmetischen Warnings bereinigt: exakte BlueZ LE-Audio ISO-Socket-UUID, schlankes mkinitcpio MODULES=(btrfs), sbsign PE-Stub-Filter mit sbverify-Prüfung, GPG auto-key-retrieve & sauberer run_makepkg_clean Helper in Docker/build-iso.sh

## 2026.12.0 — „Cervo“ (Hirsch) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `cervo.png` (`#64FFDA` / `#EA80FC`)

- Kosmio Control Center (kosmio-control): Moderne GTK4/Libadwaita-Desktop-GUI mit 7 Bereichen, Live-Konsole & HTML-Vorschau für alle Custom-Funktionen sowie Bereinigung aller 4 Build-/Boot-Warning-Quellen (vconsole.conf, pacman.conf, customize_airootfs.sh, kosmio-rustdesk PKGBUILD)

## 2026.11.1 — „Tigro“ (Tiger) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `tigro.png` (`#FF9100` / `#00E5FF`)

- Audit-FixShipping: kosmio-wallpaper Fallback für windows-98/windows-2000 ohne --mode korrigiert, automatischen GTK4 @import in gtk.css ergänzt und Adw.ToolbarView/HeaderBar in kosmio-theme GUI vervollständigt

## 2026.11.0 — „Tigro“ (Tiger) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `tigro.png` (`#FF9100` / `#00E5FF`)

- 10 OS-Oberflächen-Themes (macOS/OS X, Windows 98, 2000, XP, Vista, 7, 8, 10, 11 & Ubuntu) jeweils im Light- & Dark-Mode inkl. 40 4K/21:9-Wallpapers und nativer kosmio-theme GTK4/COSMIC-Switcher-UI

## 2026.10.0 — „Leono“ (Löwe) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Großes GPU-/WLAN-Treiber-Stack-Update) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `leono.png` (`#FFD600` / `#FF6E40`)

- Neues Feature: Erweiterter Bluetooth-Stack (BT 4.x–5.4, LDAC, aptX, LE Audio LC3, OBEX, Blueman, Battery-Reporting & USB-Autosuspend-Fix für Intel/Realtek/Qualcomm/MediaTek/Broadcom)
- Neues Feature: Breiter 4G/LTE- & 5G-WWAN-Modem-Support (ModemManager, libqmi, libmbim, libqrtr-glib, usb_modeswitch, globale APN-Datenbank für Qualcomm Snapdragon X55–X75, Fibocom, Quectel, Sierra Wireless, Foxconn, Intel XMM, MediaTek T700 & USB-Sticks)
- Neues Feature: kosmio-radio CLI (Status, FCC-Unlock für ThinkPad/Latitude/EliteBook & deutsche Carrier-APN-Presets)
- Third-Party Notices, About-Dialog & CHANGELOG.md aktualisiert + neues Bootscreen-Tier: Leono (Löwe)

## 2026.9.0 — „Falko“ (Falke) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues oder grundlegend erweitertes Subsystem (Android/macOS/Windows)) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `falko.png` (`#FF5252` / `#40C4FF`)

- Neues Feature (Experimentell): iOS / iDroid-Subsystem (tiann/iDroid) über qemu-system-aarch64 + edk2-aarch64 (QEMU_EFI.fd) + VirGL 3D/Vulkan
- Neues Feature: kosmio-subsystem ios (status, vm-setup, launch), Libvirt ARM64-XML-Template & idroid-guest-bootstrap.sh
- Third-Party Notices (iDroid & EDK2 AArch64), About-Dialog & CHANGELOG.md aktualisiert + neues Bootscreen-Tier: Falko (Falke)

## 2026.8.0 — „Linko“ (Luchs) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues oder grundlegend erweitertes Subsystem (Android/macOS/Windows)) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `linko.png` (`#69F0AE` / `#00B0FF`)

- Neues Feature: First-Launch-Ready für alle 5 Komponenten — Snap (AppArmor-LSM-Bootparameter + snapd.seeded.service), RustDesk (rustdesk.service ab Boot), Docker Desktop (automatisches First-Login GPG/pass-Setup), Windows-Subsystem (automatischer Lazy-Init beim ersten .exe-Start), Waydroid & Darling (Chaotic-AUR Binärpakete + AUR-Fallback)
- Neues Feature: Waydroid Android x86_64 Offline-Image-Download (LineageOS GAPPS + Mainline Vendor -> /usr/share/waydroid-extra/images/) + kosmio-waydroid-firstboot.service
- Standard-Apps systemweit gesetzt (/etc/xdg/mimeapps.list + First-Login): MailCraft für Mail (mailto/rfc822/ics) & Vivaldi für Browser (http/https/html)
- Third-Party Notices aufgefrischt (inkl. LineageOS/Waydroid-Images, libgbinder & Chaotic-AUR) + neues Bootscreen-Tier: Linko (Luchs)

## 2026.7.3 — „Strigo“ (Eule) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `strigo.png` (`#B388FF` / `#FFD740`)

- Fix packages.x86_64: Nicht mehr im Arch-[multilib] vorhandenes lib32-gst-plugins-base-libs entfernt (64-Bit gst-plugins-* decken WoW64/Wine/Proton ab)

## 2026.7.2 — „Strigo“ (Eule) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `strigo.png` (`#B388FF` / `#FFD740`)

- Fix Arch-Paketnamen in packages.x86_64: cosmic-terminal, cosmic-text-editor, lib32-gst-plugins-base-libs; obsolete bridge-utils & xf86-video-vmware entfernt

## 2026.7.1 — „Strigo“ (Eule) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `strigo.png` (`#B388FF` / `#FFD740`)

- Audit-Fix: Ungültiges Flag 'pacman -Qp --print-format' durch sicheres register_local_pkg() mit 'pacman -Qp | awk' ersetzt
- Audit-Fix: mkarchiso ISO-Repack löscht build._build_iso_image* mit sicherem Backup-Fallback, sodass die signierte ISO garantiert ausgegeben wird
- Audit-Fix: SIGPIPE-Schutz bei find|head, sauberes /kosmio-local-repo-Reset, doppeltes dmidecode entfernt & ASCII-kompatibler iso_publisher

## 2026.7.0 — „Strigo“ (Eule) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `strigo.png` (`#B388FF` / `#FFD740`)

- Neues Feature: Grafische WireGuard VPN Client-Oberfläche (kosmio-wireguard, GTK4/Libadwaita) mit .conf-Import, Ein-Klick-Verbinden, Schlüsselgenerator, Handshake- & Transfer-Anzeige
- Neues Feature: wireguard-tools, systemd-resolvconf & qrencode (QR-Code-Export) direkt integriert
- Neues Bootscreen-Tier: Strigo (Eule) in Lavendel-Violett & Solar-Gold

## 2026.6.1 — „Delfeno“ (Delfin) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `delfeno.png` (`#18FFFF` / `#2979FF`)

- Fix kosmio-pkg: .PKGINFO und Paketdateien werden bei bsdtar ohne führendes './' als echtes Arch-Pacman-Paket gepackt

## 2026.6.0 — „Delfeno“ (Delfin) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `delfeno.png` (`#18FFFF` / `#2979FF`)

- Neues Feature: Developer-Workstation-Profil (Zed, Code - OSS, Neovim, Rust, Python/uv, Node.js/npm/pnpm, Go, GitHub CLI, Lazygit, ripgrep, fd, bat, fzf, jq, tmux, direnv)
- Neues Feature: Kreativ- & Medien-Studio (OBS Studio mit PipeWire/Wayland-Capture, GIMP, Inkscape, Kdenlive, FFmpeg, Audacity, Blender 3D, Krita)
- Neues Feature: kosmio-profiles CLI + Profil-Schalter im grafischen GUI-Installer
- Neues Bootscreen-Tier: Delfeno (Delfin) in Aqua-Cyan & Ozean-Blau

## 2026.5.1 — „Urso“ (Bär) · `FIX SHIPPING` · 2026-12-19

> Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename).

*Bootscreen-Tier:* `urso.png` (`#29B6F6` / `#FFAB40`)

- MailCraft (Open-Source Rust E-Mail-, Kalender- & Kontakte-Client, IMAP/SMTP/JMAP/M365) via AUR mailcraft-bin + GitHub-.deb-Fallback integriert & als Standard-mailto-Client eingerichtet
- Third-Party Notices (MailCraft MIT/Apache-2.0) & CHANGELOG.md automatisch aktualisiert

## 2026.5.0 — „Urso“ (Bär) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Milestone-Kriterien erfüllt (Neues Feature-Paket / Major-Shipping) -> neues Release mit neuem Esperanto-Tiernamen.

*Bootscreen-Tier:* `urso.png` (`#29B6F6` / `#FFAB40`)

- Neues Feature: DOSBox mit optimierter OpenGL/SoundBlaster-16/FluidSynth-MIDI-Konfiguration (dosbox-kosmio.conf)
- Neues Feature: Lutris + 8 mitgelieferte Lutris-YAML-Installationsskripte (Monkey Island, Day of the Tentacle, Sam & Max, Indiana Jones, Full Throttle, The Dig, Grim Fandango, X-Wing/TIE Fighter, Dark Forces/Jedi Knight, DOSBox)
- Neues Feature: ScummVM (SCUMM & GrimE 3D) + FluidR3 SoundFont + kosmio-retro CLI für LucasArts-Klassiker
- Neues Bootscreen-Tier: Urso (Bär) in Gletscher-Cyan & Solar-Amber

## 2026.4.0 — „Pantero“ (Panther) · `NEW FEATURE / MILESTONE` · 2026-12-19

> NewFeature-Release: Universal-App-/Container-Ökosystem (Docker Desktop, Flatpak, Snap, .deb/.rpm), Office & Remote Desktop + integriertes Changelog -> Tierwechsel auf Pantero.

*Bootscreen-Tier:* `pantero.png` (`#D500F9` / `#00E676`)

- Neues Feature: Docker Engine, Compose, Buildx & offizielles Docker Desktop direkt im ISO-Build & Offline-Repo
- Neues Feature: Flatpak + vorkonfiguriertes Flathub + COSMIC Store sowie Snap (snapd + AppArmor + /snap)
- Neues Feature: Nativer Support für Linux-Pakete im .deb- (Debian/Ubuntu) und .rpm-Format (Fedora/openSUSE/RHEL) via kosmio-pkg (Pacman-Konvertierung + Distrobox-Sandbox + COSMIC Doppelklick)
- Neues Feature: LibreOffice Fresh (DE + Hunspell), RustDesk Remote Desktop, Remmina (RDP & VNC), FreeRDP und TigerVNC
- Neues Feature: Vollautomatische Third-Party Notices (Pacman, Flatpak, Snap, Release-Shipping, ISO-Snapshot) & mitgeliefertes CHANGELOG.md im System und About-Dialog
- Neues Bootscreen-Tier: Pantero (Panther) in Ultraviolett-Magenta & Smaragd-Türkis

## 2026.3.0 — „Vulpo“ (Fuchs) · `NEW FEATURE / MILESTONE` · 2026-12-19

> NewFeature-Release: Classic-Worlds-Wallpapers (4K & 21:9) und 5-Hypervisor-Virtualisierungs-Tools -> Tierwechsel auf Vulpo.

*Bootscreen-Tier:* `vulpo.png` (`#FF6D00` / `#F50057`)

- Neues Feature: 8 Classic-Worlds Desktop-Hintergründe (macOS X, Ubuntu, Windows XP, Vista, 7, 8, 10, 11) in 1080p, 4K UHD (3840x2160), 21:9 UWQHD (3440x1440) und 21:9 5K2K (5120x2160)
- Neues Feature: kosmio-wallpaper erkennt Monitor-Auflösung und 21:9-/HiDPI-Seitenverhältnis automatisch
- Neues Feature: Vollständige Gast- & Host-Virtualisierungs-Tools für VMware (open-vm-tools), QEMU/KVM (qemu-guest-agent, spice-vdagent), VirtualBox (virtualbox-guest-utils) und Microsoft Hyper-V (hyperv)
- Neues Feature: Automatische Hypervisor-Erkennung beim Boot (kosmio-virt + systemd-detect-virt)
- Neues Bootscreen-Tier: Vulpo (Fuchs) in Mandarine-Orange & Korallen-Pink

## 2026.2.0 — „Aglo“ (Adler) · `NEW FEATURE / MILESTONE` · 2026-12-19

> NewFeature-Release: Geführter GUI-Installer, Build-Time-Offline-Paket-Snapshot & UEFI Secure Boot -> Tierwechsel auf Aglo.

*Bootscreen-Tier:* `aglo.png` (`#FFB300` / `#FF3D00`)

- Neues Feature: Geführter 8-Schritte-GUI-Installer (GTK4/Libadwaita, openSUSE/Ubuntu-Stil) mit 4 eigenen 16:9-Grafiken & Feature-Slideshow
- Neues Feature: Build-Time-Offline-Paket-Snapshot (/opt/kosmio-offline-repo) lädt aktuelle Paketversionen beim ISO-Build und liefert sie bei der Installation mit aus
- Neues Feature: Durchgängiger UEFI Secure Boot Support für Live-ISO (sbsign/sbverify/MOK/Shim), Installation (sbctl --microsoft), Pacman-Hook & atomare A/B-Upgrades
- Copyright © 2026 Thomas Müller (itm) im About-Dialog, in profiledef.sh und im Notices-Manifest verankert
- Neues Bootscreen-Tier: Aglo (Adler) in Solar-Gold & Feuer-Amber

## 2026.1.1 — „Lupo“ (Wolf) · `FIX SHIPPING` · 2026-12-19

> FixShipping: Korrekturen an Archiso-Profil, Live-Initramfs und Check-Only-Validierung.

*Bootscreen-Tier:* `lupo.png` (`#00E5FF` / `#7C4DFF`)

- Fix: Ungebundene Variable script_path in archiso/profiledef.sh durch BASH_SOURCE[0] ersetzt
- Fix: Assoziative file_permissions-Vordeklaration im Docker --check-only Test ergänzt
- Fix: Archiso-v70+ Live-Initramfs-Hooks (archiso.conf & linux.preset) und systemd-Symlinks korrigiert
- Fix: Entferntes Arch-Paket dhclient sowie potenziellen iptables-nft-Konflikt bereinigt

## 2026.1.0 — „Lupo“ (Wolf) · `NEW FEATURE / MILESTONE` · 2026-12-19

> Initiales Feature-/Milestone-Release von Kosmio OS.

*Bootscreen-Tier:* `lupo.png` (`#00E5FF` / `#7C4DFF`)

- Initiales Release auf Arch Mainline Basis mit COSMIC Desktop Environment (Wayland)
- Vivaldi Browser, Steam & voraktiviertes Valve Proton Experimental
- Multi-GPU-Treiber: NVIDIA (nvdriver/nvidia-open), Intel HD/Arc (Mesa/ANV) und AMD (AMDGPU/RADV)
- WLAN-Treiber & Tuning für 802.11n/ac/ax/be Chipsets von Intel, AMD/MediaTek und Qualcomm
- Dynamischer farbiger Plymouth-Bootscreen mit Esperanto-Tiergrafik (Lupo)
- Automatisierte Third-Party Notices im grafischen GTK4/Libadwaita About-Dialog
- Atomares Btrfs-A/B-In-Place-Upgrade (Snapshots, Auto-Rollback, Paketkonflikt-, Downgrade- & Milestone-Skip-Schutz)
- Integrierte Subsysteme: Android (Waydroid/BinderFS), macOS (Darling + KVM/QEMU-Assistent), Windows (Wine-Staging/DXVK/VKD3D/Proton)
- Turnkey Docker ISO Builder (build-iso.ps1 & build-iso.sh)

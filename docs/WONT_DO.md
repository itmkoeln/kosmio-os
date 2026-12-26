# Kosmio OS — „Machen wir definitiv nicht“-Liste (Out of Scope)

Diese Liste hält explizit fest, welche Features auf Wunsch des Projektleiters (`Thomas Müller (itm)`) **definitiv nicht** in Kosmio OS eingebaut oder künftig erneut vorgeschlagen werden:

1. **NAS-, Homelab- & Cloud-Mount-Center** (kein dediziertes SMB/CIFS-, NFS-, SFTP/SSHFS-, WebDAV- oder Rclone-Automount-Center).
2. **DevOps-, Netzwerk- & Kubernetes-Lab** (kein `kubectl`, `helm`, `k9s`, `opentofu`, `ansible`, `wireshark-qt`, `nmap` Stack im Standard-ISO).
3. **Spurlose Gast-Session** (kein anonymer Gast-Benutzer / temporäre Gast-Login-Session; stattdessen 1-Klick App-Sandboxing & Kiosk-Modus via `kosmio-sandbox`).
4. **Multi-Kernel Support (Linux-LTS / Linux-Zen)** (Kosmio OS bleibt strikt auf einem einzigen Arch-Mainline-Kernel `linux` für maximale Treiber- & Secure-Boot-Konsistenz).
5. **Maker-, CAD- & Elektronik-Suite (FreeCAD & KiCad)** (kein schwerer CAD-/EDA-Stack im Standard-ISO).
6. **Kosmio Web-App-Manager** (kein Wrapper-Generator für separate Vivaldi-Web-Apps; Vivaldi unterstützt native PWAs direkt eingebaut).
7. **Kosmio-Umzugspaket & serverloser P2P-Ordnersync** (kein `kosmio-migrate` und kein `Syncthing` im Standard-ISO).
8. **ShareX-/Greenshot-Werkzeugkasten für Wayland** (kein zusätzlicher Screenshot-Annotations-/Blur-Editor, Schnell-GIF/MP4-Clip-Recorder oder Bildschirm-Farbpipette neben OBS & Screenshot-OCR).
9. **Lokales KI-Diktat & Offline-Transkription** (kein `whisper.cpp` / lokales Speech-to-Text im Standard-ISO).
10. **GPU-Tuning, Lüfterkurven & Live-GPU-Monitor** (kein `LACT` und kein `nvtop` im Standard-ISO).
11. **Monitor-Hardwaresteuerung & 1-Klick-KVM via DDC/CI** (kein `ddcutil` / DDC-CI Monitor-Steuerungsstack im Standard-ISO).
12. **Systemweiter Ad-/Tracker-Blocker & Strikt-VPN-Killswitch** (kein `kosmio-adblock` / `/etc/hosts`-Blocker und kein dedizierter `firewalld`-VPN-Killswitch im Standard-ISO).
13. **Smartcard-, PKCS#11-Signatur- & eID-Center** (kein `opensc`, `pcsc-tools`, eID/AusweisApp oder Browser-/LibreOffice-PKCS#11-Stack im Standard-ISO).
14. **Lokales Wissens- & Dokumenten-Studio + 1-Klick-Dateiverschlüsselung** (kein `obsidian`, `typst`, `pandoc-cli`, `age` oder `seahorse` im Standard-ISO).
15. **Entwickler-Datenbank- & API-Werkstatt** (kein `dbeaver`, `sqlitebrowser` oder `httpie` im Standard-ISO).
16. **Lokaler 2FA-Authenticator & Notfall-Recovery-Tresor** (kein `authenticator` und kein `oath-toolkit` im Standard-ISO).
17. **QR-Code-, Barcode- & SEPA-GiroCode-Studio** (kein `decoder`, kein `zbar` und kein dediziertes QR-/GiroCode-Studio im Standard-ISO).
18. **Echtzeit-Übersetzer & Zwischenablagen-Dolmetscher** (kein `dialect` und kein dedizierter Desktop-Übersetzer im Standard-ISO).
19. **Notensatz-, Stimmgerät- & Rhythmus-Studio** (kein `musescore` und kein `hydrogen` im Standard-ISO).
20. **Projekt-Zeiterfassung & Stundenzettel-Export** (kein `kosmio-timetrack` im Standard-ISO).
21. **3D-Astronomie-Planetarium & Sternenhimmel-Studio** (kein `stellarium` im Standard-ISO).
22. **10-Finger-Schreibtrainer & Tipp-Geschwindigkeit** (kein `klavaro` im Standard-ISO).
23. **System-Pflege & Intelligenter Speicher-Aufräumer** (kein `bleachbit` und kein `kosmio-cleaner` im Standard-ISO).
24. **Kosmio PowerRename / Massen-Umbenennungs- & Regel-Studio** (kein `kosmio-renamer` im Standard-ISO).
25. **Kosmio Hörbuch- & M4B-Kapitel-Werkstatt** (kein `kosmio-audiobook` im Standard-ISO).
26. **Kosmio DIN-5008 Brief- & Kündigungs-Assistent** (kein `kosmio-letters` im Standard-ISO).
27. **Kosmio Textbausteine & Snippet-Palette** (kein `kosmio-snippets` / Text-Expander im Standard-ISO).
28. **Kosmio Standort-Netzwerk- & Proxy-Profile** (kein `kosmio-netprofiles` / System-Proxy- & Captive-Portal-Manager im Standard-ISO).
29. **OEM-Vorinstallation, OOBE & 1-Klick-Werkseinstellungen** (kein `kosmio-oem` und kein `kosmio-factory-reset` im Standard-ISO).
30. **Kosmio Geräte-Editionen (`Couch / HTPC`, `Gaming-Handheld`)** (kein 10-Foot-TV- oder Steam-Deck-/Handheld-Spezial-Build; Kosmio bleibt bei `full` & `slim`).
31. **Deklaratives System-Rezept (`kosmio-blueprint`)** (kein NixOS-artiger TOML-Bauplan-Export/Import im Standard-ISO).
32. **Automatischer QEMU/OVMF Live-Boot- & Screenshot-Test (Runde 4 / `kosmio-ci-qemu`)** (keine automatisierte QEMU-VM-Boot-Pipeline im Audit-Gate).
33. **Kosmio WinBridge — Dual-Boot-Brücke zu Windows (`kosmio-winbridge`)** (kein automatischer Windows-Registry-Bluetooth-Key-Sync oder Dual-Boot-Datenimport).
34. **Kosmio LifeBackup — Lokaler Cloud-Silo-Tresor (`kosmio-lifebackup`)** (kein automatisierter IMAP/CalDAV/CardDAV/Git-Cloud-Spiegel im Standard-ISO).
35. **Kosmio Plug-and-Play Musik- & Amp-Live-Rack (`kosmio-synth-rack`)** (kein dediziertes Gitarren-Amp-/MIDI-Jam-Rack neben Pro-Audio/Ardour/Carla im Standard-ISO).
36. **Kosmio Offline-Wissens-Hub (`kosmio-kiwix`)** (keine Kiwix/ZIM-Offline-Wikipedia-Bibliothek im Standard-ISO).
37. **Kosmio 3D-Drucker- & Slicer-Cockpit (`kosmio-print3d`)** (keine 3D-Drucker-/Klipper-/OctoPrint-/Slicer-Anbindung im Standard-ISO).
38. **Kosmio Dock-Rules — Hardware-Auslöser & Dock-Automatisierung (`kosmio-dockrules`)** (keine `udev`-Hardware-Trigger-Automatisierung neben `kosmio-scenes`/`kosmio-automate` im Standard-ISO).
39. **Kosmio LAN-Party — 1-Klick Hamachi-/Radmin-VPN-Ersatz (`kosmio-lanparty`)** (kein dedizierter IPX-/Spiele-VPN-Raum-Manager im Standard-ISO).
40. **Kosmio ISO-Boot — Live-ISOs direkt von der SSD booten (`kosmio-isoboot`)** (kein Ventoy-artiger interner Loopback-ISO-Bootmanager im Standard-ISO).
41. **Kosmio Health-History — Langzeit-Verschleiß-Tagebuch für SSD & Akku (`kosmio-health-history`)** (kein tägliches SSD-TBW-/Akku-Verlaufs-Tracking im Standard-ISO).
42. **Kosmio Garantie- & Haushalts-Inventar-Tresor (`kosmio-warranty`)** (keine Geräte-/Garantie-/Versicherungs-Inventar-App im Standard-ISO).
43. **Kosmio P2V — Alten physischen PC als VM weiterleben lassen (`kosmio-p2v`)** (kein automatischer Physical-to-Virtual Festplatten-Konverter im Standard-ISO).
44. **Kosmio Neural-Vorlese-Studio (`kosmio-tts` / Piper TTS)** (kein lokales Text-zu-Sprache-Vorlesestudio im Standard-ISO).
45. **Kosmio Heimkino-Disc-Ripper für DVDs & Blu-rays (`kosmio-disc-cinema`)** (kein dedizierter Film-DVD-/Blu-ray-MKV-Ripper neben `kosmio-optical` & `kosmio-disc-archive` im Standard-ISO).
46. **Kosmio QuickDrop — Temporärer LAN-Web-Briefkasten (`kosmio-quickdrop`)** (kein temporärer Browser-Upload-/Download-Server neben LocalSend im Standard-ISO).
47. **Kosmio Btrfs-RAID- & Multi-Disk-Pool-Cockpit (`kosmio-btrfs-raid`)** (kein grafischer Btrfs-RAID-Pool-Verwalter im Standard-ISO).
48. **Kosmio Live-TV, Fritz!Box DVB-C / SAT>IP & Timer-Videorekorder (`kosmio-tv`)** (kein DVB-Tuner-/IPTV-Live-TV- & EPG-Videorekorder im Standard-ISO).
49. **Kosmio DevAI — Lokale KI-Code-Vervollständigung (`kosmio-devai`)** (kein separates lokales IDE-Coding-Autocomplete-Setup neben `kosmio-ai` im Standard-ISO).
50. **Kosmio StandBy — OLED-schonendes Ambient-Schreibtisch-Display (`kosmio-standby`)** (kein separates StandBy-Ambient-Display neben `kosmio-screensaver` & `kosmio-minidisplay` im Standard-ISO).
51. **Kosmio Retro-MIDI-Studio — Roland MT-32, Sound Canvas SC-55 & AWE32 (`kosmio-midi-retro`)** (keine separate MT-32-/SC-55-MIDI-Synthesizer-Bank neben FluidSynth im Standard-ISO).
52. **Kosmio Smart-RAM-Disk & Scratch-Turbolader (`kosmio-ramdisk`)** (kein dedizierter `tmpfs`-RAM-Disk-Manager mit SSD-Shutdown-Sync im Standard-ISO).
53. **Kosmio RenderQ — Zentrale Render- & Transcode-Warteschlange (`kosmio-renderq`)** (keine separate Hintergrund-Batch-Render-Warteschlange für Blender/Kdenlive/FFmpeg im Standard-ISO).
54. **Kosmio LANFarm — Heimnetz-Render- & Kompilier-Brücke (`kosmio-lanfarm`)** (kein verteiltes LAN-Rendering oder distcc/sccache-Offloading im Standard-ISO).
55. **Kosmio Video-Scopes — Live RGB-Parade, Vektorskop & Waveform-HUD (`kosmio-scopes`)** (kein separates Broadcast-Vektorskop-/RGB-Parade-Overlay im Standard-ISO).
56. **Kosmio SceneCut — Automatische Szenen- & Highlight-Marker für Kdenlive (`kosmio-scene-cut`)** (keine automatische FFmpeg-Szenenschnitt-/EDL-Marker-Erkennung im Standard-ISO).
57. **Kosmio COSMIC Panel- & Dock-Layout-Studio (`kosmio-panels`)** (kein separates Panel-/Dock-Geometrie-Umschalt-Tool neben `kosmio-theme` im Standard-ISO).
58. **Kosmio Smart-Awake & Standby-Inhibitor-Wächter (`kosmio-awake`)** (kein bedingter Download-/Render-Standby-Wächter neben dem Präsentationsmodus im Standard-ISO).
59. **Kosmio Download-Quarantäne & Datei-Täuschungs-Wächter (`kosmio-quarantine`)** (kein Gatekeeper-/SmartScreen-artiger Download-Quarantäne-Wächter neben `kosmio-shield` & `kosmio-sandbox` im Standard-ISO).
60. **Kosmio LED-Status — Tastatur-/Maus-RGB als System-Indikator (`kosmio-ledstatus`)** (keine automatische OpenRGB-/DualSense-Status-Signalbeleuchtung im Standard-ISO).
61. **Kosmio Edit-Bridge — DaVinci Resolve & Kdenlive Schnitt-Vorbereiter (`kosmio-edit-bridge`)** (kein separater VFR-zu-CFR-/DNxHR-/ProRes-Proxy-Konverter im Standard-ISO).
62. **Kosmio TB-Link — 10–40 Gbit/s Direkt-Transfer per USB4-/Thunderbolt-Kabel (`kosmio-tb-link`)** (keine P2P-Thunderbolt-Net-Direktbrücke im Standard-ISO).
63. **Kosmio DimFocus — Fokus-Dimmer für inaktive Fenster (`kosmio-dimfocus`)** (kein automatisches Abdunkeln inaktiver Hintergrundfenster im Standard-ISO).
64. **Kosmio JackGuard — Auto-Mute & Medien-Pause beim Kopfhörer-Abziehen (`kosmio-jackguard`)** (kein automatischer Kopfhörer-Abzieh-Stummschalt-Daemon im Standard-ISO).
65. **Kosmio LinkCheck — HDMI 2.1 / DP 1.4 / Chroma 4:4:4 & Kabel-Prüfer (`kosmio-linkcheck`)** (kein dedizierter DRM/EDID-Chroma-Subsampling-/Kabel-Prüfer im Standard-ISO).
66. **Kosmio Desktop-Widgets — Moderne Wayland-Desktop-Kacheln (`kosmio-widgets`)** (keine schwebenden Layer-Shell-Desktop-Widgets im Rainmeter-/macOS-Stil im Standard-ISO).
67. **Kosmio SlowDown — Verlustfreies Tempo-, Tonart- & A-B-Loop-Studio (`kosmio-slowdown`)** (kein Musik-Übungs-/Tempo-Verlangsamungs-Studio im Standard-ISO).
68. **Kosmio MIDI-Control — USB-MIDI-Controller als Desktop-/OBS-/Mixer-Mischpult (`kosmio-midictrl`)** (kein dedizierter MIDI-zu-PipeWire/OBS-Steuerungs-Mapper im Standard-ISO).
69. **ZRAM-Swap (`zram-generator.conf`) & `vm.swappiness=180` Anti-Freeze-Defaults ab Werk** (keine erzwungene ZRAM-/Swappiness-Vorkonfiguration im Standard-ISO).
70. **Automatisierte `nsswitch.conf` `mdns_minimal`- & `avahi-daemon`/`cups.socket`-AirPrint/AirScan-Erzwingung ab Werk** (keine automatische Änderung an `nsswitch.conf` / dauerhaft aktiviertem Avahi/CUPS im Standard-ISO).

*(Stand: Kosmio OS 2026.79.4 — „Erinaco“ • Copyright © 2026 Thomas Müller (itm))*

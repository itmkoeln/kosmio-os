# Kosmio OS — Roadmap & Ideen-Sammlung für größere Builds

*Copyright © 2026 Thomas Müller (itm) • Stand: Kosmio OS 2026.79.0 („Erinaco“)*

Dieses Dokument hält alle großen Architektur-Ideen fest, die bewusst für künftige Major-Milestones eingeplant („Machen wir irgendwann“) oder geparkt („Vielleicht“) wurden. Abgelehnte Themen stehen in [WONT_DO.md](WONT_DO.md).

---

## Bereits umgesetzt aus diesem Backlog

- **2026.45.0 („Zebro“):**
  - ✅ **Kosmio Unified Software-Center (`kosmio-store`)** — Alle 6 Paketwelten (Arch, Flathub, Snap, `.AppImage`, `.deb`, `.rpm`) + Pre-Install Btrfs-Snapshot & 1-Klick-Undo.
  - ✅ **Kosmio Worlds 2.0 (`kosmio-worlds`)** — Gemeinsamer `~/Kosmio-Exchange`, Multi-OS Startmenü-Sync & Live-Ressourcen-/Snapshot-Cockpit über alle 6 Subsysteme.
  - ✅ **Kosmio Rescue-Boot-Modus & Diagnose-Umgebung (`kosmio-rescue-mode`)** — 2. Boot-Eintrag auf ISO & installiertem System (`kosmio.rescue=1`) inkl. grafischem Notfall-Cockpit, `memtest86+`, `memtest86+-efi` & `edk2-shell`.
- **2026.46.0 („Pelikano“):**
  - ✅ **Kosmio Proton-/Wine-Prefix- & Spiele-Mod-Werkstatt (`kosmio-modhub`)** — Grafische Verwaltung von Wine-/Proton-Prefixes (DirectX, VC++, .NET, DLL-Overrides, Spiel-Umgebungsvariablen) + Btrfs-Reflink-Mod-Profile ohne doppelten Speicherverbrauch inkl. 1-Klick-Vanilla-Reset.
  - ✅ **Kosmio Hardware-Quirks & Laptop-Doktor 2.0 (`kosmio-hwdoc`)** — Automatische DMI-/PCI-Erkennung mit reversiblen 1-Klick-Drop-in-Fixes für NVIDIA Wayland Suspend/Resume, S0ix-Standby, WLAN-PowerSave, HDA-Audio-Knacksen & Hersteller-EC-Profile (ThinkPad, Framework, ASUS, Dell).
  - ✅ **Kosmio Fenster-Zonen & Arbeitsflächen-Sitzungen (`kosmio-workspaces`)** — 21:9-/4K-Fenster-Zonen (COSMIC `autotile` + `gaps`) + 1-Klick Projekt-Session-Speicherung & -Wiederherstellung.
  - ✅ **Kosmio Heimkino- & Lokale Mediathek (`kosmio-cinema`)** — 100 % lokale Film-/Serien-Mediathek (`SxxExx`- & Jahres-Erkennung), Weiterschauen-Fortschritt, Hardware-AV1/NVDEC via `mpv` & 1-Klick-MiniDLNA-Freigabe fürs Heimnetz.
- **2026.47.0 („Leopardo“):**
  - ✅ **Kosmio Spaces — Saubere Lebenswelten-Trennung (`kosmio-spaces`)** — Trennt *Privat*, *Homeoffice* & *Livestream* auf demselben Konto mit 1 Klick (Vivaldi-Profil-Starter, DND-Sperre, Zwischenablage-Reset, Audio-/Webcam-Preset).
  - ✅ **Kosmio Studio-Ingest (`kosmio-ingest`)** — SD-/CFexpress-Kamera-Pipeline mit paralleler Doppel-Kopie, 100 %-SHA-256-Verifikation, optionalen Kdenlive-Proxies (VAAPI/NVENC/x264) & sicherem Auswerfen.
  - ✅ **Kosmio Retro-Computer-Museum (`kosmio-museum`)** — Vorkonfigurierte 100-%-BYO-Profile für Amiga 500/1200, C64, Atari ST, MSX2 & Haiku/BeOS-VM inkl. CRT-Shader-Presets, Gamepad-Profilen & Kosmio-Arcade-Sync.
  - ✅ **Kosmio Zeitkapsel — 30-Jahre-Langzeitarchiv (`kosmio-timecapsule`)** — Offene Langzeit-Archive mit `SHA256SUMS.txt`, `CAPSULE_MANIFEST.json`, `LIESMICH_ARCHIV.txt`, PAR2-/Block-Paritätsschutz, M-DISC-/Blu-ray-Split-Planer & jährlichem Bitrot-Prüftimer.
- **2026.48.0 („Alko“):**
  - ✅ **Kosmio Stage (`kosmio-stage`)** — Zwei-Bildschirm-Präsentations- & Vortrags-Regie mit Referenten-Notizen, Countdown, Cues & störungsfreiem Beamer-Schutz.
  - ✅ **Kosmio Instant-Replay (`kosmio-replay`)** — Hardware-beschleunigter Gameplay-Ringpuffer im RAM (NVENC/VAAPI/AV1) & < 10-MB Discord-Clip-Export.
  - ✅ **Kosmio AutoEQ (`kosmio-autoeq`)** — Integrierte Harman-Target AutoEQ-Datenbank für EasyEffects / PipeWire DSP + logarithmischer Lautsprecher-Sweep.
  - ✅ **Kosmio Sidecar (`kosmio-sidecar`)** — iPad, Android-Tablet oder Zweit-Laptop als virtueller Wayland-Zweitmonitor per USB oder 5/6-GHz-WLAN.
- **2026.49.0 („Krokodilo“):**
  - ✅ **Kosmio CamFX (`kosmio-camfx`)** — KI-Webcam-Studio ohne Greenscreen (`/dev/video10`, Echtzeit-Bokeh, virtuelle Hintergründe, Center-Stage & LUTs).
  - ✅ **Kosmio AI-Vision (`kosmio-ai-vision`)** — Lokale 2x/4x KI-Bild-Hochskalierung (Real-ESRGAN) & 1-Klick-Freisteller ohne Cloud.
  - ✅ **Kosmio SimRig (`kosmio-simrig`)** — Lenkrad-, Force-Feedback- & HOTAS-Studio (270–900°, Logitech/Thrustmaster/Fanatec/Moza udev & Profile).
  - ✅ **Kosmio PhoneSync (`kosmio-phonesync`)** — Deduplizierter USB-Foto-Sync inkl. HEIC-Konvertierung & lokales iPhone-/Android-Vollbackup.

- **2026.50.0 („Rinoceronto“):**
  - ✅ **Kosmio ColorCal (Monitor-Kalibrierung) (`kosmio-colorcal`)** — USB-Kolorimeter-Kalibrierung (SpyderX / Calibrite) mit .icc-Profilen & Delta-E-Prüfbericht.
  - ✅ **Kosmio Gamescope-, VRR- & HDR-Konsole (`kosmio-display-gaming`)** — Per-Spiel VRR/FreeSync/G-Sync, FSR/NIS-Upscaling, HDR10-Tonemapping & Maus-Gefangenhaltung.
  - ✅ **Kosmio Retro-Konsolen- & VHS-Studio (`kosmio-capture-pro`)** — VHS-/MiniDV-/Retro-Konsolen-Digitalisierung mit bwdif-Deinterlacing, 4:3-Crop & FFV1-Archiv.
  - ✅ **Kosmio Vinyl- & Kassetten-Restauration (`kosmio-vinyl`)** — 24-Bit/96-kHz FLAC-Aufnahme, Stille-Track-Split, Klick-/Band-Entrauschung & Picard-Tagging.

- **2026.51.0 („Hipopotamo“):**
  - ✅ **Kosmio Dual-Audio (2 Geräte gleichzeitig) (`kosmio-dual-audio`)** — Synchronisierter PipeWire Combine-Sink mit eigener Lautstärke & ms-Latenz-Ausgleich pro Gerät.
  - ✅ **Kosmio Surround-, Bitstream- & HRTF-Center (`kosmio-surround`)** — 5.1/7.1 HDMI-Bitstream (AC3/DTS/TrueHD), virtuelles 7.1-HRTF-Downmixing & Kanal-Testtöne.
  - ✅ **Kosmio Retro-Disc-Archiv & .chd-Werkstatt (`kosmio-disc-archive`)** — 1:1-Images originaler CD-ROM-/DVD-Spiele (.iso, .bin/.cue, .chd) inkl. Redump-SHA-256.
  - ✅ **Kosmio Ambilight (Bildschirm-Lichtsync) (`kosmio-ambilight`)** — Echtzeit-Wayland-ScreenCast-Farbanalyse für WLED-/Hyperion-LEDs & OpenRGB-Geräte.

- **2026.52.0 („Foko“):**
  - ✅ **Kosmio Voice FX (Broadcast-Mikrofon) (`kosmio-voicefx`)** — PipeWire/EasyEffects Stimm-Kette (Gate, Kompressor, De-Esser, Limiter) für Discord & OBS.
  - ✅ **Kosmio Arcade Metadata & ProtonDB-Hub (`kosmio-arcade-sync`)** — Reichert Steam, Lutris, Heroic, DOSBox, RetroArch & Win-Legacy mit Covern & ProtonDB-Badges an.
  - ✅ **Kosmio Retro-CRT- & LCD-Shader-Studio (`kosmio-crt-shaders`)** — Kuratierte Shader (Sony Trinitron, Shadow-Mask, C=1084S, VGA, Game-Boy) für alle Emulatoren.
  - ✅ **Kosmio Stems (KI-Spuren-Trenner) (`kosmio-stems`)** — 100 % lokaler Demucs-Spuren-Trenner: zerlegt Songs in Gesang, Drums, Bass & Instrumente.

- **2026.53.0 („Meduzo“):**
  - ✅ **Kosmio Remote (HDMI-CEC & Gamepad-Maus) (`kosmio-remote`)** — Steuert Medien (mpv/Cinema), Lautstärke & Mauszeiger per TV-Fernbedienung (HDMI-CEC) oder Gamepad.
  - ✅ **Kosmio Visualizer (Audio-Live-Display) (`kosmio-visualizer`)** — Audio-reaktive Desktop-Visualisierungen & MPRIS-Vinyl-Cover mit Auto-Pause bei Gaming/Akku.
  - ✅ **Kosmio Video-KI-Restauration & 60fps-RIFE (`kosmio-video-ai`)** — Lokale Video-KI: VHS/DVD-Upscaling (1080p/4K), Entrauschung & RIFE-60fps-Interpolation.
  - ✅ **Kosmio Controller-Stick-Drift- & Kalibrierungs-Labor (`kosmio-sticklab`)** — Diagnose für Stick-Drift, Zirkularitätsfehler, Polling-Rate (Hz) & Anti-Drift-Deadzone.

- **2026.54.0 („Skorpio“):**
  - ✅ **Kosmio Panorama-Span & OLED-Bildschirmschoner (`kosmio-screensaver`)** — Rahmen-kompensiertes Multi-Monitor-Spanning + OLED-schonende Starfield/Pipes/Tier-Schoner.
  - ✅ **Kosmio Hi-Res Musikbibliotheks- & ReplayGain-Studio (`kosmio-audiolib`)** — Fake-FLAC Spektral-Check, automatischer ReplayGain-Abgleich & 1-Klick-Opus-Mirror fürs Handy.
  - ✅ **Kosmio Retro-Controller-, Lightgun- & Adapter-Hub (`kosmio-retro-io`)** — Plug-and-Play-Regeln & Kalibrierung für Sinden Lightgun, Gun4IR, DB9/SNES/N64-Adapter & Spinner.
  - ✅ **Kosmio Multicam-Regie (OBS & Kdenlive) (`kosmio-multicam`)** — Synchronisiert 2–4 Kameras (Webcam, HDMI-DSLR, Smartphone) inkl. PiP-/Split-Layouts.

- **2026.55.0 („Manto“):**
  - ✅ **Kosmio Heimnetz-Spiele-Cache & Steam-LAN-Turbo (`kosmio-steam-lan`)** — Lokaler Docker-Lancache für 2+ Gaming-PCs / Steam Deck + Steam Local Network Transfer Firewall.
  - ✅ **Kosmio Audio-Matrix (GoXLR / Submix-Konsole) (`kosmio-audio-matrix`)** — Trennt Kopfhörer-Monitor-Mix vom Stream-/Aufnahme-Mix inkl. Loopback & Interface-Reconnect.
  - ✅ **Kosmio Live-Scheduler (sched_ext / scx) (`kosmio-sched`)** — Wechselt im laufenden Betrieb ohne 2. Kernel zwischen scx_lavd, scx_bpfland & Mainline EEVDF.
  - ✅ **Kosmio Bit-Perfect USB-DAC & Hi-Res Center (`kosmio-dac`)** — Dynamic Sample-Rate Switching (44.1–384 kHz) & DSD-over-PCM ohne Resampling in PipeWire.

- **2026.56.0 („Oceloto“):**
  - ✅ **Kosmio NetQoS (Anti-Bufferbloat CAKE) (`kosmio-netqos`)** — Linux-Kernel CAKE / FQ-CoDel Smart Queue Management & Gaming-/Streaming-Priorisierung.
  - ✅ **Kosmio Ultra-Wide-Fixer & Monitor-Split (`kosmio-ultrawide`)** — 21:9/32:9/5K2K Widescreen-Fixes & Virtual-Monitor-Split (Vollbild-Spiel + OBS/Discord).
  - ✅ **Kosmio PhoneCam (4K60 Smartphone-Webcam) (`kosmio-phonecam`)** — Nutzt iPhone/Android per USB oder 5/6-GHz-WLAN (0 Cloud) als 4K-60fps-Webcam (/dev/video11).
  - ✅ **Kosmio KI-Audio-Restauration (Videos & Aufnahmen) (`kosmio-audio-restore`)** — 100 % lokal: De-Reverb, Windgeräusch-, 50-Hz-Brummen- & De-Clip-Entfernung inkl. Remux.

- **2026.57.0 („Kamelo“):**
  - ✅ **Kosmio Shader-Pre-Warming- & Vulkan-Cache-Manager (`kosmio-shaders`)** — Sichert & verwaltet Vulkan/DXVK/Mesa/NVIDIA Shader-Caches gegen Ruckeln nach Treiber-Updates.
  - ✅ **Kosmio Pro-Audio Latenz-, IRQ- & XRUN-Labor (`kosmio-audiolab`)** — Misst Roundtrip-Audio-Latenz (ms), überwacht PipeWire-XRUNs & ermittelt kleinstes knacksfreies Quantum.
  - ✅ **Kosmio Frametime- & Proton-Benchmark-Suite (`kosmio-frametime`)** — Avg FPS, 1%- & 0.1%-Lows + Vorher/Nachher-Vergleich (Proton, scx_lavd, FSR).
  - ✅ **Kosmio LipSync (Audio-Delay-Kalibrator) (`kosmio-lipsync`)** — Millisekunden-genaue Lip-Sync-Korrektur (-300 bis +300 ms) für Bluetooth, HDMI-TV, mpv & OBS.

- **2026.58.0 („Lamo“):**
  - ✅ **Kosmio MultiTrack-Rec (8-Spur-Rekorder) (`kosmio-multitrack-rec`)** — Zeichnet bis zu 8 getrennte PipeWire-Quellen (Mikro, Spiel, Discord, Browser, Musik) als FLAC/WAV auf.
  - ✅ **Kosmio USBLab (Bandbreite & Polling-Inspektor) (`kosmio-usblab`)** — Visualisiert xHCI-Controller, Root-Hub-Bandbreite, 1000–8000-Hz-Maus-Polling & Port-Strom (mA).
  - ✅ **Kosmio HDR-View (10-Bit JXL / AVIF / EXR) (`kosmio-hdr-view`)** — Betrachter für .jxl, .avif, .exr, iPhone Gain-Map-HDR & 10-Bit-Videos inkl. Waveform & Tonemapping.
  - ✅ **Kosmio PiP-Studio (Always-on-Top Mini-Fenster) (`kosmio-pip`)** — Dockt Video, OBS-Vorschau, Chat oder Kamera als rahmenloses PiP-Fenster inkl. Click-Through an.

- **2026.59.0 („Hieno“):**
  - ✅ **Kosmio Audio-Guard (Prioritäten & Pegelschutz) (`kosmio-audio-guard`)** — Deterministische PipeWire-Geräterangfolge (nie wieder falsches Webcam-Mikro) + Ohrenschutz-Deckel.
  - ✅ **Kosmio AudioMeter (Broadcast LUFS & True-Peak) (`kosmio-audiometer`)** — Studio-Messgerät auf PipeWire: True-Peak (dBTP), LUFS (-14/-16), Phasen-Korrelation & RTA.
  - ✅ **Kosmio CamGuard (Kamera-/Mikro-Wächter) (`kosmio-camguard`)** — Live-Zugriffsanzeige für Kamera, Mikro & ScreenCast inkl. globalem Hardware-Kill-Switch & Log.
  - ✅ **Kosmio GameConfig (1-Klick Spiele-INI-Tuner) (`kosmio-gameconfig`)** — Sichere 1-Klick-Schalter (mit Backup) für Intro-Skip, FOV, Motion-Blur aus & Maus-Glättung aus.

- **2026.60.0 („Kormorano“):**
  - ✅ **Kosmio CursorPro (Mauslotse & Tutorial-Pointer) (`kosmio-cursorpro`)** — Maus schütteln zum Vergrößern, Spotlight-Ring, Kanten-Haftung & Klick-Highlight für OBS-Tutorials.
  - ✅ **Kosmio AutoLight (Umgebungslicht & Nachtdimmer) (`kosmio-autolight`)** — IIO-Lichtsensor, Laptop-Backlight & sanfte Tageszeit-/OLED-Nacht-Helligkeitskurve.
  - ✅ **Kosmio Audio-Ducking (Radio-Sprach-Vorrang) (`kosmio-ducking`)** — Senkt Musik, Browser & Spielton in PipeWire automatisch sanft ab (-12 dB), sobald gesprochen wird.
  - ✅ **Kosmio Bluetooth LE Audio (LC3 & Low-Latency) (`kosmio-bt-le`)** — Aktiviert Bluetooth 5.3/5.4 LE Audio (LC3 / PipeWire BAP) für ~35 ms Gaming-Audio & Auracast.

- **2026.61.0 („Iguano“):**
  - ✅ **Kosmio Anti-Cheat- & Proton-Berater (`kosmio-compat-check`)** — Offline-fähiger Check (AreWeAntiCheatYet + ProtonDB) inkl. empfohlener GE-Proton & Launch-Flags.
  - ✅ **Kosmio DualSense Adaptive-Trigger & Haptik (`kosmio-haptics`)** — Adaptive Trigger-Widerstände (Gaspedal, Abzug, Bogen), HD-Haptik & DualSense-Edge-Profile.
  - ✅ **Kosmio FastCap (4K60/10-Bit-Direktrekorder) (`kosmio-fastcap`)** — Ultraleichter Hardware-Rekorder (NVENC/VAAPI/AV1) direkt für Capture-Karten & Clean-HDMI ohne OBS.
  - ✅ **Kosmio Smart-Mirror (21:9 <-> 16:9 Spiegel) (`kosmio-mirror`)** — Verzerrungsfreier Hardware-Spiegel für gemischte Auflösungen, Einzel-Apps & TV/Beamer/Capture.

- **2026.62.0 („Vombato“):**
  - ✅ **Kosmio ColorMatch (Dual-Monitor Weißpunkt) (`kosmio-colormatch`)** — Neutralgrau-/Hautton-Abgleich über Monitorgrenzen mit feinen RGB-Gain- & Gamma-Reglern.
  - ✅ **Kosmio AEC (Echo-Auslöschung für Lautsprecher) (`kosmio-aec`)** — PipeWire natives WebRTC Acoustic Echo Cancellation für echofreie Calls ohne Kopfhörer.
  - ✅ **Kosmio StutterFix (NTSYNC & Mikroruckler) (`kosmio-stutterfix`)** — 1-Klick-Prüfung & Aktivierung von /dev/ntsync, split_lock_mitigate=0 & vm.max_map_count.
  - ✅ **Kosmio OLED Care (Einbrennschutz-Suite) (`kosmio-oled-care`)** — Taskbar-Auto-Hide, Büro-Helligkeits-Deckel, dunkle Fensterrahmen & Panel-Refresh-Erinnerung.

- **2026.63.0 („Kapibaro“):**
  - ✅ **Kosmio Player-Slots (Multi-Spielstände) (`kosmio-playerslots`)** — Platzsparende Btrfs-Reflink-Spielstand-Slots (Spieler A / Spieler B / Mod-Test) für jedes Spiel.
  - ✅ **Kosmio Retro-Turbo (Rapid-Fire & Stick-Swap) (`kosmio-turbo`)** — Konfigurierbares Dauerfeuer (5–25 Hz), Tasten-Halten & 1-Klick D-Pad <-> Analog-Stick-Tausch.
  - ✅ **Kosmio NightMode Audio (Abend-Kino-Modus) (`kosmio-nightmode`)** — Hebt Dialoge (1–4 kHz) glasklar an und bremst Explosions-Spitzen & Tiefbass nachbarschaftsfreundlich.
  - ✅ **Kosmio PadOrder & HidHide (Spieler 1–4) (`kosmio-padorder`)** — Controller per Vibration erkennen, Spieler 1–4 fest zuweisen & Lenkrad/HOTAS für Spiele verstecken.

- **2026.64.0 („Tapiro“):**
  - ✅ **Kosmio Sidetone & Raum-Transparenz (`kosmio-sidetone`)** — 1-Klick PipeWire-Mithörton der eigenen Stimme + Raum-Transparenz für geschlossene Kopfhörer.
  - ✅ **Kosmio WakeCtrl (Standby-Aufwach-Wächter) (`kosmio-wakectrl`)** — Übersetzt /proc/acpi/wakeup in Klartext-Geräte mit persistenten Schaltern (Funkmaus AUS, Tastatur AN).
  - ✅ **Kosmio GameGamma (Vibrance & Black-Equalizer) (`kosmio-gamegamma`)** — Digital Vibrance, Schatten-Aufhellung (Black Equalizer) & Gamma pro Spiel für AMD, Intel & NVIDIA.
  - ✅ **Kosmio LiveWall (Video-Live-Wallpapers) (`kosmio-livewall`)** — Hardware-beschleunigte MP4/WebM/AV1-Loop-Wallpapers mit Auto-Pause bei Gaming & Akkubetrieb.

- **2026.65.0 („Lemuro“):**
  - ✅ **Kosmio PlayStats (Spielzeit-Tagebuch) (`kosmio-playstats`)** — 100 % lokale Statistik über Steam, Lutris, Heroic, DOSBox, RetroArch, Museum & Win-Legacy.
  - ✅ **Kosmio WinThrow (Monitor-Tausch & Fenster-Wurf) (`kosmio-winthrow`)** — Wirft aktive Fenster samt Mauszeiger auf Nachbar-Monitore oder tauscht Monitor A <-> B mit 1 Klick.
  - ✅ **Kosmio MouseLock (Maus-Falle für Strategie & VMs) (`kosmio-mouselock`)** — Hält Mauszeiger per Hotkey im Spielefenster/Monitor gefangen für Edge-Scrolling & Retro-VMs.
  - ✅ **Kosmio GameFreeze (Btrfs-Update-Schutz) (`kosmio-gamefreeze`)** — Friert Spielordner als 0-Byte-Btrfs-Reflink ein & rollt mod-zerstörende Zwangs-Updates in < 2s zurück.

- **2026.66.0 („Surikato“):**
  - ✅ **Kosmio EarGuard (Ohrschutz & Pegel-Ausgleich) (`kosmio-earguard`)** — Harter -3-dBFS-Brickwall-Limiter gegen Jump-Scares/Clips + Voice-Chat-Lautstärken-Ausgleich.
  - ✅ **Kosmio PadWake (Controller-Auto-Sleep) (`kosmio-padwake`)** — Auto-Sleep-Timer (5/10/15 Min.) für Bluetooth-Gamepads, Quick-Disconnect & Akku-Popup.
  - ✅ **Kosmio LockStudio (Sperrbildschirm-Studio) (`kosmio-lockstudio`)** — Eigene Lockscreen-Wallpapers (z. B. Rec.709-Greyscale), Medien-Steuerung, Wetter & Sofort-DPMS.
  - ✅ **Kosmio Soundboard (16-Pad PipeWire) (`kosmio-soundboard`)** — 16 Hotkey-Pads (MP3/WAV/OGG/FLAC) über Virtual Audio Cable in Discord/OBS inkl. Stop-All-Panik.

- **2026.67.0 („Antilopo“):**
  - ✅ **Kosmio Cinema-Curtain (OLED-Kino-Vorhang) (`kosmio-curtain`)** — Hotkey (Super+B) legt tiefschwarzen Vorhang über Neben-Monitore ohne Fenster zu verschieben.
  - ✅ **Kosmio PerGame (Auto-Spielprofil-Wechsler) (`kosmio-pergame`)** — Erkennt laufende Spiele & schaltet scx_lavd, GameGamma, HDR, Haptics & PadOrder automatisch.
  - ✅ **Kosmio Gyro-Aim & DSU-Motion-Server (`kosmio-gyro`)** — Präzises Gyro-Zielen für DualSense/Switch Pro/Steam Controller + DSU-Server für Dolphin/Cemu.
  - ✅ **Kosmio GameGallery (Spiele-Screenshot-Chronik) (`kosmio-gamegallery`)** — Sammelt Screenshots aus Steam, Lutris, Heroic, RetroArch & Win-Legacy inkl. HDR->SDR & < 8-MB Discord.

- **2026.68.0 („Ardeo“):**
  - ✅ **Kosmio Retro-Achievements & Trophäen-Vitrine (`kosmio-cheevos`)** — Verbindet RetroArch, DOSBox, ScummVM & Museum mit Trophäen-Popups & persönlicher Vitrine.
  - ✅ **Kosmio SoundPacks (System-Klangwerkstatt) (`kosmio-soundpacks`)** — Lizenzfreie synthetisierte Start-, Anmelde-, USB- & Hinweis-Klangpakete passend zu den 11 Themes.
  - ✅ **Kosmio Lokaler KI-Assistent (Super+Space) (`kosmio-copilot`)** — 100 % lokaler Ollama-Assistent (0 Cloud): RAG-Dokumentensuche, Aktions-Übersetzer & KI-Log-Doktor.
  - ✅ **Kosmio To-Go (Tragbares LUKS2-USB/NVMe-OS) (`kosmio-togo`)** — Erstellt hardware-agnostisches, LUKS2-verschlüsseltes Kosmio OS (UEFI+BIOS, Btrfs) auf USB/NVMe.

- **2026.69.0 („Reno“):**
  - ✅ **Kosmio Studio-Deck (Digitales StreamDeck) (`kosmio-studio-deck`)** — Lokaler Touch-Webclient im Heimnetz (ohne App) für OBS, VAC, RNNoise, Soundboard & Szenen.
  - ✅ **Kosmio Theme-Baukasten & Design-Studio (`kosmio-theme-studio`)** — Visueller Editor zum Erstellen, Remixen & Exportieren eigener .kosmiotheme-Pakete.
  - ✅ **Kosmio Barrierefreiheit & EasyMode (`kosmio-access`)** — EasyMode (große Kacheln für Einsteiger/Senioren), Farbsehschwäche-Filter, Lupe & Hochkontrast.
  - ✅ **Kosmio Security Center 2.0 (Härtungs-Score) (`kosmio-secscore`)** — 0–100-Punkte-Ampel für Secure Boot, LUKS2/TPM2, firewalld, AppArmor, DoT, USBGuard & SSH.

- **2026.70.0 („Melo“):**
  - ✅ **Kosmio DevBox (Isolierte Projekt-Container) (`kosmio-devbox`)** — 1-Klick Ubuntu LTS, Debian, Fedora & Python/CUDA AI-Boxen via Distrobox/Podman für Zed & VS Code.
  - ✅ **Kosmio EcoPower (Watt- & Smart-Load-Planer) (`kosmio-ecopower`)** — Live-Watt-Verbrauch (Intel RAPL / AMD Energy / USV) & Planer für schwere Renders/Backups.
  - ✅ **Kosmio Smart-Home- & On-Air-Brücke (`kosmio-smarthome`)** — Lokale Steuerung für Home Assistant, Philips Hue & Shelly/Tasmota (0 Cloud) gekoppelt an Szenen.
  - ✅ **Kosmio Smart Album (Lokale Foto-Intelligenz) (`kosmio-smartalbum`)** — 100 % offline: Serienbild-Schärfe-Picker, Fast-Duplikate, GPS-Reise-Gruppen & HTML-Fotobuch.

- **2026.71.0 („Marteso“):**
  - ✅ **Kosmio Podcast- & Hörspiel-Studio (`kosmio-podcast`)** — Mehrspur-Aufnahme (Mikro + Gast über VAC), EBU-R128-Mastering (-16 LUFS) & Kapitelmarken.
  - ✅ **Kosmio WatchParty (LAN/VPN-Kino) (`kosmio-watchparty`)** — Synchrones Play/Pause/Seek über Heimnetz, WireGuard oder Tailscale (0 Cloud) mit mpv.
  - ✅ **Kosmio AirPlay & Multiroom-Audio-Hub (`kosmio-multiroom`)** — PipeWire RAOP/AirPlay-Empfänger & lippensynchrones Multiroom-Streaming im Heimnetz.
  - ✅ **Kosmio PrintPro (Poster, Broschüre & PDF-Schwärzen) (`kosmio-printpro`)** — Poster-Kacheldruck (2×2/3×3 A4), Booklet-Ausschießen, Passfoto-Raster & echtes PDF-Schwärzen.

- **2026.72.0 („Ibekso“):**
  - ✅ **Kosmio PDF-Studio (Unterschrift & Vertrags-Diff) (`kosmio-pdf-studio`)** — Formulare, visuelle Unterschrift/Stempel, Wasserzeichen, < 5-MB Mail-Komprimierung & PDF-Diff.
  - ✅ **Kosmio Mini-Display-Dashboard (3,5"–7") (`kosmio-minidisplay`)** — Skins für USB-/HDMI-Zusatz-Displays oder altes Smartphone (Uhr, Wetter, Cover-Art, Szene).
  - ✅ **Kosmio 3D-Asset-, PBR- & HDRI-Browser (`kosmio-3dview`)** — Lokale Vorschau-Bibliothek für .glb, .gltf, .obj, .fbx, .blend & .hdr/.exr + 1-Klick Blender.
  - ✅ **Kosmio Design-Asset- & LUT-Mediathek (`kosmio-design-assets`)** — Zentrale für Farbpaletten (WCAG-Check), Video-LUTs (.cube), SVG-Icons & Kdenlive/GIMP-Übergabe.

- **2026.73.0 („Belugo“):**
  - ✅ **Kosmio Projekt-Hub & Vorlagen-Studio (`kosmio-project-hub`)** — 1-Klick-Ordnervorlagen (Videoschnitt, Fotoshooting, Code-Repo) & Zstd-Projekt-Archivierung.
  - ✅ **Kosmio eGPU- & Multi-GPU-Hotplug-Studio (`kosmio-egpu`)** — Thunderbolt-3/4/USB4 eGPU-Verwaltung: Per-App-GPU-Zuweisung, sicheres Auswerfen & PCIe-Check.
  - ✅ **Kosmio HDR-Tonemapping & Lossless-Cut (`kosmio-hdr-studio`)** — 10-Bit HDR/HLG -> sauberes SDR-Tonemapping, verlustfreies Schneiden ohne Re-Encode & Stabilisierung.
  - ✅ **Kosmio Dia-, Negativ- & Fotoalbum-Studio (`kosmio-filmscan`)** — Farbnegativ-Invertierung (Orange-Maske), Staub-Retusche & Multi-Foto-Auto-Split vom Scannerglas.

- **2026.74.0 („Kivio“):**
  - ✅ **Kosmio QMK-/VIA-/VIAL-Tastatur-Studio (`kosmio-keyboards`)** — udev-Regeln & Konfigurator für mechanische QMK/VIA/VIAL-Keyboards, Makro-Pads & Drehregler.
  - ✅ **Kosmio QuickLook (Leertasten-Vorschau) (`kosmio-quicklook`)** — Blitzschnelle Leertasten-Vorschau im Dateimanager für Bilder, RAWs, Videos, PDFs, Archive & Code.
  - ✅ **Kosmio Spiel-Handbücher & Big-Box-Begleiter (`kosmio-manuals`)** — Ordnet Retro- & PC-Spielen PDF-Handbücher, Weltkarten & Code-Wheels für den Zweitmonitor zu.
  - ✅ **Kosmio Monitor- & TV-Test-Labor (`kosmio-monitortest`)** — Offline-Testsuite für Pixelfehler, Backlight-Bleed, 10-Bit-Verläufe, Ghosting (240 Hz) & VRR.

- **2026.75.0 („Marmoto“):**
  - ✅ **Kosmio OBS-Overlay- & Bauchbinden-Studio (`kosmio-obs-overlays`)** — 100 % lokaler HTML5-Overlay-Baukasten für OBS: Bauchbinden, Countdowns, Musik-Ticker & Spiel-Banner.
  - ✅ **Kosmio Input-Overlay (Gamepad/Lenkrad/Tastatur) (`kosmio-input-overlay`)** — Transparentes Live-Overlay (Desktop & OBS Browser-Source) für Tasten, Sticks, Lenkrad & Pedale.
  - ✅ **Kosmio Zeitraffer-, Stop-Motion- & Fokus-Studio (`kosmio-timelapse`)** — 4K/8K-Zeitraffer mit Deflicker, Stop-Motion (Zwiebelschicht) & Makro-Fokus-Stacking via gphoto2.
  - ✅ **Kosmio Retro-Savegame- & Memory-Card-Manager (`kosmio-saveconv`)** — Konvertiert Retro-Spielstände (.srm <-> .sav, PS1 .mcr/.mcd, PS2 .ps2) inkl. Auto-Backup.

- **2026.76.0 („Pufino“):**
  - ✅ **Kosmio In-Game-Notes (Notizen- & Karten-HUD) (`kosmio-gamepad-notes`)** — Leichtes Overlay per Hotkey über Vollbild-Spielen (ohne Alt+Tab) für Codes, Rezepte & Karten.
  - ✅ **Kosmio PCIe-, ReBAR- & RAM-XMP/EXPO-Inspektor (`kosmio-pcielab`)** — Prüft GPU-PCIe-Lanes (x16 Gen4/5), Resizable BAR, NVMe-Link-Speed & echten RAM-Takt + BIOS-Tipps.
  - ✅ **Kosmio Kopfhörer-Studio-Crossfeed (`kosmio-crossfeed`)** — Natürliches Bauer-/Meier-Studio-Crossfeed in PipeWire für ermüdungsfreies Hören wie über Monitore.
  - ✅ **Kosmio ToneGen (Akustik- & Raummoden-Labor) (`kosmio-tonegen`)** — Sinus-Sweeps (20 Hz–20 kHz), Rosa Rauschen, Polaritäts-/Phasen-Check & Subwoofer-Übergangstest.

- **2026.77.0 („Cikonio“):**
  - ✅ **Kosmio Radial (8-Zonen-Kreismenü) (`kosmio-radial`)** — Frei belegbares 8-Zonen-Kreismenü für Maus & Gamepad (Replay, Mikro stumm, Audio, Szene, OCR).
  - ✅ **Kosmio AppWatch (Freeze- & Wine-Bodyguard) (`kosmio-appwatch`)** — Erkennt RAM-Lecks, hängende Browser-Tabs & eingefrorene Spiele/Wine + 1-Klick wineserver -k.

- **2026.78.0 („Kojoto“):**
  - ✅ **Kosmio GamePatch (`kosmio-gamepatch`)** — Echter nicht-destruktiver IPS-Binär-Patcher (inkl. RLE), CRC32/SHA-256-Verifikation & `flips`/`xdelta3`-Werkstatt.
  - ✅ **Kosmio ComicVault (`kosmio-comicvault`)** — 100 % lokale `.cbz`/`.cbr`/`.cb7`/`.pdf`-Bibliothek mit Seiten-Inspektor, Lesezeichen-Fortschritt & Manga-RTL-Modus.
  - ✅ **Kosmio SplitScreen (`kosmio-splitscreen`)** — Lokaler 2-Spieler Couch-Koop (Nucleus-Co-op-Stil) via Gamescope & getrennten Wine-Prefixes.
  - ✅ **Kosmio FlightDeck (`kosmio-flightdeck`)** — 100 % Offline-METAR-Decoder, Top-of-Descent-/Sinkraten-Rechner & interaktive Cockpit-Checklisten.
  - ✅ **Plattform-Politur & Welle-2-Härtung:** KCC GTK4 Live-Suche/Favoriten/Verlauf, 5 vorkonfigurierte COSMIC Startmenü-App-Ordner & native PipeWire/sysctl/MangoHud/HTML5/WAV-Härtung für 10 Engines.

- **2026.79.0 („Erinaco“):**
  - ✅ **Kosmio Montage (`kosmio-montage`)** — 1-Klick-Highlight-Clip-Composer mit FFmpeg `xfade`-Crossfades, Titelkarten & Musik-Ducking (100 % lokal).
  - ✅ **Kosmio FontPair (`kosmio-fontpair`)** — Typografie- & Variable-Font-Studio mit echtem SFNT/`fvar`-Binär-Inspektor & interaktiver HTML5-Schriftpaarung.
  - ✅ **Plattform-Abschluss:** GTK4 Domain-Aktions-Panel in allen 100 gehärteten Tools, +14 verifizierte Arch-`extra`-Pakete, Wallpaper-Symlink-Deduplizierung & 0-Stub-Audit-Gate.

- **2026.79.4 („Erinaco“ — Installations- & First-Boot-Vereinfachungspaket, 12 Backend-Features):**
  - ✅ **#1 Slim-ISO-Verschlankung & 1-Klick-Merge-Skripte:** +6 optionale Apps in `slim-exclude.txt` (`54` Pakete, 100 % abgedeckt) + automatische `merge-iso.ps1` (Windows) & `merge-iso.sh` (Linux/macOS) inkl. SHA-256-Prüfung im GitHub Release.
  - ✅ **#2 Guided Installer GUI EULA-/Nachlade-Checkboxen:** `bundle_vivaldi`, `bundle_discord`, `bundle_docker_desktop`, `bundle_office_reading` in `InstallConfig` → `kosmio-install.sh` → `/etc/kosmio/first-install-bundles.conf`.
  - ✅ **#3 GirAncora Autostart & Live-Reload:** `/etc/xdg/autostart/girancora.desktop` (zeitversetzt & ohne Live-ISO) + sanfter Auto-Restart bei `kosmio-theme apply`.
  - ✅ **#5 Firefox & LuxoraView Kosmio-Theme- & Wayland-Sync:** `/etc/firefox/policies/policies.json`, `MOZ_ENABLE_WAYLAND=1` + `user.js`/`userChrome.css` & `LuxoraView/kosmio-theme-sync.json` Sync in `kosmio-theme`.
  - ✅ **#6 Sichtbarer First-Install-Fortschritt & Offline-Retry-Queue:** `~/.local/state/kosmio/first-run.log`, HTTPS-Online-Check, `pending-bundles.json` + `kosmio-first-run retry-pending` & Desktop-Benachrichtigungen.
  - ✅ **#7 GitHub Actions Node.js 24 & Docker-Builder-Caching:** `checkout@v5`, `setup-python@v6`, `upload-artifact@v5`, `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24=true` & `docker/build-push-action@v6` GHA-Cache.
  - ✅ **#8 SPDX-2.3-SBOM & Windows/Linux-Verify-Anleitung:** `kosmio-notices --export-spdx` erzeugt `kosmio-os-<ver>-sbom.spdx.json` direkt als Release-Asset.
  - ✅ **#10 Harter Installer-Pre-Flight-Schutz & `--validate-config`:** Live-USB-Stick-Schutz, >= 20-GiB-Prüfung, UEFI-Check & 3 fertige Beispiel-JSONs unter `docs/install-profiles/`.
  - ✅ **#11 VM- & Live-Boot-Blackscreen-Schutz:** Gehärtete DRM-Treiber-Erkennung (`hyperv_drm`, `vboxvideo`, `vmwgfx`, `qxl`, `bochs`, `virtio-pci`) in `kosmio-virt` & `kosmio-vm-graphics.sh`.
  - ✅ **#13 Live-ISO- & First-Login-Autostart-Entzerrung:** Live-ISO zeigt fokussiert den Guided Installer; installiertes System staffelt `firstlogin-init` → `kosmio-welcome` (2 s) → `girancora` (3 s) → `kosmio-updates` (15 s).
  - ✅ **#15 Live-Hardware-Ampel vor Installation:** `kosmio-profiles hw-check --json` (8 echte Hardware-Checks) + direkte Einbettung auf Schritt 1 des Guided Installers.
  - ✅ **#16 Eingebauter Arch-Mirror-Turbolader:** `kosmio-profiles optimize-mirrors` (0 Zusatzpakete, HTTPS-Status-API + TCP-Latenzmessung + Backup) mit automatischem Aufruf vor Slim-Bundle-Downloads.

---

- **2026.80.0 („Sciuro“ / Eichhörnchen — Generation 3 Milestone 1: Installer, Dual-Boot, Sicherheit & Live-Medium):**
  - ✅ **#21 (optional):** Optionaler BitLocker-artiger LUKS2-Notfall-Wiederherstellungsschlüssel (`enable_luks_recovery_key`) + Anzeige & 1-Klick-USB-/Datei-Export (`chmod 600`) auf Schritt 8 des Guided Installers.
  - ✅ **#23:** Direkter WLAN-Verbinden-Dialog (`nmcli` Scan + Passwort-Connect) direkt in der Sidebar des Vollbild-Guided-Installers.
  - ✅ **#29:** Dual-Boot Windows-Uhrzeit-Schutz (`dualboot_local_rtc` → `/etc/adjtime` + `timedatectl set-local-rtc 1`) & Fast-Startup-/NTFS-Prüfung (`hiberfil.sys` im Installer & `kosmio-mounts check-windows-ntfs` + KCC).
  - ✅ **#31:** Ventoy- (`/dev/mapper/ventoy*`) & Live-Medium-Schutz im Installer-Pre-Flight + Live-ISO-Guard in `kosmio-upgrade` & `kosmio-timemachine`.
  - ✅ **#40:** Zielsystem-`/etc/pacman.conf` dauerhaft mit `ParallelDownloads = 8`, `VerbosePkgLists`, `Color` & `[multilib]`.
  - ✅ **#43:** Live-Passwort-Stärke-Indikator (`evaluate_password_strength`) & Bestätigungsfeld im Guided Installer Schritt 5 + praxisnahes `/etc/security/faillock.conf` (`deny = 6, unlock_time = 120`).
  - ✅ **#56:** CMOS-Uhrzeit- & `systemd-timesyncd`-NTP-Schutz in `kosmio-profiles hw-check` (9. Hardware-Ampel-Prüfung) & vor dem ersten Online-Download in `kosmio-firstlogin-init.sh`.

- **2026.81.0 („Fureto“ / Frettchen — Generation 3 Milestone 2: Boot-Sicherheit, Btrfs-Langlebigkeit & Kernel-/System-Schutz):**
  - ✅ **#17:** Bootbare Btrfs-Snapshots direkt im `systemd-boot`-Menü (`95-kosmio-boot-snapshots.hook` + `kosmio-timemachine sync-boot-entries`).
  - ✅ **#18:** Automatische DKMS-Modul-Signierung für UEFI Secure Boot (`/etc/dkms/framework.conf.d/kosmio-sign.conf`, `kosmio-secureboot sign-modules` & `check-mok` im Welcome/KCC).
  - ✅ **#19:** Automatische „Letzter Absturz“-Diagnose beim Login (`kosmio-logs check-last-boot` für Kernel-Panic, GPU-Hang, OOM & I/O-Fehler).
  - ✅ **#22:** Automatischer Arch-`paccache`- & Btrfs-Volllaufschutz (`kosmio-storage-guard.timer`, `kosmio-storage storage-guard --keep 2 --warn-pct 10`).
  - ✅ **#35:** Automatische SSD- & Btrfs-Langlebigkeits-Wartung (`fstrim.timer` + monatlicher `btrfs-scrub@-.timer` mit `ConditionACPower=true` + `kosmio-storage maintenance-status`).
  - ✅ **#39:** SteamOS-/Dev-Kernel-Limits ab Werk (`/etc/sysctl.d/90-kosmio-gaming-vm.conf`: `vm.max_map_count = 2147483642`, `fs.inotify.max_user_watches = 524288`).
  - ✅ **#44 *(Vielleicht)*:** Vorgefertigter „Safe Graphics (`nomodeset`)“-Boot-Eintrag (`/boot/loader/entries/kosmio-safe-graphics.conf`) in `systemd-boot`.
  - ✅ **#47:** USB-Stick-Kopier- & Auswerf-Schutz (`/etc/sysctl.d/90-kosmio-io-responsiveness.conf`: `vm.dirty_background_bytes = 64 MiB`, `vm.dirty_bytes = 256 MiB`).
  - ✅ **#50:** Btrfs `nodatacow` (`chattr +C`) automatisch für VM-Images (`/var/lib/libvirt/images` & `~/.local/share/kosmio/vms`).
  - ✅ **#53:** Journald- (`256 MiB / 30 Tage`) & Coredump-Speicherdeckel (`512 MiB`) ab Werk.

- **2026.82.0 („Mustelo“ / Wiesel — Generation 3 Milestone 3: Hardware, Wayland, Audio, Funk & Treiber-Heiler):**
  - ✅ **#24:** 15-Sekunden-Bestätigungs-Schutz (`kosmio-hidpi apply --confirm` mit automatischem Rollback) & Notfall-Reset (`kosmio-hidpi reset`).
  - ✅ **#26:** 1-Klick-Audio- & Bluetooth-Blechdosen-Heiler (`kosmio-mixer heal`: PipeWire/WirePlumber-Reset, HFP→A2DP, Unmute & Testton + GTK4-Button & KCC).
  - ✅ **#32:** Wayland-ScreenShare- & Portal-Heiler (`kosmio-obs-setup check-portal --fix`: `cosmic-portals.conf`, D-Bus-Env-Sync & Portal/PipeWire-Neustart).
  - ✅ **#33:** NVIDIA-Wayland-Suspend/Resume-Härtung ab Werk (`NVreg_PreserveVideoMemoryAllocations=1`, `NVreg_TemporaryFilePath=/var/tmp`, `modeset=1`, `fbdev=1` & Auto-Enable von `nvidia-suspend/hibernate/resume`).
  - ✅ **#34:** Bluetooth-Gamepad- & Kopfhörer-Turbo ab Werk (`/etc/bluetooth/main.conf` mit `ControllerMode=dual`, `JustWorksRepairing=always`, `UserspaceHID=true`, `ClassicBondedOnly=false` + `kosmio-bluetooth fix-gamepad` mit `disable_ertm=1`).
  - ✅ **#36:** Datenschutz-Netzwerk-Defaults ab Werk (`/etc/NetworkManager/conf.d/30-kosmio-privacy.conf`: `wifi.scan-rand-mac-address=yes`, `ipv6.ip6-privacy=2`, `wifi.cloned-mac-address=stable`).
  - ✅ **#51:** 1-Klick-WLAN- & Bluetooth-Heiler nach Standby (`kosmio-hwdoc reset-wifi-bt`: `rfkill`, `nmcli radio`, Modul-Reload & Dienst-Neustart).
  - ✅ **#55:** Hardware-Video-Beschleunigungs-Check (`kosmio-hwdoc check-vaapi` für Intel/AMD/NVIDIA H.264/HEVC/VP9/AV1).
  - ✅ **#27 *(Vielleicht)*:** Laptop- & Desktop-Schlaf-Schutz in `kosmio-power` (`sleep-guard` mit `suspend-then-hibernate` gegen `s2idle`-Entladung + `/proc/acpi/wakeup` USB-/PCIe-Fehl-Aufwach-Filter + `wakeup-status`).

- **2026.83.0 („Struto“ / Strauß — Generation 3 Milestone 4: Desktop-Politur, Themes, Umsteiger-UX & Profil-Backup):**
  - ✅ **#14:** 1-Tasten-Spickzettel für Windows-/macOS-Umsteiger (`Super + F1`, `kosmio-cheatsheet --gui`, `kosmio-hotkeys` & KCC).
  - ✅ **#25:** 1-Klick Kosmio-Profil-Export & -Import (`kosmio-profile-sync`, `.kosmio-profile.tar.zst` inkl. SHA-256-Manifest & Auto-Backup für GirAncora, Theme, COSMIC, PipeWire, OBS & Bundles).
  - ✅ **#28:** Einheitlicher 1-Wort-Terminal-Router (`/usr/local/bin/kosmio` für alle 253 Tools inkl. Kurz-Aliase `kcc`/`heal`/`wifi`/`portal`/`profile` & Zsh-Completion).
  - ✅ **#41:** Saubere `/etc/skel/.zshrc` ab Werk (Kosmio-Prompt mit `vcs_info` Git-Branch, 20k History, `Strg+R` & Live-`kosmio`-Completion).
  - ✅ **#42:** 1:1 Windows-Office-Layouttreue (`/etc/fonts/conf.d/65-kosmio-ms-metrics.conf`: Calibri→Carlito, Cambria→Caladea, Arial/Times/Courier→Liberation).
  - ✅ **#45:** Konsistente deutsche Standardordner ab erstem Login (`/etc/xdg/user-dirs.conf` + `xdg-user-dirs-update` in `kosmio-firstlogin-init.sh`).
  - ✅ **#46:** Qt5/Qt6 Dark/Light- & Akzent-Sync in `kosmio-theme` (`sync-qt` für `qt5ct`/`qt6ct` & `72-kosmio-qt-theme.conf`).
  - ✅ **#49:** Flatpak-Theme-, Cursor- & Wayland-Sync in `kosmio-theme` (`sync-flatpak` → `overrides/global` & `flatpak override --user`).
  - ✅ **#54:** Laptop-Touchpad-Defaults ab Werk (`/etc/skel/.config/cosmic/com.system76.CosmicComp/v1/input_touchpad`: Tap-to-Click, Clickfinger, Two-Finger Natural Scroll & `disable_while_typing`).

- **2026.84.0 („Kukolo“ / Kuckuck — Generation 3 Milestone 5: Updates, GitHub-Ökosystem, CI & Community-Release):**
  - ✅ **#4:** Automatischer GitHub-Release-Updater für **GirAncora & LuxoraView** (`kosmio-store update-partner-apps`, SHA-256-Prüfung, Theme-Sync & KCC).
  - ✅ **#9:** Kosmio GitHub-Release-Sync im `kosmio-upgrade` (`kosmio-upgrade check-github` gegen `itmkoeln/kosmio-os` inkl. SBOM/SHA-256 & A/B-Upgrade-Empfehlung).
  - ✅ **#12:** Öffentliche GitHub-Repo-Politur (`.github/ISSUE_TEMPLATE/{bug_report,hardware_report,feature_request,config}.yml`, `CONTRIBUTING.md`, `SECURITY.md`).
  - ✅ **#48:** ISO-Größen- & Top-15-Speicherfresser-Tabelle automatisch in `$GITHUB_STEP_SUMMARY` im Mainline-ISO-Workflow.
  - ✅ **#52:** Kompakter „Was ist neu?“-Dialog nach System-Upgrade (`kosmio-about --whats-new --if-upgraded` + KCC & First-Login-Check).
  - ✅ **#30 *(Vielleicht)*:** Arch-News- & `archlinux-keyring`-Schutzbremse vor Updates (`kosmio-upgrade preflight` gegen `archlinux.org/feeds/news/`).
  - ✅ **#20 *(Vielleicht)*:** Interaktive GitHub-Pages-Landingpage (`https://itmkoeln.github.io/kosmio-os/`, `docs/index.html` + `.github/workflows/pages.yml`).

---

## Geplante thematische Milestones (Generation 3 — 100 % abgeschlossen!)

*(Alle 5 Generation-3-Milestones M1–M5 von `2026.80.0` „Sciuro“ bis `2026.84.0` „Kukolo“ inkl. aller 4 „Vielleicht“-Punkte vollständig umgesetzt und mit 0 Stubs auditiert!)*

---

## Machen wir irgendwann (Geplante größere Builds)

*(Generation 1 `#1–#93` sowie Generation 2 `#94–#98` vollständig bis `2026.79.0` „Erinaco“ umgesetzt!)*

---

## Vielleicht (Ideen-Parkplatz)

*(Alle 4 Generation-3-Vielleicht-Punkte `#20, #27, #30, #44` sind thematisch den Milestones `2026.81.0`–`2026.84.0` oben zugeordnet; Generation 1 `V1–V36` & Generation 2 `V1` vollständig umgesetzt!)*


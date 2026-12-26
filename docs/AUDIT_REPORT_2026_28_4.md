# Kosmio OS — 3-Runden Release-, Build- & Regressions-Audit-Bericht (`2026.28.4` „Albatroso“)

**Copyright © 2026 Thomas Müller (itm)**  
**Permanentes Release-Gate:** `tools/kosmio-audit/kosmio_audit.py` (`/usr/local/bin/kosmio-audit`) — automatisch verdrahtet in `kosmio-release ship` (Runde 1–3) sowie im Docker ISO-Builder `docker/build-iso.sh` (Runde 1–2 vor `mkarchiso`).

---

## 1. Übersicht der 3 Audit-Runden (ab sofort für jedes zukünftige Shipment aktiv)

| Runde | Name | Geprüfte Bereiche |
| --- | --- | --- |
| **Runde 1** | **Static, Syntax, Warnings & Line Endings** | Striktes `py_compile` + `warnings=error` für alle 68 Python-Skripte, 100 % LF-Prüfung (0 CRLF) für alle 139+ Linux-Skripte/Configs/Services/Policies/Rules, JSON- & XML-Validierung (Polkit + Libvirt-Templates), Shell-Syntax & `profiledef.sh` assoziatives `file_permissions=()` Array |
| **Runde 2** | **Wiring, Build Integrity, Packages & Assets** | Alle 170 KCC-Aktionen & Subcommands (0 `--help`-Platzhalter), 100 % Parität zwischen `docker/build-iso.sh` (`cp` -> `/usr/local/bin/`), `archiso/profiledef.sh` (`file_permissions`) & allen `.desktop`-`Exec=`-Zielen, `slim-exclude.txt` ↔ `packages.x86_64`, 0 doppelte/entfernte/AUR-Pakete, Custom-`systemd`-Symlinks, Installer-GUI (`InstallConfig`) ↔ `kosmio-install.sh` (29 Felder), alle 44 4K/21:9-Theme-Wallpapers & alle 28 Esperanto-Tiergrafiken |
| **Runde 3** | **Regression Suite, Version Sync & E2E Probes** | Komplette strikte Regressionstest-Suite (`python -W error tests/test_kosmio_suite.py`, 48 Tests), Versions- & Codename-Synchronität über `CHANGELOG.md`, `THIRD_PARTY_NOTICES.md`, `third-party-notices.json` & alle 4 HTML-Vorschauen, byte-genaue SHA256-Parität des Plymouth-Tiers (`animal.png`) sowie isolierte Live-Funktionsproben (Theme, VAC, First-Run, KCC) |

---

## 2. Gefundene & behobene Fehler (vollständige Dokumentation)

| # | Runde / Bereich | Gefundener Fehler / Regression | Ursache | Behobener Stand |
| --- | --- | --- | --- | --- |
| **1** | **Runde 1 / CRLF-Regression** | `archiso/airootfs/etc/pacman.d/kosmio-offline.conf` erhielt nach Windows-Testläufen immer wieder Windows-CRLF (`\r\n`) | `build_offline_repo.py` (`write_offline_pacman_conf`) und `kosmio_bootscreen_sync.py` riefen `write_text(..., encoding="utf-8")` ohne `newline="\n"` auf | `newline="\n"` in `tools/kosmio-pkg-snapshot/build_offline_repo.py` und `bootscreen/kosmio_bootscreen_sync.py` ergänzt; Datei auf reines LF normalisiert (**0 CRLF-Dateien** im Repo) |
| **2** | **Runde 2 / Slim-Edition** | `wine-mono` & `wine-gecko` (~200 MB) blieben in der Slim-Edition enthalten, obwohl `wine-staging` ausgeschlossen war | Nach Aufnahme von `wine-mono`/`wine-gecko` in `packages.x86_64` fehlten beide in `archiso/slim-exclude.txt` | `wine-mono` & `wine-gecko` in `archiso/slim-exclude.txt` ergänzt + automatische `slim-exclude`-Konsistenzprüfung in Runde 2 verankert |
| **3** | **Runde 2 / `sudo -i` & Polkit** | `sudo --preserve-env=... -i` scheitert für normale Arch-`wheel`-User mit `not allowed to preserve the environment`; `pkexec /usr/bin/env` passte nicht auf `org.kosmio.control.policy` | Archs Standard-`/etc/sudoers` nutzt `Defaults env_reset` ohne `SETENV`; Polkit `exec.path` zeigte auf `kosmio-control` statt `kosmio-control-root` | 2-stufiger Self-Exec (`pkexec /usr/local/bin/kosmio-control-root --_exec-sudo-i ...`) + `sudo -i env KEY=VAL ...` (kein `SETENV` nötig) + passendes `exec.path=/usr/local/bin/kosmio-control-root` & VMware-Render-Variablen (`GSK_RENDERER`, `ICED_BACKEND`, `WGPU_BACKEND`) |
| **4** | **Runde 2 / Unverdrahtete KCC-Aktionen** | `.deb / .rpm Hilfe & Infos` rief nur `kosmio-pkg --help` auf; Bottles & Gaming/Share/Sandbox riefen `flatpak install flathub` ohne `remote-add --user` auf; Lutris hatte keinen GUI-Starter | Fehlende GTK4-GUI in `kosmio_pkg.py`, entfernte Offline-Flathub-Init im Installer, fehlende `kosmio-retro --gui` & direkte Lutris-/ScummVM-/RetroArch-Buttons | Echte GTK4 `.deb/.rpm`-GUI (`kosmio-pkg --gui`), GTK4 Retro-/Lutris-Hub (`kosmio-retro --gui`), automatisches `flatpak remote-add --user --if-not-exists flathub` + Direktstart in Heroic/Sunshine/WiVRn/LocalSend/Flatseal/Bottles; **0 `--help`-Platzhalter** |
| **5** | **Runde 2 / KCC Launcher-Engine** | KCC-Konsole scrollte nicht mit, blockierte bei Langläufern/GUIs (`subprocess.run`), startete TUIs (TestDisk/PhotoRec) ohne Terminal und zeigte keine Fehler-Toasts | Kein `scroll_to_mark`, gepuffertes `capture_output=True`, fehlender `cosmic-term --`-Wrapper | Echtzeit-Streaming (`Popen`), Auto-Scroll + Leeren-Button, 3 Ausführungsmodi (`Öffnen` detached ohne SIGPIPE, `Im Terminal starten` via `cosmic-term --`, `Ausführen` Live-Stream) + Root/User-Trennung (`runuser`) |
| **6** | **Runde 2 / COSMIC Theme & Wallpaper** | Windows-XP-Theme/Wallpaper/Taskleiste wurden auf COSMIC nicht übernommen | Ungültiges 3-Feld-Tupel in `CosmicTheme.Dark/v1/accent`, fehlendes `same-on-all=true`/`backgrounds=[]`/`output.*`, fehlendes Panel-Anchor-Layout & falsche `inotify`-Schreibreihenfolge | Echtes COSMIC Builder v1/v2 Schema, Bereinigung kaputter Alt-`v1/accent`-Dateien, `same-on-all=true` + `output.*`, Panel unten für Windows 98–11, streng geordnete Schreibfolge (Werte vor Trigger-Dateien) |
| **7** | **Runde 2 / PipeWire VAC** | Virtual Audio Cable `pactl load-module` scheiterte still an Leerzeichen in `device.description`, fehlendes persistentes `Audio/Source` (Virtual Mic) & Race-Condition auf `<cid>.monitor` | Ungeschützte Leerzeichen in `sink_properties`, nur `support.null-audio-sink` in `60-kosmio-virtual-cables.conf`, 0 ms Pause vor `module-remap-source` | Korrektes `pipewire-pulse`-Quoting, natives `libpipewire-module-loopback` (`Audio/Sink` -> `Audio/Source`), 50-ms-Polling auf `<cid>.monitor`, Live-Mithören (`monitor`), 440-Hz-Test-Ton & Mixer-Button |
| **8** | **Runde 2 / Wine-Mono First-Login Popup** | Interaktives `Wine-Mono-Installation` + `Download failed.` über dem Welcome-Assistenten | Fehlende Offline-Pakete `wine-mono`/`wine-gecko` und fehlendes `WINEDLLOVERRIDES="mscoree,mshtml="` + `WAYLAND_DISPLAY=""` | Offizielle Arch-Pakete `wine-mono` & `wine-gecko` im ISO + stilles `wineboot -u` in `kosmio-firstlogin-init.sh`, `kosmio_first_run.py` & `kosmio_subsystems.py` |
| **9** | **Runde 2 / First-Run Preprovisioning** | Ausgewählte Installer-Profile (Gaming/Lutris/RetroArch, Dev/Zed, Creative/OBS/VAC, Pro-Audio/RNNoise, DOSBox/ScummVM, AI/Ollama, VM-Ordner) wurden beim ersten Login nicht gesammelt vorprovisioniert | `kosmio-firstlogin-init.sh` las `profiles.conf` nicht aus | Neue idempotente Engine `tools/kosmio-containers/kosmio_first_run.py` (`/usr/local/bin/kosmio-first-run`) liest `subsystems.conf` & `profiles.conf`, preprovisioniert alle gewählten Apps und schreibt `~/.config/kosmio/first-run-provision.json` |
| **10** | **Runde 3 / Plymouth-Integrität** | Prüfung des Bootscreen-Emblems im `airootfs` prüfte zuvor nur den Dateinamen im Skript statt der echten Bilddatei | `kosmio_bootscreen_sync.py` kopiert das Tier-Emblem nach `animal.png` | Byte-genaue SHA256-Prüfung zwischen `bootscreen/assets/animals/<KOSMIO_ASSET>` und `archiso/airootfs/.../animal.png` in Runde 3 verankert |

---

## 3. Permanente Integration für alle zukünftigen Shipments

1. **Bei jedem `kosmio-release ship` (`tools/kosmio-release/kosmio_release.py`):**
   - **Pre-Ship Gate:** Führt automatisch `kosmio-audit --passes 1,2 --strict-warnings` aus — bei jedem Fehler oder jeder Warnung wird das Shipping abgebrochen.
   - **Auto-Sync:** Synchronisiert `releases.json`, `current.env`, `CHANGELOG.md`, Plymouth-Bootscreen, Third-Party Notices **und** regeneriert automatisch alle 4 HTML-Vorschauen (`about-preview.html`, `control-center-preview.html`, `welcome-preview.html`, `installer-preview.html`).
   - **Post-Ship Gate:** Führt automatisch alle **3 Runden** (`kosmio-audit --passes 1,2,3 --strict-warnings`) inklusive kompletter Regressionstest-Suite aus und aktualisiert `docs/AUDIT_REPORT.md` sowie `docs/audit-report.json`.
2. **Bei jedem Docker-ISO-Build (`docker/build-iso.sh`):**
   - Führt vor `mkarchiso` automatisch `kosmio-audit --passes 1,2` sowie `bash -n` über alle Shell-Skripte (inkl. `kosmio-control-root`) aus.
3. **Im Kosmio Control Center (KCC):**
   - Direkt unter *Upgrades & Rechtliches* als **„3-Runden Release- & System-Audit“** (`kosmio-audit --passes 1,2`) aufrufbar.

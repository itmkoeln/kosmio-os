#!/usr/bin/env bash
# ==============================================================================
# Kosmio OS First-Login Zero-Friction Initializer
# Läuft einmalig beim ersten Desktop-Login pro Benutzer:
#   1. Setzt verfügbaren Standard-Browser (Vivaldi oder Firefox in Slim), MailCraft & LuxoraView
#   2. Initialisiert einen lokalen GPG/`pass`-Tresor für Docker Desktop
#   3. Aktiviert Docker Desktop User-Service falls installiert
#   4. Führt First-Run Preprovisioning inkl. vorgemerkter Slim-Nachlade-Bundles aus
# ==============================================================================
set -euo pipefail

STAMP="${HOME}/.config/kosmio/.firstlogin-done"
if [[ -f "${STAMP}" ]]; then
    exit 0
fi
mkdir -p "${HOME}/.config/kosmio"

# 0. Konsistente deutsche XDG-Standardordner (Dokumente, Downloads, Bilder, Musik, Videos) sofort anlegen
if command -v xdg-user-dirs-update >/dev/null 2>&1; then
    LC_ALL="${LANG:-de_DE.UTF-8}" xdg-user-dirs-update --force >/dev/null 2>&1 || xdg-user-dirs-update >/dev/null 2>&1 || true
fi

# 1. Standard-Browser (Vivaldi falls vorhanden, sonst Firefox in Slim), MailCraft & LuxoraView
DEFAULT_BROWSER=""
if [[ -f /usr/share/applications/vivaldi-stable.desktop ]]; then
    DEFAULT_BROWSER="vivaldi-stable.desktop"
elif [[ -f /usr/share/applications/firefox.desktop ]]; then
    DEFAULT_BROWSER="firefox.desktop"
fi
if command -v xdg-settings >/dev/null 2>&1; then
    if [[ -n "${DEFAULT_BROWSER}" ]]; then
        xdg-settings set default-web-browser "${DEFAULT_BROWSER}" || true
    fi
    xdg-settings set default-url-scheme-handler mailto mailcraft.desktop || true
fi
if command -v xdg-mime >/dev/null 2>&1; then
    if [[ -n "${DEFAULT_BROWSER}" ]]; then
        xdg-mime default "${DEFAULT_BROWSER}" text/html application/xhtml+xml x-scheme-handler/http x-scheme-handler/https || true
    fi
    xdg-mime default mailcraft.desktop x-scheme-handler/mailto message/rfc822 text/calendar || true
    if [[ -f /usr/share/applications/io.luxoraview.LuxoraView.desktop ]]; then
        xdg-mime default io.luxoraview.LuxoraView.desktop image/jpeg image/png image/webp image/avif image/heic image/gif image/tiff || true
    fi
fi

# 2. Im Live-ISO-Modus (/run/archiso) keine schweren First-Login-Inits (GPG/Wine/OBS/Downloads) ausführen
if [[ -d /run/archiso ]]; then
    exit 0
fi

# 3. Unbeaufsichtigtes GPG + pass Setup für Docker Desktop (verhindert "pass not initialized")
CURRENT_USER="${USER:-$(id -un)}"
if command -v gpg >/dev/null 2>&1 && command -v pass >/dev/null 2>&1; then
    if [[ ! -d "${HOME}/.password-store" ]]; then
        gpg --batch --passphrase '' --quick-generate-key "Kosmio User (${CURRENT_USER}) <${CURRENT_USER}@kosmio.local>" default default never >/dev/null 2>&1 || true
        KEY_ID="$(gpg --list-secret-keys --with-colons 2>/dev/null | awk -F: '/^fpr:/ {print $10; exit}' || true)"
        if [[ -n "${KEY_ID}" ]]; then
            pass init "${KEY_ID}" >/dev/null 2>&1 || true
        fi
    fi
fi

# 4. Docker Desktop User-Service vorbereiten falls installiert
if [[ -f /usr/lib/systemd/user/docker-desktop.service ]] && command -v systemctl >/dev/null 2>&1; then
    systemctl --user enable docker-desktop.service >/dev/null 2>&1 || true
fi

# 5. CMOS-Uhrzeit- & NTP-Schutz vor dem ersten HTTPS-/Mirror-Download + First-Run Preprovisioning
LOG_DIR="${HOME}/.local/state/kosmio"
mkdir -p "${LOG_DIR}"
CUR_YEAR="$(date -u +%Y 2>/dev/null || echo 2026)"
if [[ "${CUR_YEAR}" -lt 2026 ]] || (command -v timedatectl >/dev/null 2>&1 && [[ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null || echo yes)" != "yes" ]]); then
    echo "[First-Login] Prüfe/Synchronisiere Systemuhr & NTP (Jahr=${CUR_YEAR}) vor Online-Downloads..." >> "${LOG_DIR}/first-run.log"
    if command -v timedatectl >/dev/null 2>&1; then
        timedatectl set-ntp true >> "${LOG_DIR}/first-run.log" 2>&1 || true
    fi
fi
if [[ -x /usr/local/bin/kosmio-first-run ]]; then
    /usr/local/bin/kosmio-first-run run --with-online-flatpaks --with-online-bundles >> "${LOG_DIR}/first-run.log" 2>&1 || true
else
    if [[ -f /etc/kosmio/subsystems.conf ]]; then
        # shellcheck disable=SC1091
        source /etc/kosmio/subsystems.conf
    fi
    if [[ "${ENABLE_WINDOWS:-true}" == "true" ]] && command -v wineboot >/dev/null 2>&1; then
        mkdir -p "${HOME}/.local/share/kosmio/winprefix"
        WINEPREFIX="${HOME}/.local/share/kosmio/winprefix" WINEARCH=win64 WINEDLLOVERRIDES="mscoree,mshtml=" DISPLAY="" WAYLAND_DISPLAY="" wineboot -u >/dev/null 2>&1 || true
    fi
    if [[ -x /usr/local/bin/kosmio-obs-setup ]] && command -v obs >/dev/null 2>&1; then
        /usr/local/bin/kosmio-obs-setup configure-obs --encoder auto >/dev/null 2>&1 || true
    fi
    if [[ -x /usr/local/bin/kosmio-audio-cable ]] && command -v pactl >/dev/null 2>&1; then
        /usr/local/bin/kosmio-audio-cable presets >/dev/null 2>&1 || true
    fi
fi

# 6. Letzter-Absturz-Diagnose & kompakter 'Was ist neu?'-Dialog nach Upgrade
if [[ -x /usr/local/bin/kosmio-logs ]]; then
    /usr/local/bin/kosmio-logs check-last-boot --notify >> "${LOG_DIR}/first-run.log" 2>&1 || true
fi
if [[ -x /usr/local/bin/kosmio-about ]]; then
    /usr/local/bin/kosmio-about --whats-new --if-upgraded >> "${LOG_DIR}/first-run.log" 2>&1 || true
fi

# 7. Flathub User-Repository non-blocking im Hintergrund absichern (für Heroic, Sunshine, LocalSend, Flatseal)
if command -v flatpak >/dev/null 2>&1; then
    (timeout 12 flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo >/dev/null 2>&1 || true) &
fi

touch "${STAMP}"

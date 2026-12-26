#!/usr/bin/env bash
# ==============================================================================
# Kosmio OS First-Login Zero-Friction Initializer
# Läuft einmalig beim ersten Desktop-Login pro Benutzer:
#   1. Setzt Vivaldi als Standard-Browser & MailCraft als Standard-Mail-Client
#   2. Initialisiert einen lokalen GPG/`pass`-Tresor für Docker Desktop
#   3. Aktiviert Docker Desktop User-Service falls installiert
# ==============================================================================
set -euo pipefail

STAMP="${HOME}/.config/kosmio/.firstlogin-done"
if [[ -f "${STAMP}" ]]; then
    exit 0
fi
mkdir -p "${HOME}/.config/kosmio"

# 1. Standard-Browser (Vivaldi) & Standard-Mail-Client (MailCraft)
if command -v xdg-settings >/dev/null 2>&1; then
    xdg-settings set default-web-browser vivaldi-stable.desktop || true
    xdg-settings set default-url-scheme-handler mailto mailcraft.desktop || true
fi
if command -v xdg-mime >/dev/null 2>&1; then
    xdg-mime default vivaldi-stable.desktop text/html application/xhtml+xml x-scheme-handler/http x-scheme-handler/https || true
    xdg-mime default mailcraft.desktop x-scheme-handler/mailto message/rfc822 text/calendar || true
fi

# 2. Im Live-ISO-Modus (/run/archiso) keine schweren First-Login-Inits (GPG/Wine/OBS) während der Installation ausführen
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

# 3. Docker Desktop User-Service vorbereiten falls installiert
if [[ -f /usr/lib/systemd/user/docker-desktop.service ]] && command -v systemctl >/dev/null 2>&1; then
    systemctl --user enable docker-desktop.service >/dev/null 2>&1 || true
fi

# 4. Vollständiges First-Run Preprovisioning aller ausgewählten Apps, Profile & Subsysteme
if [[ -x /usr/local/bin/kosmio-first-run ]]; then
    /usr/local/bin/kosmio-first-run run --with-online-flatpaks >/dev/null 2>&1 || true
else
    if [[ -f /etc/kosmio/subsystems.conf ]]; then
        # shellcheck disable=SC1091
        source /etc/kosmio/subsystems.conf
    fi
    if [[ "${ENABLE_WINDOWS:-true}" == "true" ]] && command -v wineboot >/dev/null 2>&1; then
        mkdir -p "${HOME}/.local/share/kosmio/winprefix"
        # WINEDLLOVERRIDES verhindert interaktive Wine-Mono/Gecko-Download-Popups auf XWayland (Offline-Pakete wine-mono & wine-gecko sind im ISO)
        WINEPREFIX="${HOME}/.local/share/kosmio/winprefix" WINEARCH=win64 WINEDLLOVERRIDES="mscoree,mshtml=" DISPLAY="" WAYLAND_DISPLAY="" wineboot -u >/dev/null 2>&1 || true
    fi
    if [[ -x /usr/local/bin/kosmio-obs-setup ]] && command -v obs >/dev/null 2>&1; then
        /usr/local/bin/kosmio-obs-setup configure-obs --encoder auto >/dev/null 2>&1 || true
    fi
    if [[ -x /usr/local/bin/kosmio-audio-cable ]] && command -v pactl >/dev/null 2>&1; then
        /usr/local/bin/kosmio-audio-cable presets >/dev/null 2>&1 || true
    fi
fi
# 5. Flathub User-Repository non-blocking im Hintergrund absichern (für Heroic, Sunshine, LocalSend, Flatseal)
if command -v flatpak >/dev/null 2>&1; then
    (timeout 12 flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo >/dev/null 2>&1 || true) &
fi

touch "${STAMP}"

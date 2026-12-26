#!/usr/bin/env bash
# ==============================================================================
# Kosmio Control Center — Root-Launcher via `sudo -i` (Wayland- & User-kompatibel)
#
# Startet das Kosmio Control Center (KCC) in einer echten `sudo -i` Root-Shell,
# ohne `SETENV` in /etc/sudoers zu benötigen, und bewahrt dabei Wayland/X11,
# VMware/GPU-Render-Variablen sowie die Identität des Desktop-Benutzers:
#   - Systemaktionen (Firewall, Btrfs, Pacman, PAM, LUKS, USV, Boot-Repair)
#     laufen sofort als Root ohne wiederholte Passwortabfragen.
#   - Desktop-/User-Aktionen (Themes, PipeWire VAC, Lutris, Heroic, Flatpak,
#     OBS, Bitwarden) laufen sauber via `runuser` im echten Benutzerkontext.
# ==============================================================================
set -euo pipefail

KCC_BIN="/usr/local/bin/kosmio-control"
if [[ ! -x "${KCC_BIN}" ]]; then
    KCC_BIN="$(command -v kosmio-control || echo /usr/local/bin/kosmio-control)"
fi

# Interne Stage 2 (direkt über Polkit org.kosmio.control.policy als Root aufgerufen):
if [[ "${1:-}" == "--_exec-sudo-i" ]]; then
    shift
    D_USER="${1:-}"; shift || true
    D_UID="${1:-}"; shift || true
    D_HOME="${1:-}"; shift || true
    D_RUNTIME="${1:-}"; shift || true
    D_WAYLAND="${1:-}"; shift || true
    D_DISPLAY="${1:-}"; shift || true
    D_DBUS="${1:-}"; shift || true
    D_SESS="${1:-wayland}"; shift || true
    D_PULSE="${1:-}"; shift || true
    D_HIDPI="${1:-}"; shift || true
    D_GSK="${1:-}"; shift || true
    D_ICED="${1:-}"; shift || true
    D_WGPU="${1:-}"; shift || true
    D_WLR="${1:-}"; shift || true
    if [[ "${1:-}" == "--" ]]; then
        shift
    fi
    exec sudo -i env \
        KOSMIO_DESKTOP_USER="${D_USER}" \
        KOSMIO_DESKTOP_UID="${D_UID}" \
        KOSMIO_DESKTOP_HOME="${D_HOME}" \
        XDG_RUNTIME_DIR="${D_RUNTIME}" \
        WAYLAND_DISPLAY="${D_WAYLAND}" \
        DISPLAY="${D_DISPLAY}" \
        DBUS_SESSION_BUS_ADDRESS="${D_DBUS}" \
        XDG_SESSION_TYPE="${D_SESS}" \
        PULSE_SERVER="${D_PULSE}" \
        KOSMIO_HIDPI_SCALE="${D_HIDPI}" \
        GSK_RENDERER="${D_GSK}" \
        ICED_BACKEND="${D_ICED}" \
        WGPU_BACKEND="${D_WGPU}" \
        WLR_NO_HARDWARE_CURSORS="${D_WLR}" \
        "${KCC_BIN}" --elevated "$@"
fi

if [[ "$(id -u)" -eq 0 ]]; then
    exec "${KCC_BIN}" --elevated "$@"
fi

ORIG_USER="${USER:-$(id -un)}"
ORIG_UID="$(id -u)"
ORIG_HOME="${HOME:-/home/${ORIG_USER}}"
ORIG_RUNTIME="${XDG_RUNTIME_DIR:-/run/user/${ORIG_UID}}"
ORIG_WAYLAND="${WAYLAND_DISPLAY:-}"
ORIG_DISPLAY="${DISPLAY:-}"
ORIG_DBUS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=${ORIG_RUNTIME}/bus}"
ORIG_SESSION_TYPE="${XDG_SESSION_TYPE:-wayland}"
ORIG_PULSE="${PULSE_SERVER:-}"
ORIG_HIDPI="${KOSMIO_HIDPI_SCALE:-}"
ORIG_GSK="${GSK_RENDERER:-}"
ORIG_ICED="${ICED_BACKEND:-}"
ORIG_WGPU="${WGPU_BACKEND:-}"
ORIG_WLR="${WLR_NO_HARDWARE_CURSORS:-}"

# 1. Wenn `sudo -n -i` bereits autorisiert ist (z. B. Live-ISO oder aktive sudo-Sitzung), direkt starten
if command -v sudo >/dev/null 2>&1 && sudo -n -i true 2>/dev/null; then
    exec sudo -i env \
        KOSMIO_DESKTOP_USER="${ORIG_USER}" \
        KOSMIO_DESKTOP_UID="${ORIG_UID}" \
        KOSMIO_DESKTOP_HOME="${ORIG_HOME}" \
        XDG_RUNTIME_DIR="${ORIG_RUNTIME}" \
        WAYLAND_DISPLAY="${ORIG_WAYLAND}" \
        DISPLAY="${ORIG_DISPLAY}" \
        DBUS_SESSION_BUS_ADDRESS="${ORIG_DBUS}" \
        XDG_SESSION_TYPE="${ORIG_SESSION_TYPE}" \
        PULSE_SERVER="${ORIG_PULSE}" \
        KOSMIO_HIDPI_SCALE="${ORIG_HIDPI}" \
        GSK_RENDERER="${ORIG_GSK}" \
        ICED_BACKEND="${ORIG_ICED}" \
        WGPU_BACKEND="${ORIG_WGPU}" \
        WLR_NO_HARDWARE_CURSORS="${ORIG_WLR}" \
        "${KCC_BIN}" --elevated "$@"
fi

# 2. Grafische Wayland/X11-Sitzung: direkt über unsere Polkit-Policy (allow_gui=true, auth_admin_keep) -> `sudo -i`
SELF_BIN="/usr/local/bin/kosmio-control-root"
if [[ ! -x "${SELF_BIN}" ]]; then
    SELF_BIN="$(readlink -f "$0")"
fi
if [[ -n "${ORIG_WAYLAND}" || -n "${ORIG_DISPLAY}" ]] && command -v pkexec >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1; then
    set +e
    pkexec "${SELF_BIN}" --_exec-sudo-i \
        "${ORIG_USER}" "${ORIG_UID}" "${ORIG_HOME}" "${ORIG_RUNTIME}" \
        "${ORIG_WAYLAND}" "${ORIG_DISPLAY}" "${ORIG_DBUS}" "${ORIG_SESSION_TYPE}" \
        "${ORIG_PULSE}" "${ORIG_HIDPI}" "${ORIG_GSK}" "${ORIG_ICED}" "${ORIG_WGPU}" "${ORIG_WLR}" \
        -- "$@"
    rc=$?
    set -e
    if [[ "${rc}" -eq 0 ]]; then
        exit 0
    fi
    # Falls der Benutzer den Polkit-Dialog abbricht (126/127), sauber im normalen Benutzermodus starten
    exec "${KCC_BIN}" "$@"
fi

# 3. Interaktives Terminal: direkt `sudo -i env ...` (benötigt kein SETENV in /etc/sudoers)
if command -v sudo >/dev/null 2>&1; then
    exec sudo -i env \
        KOSMIO_DESKTOP_USER="${ORIG_USER}" \
        KOSMIO_DESKTOP_UID="${ORIG_UID}" \
        KOSMIO_DESKTOP_HOME="${ORIG_HOME}" \
        XDG_RUNTIME_DIR="${ORIG_RUNTIME}" \
        WAYLAND_DISPLAY="${ORIG_WAYLAND}" \
        DISPLAY="${ORIG_DISPLAY}" \
        DBUS_SESSION_BUS_ADDRESS="${ORIG_DBUS}" \
        XDG_SESSION_TYPE="${ORIG_SESSION_TYPE}" \
        PULSE_SERVER="${ORIG_PULSE}" \
        KOSMIO_HIDPI_SCALE="${ORIG_HIDPI}" \
        GSK_RENDERER="${ORIG_GSK}" \
        ICED_BACKEND="${ORIG_ICED}" \
        WGPU_BACKEND="${ORIG_WGPU}" \
        WLR_NO_HARDWARE_CURSORS="${ORIG_WLR}" \
        "${KCC_BIN}" --elevated "$@"
fi

exec "${KCC_BIN}" "$@"

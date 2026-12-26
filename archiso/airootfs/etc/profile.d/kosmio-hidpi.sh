# shellcheck shell=sh
# Kosmio OS — High-DPI Scaling Umgebungsvariablen (GTK4, Qt6/Qt5, Electron/Chromium)
export QT_ENABLE_HIGHDPI_SCALING=1
export QT_AUTO_SCREEN_SCALE_FACTOR=1
export ELECTRON_OZONE_PLATFORM_HINT=auto

if [ -r /etc/kosmio/hidpi.conf ]; then
    set -a
    # shellcheck disable=SC1091
    . /etc/kosmio/hidpi.conf
    set +a
fi

if [ -r "${HOME}/.config/kosmio/hidpi.conf" ]; then
    set -a
    # shellcheck disable=SC1091
    . "${HOME}/.config/kosmio/hidpi.conf"
    set +a
fi

#!/usr/bin/env bash
# ==============================================================================
# Kosmio OS Docker ISO Build Entrypoint
# Läuft im privilegierten Arch-Linux-Container, bereitet airootfs sauber auf
# (inkl. LF-Normalisierung für Windows-Hosts), lädt die zum Build-Zeitpunkt
# aktuellsten Paketversionen für die Offline-Auslieferung herunter, bindet den
# grafischen Guided Installer, den farbigen Esperanto-Tier-Bootscreen sowie die
# Third-Party Notices ein und kompiliert die bootfähige ISO mit mkarchiso.
# ==============================================================================
set -euo pipefail

WORKSPACE="/workspace"
OUT_DIR="${WORKSPACE}/out"
BUILD_ROOT="/build/staging"
WORK_DIR="/build/work"
CHECK_ONLY=0
WITH_AUR=0
BUNDLE_OFFLINE_REPO=1
BUNDLE_WAYDROID_IMAGES=1
EDITION="full"
BUMP_KIND=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --edition)            EDITION="${2:-full}"; shift 2 ;;
        --edition=*)          EDITION="${1#*=}"; shift ;;
        --check-only)         CHECK_ONLY=1; shift ;;
        --with-aur)           WITH_AUR=1; shift ;;
        --no-offline-repo)    BUNDLE_OFFLINE_REPO=0; shift ;;
        --no-waydroid-images) BUNDLE_WAYDROID_IMAGES=0; shift ;;
        --bump-fix)           BUMP_KIND="fix"; shift ;;
        --bump-feature|--bump-milestone) BUMP_KIND="milestone"; shift ;;
        -h|--help)
            echo "Verwendung: kosmio-docker-build-iso [--edition full|slim] [--check-only] [--with-aur] [--no-offline-repo] [--bump-fix|--bump-feature]"
            echo "  --edition full    : Volle All-in-One ISO inkl. Offline-Repo, Waydroid-Images, Dev/Kreativ/Gaming (Standard)"
            echo "  --edition slim    : Schlanke ~4 GB Edition (Basis + COSMIC + Treiber + KCC + Themes; Profile nachinstallierbar)"
            echo "  --check-only      : Validiert Profil, Releases, Bootscreen, Installer & Tests ohne ISO-Build"
            echo "  --with-aur        : Baut zusätzlich kosmio-waydroid & kosmio-darling in lokales Repo"
            echo "  --no-offline-repo : Überspringt das Einbetten des Offline-Paket-Snapshots (/opt/kosmio-offline-repo)"
            echo "  --bump-fix        : Zählt FixShipping (Jahr.Feature.Fix+1) für diesen Build automatisch hoch"
            echo "  --bump-feature    : Zählt Feature/Milestone (Jahr.Feature+1.0 + neues Esperanto-Tier) hoch"
            exit 0
            ;;
        *)
            echo "[WARNUNG] Unbekannte Option: $1"
            shift
            ;;
    esac
done

export KOSMIO_EDITION="${EDITION}"
if [[ "${EDITION}" == "slim" ]]; then
    BUNDLE_OFFLINE_REPO=0
    BUNDLE_WAYDROID_IMAGES=0
fi

echo "=================================================================="
echo "  Kosmio OS — Docker ISO Builder"
echo "=================================================================="

# 1. Saubere Linux-Staging-Kopie & frisches lokales Repo erstellen (verhindert Windows NTFS / CRLF Probleme)
rm -rf "${BUILD_ROOT}" "${WORK_DIR}" /kosmio-local-repo
mkdir -p "${BUILD_ROOT}" "${WORK_DIR}" "${OUT_DIR}" /kosmio-local-repo
rsync -a --exclude='out' --exclude='.git' "${WORKSPACE}/" "${BUILD_ROOT}/"

register_local_pkg() {
    local pkg_file="$1"
    local fallback_name="$2"
    [[ -f "${pkg_file}" ]] || return 1
    mkdir -p /kosmio-local-repo
    if [[ "${BUNDLE_OFFLINE_REPO}" -eq 1 ]]; then
        mkdir -p "${AIROOTFS}/opt/kosmio-offline-repo"
        cp "${pkg_file}" "${AIROOTFS}/opt/kosmio-offline-repo/"
    fi
    cp "${pkg_file}" /kosmio-local-repo/
    repo-add -q /kosmio-local-repo/kosmio-local.db.tar.gz "/kosmio-local-repo/$(basename "${pkg_file}")"
    sed -i 's/^#\[kosmio-local\]/[kosmio-local]/; s/^#SigLevel = Optional TrustAll/SigLevel = Optional TrustAll/; s|^#Server = file:///kosmio-local-repo|Server = file:///kosmio-local-repo|' \
        "${BUILD_ROOT}/archiso/pacman.conf"
    local pkg_name
    pkg_name="$(pacman -Qp "${pkg_file}" 2>/dev/null | awk '{print $1}' || true)"
    pkg_name="${pkg_name:-${fallback_name}}"
    if ! grep -qx "${pkg_name}" "${BUILD_ROOT}/archiso/packages.x86_64"; then
        echo "${pkg_name}" >> "${BUILD_ROOT}/archiso/packages.x86_64"
    fi
    echo "[OK] Lokales Paket '${pkg_name}' direkt in die ISO-Paketliste eingebunden."
}

# Sauberer makepkg-Helper: nutzt GPG auto-key-retrieve ohne PGP-Skip-Warnung & deaktiviert -debug Split-Pakete
mkdir -p /home/builder/.gnupg
printf 'keyserver hkps://keyserver.ubuntu.com\nkeyserver-options auto-key-retrieve\n' > /home/builder/.gnupg/gpg.conf
printf 'OPTIONS+=(!debug)\n' > /home/builder/.makepkg.conf
chmod 700 /home/builder/.gnupg && chmod 600 /home/builder/.gnupg/gpg.conf
chown -R builder:builder /home/builder/.gnupg /home/builder/.makepkg.conf 2>/dev/null || true

run_makepkg_clean() {
    local build_dir="$1"
    local flags="${2:--s}"
    su - builder -c "cd '${build_dir}' && makepkg ${flags} --noconfirm" 2>/dev/null \
        || su - builder -c "cd '${build_dir}' && makepkg ${flags} --noconfirm --skippgpcheck" >/dev/null 2>&1
}

# LF-Normalisierung für alle Skripte, Konfigs und PKGBUILDs
find "${BUILD_ROOT}" -type f \( \
    -name "*.sh" -o -name "*.py" -o -name "*.conf" -o -name "*.cfg" \
    -o -name "*.env" -o -name "*.hook" -o -name "*.service" -o -name "*.mount" \
    -o -name "*.desktop" -o -name "*.plymouth" -o -name "*.script" -o -name "*.preset" \
    -o -name "PKGBUILD" -o -name "packages.x86_64" -o -name "bootstrap_packages.x86_64" \
\) -exec sed -i 's/\r$//' {} +

# 2. Optional: Version (Jahr.Feature.Fix) im Staging hochzählen und Release-Metadaten laden
if [[ -n "${BUMP_KIND}" && "${CHECK_ONLY}" -eq 0 ]]; then
    echo "[Step] Zähle Kosmio-Version (${BUMP_KIND}) im Format Jahr.Feature.Fix hoch..."
    python3 "${BUILD_ROOT}/tools/kosmio-release/kosmio_release.py" \
        --repo-root "${BUILD_ROOT}" \
        ship --kind "${BUMP_KIND}" --note "Automatisiertes Docker-ISO-Shipping (${BUMP_KIND})"
fi

# shellcheck disable=SC1091
source "${BUILD_ROOT}/releases/current.env"
echo "[Info] Ziel-Release: ${KOSMIO_NAME} ${KOSMIO_VERSION} — Codename '${KOSMIO_CODENAME}' (${KOSMIO_CODENAME_DE}) • Edition: ${EDITION}"

if [[ "${EDITION}" == "slim" && -f "${BUILD_ROOT}/archiso/slim-exclude.txt" ]]; then
    echo "[Edition] Slim-Modus aktiv (redistribuierbar, ~4 GB): filtere proprietäre EULA- & Schwergewicht-Pakete aus packages.x86_64..."
    grep -vxFf <(grep -vE '^\s*(#|$)' "${BUILD_ROOT}/archiso/slim-exclude.txt") \
        "${BUILD_ROOT}/archiso/packages.x86_64" > "${BUILD_ROOT}/archiso/packages.x86_64.slim"
    mv "${BUILD_ROOT}/archiso/packages.x86_64.slim" "${BUILD_ROOT}/archiso/packages.x86_64"
    # Redistribuierbarer Open-Source-Browser (MPL-2.0) statt Vivaldi in der Slim-ISO
    if ! grep -qx "firefox" "${BUILD_ROOT}/archiso/packages.x86_64"; then
        echo "firefox" >> "${BUILD_ROOT}/archiso/packages.x86_64"
        echo "[Edition] Slim-Modus: 'firefox' (MPL-2.0) als Open-Source-Standardbrowser eingebunden."
    fi
    if [[ -f "${BUILD_ROOT}/archiso/airootfs/etc/xdg/mimeapps.list" ]]; then
        sed -i 's/vivaldi-stable\.desktop/firefox.desktop/g' "${BUILD_ROOT}/archiso/airootfs/etc/xdg/mimeapps.list"
        echo "[Edition] Slim-Modus: mimeapps.list Standardbrowser auf firefox.desktop umgestellt."
    fi
fi

# 3. Kosmio Tools, grafischer Installer, Assets, Units, Desktop-Einträge & PKGBUILDs einbetten
AIROOTFS="${BUILD_ROOT}/archiso/airootfs"
mkdir -p \
    "${AIROOTFS}/usr/local/bin" \
    "${AIROOTFS}/usr/share/kosmio/bootscreen/animals" \
    "${AIROOTFS}/usr/share/kosmio/installer/assets" \
    "${AIROOTFS}/usr/share/kosmio/subsystems" \
    "${AIROOTFS}/usr/share/kosmio/pkgbuilds" \
    "${AIROOTFS}/usr/share/kosmio/lutris-scripts" \
    "${AIROOTFS}/usr/share/kosmio/dosbox" \
    "${AIROOTFS}/usr/share/kosmio/themes" \
    "${AIROOTFS}/usr/share/doc/kosmio" \
    "${AIROOTFS}/usr/share/backgrounds/kosmio" \
    "${AIROOTFS}/usr/share/backgrounds/cosmic" \
    "${AIROOTFS}/usr/share/applications" \
    "${AIROOTFS}/etc/xdg/autostart" \
    "${AIROOTFS}/etc/systemd/system/multi-user.target.wants" \
    "${AIROOTFS}/etc/systemd/system/graphical.target.wants"

cp "${BUILD_ROOT}/tools/kosmio-release/kosmio_release.py"         "${AIROOTFS}/usr/local/bin/kosmio-release"
cp "${BUILD_ROOT}/tools/kosmio-notices/generate_notices.py"       "${AIROOTFS}/usr/local/bin/kosmio-notices"
cp "${BUILD_ROOT}/tools/kosmio-about/kosmio_about.py"             "${AIROOTFS}/usr/local/bin/kosmio-about"
cp "${BUILD_ROOT}/tools/kosmio-upgrade/kosmio_upgrade.py"         "${AIROOTFS}/usr/local/bin/kosmio-upgrade"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio_subsystems.py"   "${AIROOTFS}/usr/local/bin/kosmio-subsystem"
cp "${BUILD_ROOT}/bootscreen/kosmio_bootscreen_sync.py"           "${AIROOTFS}/usr/local/bin/kosmio-bootscreen-sync"
cp "${BUILD_ROOT}/bootscreen/generate_fallback_animal.py"         "${AIROOTFS}/usr/local/bin/generate_fallback_animal.py"
cp "${BUILD_ROOT}/installer/kosmio-install.sh"                    "${AIROOTFS}/usr/local/bin/kosmio-install"
cp "${BUILD_ROOT}/installer/kosmio_installer_gui.py"              "${AIROOTFS}/usr/local/bin/kosmio-installer-gui"
cp "${BUILD_ROOT}/tools/kosmio-secureboot/kosmio_secureboot.py"   "${AIROOTFS}/usr/local/bin/kosmio-secureboot"
cp "${BUILD_ROOT}/tools/kosmio-virt/kosmio_virt.py"               "${AIROOTFS}/usr/local/bin/kosmio-virt"
cp "${BUILD_ROOT}/tools/kosmio-wallpaper/kosmio_wallpaper.py"     "${AIROOTFS}/usr/local/bin/kosmio-wallpaper"
cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio_containers.py"   "${AIROOTFS}/usr/local/bin/kosmio-containers"
cp "${BUILD_ROOT}/tools/kosmio-pkg/kosmio_pkg.py"                 "${AIROOTFS}/usr/local/bin/kosmio-pkg"
cp "${BUILD_ROOT}/tools/kosmio-retro/kosmio_retro.py"             "${AIROOTFS}/usr/local/bin/kosmio-retro"
cp "${BUILD_ROOT}/tools/kosmio-profiles/kosmio_profiles.py"       "${AIROOTFS}/usr/local/bin/kosmio-profiles"
cp "${BUILD_ROOT}/tools/kosmio-wireguard/kosmio_wireguard_gui.py" "${AIROOTFS}/usr/local/bin/kosmio-wireguard"
cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio-firstlogin-init.sh" "${AIROOTFS}/usr/local/bin/kosmio-firstlogin-init"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/download_waydroid_images.py" "${AIROOTFS}/usr/local/bin/kosmio-waydroid-download"
cp "${BUILD_ROOT}/tools/kosmio-radio/kosmio_radio.py"                  "${AIROOTFS}/usr/local/bin/kosmio-radio"
cp "${BUILD_ROOT}/tools/kosmio-theme/kosmio_theme.py"                  "${AIROOTFS}/usr/local/bin/kosmio-theme"
cp "${BUILD_ROOT}/tools/kosmio-theme/themes_catalog.json"              "${AIROOTFS}/usr/share/kosmio/themes/themes_catalog.json"
cp "${BUILD_ROOT}/tools/kosmio-control/kosmio_control.py"              "${AIROOTFS}/usr/local/bin/kosmio-control"
cp "${BUILD_ROOT}/tools/kosmio-timemachine/kosmio_timemachine.py"      "${AIROOTFS}/usr/local/bin/kosmio-timemachine"
cp "${BUILD_ROOT}/tools/kosmio-privacy/kosmio_privacy.py"              "${AIROOTFS}/usr/local/bin/kosmio-privacy"
cp "${BUILD_ROOT}/tools/kosmio-welcome/kosmio_welcome.py"              "${AIROOTFS}/usr/local/bin/kosmio-welcome"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_usb_tb.py"              "${AIROOTFS}/usr/local/bin/kosmio-usb-tb"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_obs_setup.py"              "${AIROOTFS}/usr/local/bin/kosmio-obs-setup"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_audio_cable.py"            "${AIROOTFS}/usr/local/bin/kosmio-audio-cable"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_storage.py"              "${AIROOTFS}/usr/local/bin/kosmio-storage"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_hidpi.py"                "${AIROOTFS}/usr/local/bin/kosmio-hidpi"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_fido2.py"               "${AIROOTFS}/usr/local/bin/kosmio-fido2"
cp "${BUILD_ROOT}/tools/kosmio-backup/kosmio_backup.py"                "${AIROOTFS}/usr/local/bin/kosmio-backup"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_proaudio.py"               "${AIROOTFS}/usr/local/bin/kosmio-proaudio"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gaming.py"                "${AIROOTFS}/usr/local/bin/kosmio-gaming"
cp "${BUILD_ROOT}/tools/kosmio-ai/kosmio_ai.py"                        "${AIROOTFS}/usr/local/bin/kosmio-ai"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_print.py"               "${AIROOTFS}/usr/local/bin/kosmio-print"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_power.py"               "${AIROOTFS}/usr/local/bin/kosmio-power"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_display_pro.py"          "${AIROOTFS}/usr/local/bin/kosmio-display-pro"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_diag.py"                "${AIROOTFS}/usr/local/bin/kosmio-diag"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_meshvpn.py"             "${AIROOTFS}/usr/local/bin/kosmio-meshvpn"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_shield.py"              "${AIROOTFS}/usr/local/bin/kosmio-shield"
cp "${BUILD_ROOT}/tools/kosmio-share/kosmio_share.py"                  "${AIROOTFS}/usr/local/bin/kosmio-share"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_ocr_pdf.py"         "${AIROOTFS}/usr/local/bin/kosmio-ocr-pdf"
cp "${BUILD_ROOT}/tools/kosmio-rescue/kosmio_rescue.py"                "${AIROOTFS}/usr/local/bin/kosmio-rescue"
cp "${BUILD_ROOT}/tools/kosmio-updates/kosmio_updates.py"              "${AIROOTFS}/usr/local/bin/kosmio-updates"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_peripherals.py"         "${AIROOTFS}/usr/local/bin/kosmio-peripherals"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_clipboard.py"       "${AIROOTFS}/usr/local/bin/kosmio-clipboard"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_sandbox.py"             "${AIROOTFS}/usr/local/bin/kosmio-sandbox"
cp "${BUILD_ROOT}/tools/kosmio-memory/kosmio_memory.py"                "${AIROOTFS}/usr/local/bin/kosmio-memory"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_media_pro.py"              "${AIROOTFS}/usr/local/bin/kosmio-media-pro"
cp "${BUILD_ROOT}/tools/kosmio-ergo/kosmio_ergo.py"                    "${AIROOTFS}/usr/local/bin/kosmio-ergo"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_rnnoise.py"                "${AIROOTFS}/usr/local/bin/kosmio-rnnoise"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_hotkeys.py"              "${AIROOTFS}/usr/local/bin/kosmio-hotkeys"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_gamepad_tablet.py"      "${AIROOTFS}/usr/local/bin/kosmio-gamepad-tablet"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_disk_workshop.py"        "${AIROOTFS}/usr/local/bin/kosmio-disk-workshop"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_photo_privacy.py"          "${AIROOTFS}/usr/local/bin/kosmio-photo-privacy"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_biometrics.py"          "${AIROOTFS}/usr/local/bin/kosmio-biometrics"
cp "${BUILD_ROOT}/tools/kosmio-radio/kosmio_hotspot.py"                "${AIROOTFS}/usr/local/bin/kosmio-hotspot"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_camera_pro.py"             "${AIROOTFS}/usr/local/bin/kosmio-camera-pro"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_bench.py"               "${AIROOTFS}/usr/local/bin/kosmio-bench"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_dock_display.py"         "${AIROOTFS}/usr/local/bin/kosmio-dock-display"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_optical.py"                "${AIROOTFS}/usr/local/bin/kosmio-optical"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_dsp.py"                    "${AIROOTFS}/usr/local/bin/kosmio-dsp"
cp "${BUILD_ROOT}/tools/kosmio-share/kosmio_kvm_share.py"              "${AIROOTFS}/usr/local/bin/kosmio-kvm-share"
cp "${BUILD_ROOT}/tools/kosmio-rescue/kosmio_datarecovery.py"          "${AIROOTFS}/usr/local/bin/kosmio-datarecovery"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_ups.py"                 "${AIROOTFS}/usr/local/bin/kosmio-ups"
cp "${BUILD_ROOT}/tools/kosmio-control/kosmio-control-root.sh"         "${AIROOTFS}/usr/local/bin/kosmio-control-root"
cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio_first_run.py"         "${AIROOTFS}/usr/local/bin/kosmio-first-run"
cp "${BUILD_ROOT}/tools/kosmio-audit/kosmio_audit.py"                  "${AIROOTFS}/usr/local/bin/kosmio-audit"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_taskmgr.py"               "${AIROOTFS}/usr/local/bin/kosmio-taskmgr"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_powerfiles.py"      "${AIROOTFS}/usr/local/bin/kosmio-powerfiles"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_music_media.py"            "${AIROOTFS}/usr/local/bin/kosmio-music-media"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_fonts.py"                "${AIROOTFS}/usr/local/bin/kosmio-fonts"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_downloader.py"      "${AIROOTFS}/usr/local/bin/kosmio-downloader"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_meeting.py"                "${AIROOTFS}/usr/local/bin/kosmio-meeting"
cp "${BUILD_ROOT}/tools/kosmio-essentials/kosmio_essentials.py"        "${AIROOTFS}/usr/local/bin/kosmio-essentials"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_paperless.py"       "${AIROOTFS}/usr/local/bin/kosmio-paperless"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gamevault.py"             "${AIROOTFS}/usr/local/bin/kosmio-gamevault"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_feeds.py"                  "${AIROOTFS}/usr/local/bin/kosmio-feeds"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_automate.py"              "${AIROOTFS}/usr/local/bin/kosmio-automate"
cp "${BUILD_ROOT}/tools/kosmio-ergo/kosmio_focus.py"                   "${AIROOTFS}/usr/local/bin/kosmio-focus"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_maps.py"            "${AIROOTFS}/usr/local/bin/kosmio-maps"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_finance.py"         "${AIROOTFS}/usr/local/bin/kosmio-finance"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_weather.py"         "${AIROOTFS}/usr/local/bin/kosmio-weather"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_integrity.py"            "${AIROOTFS}/usr/local/bin/kosmio-integrity"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_photos.py"                 "${AIROOTFS}/usr/local/bin/kosmio-photos"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_subtitles.py"              "${AIROOTFS}/usr/local/bin/kosmio-subtitles"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_bootperf.py"              "${AIROOTFS}/usr/local/bin/kosmio-bootperf"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_recorder.py"               "${AIROOTFS}/usr/local/bin/kosmio-recorder"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_diagrams.py"        "${AIROOTFS}/usr/local/bin/kosmio-diagrams"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_classics.py"              "${AIROOTFS}/usr/local/bin/kosmio-classics"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_hex.py"                  "${AIROOTFS}/usr/local/bin/kosmio-hex"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_drivers.py"             "${AIROOTFS}/usr/local/bin/kosmio-drivers"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_logs.py"                  "${AIROOTFS}/usr/local/bin/kosmio-logs"
cp "${BUILD_ROOT}/tools/kosmio-virt/kosmio_vmlab.py"                   "${AIROOTFS}/usr/local/bin/kosmio-vmlab"
cp "${BUILD_ROOT}/tools/kosmio-virt/kosmio_passthrough.py"             "${AIROOTFS}/usr/local/bin/kosmio-passthrough"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio_winlegacy.py"         "${AIROOTFS}/usr/local/bin/kosmio-winlegacy"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_arcade.py"                "${AIROOTFS}/usr/local/bin/kosmio-arcade"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_dynamic_desktop.py"      "${AIROOTFS}/usr/local/bin/kosmio-dynamic-desktop"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_family.py"              "${AIROOTFS}/usr/local/bin/kosmio-family"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio_lan.py"                  "${AIROOTFS}/usr/local/bin/kosmio-lan"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_board.py"           "${AIROOTFS}/usr/local/bin/kosmio-board"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_notes.py"           "${AIROOTFS}/usr/local/bin/kosmio-notes"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_scenes.py"                "${AIROOTFS}/usr/local/bin/kosmio-scenes"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_snapshots.py"            "${AIROOTFS}/usr/local/bin/kosmio-snapshots"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_battery_hub.py"         "${AIROOTFS}/usr/local/bin/kosmio-battery-hub"
cp "${BUILD_ROOT}/tools/kosmio-boot/kosmio_bootmgr.py"                 "${AIROOTFS}/usr/local/bin/kosmio-bootmgr"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_startup.py"               "${AIROOTFS}/usr/local/bin/kosmio-startup"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_bluetooth.py"           "${AIROOTFS}/usr/local/bin/kosmio-bluetooth"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_mimes.py"                "${AIROOTFS}/usr/local/bin/kosmio-mimes"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_mixer.py"                  "${AIROOTFS}/usr/local/bin/kosmio-mixer"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_users.py"                 "${AIROOTFS}/usr/local/bin/kosmio-users"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_mounts.py"               "${AIROOTFS}/usr/local/bin/kosmio-mounts"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_menuedit.py"             "${AIROOTFS}/usr/local/bin/kosmio-menuedit"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_input.py"               "${AIROOTFS}/usr/local/bin/kosmio-input"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_notify.py"               "${AIROOTFS}/usr/local/bin/kosmio-notify"
cp "${BUILD_ROOT}/tools/kosmio-store/kosmio_store.py"                  "${AIROOTFS}/usr/local/bin/kosmio-store"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio_worlds.py"            "${AIROOTFS}/usr/local/bin/kosmio-worlds"
cp "${BUILD_ROOT}/tools/kosmio-rescue/kosmio_rescue_mode.py"           "${AIROOTFS}/usr/local/bin/kosmio-rescue-mode"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_modhub.py"                "${AIROOTFS}/usr/local/bin/kosmio-modhub"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_hwdoc.py"               "${AIROOTFS}/usr/local/bin/kosmio-hwdoc"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_workspaces.py"           "${AIROOTFS}/usr/local/bin/kosmio-workspaces"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_cinema.py"                 "${AIROOTFS}/usr/local/bin/kosmio-cinema"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_spaces.py"               "${AIROOTFS}/usr/local/bin/kosmio-spaces"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_ingest.py"                 "${AIROOTFS}/usr/local/bin/kosmio-ingest"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_museum.py"                "${AIROOTFS}/usr/local/bin/kosmio-museum"
cp "${BUILD_ROOT}/tools/kosmio-backup/kosmio_timecapsule.py"           "${AIROOTFS}/usr/local/bin/kosmio-timecapsule"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_stage.py"                "${AIROOTFS}/usr/local/bin/kosmio-stage"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_replay.py"                "${AIROOTFS}/usr/local/bin/kosmio-replay"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_autoeq.py"                 "${AIROOTFS}/usr/local/bin/kosmio-autoeq"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_sidecar.py"              "${AIROOTFS}/usr/local/bin/kosmio-sidecar"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_camfx.py"                  "${AIROOTFS}/usr/local/bin/kosmio-camfx"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_ai_vision.py"              "${AIROOTFS}/usr/local/bin/kosmio-ai-vision"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_simrig.py"              "${AIROOTFS}/usr/local/bin/kosmio-simrig"
cp "${BUILD_ROOT}/tools/kosmio-mobile/kosmio_phonesync.py"             "${AIROOTFS}/usr/local/bin/kosmio-phonesync"

cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_colorcal.py"              "${AIROOTFS}/usr/local/bin/kosmio-colorcal"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_display_gaming.py"         "${AIROOTFS}/usr/local/bin/kosmio-display-gaming"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_capture_pro.py"             "${AIROOTFS}/usr/local/bin/kosmio-capture-pro"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_vinyl.py"                   "${AIROOTFS}/usr/local/bin/kosmio-vinyl"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_dual_audio.py"              "${AIROOTFS}/usr/local/bin/kosmio-dual-audio"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_surround.py"                "${AIROOTFS}/usr/local/bin/kosmio-surround"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_disc_archive.py"          "${AIROOTFS}/usr/local/bin/kosmio-disc-archive"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_ambilight.py"             "${AIROOTFS}/usr/local/bin/kosmio-ambilight"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_voicefx.py"                 "${AIROOTFS}/usr/local/bin/kosmio-voicefx"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_arcade_sync.py"            "${AIROOTFS}/usr/local/bin/kosmio-arcade-sync"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_crt_shaders.py"            "${AIROOTFS}/usr/local/bin/kosmio-crt-shaders"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_stems.py"                   "${AIROOTFS}/usr/local/bin/kosmio-stems"

cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_remote.py"               "${AIROOTFS}/usr/local/bin/kosmio-remote"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_visualizer.py"            "${AIROOTFS}/usr/local/bin/kosmio-visualizer"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_video_ai.py"                "${AIROOTFS}/usr/local/bin/kosmio-video-ai"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_sticklab.py"             "${AIROOTFS}/usr/local/bin/kosmio-sticklab"

cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_screensaver.py"           "${AIROOTFS}/usr/local/bin/kosmio-screensaver"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audiolib.py"                "${AIROOTFS}/usr/local/bin/kosmio-audiolib"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_retro_io.py"             "${AIROOTFS}/usr/local/bin/kosmio-retro-io"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_multicam.py"                "${AIROOTFS}/usr/local/bin/kosmio-multicam"

cp "${BUILD_ROOT}/tools/kosmio-network/kosmio_steam_lan.py"             "${AIROOTFS}/usr/local/bin/kosmio-steam-lan"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audio_matrix.py"            "${AIROOTFS}/usr/local/bin/kosmio-audio-matrix"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_sched.py"                  "${AIROOTFS}/usr/local/bin/kosmio-sched"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_dac.py"                     "${AIROOTFS}/usr/local/bin/kosmio-dac"

cp "${BUILD_ROOT}/tools/kosmio-network/kosmio_netqos.py"                "${AIROOTFS}/usr/local/bin/kosmio-netqos"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_ultrawide.py"             "${AIROOTFS}/usr/local/bin/kosmio-ultrawide"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_phonecam.py"                "${AIROOTFS}/usr/local/bin/kosmio-phonecam"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audio_restore.py"           "${AIROOTFS}/usr/local/bin/kosmio-audio-restore"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_shaders.py"                "${AIROOTFS}/usr/local/bin/kosmio-shaders"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audiolab.py"                "${AIROOTFS}/usr/local/bin/kosmio-audiolab"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_frametime.py"              "${AIROOTFS}/usr/local/bin/kosmio-frametime"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_lipsync.py"                 "${AIROOTFS}/usr/local/bin/kosmio-lipsync"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_multitrack_rec.py"          "${AIROOTFS}/usr/local/bin/kosmio-multitrack-rec"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_usblab.py"               "${AIROOTFS}/usr/local/bin/kosmio-usblab"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_hdr_view.py"                "${AIROOTFS}/usr/local/bin/kosmio-hdr-view"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_pip.py"                   "${AIROOTFS}/usr/local/bin/kosmio-pip"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audio_guard.py"             "${AIROOTFS}/usr/local/bin/kosmio-audio-guard"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_audiometer.py"              "${AIROOTFS}/usr/local/bin/kosmio-audiometer"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_camguard.py"             "${AIROOTFS}/usr/local/bin/kosmio-camguard"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gameconfig.py"             "${AIROOTFS}/usr/local/bin/kosmio-gameconfig"

cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_cursorpro.py"             "${AIROOTFS}/usr/local/bin/kosmio-cursorpro"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_autolight.py"             "${AIROOTFS}/usr/local/bin/kosmio-autolight"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_ducking.py"                 "${AIROOTFS}/usr/local/bin/kosmio-ducking"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_bt_le.py"                "${AIROOTFS}/usr/local/bin/kosmio-bt-le"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_compat_check.py"           "${AIROOTFS}/usr/local/bin/kosmio-compat-check"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_haptics.py"              "${AIROOTFS}/usr/local/bin/kosmio-haptics"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_fastcap.py"                 "${AIROOTFS}/usr/local/bin/kosmio-fastcap"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_mirror.py"                "${AIROOTFS}/usr/local/bin/kosmio-mirror"

cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_colormatch.py"            "${AIROOTFS}/usr/local/bin/kosmio-colormatch"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_aec.py"                     "${AIROOTFS}/usr/local/bin/kosmio-aec"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_stutterfix.py"             "${AIROOTFS}/usr/local/bin/kosmio-stutterfix"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_oled_care.py"             "${AIROOTFS}/usr/local/bin/kosmio-oled-care"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_playerslots.py"            "${AIROOTFS}/usr/local/bin/kosmio-playerslots"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_turbo.py"                  "${AIROOTFS}/usr/local/bin/kosmio-turbo"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_nightmode.py"               "${AIROOTFS}/usr/local/bin/kosmio-nightmode"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_padorder.py"             "${AIROOTFS}/usr/local/bin/kosmio-padorder"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_sidetone.py"                "${AIROOTFS}/usr/local/bin/kosmio-sidetone"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_wakectrl.py"             "${AIROOTFS}/usr/local/bin/kosmio-wakectrl"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_gamegamma.py"             "${AIROOTFS}/usr/local/bin/kosmio-gamegamma"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_livewall.py"              "${AIROOTFS}/usr/local/bin/kosmio-livewall"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_playstats.py"              "${AIROOTFS}/usr/local/bin/kosmio-playstats"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_winthrow.py"              "${AIROOTFS}/usr/local/bin/kosmio-winthrow"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_mouselock.py"              "${AIROOTFS}/usr/local/bin/kosmio-mouselock"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gamefreeze.py"             "${AIROOTFS}/usr/local/bin/kosmio-gamefreeze"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_earguard.py"                "${AIROOTFS}/usr/local/bin/kosmio-earguard"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_padwake.py"              "${AIROOTFS}/usr/local/bin/kosmio-padwake"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_lockstudio.py"            "${AIROOTFS}/usr/local/bin/kosmio-lockstudio"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_soundboard.py"              "${AIROOTFS}/usr/local/bin/kosmio-soundboard"

cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_curtain.py"               "${AIROOTFS}/usr/local/bin/kosmio-curtain"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_pergame.py"                "${AIROOTFS}/usr/local/bin/kosmio-pergame"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_gyro.py"                 "${AIROOTFS}/usr/local/bin/kosmio-gyro"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gamegallery.py"            "${AIROOTFS}/usr/local/bin/kosmio-gamegallery"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_cheevos.py"                "${AIROOTFS}/usr/local/bin/kosmio-cheevos"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_soundpacks.py"              "${AIROOTFS}/usr/local/bin/kosmio-soundpacks"
cp "${BUILD_ROOT}/tools/kosmio-ai/kosmio_copilot.py"                    "${AIROOTFS}/usr/local/bin/kosmio-copilot"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio_togo.py"                  "${AIROOTFS}/usr/local/bin/kosmio-togo"

cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_studio_deck.py"             "${AIROOTFS}/usr/local/bin/kosmio-studio-deck"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_theme_studio.py"          "${AIROOTFS}/usr/local/bin/kosmio-theme-studio"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_access.py"                "${AIROOTFS}/usr/local/bin/kosmio-access"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio_secscore.py"             "${AIROOTFS}/usr/local/bin/kosmio-secscore"

cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio_devbox.py"             "${AIROOTFS}/usr/local/bin/kosmio-devbox"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_ecopower.py"             "${AIROOTFS}/usr/local/bin/kosmio-ecopower"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio_smarthome.py"             "${AIROOTFS}/usr/local/bin/kosmio-smarthome"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_smartalbum.py"              "${AIROOTFS}/usr/local/bin/kosmio-smartalbum"

cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_podcast.py"                 "${AIROOTFS}/usr/local/bin/kosmio-podcast"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_watchparty.py"              "${AIROOTFS}/usr/local/bin/kosmio-watchparty"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_multiroom.py"               "${AIROOTFS}/usr/local/bin/kosmio-multiroom"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_printpro.py"         "${AIROOTFS}/usr/local/bin/kosmio-printpro"

cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_pdf_studio.py"       "${AIROOTFS}/usr/local/bin/kosmio-pdf-studio"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_minidisplay.py"           "${AIROOTFS}/usr/local/bin/kosmio-minidisplay"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_3dview.py"                  "${AIROOTFS}/usr/local/bin/kosmio-3dview"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_design_assets.py"           "${AIROOTFS}/usr/local/bin/kosmio-design-assets"

cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio_project_hub.py"      "${AIROOTFS}/usr/local/bin/kosmio-project-hub"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_egpu.py"                 "${AIROOTFS}/usr/local/bin/kosmio-egpu"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_hdr_studio.py"              "${AIROOTFS}/usr/local/bin/kosmio-hdr-studio"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_filmscan.py"                "${AIROOTFS}/usr/local/bin/kosmio-filmscan"

cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_keyboards.py"            "${AIROOTFS}/usr/local/bin/kosmio-keyboards"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_quicklook.py"             "${AIROOTFS}/usr/local/bin/kosmio-quicklook"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_manuals.py"                "${AIROOTFS}/usr/local/bin/kosmio-manuals"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_monitortest.py"           "${AIROOTFS}/usr/local/bin/kosmio-monitortest"

cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_obs_overlays.py"            "${AIROOTFS}/usr/local/bin/kosmio-obs-overlays"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_input_overlay.py"          "${AIROOTFS}/usr/local/bin/kosmio-input-overlay"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_timelapse.py"               "${AIROOTFS}/usr/local/bin/kosmio-timelapse"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_saveconv.py"               "${AIROOTFS}/usr/local/bin/kosmio-saveconv"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gamepad_notes.py"          "${AIROOTFS}/usr/local/bin/kosmio-gamepad-notes"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio_pcielab.py"              "${AIROOTFS}/usr/local/bin/kosmio-pcielab"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_crossfeed.py"               "${AIROOTFS}/usr/local/bin/kosmio-crossfeed"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio_tonegen.py"                 "${AIROOTFS}/usr/local/bin/kosmio-tonegen"

cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_radial.py"                "${AIROOTFS}/usr/local/bin/kosmio-radial"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_appwatch.py"               "${AIROOTFS}/usr/local/bin/kosmio-appwatch"

cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_gamepatch.py"              "${AIROOTFS}/usr/local/bin/kosmio-gamepatch"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_comicvault.py"              "${AIROOTFS}/usr/local/bin/kosmio-comicvault"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_splitscreen.py"            "${AIROOTFS}/usr/local/bin/kosmio-splitscreen"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio_flightdeck.py"             "${AIROOTFS}/usr/local/bin/kosmio-flightdeck"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio_montage.py"                 "${AIROOTFS}/usr/local/bin/kosmio-montage"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio_fontpair.py"              "${AIROOTFS}/usr/local/bin/kosmio-fontpair"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio_cli.py"                    "${AIROOTFS}/usr/local/bin/kosmio"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio_cheatsheet.py"            "${AIROOTFS}/usr/local/bin/kosmio-cheatsheet"
cp "${BUILD_ROOT}/tools/kosmio-backup/kosmio_profile_sync.py"           "${AIROOTFS}/usr/local/bin/kosmio-profile-sync"

chmod +x "${AIROOTFS}/usr/local/bin/"* "${AIROOTFS}/root/customize_airootfs.sh"

cp -r "${BUILD_ROOT}/bootscreen/assets/animals/."                 "${AIROOTFS}/usr/share/kosmio/bootscreen/animals/"
cp -r "${BUILD_ROOT}/installer/assets/."                          "${AIROOTFS}/usr/share/kosmio/installer/assets/"
cp "${BUILD_ROOT}/releases/releases.json"                         "${AIROOTFS}/usr/share/kosmio/releases.json"
cp "${BUILD_ROOT}/releases/codenames.json"                        "${AIROOTFS}/usr/share/kosmio/codenames.json"
python3 "${BUILD_ROOT}/tools/kosmio-release/kosmio_release.py" --repo-root "${BUILD_ROOT}" sync
if [[ -f "${BUILD_ROOT}/CHANGELOG.md" ]]; then
    cp "${BUILD_ROOT}/CHANGELOG.md" "${AIROOTFS}/usr/share/kosmio/CHANGELOG.md"
    cp "${BUILD_ROOT}/CHANGELOG.md" "${AIROOTFS}/usr/share/doc/kosmio/CHANGELOG.md"
fi
mkdir -p "${AIROOTFS}/usr/share/licenses/kosmio" "${AIROOTFS}/usr/share/doc/kosmio"
cp "${BUILD_ROOT}/LICENSE"                "${AIROOTFS}/usr/share/licenses/kosmio/LICENSE"
cp "${BUILD_ROOT}/NOTICE"                 "${AIROOTFS}/usr/share/licenses/kosmio/NOTICE"
cp "${BUILD_ROOT}/THIRD_PARTY_NOTICES.md" "${AIROOTFS}/usr/share/doc/kosmio/THIRD_PARTY_NOTICES.md"
cp "${BUILD_ROOT}/docs/LICENSES.md"       "${AIROOTFS}/usr/share/doc/kosmio/LICENSES.md"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/macos-vm-template.xml"  "${AIROOTFS}/usr/share/kosmio/subsystems/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/classic-mac-ppc-template.xml" "${AIROOTFS}/usr/share/kosmio/subsystems/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/idroid-arm64-vm-template.xml" "${AIROOTFS}/usr/share/kosmio/subsystems/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/idroid-guest-bootstrap.sh"    "${AIROOTFS}/usr/share/kosmio/subsystems/"
chmod +x "${AIROOTFS}/usr/share/kosmio/subsystems/idroid-guest-bootstrap.sh"
cp -r "${BUILD_ROOT}/pkgbuilds/."                                 "${AIROOTFS}/usr/share/kosmio/pkgbuilds/"
if [[ -d "${BUILD_ROOT}/wallpapers" ]]; then
    cp -r "${BUILD_ROOT}/wallpapers/."                            "${AIROOTFS}/usr/share/backgrounds/kosmio/"
    rm -rf "${AIROOTFS}/usr/share/backgrounds/kosmio/codenames/_masters"
    if [[ "${EDITION}" == "slim" ]]; then
        ACTIVE_CODENAME_ID="$(awk -F= '/^KOSMIO_CODENAME=/{gsub(/"/,"",$2); print tolower($2)}' "${BUILD_ROOT}/releases/current.env")"
        find "${AIROOTFS}/usr/share/backgrounds/kosmio/codenames" -mindepth 1 -maxdepth 1 -type d ! -name "${ACTIVE_CODENAME_ID}" -exec rm -rf {} + 2>/dev/null || true
    fi
    # Symlinks statt physischer Duplikate in /usr/share/backgrounds/cosmic/ (spart >500 MB ISO/SquashFS)
    for f in "${AIROOTFS}/usr/share/backgrounds/kosmio/"*.png \
             "${AIROOTFS}/usr/share/backgrounds/kosmio/4k-16x9/"*.jpg \
             "${AIROOTFS}/usr/share/backgrounds/kosmio/ultrawide-21x9/"*.jpg \
             "${AIROOTFS}/usr/share/backgrounds/kosmio/ultrawide-5k2k/"*.jpg; do
        [[ -e "$f" ]] && ln -sf "${f#${AIROOTFS}}" "${AIROOTFS}/usr/share/backgrounds/cosmic/$(basename "$f")"
    done
    find "${AIROOTFS}/usr/share/backgrounds/kosmio/themes" -type f -name '*.jpg' -print0 2>/dev/null | while IFS= read -r -d '' f; do
        ln -sf "${f#${AIROOTFS}}" "${AIROOTFS}/usr/share/backgrounds/cosmic/$(basename "$f")"
    done
    find "${AIROOTFS}/usr/share/backgrounds/kosmio/codenames" -type f -name '*-3840x2160.jpg' -print0 2>/dev/null | while IFS= read -r -d '' f; do
        ln -sf "${f#${AIROOTFS}}" "${AIROOTFS}/usr/share/backgrounds/cosmic/$(basename "$f")"
    done
fi
cp "${BUILD_ROOT}/tools/kosmio-about/kosmio-about.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-theme/kosmio-theme.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-control/kosmio-control.desktop"    "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-welcome/kosmio-welcome.desktop"    "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-welcome/kosmio-welcome-autostart.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio-windows-runner.desktop" "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio-winlegacy.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-virt/kosmio-passthrough.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-arcade.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-dynamic-desktop.desktop"   "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio-family.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio-lan.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-board.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-notes.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio-scenes.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio-snapshots.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-battery-hub.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-boot/kosmio-bootmgr.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio-startup.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-bluetooth.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-mimes.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-mixer.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio-users.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio-mounts.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-menuedit.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-input.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-notify.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-store/kosmio-store.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-subsystems/kosmio-worlds.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-rescue/kosmio-rescue-mode.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-modhub.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-hwdoc.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-workspaces.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-cinema.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-spaces.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-ingest.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-museum.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-backup/kosmio-timecapsule.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-stage.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-replay.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-autoeq.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-sidecar.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-camfx.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-ai-vision.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-simrig.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-mobile/kosmio-phonesync.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-colorcal.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-display-gaming.desktop"    "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-capture-pro.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-vinyl.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-dual-audio.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-surround.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio-disc-archive.desktop"     "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-ambilight.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-voicefx.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-arcade-sync.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-crt-shaders.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-stems.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-remote.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-visualizer.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-video-ai.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-sticklab.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-screensaver.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audiolib.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-retro-io.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-multicam.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio-steam-lan.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audio-matrix.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio-sched.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-dac.desktop"                "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio-netqos.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-ultrawide.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-phonecam.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audio-restore.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-shaders.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audiolab.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-frametime.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-lipsync.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-multitrack-rec.desktop"     "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-usblab.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-hdr-view.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-pip.desktop"              "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audio-guard.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-audiometer.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio-camguard.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-gameconfig.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-cursorpro.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-autolight.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-ducking.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-bt-le.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-compat-check.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-haptics.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-fastcap.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-mirror.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-colormatch.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-aec.desktop"                "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-stutterfix.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-oled-care.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-playerslots.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-turbo.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-nightmode.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-padorder.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-sidetone.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-wakectrl.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-gamegamma.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-livewall.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-playstats.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-winthrow.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-mouselock.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-gamefreeze.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-earguard.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-padwake.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-lockstudio.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-soundboard.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-curtain.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-pergame.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-gyro.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-gamegallery.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-cheevos.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-soundpacks.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-ai/kosmio-copilot.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio-togo.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-studio-deck.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-theme-studio.desktop"     "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-access.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-security/kosmio-secscore.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio-devbox.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-ecopower.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-network/kosmio-smarthome.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-smartalbum.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-podcast.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-watchparty.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-multiroom.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-printpro.desktop"    "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-pdf-studio.desktop"  "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-minidisplay.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-3dview.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-design-assets.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-project-hub.desktop" "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-egpu.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-hdr-studio.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-filmscan.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-keyboards.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-quicklook.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-manuals.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-monitortest.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-obs-overlays.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-input-overlay.desktop"     "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-timelapse.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-saveconv.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-gamepad-notes.desktop"     "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-hardware/kosmio-pcielab.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-crossfeed.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-audio/kosmio-tonegen.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-radial.desktop"           "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-system/kosmio-appwatch.desktop"          "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-gamepatch.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-comicvault.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-splitscreen.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-gaming/kosmio-flightdeck.desktop"        "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-montage.desktop"            "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-fontpair.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-desktop/kosmio-cheatsheet.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-backup/kosmio-profile-sync.desktop"      "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-pkg/kosmio-pkg-installer.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-retro/kosmio-retro.desktop"               "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-wireguard/kosmio-wireguard.desktop"       "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-audio-cable.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-storage/kosmio-veracrypt.desktop"         "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-ocr-screenshot.desktop" "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/tools/kosmio-media/kosmio-privacy-clean.desktop"         "${AIROOTFS}/usr/share/applications/"
if [[ -d "${BUILD_ROOT}/gaming/lutris-scripts" ]]; then
    cp -r "${BUILD_ROOT}/gaming/lutris-scripts/." "${AIROOTFS}/usr/share/kosmio/lutris-scripts/"
fi
if [[ -d "${BUILD_ROOT}/gaming/dosbox" ]]; then
    cp -r "${BUILD_ROOT}/gaming/dosbox/."         "${AIROOTFS}/usr/share/kosmio/dosbox/"
fi
cp "${BUILD_ROOT}/installer/kosmio-installer.desktop"             "${AIROOTFS}/usr/share/applications/"
cp "${BUILD_ROOT}/installer/kosmio-installer.desktop"             "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-hidpi-autostart.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-display/kosmio-kanshi-autostart.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-productivity/kosmio-cliphist-autostart.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-updates/kosmio-update-notifier-autostart.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-containers/kosmio-firstlogin-init.desktop" "${AIROOTFS}/etc/xdg/autostart/"
cp "${BUILD_ROOT}/tools/kosmio-upgrade/kosmio-healthcheck.service" "${AIROOTFS}/etc/systemd/system/"

# Native Archiso v70+ systemd Symlinks für automatischen Start im Live-System
# systemd-firstboot deaktivieren + Europe/Berlin Zeitzone vorbesetzen (verhindert Text-Setup beim Live-Boot)
ln -sf /usr/share/zoneinfo/Europe/Berlin "${AIROOTFS}/etc/localtime"
ln -sf /dev/null "${AIROOTFS}/etc/systemd/system/systemd-firstboot.service"
ln -sf /dev/null "${AIROOTFS}/etc/systemd/system/getty@tty1.service"
ln -sf /dev/null "${AIROOTFS}/etc/systemd/system/NetworkManager-wait-online.service"
ln -sf /usr/lib/systemd/system/graphical.target "${AIROOTFS}/etc/systemd/system/default.target"
ln -sf /usr/lib/systemd/system/cosmic-greeter.service "${AIROOTFS}/etc/systemd/system/display-manager.service"
ln -sf /usr/lib/systemd/system/cosmic-greeter.service "${AIROOTFS}/etc/systemd/system/graphical.target.wants/cosmic-greeter.service"
ln -sf /usr/lib/systemd/system/cosmic-greeter-daemon.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/cosmic-greeter-daemon.service"
ln -sf /usr/lib/systemd/system/NetworkManager.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/NetworkManager.service"
ln -sf /usr/lib/systemd/system/ModemManager.service   "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/ModemManager.service"
ln -sf /usr/lib/systemd/system/bluetooth.service      "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/bluetooth.service"
ln -sf /usr/lib/systemd/system/bolt.service           "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/bolt.service"
ln -sf /usr/lib/systemd/system/libvirtd.service       "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/libvirtd.service"
ln -sf /usr/lib/systemd/system/docker.service         "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/docker.service"
ln -sf /etc/systemd/system/dev-binderfs.mount         "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/dev-binderfs.mount"
ln -sf /etc/systemd/system/kosmio-healthcheck.service "${AIROOTFS}/etc/systemd/system/graphical.target.wants/kosmio-healthcheck.service"
ln -sf /etc/systemd/system/kosmio-live-setup.service  "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/kosmio-live-setup.service"
ln -sf /etc/systemd/system/kosmio-virt-guest.service  "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/kosmio-virt-guest.service"
ln -sf /etc/systemd/system/kosmio-notices-sync.path   "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/kosmio-notices-sync.path"
ln -sf /etc/systemd/system/kosmio-rescue-mode.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/kosmio-rescue-mode.service"
mkdir -p "${AIROOTFS}/etc/systemd/system/sockets.target.wants"
ln -sf /usr/lib/systemd/system/pcscd.socket "${AIROOTFS}/etc/systemd/system/sockets.target.wants/pcscd.socket"
ln -sf /usr/lib/systemd/system/cups.socket "${AIROOTFS}/etc/systemd/system/sockets.target.wants/cups.socket"
ln -sf /usr/lib/systemd/system/avahi-daemon.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/avahi-daemon.service"
ln -sf /usr/lib/systemd/system/power-profiles-daemon.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/power-profiles-daemon.service"
ln -sf /usr/lib/systemd/system/earlyoom.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/earlyoom.service"
ln -sf /usr/lib/systemd/system/firewalld.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/firewalld.service"
ln -sf /usr/lib/systemd/system/systemd-resolved.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/systemd-resolved.service"
ln -sf /etc/systemd/system/kosmio-waydroid-firstboot.service "${AIROOTFS}/etc/systemd/system/graphical.target.wants/kosmio-waydroid-firstboot.service"

# 4. Farbigen Plymouth-Bootscreen für aktuelles Esperanto-Tier synchronisieren
echo "[Step] Synchronisiere Plymouth-Bootscreen für Tier '${KOSMIO_CODENAME}'..."
python3 "${BUILD_ROOT}/bootscreen/kosmio_bootscreen_sync.py" --repo-root "${BUILD_ROOT}" --no-mkinitcpio

# 5. Basis-Third-Party Notices erzeugen
echo "[Step] Generiere Third-Party Notices..."
python3 "${BUILD_ROOT}/tools/kosmio-notices/generate_notices.py" --repo-root "${BUILD_ROOT}"

# 5b. UEFI Secure Boot Schlüssel bereitstellen (öffentliches Zertifikat in ISO, privater Key bleibt außerhalb airootfs!)
SB_KEY_DIR="${WORKSPACE}/secureboot/keys"
SB_SHIM_DIR="${WORKSPACE}/secureboot/shim"
mkdir -p "${AIROOTFS}/usr/share/kosmio/secureboot" "${BUILD_ROOT}/archiso/efiboot/EFI/kosmio"
if [[ "${CHECK_ONLY}" -eq 0 ]]; then
    echo "[Step] Bereite UEFI Secure Boot Schlüssel & öffentliches MOK-Zertifikat vor..."
    python3 "${BUILD_ROOT}/tools/kosmio-secureboot/kosmio_secureboot.py" init-keys --key-dir "${SB_KEY_DIR}"
    cp "${SB_KEY_DIR}/KosmioOS-SecureBoot.cer" "${AIROOTFS}/usr/share/kosmio/secureboot/"
    cp "${SB_KEY_DIR}/KosmioDB.crt"            "${AIROOTFS}/usr/share/kosmio/secureboot/KosmioOS-SecureBoot.crt"
    cp "${SB_KEY_DIR}/KosmioOS-SecureBoot.cer" "${BUILD_ROOT}/archiso/efiboot/EFI/kosmio/"
fi

# 6. Aktuelle Build-Time-Paketversionen herunterladen & für Offline-Installation bündeln
if [[ "${BUNDLE_OFFLINE_REPO}" -eq 1 ]]; then
    echo "[Step] Lade zum Build-Zeitpunkt aktuelle Paketversionen herunter (/opt/kosmio-offline-repo)..."
    if [[ "${CHECK_ONLY}" -eq 1 ]]; then
        python3 "${BUILD_ROOT}/tools/kosmio-pkg-snapshot/build_offline_repo.py" --repo-root "${BUILD_ROOT}" --check-only
    else
        python3 "${BUILD_ROOT}/tools/kosmio-pkg-snapshot/build_offline_repo.py" --repo-root "${BUILD_ROOT}" --cache-dir /var/cache/pacman/pkg
    fi
fi

# 6b. Zusatz-Apps (Flathub, Docker Desktop, RustDesk, Snap, MailCraft) einbinden
if [[ "${CHECK_ONLY}" -eq 0 ]]; then
    mkdir -p "${AIROOTFS}/etc/flatpak/remotes.d" "${AIROOTFS}/opt/kosmio-offline-repo"
    curl -fL --retry 2 "https://dl.flathub.org/repo/flathub.flatpakrepo" \
        -o "${AIROOTFS}/etc/flatpak/remotes.d/flathub.flatpakrepo" || true

    if [[ "${EDITION}" != "slim" ]]; then
        echo "[Step] Lade offizielles Docker Desktop Arch-Paket (x86_64) für die Full-ISO herunter..."
        if curl -fL --retry 2 "https://desktop.docker.com/linux/main/amd64/docker-desktop-x86_64.pkg.tar.zst" \
            -o "/tmp/docker-desktop-x86_64.pkg.tar.zst"; then
            register_local_pkg "/tmp/docker-desktop-x86_64.pkg.tar.zst" "docker-desktop"
            # docker-desktop liefert /usr/lib/docker/cli-plugins/docker-compose & docker-buildx bereits selbst mit
            sed -i '/^docker-compose$/d; /^docker-buildx$/d' "${BUILD_ROOT}/archiso/packages.x86_64"
            echo "[OK] docker-compose & docker-buildx aus packages.x86_64 entfernt (bereits in docker-desktop enthalten)."
        else
            echo "[Hinweis] Docker Desktop Download aktuell nicht erreichbar – bleibt via 'kosmio-containers setup-docker-desktop' nachinstallierbar."
        fi
    else
        echo "[Edition] Slim-Modus: überspringe proprietäres Docker Desktop (Open-Source docker/docker-compose/docker-buildx bleiben enthalten; optional via 'kosmio-containers setup-docker-desktop')."
    fi

    echo "[Step] Lade aktuelles offizielles RustDesk Arch-Paket (x86_64) für die ISO herunter..."
    RUSTDESK_URL="$(curl -fsSL --retry 2 "https://api.github.com/repos/rustdesk/rustdesk/releases/latest" \
        | python3 -c 'import json,sys; d=json.load(sys.stdin); print(next((a["browser_download_url"] for a in d.get("assets",[]) if a["name"].endswith("x86_64.pkg.tar.zst")), ""))' 2>/dev/null || true)"
    if [[ -n "${RUSTDESK_URL}" ]] && curl -fL --retry 2 "${RUSTDESK_URL}" -o "/tmp/rustdesk-x86_64.pkg.tar.zst"; then
        register_local_pkg "/tmp/rustdesk-x86_64.pkg.tar.zst" "rustdesk"
        ln -sf /usr/lib/systemd/system/rustdesk.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/rustdesk.service"
    else
        echo "[Hinweis] RustDesk GitHub-Download aktuell nicht erreichbar – bleibt via 'kosmio-containers setup-rustdesk' nachinstallierbar."
    fi

    echo "[Step] Baue Snap (snapd) für Kosmio OS..."
    SNAP_BUILD_DIR="/build/snapd-aur"
    rm -rf "${SNAP_BUILD_DIR}"
    if git clone --depth 1 "https://aur.archlinux.org/snapd.git" "${SNAP_BUILD_DIR}" 2>/dev/null; then
        chown -R builder:wheel "${SNAP_BUILD_DIR}"
        if run_makepkg_clean "${SNAP_BUILD_DIR}" "-s"; then
            SNAP_PKG="$({ find "${SNAP_BUILD_DIR}" -maxdepth 1 -name 'snapd-*.pkg.tar.*' ! -name '*-debug-*.pkg.tar.*' || true; } | head -n1)"
            if [[ -n "${SNAP_PKG}" && -f "${SNAP_PKG}" ]]; then
                register_local_pkg "${SNAP_PKG}" "snapd"
                mkdir -p "${AIROOTFS}/etc/systemd/system/sockets.target.wants"
                ln -sf /usr/lib/systemd/system/snapd.socket "${AIROOTFS}/etc/systemd/system/sockets.target.wants/snapd.socket"
                ln -sf /usr/lib/systemd/system/apparmor.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/apparmor.service"
                ln -sfn /var/lib/snapd/snap "${AIROOTFS}/snap"
            fi
        else
            echo "[Hinweis] snapd-Build übersprungen – bleibt via 'kosmio-containers setup-snap' installierbar."
        fi
    else
        echo "[Hinweis] AUR für snapd aktuell nicht erreichbar – bleibt via 'kosmio-containers setup-snap' installierbar."
    fi

    # Waydroid (+ libglibutil/libgbinder/python-gbinder) & Darling als vorgebaute Binärpakete (Chaotic-AUR + AUR-Fallback)
    echo "[Step] Richte Chaotic-AUR für schnelle Binärpakete (Waydroid & Darling) ein..."
    CHAOTIC_OK=0
    if pacman-key --init >/dev/null 2>&1 \
        && pacman-key --recv-key 3056513887B78AEB --keyserver keyserver.ubuntu.com >/dev/null 2>&1 \
        && pacman-key --lsign-key 3056513887B78AEB >/dev/null 2>&1 \
        && pacman -U --noconfirm \
            'https://cdn-mirror.chaotic.cx/chaotic-aur/chaotic-keyring.pkg.tar.zst' \
            'https://cdn-mirror.chaotic.cx/chaotic-aur/chaotic-mirrorlist.pkg.tar.zst' >/dev/null 2>&1; then
        CHAOTIC_OK=1
        if ! grep -q '^\[chaotic-aur\]' "${BUILD_ROOT}/archiso/pacman.conf"; then
            printf '\n[chaotic-aur]\nSigLevel = Optional TrustAll\nInclude = /etc/pacman.d/chaotic-mirrorlist\n' >> "${BUILD_ROOT}/archiso/pacman.conf"
        fi
        pacman --config "${BUILD_ROOT}/archiso/pacman.conf" -Sy --noconfirm >/dev/null 2>&1 || true
        for pkg in waydroid python-gbinder libgbinder libglibutil; do
            if pacman --config "${BUILD_ROOT}/archiso/pacman.conf" -Si "${pkg}" >/dev/null 2>&1; then
                grep -qx "${pkg}" "${BUILD_ROOT}/archiso/packages.x86_64" || echo "${pkg}" >> "${BUILD_ROOT}/archiso/packages.x86_64"
            fi
        done
        ln -sf /usr/lib/systemd/system/waydroid-container.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/waydroid-container.service"
        for dpkg_cand in darling darling-git; do
            if pacman --config "${BUILD_ROOT}/archiso/pacman.conf" -Si "${dpkg_cand}" >/dev/null 2>&1; then
                grep -qx "${dpkg_cand}" "${BUILD_ROOT}/archiso/packages.x86_64" || echo "${dpkg_cand}" >> "${BUILD_ROOT}/archiso/packages.x86_64"
                echo "[OK] Darling (${dpkg_cand}) über Chaotic-AUR direkt in die ISO-Paketliste eingebunden."
                break
            fi
        done
        for extra_gaming in heroic-games-launcher-bin sunshine localsend-bin; do
            if pacman --config "${BUILD_ROOT}/archiso/pacman.conf" -Si "${extra_gaming}" >/dev/null 2>&1; then
                grep -qx "${extra_gaming}" "${BUILD_ROOT}/archiso/packages.x86_64" || echo "${extra_gaming}" >> "${BUILD_ROOT}/archiso/packages.x86_64"
                echo "[OK] ${extra_gaming} über Chaotic-AUR direkt in die ISO eingebunden."
            fi
        done
        echo "[OK] Waydroid & Abhängigkeiten über Chaotic-AUR direkt in die ISO eingebunden."
    else
        echo "[Hinweis] Chaotic-AUR aktuell nicht erreichbar – versuche gestaffelten Waydroid-AUR-Build..."
        for aur_pkg in libglibutil libgbinder python-gbinder waydroid; do
            AUR_D="/build/aur-${aur_pkg}"
            rm -rf "${AUR_D}"
            if git clone --depth 1 "https://aur.archlinux.org/${aur_pkg}.git" "${AUR_D}" 2>/dev/null; then
                chown -R builder:wheel "${AUR_D}"
                if run_makepkg_clean "${AUR_D}" "-si"; then
                    BUILT_P="$({ find "${AUR_D}" -maxdepth 1 -name "${aur_pkg}-*.pkg.tar.*" ! -name '*-debug-*.pkg.tar.*' || true; } | head -n1)"
                    if [[ -n "${BUILT_P}" && -f "${BUILT_P}" ]]; then
                        register_local_pkg "${BUILT_P}" "${aur_pkg}"
                    fi
                fi
            fi
        done
        if grep -qx "waydroid" "${BUILD_ROOT}/archiso/packages.x86_64"; then
            ln -sf /usr/lib/systemd/system/waydroid-container.service "${AIROOTFS}/etc/systemd/system/multi-user.target.wants/waydroid-container.service"
        fi
    fi

    # Waydroid Android x86_64 System- & Vendor-Images direkt für Offline-First-Launch mit herunterladen
    if [[ "${BUNDLE_WAYDROID_IMAGES}" -eq 1 ]]; then
        echo "[Step] Lade aktuelle Waydroid Android x86_64 Images (LineageOS GAPPS + Mainline Vendor) herunter..."
        python3 -u "${BUILD_ROOT}/tools/kosmio-subsystems/download_waydroid_images.py" \
            --out-dir "${AIROOTFS}/usr/share/waydroid-extra/images" \
            --cache-dir "/var/cache/pacman/pkg/kosmio-waydroid-cache" \
            --variant GAPPS
    fi

    echo "[Step] Integriere MailCraft (mailcraft-bin) für Kosmio OS..."
    MC_BUILD_DIR="/build/mailcraft-aur"
    rm -rf "${MC_BUILD_DIR}"
    MC_PKG=""
    if git clone --depth 1 "https://aur.archlinux.org/mailcraft-bin.git" "${MC_BUILD_DIR}" 2>/dev/null; then
        chown -R builder:wheel "${MC_BUILD_DIR}"
        if run_makepkg_clean "${MC_BUILD_DIR}" "-s"; then
            MC_PKG="$({ find "${MC_BUILD_DIR}" -maxdepth 1 -name 'mailcraft*.pkg.tar.*' ! -name '*-debug-*.pkg.tar.*' || true; } | head -n1)"
        fi
    fi
    if [[ -z "${MC_PKG}" || ! -f "${MC_PKG}" ]]; then
        MC_DEB_URL="$(curl -fsSL --retry 2 "https://api.github.com/repos/UCS-Care-Group/mailcraft/releases/latest" \
            | python3 -c 'import json,sys; d=json.load(sys.stdin); print(next((a["browser_download_url"] for a in d.get("assets",[]) if a["name"].endswith(".deb") and ("amd64" in a["name"] or "x86_64" in a["name"])), ""))' 2>/dev/null || true)"
        if [[ -n "${MC_DEB_URL}" ]] && curl -fL --retry 2 "${MC_DEB_URL}" -o "/tmp/mailcraft_amd64.deb"; then
            rm -rf /tmp/mailcraft-conv && mkdir -p /tmp/mailcraft-conv
            python3 "${BUILD_ROOT}/tools/kosmio-pkg/kosmio_pkg.py" convert "/tmp/mailcraft_amd64.deb" --out-dir /tmp/mailcraft-conv || true
            MC_PKG="$({ find /tmp/mailcraft-conv -maxdepth 1 -name 'mailcraft*.pkg.tar.*' || true; } | head -n1)"
        fi
    fi
    if [[ -n "${MC_PKG}" && -f "${MC_PKG}" ]]; then
        register_local_pkg "${MC_PKG}" "mailcraft-bin"
    else
        echo "[Hinweis] MailCraft Download aktuell nicht erreichbar – bleibt via 'kosmio-containers setup-mailcraft' nachinstallierbar."
    fi

    echo "[Step] Integriere GirAncora v1.23.0 (MIT — kreisförmiger Programmstarter mit Kosmio-Oberfläche)..."
    GIRANCORA_VER="1.23.0"
    GIRANCORA_URL="https://github.com/itmkoeln/GirAncora-Releases/releases/download/v${GIRANCORA_VER}/GirAncora-${GIRANCORA_VER}-arch-manjaro-x86_64.pkg.tar.zst"
    GIRANCORA_SHA="28ae702dcf60f6af041785f411d4f9cc2388dd76b0f3e3b373529ef36f8d5917"
    GIRANCORA_PKG="/tmp/GirAncora-${GIRANCORA_VER}-arch-manjaro-x86_64.pkg.tar.zst"
    if curl -fL --retry 3 "${GIRANCORA_URL}" -o "${GIRANCORA_PKG}"; then
        if echo "${GIRANCORA_SHA}  ${GIRANCORA_PKG}" | sha256sum -c - >/dev/null 2>&1; then
            register_local_pkg "${GIRANCORA_PKG}" "girancora"
            echo "[OK] GirAncora v${GIRANCORA_VER} (MIT, SHA-256 verifiziert) direkt in die ISO eingebunden."
        else
            echo "[Warnung] SHA-256-Prüfung für GirAncora v${GIRANCORA_VER} fehlgeschlagen – Paket übersprungen."
        fi
    else
        echo "[Hinweis] GirAncora v${GIRANCORA_VER} GitHub-Download aktuell nicht erreichbar – PKGBUILD liegt unter /usr/share/kosmio/pkgbuilds/kosmio-girancora."
    fi

    echo "[Step] Integriere LuxoraView v1.33.0 (MIT — moderner Foto-, RAW-, PSD- & Affinity-Viewer)..."
    LUXORA_VER="1.33.0"
    LUXORA_URL="https://github.com/itmkoeln/LuxoraView-Linux/releases/download/v${LUXORA_VER}/luxoraview-${LUXORA_VER}-arch-manjaro-x86_64.pkg.tar.zst"
    LUXORA_SHA="6cc0342a20b5d9cc58e164f71088a01231f3d171399a5ea6b6769d522c7eb26b"
    LUXORA_PKG="/tmp/luxoraview-${LUXORA_VER}-arch-manjaro-x86_64.pkg.tar.zst"
    if curl -fL --retry 3 "${LUXORA_URL}" -o "${LUXORA_PKG}"; then
        if echo "${LUXORA_SHA}  ${LUXORA_PKG}" | sha256sum -c - >/dev/null 2>&1; then
            register_local_pkg "${LUXORA_PKG}" "luxoraview"
            echo "[OK] LuxoraView v${LUXORA_VER} (MIT, SHA-256 verifiziert) direkt in die ISO eingebunden."
        else
            echo "[Warnung] SHA-256-Prüfung für LuxoraView v${LUXORA_VER} fehlgeschlagen – Paket übersprungen."
        fi
    else
        echo "[Hinweis] LuxoraView v${LUXORA_VER} GitHub-Download aktuell nicht erreichbar – PKGBUILD liegt unter /usr/share/kosmio/pkgbuilds/kosmio-luxoraview."
    fi

    echo "[Step] Baue OpenReFS (kosmio-refs / refs-fuse) für ReFS R/W-Unterstützung..."
    REFS_BUILD_DIR="/build/kosmio-refs"
    rm -rf "${REFS_BUILD_DIR}"
    if [[ -f "${BUILD_ROOT}/pkgbuilds/kosmio-refs/PKGBUILD" ]]; then
        cp -r "${BUILD_ROOT}/pkgbuilds/kosmio-refs" "${REFS_BUILD_DIR}"
        chown -R builder:wheel "${REFS_BUILD_DIR}"
        if run_makepkg_clean "${REFS_BUILD_DIR}" "-s"; then
            REFS_PKG="$({ find "${REFS_BUILD_DIR}" -maxdepth 1 -name 'kosmio-refs-*.pkg.tar.*' ! -name '*-debug-*.pkg.tar.*' || true; } | head -n1)"
            if [[ -n "${REFS_PKG}" && -f "${REFS_PKG}" ]]; then
                register_local_pkg "${REFS_PKG}" "kosmio-refs"
            fi
        else
            echo "[Hinweis] OpenReFS-Build übersprungen – bleibt via 'kosmio-storage setup-refs' jederzeit nachinstallierbar."
        fi
    fi
fi

# Third-Party Notices nach Paket-Snapshot & Zusatz-Apps aktualisieren
echo "[Step] Aktualisiere Third-Party Notices mit exakten Build-Time-Paketversionen..."
python3 "${BUILD_ROOT}/tools/kosmio-notices/generate_notices.py" --repo-root "${BUILD_ROOT}"

# 7. Optional: AUR / Custom PKGBUILDs bauen (--with-aur)
if [[ "${WITH_AUR}" -eq 1 && "${CHECK_ONLY}" -eq 0 ]]; then
    echo "[Step] Baue Custom-Subsystem-Pakete (Waydroid & Darling) in lokales Repository..."
    REPO_DIR="/kosmio-local-repo"
    mkdir -p "${REPO_DIR}"
    chown -R builder:wheel "${REPO_DIR}" "${BUILD_ROOT}/pkgbuilds"
    for pkg in kosmio-waydroid kosmio-darling; do
        echo "  -> Baue ${pkg}..."
        run_makepkg_clean "${BUILD_ROOT}/pkgbuilds/${pkg}" "-s" || \
            echo "[Hinweis] ${pkg} übersprungen (bleibt als PKGBUILD in /usr/share/kosmio/pkgbuilds)."
        find "${BUILD_ROOT}/pkgbuilds/${pkg}" -name "*.pkg.tar.*" ! -name "*-debug-*.pkg.tar.*" -exec cp {} "${REPO_DIR}/" \;
    done
    if compgen -G "${REPO_DIR}/*.pkg.tar.*" > /dev/null; then
        repo-add "${REPO_DIR}/kosmio-local.db.tar.gz" "${REPO_DIR}"/*.pkg.tar.*
        sed -i 's/^#\[kosmio-local\]/[kosmio-local]/; s/^#SigLevel = Optional TrustAll/SigLevel = Optional TrustAll/; s|^#Server = file:///kosmio-local-repo|Server = file:///kosmio-local-repo|' \
            "${BUILD_ROOT}/archiso/pacman.conf"
    fi
fi

# 8. Permanentes 3-Runden Preflight-Audit (Runde 1 & 2) vor jedem ISO-Build
echo "[Audit-Gate] Prüfe Syntax, CRLF, Verdrahtung & Build-Integrität (kosmio-audit Runde 1 & 2)..."
python3 "${BUILD_ROOT}/tools/kosmio-audit/kosmio_audit.py" --repo-root "${BUILD_ROOT}" --passes 1,2

# 8b. Validierungs-Check-Only Modus
if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    echo "[Check] Prüfe archiso-Profil (inkl. set -u Test wie in mkarchiso) und Skriptsyntax..."
    bash -n "${BUILD_ROOT}/archiso/profiledef.sh"
    bash -u -c "declare -A file_permissions=(); source '${BUILD_ROOT}/archiso/profiledef.sh'; echo \"[Check] profiledef.sh OK: \${iso_name}-\${iso_version} (\${#file_permissions[@]} file_permissions)\""
    bash -n "${AIROOTFS}/root/customize_airootfs.sh"
    bash -n "${AIROOTFS}/usr/local/bin/kosmio-install"
    bash -n "${AIROOTFS}/usr/local/bin/kosmio-firstlogin-init"
    bash -n "${AIROOTFS}/usr/local/bin/kosmio-control-root"
    bash -n "${AIROOTFS}/usr/share/kosmio/subsystems/idroid-guest-bootstrap.sh"
    bash -n "${AIROOTFS}/etc/profile.d/kosmio-hidpi.sh"
    bash -n "${AIROOTFS}/etc/profile.d/kosmio-vm-graphics.sh"
    python3 "${BUILD_ROOT}/tests/test_kosmio_suite.py"
    echo "[OK] Alle Prüfungen erfolgreich abgeschlossen (--check-only)."
    exit 0
fi

# 9. Bootfähige Archiso kompilieren
echo "[Step] Starte mkarchiso (Ausgabe -> ${OUT_DIR})..."
mkarchiso -v -w "${WORK_DIR}" -o "${OUT_DIR}" "${BUILD_ROOT}/archiso"

# 9b. UEFI Secure Boot Signierung von Kernel (vmlinuz-linux) & efiboot.img + sicherer Repack
echo "[Step] Signiere ISO-Kernel & UEFI-Bootloader für UEFI Secure Boot (sbsign + sbverify)..."
ISO_GLOB="kosmio-os-${KOSMIO_VERSION}-*.iso"
INITIAL_ISO="$({ find "${OUT_DIR}" -maxdepth 1 -name "${ISO_GLOB}" -printf '%T@ %p\n' || true; } | sort -nr | head -n1 | cut -d' ' -f2-)"
if [[ -n "${INITIAL_ISO}" && -f "${INITIAL_ISO}" ]]; then
    mv "${INITIAL_ISO}" /tmp/kosmio-unsigned-backup.iso
fi
python3 "${BUILD_ROOT}/tools/kosmio-secureboot/kosmio_secureboot.py" sign-worktree \
    --work-dir "${WORK_DIR}" \
    --key-dir "${SB_KEY_DIR}" \
    --shim-dir "${SB_SHIM_DIR}"
# BEIDE mkarchiso-Stamps entfernen (build._build_buildmode_iso UND iso._build_iso_image — sonst überspringt mkarchiso den Repack!)
rm -f "${WORK_DIR}/build._build_buildmode_iso" "${WORK_DIR}/iso._build_iso_image" "${WORK_DIR}"/*._build_iso_image* "${WORK_DIR}"/*._make_iso*
echo "[Step] Packe signierte UEFI-Secure-Boot-ISO neu..."
mkarchiso -v -w "${WORK_DIR}" -o "${OUT_DIR}" "${BUILD_ROOT}/archiso"

# 10. SHA-256 Prüfsumme erstellen & erfolgreiche Versions-Hochzählung zurück ins Workspace sichern
ISO_FILE="$({ find "${OUT_DIR}" -maxdepth 1 -name "${ISO_GLOB}" -printf '%T@ %p\n' || true; } | sort -nr | head -n1 | cut -d' ' -f2-)"
if [[ -z "${ISO_FILE}" || ! -f "${ISO_FILE}" ]] && [[ -f /tmp/kosmio-unsigned-backup.iso ]]; then
    echo "[Hinweis] Repack hat keine neue ISO erzeugt – stelle primäre ISO wieder her."
    mv /tmp/kosmio-unsigned-backup.iso "${INITIAL_ISO}"
    ISO_FILE="${INITIAL_ISO}"
else
    rm -f /tmp/kosmio-unsigned-backup.iso
fi
if [[ -n "${ISO_FILE}" && -f "${ISO_FILE}" ]]; then
    (cd "${OUT_DIR}" && sha256sum "$(basename "${ISO_FILE}")" > "$(basename "${ISO_FILE}").sha256")
    if [[ -n "${BUMP_KIND}" ]]; then
        cp "${BUILD_ROOT}/releases/releases.json" "${WORKSPACE}/releases/releases.json"
        cp "${BUILD_ROOT}/releases/current.env"   "${WORKSPACE}/releases/current.env"
        cp "${BUILD_ROOT}/CHANGELOG.md"           "${WORKSPACE}/CHANGELOG.md"
        cp "${BUILD_ROOT}/THIRD_PARTY_NOTICES.md" "${WORKSPACE}/THIRD_PARTY_NOTICES.md"
        cp "${BUILD_ROOT}/archiso/airootfs/etc/kosmio-release" "${WORKSPACE}/archiso/airootfs/etc/kosmio-release"
        cp "${BUILD_ROOT}/archiso/airootfs/etc/os-release"     "${WORKSPACE}/archiso/airootfs/etc/os-release"
        cp "${BUILD_ROOT}/archiso/airootfs/usr/share/kosmio/third-party-notices.json" "${WORKSPACE}/archiso/airootfs/usr/share/kosmio/third-party-notices.json"
        cp -r "${BUILD_ROOT}/bootscreen/plymouth/kosmio-animal/." "${WORKSPACE}/bootscreen/plymouth/kosmio-animal/"
        echo "[Release] Neue Version ${KOSMIO_VERSION} (${KOSMIO_CODENAME}) inkl. CHANGELOG.md, Bootscreen & Notices in Workspace gespeichert."
    fi
    echo "=================================================================="
    echo "  FERTIG! Bootfähige Kosmio OS ISO erstellt:"
    echo "  ISO:    ${ISO_FILE}"
    echo "  SHA256: ${ISO_FILE}.sha256"
    echo "=================================================================="
fi

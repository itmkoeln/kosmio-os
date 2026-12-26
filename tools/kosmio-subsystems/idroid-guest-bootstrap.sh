#!/usr/bin/env bash
# ==============================================================================
# Kosmio OS — iDroid (tiann/iDroid) ARM64 Guest Bootstrap Script (Experimentell)
# Wird innerhalb der ARM64-Linux-QEMU-VM ausgeführt, um iDroid (ikernel +
# seccomp XNU-Übersetzung + Metal->Vulkan) vorzubereiten.
#
# Hinweis: Der Nutzer stellt seine eigene, rechtmäßig bezogene iOS-IPSW-Firmware
# bereit (Apple EULA).
# ==============================================================================
set -euo pipefail

echo "=== Kosmio OS iDroid ARM64 Guest Bootstrap (Experimentell) ==="
ARCH="$(uname -m)"
if [[ "${ARCH}" != "aarch64" && "${ARCH}" != "arm64" ]]; then
    echo "[FEHLER] Dieses Skript muss innerhalb der ARM64-QEMU-VM (aarch64) laufen, nicht auf ${ARCH}." >&2
    exit 1
fi

echo "[1/3] Prüfe Vulkan/VirGL, seccomp & Container-Laufzeit..."
if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y git curl build-essential cmake pkg-config libvulkan-dev mesa-vulkan-drivers vulkan-tools docker.io
elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -Syu --noconfirm --needed git curl base-devel cmake vulkan-icd-loader vulkan-tools mesa docker
fi

echo "[2/3] Klone tiann/iDroid Repository..."
IDROID_DIR="${HOME}/iDroid"
if [[ ! -d "${IDROID_DIR}" ]]; then
    git clone --depth 1 https://github.com/tiann/iDroid.git "${IDROID_DIR}"
else
    (cd "${IDROID_DIR}" && git pull --ff-only || true)
fi

echo "[3/3] Prüfe Vulkan-Gerät im ARM64-Gast:"
vulkaninfo --summary 2>/dev/null | head -n 25 || echo "[Hinweis] Software/VirGL-Vulkan aktiv."

echo ""
echo "================================================================="
echo "  iDroid-Arbeitsverzeichnis bereit: ${IDROID_DIR}"
echo "  Nächster Schritt: Eigene iOS ARM64 IPSW-Firmware ablegen und"
echo "  den Anweisungen in ${IDROID_DIR}/README.md folgen."
echo "================================================================="

#!/usr/bin/env bash
# Kosmio OS — Turnkey Docker ISO Builder (Linux / macOS / WSL2)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_NAME="kosmio-os-builder:v3"

if ! docker image inspect "${IMAGE_NAME}" &>/dev/null; then
    echo "[1/2] Baue Archiso Docker-Builder-Image (${IMAGE_NAME})..."
    docker build -f "${REPO_ROOT}/docker/Dockerfile.builder" -t "${IMAGE_NAME}" "${REPO_ROOT}"
fi

echo "[2/2] Starte Kosmio OS ISO-Build im privilegierten Arch-Container..."
docker run --rm --privileged \
    -v "${REPO_ROOT}:/workspace" \
    -v kosmio-pacman-cache:/var/cache/pacman/pkg \
    "${IMAGE_NAME}" "$@"

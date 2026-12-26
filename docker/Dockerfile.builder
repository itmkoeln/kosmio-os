# ==============================================================================
# Kosmio OS — Archiso Docker Builder Image
# Ermöglicht das Bauen der bootfähigen Kosmio OS ISO direkt auf Windows/macOS/Linux
# über Docker (`docker run --privileged ...`).
# ==============================================================================
FROM archlinux:latest

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# Arch-Paketdatenbank aktualisieren und archiso + Build-Werkzeuge installieren
RUN pacman -Syu --noconfirm --needed && \
    pacman -S --noconfirm --needed \
        archiso \
        arch-install-scripts \
        base-devel \
        btrfs-progs \
        dosfstools \
        e2fsprogs \
        efitools \
        git \
        gnupg \
        grub \
        libisoburn \
        mtools \
        openssl \
        pacman-contrib \
        python \
        rsync \
        sbsigntools \
        squashfs-tools \
        syslinux \
        xorriso && \
    pacman -Scc --noconfirm

# Unprivilegierter Build-Benutzer für optionale AUR/PKGBUILD-Builds (--with-aur)
RUN useradd -m -G wheel builder && \
    echo "builder ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/builder && \
    chmod 440 /etc/sudoers.d/builder && \
    mkdir -p /home/builder/.gnupg && \
    printf 'keyserver hkps://keyserver.ubuntu.com\nkeyserver-options auto-key-retrieve\n' > /home/builder/.gnupg/gpg.conf && \
    chmod 700 /home/builder/.gnupg && chmod 600 /home/builder/.gnupg/gpg.conf && \
    chown -R builder:builder /home/builder/.gnupg

WORKDIR /build

# Führt immer das aktuelle /workspace/docker/build-iso.sh aus (mit LF-Normalisierung),
# sodass Änderungen am Build-Skript ohne Image-Rebuild wirksam werden.
RUN printf '%s\n' \
    '#!/usr/bin/env bash' \
    'set -euo pipefail' \
    'tr -d "\r" < /workspace/docker/build-iso.sh > /tmp/kosmio-build-iso.sh' \
    'chmod +x /tmp/kosmio-build-iso.sh' \
    'exec /tmp/kosmio-build-iso.sh "$@"' \
    > /usr/local/bin/kosmio-docker-entrypoint && \
    chmod +x /usr/local/bin/kosmio-docker-entrypoint

ENTRYPOINT ["/usr/local/bin/kosmio-docker-entrypoint"]

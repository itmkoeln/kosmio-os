#!/usr/bin/env bash
# Kosmio OS Live/Target Root Customizer (invoked inside archiso chroot)
set -euo pipefail

echo "[Kosmio] Konfiguriere Locales (de_DE/AT/CH.UTF-8 & en_US.UTF-8)..."
if [[ -f /etc/locale.gen ]]; then
    sed -i 's/^#de_DE.UTF-8 UTF-8/de_DE.UTF-8 UTF-8/' /etc/locale.gen || true
    sed -i 's/^#de_AT.UTF-8 UTF-8/de_AT.UTF-8 UTF-8/' /etc/locale.gen || true
    sed -i 's/^#de_CH.UTF-8 UTF-8/de_CH.UTF-8 UTF-8/' /etc/locale.gen || true
    sed -i 's/^#en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen || true
    locale-gen || true
fi
grep -q '^LANG=' /etc/environment 2>/dev/null || printf 'LANG=de_DE.UTF-8\nXKB_DEFAULT_LAYOUT=de\nXKB_DEFAULT_MODEL=pc105\n' >> /etc/environment

echo "[Kosmio] Lege Live-Benutzer 'kosmio' an..."
if ! id -u kosmio &>/dev/null; then
    useradd -m -G wheel -s /bin/zsh kosmio || useradd -m -G wheel -s /bin/bash kosmio
fi
for grp in video audio optical storage libvirt kvm docker gamemode input render realtime; do
    if getent group "${grp}" >/dev/null 2>&1; then
        usermod -aG "${grp}" kosmio || true
    fi
done
# Sicherstellen, dass der cosmic-greeter / greeter Systembenutzer Zugriff auf DRM/GPU/Input hat
for guser in cosmic-greeter greeter; do
    if id -u "${guser}" &>/dev/null; then
        for grp in video render input; do
            if getent group "${grp}" >/dev/null 2>&1; then
                usermod -aG "${grp}" "${guser}" || true
            fi
        done
    fi
done
echo "kosmio:kosmio" | chpasswd || true
echo "root:kosmio" | chpasswd || true
mkdir -p /etc/sudoers.d
cat > /etc/sudoers.d/10-kosmio-wheel <<'EOF'
# Kosmio OS Live-ISO: automatische Root-/sudo-i-Autorisierung für die Installation
# (Wird von kosmio-install auf dem Zielsystem durch passwortgeschütztes sudo ersetzt)
Defaults:kosmio !requiretty
kosmio ALL=(ALL:ALL) NOPASSWD: ALL
%wheel ALL=(ALL:ALL) NOPASSWD: ALL
EOF
chmod 440 /etc/sudoers.d/10-kosmio-wheel

# Live-ISO Auto-Login über greetd [initial_session] direkt in den COSMIC Desktop & Installer
# (Originalkonfiguration wird als .kosmio-installed gesichert und bei der Installation wiederhergestellt)
mkdir -p /etc/greetd
for gconf in /etc/greetd/cosmic-greeter.toml /etc/greetd/config.toml; do
    if [[ -f "${gconf}" ]]; then
        [[ -f "${gconf}.kosmio-installed" ]] || cp "${gconf}" "${gconf}.kosmio-installed"
        if ! grep -q '^\[initial_session\]' "${gconf}"; then
            printf '\n[initial_session]\ncommand = "start-cosmic"\nuser = "kosmio"\n' >> "${gconf}"
        fi
    fi
done
if [[ ! -f /etc/greetd/cosmic-greeter.toml && ! -f /etc/greetd/config.toml ]]; then
    cat > /etc/greetd/cosmic-greeter.toml <<'EOF'
[terminal]
vt = 1

[default_session]
command = "cosmic-comp /usr/bin/cosmic-greeter"
user = "cosmic-greeter"

[initial_session]
command = "start-cosmic"
user = "kosmio"
EOF
fi

echo "[Kosmio] Aktiviere Systemdienste (COSMIC Greeter, NetworkManager, Bluetooth, Libvirt, BinderFS)..."
if [[ ! -f /etc/pam.d/cosmic-greeter && -f /etc/pam.d/system-login ]]; then
    cp /etc/pam.d/system-login /etc/pam.d/cosmic-greeter || true
fi
systemctl enable cosmic-greeter.service || true
systemctl enable cosmic-greeter-daemon.service || true
systemctl enable NetworkManager.service || true
systemctl mask NetworkManager-wait-online.service || true
systemctl enable ModemManager.service || true
systemctl enable bluetooth.service || true
# bolt.service wird automatisch per D-Bus/udev bei Thunderbolt/USB4-Geräten aktiviert
systemctl enable libvirtd.service || true
systemctl enable docker.service || true
if [[ -f /etc/flatpak/remotes.d/flathub.flatpakrepo ]]; then
    flatpak remote-add --if-not-exists flathub /etc/flatpak/remotes.d/flathub.flatpakrepo || true
fi
systemctl enable dev-binderfs.mount || true
systemctl enable kosmio-healthcheck.service || true
systemctl enable systemd-timesyncd.service || true

echo "[Kosmio] Setze Vivaldi als Standard-Browser..."
mkdir -p /etc/skel/.config
cat > /etc/skel/.config/mimeapps.list <<'EOF'
[Default Applications]
text/html=vivaldi-stable.desktop
x-scheme-handler/http=vivaldi-stable.desktop
x-scheme-handler/https=vivaldi-stable.desktop
x-scheme-handler/about=vivaldi-stable.desktop
x-scheme-handler/unknown=vivaldi-stable.desktop
x-scheme-handler/mailto=mailcraft.desktop
application/x-ms-dos-executable=kosmio-windows-runner.desktop
application/x-msi=kosmio-windows-runner.desktop
application/vnd.debian.binary-package=kosmio-pkg-installer.desktop
application/x-deb=kosmio-pkg-installer.desktop
application/x-rpm=kosmio-pkg-installer.desktop
EOF
mkdir -p /home/kosmio/.config
cp /etc/skel/.config/mimeapps.list /home/kosmio/.config/mimeapps.list
if [[ -d /etc/skel/.config/cosmic ]]; then
    cp -a /etc/skel/.config/cosmic /home/kosmio/.config/
fi
chown -R kosmio:kosmio /home/kosmio || true

echo "[Kosmio] Synchronisiere farbigen Plymouth-Bootscreen mit aktuellem Esperanto-Tiernamen..."
if [[ -x /usr/local/bin/kosmio-bootscreen-sync ]]; then
    /usr/local/bin/kosmio-bootscreen-sync --system --no-mkinitcpio || true
fi
plymouth-set-default-theme kosmio-animal || true

echo "[Kosmio] Generiere initiale Third-Party Notices für den About-Dialog..."
if [[ -x /usr/local/bin/kosmio-notices ]]; then
    /usr/local/bin/kosmio-notices || true
fi

if [[ ! -d /run/archiso ]]; then
    echo "[Kosmio] Baue initramfs mit Plymouth- und Multi-GPU-Hooks neu..."
    mkinitcpio -P || true
    mkdir -p /var/lib/kosmio
    touch /var/lib/kosmio/.live-initialized
fi

echo "[Kosmio] Kosmio OS airootfs-Konfiguration abgeschlossen."

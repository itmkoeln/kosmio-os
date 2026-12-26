# shellcheck shell=sh
# Kosmio OS — Automatische VM-Grafik-Umgebung für COSMIC Wayland (VMware, VirtualBox, QEMU, Hyper-V)
# Wird nur geschrieben, wenn kosmio-virt einen Hypervisor erkennt; Bare Metal nutzt native GPU!
if [ -r /run/kosmio-vm-cosmic.env ]; then
    set -a
    # shellcheck disable=SC1091
    . /run/kosmio-vm-cosmic.env
    set +a
fi

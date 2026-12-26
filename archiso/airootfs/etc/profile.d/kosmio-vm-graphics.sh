# shellcheck shell=sh
# Kosmio OS — Automatische VM-Grafik- & Blackscreen-Schutz-Umgebung für COSMIC Wayland
# Deckt VMware (vmwgfx), VirtualBox (vboxvideo/vmsvga), Hyper-V (hyperv_drm) & QEMU (qxl/bochs/virtio-gpu) ab.
# Bare Metal nutzt unverändert die native GPU!
if [ -r /run/kosmio-vm-cosmic.env ]; then
    set -a
    # shellcheck disable=SC1091
    . /run/kosmio-vm-cosmic.env
    set +a
elif [ -d /sys/class/drm ]; then
    for _k_drv in /sys/class/drm/card*/device/driver; do
        [ -L "${_k_drv}" ] || continue
        _k_name="$(basename "$(readlink -f "${_k_drv}" 2>/dev/null || true)")"
        case "${_k_name}" in
            hyperv_drm|qxl|bochs|bochs-drm|vboxvideo)
                export WLR_NO_HARDWARE_CURSORS=1
                export ICED_BACKEND=tiny-skia
                export WGPU_BACKEND=gl
                export LIBGL_ALWAYS_SOFTWARE=1
                export GALLIUM_DRIVER=llvmpipe
                ;;
            vmwgfx|virtio-pci)
                export WLR_NO_HARDWARE_CURSORS=1
                export ICED_BACKEND=tiny-skia
                export WGPU_BACKEND=gl
                if [ ! -e /dev/dri/renderD128 ]; then
                    export LIBGL_ALWAYS_SOFTWARE=1
                    export GALLIUM_DRIVER=llvmpipe
                fi
                ;;
        esac
    done
fi
export MOZ_ENABLE_WAYLAND="${MOZ_ENABLE_WAYLAND:-1}"

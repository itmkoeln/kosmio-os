#!/usr/bin/env bash
# ==============================================================================
# Kosmio OS Btrfs A/B Backend Installer (kosmio-install)
#
# Unterstützt:
#   1) CLI-Modus: sudo kosmio-install /dev/nvme0n1
#   2) GUI-Modus: sudo kosmio-install --config /tmp/kosmio-install-config.json
#
# Erstellt das atomare Btrfs-A/B-Subvolume-Layout (@root-a, @root-b, @home,
# @snapshots, @var-subsystems), installiert das Live-System, liefert das
# zum Build-Zeitpunkt gebündelte Offline-Paket-Repository (/opt/kosmio-offline-repo)
# direkt mit aus, richtet Benutzer/Locale/Tastatur/Subsysteme ein und konfiguriert
# systemd-boot (+3 Boot-Counting) sowie den farbigen Plymouth-Bootscreen.
# ==============================================================================
set -euo pipefail

emit_progress() {
    local pct="$1"
    local msg="$2"
    echo "PROGRESS:${pct}:${msg}"
}

CONFIG_JSON=""
DISK=""
USERNAME="kosmio"
FULLNAME="Kosmio Benutzer"
PASSWORD="kosmio"
HOSTNAME_VAL="kosmio"
LOCALE_VAL="de_DE.UTF-8"
KEYMAP_VAL="de-latin1"
TIMEZONE_VAL="Europe/Berlin"
DISPLAY_SCALE="auto"
COPY_OFFLINE_REPO="true"
ENABLE_SECURE_BOOT="true"
ENABLE_LUKS="false"
ENABLE_TPM2="true"
ENABLE_LUKS_RECOVERY_KEY="true"
DUALBOOT_LOCAL_RTC="true"
LUKS_PASSPHRASE=""
INSTALL_MODE="erase"
COEXIST_KOSMIO_GB="120"
ENABLE_GAMING="true"
ENABLE_DEV="true"
ENABLE_CREATIVE="true"
ENABLE_PROAUDIO="true"
ENABLE_FIDO2="true"
ENABLE_LOCAL_AI="true"
ENABLE_NVIDIA_KMS="true"
ENABLE_ANDROID="true"
ENABLE_MACOS="true"
ENABLE_CLASSIC_MACOS="true"
ENABLE_WINDOWS="true"
ENABLE_DOSBOX="true"
ENABLE_IOS="false"
BUNDLE_VIVALDI="false"
BUNDLE_DISCORD="false"
BUNDLE_DOCKER_DESKTOP="false"
BUNDLE_OFFICE_READING="true"
VALIDATE_ONLY="false"
AUTO_CONFIRM="false"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --config)
            CONFIG_JSON="${2:-}"
            AUTO_CONFIRM="true"
            shift 2
            ;;
        --validate-config)
            CONFIG_JSON="${2:-}"
            VALIDATE_ONLY="true"
            shift 2
            ;;
        --yes)
            AUTO_CONFIRM="true"
            shift
            ;;
        *)
            if [[ -z "${DISK}" ]]; then
                DISK="$1"
            fi
            shift
            ;;
    esac
done

if [[ -n "${CONFIG_JSON}" ]]; then
    if [[ ! -f "${CONFIG_JSON}" ]]; then
        echo "[FEHLER] Konfigurationsdatei nicht gefunden: ${CONFIG_JSON}" >&2
        exit 1
    fi
    eval "$(python3 - "${CONFIG_JSON}" "${VALIDATE_ONLY}" <<'PYEOF'
import json, re, shlex, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    cfg = json.load(fh)
if not isinstance(cfg, dict):
    print("echo '[FEHLER] JSON-Konfiguration muss ein Objekt sein' >&2; exit 1")
    sys.exit(0)
errs = []
disk = str(cfg.get("disk", "")).strip()
if not disk.startswith("/dev/"):
    errs.append(f"Ungültiger Laufwerkspfad '{disk}' (muss mit /dev/ beginnen)")
uname = str(cfg.get("username", "kosmio")).strip()
if not re.match(r"^[a-z_][a-z0-9_-]{0,31}$", uname):
    errs.append(f"Ungültiger Benutzername '{uname}'")
imode = str(cfg.get("install_mode", "erase")).strip()
if imode not in ("erase", "coexist"):
    errs.append(f"Ungültiger install_mode '{imode}' (erlaubt: erase, coexist)")
coex_gb = int(cfg.get("coexist_kosmio_gb", 120))
if coex_gb < 20:
    errs.append(f"coexist_kosmio_gb ({coex_gb} GB) zu klein (Mindestgröße: 20 GB)")
if errs:
    for e in errs:
        print(f"echo {shlex.quote('[Pre-Flight FEHLER] ' + e)} >&2")
    print("exit 1")
    sys.exit(0)
mapping = {
    "DISK": disk,
    "USERNAME": uname,
    "FULLNAME": cfg.get("fullname", "Kosmio Benutzer"),
    "PASSWORD": cfg.get("password", "kosmio"),
    "HOSTNAME_VAL": cfg.get("hostname", "kosmio"),
    "LOCALE_VAL": cfg.get("locale", "de_DE.UTF-8"),
    "KEYMAP_VAL": cfg.get("keymap", "de-latin1"),
    "TIMEZONE_VAL": cfg.get("timezone", "Europe/Berlin"),
    "DISPLAY_SCALE": cfg.get("display_scale", "auto"),
    "COPY_OFFLINE_REPO": "true" if cfg.get("bundle_offline_repo", True) else "false",
    "ENABLE_SECURE_BOOT": "true" if cfg.get("enable_secure_boot", True) else "false",
    "ENABLE_LUKS": "true" if cfg.get("enable_luks", False) else "false",
    "ENABLE_TPM2": "true" if cfg.get("enable_tpm2", True) else "false",
    "ENABLE_LUKS_RECOVERY_KEY": "true" if cfg.get("enable_luks_recovery_key", True) else "false",
    "DUALBOOT_LOCAL_RTC": "true" if cfg.get("dualboot_local_rtc", True) else "false",
    "LUKS_PASSPHRASE": cfg.get("luks_passphrase", ""),
    "INSTALL_MODE": imode,
    "COEXIST_KOSMIO_GB": str(coex_gb),
    "ENABLE_GAMING": "true" if cfg.get("enable_gaming_stack", True) else "false",
    "ENABLE_DEV": "true" if cfg.get("profile_developer", True) else "false",
    "ENABLE_CREATIVE": "true" if cfg.get("profile_creative_studio", True) else "false",
    "ENABLE_PROAUDIO": "true" if cfg.get("enable_proaudio", True) else "false",
    "ENABLE_FIDO2": "true" if cfg.get("enable_fido2", True) else "false",
    "ENABLE_LOCAL_AI": "true" if cfg.get("enable_local_ai", True) else "false",
    "ENABLE_NVIDIA_KMS": "true" if cfg.get("enable_nvidia_kms", True) else "false",
    "ENABLE_ANDROID": "true" if cfg.get("subsystem_android", True) else "false",
    "ENABLE_MACOS": "true" if cfg.get("subsystem_macos", True) else "false",
    "ENABLE_CLASSIC_MACOS": "true" if cfg.get("subsystem_classic_macos", True) else "false",
    "ENABLE_WINDOWS": "true" if cfg.get("subsystem_windows", True) else "false",
    "ENABLE_DOSBOX": "true" if cfg.get("subsystem_dosbox", True) else "false",
    "ENABLE_IOS": "true" if cfg.get("subsystem_ios", False) else "false",
    "BUNDLE_VIVALDI": "true" if cfg.get("bundle_vivaldi", False) else "false",
    "BUNDLE_DISCORD": "true" if cfg.get("bundle_discord", False) else "false",
    "BUNDLE_DOCKER_DESKTOP": "true" if cfg.get("bundle_docker_desktop", False) else "false",
    "BUNDLE_OFFICE_READING": "true" if cfg.get("bundle_office_reading", True) else "false",
}
for k, v in mapping.items():
    print(f"{k}={shlex.quote(str(v))}")
PYEOF
)"
fi

if [[ "${VALIDATE_ONLY}" == "true" ]]; then
    echo "[Pre-Flight OK] Konfigurationsdatei gültig: disk=${DISK}, mode=${INSTALL_MODE}, user=${USERNAME}, bundles(vivaldi=${BUNDLE_VIVALDI}, discord=${BUNDLE_DISCORD}, docker_desktop=${BUNDLE_DOCKER_DESKTOP}, office=${BUNDLE_OFFICE_READING})"
    exit 0
fi

if [[ "${EUID}" -ne 0 ]]; then
    echo "[FEHLER] Bitte als root ausführen: sudo kosmio-install <ziel-laufwerk>" >&2
    exit 1
fi

if [[ -z "${DISK}" || ! -b "${DISK}" ]]; then
    echo "Verwendung: sudo kosmio-install /dev/nvme0n1  oder  --config <config.json>" >&2
    lsblk -d -o NAME,SIZE,MODEL,TYPE >&2 || true
    exit 1
fi

# Harter Pre-Flight-Schutz: Live-USB-Stick & Ventoy-Medium dürfen NIEMALS formatiert werden!
if [[ "${DISK}" == /dev/mapper/ventoy* ]]; then
    echo "[Pre-Flight FEHLER] Abbruch: Ziellaufwerk ${DISK} ist ein aktives Ventoy-Live-Medium!" >&2
    exit 1
fi
for vdev in /dev/mapper/ventoy*; do
    if [[ -e "${vdev}" ]]; then
        VENTOY_SLAVES="$(lsblk -srno NAME "${vdev}" 2>/dev/null | awk '{print "/dev/"$1}' || true)"
        if echo "${VENTOY_SLAVES}" | grep -qx "${DISK}"; then
            echo "[Pre-Flight FEHLER] Abbruch: Ziellaufwerk ${DISK} trägt das aktive Ventoy-Live-Medium (${vdev})!" >&2
            exit 1
        fi
    fi
done
LIVE_BOOT_SRC="$(findmnt -no SOURCE /run/archiso/bootmnt 2>/dev/null || true)"
if [[ -n "${LIVE_BOOT_SRC}" ]]; then
    LIVE_PARENT="/dev/$(lsblk -no PKNAME "${LIVE_BOOT_SRC}" 2>/dev/null | head -n1 || true)"
    if [[ "${DISK}" == "${LIVE_BOOT_SRC}" || ( "${LIVE_PARENT}" != "/dev/" && "${DISK}" == "${LIVE_PARENT}" ) ]]; then
        echo "[Pre-Flight FEHLER] Abbruch: Ziellaufwerk ${DISK} ist das aktive Kosmio-Live-Medium (${LIVE_BOOT_SRC})!" >&2
        exit 1
    fi
fi

# Harter Pre-Flight-Schutz: Mindestgröße 20 GiB prüfen
DISK_BYTES="$(blockdev --getsize64 "${DISK}" 2>/dev/null || echo 0)"
if [[ "${DISK_BYTES}" -gt 0 && "${DISK_BYTES}" -lt 21474836480 ]]; then
    echo "[Pre-Flight FEHLER] Abbruch: Ziellaufwerk ${DISK} ist kleiner als 20 GiB (${DISK_BYTES} Bytes)!" >&2
    exit 1
fi

# Harter Pre-Flight-Schutz: UEFI-Modus prüfen
if [[ ! -d /sys/firmware/efi ]]; then
    echo "[Pre-Flight FEHLER] Abbruch: System wurde im Legacy-BIOS-Modus gestartet; Kosmio OS benötigt UEFI (GPT + systemd-boot)." >&2
    exit 1
fi

if [[ "${AUTO_CONFIRM}" != "true" ]]; then
    echo "================================================================="
    echo "  Kosmio OS Installer — Btrfs A/B Atomic Layout"
    echo "  WARNUNG: Alle Daten auf ${DISK} werden gelöscht!"
    echo "================================================================="
    read -rp "Zum Fortfahren 'KOSMIO' eingeben: " CONFIRM
    if [[ "${CONFIRM}" != "KOSMIO" ]]; then
        echo "Abgebrochen."
        exit 1
    fi
fi

if [[ "${INSTALL_MODE}" == "coexist" ]]; then
    emit_progress 5 "Koexistenz-Modus (Dual-Boot): Erkenne bestehende EFI-Partition & freien Speicherplatz auf ${DISK}..."
    # Bestehende EFI-Systempartition (ESP) suchen und NICHT formatieren (Windows/andere OS bleiben erhalten!)
    EFI_PART="$(lsblk -rpno NAME,PARTTYPE "${DISK}" | awk 'tolower($2)=="c12a7328-f81f-11d2-ba4b-00a0c93ec93b" {print $1; exit}')"
    if [[ -z "${EFI_PART}" ]]; then
        EFI_PART="$(lsblk -rpno NAME,FSTYPE "${DISK}" | awk '$2=="vfat" {print $1; exit}')"
    fi
    if [[ -z "${EFI_PART}" ]]; then
        echo "[FEHLER] Keine bestehende EFI-Systempartition auf ${DISK} gefunden – bitte freien GPT-Speicher mit ESP oder Modus 'erase' verwenden." >&2
        exit 1
    fi
    # Neuesten freien Speicherbereich am Ende der Platte für Kosmio Btrfs A/B prüfen;
    # falls kleiner als COEXIST_KOSMIO_GB, letzte NTFS-/ext4-Partition sicher verkleinern
    REQ_MIB=$(( COEXIST_KOSMIO_GB * 1024 ))
    FREE_LINE="$(parted -ms "${DISK}" unit MiB print free | awk -F: '$5=="free" {line=$0} END {print line}')"
    FREE_START="$(echo "${FREE_LINE}" | awk -F: '{gsub(/MiB/,"",$2); printf "%d", $2}')"
    FREE_SIZE="$(echo "${FREE_LINE}" | awk -F: '{gsub(/MiB/,"",$4); printf "%d", $4}')"
    if [[ -z "${FREE_SIZE}" || "${FREE_SIZE}" -lt "${REQ_MIB}" ]]; then
        LAST_PART_LINE="$(lsblk -rpno NAME,FSTYPE,SIZE -b "${DISK}" | awk '$2=="ntfs" || $2=="ext4" {line=$0} END {print line}')"
        LAST_PART_DEV="$(echo "${LAST_PART_LINE}" | awk '{print $1}')"
        LAST_PART_FS="$(echo "${LAST_PART_LINE}" | awk '{print $2}')"
        LAST_PART_BYTES="$(echo "${LAST_PART_LINE}" | awk '{print $3}')"
        if [[ -n "${LAST_PART_DEV}" && -n "${LAST_PART_BYTES}" ]]; then
            LAST_PART_MIB=$(( LAST_PART_BYTES / 1024 / 1024 ))
            NEW_PART_MIB=$(( LAST_PART_MIB - REQ_MIB - 16 ))
            if [[ "${NEW_PART_MIB}" -gt 20480 ]]; then
                emit_progress 9 "Koexistenz: Verkleinere bestehende ${LAST_PART_FS}-Partition (${LAST_PART_DEV}) sicher um ${COEXIST_KOSMIO_GB} GB..."
                umount "${LAST_PART_DEV}" 2>/dev/null || true
                PART_NUM="$(echo "${LAST_PART_DEV}" | grep -oE '[0-9]+$')"
                PART_START_MIB="$(parted -ms "${DISK}" unit MiB print | awk -F: -v n="${PART_NUM}" '$1==n {gsub(/MiB/,"",$2); printf "%d", $2}')"
                NEW_END_MIB=$(( PART_START_MIB + NEW_PART_MIB ))
                if [[ "${LAST_PART_FS}" == "ntfs" ]] && command -v ntfsresize >/dev/null 2>&1; then
                    ntfsresize -f -s "${NEW_PART_MIB}M" "${LAST_PART_DEV}"
                    parted -s "${DISK}" ---pretend-input-tty resizepart "${PART_NUM}" "${NEW_END_MIB}MiB" <<< "Yes" || parted -s "${DISK}" resizepart "${PART_NUM}" "${NEW_END_MIB}MiB"
                elif [[ "${LAST_PART_FS}" == "ext4" ]] && command -v resize2fs >/dev/null 2>&1; then
                    e2fsck -fy "${LAST_PART_DEV}" || true
                    resize2fs "${LAST_PART_DEV}" "${NEW_PART_MIB}M"
                    parted -s "${DISK}" ---pretend-input-tty resizepart "${PART_NUM}" "${NEW_END_MIB}MiB" <<< "Yes" || parted -s "${DISK}" resizepart "${PART_NUM}" "${NEW_END_MIB}MiB"
                fi
                partprobe "${DISK}" || true
                sleep 1
                FREE_LINE="$(parted -ms "${DISK}" unit MiB print free | awk -F: '$5=="free" {line=$0} END {print line}')"
                FREE_START="$(echo "${FREE_LINE}" | awk -F: '{gsub(/MiB/,"",$2); printf "%d", $2}')"
                FREE_SIZE="$(echo "${FREE_LINE}" | awk -F: '{gsub(/MiB/,"",$4); printf "%d", $4}')"
            fi
        fi
    fi
    if [[ -z "${FREE_START}" || -z "${FREE_SIZE}" || "${FREE_SIZE}" -lt 20480 ]]; then
        echo "[FEHLER] Nicht genügend freier Speicherplatz (${FREE_SIZE:-0} MiB) auf ${DISK} für Dual-Boot gefunden." >&2
        exit 1
    fi
    if [[ "${FREE_SIZE}" -gt $(( REQ_MIB + 1024 )) ]]; then
        KOSMIO_END="$(( FREE_START + REQ_MIB ))MiB"
    else
        KOSMIO_END="100%"
    fi
    parted -s "${DISK}" mkpart KOSMIO_BTRFS btrfs "${FREE_START}MiB" "${KOSMIO_END}"
    partprobe "${DISK}" || true
    sleep 1
    ROOT_PART="$(lsblk -rpno NAME,PARTLABEL "${DISK}" | awk '$2=="KOSMIO_BTRFS" {print $1; exit}')"
    if [[ -z "${ROOT_PART}" ]]; then
        ROOT_PART="$(lsblk -rpno NAME,TYPE "${DISK}" | awk '$2=="part" {p=$1} END {print p}')"
    fi
    emit_progress 15 "Behalte bestehende EFI-Partition (${EFI_PART}) bei und bereite Kosmio Btrfs-Partition (${ROOT_PART}) vor..."
else
    emit_progress 5 "Partitioniere Laufwerk ${DISK} (GPT: 1 GiB EFI + Btrfs Atomic Pool)..."
    wipefs -af "${DISK}"
    parted -s "${DISK}" mklabel gpt
    parted -s "${DISK}" mkpart ESP fat32 1MiB 1025MiB
    parted -s "${DISK}" set 1 esp on
    parted -s "${DISK}" mkpart KOSMIO_BTRFS btrfs 1025MiB 100%
    partprobe "${DISK}" || true
    sleep 1

    if [[ "${DISK}" == *nvme* || "${DISK}" == *mmcblk* || "${DISK}" == *loop* ]]; then
        EFI_PART="${DISK}p1"
        ROOT_PART="${DISK}p2"
    else
        EFI_PART="${DISK}1"
        ROOT_PART="${DISK}2"
    fi

    emit_progress 15 "Formatiere EFI-Partition (FAT32) und Btrfs-Systempartition..."
    mkfs.fat -F32 -n KOSMIO_EFI "${EFI_PART}"
fi

BTRFS_DEV="${ROOT_PART}"
LUKS_UUID=""
RECOVERY_KEY=""
TPM2_ENROLLED="false"
if [[ "${ENABLE_LUKS}" == "true" ]]; then
    emit_progress 18 "Richte LUKS2-Vollverschlüsselung (Argon2id + Recovery-Key + TPM2) ein..."
    LUKS_PASS_EFF="${LUKS_PASSPHRASE:-${PASSWORD}}"
    printf '%s' "${LUKS_PASS_EFF}" | cryptsetup luksFormat --type luks2 --pbkdf argon2id --batch-mode "${ROOT_PART}" -
    if [[ "${ENABLE_LUKS_RECOVERY_KEY}" == "true" ]]; then
        RECOVERY_KEY="$(python3 -c 'import secrets; chars="ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; print("-".join("".join(secrets.choice(chars) for _ in range(4)) for _ in range(8)))')"
        LUKS_KEY_TMP1="$(mktemp)"
        LUKS_KEY_TMP2="$(mktemp)"
        chmod 600 "${LUKS_KEY_TMP1}" "${LUKS_KEY_TMP2}"
        printf '%s' "${LUKS_PASS_EFF}" > "${LUKS_KEY_TMP1}"
        printf '%s' "${RECOVERY_KEY}" > "${LUKS_KEY_TMP2}"
        cryptsetup luksAddKey --batch-mode --key-file "${LUKS_KEY_TMP1}" "${ROOT_PART}" "${LUKS_KEY_TMP2}" || true
        rm -f "${LUKS_KEY_TMP1}" "${LUKS_KEY_TMP2}"
        echo "RECOVERY_KEY:${RECOVERY_KEY}"
    fi
    if [[ "${ENABLE_TPM2}" == "true" && -e /dev/tpmrm0 ]] && command -v systemd-cryptenroll >/dev/null 2>&1; then
        if PASSWORD="${LUKS_PASS_EFF}" systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs=7 "${ROOT_PART}"; then
            TPM2_ENROLLED="true"
        fi
    fi
    printf '%s' "${LUKS_PASS_EFF}" | cryptsetup open "${ROOT_PART}" kosmio-crypt -
    BTRFS_DEV="/dev/mapper/kosmio-crypt"
    LUKS_UUID="$(blkid -s UUID -o value "${ROOT_PART}")"
fi

mkfs.btrfs -f -L KOSMIO_SYS "${BTRFS_DEV}"

emit_progress 22 "Erstelle Btrfs A/B-Subvolumes (@root-a, @root-b, @home, @snapshots, @var-subsystems)..."
mount "${BTRFS_DEV}" /mnt
btrfs subvolume create /mnt/@root-a
btrfs subvolume create /mnt/@root-b
btrfs subvolume create /mnt/@home
btrfs subvolume create /mnt/@snapshots
btrfs subvolume create /mnt/@var-subsystems
umount /mnt

emit_progress 28 "Hänge Ziel-Layout (Slot A) ein..."
BTRFS_OPTS="noatime,compress=zstd:1,space_cache=v2"
mount -o "${BTRFS_OPTS},subvol=@root-a" "${BTRFS_DEV}" /mnt
mkdir -p /mnt/{boot,home,.snapshots,var/lib/kosmio,mnt/kosmio-btrfs-top}
mount "${EFI_PART}" /mnt/boot
mount -o "${BTRFS_OPTS},subvol=@home" "${BTRFS_DEV}" /mnt/home
mount -o "${BTRFS_OPTS},subvol=@snapshots" "${BTRFS_DEV}" /mnt/.snapshots
mount -o "${BTRFS_OPTS},subvol=@var-subsystems" "${BTRFS_DEV}" /mnt/var/lib/kosmio
mount -o "${BTRFS_OPTS},subvolid=5" "${BTRFS_DEV}" /mnt/mnt/kosmio-btrfs-top

emit_progress 32 "Kopiere Kosmio OS Systemdateien atomar nach @root-a..."
RSYNC_EXCLUDES=(
    "--exclude=/dev/*" "--exclude=/proc/*" "--exclude=/sys/*"
    "--exclude=/tmp/*" "--exclude=/run/*" "--exclude=/mnt/*"
    "--exclude=/media/*" "--exclude=/lost+found"
    "--exclude=/opt/kosmio-offline-repo/*"
)
# Systemdateien in einem Durchgang mit Live-Fortschritt (MB & MB/s) kopieren
python3 - "${RSYNC_EXCLUDES[@]}" <<'PY_RSYNC'
import os, re, subprocess, sys, time

excludes = sys.argv[1:]
# Geschätzte RootFS-Größe (ohne Offline-Repo) schnell aus df ermitteln
est_mb = 0.0
try:
    st = os.statvfs("/")
    used = (st.f_blocks - st.f_bfree) * st.f_frsize
    repo_bytes = 0
    if os.path.isdir("/opt/kosmio-offline-repo"):
        for r, _, files in os.walk("/opt/kosmio-offline-repo"):
            for fn in files:
                try:
                    repo_bytes += os.path.getsize(os.path.join(r, fn))
                except OSError:
                    pass
    est_mb = max(512.0, (used - repo_bytes) / (1024 * 1024))
except OSError:
    est_mb = 4096.0

cmd = ["rsync", "-aAX", "--info=progress2", *excludes, "/", "/mnt/"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
assert proc.stdout is not None
buf = b""
last_emit = 0.0
started = time.monotonic()
prog_re = re.compile(r"^\s*([0-9,]+)\s+(\d+)%\s+([0-9.]+)([kMG]B/s)")
while True:
    ch = proc.stdout.read(256)
    if not ch:
        break
    buf += ch
    while b"\r" in buf or b"\n" in buf:
        sep_r = buf.find(b"\r")
        sep_n = buf.find(b"\n")
        cut = min(x for x in (sep_r, sep_n) if x >= 0)
        raw_line = buf[:cut].decode("utf-8", errors="replace").strip()
        buf = buf[cut + 1:]
        m = prog_re.match(raw_line)
        now = time.monotonic()
        if m and (now - last_emit >= 0.45):
            done_bytes = int(m.group(1).replace(",", ""))
            done_mb = done_bytes / (1024 * 1024)
            rpct = int(m.group(2))
            spd_val = float(m.group(3))
            spd_unit = m.group(4)
            if spd_unit == "kB/s":
                spd_val /= 1024.0
            elif spd_unit == "GB/s":
                spd_val *= 1024.0
            overall_pct = 32 + int(min(100, rpct) * 0.28)
            tot_mb = max(est_mb, done_mb)
            print(
                f"STATS:done_mb={done_mb:.1f}:total_mb={tot_mb:.1f}:speed_mbs={spd_val:.1f}:pct={overall_pct}:phase=Systemdateien (@root-a)",
                flush=True,
            )
            last_emit = now
rc = proc.wait()
if rc != 0 and rc not in (23, 24):
    sys.exit(rc)
PY_RSYNC

# Kern-Mountpoints & Rechte sicherstellen, damit systemd/Early-Boot niemals scheitert
mkdir -p /mnt/{dev,proc,sys,tmp,run,mnt,media}
chmod 1777 /mnt/tmp

# Live-ISO-Overrides (Auto-Login, Live-Polkit-Regel, Live-Installer-Autostart) im installierten Ziel entfernen
rm -f /mnt/etc/mkinitcpio.conf.d/archiso.conf
rm -f /mnt/etc/xdg/autostart/kosmio-installer.desktop
rm -f /mnt/etc/systemd/system/multi-user.target.wants/kosmio-live-setup.service
rm -f /mnt/etc/systemd/system/kosmio-live-setup.service
rm -f /mnt/etc/polkit-1/rules.d/49-kosmio-live-installer.rules
mkdir -p /mnt/var/lib/kosmio
touch /mnt/var/lib/kosmio/.live-initialized
for gconf in /mnt/etc/greetd/cosmic-greeter.toml /mnt/etc/greetd/config.toml; do
    if [[ -f "${gconf}.kosmio-installed" ]]; then
        mv -f "${gconf}.kosmio-installed" "${gconf}"
    elif [[ -f "${gconf}" ]]; then
        sed -i '/^\[initial_session\]/,$d' "${gconf}"
    fi
done

if [[ "${COPY_OFFLINE_REPO}" == "true" && -d /opt/kosmio-offline-repo ]]; then
    emit_progress 60 "Liefere aktuelle Build-Time-Paketversionen in Ziel-Cache & lokales Offline-Repo aus..."
    mkdir -p /mnt/var/cache/pacman/pkg /mnt/opt/kosmio-offline-repo
    # Einmaliges Kopieren mit exaktem Paket- & MB-Zähler + blitzschnellem Btrfs-Reflink in den Pacman-Cache!
    python3 - <<'PY_OFFLINE'
import os, shutil, time
from pathlib import Path

src_dir = Path("/opt/kosmio-offline-repo")
dst_repo = Path("/mnt/opt/kosmio-offline-repo")
dst_cache = Path("/mnt/var/cache/pacman/pkg")
entries = sorted([p for p in src_dir.iterdir() if p.is_file()])
pkg_entries = [p for p in entries if ".pkg.tar." in p.name]
total_pkgs = len(pkg_entries)
total_bytes = sum(p.stat().st_size for p in entries)
total_mb = total_bytes / (1024 * 1024)
done_pkgs = 0
done_bytes = 0
started = time.monotonic()
last_emit = 0.0

for p in entries:
    target = dst_repo / p.name
    with p.open("rb") as src_f, target.open("wb") as dst_f:
        shutil.copyfileobj(src_f, dst_f, length=4 * 1024 * 1024)
    shutil.copystat(p, target)
    done_bytes += p.stat().st_size
    if ".pkg.tar." in p.name:
        done_pkgs += 1
    now = time.monotonic()
    if now - last_emit >= 0.35 or done_pkgs == total_pkgs:
        elapsed = max(0.05, now - started)
        done_mb = done_bytes / (1024 * 1024)
        spd = done_mb / elapsed
        frac = (done_bytes / total_bytes) if total_bytes > 0 else 1.0
        pct = 60 + int(frac * 15)
        print(
            f"STATS:done_pkgs={done_pkgs}:total_pkgs={total_pkgs}:done_mb={done_mb:.1f}:total_mb={total_mb:.1f}:speed_mbs={spd:.1f}:pct={pct}:phase=Offline-Pakete",
            flush=True,
        )
        last_emit = now
PY_OFFLINE
    # Zero-Byte Btrfs Copy-on-Write Reflink statt erneutem 6-GB-Kopiervorgang!
    find /mnt/opt/kosmio-offline-repo -maxdepth 1 -name "*.pkg.tar.*" -exec cp --reflink=auto -n -t /mnt/var/cache/pacman/pkg/ {} + || true
fi

emit_progress 76 "Konfiguriere fstab, Hostname (${HOSTNAME_VAL}), Sprache (${LOCALE_VAL}) und Tastatur (${KEYMAP_VAL})..."
genfstab -U /mnt > /mnt/etc/fstab
echo "${HOSTNAME_VAL}" > /mnt/etc/hostname
cat > /mnt/etc/locale.conf <<EOF
LANG=${LOCALE_VAL}
LC_CTYPE=${LOCALE_VAL}
EOF
cat > /mnt/etc/vconsole.conf <<EOF
KEYMAP=${KEYMAP_VAL}
FONT=eurlatgr
EOF
XKB_LAYOUT="de"
XKB_VARIANT=""
if [[ "${KEYMAP_VAL}" == "de-latin1-nodeadkeys" ]]; then
    XKB_LAYOUT="de"
    XKB_VARIANT="nodeadkeys"
elif [[ "${KEYMAP_VAL}" == us* ]]; then
    XKB_LAYOUT="us"
    XKB_VARIANT=""
fi
mkdir -p /mnt/etc/environment.d /mnt/etc/skel/.config/cosmic/com.system76.CosmicComp/v1
cat > /mnt/etc/environment.d/10-kosmio-locale.conf <<EOF
LANG=${LOCALE_VAL}
LC_CTYPE=${LOCALE_VAL}
XKB_DEFAULT_LAYOUT=${XKB_LAYOUT}
XKB_DEFAULT_MODEL=pc105
EOF
cat > /mnt/etc/skel/.config/cosmic/com.system76.CosmicComp/v1/xkb_config <<EOF
(
    rules: "",
    model: "pc105",
    layout: "${XKB_LAYOUT}",
    variant: "${XKB_VARIANT}",
    options: None,
)
EOF
arch-chroot /mnt ln -sf "/usr/share/zoneinfo/${TIMEZONE_VAL}" /etc/localtime
arch-chroot /mnt hwclock --systohc || true
if ! grep -q "^${LOCALE_VAL} UTF-8" /mnt/etc/locale.gen 2>/dev/null; then
    sed -i "s/^#${LOCALE_VAL}/${LOCALE_VAL}/" /mnt/etc/locale.gen
    arch-chroot /mnt locale-gen || true
fi

emit_progress 80 "Richte Benutzerkonto '${USERNAME}' und Subsystem-Voreinstellungen ein..."
USER_SHELL="/bin/zsh"
[[ -x /mnt/bin/zsh ]] || USER_SHELL="/bin/bash"
if ! arch-chroot /mnt id -u "${USERNAME}" &>/dev/null; then
    arch-chroot /mnt useradd -m -c "${FULLNAME}" -G wheel -s "${USER_SHELL}" "${USERNAME}"
else
    arch-chroot /mnt usermod -c "${FULLNAME}" "${USERNAME}" || true
fi
for grp in video audio optical storage libvirt kvm docker gamemode input render vboxsf; do
    if arch-chroot /mnt getent group "${grp}" &>/dev/null; then
        arch-chroot /mnt usermod -aG "${grp}" "${USERNAME}" || true
    fi
done
if [[ "${ENABLE_PROAUDIO}" == "true" ]] && arch-chroot /mnt getent group realtime &>/dev/null; then
    arch-chroot /mnt usermod -aG realtime "${USERNAME}" || true
fi
if [[ "${ENABLE_FIDO2}" == "true" ]]; then
    arch-chroot /mnt systemctl enable pcscd.socket || true
fi
arch-chroot /mnt systemctl enable avahi-daemon.service cups.socket power-profiles-daemon.service || true
arch-chroot /mnt systemctl enable firewalld.service systemd-resolved.service || true
arch-chroot /mnt ln -sf /run/systemd/resolve/stub-resolv.conf /etc/resolv.conf || true
arch-chroot /mnt systemctl enable snapper-timeline.timer snapper-cleanup.timer || true
if [[ -f /mnt/etc/snapper/configs/root ]]; then
    sed -i "s/^ALLOW_USERS=.*/ALLOW_USERS=\"${USERNAME}\"/" /mnt/etc/snapper/configs/root || true
fi
arch-chroot /mnt systemctl enable docker.service || true
if [[ -f /mnt/etc/flatpak/remotes.d/flathub.flatpakrepo ]]; then
    arch-chroot /mnt flatpak remote-add --if-not-exists flathub /etc/flatpak/remotes.d/flathub.flatpakrepo || true
fi
mkdir -p "/mnt/home/${USERNAME}/.config/cosmic/com.system76.CosmicComp/v1"
cp -f /mnt/etc/skel/.config/cosmic/com.system76.CosmicComp/v1/xkb_config "/mnt/home/${USERNAME}/.config/cosmic/com.system76.CosmicComp/v1/xkb_config"
arch-chroot /mnt chown -R "${USERNAME}:${USERNAME}" "/home/${USERNAME}/.config" || true
echo "${USERNAME}:${PASSWORD}" | arch-chroot /mnt chpasswd
echo "root:${PASSWORD}" | arch-chroot /mnt chpasswd
echo "%wheel ALL=(ALL:ALL) ALL" > /mnt/etc/sudoers.d/10-kosmio-wheel
chmod 440 /mnt/etc/sudoers.d/10-kosmio-wheel

# Live-Benutzer 'kosmio' entfernen, wenn ein eigener Benutzername angelegt wurde
if [[ "${USERNAME}" != "kosmio" ]] && arch-chroot /mnt id -u kosmio &>/dev/null; then
    arch-chroot /mnt userdel -r kosmio 2>/dev/null || true
fi

mkdir -p /mnt/etc/kosmio
cat > /mnt/etc/kosmio/subsystems.conf <<EOF
INSTALL_MODE=${INSTALL_MODE}
COEXIST_KOSMIO_GB=${COEXIST_KOSMIO_GB}
ENABLE_ANDROID=${ENABLE_ANDROID}
ENABLE_MACOS=${ENABLE_MACOS}
ENABLE_CLASSIC_MACOS=${ENABLE_CLASSIC_MACOS}
ENABLE_WINDOWS=${ENABLE_WINDOWS}
ENABLE_DOSBOX=${ENABLE_DOSBOX}
ENABLE_IOS=${ENABLE_IOS}
EOF
cat > /mnt/etc/kosmio/profiles.conf <<EOF
ENABLE_GAMING=${ENABLE_GAMING}
ENABLE_DEV=${ENABLE_DEV}
ENABLE_CREATIVE=${ENABLE_CREATIVE}
ENABLE_PROAUDIO=${ENABLE_PROAUDIO}
ENABLE_FIDO2=${ENABLE_FIDO2}
ENABLE_LOCAL_AI=${ENABLE_LOCAL_AI}
EOF
cat > /mnt/etc/kosmio/first-install-bundles.conf <<EOF
# Kosmio OS First-Install On-Demand Nachlade-Bundles (für nicht in der Slim-ISO enthaltene Pakete)
# Proprietäre EULA-Apps (vivaldi, discord, docker-desktop) werden nur auf ausdrücklichen Benutzerwunsch nachgeladen.
KOSMIO_FIRST_INSTALL_BUNDLES=${KOSMIO_FIRST_INSTALL_BUNDLES:-}
BUNDLE_VIVALDI=${BUNDLE_VIVALDI:-false}
BUNDLE_DISCORD=${BUNDLE_DISCORD:-false}
BUNDLE_DOCKER_DESKTOP=${BUNDLE_DOCKER_DESKTOP:-false}
BUNDLE_OFFICE_READING=${BUNDLE_OFFICE_READING:-true}
BUNDLE_STEAM_GAMING=${ENABLE_GAMING}
BUNDLE_CREATIVE_STUDIO=${ENABLE_CREATIVE}
BUNDLE_DEV_TOOLCHAINS=${ENABLE_DEV}
BUNDLE_PRO_AUDIO=${ENABLE_PROAUDIO}
BUNDLE_VIRT_FULL=${ENABLE_MACOS}
BUNDLE_AI_SECURITY_TOOLS=${ENABLE_LOCAL_AI}
EOF
cat > /mnt/etc/kosmio/hidpi.conf <<EOF
# Kosmio OS High-DPI Skalierung (vom Installer übernommen)
KOSMIO_HIDPI_SCALE=${DISPLAY_SCALE}
EOF
mkdir -p /mnt/etc/environment.d
cat > /mnt/etc/environment.d/70-kosmio-hidpi.conf <<EOF
KOSMIO_HIDPI_SCALE=${DISPLAY_SCALE}
QT_ENABLE_HIGHDPI_SCALING=1
QT_AUTO_SCREEN_SCALE_FACTOR=1
ELECTRON_OZONE_PLATFORM_HINT=auto
MOZ_ENABLE_WAYLAND=1
EOF

# Abgewählte Subsysteme & Workstation-Profile im Zielsystem sauber berücksichtigen
if [[ "${ENABLE_ANDROID}" != "true" ]]; then
    rm -f /mnt/etc/systemd/system/multi-user.target.wants/kosmio-waydroid-firstboot.service \
          /mnt/etc/systemd/system/graphical.target.wants/kosmio-waydroid-firstboot.service \
          /mnt/etc/systemd/system/multi-user.target.wants/waydroid-container.service
fi
REMOVE_PKGS=()
if [[ "${ENABLE_DEV}" != "true" ]]; then
    REMOVE_PKGS+=(zed code neovim rust rust-analyzer go lazygit)
fi
if [[ "${ENABLE_CREATIVE}" != "true" ]]; then
    REMOVE_PKGS+=(obs-studio gimp inkscape kdenlive audacity blender krita)
fi
if [[ "${ENABLE_GAMING}" != "true" ]]; then
    REMOVE_PKGS+=(steam lutris gamescope mangohud retroarch moonlight-qt)
fi
if [[ "${ENABLE_PROAUDIO}" != "true" ]]; then
    REMOVE_PKGS+=(ardour carla calf lsp-plugins yabridge yabridgectl)
fi
if [[ "${ENABLE_LOCAL_AI}" != "true" ]]; then
    REMOVE_PKGS+=(ollama)
fi
if [[ "${ENABLE_DOSBOX}" != "true" ]]; then
    REMOVE_PKGS+=(dosbox scummvm)
fi
if [[ "${#REMOVE_PKGS[@]}" -gt 0 ]]; then
    PRESENT_REMOVE=()
    for p in "${REMOVE_PKGS[@]}"; do
        if arch-chroot /mnt pacman -Qq "$p" &>/dev/null; then
            PRESENT_REMOVE+=("$p")
        fi
    done
    if [[ "${#PRESENT_REMOVE[@]}" -gt 0 ]]; then
        arch-chroot /mnt pacman -Rns --noconfirm "${PRESENT_REMOVE[@]}" || true
    fi
fi

# Snapper-Konfiguration für Btrfs-Zeitreise (@snapshots) im Zielsystem anlegen
if arch-chroot /mnt command -v snapper >/dev/null 2>&1 && [[ ! -f /mnt/etc/snapper/configs/root ]]; then
    umount /mnt/.snapshots 2>/dev/null || true
    rmdir /mnt/.snapshots 2>/dev/null || true
    arch-chroot /mnt snapper --no-dbus -c root create-config / || true
    btrfs subvolume delete /mnt/.snapshots 2>/dev/null || true
    mkdir -p /mnt/.snapshots
    mount -o "${BTRFS_OPTS},subvol=@snapshots" "${BTRFS_DEV}" /mnt/.snapshots || true
    chmod 750 /mnt/.snapshots || true
fi

if command -v os-prober >/dev/null 2>&1; then
    os-prober > /mnt/etc/kosmio/dualboot-os.txt 2>/dev/null || true
fi

emit_progress 86 "Kopiere Linux-Kernel (vmlinuz-linux) auf die EFI-Partition & konfiguriere systemd-boot..."
# Archiso entfernt /boot/vmlinuz-linux aus dem Live-Rootfs -> zuverlässig aus /usr/lib/modules/*/vmlinuz oder bootmnt kopieren!
KVER="$(find /mnt/usr/lib/modules -mindepth 2 -maxdepth 2 -name vmlinuz -printf '%h\n' 2>/dev/null | head -n1 | xargs -r basename || true)"
if [[ -z "${KVER}" ]]; then
    KVER="$(ls -1 /mnt/usr/lib/modules 2>/dev/null | head -n1 || true)"
fi
if [[ ! -s /mnt/boot/vmlinuz-linux ]]; then
    if [[ -n "${KVER}" && -f "/mnt/usr/lib/modules/${KVER}/vmlinuz" ]]; then
        cp -f "/mnt/usr/lib/modules/${KVER}/vmlinuz" /mnt/boot/vmlinuz-linux
    elif [[ -f /run/archiso/bootmnt/kosmio/boot/x86_64/vmlinuz-linux ]]; then
        cp -f /run/archiso/bootmnt/kosmio/boot/x86_64/vmlinuz-linux /mnt/boot/vmlinuz-linux
    elif [[ -f /boot/vmlinuz-linux ]]; then
        cp -f /boot/vmlinuz-linux /mnt/boot/vmlinuz-linux
    fi
fi
if [[ ! -s /mnt/boot/vmlinuz-linux ]]; then
    echo "[FEHLER] Konnte vmlinuz-linux nicht nach /mnt/boot/vmlinuz-linux kopieren!" >&2
    exit 1
fi

ROOT_UUID="$(blkid -p -s UUID -o value "${BTRFS_DEV}" 2>/dev/null || blkid -s UUID -o value "${BTRFS_DEV}" || true)"
if [[ -z "${ROOT_UUID}" ]]; then
    echo "[FEHLER] Konnte Btrfs-UUID für ${BTRFS_DEV} nicht ermitteln — Abbruch zum Schutz vor unbootbarem System!" >&2
    exit 1
fi
if [[ "${ENABLE_LUKS}" == "true" && -n "${LUKS_UUID}" ]]; then
    if [[ "${TPM2_ENROLLED}" == "true" ]]; then
        ROOT_KERNEL_OPTS="rd.luks.name=${LUKS_UUID}=kosmio-crypt rd.luks.options=${LUKS_UUID}=discard,tpm2-device=auto root=/dev/mapper/kosmio-crypt"
    else
        ROOT_KERNEL_OPTS="rd.luks.name=${LUKS_UUID}=kosmio-crypt rd.luks.options=${LUKS_UUID}=discard root=/dev/mapper/kosmio-crypt"
    fi
    # mkinitcpio mit systemd + plymouth + sd-encrypt (grafischer LUKS2-Prompt + TPM2 Auto-Unlock)
    if [[ -f /mnt/etc/mkinitcpio.conf ]]; then
        sed -i 's/^HOOKS=.*/HOOKS=(base systemd autodetect microcode modconf kms keyboard sd-vconsole plymouth block sd-encrypt filesystems fsck)/' /mnt/etc/mkinitcpio.conf
    fi
    cat > /mnt/root/kosmio-luks-recovery.txt <<REC_EOF
Kosmio OS LUKS2 Recovery Key (sicher aufbewahren!)
Partition UUID: ${LUKS_UUID}
Recovery Key:   ${RECOVERY_KEY}
TPM2 Auto-Unlock: ${TPM2_ENROLLED}
REC_EOF
    chmod 600 /mnt/root/kosmio-luks-recovery.txt
else
    ROOT_KERNEL_OPTS="root=UUID=${ROOT_UUID}"
fi

emit_progress 89 "Installiere Bootloader (systemd-boot UEFI / Syslinux BIOS), Plymouth & initramfs..."
if [[ -d /sys/firmware/efi ]]; then
    arch-chroot /mnt bootctl install --esp-path=/boot || arch-chroot /mnt bootctl install --esp-path=/boot --no-variables
    if [[ ! -s /mnt/boot/EFI/systemd/systemd-bootx64.efi && ! -s /mnt/boot/EFI/BOOT/BOOTX64.EFI ]]; then
        echo "[FEHLER] UEFI-Bootloader (systemd-bootx64.efi / BOOTX64.EFI) fehlt auf /mnt/boot!" >&2
        exit 1
    fi
else
    arch-chroot /mnt bootctl install --esp-path=/boot --no-variables || true
fi
mkdir -p /mnt/boot/loader/entries
cat > /mnt/boot/loader/loader.conf <<'EOF'
default kosmio-slot-a*.conf
timeout 5
console-mode keep
editor yes
auto-entries 1
EOF

# Freien Speicher auf /mnt/boot (ESP) prüfen: Bei engen Windows-Dual-Boot-ESPs (<260 MiB) kein 110 MiB Fallback-Image erzwingen (verhindert ENOSPC / korruptes initramfs!)
ESP_FREE_MIB="$(df -m --output=avail /mnt/boot 2>/dev/null | tail -n1 | tr -dc '0-9' || echo 512)"
[[ -n "${ESP_FREE_MIB}" ]] || ESP_FREE_MIB=512
FALLBACK_INITRD="/initramfs-linux-fallback.img"
mkdir -p /mnt/etc/mkinitcpio.d
if (( ESP_FREE_MIB >= 260 )); then
    cat > /mnt/etc/mkinitcpio.d/linux.preset <<'EOF'
# Kosmio OS mkinitcpio preset for installed Arch Mainline kernel
ALL_kver="/boot/vmlinuz-linux"
PRESETS=('default' 'fallback')
default_image="/boot/initramfs-linux.img"
fallback_image="/boot/initramfs-linux-fallback.img"
fallback_options="-S autodetect"
EOF
else
    FALLBACK_INITRD="/initramfs-linux.img"
    cat > /mnt/etc/mkinitcpio.d/linux.preset <<'EOF'
# Kosmio OS mkinitcpio preset (kompakte Dual-Boot-ESP <260 MiB -> nur default)
ALL_kver="/boot/vmlinuz-linux"
PRESETS=('default')
default_image="/boot/initramfs-linux.img"
EOF
fi

NVIDIA_KMS_OPTS=""
if [[ "${ENABLE_NVIDIA_KMS}" == "true" ]]; then
    NVIDIA_KMS_OPTS=" nvidia_drm.modeset=1 nvidia_drm.fbdev=1"
fi
cat > /mnt/boot/loader/entries/kosmio-slot-a+3.conf <<EOF
title   Kosmio OS (Slot A - Aktiv)
linux   /vmlinuz-linux
initrd  /initramfs-linux.img
options ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw quiet splash plymouth.ignore-serial-consoles lsm=landlock,lockdown,yama,integrity,apparmor,bpf${NVIDIA_KMS_OPTS}
EOF
cat > /mnt/boot/loader/entries/kosmio-slot-a-fallback.conf <<EOF
title   Kosmio OS (Slot A - Fallback / Diagnose)
linux   /vmlinuz-linux
initrd  ${FALLBACK_INITRD}
options ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw loglevel=5 systemd.show_status=true lsm=landlock,lockdown,yama,integrity,apparmor,bpf
EOF
cat > /mnt/boot/loader/entries/kosmio-rescue.conf <<EOF
title   Kosmio OS — Notfall- & Diagnose-Modus (Rescue)
linux   /vmlinuz-linux
initrd  ${FALLBACK_INITRD}
options ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw kosmio.rescue=1 loglevel=5 systemd.show_status=true lsm=landlock,lockdown,yama,integrity,apparmor,bpf
EOF
cat > /mnt/boot/loader/entries/kosmio-safe-graphics.conf <<EOF
title   Kosmio OS — Abgesicherter Grafikmodus (Safe Graphics / nomodeset)
linux   /vmlinuz-linux
initrd  ${FALLBACK_INITRD}
options ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw nomodeset systemd.unit=graphical.target loglevel=5 lsm=landlock,lockdown,yama,integrity,apparmor,bpf
EOF

# Legacy-BIOS-Bootloader (Syslinux auf FAT32-ESP + GPT-MBR), falls die Installation im BIOS-Modus gestartet wurde
if [[ ! -d /sys/firmware/efi ]] && command -v syslinux >/dev/null 2>&1; then
    mkdir -p /mnt/boot/syslinux
    cp -f /mnt/usr/lib/syslinux/bios/*.c32 /mnt/boot/syslinux/ 2>/dev/null || true
    cat > /mnt/boot/syslinux/syslinux.cfg <<EOF
DEFAULT kosmio
TIMEOUT 50
PROMPT 0

LABEL kosmio
    MENU LABEL Kosmio OS (Slot A - BIOS)
    LINUX /vmlinuz-linux
    INITRD /initramfs-linux.img
    APPEND ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw quiet splash plymouth.ignore-serial-consoles lsm=landlock,lockdown,yama,integrity,apparmor,bpf${NVIDIA_KMS_OPTS}

LABEL kosmio-fallback
    MENU LABEL Kosmio OS (Slot A - Diagnose)
    LINUX /vmlinuz-linux
    INITRD ${FALLBACK_INITRD}
    APPEND ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw loglevel=5 systemd.show_status=true lsm=landlock,lockdown,yama,integrity,apparmor,bpf

LABEL kosmio-rescue
    MENU LABEL Kosmio OS — Notfall- & Diagnose-Modus (Rescue)
    LINUX /vmlinuz-linux
    INITRD ${FALLBACK_INITRD}
    APPEND ${ROOT_KERNEL_OPTS} rootflags=subvol=@root-a rw kosmio.rescue=1 loglevel=5 systemd.show_status=true lsm=landlock,lockdown,yama,integrity,apparmor,bpf
EOF
    EFI_PART_NUM="$(echo "${EFI_PART}" | grep -oE '[0-9]+$' || echo 1)"
    parted -s "${DISK}" set "${EFI_PART_NUM}" legacy_boot on || true
    if [[ -f /mnt/usr/lib/syslinux/bios/gptmbr.bin ]]; then
        dd bs=440 count=1 conv=notrunc if=/mnt/usr/lib/syslinux/bios/gptmbr.bin of="${DISK}" || true
    fi
fi

# Schnelles, übersichtliches Zielsystem-pacman.conf (ParallelDownloads = 8, Color, VerbosePkgLists, [multilib])
if [[ -f /mnt/etc/pacman.conf ]]; then
    sed -i 's/^#Color/Color/' /mnt/etc/pacman.conf
    sed -i 's/^#VerbosePkgLists/VerbosePkgLists/' /mnt/etc/pacman.conf
    if grep -qE '^#?ParallelDownloads' /mnt/etc/pacman.conf; then
        sed -i 's/^#\?ParallelDownloads.*/ParallelDownloads = 8/' /mnt/etc/pacman.conf
    else
        sed -i '/^\[options\]/a ParallelDownloads = 8' /mnt/etc/pacman.conf
    fi
    sed -i '/^#\[multilib\]/,+1 s/^#//' /mnt/etc/pacman.conf
fi

# Praxisnahe PAM-Faillock-Defaults (6 Fehlversuche, 120 s Sperrzeit)
mkdir -p /mnt/etc/security
cat > /mnt/etc/security/faillock.conf <<'EOF'
# Kosmio OS PAM Faillock Defaults
deny = 6
fail_interval = 900
unlock_time = 120
audit
EOF

# Dual-Boot Windows-Uhrzeit-Schutz (verhindert 1-2h Zeitsprung zwischen Windows & Linux) + Fast-Startup-Prüfung
WINDOWS_FOUND="false"
if [[ "${INSTALL_MODE}" == "coexist" ]]; then
    WINDOWS_FOUND="true"
elif command -v os-prober >/dev/null 2>&1 && os-prober 2>/dev/null | grep -qi windows; then
    WINDOWS_FOUND="true"
fi
if [[ "${WINDOWS_FOUND}" == "true" && "${DUALBOOT_LOCAL_RTC}" == "true" ]]; then
    printf '0.0 0 0.0\n0\nLOCAL\n' > /mnt/etc/adjtime
    arch-chroot /mnt timedatectl set-local-rtc 1 2>/dev/null || true
    echo "[Dual-Boot] Windows erkannt -> Hardware-Uhr (RTC) synchron auf Lokalzeit konfiguriert."
fi
if [[ "${WINDOWS_FOUND}" == "true" ]] && command -v lsblk >/dev/null 2>&1; then
    for ntfs_dev in $(lsblk -rpno NAME,FSTYPE 2>/dev/null | awk '$2=="ntfs" {print $1}'); do
        TMP_NTFS_MNT="$(mktemp -d)"
        if mount -o ro,noload "${ntfs_dev}" "${TMP_NTFS_MNT}" 2>/dev/null; then
            if [[ -f "${TMP_NTFS_MNT}/hiberfil.sys" ]]; then
                echo "[Dual-Boot WARNUNG] Windows Schnellstart (hiberfil.sys) auf ${ntfs_dev} aktiv — bitte in Windows 'powercfg /h off' ausführen, um Schreibzugriff freizugeben."
            fi
            umount "${TMP_NTFS_MNT}" 2>/dev/null || true
        fi
        rmdir "${TMP_NTFS_MNT}" 2>/dev/null || true
    done
fi

# SSD-TRIM, monatlicher Btrfs-Scrub (nur Netzbetrieb), paccache-Volllaufschutz & Btrfs nodatacow für VM-Images
mkdir -p /mnt/var/lib/libvirt/images
if command -v chattr >/dev/null 2>&1; then
    chattr +C /mnt/var/lib/libvirt/images 2>/dev/null || true
fi
arch-chroot /mnt systemctl enable fstrim.timer 2>/dev/null || true
arch-chroot /mnt systemctl enable btrfs-scrub@-.timer 2>/dev/null || true
arch-chroot /mnt systemctl enable kosmio-storage-guard.timer 2>/dev/null || true

# NVIDIA-Wayland-Suspend/Resume-Dienste automatisch aktivieren, sobald NVIDIA-Treiber/GPU vorhanden ist
if [[ "${ENABLE_NVIDIA_KMS}" == "true" ]] || [[ -f /mnt/usr/lib/systemd/system/nvidia-suspend.service ]]; then
    arch-chroot /mnt systemctl enable nvidia-suspend.service nvidia-hibernate.service nvidia-resume.service 2>/dev/null || true
fi

# Multithread-zstd (-T0 -3) im Zielsystem erzwingen (10x schnelleres mkinitcpio auf Mehrkern-CPUs!)
if [[ -f /mnt/etc/mkinitcpio.conf ]]; then
    sed -i 's/^COMPRESSION_OPTIONS=.*/COMPRESSION_OPTIONS=(-T0 -3)/' /mnt/etc/mkinitcpio.conf
fi
arch-chroot /mnt /usr/local/bin/kosmio-bootscreen-sync --system --no-mkinitcpio || true
if [[ "${#REMOVE_PKGS[@]}" -gt 0 ]]; then
    arch-chroot /mnt /usr/local/bin/kosmio-notices --quiet || true
fi
emit_progress 91 "Baue Multithread-initramfs (zstd -T0) für Standard & Fallback..."
if ! arch-chroot /mnt mkinitcpio -P; then
    if [[ -n "${KVER}" ]]; then
        arch-chroot /mnt mkinitcpio -k "${KVER}" -g /boot/initramfs-linux.img
    fi
fi
if [[ ! -s /mnt/boot/initramfs-linux.img ]]; then
    echo "[FEHLER] initramfs-linux.img konnte auf /mnt/boot nicht erzeugt werden!" >&2
    exit 1
fi
if (( ESP_FREE_MIB >= 260 )) && [[ ! -s /mnt/boot/initramfs-linux-fallback.img ]]; then
    cp -f /mnt/boot/initramfs-linux.img /mnt/boot/initramfs-linux-fallback.img
fi
if [[ ! -d /sys/firmware/efi ]] && command -v syslinux >/dev/null 2>&1; then
    # syslinux --install benötigt ausgehängte FAT32-Partition -> direkt nach umount /mnt/boot ausführen
    NEED_SYSLINUX_INSTALL="true"
else
    NEED_SYSLINUX_INSTALL="false"
fi

if [[ "${ENABLE_SECURE_BOOT}" == "true" ]]; then
    emit_progress 95 "Konfiguriere UEFI Secure Boot (sbctl Schlüssel, Kernel/Bootloader-Signierung & MOK)..."
    mkdir -p /mnt/boot/EFI/kosmio
    if [[ -f /usr/share/kosmio/secureboot/KosmioOS-SecureBoot.cer ]]; then
        cp /usr/share/kosmio/secureboot/KosmioOS-SecureBoot.cer /mnt/boot/EFI/kosmio/
    fi
    arch-chroot /mnt /usr/local/bin/kosmio-secureboot sign-all || true
    # Im UEFI Setup Mode automatisch inkl. Microsoft-OEM-Keys einschreiben
    if [[ -d /sys/firmware/efi ]]; then
        arch-chroot /mnt sbctl enroll-keys --microsoft || true
    fi
fi

emit_progress 98 "Synchronisiere Dateisysteme & hänge Ziel-Partitionen sauber aus..."
sync
umount -R /mnt || umount -Rl /mnt || true
if [[ "${NEED_SYSLINUX_INSTALL:-false}" == "true" ]] && command -v syslinux >/dev/null 2>&1; then
    syslinux --directory /syslinux --install "${EFI_PART}" || true
fi
if [[ "${ENABLE_LUKS}" == "true" ]]; then
    cryptsetup close kosmio-crypt 2>/dev/null || true
fi

emit_progress 100 "Kosmio OS wurde erfolgreich in Btrfs Slot A (UEFI Secure Boot bereit) installiert!"

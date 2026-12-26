# Kosmio OS — 3-Runden Boot-Blocker Audit & Debrief (`2026.25.1` „Korvo“)

**Stand:** 2026-12-20 • **Ziel-Release:** `Kosmio OS 2026.25.1` (Codename *„Korvo“* / Rabe)  
**Umfang:** Komplette Boot-Kette über Live-ISO (UEFI/BIOS), installiertes Zielsystem (UEFI/Secure Boot/BIOS/LUKS2+TPM2/Dual-Boot), `mkinitcpio`, `Plymouth`, `systemd`-Unit-Graph, `greetd`/`cosmic-greeter`, `kosmio-install.sh`, `kosmio_virt.py`, `kosmio_upgrade.py`, `kosmio_rescue.py` & `docker/build-iso.sh`.

---

## Durchgang 1 — Statische Boot-Ketten-Inspektion (7 kritische Befunde)

| # | Komponente | Gefundener Boot-Blocker | Risiko | Fix |
|---|---|---|---|---|
| 1 | `tools/kosmio-virt/kosmio_virt.py` | **VMware/VBox/Hyper-V Greeter-Blackscreen nach Installation:** `greetd` (`default_session`) startet `cosmic-comp /usr/bin/cosmic-greeter` ohne Login-Shell (im Gegensatz zum Live-Auto-Login), sodass `/etc/profile.d/kosmio-vm-graphics.sh` & `/etc/environment.d/*.conf` von PAM ignoriert wurden. | **Hoch** (Schwarzer Bildschirm / Hänger nach Login-Boot in VMs) | `sync_etc_environment()` spiegelt `ICED_BACKEND=tiny-skia`, `WGPU_BACKEND=gl`, `WLR_NO_HARDWARE_CURSORS=1` sauber in einen gemarkten Block in `/etc/environment` (für PAM/`greetd`) und entfernt ihn auf Bare Metal automatisch wieder. |
| 2 | `installer/kosmio-install.sh` | **LUKS2 + TPM2 90-Sekunden-Stall ohne vTPM:** `rd.luks.options=...tpm2-device=auto` wurde auch dann in die Kernel-Cmdline geschrieben, wenn gar kein `/dev/tpmrm0` existierte bzw. `systemd-cryptenroll` gar nicht gelaufen war. | **Hoch** (Boot-Verzögerung / `dev-tpmrm0.device`-Timeout) | Expliziter `TPM2_ENROLLED`-Status: `tpm2-device=auto` wird nur geschrieben, wenn `systemd-cryptenroll` tatsächlich mit Exit-Code `0` auf vorhandenem `/dev/tpmrm0` erfolgreich war. |
| 3 | `installer/kosmio-install.sh` | **Dual-Boot 100-MiB-Windows-ESP `ENOSPC` / korruptes Initramfs:** Auf Windows-Dual-Boot-PCs mit 100 MiB EFI-Partition füllten `vmlinuz-linux` + `initramfs-linux.img` + 110 MiB `initramfs-linux-fallback.img` die ESP komplett → `ENOSPC` & Kernel-Panic beim Boot. | **Kritisch** (Unbootbares Dual-Boot-System) | Freier Speicher auf `/mnt/boot` (`ESP_FREE_MIB`) wird vor `mkinitcpio` geprüft: bei `< 260 MiB` wird nur `PRESETS=('default')` erzeugt und der Diagnose-Eintrag nutzt `/initramfs-linux.img` mit `loglevel=5 systemd.show_status=true`. |
| 4 | `installer/kosmio-install.sh` | **`bootctl install` Abbruch auf Legacy-BIOS oder read-only UEFI-NVRAM + fehlender BIOS-Bootloader:** `bootctl install` schlug bei fehlendem/gesperrtem `efivarfs` mit `set -e` ab; im BIOS-Modus fehlte jeglicher Bootloader auf der Zieldisk. | **Kritisch** (Install-Abbruch / kein BIOS-Boot) | `bootctl install --esp-path=/boot \|\| bootctl install --esp-path=/boot --no-variables`; bei Legacy-BIOS (`! -d /sys/firmware/efi`) zusätzlich vollwertiger `syslinux`-Install auf FAT32-ESP + `gptmbr.bin` + `/boot/syslinux/syslinux.cfg`. |
| 5 | `installer/kosmio-install.sh` | **`useradd -G` Abbruch bei fehlenden optionalen Gruppen & fehlende `input`/`render`-Rechte:** Fehlt z. B. `gamemode` oder `libvirt` (Slim-Edition / Profil abgewählt), bricht `useradd` mit Exit 6 ab; zudem fehlten `input` & `render` für Wayland/DRM. | **Hoch** (Install-Abbruch / fehlender GPU-Zugriff) | Anlage erst mit `-G wheel` (Shell-Fallback `/bin/zsh` → `/bin/bash`), danach gezieltes `usermod -aG` pro per `getent group` verifizierter Gruppe inkl. `input` und `render`. |
| 6 | `archiso/syslinux/archiso_tail.cfg` | **Defekter Memtest86+-Pfad im BIOS-Menü:** `LINUX /boot/memtest86+/memtest` statt `/%INSTALL_DIR%/boot/memtest86+/memtest`. | **Mittel** (`File not found` im BIOS-Menü) | Korrigiert auf `LINUX /%INSTALL_DIR%/boot/memtest86+/memtest`. |
| 7 | `archiso/airootfs/etc/mkinitcpio.conf.d/archiso.conf` & `dev-binderfs.mount` & `NetworkManager-wait-online.service` | Single-Thread `zstd -9` in `archiso.conf`, Race Condition in `dev-binderfs.mount` (fehlte `After=systemd-modules-load.service`) sowie 30–60 s Offline-Boot-Stall durch aktives `NetworkManager-wait-online.service`. | **Mittel–Hoch** (30–60 s Boot-Hänger offline) | `archiso.conf` auf `(-T0 -3)`, `dev-binderfs.mount` mit `After=systemd-modules-load.service`, `NetworkManager-wait-online.service` im ISO & Zielsystem maskiert. |

---

## Durchgang 2 — End-to-End-Bootpfad-Audit (A/B-Upgrade, Live-Rescue & Ziel-RootFS, 3 Befunde)

| # | Komponente | Gefundener Boot-Blocker | Risiko | Fix |
|---|---|---|---|---|
| 8 | `tools/kosmio-upgrade/kosmio_upgrade.py` | **Slot-B-Upgrade bootet nicht & `/etc/fstab` bleibt auf `@root-a`:** Nach A/B-Upgrade auf Slot B zeigte `loader.conf` weiterhin auf `kosmio-slot-a*.conf` und `/etc/fstab` im geklonten `@root-b` enthielt noch `subvol=/@root-a`. | **Kritisch** (A/B-Upgrade wird beim Reboot ignoriert / Remount-Konflikt) | `sync_target_release_files()` schreibt `subvol=/@root-a` ↔ `subvol=/@root-b` im Ziel-`/etc/fstab` um; `execute_atomic_upgrade()` aktiviert den neuen Slot per `bootctl set-default` und aktualisiert `loader.conf`. |
| 9 | `tools/kosmio-rescue/kosmio_rescue.py` | **Live-ISO Boot-Repair scheitert auf LUKS2-Partitionen:** `mount -o subvol=@root-a <luks-part> /mnt/rescue` wurde direkt ohne `cryptsetup open` ausgeführt. | **Hoch** (Boot-Repair schlägt bei verschlüsselten Systemen immer fehl) | Automatische LUKS2-Erkennung → `cryptsetup open <root> kosmio-rescue-crypt`, Reparatur auf `/dev/mapper/kosmio-rescue-crypt` (`bootctl install --esp-path=/boot --no-variables`, `mkinitcpio -P`, `kosmio-secureboot sign-all`), sauberes `cryptsetup close`. |
| 10 | `installer/kosmio-install.sh` | **Fehlende Kern-Mountpoints / übrig gebliebener Live-Setup-Service:** Nach `rsync` wurden `/mnt/{dev,proc,sys,tmp,run}` nicht explizit angelegt (`chmod 1777 /mnt/tmp`) und die Unit-Datei `/mnt/etc/systemd/system/kosmio-live-setup.service` lag noch im Zielsystem. | **Mittel** (Early-Boot-Mount-/Tmp-Fehler) | Explizites `mkdir -p /mnt/{dev,proc,sys,tmp,run,mnt,media} && chmod 1777 /mnt/tmp` sowie vollständiges Entfernen von `kosmio-live-setup.service` + `.live-initialized`-Marker. |

---

## Durchgang 3 — Zeilenweiser Verifikations-Re-Audit (3 finale Härtungs-Befunde)

| # | Komponente | Gefundener Boot-Blocker | Risiko | Fix |
|---|---|---|---|---|
| 11 | `installer/kosmio-install.sh` | **Legacy-BIOS `legacy_boot`-Flag fest auf Partition 1:** Im Dual-Boot-Koexistenz-Modus liegt die ESP ggf. auf Partition 2+, sodass `set 1 legacy_boot on` die falsche Partition markierte. | **Mittel** (BIOS-Boot auf Dual-Boot-Disk) | Dynamische Partitionsnummer `EFI_PART_NUM` aus `${EFI_PART}` extrahiert. |
| 12 | `installer/kosmio-install.sh` | **Keine Abschlussprüfung auf geschriebenes UEFI-Bootloader-Binary:** Installer konnte 100 % melden, selbst wenn weder `systemd-bootx64.efi` noch `BOOTX64.EFI` auf `/mnt/boot` lag. | **Hoch** (Stiller Boot-Ausfall nach Installation) | Harter Check `[[ ! -s /mnt/boot/EFI/systemd/systemd-bootx64.efi && ! -s /mnt/boot/EFI/BOOT/BOOTX64.EFI ]]` mit Abbruch und Fehlermeldung. |
| 13 | `installer/kosmio-install.sh` | **Stale `blkid`-Cache / leere `ROOT_UUID` möglich:** `blkid -s UUID` ohne `-p` konnte direkt nach `mkfs.btrfs` eine leere UUID liefern → `root=UUID=` Kernel-Panic. | **Kritisch** (Instant Kernel-Panic beim ersten Boot) | `blkid -p -s UUID -o value` + Fallback + harter Abbruch-Guard, falls `ROOT_UUID` leer ist. |

---

## Bereits unmittelbar zuvor behoben (`2026.25.0`, mitgeprüft in Durchgang 1–3)
- **30-Minuten Plymouth-LUKS2-Hänger (`kosmio-animal.script`):** `display_password_callback()` setzt jetzt explizit `SetOpacity(1)` für Prompt, Eingabefeld (`[ * * * ]`) und deutschen Hinweis; `10-kosmio-plymouth-vm.conf` ergänzt um `Conflicts=plymouth-quit-wait.service`.
- **10-Minuten-Post-Install (`mkinitcpio.conf` & `kosmio-install.sh`):** Multithread `zstd -T0 -3`, Btrfs `compress=zstd:1`, Zero-Byte-Reflink (`cp --reflink=auto`) statt 3× 6 GB Paket-Kopie, lokales `flathub.flatpakrepo`.

## Verifikation (`2026.25.1` „Korvo“)
- **`tests/test_kosmio_suite.py` (`python -W error`):** **41/41 Tests OK** (inkl. neuem `test_41_boot_audit_3pass_fixes`), **0 Warnings**.
- **Alle 3 Audit-Suiten (`deep_audit_3pass.py`, `wiring_audit.py`, `full_audit.py`):** **0 Errors, 0 Warnings** (369 eindeutige Arch-Pakete, 437 Third-Party Notices).

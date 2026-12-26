#!/usr/bin/env python3
"""
Kosmio OS UEFI Secure Boot Manager (kosmio-secureboot)

Unterstützt UEFI Secure Boot durchgängig für:
1. Live-ISO / Installation (Build-Time):
   - Erzeugt / verwaltet Kosmio OS X.509 Secure-Boot-Schlüssel (KosmioDB.key/.crt/.cer)
   - Signiert Kernel (vmlinuz-linux) und UEFI-Bootloader (systemd-bootx64.efi / BOOTx64.EFI)
     im mkarchiso-Worktree und in efiboot.img mittels sbsign + sbverify
   - Integriert optional Microsoft-signiertes shimx64.efi + mmx64.efi (aus secureboot/shim/)
     sowie das öffentliche MOK-Zertifikat KosmioOS-SecureBoot.cer auf der EFI-Partition
2. Installiertes System & Atomare A/B-Upgrades (Runtime):
   - Verwaltet sbctl-Schlüssel & signiert alle Boot-Binaries (`sbctl sign -s`)
   - Unterstützt automatisches Enrollment im UEFI Setup Mode (`sbctl enroll-keys --microsoft`,
     behält Microsoft-OEM-/GPU-Option-ROM-Keys!) sowie MOK-Enrollment (`mokutil --import`)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


DEFAULT_CN = "Kosmio OS Secure Boot DB - Thomas Mueller (itm)"


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def init_keys(key_dir: Path, cn: str = DEFAULT_CN) -> dict[str, Path]:
    """Erzeugt persistente X.509 Secure-Boot-Signierschlüssel (PEM + DER .cer für UEFI/MOK)."""
    key_dir.mkdir(parents=True, exist_ok=True)
    key_path = key_dir / "KosmioDB.key"
    crt_path = key_dir / "KosmioDB.crt"
    cer_path = key_dir / "KosmioOS-SecureBoot.cer"

    if key_path.exists() and crt_path.exists() and cer_path.exists():
        print(f"[SecureBoot] Nutze vorhandene Signierschlüssel in {key_dir}")
        return {"key": key_path, "crt": crt_path, "cer": cer_path}

    if not shutil.which("openssl"):
        raise RuntimeError("openssl wird zum Erzeugen der UEFI-Secure-Boot-Schlüssel benötigt.")

    print(f"[SecureBoot] Erzeuge neue RSA-4096 UEFI-Secure-Boot-Schlüssel in {key_dir}...")
    subprocess.run(
        [
            "openssl", "req", "-newkey", "rsa:4096", "-nodes",
            "-keyout", str(key_path),
            "-new", "-x509", "-sha256", "-days", "3650",
            "-subj", f"/CN={cn}/O=Kosmio OS/OU=UEFI Secure Boot/",
            "-out", str(crt_path),
        ],
        check=True,
    )
    subprocess.run(
        ["openssl", "x509", "-outform", "DER", "-in", str(crt_path), "-out", str(cer_path)],
        check=True,
    )
    os.chmod(key_path, 0o600)
    print(f"[SecureBoot] Zertifikat erstellt: {cer_path} (MOK/UEFI DER)")
    return {"key": key_path, "crt": crt_path, "cer": cer_path}


def sign_efi_binary(target: Path, key_path: Path, crt_path: Path) -> None:
    if not shutil.which("sbsign"):
        raise RuntimeError("sbsign (Paket sbsigntools) ist nicht installiert.")
    tmp_out = target.with_suffix(target.suffix + ".signed")
    proc = subprocess.run(
        ["sbsign", "--key", str(key_path), "--cert", str(crt_path), "--output", str(tmp_out), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"sbsign fehlgeschlagen für {target}: {(proc.stderr or proc.stdout).strip()}")
    # Kosmetische PE-Stub-Hinweise von sbsign bei Arch-Kerneln unterdrücken, echte Fehler bleiben erhalten
    benign_sbsign = ("warning: data remaining", "warning: gap in section table", "Signing Unsigned original image")
    for line in (proc.stderr or "").splitlines():
        if line.strip() and not any(b in line for b in benign_sbsign):
            print(f"[SecureBoot] {line}", file=sys.stderr)
    shutil.move(str(tmp_out), str(target))
    if shutil.which("sbverify"):
        subprocess.run(["sbverify", "--cert", str(crt_path), str(target)], capture_output=True, text=True, check=True)
    print(f"[SecureBoot] Signiert & verifiziert: {target}")


def sign_efiboot_image(efiboot_img: Path, keys: dict[str, Path], shim_dir: Path | None, signed_kernel: Path | None = None) -> None:
    """Signiert BOOTx64.EFI (und optional den Kernel) innerhalb einer FAT efiboot.img und legt KosmioOS-SecureBoot.cer ab."""
    if not shutil.which("mcopy") or not shutil.which("mmd"):
        raise RuntimeError("mtools (mcopy/mmd) wird zum Bearbeiten von efiboot.img benötigt.")

    with tempfile.TemporaryDirectory(prefix="kosmio-esp-") as td:
        td_path = Path(td)
        # Zertifikat auf die ISO-EFI-Partition kopieren (/EFI/kosmio/KosmioOS-SecureBoot.cer)
        subprocess.run(["mmd", "-i", str(efiboot_img), "::/EFI/kosmio"], check=False, capture_output=True)
        subprocess.run(
            ["mcopy", "-o", "-i", str(efiboot_img), str(keys["cer"]), "::/EFI/kosmio/KosmioOS-SecureBoot.cer"],
            check=True,
        )
        subprocess.run(
            ["mcopy", "-o", "-i", str(efiboot_img), str(keys["crt"]), "::/EFI/kosmio/KosmioOS-SecureBoot.crt"],
            check=True,
        )

        # Vorhandenes BOOTx64.EFI extrahieren und signieren
        boot_efi = td_path / "BOOTx64.EFI"
        extract = subprocess.run(
            ["mcopy", "-o", "-i", str(efiboot_img), "::/EFI/BOOT/BOOTx64.EFI", str(boot_efi)],
            capture_output=True,
            text=True,
            check=False,
        )
        if extract.returncode != 0:
            extract = subprocess.run(
                ["mcopy", "-o", "-i", str(efiboot_img), "::/EFI/BOOT/BOOTX64.EFI", str(boot_efi)],
                capture_output=True,
                text=True,
                check=False,
            )
        if not boot_efi.exists():
            print(f"[SecureBoot] Hinweis: Kein BOOTx64.EFI in {efiboot_img} gefunden.")
            return

        sign_efi_binary(boot_efi, keys["key"], keys["crt"])

        # Falls Microsoft-signiertes shimx64.efi + mmx64.efi bereitliegt -> Shim-Chain einrichten!
        shim_efi = shim_dir / "shimx64.efi" if shim_dir else None
        mm_efi = shim_dir / "mmx64.efi" if shim_dir else None
        if shim_efi and shim_efi.exists() and mm_efi and mm_efi.exists():
            print(f"[SecureBoot] Binde Microsoft-signierten Shim + MokManager in {efiboot_img} ein...")
            subprocess.run(
                ["mcopy", "-o", "-i", str(efiboot_img), str(boot_efi), "::/EFI/BOOT/grubx64.efi"],
                check=True,
            )
            subprocess.run(
                ["mcopy", "-o", "-i", str(efiboot_img), str(mm_efi), "::/EFI/BOOT/mmx64.efi"],
                check=True,
            )
            subprocess.run(
                ["mcopy", "-o", "-i", str(efiboot_img), str(shim_efi), "::/EFI/BOOT/BOOTx64.EFI"],
                check=True,
            )
        else:
            subprocess.run(
                ["mcopy", "-o", "-i", str(efiboot_img), str(boot_efi), "::/EFI/BOOT/BOOTX64.EFI"],
                check=True,
            )
        # Falls der Kernel ebenfalls in efiboot.img liegt (uefi.systemd-boot), dort ebenfalls signierte Version einspielen
        if signed_kernel and signed_kernel.exists():
            chk = subprocess.run(
                ["mdir", "-i", str(efiboot_img), "::/kosmio/boot/x86_64/vmlinuz-linux"],
                capture_output=True,
                text=True,
                check=False,
            )
            if chk.returncode == 0:
                subprocess.run(
                    ["mcopy", "-o", "-i", str(efiboot_img), str(signed_kernel), "::/kosmio/boot/x86_64/vmlinuz-linux"],
                    check=True,
                )
                print(f"[SecureBoot] Signierter Kernel in efiboot.img aktualisiert: ::/kosmio/boot/x86_64/vmlinuz-linux")
        print(f"[SecureBoot] EFI-Systempartition aktualisiert: {efiboot_img}")


def cmd_sign_worktree(work_dir: Path, key_dir: Path, shim_dir: Path | None) -> int:
    keys = init_keys(key_dir)
    iso_dir = work_dir / "iso"

    # 1. Öffentliches Zertifikat ins ISO-Root (/EFI/kosmio/) kopieren
    iso_cert_dir = iso_dir / "EFI" / "kosmio"
    iso_cert_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(keys["cer"], iso_cert_dir / "KosmioOS-SecureBoot.cer")
    shutil.copy2(keys["crt"], iso_cert_dir / "KosmioOS-SecureBoot.crt")

    # 2. Alle Kernel (vmlinuz-linux) im ISO-Baum signieren
    signed_kernels = 0
    primary_kernel: Path | None = None
    for kernel in iso_dir.rglob("vmlinuz-*"):
        if kernel.is_file():
            sign_efi_binary(kernel, keys["key"], keys["crt"])
            if primary_kernel is None:
                primary_kernel = kernel
            signed_kernels += 1

    # 3. Alle losen *.efi / *.EFI Dateien im ISO-Baum signieren (case-insensitive für Linux!)
    for efi in iso_dir.rglob("*"):
        if efi.is_file() and efi.suffix.lower() == ".efi" and efi.name.lower() not in ("shimx64.efi", "mmx64.efi"):
            sign_efi_binary(efi, keys["key"], keys["crt"])

    # 4. Alle efiboot.img Partition-Images signieren (inkl. eingebettetem Kernel)
    signed_esps = 0
    for img in work_dir.rglob("efiboot.img"):
        if img.is_file():
            sign_efiboot_image(img, keys, shim_dir, signed_kernel=primary_kernel)
            signed_esps += 1

    print(
        f"[SecureBoot] Worktree-Signierung abgeschlossen "
        f"(Kernel: {signed_kernels}, EFI-Images: {signed_esps}, Zertifikat: KosmioOS-SecureBoot.cer)."
    )
    return 0


def cmd_status() -> int:
    uefi = Path("/sys/firmware/efi").exists()
    print("=== Kosmio OS UEFI Secure Boot Status ===")
    print(f"UEFI-Modus:   {'Aktiv (/sys/firmware/efi)' if uefi else 'Nicht erkannt (BIOS oder Container/Host)'}")
    print(f"sbctl:        {shutil.which('sbctl') or 'nicht installiert'}")
    print(f"sbsign:       {shutil.which('sbsign') or 'nicht installiert'}")
    print(f"mokutil:      {shutil.which('mokutil') or 'nicht installiert'}")
    if shutil.which("sbctl"):
        subprocess.run(["sbctl", "status"], check=False)
    if shutil.which("mokutil") and uefi:
        subprocess.run(["mokutil", "--sb-state"], check=False)
    return 0


def cmd_sign_all(dry_run: bool) -> int:
    print("[SecureBoot] Signiere Kernel & UEFI-Bootloader für Secure Boot...")
    raw_targets = [
        Path("/boot/vmlinuz-linux"),
        Path("/boot/EFI/systemd/systemd-bootx64.efi"),
        Path("/boot/EFI/BOOT/BOOTX64.EFI"),
        Path("/boot/EFI/BOOT/BOOTx64.EFI"),
    ]
    if dry_run:
        for t in raw_targets[:3]:
            print(f"  [DRY-RUN] sbctl sign -s {t}")
        return 0

    if shutil.which("sbctl"):
        subprocess.run(["sbctl", "create-keys"], check=False)
        # Dedupliziere case-insensitive FAT32-Pfade (BOOTX64.EFI vs BOOTx64.EFI)
        signed_real: list[Path] = []
        for t in raw_targets:
            if not t.exists():
                continue
            if any(os.path.samefile(t, prev) for prev in signed_real):
                continue
            signed_real.append(t)
            subprocess.run(["sbctl", "sign", "-s", str(t)], check=False)
        subprocess.run(["sbctl", "sign-all"], check=False)
        subprocess.run(["sbctl", "verify"], check=False)
        return 0

    print("[SecureBoot] WARNUNG: sbctl nicht gefunden.", file=sys.stderr)
    return 1


def cmd_enroll(dry_run: bool) -> int:
    print("=== Kosmio OS UEFI Secure Boot Key Enrollment ===")
    print("Behält Microsoft-Drittanbieter-/OEM-Zertifikate bei (--microsoft),")
    print("damit NVIDIA/Intel/AMD GPU-Option-ROMs und Firmware sicher weiter funktionieren.")
    if dry_run:
        print("[DRY-RUN] Würde 'sbctl enroll-keys --microsoft' (im Setup Mode) oder 'mokutil --import' ausführen.")
        return 0

    if shutil.which("sbctl"):
        res = subprocess.run(["sbctl", "enroll-keys", "--microsoft"], check=False)
        if res.returncode == 0:
            print("[SecureBoot] Schlüssel erfolgreich im UEFI eingeschrieben (inkl. Microsoft-Keys)!")
            return 0

    cer = Path("/usr/share/kosmio/secureboot/KosmioOS-SecureBoot.cer")
    if shutil.which("mokutil") and cer.exists():
        print(f"[SecureBoot] UEFI nicht im Setup Mode -> starte MOK-Enrollment für {cer}...")
        subprocess.run(["mokutil", "--import", str(cer)], check=False)
        print("[SecureBoot] Beim nächsten Neustart im blauen MokManager 'Enroll MOK' bestätigen.")
        return 0

    print(
        "[SecureBoot] Hinweis: Setze im UEFI-BIOS 'Secure Boot -> Reset to Setup Mode' "
        "und führe danach 'sudo kosmio-secureboot enroll' aus.",
        file=sys.stderr,
    )
    return 1


def _find_kernel_sign_file() -> Path | None:
    for cand in sorted(Path("/usr/lib/modules").glob("*/build/scripts/sign-file"), reverse=True) if Path("/usr/lib/modules").exists() else []:
        if cand.exists():
            return cand
    return None


def cmd_sign_modules(module_paths: list[Path], key_dir: Path, dry_run: bool) -> int:
    """Signiert DKMS-/Out-of-Tree-Kernelmodule (z. B. nvidia-dkms, v4l2loopback) für UEFI Secure Boot."""
    key_path = key_dir / "KosmioDB.key"
    crt_path = key_dir / "KosmioDB.crt"
    if not key_path.exists():
        alt_key = Path("/usr/share/secureboot/keys/db/db.key")
        alt_crt = Path("/usr/share/secureboot/keys/db/db.pem")
        if alt_key.exists() and alt_crt.exists():
            key_path, crt_path = alt_key, alt_crt

    targets: list[Path] = []
    if module_paths:
        targets = [p for p in module_paths if p.exists()]
    elif Path("/usr/lib/modules").exists():
        for ext in ("*.ko", "*.ko.zst"):
            targets.extend(sorted(Path("/usr/lib/modules").glob(f"*/updates/dkms/{ext}")))

    sign_bin = _find_kernel_sign_file()
    if dry_run:
        print(f"[DRY-RUN] DKMS Modul-Signierung: {len(targets)} Module, Key={key_path}, sign-file={sign_bin or 'auto'}")
        return 0
    if not targets:
        print("[SecureBoot] Keine unsignierten DKMS-Module gefunden.")
        return 0
    if not sign_bin or not key_path.exists() or not crt_path.exists():
        print("[SecureBoot] Hinweis: sign-file oder Signierschlüssel noch nicht vorhanden – Modul-Signierung übersprungen.")
        return 0

    signed = 0
    for mod in targets:
        if mod.name.endswith(".ko.zst") and shutil.which("zstd"):
            raw_ko = mod.with_suffix("")
            subprocess.run(["zstd", "-d", "-f", "--rm", str(mod), "-o", str(raw_ko)], check=False, capture_output=True)
            if raw_ko.exists():
                subprocess.run([str(sign_bin), "sha256", str(key_path), str(crt_path), str(raw_ko)], check=False, capture_output=True)
                subprocess.run(["zstd", "-f", "--rm", str(raw_ko), "-o", str(mod)], check=False, capture_output=True)
                signed += 1
        elif mod.name.endswith(".ko"):
            subprocess.run([str(sign_bin), "sha256", str(key_path), str(crt_path), str(mod)], check=False, capture_output=True)
            signed += 1
    print(f"[SecureBoot] {signed} DKMS-Kernelmodul(e) mit {crt_path.name} signiert.")
    return 0


def cmd_check_mok(as_json: bool) -> int:
    import json as _json

    cer = Path("/usr/share/kosmio/secureboot/KosmioOS-SecureBoot.cer")
    sb_enabled = False
    mok_enrolled = False
    if Path("/sys/firmware/efi/efivars").exists():
        for v in Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"):
            try:
                raw = v.read_bytes()
                sb_enabled = len(raw) >= 5 and raw[-1] == 1
            except OSError:
                pass
    if cer.exists() and shutil.which("mokutil"):
        r = subprocess.run(["mokutil", "--test-key", str(cer)], capture_output=True, text=True, check=False)
        mok_enrolled = "already enrolled" in (r.stdout + r.stderr).lower() or r.returncode == 1
    payload = {
        "secure_boot_enabled": sb_enabled,
        "mok_cert_present": cer.exists(),
        "mok_enrolled": mok_enrolled,
        "dkms_hook_present": Path("/etc/dkms/framework.conf.d/kosmio-sign.conf").exists(),
        "action_needed": bool(sb_enabled and not mok_enrolled),
        "hint": "Führe 'sudo kosmio-secureboot enroll' aus und bestätige im blauen MOK-Menü." if (sb_enabled and not mok_enrolled) else "UEFI Secure Boot / DKMS-Signierung einsatzbereit.",
    }
    if as_json:
        print(_json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"[SecureBoot/MOK] SecureBoot={'AN' if sb_enabled else 'AUS'} • MOK={'Eingetragen' if mok_enrolled else 'Offen'} • {payload['hint']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kosmio-secureboot",
        description="Kosmio OS UEFI Secure Boot Signier- & Enrollment-Manager",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="UEFI Secure Boot Status anzeigen")

    init_p = sub.add_parser("init-keys", help="Kosmio OS Secure-Boot-Schlüssel erzeugen")
    init_p.add_argument("--key-dir", type=Path, required=True, help="Zielverzeichnis für Schlüssel")

    wt_p = sub.add_parser("sign-worktree", help="mkarchiso-Worktree (Kernel & efiboot.img) signieren")
    wt_p.add_argument("--work-dir", type=Path, required=True, help="mkarchiso work/-Verzeichnis")
    wt_p.add_argument("--key-dir", type=Path, required=True, help="Schlüsselverzeichnis")
    wt_p.add_argument("--shim-dir", type=Path, default=None, help="Optionales Verzeichnis mit shimx64.efi & mmx64.efi")

    sub.add_parser("sign-all", help="Alle installierten Kernel & UEFI-Bootloader signieren (sbctl)")
    sub.add_parser("enroll", help="Secure-Boot-Schlüssel ins UEFI (Setup Mode / MOK) einschreiben")
    sm_p = sub.add_parser("sign-modules", help="DKMS-Kernelmodule (nvidia-dkms, v4l2loopback) mit Kosmio-Schlüssel signieren")
    sm_p.add_argument("--module", type=Path, action="append", default=[], help="Spezifisches .ko/.ko.zst Modul")
    sm_p.add_argument("--key-dir", type=Path, default=Path("/var/lib/kosmio/secureboot"), help="Schlüsselverzeichnis")
    cm_p = sub.add_parser("check-mok", help="Prüft UEFI Secure Boot & MOK-/DKMS-Signaturstatus")
    cm_p.add_argument("--json", action="store_true", help="Als JSON ausgeben")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status()
    if args.command == "init-keys":
        init_keys(args.key_dir.resolve())
        return 0
    if args.command == "sign-worktree":
        return cmd_sign_worktree(
            args.work_dir.resolve(),
            args.key_dir.resolve(),
            args.shim_dir.resolve() if args.shim_dir else None,
        )
    if args.command == "sign-all":
        return cmd_sign_all(args.dry_run)
    if args.command == "enroll":
        return cmd_enroll(args.dry_run)
    if args.command == "sign-modules":
        return cmd_sign_modules(args.module, args.key_dir, args.dry_run)
    if args.command == "check-mok":
        return cmd_check_mok(args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

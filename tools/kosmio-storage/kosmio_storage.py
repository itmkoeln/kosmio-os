#!/usr/bin/env python3
"""
Kosmio OS Storage, Filesystems (NTFS, FAT32, exFAT, ReFS) & VeraCrypt Manager (kosmio-storage)

Bietet vollwertigen Lese- und Schreibzugriff (R/W) für:
  - NTFS  : Nativer Linux-Kernel-Treiber `ntfs3` (R/W) + `ntfs-3g` / `ntfsfix` Fallback
  - FAT32 : Nativer Kernel-Treiber `vfat` (UTF-8 R/W) + `dosfstools` & `mtools`
  - exFAT : Nativer Kernel-Treiber `exfat` (R/W) + `exfatprogs`
  - ReFS  : `refs-fuse` / `openrefs` (Read/Write & `mkfs.refs`) + 1-Klick-Builder (`setup-refs`)
  - VeraCrypt Images (`.hc`, `.tc`, Partitionen): Mounten, Unmounten, Erstellen & GUI via `veracrypt` / `cryptsetup tcrypt`
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def find_refs_pkgbuild_dir() -> Path:
    candidates = [Path("/usr/share/kosmio/pkgbuilds/kosmio-refs")]
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "pkgbuilds" / "kosmio-refs"
        if (cand / "PKGBUILD").exists():
            candidates.append(cand)
            break
    return next((p for p in candidates if (p / "PKGBUILD").exists()), candidates[0])


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def run_privileged(cmd: list[str], dry_run: bool = False, check: bool = False) -> subprocess.CompletedProcess[str] | None:
    full = elevate_cmd(cmd)
    if dry_run:
        print(f"[DRY-RUN] $ {' '.join(full)}")
        return None
    return subprocess.run(full, capture_output=False, text=True, check=check)


def detect_storage_capabilities() -> dict[str, Any]:
    proc_fs = Path("/proc/filesystems")
    fs_text = proc_fs.read_text(encoding="utf-8", errors="replace") if proc_fs.exists() else ""
    return {
        "tool": "Kosmio Storage, Filesystems & VeraCrypt Manager",
        "ntfs": {
            "ntfs3_kernel": "ntfs3" in fs_text or Path("/etc/modules-load.d/kosmio-filesystems.conf").exists(),
            "ntfs_3g": bool(shutil.which("ntfs-3g")),
            "ntfsfix": bool(shutil.which("ntfsfix")),
            "read_write": True,
        },
        "fat32": {
            "vfat_kernel": "vfat" in fs_text or Path("/etc/modules-load.d/kosmio-filesystems.conf").exists(),
            "mkfs_fat": bool(shutil.which("mkfs.fat")),
            "mtools": bool(shutil.which("mdir")),
            "read_write": True,
        },
        "exfat": {
            "exfat_kernel": "exfat" in fs_text or Path("/etc/modules-load.d/kosmio-filesystems.conf").exists(),
            "exfatprogs": bool(shutil.which("mkfs.exfat")),
            "read_write": True,
        },
        "refs": {
            "refs_fuse": bool(shutil.which("refs-fuse")),
            "mkfs_refs": bool(shutil.which("mkfs.refs")),
            "refs_kernel": "refs" in fs_text,
            "pkgbuild_available": (find_refs_pkgbuild_dir() / "PKGBUILD").exists(),
            "read_write_mode": "openrefs/refs-fuse (R/W + Fallback R/O)",
        },
        "veracrypt": {
            "veracrypt_bin": shutil.which("veracrypt") or "",
            "cryptsetup_tcrypt": bool(shutil.which("cryptsetup")),
            "supported_extensions": [".hc", ".tc", ".vc", "Partitionen"],
        },
    }


def cmd_status(as_json: bool) -> int:
    info = detect_storage_capabilities()
    if as_json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Dateisysteme (ReFS, NTFS, FAT32, exFAT) & VeraCrypt ===")
    print(f"  NTFS (R/W):      ntfs3 Kernel + ntfs-3g ({'OK' if info['ntfs']['ntfs_3g'] else 'im ISO'})")
    print(f"  FAT32 (R/W):     vfat Kernel + dosfstools/mtools ({'OK' if info['fat32']['mkfs_fat'] else 'im ISO'})")
    print(f"  exFAT (R/W):     exfat Kernel + exfatprogs ({'OK' if info['exfat']['exfatprogs'] else 'im ISO'})")
    print(f"  ReFS (R/W):      refs-fuse ({'Installiert' if info['refs']['refs_fuse'] else 'Bereit via setup-refs / PKGBUILD'})")
    print(f"  VeraCrypt:       {info['veracrypt']['veracrypt_bin'] or 'Im ISO (veracrypt + cryptsetup tcrypt)'}")
    return 0


def cmd_mount_fs(fs_type: str, device: str, mountpoint: Path, read_only: bool, dry_run: bool) -> int:
    uid = os.getuid() if hasattr(os, "getuid") else 1000
    gid = os.getgid() if hasattr(os, "getgid") else 1000
    rw_flag = "ro" if read_only else "rw"

    if not dry_run:
        mountpoint.mkdir(parents=True, exist_ok=True)

    if fs_type == "ntfs":
        opts = f"{rw_flag},uid={uid},gid={gid},iocharset=utf8,prealloc"
        cmd = ["mount", "-t", "ntfs3", "-o", opts, device, str(mountpoint)]
        res = run_privileged(cmd, dry_run=dry_run)
        if res is not None and res.returncode != 0:
            if shutil.which("ntfs-3g"):
                print("[Storage] ntfs3-Fallback auf ntfs-3g (R/W)...")
                run_privileged(["ntfs-3g", "-o", f"{rw_flag},uid={uid},gid={gid},big_writes", device, str(mountpoint)], dry_run=dry_run, check=True)
            else:
                print(f"[FEHLER] NTFS-Mount über ntfs3 fehlgeschlagen (Exit-Code {res.returncode}) und ntfs-3g nicht installiert.", file=sys.stderr)
                return res.returncode
        print(f"[Storage] NTFS ({rw_flag.upper()}) eingehängt: {device} -> {mountpoint}")
        return 0

    if fs_type == "fat32":
        opts = f"{rw_flag},uid={uid},gid={gid},utf8,shortname=mixed,dmask=0022,fmask=0133"
        run_privileged(["mount", "-t", "vfat", "-o", opts, device, str(mountpoint)], dry_run=dry_run, check=not dry_run)
        print(f"[Storage] FAT32 ({rw_flag.upper()}) eingehängt: {device} -> {mountpoint}")
        return 0

    if fs_type == "exfat":
        opts = f"{rw_flag},uid={uid},gid={gid},iocharset=utf8"
        run_privileged(["mount", "-t", "exfat", "-o", opts, device, str(mountpoint)], dry_run=dry_run, check=not dry_run)
        print(f"[Storage] exFAT ({rw_flag.upper()}) eingehängt: {device} -> {mountpoint}")
        return 0

    if fs_type == "refs":
        if shutil.which("refs-fuse") or dry_run:
            opts = "ro,allow_other" if read_only else "rw,allow_other"
            cmd = ["refs-fuse", "-o", opts, device, str(mountpoint)]
            run_privileged(cmd, dry_run=dry_run, check=not dry_run)
            print(f"[Storage] ReFS ({rw_flag.upper()} via refs-fuse) eingehängt: {device} -> {mountpoint}")
            return 0
        # Kernel-Fallback falls refs-Modul geladen
        res = run_privileged(["mount", "-t", "refs", "-o", rw_flag, device, str(mountpoint)], dry_run=dry_run)
        if res is not None and res.returncode == 0:
            print(f"[Storage] ReFS ({rw_flag.upper()} via Kernel-Modul) eingehängt: {device} -> {mountpoint}")
            return 0
        print("[FEHLER] Weder refs-fuse noch ReFS-Kernelmodul gefunden. Führe zuerst 'kosmio-storage setup-refs' aus.", file=sys.stderr)
        return 1

    print(f"[FEHLER] Unbekannter Dateisystemtyp: {fs_type}", file=sys.stderr)
    return 2


def cmd_format_fs(fs_type: str, device: str, label: str, dry_run: bool) -> int:
    if fs_type == "ntfs":
        cmd = ["mkfs.ntfs", "-Q", "-L", label[:32], device]
    elif fs_type == "fat32":
        cmd = ["mkfs.fat", "-F", "32", "-n", label[:11].upper(), device]
    elif fs_type == "exfat":
        cmd = ["mkfs.exfat", "-L", label[:15], device]
    elif fs_type == "refs":
        if not dry_run and not shutil.which("mkfs.refs"):
            print("[FEHLER] mkfs.refs nicht installiert. Führe zuerst 'kosmio-storage setup-refs' aus.", file=sys.stderr)
            return 1
        cmd = ["mkfs.refs", "-L", label[:32], device]
    else:
        return 2
    run_privileged(cmd, dry_run=dry_run, check=not dry_run)
    print(f"[Storage] Dateisystem {fs_type.upper()} auf {device} (Label: {label}) erstellt.")
    return 0


def cmd_setup_refs(dry_run: bool) -> int:
    print("[Storage/ReFS] Richte OpenReFS (refs-fuse, refs-info, mkfs.refs) für ReFS R/W-Zugriff ein...")
    pkg_dir = find_refs_pkgbuild_dir()
    if dry_run:
        print(f"[DRY-RUN] Würde {pkg_dir / 'PKGBUILD'} via makepkg -si --noconfirm bauen & installieren.")
        return 0
    if not (pkg_dir / "PKGBUILD").exists():
        print(f"[FEHLER] PKGBUILD nicht gefunden unter {pkg_dir}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="kosmio-refs-build-") as td:
        work = Path(td) / "kosmio-refs"
        shutil.copytree(pkg_dir, work)
        subprocess.run(["makepkg", "-si", "--noconfirm"], cwd=str(work), check=True)
    print("[Storage/ReFS] OpenReFS (refs-fuse + mkfs.refs) erfolgreich installiert!")
    return 0


def cmd_veracrypt(args: argparse.Namespace) -> int:
    action = args.vc_action
    if action == "list":
        if args.dry_run:
            print("[DRY-RUN] $ veracrypt --text --list")
            return 0
        if shutil.which("veracrypt"):
            res = subprocess.run(["veracrypt", "--text", "--list"], capture_output=True, text=True, check=False)
            print(res.stdout.strip() or res.stderr.strip() or "[VeraCrypt] Keine aktiven VeraCrypt-Volumes gemountet.")
        else:
            print("[VeraCrypt] veracrypt wird im ISO mitgeliefert (Paket 'veracrypt').")
        return 0

    if action == "gui":
        if args.dry_run:
            print("[DRY-RUN] $ veracrypt")
            return 0
        if shutil.which("veracrypt"):
            subprocess.Popen(["veracrypt"])
            print("[VeraCrypt] Grafische VeraCrypt-Oberfläche gestartet.")
            return 0
        print("[FEHLER] veracrypt nicht gefunden.", file=sys.stderr)
        return 1

    if action == "mount":
        if not args.image or not args.mountpoint:
            print("[FEHLER] Bitte --image <container.hc> und --mountpoint <ordner> angeben.", file=sys.stderr)
            return 2
        mp = Path(args.mountpoint)
        if not args.dry_run:
            mp.mkdir(parents=True, exist_ok=True)
        if args.password:
            cmd = ["veracrypt", "--text", "--non-interactive", f"--password={args.password}", f"--pim={args.pim}", "--mount", str(args.image), str(mp)]
        else:
            cmd = ["veracrypt", "--text", f"--pim={args.pim}", "--mount", str(args.image), str(mp)]
        if args.keyfile:
            cmd.extend(["--keyfiles", str(args.keyfile)])
        if args.read_only:
            cmd.append("--mount-options=ro")
        if args.dry_run:
            safe_cmd = [c if not c.startswith("--password=") else "--password=***" for c in cmd]
            print(f"[DRY-RUN] $ {' '.join(elevate_cmd(safe_cmd))}")
            return 0
        run_privileged(cmd, dry_run=False, check=True)
        print(f"[VeraCrypt] Image '{args.image}' erfolgreich eingehängt unter {mp}")
        return 0

    if action == "unmount":
        cmd = ["veracrypt", "--text", "-d"]
        if args.image:
            cmd.append(str(args.image))
        elif args.mountpoint:
            cmd.append(str(args.mountpoint))
        run_privileged(cmd, dry_run=args.dry_run, check=not args.dry_run)
        print("[VeraCrypt] Volume(s) sicher ausgehängt.")
        return 0

    if action == "create":
        if not args.image:
            print("[FEHLER] Bitte --image <ziel.hc> angeben.", file=sys.stderr)
            return 2
        fs_map = {"ntfs": "NTFS", "fat32": "FAT", "exfat": "exFAT", "ext4": "ext4"}
        fs_vc = fs_map.get(args.filesystem, "FAT")
        cmd = [
            "veracrypt", "--text", "--create", str(args.image),
            "--volume-type=normal",
            f"--size={args.size_mb}M",
            "--encryption=AES",
            "--hash=SHA-512",
            f"--filesystem={fs_vc}",
            f"--pim={args.pim}",
            "--random-source=/dev/urandom",
        ]
        if args.password:
            cmd.extend(["--non-interactive", f"--password={args.password}"])
        if args.dry_run:
            safe_cmd = [c if not c.startswith("--password=") else "--password=***" for c in cmd]
            print(f"[DRY-RUN] $ {' '.join(safe_cmd)}")
            return 0
        subprocess.run(cmd, check=True)
        print(f"[VeraCrypt] Container '{args.image}' ({args.size_mb} MiB, {fs_vc}, AES-256/SHA-512) erstellt.")
        return 0

    return 1


def run_storage_guard(target_path: Path = Path("/"), keep_versions: int = 2, warn_free_pct: float = 10.0, dry_run: bool = False) -> dict[str, Any]:
    """Arch-paccache (-rkN), Snapper-Cleanup & Root-Volllaufwarnung (< warn_free_pct % frei)."""
    check_target = target_path if target_path.exists() else Path.home()
    usage = shutil.disk_usage(check_target)
    free_pct = round((usage.free / max(1, usage.total)) * 100.0, 2)
    low_space = free_pct < warn_free_pct
    actions: list[dict[str, Any]] = []
    if shutil.which("paccache"):
        cmd = ["paccache", f"-rk{max(1, keep_versions)}"]
        if dry_run:
            actions.append({"action": "paccache", "cmd": cmd, "status": "dry-run"})
        else:
            r = subprocess.run(elevate_cmd(cmd), capture_output=True, text=True, check=False)
            actions.append({"action": "paccache", "cmd": cmd, "status": "ok" if r.returncode == 0 else f"warn (rc={r.returncode})"})
    if shutil.which("snapper") and Path("/etc/snapper/configs/root").exists():
        cmd = ["snapper", "-c", "root", "cleanup", "number"]
        if dry_run:
            actions.append({"action": "snapper-cleanup", "cmd": cmd, "status": "dry-run"})
        else:
            r = subprocess.run(elevate_cmd(cmd), capture_output=True, text=True, check=False)
            actions.append({"action": "snapper-cleanup", "cmd": cmd, "status": "ok" if r.returncode == 0 else f"warn (rc={r.returncode})"})
    if low_space and not dry_run and shutil.which("notify-send") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        subprocess.run(
            ["notify-send", "Kosmio OS — Wenig freier Speicher!", f"Nur noch {free_pct}% frei auf {check_target} (Schwellwert: {warn_free_pct}%)."],
            capture_output=True,
            check=False,
        )
    return {
        "tool": "Kosmio Storage Guard (paccache & Btrfs Volllaufschutz)",
        "path": str(check_target),
        "total_gb": round(usage.total / (1024 ** 3), 2),
        "free_gb": round(usage.free / (1024 ** 3), 2),
        "free_pct": free_pct,
        "warn_threshold_pct": warn_free_pct,
        "low_space_warning": low_space,
        "keep_pkg_versions": keep_versions,
        "actions": actions,
    }


def collect_maintenance_status() -> dict[str, Any]:
    """Prüft SSD-TRIM (fstrim.timer), monatlichen Btrfs-Scrub (AC-only) & Storage-Guard-Timer."""
    timers = ["fstrim.timer", "btrfs-scrub@-.timer", "kosmio-storage-guard.timer"]
    states: dict[str, str] = {}
    for tm in timers:
        if shutil.which("systemctl"):
            r = subprocess.run(["systemctl", "is-enabled", tm], capture_output=True, text=True, check=False)
            states[tm] = (r.stdout or r.stderr).strip() or "unknown"
        else:
            states[tm] = "configured-in-iso"
    return {
        "tool": "Kosmio SSD & Btrfs Langlebigkeits-Wartung",
        "timers": states,
        "btrfs_scrub_ac_only": Path("/etc/systemd/system/btrfs-scrub@-.service.d/kosmio-ac-only.conf").exists(),
        "libvirt_nodatacow_dir": Path("/var/lib/libvirt/images").exists(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-storage",
        description="Kosmio OS Storage Manager: ReFS, NTFS, FAT32, exFAT (R/W) & VeraCrypt Images",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    st = sub.add_parser("status", help="Dateisystem- & VeraCrypt-Unterstützung prüfen")
    st.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    mnt = sub.add_parser("mount", help="NTFS, FAT32, exFAT oder ReFS mit Lese-/Schreibzugriff einhängen")
    mnt.add_argument("--fs", choices=["ntfs", "fat32", "exfat", "refs"], required=True)
    mnt.add_argument("--device", required=True, help="Blockgerät oder Image-Datei (z. B. /dev/sdb1)")
    mnt.add_argument("--mountpoint", type=Path, required=True, help="Ziel-Einhängepunkt")
    mnt.add_argument("--ro", action="store_true", help="Schreibgeschützt einhängen")

    fmt = sub.add_parser("format", help="Partition/Image als NTFS, FAT32, exFAT oder ReFS formatieren")
    fmt.add_argument("--fs", choices=["ntfs", "fat32", "exfat", "refs"], required=True)
    fmt.add_argument("--device", required=True)
    fmt.add_argument("--label", default="KOSMIO_DATA")

    sub.add_parser("setup-refs", help="OpenReFS (refs-fuse & mkfs.refs) für ReFS R/W-Support installieren")

    sg = sub.add_parser("storage-guard", help="Arch-paccache (-rk2), Snapper-Cleanup & Speicherwarnung ausführen")
    sg.add_argument("--path", type=Path, default=Path("/"), help="Zu prüfender Mountpoint")
    sg.add_argument("--keep", type=int, default=2, help="Anzahl behaltener Paketversionen in paccache")
    sg.add_argument("--warn-pct", type=float, default=10.0, help="Warn-Schwellwert in Prozent freiem Platz")
    sg.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    ms = sub.add_parser("maintenance-status", help="Status von fstrim.timer, btrfs-scrub & storage-guard anzeigen")
    ms.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    vc = sub.add_parser("veracrypt", help="VeraCrypt Images (.hc/.tc) mounten, unmounten, erstellen oder GUI starten")
    vc.add_argument("vc_action", choices=["list", "gui", "mount", "unmount", "create"])
    vc.add_argument("--image", default=None, help="Pfad zur VeraCrypt Container-Datei (.hc/.tc) oder Partition")
    vc.add_argument("--mountpoint", default=None, help="Ziel-Einhängepunkt")
    vc.add_argument("--password", default=None, help="Optionales Passwort (sonst interaktive Abfrage)")
    vc.add_argument("--keyfile", default=None, help="Optionale Schlüsseldatei")
    vc.add_argument("--pim", type=int, default=0, help="VeraCrypt PIM (0 = Standard)")
    vc.add_argument("--size-mb", type=int, default=256, help="Container-Größe in MiB für 'create'")
    vc.add_argument("--filesystem", choices=["ntfs", "fat32", "exfat", "ext4"], default="ntfs", help="Dateisystem im neuen Container")
    vc.add_argument("--ro", dest="read_only", action="store_true", help="Schreibgeschützt einhängen")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "mount":
        return cmd_mount_fs(args.fs, args.device, args.mountpoint, args.ro, args.dry_run)
    if args.command == "format":
        return cmd_format_fs(args.fs, args.device, args.label, args.dry_run)
    if args.command == "setup-refs":
        return cmd_setup_refs(args.dry_run)
    if args.command == "storage-guard":
        res = run_storage_guard(args.path, keep_versions=args.keep, warn_free_pct=args.warn_pct, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Storage-Guard] {res['path']}: {res['free_gb']} GiB frei ({res['free_pct']} %) | Warnung: {res['low_space_warning']}")
        return 0
    if args.command == "maintenance-status":
        res = collect_maintenance_status()
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print("=== Kosmio SSD-TRIM & Btrfs-Scrub Wartungsstatus ===")
            for k, v in res["timers"].items():
                print(f"  • {k:<30} : {v}")
        return 0
    if args.command == "veracrypt":
        return cmd_veracrypt(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

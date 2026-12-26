#!/usr/bin/env python3
"""
Kosmio OS Hardware Security & FIDO2 / YubiKey Manager (kosmio-fido2)

Ermöglicht Hardware-Token-Sicherheit für YubiKey, Nitrokey, SoloKey & FIDO2-Keys:
  - Login & sudo per Hardware-Touch (pam-u2f / ~/.config/Yubico/u2f_keys)
  - Passwortfreie LUKS2-Festplattenentsperrung (systemd-cryptenroll --fido2-device=auto)
  - Smartcard / PGP / PIV-Unterstützung (pcsclite / pcscd.socket + ccid + ykman)
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def u2f_keys_path() -> Path:
    return Path.home() / ".config" / "Yubico" / "u2f_keys"


def detect_fido2_devices() -> list[str]:
    devices: list[str] = []
    if shutil.which("fido2-token"):
        proc = subprocess.run(["fido2-token", "-L"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            devices = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    return devices


def detect_yubikeys() -> list[str]:
    if shutil.which("ykman"):
        proc = subprocess.run(["ykman", "list"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    return []


def detect_luks_devices() -> list[str]:
    if shutil.which("lsblk"):
        proc = subprocess.run(["lsblk", "-rpno", "NAME,FSTYPE"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return [
                parts[0]
                for ln in proc.stdout.splitlines()
                if len(parts := ln.split()) >= 2 and parts[1].lower() == "crypto_luks"
            ]
    return []


def cmd_status(as_json: bool) -> int:
    fido_devs = detect_fido2_devices()
    yubis = detect_yubikeys()
    luks_devs = detect_luks_devices()
    pam_sudo = Path("/etc/pam.d/sudo")
    pam_u2f_active = pam_sudo.exists() and "pam_u2f.so" in pam_sudo.read_text(encoding="utf-8", errors="replace")

    payload: dict[str, Any] = {
        "tool": "Kosmio Hardware Security (YubiKey / FIDO2)",
        "pamu2fcfg_installed": bool(shutil.which("pamu2fcfg")),
        "ykman_installed": bool(shutil.which("ykman")),
        "fido2_token_installed": bool(shutil.which("fido2-token")),
        "systemd_cryptenroll_installed": bool(shutil.which("systemd-cryptenroll")),
        "u2f_keys_enrolled": u2f_keys_path().exists(),
        "u2f_keys_path": str(u2f_keys_path()),
        "pam_sudo_u2f_enabled": pam_u2f_active,
        "fido2_devices": fido_devs,
        "yubikeys": yubis,
        "luks_devices": luks_devs,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio Hardware-Sicherheit (YubiKey / FIDO2 / Smartcard) ===")
    print(f"FIDO2-Tokens erkannt  : {len(fido_devs)} ({', '.join(fido_devs) if fido_devs else 'Kein Token eingesteckt'})")
    print(f"YubiKeys (ykman)      : {len(yubis)} ({', '.join(yubis) if yubis else 'Keine'})")
    print(f"PAM-U2F Keyfile       : {'Eingerichtet (' + str(u2f_keys_path()) + ')' if payload['u2f_keys_enrolled'] else 'Noch nicht registriert'}")
    print(f"sudo FIDO2-Touch      : {'Aktiv' if pam_u2f_active else 'Nicht aktiviert'}")
    print(f"LUKS2-Partitionen     : {', '.join(luks_devs) if luks_devs else 'Keine erkannt'}")
    return 0


def cmd_enroll_login(user: str, pin_verification: bool, configure_pam: bool, dry_run: bool) -> int:
    keyfile = u2f_keys_path()
    cfg_cmd = ["pamu2fcfg", "-u", user, "-o", "pam://kosmio", "-i", "pam://kosmio"]
    if pin_verification:
        cfg_cmd.append("-V")

    print(f"[FIDO2] Registriere Hardware-Token für Benutzer '{user}' -> {keyfile}")
    print(f"  $ {' '.join(cfg_cmd)}")
    if dry_run:
        if configure_pam:
            print("  [DRY-RUN] Würde 'auth sufficient pam_u2f.so cue origin=pam://kosmio appid=pam://kosmio' in /etc/pam.d/sudo aktivieren.")
        return 0

    if not shutil.which("pamu2fcfg"):
        print("[FEHLER] pamu2fcfg (Paket pam-u2f) ist nicht installiert.", file=sys.stderr)
        return 1

    print("[FIDO2] Bitte jetzt deinen YubiKey / FIDO2-Token berühren...")
    proc = subprocess.run(cfg_cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        print(f"[FEHLER] FIDO2-Registrierung fehlgeschlagen: {(proc.stderr or proc.stdout).strip()}", file=sys.stderr)
        return proc.returncode or 1

    keyfile.parent.mkdir(parents=True, exist_ok=True)
    line = proc.stdout.strip() + "\n"
    if keyfile.exists():
        existing = keyfile.read_text(encoding="utf-8")
        if line.strip() not in existing:
            keyfile.write_text(existing.rstrip("\n") + "\n" + line, encoding="utf-8")
    else:
        keyfile.write_text(line, encoding="utf-8")
    os.chmod(keyfile, 0o600)
    print(f"[FIDO2] Token gespeichert in {keyfile}")

    if configure_pam:
        pam_line = "auth sufficient pam_u2f.so cue origin=pam://kosmio appid=pam://kosmio"
        for pam_target in (Path("/etc/pam.d/sudo"), Path("/etc/pam.d/system-local-login")):
            if not pam_target.exists():
                continue
            cur = pam_target.read_text(encoding="utf-8", errors="replace")
            if "pam_u2f.so" in cur:
                continue
            lines = cur.splitlines()
            # Sicher direkt nach #%PAM-1.0 einfügen (sufficient = Passwort bleibt immer als Fallback!)
            insert_at = 1 if lines and lines[0].startswith("#%PAM") else 0
            lines.insert(insert_at, pam_line)
            new_content = "\n".join(lines) + "\n"
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
                tmp.write(new_content)
                tmp_path = Path(tmp.name)
            try:
                subprocess.run(elevate_cmd(["cp", "-n", str(pam_target), f"{pam_target}.kosmio-bak"]), check=False)
                res = subprocess.run(elevate_cmd(["install", "-m", "644", str(tmp_path), str(pam_target)]), check=False)
                if res.returncode == 0:
                    print(f"[FIDO2] PAM aktiviert in {pam_target} (Backup: {pam_target}.kosmio-bak)")
            finally:
                tmp_path.unlink(missing_ok=True)
    return 0


def cmd_enroll_luks(device: str | None, dry_run: bool) -> int:
    target = device
    if not target:
        found = detect_luks_devices()
        target = found[0] if found else "/dev/nvme0n1p2"
    cmd = elevate_cmd(["systemd-cryptenroll", "--fido2-device=auto", target])
    print(f"[FIDO2/LUKS2] Binde FIDO2-Hardware-Token an LUKS2-Partition {target}...")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        print("  [DRY-RUN] Bestehende Passphrase & 32-Zeichen Recovery-Key bleiben als Fallback erhalten.")
        return 0
    if not shutil.which("systemd-cryptenroll"):
        print("[FEHLER] systemd-cryptenroll nicht gefunden.", file=sys.stderr)
        return 1
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        print(f"[FEHLER] LUKS2-FIDO2-Enrollment fehlgeschlagen (Exit-Code {res.returncode}).", file=sys.stderr)
        return res.returncode
    print(f"[FIDO2/LUKS2] FIDO2-Token erfolgreich für {target} eingeschrieben!")
    return 0


def cmd_enable_pcscd(dry_run: bool) -> int:
    cmd = elevate_cmd(["systemctl", "enable", "--now", "pcscd.socket"])
    print(f"[Smartcard] Aktiviere PC/SC Daemon (YubiKey PGP / PIV / Smartcard): {' '.join(cmd)}")
    if dry_run:
        return 0
    res = subprocess.run(cmd, check=False)
    return res.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-fido2",
        description="Kosmio OS Hardware-Sicherheit (YubiKey / FIDO2 Login, sudo & LUKS2-Entsperrung)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen ohne Systemänderung")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Erkannte FIDO2/YubiKey-Geräte & PAM/LUKS-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    p_en = sub.add_parser("enroll-login", help="FIDO2/YubiKey für Login & sudo registrieren")
    p_en.add_argument("--user", default=getpass.getuser(), help="Ziel-Benutzername")
    p_en.add_argument("--pin-verification", action="store_true", help="Zusätzliche FIDO2-PIN-Prüfung verlangen")
    p_en.add_argument("--no-pam", action="store_true", help="Nur u2f_keys schreiben, /etc/pam.d nicht ändern")

    p_lk = sub.add_parser("enroll-luks", help="FIDO2/YubiKey an LUKS2-Verschlüsselung binden")
    p_lk.add_argument("--device", default=None, help="LUKS2-Blockgerät (Standard: automatische Erkennung)")

    sub.add_parser("enable-pcscd", help="Smartcard-/PGP-/PIV-Dienst (pcscd.socket) aktivieren")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "enroll-login":
        return cmd_enroll_login(args.user, args.pin_verification, not args.no_pam, args.dry_run)
    if args.command == "enroll-luks":
        return cmd_enroll_luks(args.device, args.dry_run)
    if args.command == "enable-pcscd":
        return cmd_enable_pcscd(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

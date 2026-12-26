#!/usr/bin/env python3
"""
Kosmio OS Fingerabdruck- & Biometrie-Manager (kosmio-biometrics)

Verwaltet eingebaute & USB-Fingerabdrucksensoren über fprintd + libfprint:
  - Fingerabdrücke anlernen, prüfen & löschen (fprintd-enroll / verify / delete)
  - Sichere, idempotente PAM-Integration (auth sufficient pam_fprintd.so) für
    COSMIC Login (cosmic-greeter), Lockscreen, polkit & sudo — immer mit
    automatischem Passwort-Fallback!
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


PAM_TARGETS: dict[str, Path] = {
    "login": Path("/etc/pam.d/system-local-login"),
    "greeter": Path("/etc/pam.d/cosmic-greeter"),
    "sudo": Path("/etc/pam.d/sudo"),
    "polkit": Path("/etc/pam.d/polkit-1"),
}
PAM_LINE = "auth      sufficient pam_fprintd.so"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def pam_has_fprintd(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        return "pam_fprintd.so" in path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def build_pam_content(original: str, enable: bool) -> str:
    """Fügt 'auth sufficient pam_fprintd.so' sauber vor der ersten auth-Zeile ein oder entfernt sie."""
    lines = original.splitlines()
    filtered = [ln for ln in lines if "pam_fprintd.so" not in ln]
    if not enable:
        return "\n".join(filtered) + ("\n" if filtered else "")
    out: list[str] = []
    inserted = False
    for ln in filtered:
        if not inserted and ln.lstrip().startswith("auth"):
            out.append(PAM_LINE)
            inserted = True
        out.append(ln)
    if not inserted:
        out.append(PAM_LINE)
    return "\n".join(out) + "\n"


def list_enrolled_fingers(user: str) -> list[str]:
    if not shutil.which("fprintd-list"):
        return []
    res = subprocess.run(["fprintd-list", user], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    fingers: list[str] = []
    for ln in res.stdout.splitlines():
        s = ln.strip()
        if s.startswith("- #"):
            fingers.append(s.split(":", 1)[-1].strip())
    return fingers


def cmd_status(as_json: bool) -> int:
    user = getpass.getuser()
    pam_state = {name: pam_has_fprintd(p) for name, p in PAM_TARGETS.items()}
    fingers = list_enrolled_fingers(user)
    payload: dict[str, Any] = {
        "tool": "Kosmio Fingerabdruck- & Biometrie-Manager",
        "fprintd_installed": bool(shutil.which("fprintd-enroll")),
        "pam_module_present": Path("/usr/lib/security/pam_fprintd.so").exists(),
        "user": user,
        "enrolled_fingers": fingers,
        "pam_enabled": pam_state,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Fingerabdruck- & Biometrie-Status ===")
    print(f"fprintd / libfprint      : {'OK' if payload['fprintd_installed'] else 'Im ISO enthalten'}")
    print(f"PAM-Modul pam_fprintd.so : {'Vorhanden' if payload['pam_module_present'] else 'Im ISO enthalten'}")
    print(f"Angelernte Finger ({user}): {', '.join(fingers) if fingers else 'Noch keine angelernt'}")
    for k, enabled in pam_state.items():
        print(f"  PAM {k:<8}            : {'Aktiv (mit Passwort-Fallback)' if enabled else 'Inaktiv'}")
    return 0


def cmd_enroll(finger: str, user: str | None, dry_run: bool) -> int:
    cmd = ["fprintd-enroll", "-f", finger]
    if user:
        cmd.append(user)
    print(f"[Biometrie] Starte Fingerabdruck-Registrierung ({finger}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("fprintd-enroll"):
        print("[FEHLER] fprintd-enroll ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_verify(user: str | None, dry_run: bool) -> int:
    cmd = ["fprintd-verify"] + ([user] if user else [])
    print(f"[Biometrie] Prüfe Fingerabdruck: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("fprintd-verify"):
        print("[FEHLER] fprintd-verify ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_clear(user: str | None, dry_run: bool) -> int:
    target_user = user or getpass.getuser()
    cmd = ["fprintd-delete", target_user]
    print(f"[Biometrie] Lösche gespeicherte Fingerabdrücke für '{target_user}': {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("fprintd-delete"):
        print("[FEHLER] fprintd-delete ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_pam_toggle(target: str, enable: bool, pam_dir: Path | None, dry_run: bool) -> int:
    keys = list(PAM_TARGETS.keys()) if target == "all" else [target]
    action = "Aktiviere" if enable else "Deaktiviere"
    for k in keys:
        p = (pam_dir / PAM_TARGETS[k].name) if pam_dir else PAM_TARGETS[k]
        print(f"[Biometrie/PAM] {action} pam_fprintd.so in {p}")
        if dry_run:
            continue
        if not p.exists():
            print(f"  -> Übersprungen (Datei nicht vorhanden: {p})")
            continue
        old_text = p.read_text(encoding="utf-8", errors="ignore")
        new_text = build_pam_content(old_text, enable)
        if new_text == old_text:
            continue
        try:
            p.write_text(new_text, encoding="utf-8")
        except PermissionError:
            cmd = elevate_cmd(["tee", str(p)])
            subprocess.run(cmd, input=new_text, text=True, stdout=subprocess.DEVNULL, check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-biometrics",
        description="Kosmio OS Fingerabdruck- & Biometrie-Login (fprintd, libfprint & PAM)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen, nichts ändern")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Fingerabdruck- & PAM-Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_en = sub.add_parser("enroll", help="Fingerabdruck anlernen (Standard: right-index-finger)")
    p_en.add_argument("--finger", default="right-index-finger", help="Finger-Bezeichnung für fprintd")
    p_en.add_argument("--user", default=None, help="Optionaler Benutzername")

    p_vf = sub.add_parser("verify", help="Angelernten Fingerabdruck testen")
    p_vf.add_argument("--user", default=None, help="Optionaler Benutzername")

    p_cl = sub.add_parser("clear", help="Alle gespeicherten Fingerabdrücke entfernen")
    p_cl.add_argument("--user", default=None, help="Optionaler Benutzername")

    for sub_name in ("enable-pam", "disable-pam"):
        p_pm = sub.add_parser(sub_name, help=f"PAM-Fingerabdruck-Authentifizierung ({sub_name})")
        p_pm.add_argument("--target", choices=["all", "login", "greeter", "sudo", "polkit"], default="all")
        p_pm.add_argument("--pam-dir", type=Path, default=None, help="Optionales PAM-Verzeichnis (z. B. für Tests)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "enroll":
        return cmd_enroll(args.finger, args.user, args.dry_run)
    if args.command == "verify":
        return cmd_verify(args.user, args.dry_run)
    if args.command == "clear":
        return cmd_clear(args.user, args.dry_run)
    if args.command == "enable-pam":
        return cmd_pam_toggle(args.target, True, args.pam_dir, args.dry_run)
    if args.command == "disable-pam":
        return cmd_pam_toggle(args.target, False, args.pam_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

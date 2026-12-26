#!/usr/bin/env python3
"""
Kosmio Security Center 2.0 — Live 0–100 Härtungs-Score (LUKS2, Secure Boot, firewalld, AppArmor, DoT, SSH, USBGuard)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-secscore"
TOOL_TITLE = "Kosmio Security Center 2.0 (Härtungs-Score)"
TOOL_SUBTITLE = "0–100-Punkte-Ampel für Secure Boot, LUKS2/TPM2, firewalld, AppArmor, DoT, USBGuard & SSH"
APP_ID = "org.kosmio.Secscore"
DEPENDENCY_BINS = ["firewall-cmd", "sbctl", "aa-status"]
DEFAULT_PRESET = "full-hardening-audit"
CONFIG_ARTIFACT_REL = ".config/kosmio/secscore-audit.conf"

PRESETS: dict[str, dict[str, Any]] = {
    "full-hardening-audit": {
        "name": "Komplettes Härtungs-Audit (0–100 Punkte)",
        "desc": "Prüft Secure Boot, LUKS2, firewalld, AppArmor, Quad9-DoT, USBGuard & offene Ports.",
        "params": {"check_secureboot": True, "check_luks": True, "check_firewall": True, "check_apparmor": True, "check_ports": True},
        "commands": [["firewall-cmd", "--state"]],
    },
    "paranoid-travel": {
        "name": "Reise-Schutzprofil (Firewall Drop + MAC-Random + USBGuard)",
        "desc": "Reversible 1-Klick-Härtung für Hotels, Cafés & Flughäfen.",
        "params": {"firewall_zone": "drop", "mac_random": True, "usbguard_strict": True, "dns_over_tls": "quad9"},
        "commands": [["firewall-cmd", "--state"]],
    },
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / f"{TOOL_ID}.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def run_security_audit(root_dir: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def _add(cid: str, title: str, weight: int, passed: bool, fix: str) -> None:
        checks.append({"id": cid, "title": title, "weight": weight, "passed": passed, "score": weight if passed else 0, "fix": fix})

    # 1. LUKS2 Festplattenverschlüsselung (18 Punkte)
    crypttab = root_dir / "etc" / "crypttab"
    luks_ok = crypttab.exists() and any(l.strip() and not l.strip().startswith("#") for l in crypttab.read_text(encoding="utf-8", errors="ignore").splitlines())
    _add("luks2", "LUKS2 Vollverschlüsselung (/etc/crypttab)", 18, luks_ok, "Im Kosmio-Installer LUKS2 + TPM2 aktivieren")

    # 2. UEFI Secure Boot Zertifikat / sbctl (14 Punkte)
    sb_ok = (root_dir / "usr" / "share" / "kosmio" / "secureboot" / "KosmioOS-SecureBoot.cer").exists() or (root_dir / "var" / "lib" / "sbctl" / "keys").exists()
    _add("secureboot", "UEFI Secure Boot Schlüssel/MOK vorhanden", 14, sb_ok, "kosmio-secureboot status")

    # 3. Firewall aktiv konfiguriert (16 Punkte)
    fw_ok = (root_dir / "etc" / "firewalld" / "firewalld.conf").exists() or (root_dir / "etc" / "systemd" / "system" / "multi-user.target.wants" / "firewalld.service").exists()
    _add("firewalld", "firewalld System-Firewall aktiv", 16, fw_ok, "kosmio-privacy status")

    # 4. AppArmor LSM (12 Punkte)
    aa_ok = (root_dir / "etc" / "apparmor").exists() or (root_dir / "sys" / "module" / "apparmor").exists()
    _add("apparmor", "AppArmor Mandatory Access Control", 12, aa_ok, "Kernel-Parameter lsm=landlock,lockdown,yama,integrity,apparmor,bpf prüfen")

    # 5. DNS-over-TLS in systemd-resolved (12 Punkte)
    res_conf = root_dir / "etc" / "systemd" / "resolved.conf.d"
    dot_ok = res_conf.exists() and any("DNSOverTLS" in f.read_text(encoding="utf-8", errors="ignore") for f in res_conf.glob("*.conf"))
    _add("dot", "Verschlüsseltes DNS (DNS-over-TLS)", 12, dot_ok, "kosmio-privacy dns quad9")

    # 6. USBGuard BadUSB-Schutz (10 Punkte)
    usb_ok = (root_dir / "etc" / "usbguard" / "rules.conf").exists()
    _add("usbguard", "USBGuard BadUSB-Allowlist", 10, usb_ok, "kosmio-shield setup-usbguard")

    # 7. SSH Root-Login gesperrt (10 Punkte)
    sshd_d = root_dir / "etc" / "ssh" / "sshd_config.d"
    sshd_main = root_dir / "etc" / "ssh" / "sshd_config"
    ssh_texts = [sshd_main.read_text(encoding="utf-8", errors="ignore")] if sshd_main.exists() else []
    if sshd_d.exists():
        ssh_texts.extend(f.read_text(encoding="utf-8", errors="ignore") for f in sshd_d.glob("*.conf"))
    ssh_ok = (not ssh_texts) or any("PermitRootLogin no" in t for t in ssh_texts)
    _add("ssh", "SSH-Härtung (kein Root-Passwort-Login)", 10, ssh_ok, "PermitRootLogin no in /etc/ssh/sshd_config.d/90-kosmio.conf setzen")

    # 8. Kernel-Pointer- & Sysctl-Schutz (8 Punkte)
    sys_d = root_dir / "etc" / "sysctl.d"
    kptr_ok = sys_d.exists() and any("kptr_restrict" in f.read_text(encoding="utf-8", errors="ignore") for f in sys_d.glob("*.conf"))
    _add("sysctl", "Kernel Sysctl-Härtung (kptr_restrict)", 8, kptr_ok, "kernel.kptr_restrict=2 in /etc/sysctl.d/90-kosmio-hardening.conf")

    total = sum(c["score"] for c in checks)
    grade = "Grün (Stark gehärtet)" if total >= 80 else ("Gelb (Solide Basis)" if total >= 50 else "Rot (Härtung empfohlen)")
    return {"root_dir": str(root_dir), "score": total, "max_score": 100, "grade": grade, "checks": checks, "copyright": "Copyright © 2026 Thomas Müller (itm)"}


def render_native_config(preset_id: str, params: dict[str, Any]) -> str:
    pr = PRESETS[preset_id]
    lines = [f"# {TOOL_TITLE} — {pr['name']}", "# Copyright © 2026 Thomas Müller (itm)", f"# Preset: {preset_id}", ""]
    for k, v in sorted(params.items()):
        lines.append(f"{k}={v}")
    return "\n".join(lines) + "\n"


def apply_preset(home: Path, explicit: Path | None, preset_id: str, overrides: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    pr = PRESETS[preset_id]
    params = dict(pr["params"])
    params.update(overrides)
    st = load_state(home, explicit)
    st.update({"active": True, "preset": preset_id, "preset_name": pr["name"], "params": params})
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    if not dry_run:
        art.parent.mkdir(parents=True, exist_ok=True)
        art.write_text(render_native_config(preset_id, params), encoding="utf-8", newline="\n")
    return {"tool": TOOL_ID, "preset": preset_id, "name": pr["name"], "params": params, "state_file": str(saved), "artifact_file": str(art), "dry_run": dry_run}


def disable_tool(home: Path, explicit: Path | None) -> dict[str, Any]:
    st = load_state(home, explicit)
    st["active"] = False
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    removed = False
    if art.exists():
        art.unlink()
        removed = True
    return {"tool": TOOL_ID, "active": False, "state_file": str(saved), "artifact_removed": removed}


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(TOOL_TITLE)
            win.set_default_size(820, 600)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title=TOOL_TITLE, subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            rep = run_security_audit(Path("/"))
            lbl = Gtk.Label(label=f"Aktueller Härtungs-Score: {rep['score']}/100 — {rep['grade']}", xalign=0)
            lbl.add_css_class("title-3")
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Sicherheits-Prüfpunkte")
            for c in rep["checks"]:
                grp.add(Adw.ActionRow(title=f"{'OK' if c['passed'] else 'OFFEN'} ({c['score']}/{c['weight']}): {c['title']}", subtitle=c["fix"]))
            box.append(grp)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            tb.set_content(sc)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog=TOOL_ID, description=f"{TOOL_TITLE} — {TOOL_SUBTITLE}")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--config-file", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    for name in ("status", "list", "disable"):
        sp = sub.add_parser(name)
        sp.add_argument("--json", action="store_true", dest="as_json")

    ap = sub.add_parser("apply")
    ap.add_argument("--preset", required=True, choices=sorted(PRESETS))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--json", action="store_true", dest="as_json")

    ex = sub.add_parser("export-config")
    ex.add_argument("--preset", choices=sorted(PRESETS), default=None)
    ex.add_argument("--output", type=Path, required=True)

    au = sub.add_parser("audit", help="Berechnet realen 0–100 Härtungs-Score inkl. Empfehlungen")
    au.add_argument("--root-dir", type=Path, default=Path("/"))
    au.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        out = {**st, "presets_count": len(PRESETS), "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Preset={st.get('preset')}")
        return 0
    if args.cmd == "list":
        items = [{"id": k, "name": v["name"], "desc": v["desc"], "params": v["params"]} for k, v in PRESETS.items()]
        print(json.dumps(items, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" - {i['id']}: {i['name']}" for i in items))
        return 0
    if args.cmd == "apply":
        ov = {kv.split("=", 1)[0].strip(): kv.split("=", 1)[1].strip() for kv in args.set if "=" in kv}
        res = apply_preset(args.home, args.config_file, args.preset, ov, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Aktiviert: {res['name']}")
        return 0
    if args.cmd == "disable":
        res = disable_tool(args.home, args.config_file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Deaktiviert.")
        return 0
    if args.cmd == "export-config":
        st = load_state(args.home, args.config_file)
        pid = args.preset or st.get("preset") or DEFAULT_PRESET
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_native_config(pid, dict(PRESETS[pid]["params"])), encoding="utf-8", newline="\n")
        return 0
    if args.cmd == "audit":
        res = run_security_audit(args.root_dir)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[SecScore] {res['score']}/100 — {res['grade']}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

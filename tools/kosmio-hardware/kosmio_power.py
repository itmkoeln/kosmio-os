#!/usr/bin/env python3
"""
Kosmio OS Laptop- & Energie-Center (kosmio-power)

Steuert:
  - Power-Profile (power-saver, balanced, performance) via power-profiles-daemon
  - Hardware-Akkuladelimit (z. B. 80%% Schonmodus) via sysfs + persistenter udev-Regel
  - Hybrid-GPU-Umschalter (Intel+NVIDIA PRIME Offload / AMD Switcheroo)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

NOISY_WAKEUP_PREFIXES = ("XHC", "EHC", "OHC", "UHC", "USB", "PXSX", "RP", "GPP", "PTXH")
PROTECTED_WAKEUP_DEVICES = ("PWRB", "PBTN", "LID", "LID0", "SLPB", "PS2K")


def parse_acpi_wakeup(text: str) -> list[dict[str, Any]]:
    """Parst /proc/acpi/wakeup und klassifiziert USB-/PCIe-Fehl-Aufwach-Quellen vs. geschützte Tasten (Power/Lid)."""
    entries: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("device"):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        dev = parts[0].strip()
        s_state = parts[1].strip()
        status = parts[2].lstrip("*").strip().lower()
        sysfs_node = parts[3].strip() if len(parts) >= 4 else ""
        is_protected = dev.upper() in PROTECTED_WAKEUP_DEVICES
        is_noisy = (not is_protected) and any(dev.upper().startswith(p) for p in NOISY_WAKEUP_PREFIXES)
        entries.append(
            {
                "device": dev,
                "s_state": s_state,
                "enabled": status == "enabled",
                "status": status,
                "sysfs_node": sysfs_node,
                "protected": is_protected,
                "noisy_candidate": is_noisy,
            }
        )
    return entries


def _write_root_dropin(target: Path, content: str) -> int:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        return 0
    except OSError:
        pass
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        return subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(target)]), check=False).returncode
    finally:
        tmp_path.unlink(missing_ok=True)


def _remove_root_dropin(target: Path) -> int:
    if not target.exists():
        return 0
    try:
        target.unlink(missing_ok=True)
        return 0
    except OSError:
        return subprocess.run(elevate_cmd(["rm", "-f", str(target)]), check=False).returncode


def cmd_wakeup_status(wakeup_file: Path, as_json: bool) -> int:
    txt = wakeup_file.read_text(encoding="utf-8", errors="replace") if wakeup_file.exists() else ""
    entries = parse_acpi_wakeup(txt)
    noisy_enabled = [e for e in entries if e["enabled"] and e["noisy_candidate"]]
    payload = {
        "tool": "Kosmio ACPI Wakeup-Filter & Schlaf-Schutz",
        "wakeup_file": str(wakeup_file),
        "entries": entries,
        "noisy_enabled_devices": [e["device"] for e in noisy_enabled],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS ACPI Wakeup-Quellen (/proc/acpi/wakeup) ===")
    if not entries:
        print("  Keine /proc/acpi/wakeup Einträge verfügbar (Windows-Host / Container).")
        return 0
    for e in entries:
        tag = "FEHL-AUFWACH-KANDIDAT" if (e["enabled"] and e["noisy_candidate"]) else ("GESCHÜTZT" if e["protected"] else "-")
        print(f"  - {e['device']:8s} {e['s_state']:4s} {e['status']:9s} {e['sysfs_node']:20s} [{tag}]")
    return 0


def cmd_sleep_guard(
    enable: bool,
    hibernate_delay: str,
    disable_usb_wake: bool,
    root_dir: Path,
    wakeup_file: Path,
    dry_run: bool,
    as_json: bool,
) -> int:
    """Laptop- & Desktop-Schlaf-Schutz: suspend-then-hibernate gegen s2idle-Entladung + /proc/acpi/wakeup Fehl-Aufwach-Filter."""
    delay = hibernate_delay.strip() or "120min"
    if not re.match(r"^[0-9]+(s|sec|min|m|h|hr)?$", delay):
        delay = "120min"
    sleep_conf = root_dir / "etc" / "systemd" / "sleep.conf.d" / "60-kosmio-sleep-guard.conf"
    logind_conf = root_dir / "etc" / "systemd" / "logind.conf.d" / "60-kosmio-sleep-guard.conf"
    tmpfiles_conf = root_dir / "etc" / "tmpfiles.d" / "60-kosmio-wakeup-filter.conf"

    wakeup_txt = wakeup_file.read_text(encoding="utf-8", errors="replace") if wakeup_file.exists() else ""
    noisy_enabled = [e["device"] for e in parse_acpi_wakeup(wakeup_txt) if e["enabled"] and e["noisy_candidate"]]

    actions: list[dict[str, Any]] = []
    if enable:
        sleep_txt = (
            "# Kosmio OS Laptop- & Desktop-Schlaf-Schutz (verhindert nächtliches s2idle-Entladen)\n"
            "[Sleep]\n"
            "AllowSuspend=yes\n"
            "AllowHibernation=yes\n"
            "AllowSuspendThenHibernate=yes\n"
            f"HibernateDelaySec={delay}\n"
        )
        logind_txt = (
            "# Kosmio OS Laptop-Deckel Schlaf-Schutz (suspend-then-hibernate im Akkubetrieb)\n"
            "[Login]\n"
            "HandleLidSwitch=suspend-then-hibernate\n"
            "HandleLidSwitchExternalPower=suspend\n"
        )
        actions.append({"step": "write_sleep_conf", "target": str(sleep_conf), "executed": False})
        actions.append({"step": "write_logind_conf", "target": str(logind_conf), "executed": False})
        if not dry_run:
            actions[0]["executed"] = _write_root_dropin(sleep_conf, sleep_txt) == 0
            actions[1]["executed"] = _write_root_dropin(logind_conf, logind_txt) == 0
        if disable_usb_wake:
            lines = ["# Kosmio OS ACPI Fehl-Aufwach-Filter (USB/XHCI/PCIe im Standby stummschalten, Power/Lid bleiben aktiv)"]
            for dev in noisy_enabled:
                lines.append(f"w /proc/acpi/wakeup - - - - {dev}")
            tmp_txt = "\n".join(lines) + "\n"
            actions.append({"step": "write_wakeup_filter", "target": str(tmpfiles_conf), "devices": noisy_enabled, "executed": False})
            if not dry_run:
                actions[-1]["executed"] = _write_root_dropin(tmpfiles_conf, tmp_txt) == 0
                if root_dir == Path("/") and wakeup_file == Path("/proc/acpi/wakeup"):
                    for dev in noisy_enabled:
                        subprocess.run(elevate_cmd(["sh", "-c", f"echo {dev} > /proc/acpi/wakeup"]), check=False)
    else:
        for step_name, path in (("remove_sleep_conf", sleep_conf), ("remove_logind_conf", logind_conf), ("remove_wakeup_filter", tmpfiles_conf)):
            actions.append({"step": step_name, "target": str(path), "executed": False})
            if not dry_run:
                actions[-1]["executed"] = _remove_root_dropin(path) == 0

    payload = {
        "tool": "Kosmio Laptop- & Desktop-Schlaf-Schutz",
        "enabled": enable,
        "hibernate_delay": delay,
        "disable_usb_wake": disable_usb_wake,
        "noisy_wakeup_devices": noisy_enabled,
        "root_dir": str(root_dir),
        "dry_run": dry_run,
        "actions": actions,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio OS Schlaf-Schutz ({'AKTIVIERT' if enable else 'DEAKTIVIERT'}) ===")
    print(f"Hibernate-Verzögerung   : {delay}")
    print(f"Gefilterte Wakeup-Geräte: {', '.join(noisy_enabled) if noisy_enabled else 'keine aktiven Störquellen'}")
    for a in actions:
        tag = "DRY-RUN" if dry_run else ("OK" if a["executed"] else "FEHLER")
        print(f"  [{tag}] {a['step']} -> {a['target']}")
    return 0


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def find_battery_threshold_files() -> list[Path]:
    root = Path("/sys/class/power_supply")
    if not root.exists():
        return []
    found: list[Path] = []
    for bat in sorted(root.glob("BAT*")):
        for name in ("charge_control_end_threshold", "charge_stop_threshold"):
            p = bat / name
            if p.exists():
                found.append(p)
    return found


def detect_gpus() -> list[str]:
    if shutil.which("lspci"):
        p = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return [ln.split(": ", 1)[-1] for ln in p.stdout.splitlines() if "VGA" in ln or "3D controller" in ln]
    return []


def cmd_status(as_json: bool) -> int:
    active_profile = "balanced"
    if shutil.which("powerprofilesctl"):
        p = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, check=False)
        if p.returncode == 0 and p.stdout.strip():
            active_profile = p.stdout.strip()

    bats: list[dict[str, Any]] = []
    ps_root = Path("/sys/class/power_supply")
    if ps_root.exists():
        for bat in sorted(ps_root.glob("BAT*")):
            cap_f = bat / "capacity"
            st_f = bat / "status"
            th_f = bat / "charge_control_end_threshold"
            bats.append(
                {
                    "name": bat.name,
                    "capacity_pct": int(cap_f.read_text(encoding="utf-8").strip()) if cap_f.exists() else None,
                    "status": st_f.read_text(encoding="utf-8").strip() if st_f.exists() else "unknown",
                    "charge_limit_pct": int(th_f.read_text(encoding="utf-8").strip()) if th_f.exists() else None,
                }
            )

    gpus = detect_gpus()
    payload: dict[str, Any] = {
        "tool": "Kosmio Laptop- & Energie-Center",
        "power_profile": active_profile,
        "ppd_installed": bool(shutil.which("powerprofilesctl")),
        "batteries": bats,
        "gpus": gpus,
        "hybrid_gpu_detected": len(gpus) >= 2,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Laptop- & Energie-Center ===")
    print(f"Aktives Energieprofil : {active_profile}")
    print(f"Erkannte GPUs ({len(gpus)})     : {', '.join(gpus) if gpus else 'Standard'}")
    if bats:
        for b in bats:
            print(f"  - {b['name']}: {b['capacity_pct']}% ({b['status']}) | Ladelimit: {b['charge_limit_pct'] or '100'}%")
    else:
        print("  - Netzbetrieb / Desktop-System (kein Akku erkannt)")
    return 0


def cmd_profile(mode: str, dry_run: bool) -> int:
    cmd = ["powerprofilesctl", "set", mode]
    print(f"[Power] Setze Energieprofil: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("powerprofilesctl"):
        print("[FEHLER] powerprofilesctl (power-profiles-daemon) nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_battery_limit(percent: int, dry_run: bool) -> int:
    pct = max(50, min(100, percent))
    rule_txt = (
        f"# Kosmio OS Akkuladelimit ({pct}%)\n"
        f'ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="BAT*", ATTR{{charge_control_end_threshold}}="{pct}"\n'
    )
    print(f"[Power/Akku] Setze Hardware-Akkuladelimit auf {pct}% (Akkuschonmodus)...")
    if dry_run:
        print(f"  [DRY-RUN] Schreibe /etc/udev/rules.d/70-kosmio-battery-limit.rules ({pct}%)")
        return 0

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
        tmp.write(rule_txt)
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), "/etc/udev/rules.d/70-kosmio-battery-limit.rules"]), check=False)
    finally:
        tmp_path.unlink(missing_ok=True)

    for th_file in find_battery_threshold_files():
        subprocess.run(elevate_cmd(["sh", "-c", f"echo {pct} > {th_file}"]), check=False)
    print(f"[Power/Akku] Akkuladelimit {pct}% gespeichert.")
    return 0


def cmd_gpu_mode(mode: str, dry_run: bool) -> int:
    env_file = Path.home() / ".config" / "environment.d" / "75-kosmio-gpu-mode.conf"
    if mode == "dedicated":
        content = "# Kosmio Hybrid-GPU: Dedizierte GPU bevorzugen\n__NV_PRIME_RENDER_OFFLOAD=1\n__GLX_VENDOR_LIBRARY_NAME=nvidia\nDRI_PRIME=1\n"
    elif mode == "integrated":
        content = "# Kosmio Hybrid-GPU: Integrierte GPU (Energiesparen)\nDRI_PRIME=0\n"
    else:
        content = "# Kosmio Hybrid-GPU: Automatischer Hybrid-/On-Demand-Modus\n__NV_PRIME_RENDER_OFFLOAD_PROVIDER=NVIDIA-G0\n"
    print(f"[Power/GPU] Setze Hybrid-GPU-Modus '{mode}' -> {env_file}")
    if dry_run:
        return 0
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(content, encoding="utf-8")
    print("[Power/GPU] Modus gespeichert (wirksam ab nächster Anmeldung / neuen Apps).")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioPowerApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Power")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Laptop- & Energie-Center")
            win.set_default_size(760, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Energie-Center", subtitle="Leistungsprofile • Hardware-Akkuladelimit (60/80/100 %) • Hybrid-GPU"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Energie- & Akku-Steuerung")

            self.profs = ["power-saver", "balanced", "performance"]
            self.dd_prof = Gtk.DropDown.new_from_strings(["Energiesparen (power-saver)", "Ausbalanciert (balanced)", "Höchstleistung (performance)"])
            r_p = Adw.ActionRow(title="CPU-Energieprofil")
            r_p.add_suffix(self.dd_prof)

            self.limits = [60, 80, 100]
            self.dd_lim = Gtk.DropDown.new_from_strings(["60 % (Dauer-Netzbetrieb)", "80 % (Akku-Schonmodus)", "100 % (Voll-Ladung / Reise)"])
            self.dd_lim.set_selected(1)
            r_l = Adw.ActionRow(title="Hardware-Akkuladelimit (udev)")
            r_l.add_suffix(self.dd_lim)

            self.gmodes = ["hybrid", "integrated", "dedicated"]
            self.dd_gpu = Gtk.DropDown.new_from_strings(["Hybrid (PRIME Offload)", "Integrierte iGPU (Akku)", "Dedizierte dGPU (Leistung)"])
            r_g = Adw.ActionRow(title="Hybrid-GPU-Modus")
            r_g.add_suffix(self.dd_gpu)
            for w in (r_p, r_l, r_g):
                grp.add(w)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_p = Gtk.Button(label="Profil setzen")
            b_p.add_css_class("suggested-action")
            b_p.connect("clicked", lambda *_: (cmd_profile(self.profs[int(self.dd_prof.get_selected())], False), self.lbl.set_text("Energieprofil angewendet.")))
            b_l = Gtk.Button(label="Ladelimit setzen")
            b_l.connect("clicked", lambda *_: (cmd_battery_limit(self.limits[int(self.dd_lim.get_selected())], False), self.lbl.set_text("Ladelimit gespeichert.")))
            b_g = Gtk.Button(label="GPU-Modus setzen")
            b_g.connect("clicked", lambda *_: (cmd_gpu_mode(self.gmodes[int(self.dd_gpu.get_selected())], False), self.lbl.set_text("Hybrid-GPU-Modus gespeichert.")))
            b_bh = Gtk.Button(label="Geräte-Akku-Zentrale")
            b_bh.connect("clicked", lambda *_: subprocess.Popen([shutil.which("kosmio-battery-hub") or "kosmio-battery-hub", "--gui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) if shutil.which("kosmio-battery-hub") else None)
            b_sg = Gtk.Button(label="Schlaf-Schutz aktivieren")
            b_sg.connect("clicked", lambda *_: (cmd_sleep_guard(True, "120min", True, Path("/"), Path("/proc/acpi/wakeup"), False, False), self.lbl.set_text("Schlaf-Schutz (suspend-then-hibernate + USB-Wakeup-Filter) aktiviert.")))
            for b in (b_p, b_l, b_g, b_sg, b_bh):
                row.append(b)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioPowerApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-power", description="Kosmio OS Laptop- & Energie-Center")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Energie-Center öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Energieprofil, Akkus & Hybrid-GPU anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_pr = sub.add_parser("profile", help="Energieprofil umschalten")
    p_pr.add_argument("--mode", choices=["power-saver", "balanced", "performance"], default="balanced")

    p_bl = sub.add_parser("battery-limit", help="Hardware-Ladelimit (z. B. 80%%) setzen")
    p_bl.add_argument("--percent", type=int, default=80)

    p_gm = sub.add_parser("gpu-mode", help="Hybrid-GPU-Modus konfigurieren")
    p_gm.add_argument("--mode", choices=["hybrid", "integrated", "dedicated"], default="hybrid")

    p_ws = sub.add_parser("wakeup-status", help="ACPI-Aufwachquellen (/proc/acpi/wakeup) analysieren")
    p_ws.add_argument("--wakeup-file", default="/proc/acpi/wakeup", help="Pfad zu /proc/acpi/wakeup")
    p_ws.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sg = sub.add_parser("sleep-guard", help="Laptop- & Desktop-Schlaf-Schutz (suspend-then-hibernate & USB-Wakeup-Filter)")
    p_sg.add_argument("--disable", action="store_true", help="Schlaf-Schutz-Drop-ins wieder entfernen")
    p_sg.add_argument("--delay", default="120min", help="Verzögerung bis Hibernate (Standard: 120min)")
    p_sg.add_argument("--disable-usb-wake", action="store_true", help="Aktive USB-/XHCI-/PCIe-Fehl-Aufwachquellen filtern")
    p_sg.add_argument("--root-dir", default="/", help="Ziel-Root-Verzeichnis (Standard: /)")
    p_sg.add_argument("--wakeup-file", default="/proc/acpi/wakeup", help="Pfad zu /proc/acpi/wakeup")
    p_sg.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Power] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)
    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "profile":
        return cmd_profile(args.mode, args.dry_run)
    if args.command == "battery-limit":
        return cmd_battery_limit(args.percent, args.dry_run)
    if args.command == "gpu-mode":
        return cmd_gpu_mode(args.mode, args.dry_run)
    if args.command == "wakeup-status":
        return cmd_wakeup_status(Path(args.wakeup_file), args.json)
    if args.command == "sleep-guard":
        return cmd_sleep_guard(
            enable=not args.disable,
            hibernate_delay=args.delay,
            disable_usb_wake=args.disable_usb_wake,
            root_dir=Path(args.root_dir),
            wakeup_file=Path(args.wakeup_file),
            dry_run=args.dry_run,
            as_json=args.json,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

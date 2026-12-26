#!/usr/bin/env python3
"""
Kosmio OS Geräte-Akku-Zentrale (kosmio-battery-hub)

Alle Akkus auf einen Blick — 0 neue Arch-Pakete (`upower`, `/sys/class/power_supply`, `notify-send` im ISO):
  - Laptop-Akku (Ladestand, Gesundheit/Capacity-Ratio, Ladezyklen, Status)
  - Peripherie-Akkus via UPower & Linux `power_supply`: Bluetooth-Kopfhörer, Funkmaus, Tastatur,
    DualSense-/Xbox-Controller, Grafiktablett & USV
  - Automatische Desktop-Warnung bei niedrigem Akkustand (`check-alerts --threshold 15`)
    inkl. 1-Klick `systemd --user` Überwachungs-Timer (`enable-alerts`) + GTK4-Dashboard
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def _read_txt(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def scan_sysfs_batteries(sysfs_root: Path = Path("/sys")) -> list[dict[str, Any]]:
    ps_dir = sysfs_root / "class" / "power_supply"
    if not ps_dir.exists():
        return []
    devices: list[dict[str, Any]] = []
    for entry in sorted(ps_dir.iterdir()):
        if not entry.is_dir():
            continue
        ptype = _read_txt(entry / "type").lower()
        cap_raw = _read_txt(entry / "capacity")
        if ptype != "battery" and not cap_raw:
            continue
        try:
            pct = int(cap_raw)
        except ValueError:
            continue
        status = _read_txt(entry / "status") or "Unknown"
        model = _read_txt(entry / "model_name") or entry.name
        mfg = _read_txt(entry / "manufacturer")
        scope = _read_txt(entry / "scope").lower()
        cycles_raw = _read_txt(entry / "cycle_count")
        cycles = int(cycles_raw) if cycles_raw.isdigit() else None

        health_pct: float | None = None
        for full_f, des_f in (("energy_full", "energy_full_design"), ("charge_full", "charge_full_design")):
            fv, dv = _read_txt(entry / full_f), _read_txt(entry / des_f)
            if fv.isdigit() and dv.isdigit() and int(dv) > 0:
                health_pct = round(min(100.0, int(fv) * 100.0 / int(dv)), 1)
                break

        kind = "peripherie" if scope == "device" or any(k in entry.name.lower() for k in ("hid", "ps-controller", "sony", "wacom", "bluetooth")) else "system"
        label = " ".join(x for x in (mfg, model) if x).strip() or entry.name
        devices.append(
            {
                "id": entry.name,
                "label": label,
                "kind": kind,
                "percentage": max(0, min(100, pct)),
                "status": status,
                "cycles": cycles,
                "health_pct": health_pct,
            }
        )
    return devices


def parse_upower_dump(raw: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    blocks = raw.split("Device: ")
    for blk in blocks[1:]:
        lines = blk.splitlines()
        dev_id = lines[0].strip().rsplit("/", 1)[-1]
        if "DisplayDevice" in dev_id or "line_power" in dev_id:
            continue
        m_pct = re.search(r"percentage:\s*(\d+)%", blk)
        if not m_pct:
            continue
        m_mod = re.search(r"model:\s*(.+)", blk)
        m_st = re.search(r"state:\s*(.+)", blk)
        m_cap = re.search(r"capacity:\s*([\d.]+)%", blk)
        pct = int(m_pct.group(1))
        label = m_mod.group(1).strip() if m_mod else dev_id
        kind = "system" if dev_id.startswith("battery_BAT") else "peripherie"
        devices.append(
            {
                "id": dev_id,
                "label": label,
                "kind": kind,
                "percentage": pct,
                "status": m_st.group(1).strip() if m_st else "unknown",
                "cycles": None,
                "health_pct": round(float(m_cap.group(1)), 1) if m_cap else None,
            }
        )
    return devices


def collect_batteries(sysfs_root: Path = Path("/sys"), include_upower: bool = True) -> list[dict[str, Any]]:
    devs = scan_sysfs_batteries(sysfs_root)
    seen = {d["id"].lower() for d in devs}
    if include_upower and sysfs_root == Path("/") / "sys" and shutil.which("upower"):
        res = subprocess.run(["upower", "--dump"], capture_output=True, text=True, check=False, timeout=5)
        for u in parse_upower_dump(res.stdout):
            if u["id"].lower() not in seen:
                devs.append(u)
                seen.add(u["id"].lower())
    return devs


def cmd_status(as_json: bool, threshold: int, sysfs_root: Path) -> int:
    devs = collect_batteries(sysfs_root, include_upower=(sysfs_root == Path("/sys")))
    low = [d for d in devs if d["percentage"] <= threshold and d["status"].lower() not in ("charging", "full")]
    payload = {
        "tool": "Kosmio OS Geräte-Akku-Zentrale",
        "upower_installed": bool(shutil.which("upower")),
        "threshold_pct": threshold,
        "device_count": len(devs),
        "low_battery_count": len(low),
        "devices": devs,
        "low_devices": low,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio OS Geräte-Akku-Zentrale ({len(devs)} Akkus • Warnschwelle: {threshold}%) ===")
    for d in devs:
        hlth = f" | Gesundheit: {d['health_pct']}%" if d.get("health_pct") is not None else ""
        cyc = f" | Zyklen: {d['cycles']}" if d.get("cycles") is not None else ""
        warn = " [NIEDRIG!]" if d in low else ""
        print(f"  - [{d['kind']:<10}] {d['label']}: {d['percentage']}% ({d['status']}{hlth}{cyc}){warn}")
    return 0


def cmd_check_alerts(threshold: int, sysfs_root: Path, dry_run: bool, as_json: bool) -> int:
    devs = collect_batteries(sysfs_root, include_upower=(sysfs_root == Path("/sys")))
    alerts = [d for d in devs if d["percentage"] <= threshold and d["status"].lower() not in ("charging", "full")]
    for d in alerts:
        msg = f"{d['label']} hat nur noch {d['percentage']}% Akku!"
        if not as_json:
            print(f"[Akku-Warnung] {msg}")
        if not dry_run and shutil.which("notify-send"):
            subprocess.run(["notify-send", "-u", "critical", "Kosmio Akku-Warnung", msg], check=False)
    if as_json:
        print(json.dumps({"threshold_pct": threshold, "alert_count": len(alerts), "alerts": alerts}, indent=2, ensure_ascii=False))
    elif not alerts:
        print(f"[Akku-Zentrale] Alle {len(devs)} Geräte über {threshold}%.")
    return 0


def cmd_configure_timer(enable: bool, threshold: int, dry_run: bool, home: Path | None) -> int:
    u_dir = (home or Path.home()) / ".config" / "systemd" / "user"
    svc = u_dir / "kosmio-battery-alerts.service"
    tmr = u_dir / "kosmio-battery-alerts.timer"
    print(f"[Akku-Zentrale] Warn-Timer (<={threshold}%): {'AKTIVIEREN' if enable else 'DEAKTIVIEREN'} -> {tmr}")
    if dry_run:
        return 0
    if enable:
        u_dir.mkdir(parents=True, exist_ok=True)
        svc.write_text(
            "[Unit]\nDescription=Kosmio OS Geräte-Akku-Warnung\n\n"
            f"[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-battery-hub check-alerts --threshold {int(threshold)}\n",
            encoding="utf-8",
            newline="\n",
        )
        tmr.write_text(
            "[Unit]\nDescription=Kosmio OS Geräte-Akku-Überwachung (alle 10 Minuten)\n\n"
            "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=10min\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n",
            encoding="utf-8",
            newline="\n",
        )
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
            subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-battery-alerts.timer"], check=False)
    else:
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "disable", "--now", "kosmio-battery-alerts.timer"], check=False)
        for p in (svc, tmr):
            if p.exists():
                p.unlink()
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBatteryHubApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.BatteryHub")
            self.rows: list[Any] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Geräte-Akku-Zentrale")
            win.set_default_size(820, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Geräte-Akku-Zentrale", subtitle="Laptop • Bluetooth-Kopfhörer • Funkmaus • DualSense/Xbox-Controller • Grafiktablett"))
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_ref = Gtk.Button(label="Akkus neu scannen")
            b_ref.connect("clicked", lambda *_: self._refresh())
            b_tmr = Gtk.Button(label="< 15 % Akku-Warn-Timer aktivieren")
            b_tmr.add_css_class("suggested-action")
            b_tmr.connect("clicked", lambda *_: (cmd_configure_timer(True, 15, False, None), self.lbl.set_text("Akku-Warn-Timer (< 15 %) aktiviert.")))
            bar.append(b_ref)
            bar.append(b_tmr)
            box.append(bar)

            self.grp = Adw.PreferencesGroup(title="Erkannte Akkus & Peripherie-Geräte")
            box.append(self.grp)
            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh()
            win.present()

        def _refresh(self) -> None:
            for r in self.rows:
                self.grp.remove(r)
            self.rows.clear()
            devs = collect_batteries()
            if not devs:
                r = Adw.ActionRow(title="Keine Akkus erkannt", subtitle="Desktop-PC am Netzstrom oder keine Bluetooth/HID-Akkus verbunden")
                self.grp.add(r)
                self.rows.append(r)
                return
            for d in devs:
                hlth = f" • Gesundheit {d['health_pct']}%" if d.get("health_pct") is not None else ""
                cyc = f" • {d['cycles']} Zyklen" if d.get("cycles") is not None else ""
                r = Adw.ActionRow(title=f"{d['label']} — {d['percentage']}%", subtitle=f"{d['kind'].title()} • {d['status']}{hlth}{cyc}")
                self.grp.add(r)
                self.rows.append(r)

    return int(KosmioBatteryHubApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-battery-hub", description="Kosmio OS Geräte-Akku-Zentrale")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Alle System- & Peripherie-Akkus anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--threshold", type=int, default=15)
    p_st.add_argument("--sysfs", type=Path, default=Path("/sys"))

    p_ca = sub.add_parser("check-alerts", help="Prüft alle Geräte gegen Warnschwelle und sendet Benachrichtigung")
    p_ca.add_argument("--threshold", type=int, default=15)
    p_ca.add_argument("--sysfs", type=Path, default=Path("/sys"))
    p_ca.add_argument("--json", action="store_true")

    p_en = sub.add_parser("enable-alerts", help="Aktiviert 10-Minuten systemd --user Akku-Warn-Timer")
    p_en.add_argument("--threshold", type=int, default=15)
    p_en.add_argument("--home", type=Path, default=None)

    p_ds = sub.add_parser("disable-alerts", help="Deaktiviert den Akku-Warn-Timer")
    p_ds.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[BatteryHub] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, 15, Path("/sys"))

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "threshold", 15), getattr(args, "sysfs", Path("/sys")))
    if args.command == "check-alerts":
        return cmd_check_alerts(args.threshold, args.sysfs, args.dry_run, args.json)
    if args.command == "enable-alerts":
        return cmd_configure_timer(True, args.threshold, args.dry_run, args.home)
    if args.command == "disable-alerts":
        return cmd_configure_timer(False, 15, args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

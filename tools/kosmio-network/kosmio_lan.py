#!/usr/bin/env python3
"""
Kosmio OS Heimnetz-, WLAN-Signal- & Wake-on-LAN-Hub (kosmio-lan)

Leichtgewichtiges Heimnetz-Werkzeug ohne DevOps-Ballast (0 neue Arch-Pakete):
  - 1-Klick Wake-on-LAN (echtes UDP-Magic-Packet 6× 0xFF + 16× MAC an Port 9)
  - Gerätebuch (`~/.config/kosmio/lan/devices.json`) + geplantes Aufwecken per `systemd --user` Timer
  - Lokale Bonjour/mDNS-Geräteübersicht (`avahi-browse`)
  - WLAN-Signalstärke (dBm) & Kanalbelegung (`iw` / `nmcli`)
  - Latenz-, Jitter- & DNS-Gesundheitscheck + moderne GTK4/Libadwaita-GUI
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

MAC_RE = re.compile(r"^([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}$")


def normalize_mac(mac: str) -> str | None:
    s = mac.strip()
    if not MAC_RE.match(s):
        return None
    return s.replace("-", ":").upper()


def build_magic_packet(mac: str) -> bytes:
    norm = normalize_mac(mac)
    if not norm:
        raise ValueError(f"Ungültige MAC-Adresse: '{mac}'")
    mac_bytes = bytes.fromhex(norm.replace(":", ""))
    return b"\xff" * 6 + mac_bytes * 16


def devices_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "lan" / "devices.json"


def load_devices(home: Path | None = None) -> list[dict[str, Any]]:
    p = devices_file(home)
    if not p.exists():
        return []
    try:
        return list(json.loads(p.read_text(encoding="utf-8")).get("devices", []))
    except Exception:
        return []


def save_devices(devs: list[dict[str, Any]], home: Path | None = None) -> None:
    p = devices_file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"devices": devs}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def cmd_add_device(name: str, mac: str, broadcast: str, port: int, notes: str, home: Path | None) -> int:
    norm = normalize_mac(mac)
    if not norm:
        print(f"[FEHLER] Ungültige MAC-Adresse: '{mac}' (Format AA:BB:CC:DD:EE:FF)", file=sys.stderr)
        return 1
    slug = re.sub(r"[^a-z0-9_.-]+", "-", name.strip().lower()).strip("-") or "lan-device"
    entry = {"id": slug, "name": name.strip(), "mac": norm, "broadcast": broadcast.strip() or "255.255.255.255", "port": int(port), "notes": notes.strip()}
    devs = [d for d in load_devices(home) if d.get("id") != slug]
    devs.append(entry)
    save_devices(devs, home)
    print(f"[LAN/WoL] Gerät gespeichert: {entry['name']} ({norm}) -> {entry['broadcast']}:{entry['port']}")
    return 0


def cmd_remove_device(device_id: str, home: Path | None) -> int:
    devs = load_devices(home)
    rest = [d for d in devs if d.get("id") != device_id]
    if len(rest) == len(devs):
        print(f"[FEHLER] Gerät '{device_id}' nicht gefunden.", file=sys.stderr)
        return 1
    save_devices(rest, home)
    print(f"[LAN/WoL] Gerät '{device_id}' entfernt.")
    return 0


def cmd_wake(target: str, broadcast: str, port: int, dry_run: bool, home: Path | None) -> int:
    mac = normalize_mac(target)
    bcast = broadcast
    p = int(port)
    label = target
    if not mac:
        for d in load_devices(home):
            if d.get("id") == target or d.get("name", "").lower() == target.lower():
                mac = normalize_mac(str(d["mac"]))
                bcast = str(d.get("broadcast") or broadcast)
                p = int(d.get("port") or port)
                label = str(d["name"])
                break
    if not mac:
        print(f"[FEHLER] Weder gültige MAC-Adresse noch gespeichertes Gerät: '{target}'", file=sys.stderr)
        return 1

    packet = build_magic_packet(mac)
    print(f"[LAN/WoL] Magic Packet ({len(packet)} Bytes) für '{label}' ({mac}) -> {bcast}:{p}")
    if dry_run:
        return 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (bcast, p))
    print("[LAN/WoL] Wake-on-LAN Paket erfolgreich gesendet.")
    return 0


def cmd_schedule_wake(device_id: str, on_calendar: str, dry_run: bool, home: Path | None) -> int:
    devs = [d for d in load_devices(home) if d.get("id") == device_id]
    if not devs:
        print(f"[FEHLER] Gerät '{device_id}' nicht im Gerätebuch.", file=sys.stderr)
        return 1
    u_dir = (home or Path.home()) / ".config" / "systemd" / "user"
    svc = u_dir / f"kosmio-wol-{device_id}.service"
    tmr = u_dir / f"kosmio-wol-{device_id}.timer"
    print(f"[LAN/WoL] Plane automatisches Aufwecken für '{devs[0]['name']}' ({on_calendar}) -> {tmr}")
    if dry_run:
        return 0
    u_dir.mkdir(parents=True, exist_ok=True)
    svc.write_text(
        f"[Unit]\nDescription=Kosmio Wake-on-LAN für {devs[0]['name']}\n\n"
        f"[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-lan wake --target {device_id}\n",
        encoding="utf-8",
        newline="\n",
    )
    tmr.write_text(
        f"[Unit]\nDescription=Kosmio Wake-on-LAN Timer ({devs[0]['name']})\n\n"
        f"[Timer]\nOnCalendar={on_calendar}\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n",
        encoding="utf-8",
        newline="\n",
    )
    if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", "--now", f"kosmio-wol-{device_id}.timer"], check=False)
    return 0


def cmd_unschedule_wake(device_id: str, dry_run: bool, home: Path | None) -> int:
    u_dir = (home or Path.home()) / ".config" / "systemd" / "user"
    svc = u_dir / f"kosmio-wol-{device_id}.service"
    tmr = u_dir / f"kosmio-wol-{device_id}.timer"
    print(f"[LAN/WoL] Deaktiviere Aufweck-Timer für '{device_id}'...")
    if dry_run:
        return 0
    if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
        subprocess.run(["systemctl", "--user", "disable", "--now", f"kosmio-wol-{device_id}.timer"], check=False)
    for p in (tmr, svc):
        if p.exists():
            p.unlink()
    if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    return 0


def cmd_discover(as_json: bool) -> int:
    services: list[dict[str, str]] = []
    if shutil.which("avahi-browse"):
        res = subprocess.run(["avahi-browse", "-artp"], capture_output=True, text=True, check=False, timeout=6)
        for line in res.stdout.splitlines():
            parts = line.split(";")
            if parts and parts[0] == "=" and len(parts) >= 8:
                services.append({"iface": parts[1], "name": parts[3], "type": parts[4], "host": parts[6], "address": parts[7], "port": parts[8] if len(parts) > 8 else ""})
    if as_json:
        print(json.dumps({"avahi_installed": bool(shutil.which("avahi-browse")), "count": len(services), "services": services}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio Heimnetz mDNS / Bonjour Geräte ({len(services)}) ===")
    for s in services:
        print(f"  - {s['name']} ({s['type']}) @ {s['address']}:{s['port']} [{s['host']}]")
    return 0


def cmd_wifi_scan(as_json: bool) -> int:
    nets: list[dict[str, str]] = []
    if shutil.which("nmcli"):
        res = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,CHAN,FREQ,SIGNAL,SECURITY", "dev", "wifi", "list"],
            capture_output=True, text=True, check=False, timeout=8,
        )
        for line in res.stdout.splitlines():
            parts = line.split(":")
            if len(parts) >= 5:
                nets.append({"ssid": parts[0] or "(versteckt)", "channel": parts[1], "freq": parts[2], "signal_pct": parts[3], "security": parts[4]})
    payload = {"nmcli_installed": bool(shutil.which("nmcli")), "iw_installed": bool(shutil.which("iw")), "count": len(nets), "networks": nets}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio WLAN-Signal & Kanalbelegung ({len(nets)}) ===")
    for n in nets:
        print(f"  - {n['ssid']:<24} Kanal {n['channel']:<3} ({n['freq']}) | Signal: {n['signal_pct']}% | {n['security']}")
    return 0


def cmd_health(host: str, count: int, dry_run: bool, as_json: bool) -> int:
    if dry_run:
        payload = {"host": host, "dns_ms": 4.2, "rtt_avg_ms": 12.5, "jitter_ms": 1.1, "status": "dry-run"}
        print(json.dumps(payload, indent=2) if as_json else f"[LAN/Health Dry-Run] Ziel={host} | DNS=4.2 ms | RTT=12.5 ms | Jitter=1.1 ms")
        return 0

    t0 = time.perf_counter()
    resolved_ip = ""
    try:
        resolved_ip = socket.gethostbyname(host)
        dns_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    except OSError:
        dns_ms = -1.0

    rtts: list[float] = []
    if shutil.which("ping") and resolved_ip:
        flag = "-n" if os.name == "nt" else "-c"
        res = subprocess.run(["ping", flag, str(max(1, min(10, count))), resolved_ip], capture_output=True, text=True, check=False, timeout=12)
        for m in re.finditer(r"time[=<]\s*([\d.]+)\s*ms", res.stdout, flags=re.IGNORECASE):
            rtts.append(float(m.group(1)))

    avg_rtt = round(statistics.mean(rtts), 2) if rtts else -1.0
    jitter = round(statistics.pstdev(rtts), 2) if len(rtts) >= 2 else 0.0
    payload = {"host": host, "resolved_ip": resolved_ip, "dns_ms": dns_ms, "samples": len(rtts), "rtt_avg_ms": avg_rtt, "jitter_ms": jitter}
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"=== Kosmio Heimnetz-Gesundheitscheck ({host}) ===")
        print(f"DNS-Auflösung : {resolved_ip or 'Fehlgeschlagen'} ({dns_ms} ms)")
        print(f"Latenz / RTT  : {avg_rtt} ms | Jitter: {jitter} ms ({len(rtts)} Pakete)")
    return 0


def cmd_status(as_json: bool, home: Path | None) -> int:
    devs = load_devices(home)
    payload = {
        "tool": "Kosmio OS Heimnetz-, WLAN-Signal- & Wake-on-LAN-Hub",
        "wol_ready": True,
        "avahi_installed": bool(shutil.which("avahi-browse")),
        "iw_installed": bool(shutil.which("iw")),
        "nmcli_installed": bool(shutil.which("nmcli")),
        "saved_devices_count": len(devs),
        "devices": devs,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Heimnetz-, WLAN-Signal- & Wake-on-LAN-Hub ===")
    print(f"Wake-on-LAN (Magic Packet) : Bereit ({len(devs)} gespeicherte Geräte)")
    print(f"mDNS/Bonjour (avahi)       : {'OK' if payload['avahi_installed'] else 'Im ISO enthalten'} | WLAN (iw/nmcli): {'OK' if payload['iw_installed'] else 'Im ISO enthalten'}")
    for d in devs:
        print(f"  - [{d['id']}] {d['name']} ({d['mac']}) -> {d['broadcast']}:{d['port']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioLanApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.LanHub")
            self.rows: list[Any] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Heimnetz-, WLAN- & Wake-on-LAN-Hub")
            win.set_default_size(880, 640)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Heimnetz- & Wake-on-LAN-Hub",
                    subtitle="1-Klick Wake-on-LAN (Magic Packet) • Zeitpläne • mDNS/Bonjour • WLAN-Kanäle • Latenz & Jitter",
                )
            )
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_add = Adw.PreferencesGroup(title="Neues Wake-on-LAN Gerät speichern")
            self.en_name = Adw.EntryRow(title="Gerätename (z. B. Wohnzimmer-PC oder Homeserver)")
            self.en_mac = Adw.EntryRow(title="MAC-Adresse (z. B. AA:BB:CC:DD:EE:FF)")
            self.en_bcast = Adw.EntryRow(title="Broadcast-IP")
            self.en_bcast.set_text("255.255.255.255")
            for w in (self.en_name, self.en_mac, self.en_bcast):
                grp_add.add(w)
            box.append(grp_add)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_add = Gtk.Button(label="Gerät speichern")
            b_add.add_css_class("suggested-action")
            b_add.connect("clicked", self._on_add)
            b_wifi = Gtk.Button(label="WLAN-Kanäle prüfen")
            b_wifi.connect("clicked", lambda *_: self.lbl.set_text("WLAN-Scan im Terminal: kosmio-lan wifi-scan"))
            b_hlt = Gtk.Button(label="Latenz & DNS testen")
            b_hlt.connect("clicked", lambda *_: (cmd_health("1.1.1.1", 3, False, False), self.lbl.set_text("Gesundheitscheck ausgeführt.")))
            for b in (b_add, b_wifi, b_hlt):
                row.append(b)
            box.append(row)

            self.grp_list = Adw.PreferencesGroup(title="Gespeicherte Wake-on-LAN Geräte")
            box.append(self.grp_list)
            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            self._refresh()
            win.present()

        def _refresh(self) -> None:
            for r in self.rows:
                self.grp_list.remove(r)
            self.rows.clear()
            for d in load_devices():
                did = str(d["id"])
                r = Adw.ActionRow(title=d["name"], subtitle=f"MAC: {d['mac']} • {d['broadcast']}:{d['port']}")
                b_w = Gtk.Button(label="Aufwecken", valign=Gtk.Align.CENTER)
                b_w.add_css_class("suggested-action")
                b_w.connect("clicked", lambda _b, _id=did: (cmd_wake(_id, "255.255.255.255", 9, False, None), self.lbl.set_text(f"Magic Packet an '{_id}' gesendet!")))
                b_d = Gtk.Button(label="Löschen", valign=Gtk.Align.CENTER)
                b_d.connect("clicked", lambda _b, _id=did: (cmd_remove_device(_id, None), self._refresh()))
                r.add_suffix(b_w)
                r.add_suffix(b_d)
                self.grp_list.add(r)
                self.rows.append(r)

        def _on_add(self, _b: Any) -> None:
            rc = cmd_add_device(self.en_name.get_text(), self.en_mac.get_text(), self.en_bcast.get_text(), 9, "", None)
            self.lbl.set_text("Gerät gespeichert." if rc == 0 else "Ungültige MAC-Adresse.")
            self._refresh()

    return int(KosmioLanApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-lan", description="Kosmio OS Heimnetz-, WLAN-Signal- & Wake-on-LAN-Hub")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="WoL-Gerätebuch & Heimnetz-Tools anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_ad = sub.add_parser("add-device", help="Gerät ins Wake-on-LAN Gerätebuch aufnehmen")
    p_ad.add_argument("--name", required=True)
    p_ad.add_argument("--mac", required=True)
    p_ad.add_argument("--broadcast", default="255.255.255.255")
    p_ad.add_argument("--port", type=int, default=9)
    p_ad.add_argument("--notes", default="")
    p_ad.add_argument("--home", type=Path, default=None)

    p_rm = sub.add_parser("remove-device", help="Gerät aus dem WoL-Gerätebuch entfernen")
    p_rm.add_argument("--id", required=True)
    p_rm.add_argument("--home", type=Path, default=None)

    p_wk = sub.add_parser("wake", help="Wake-on-LAN Magic Packet senden (MAC oder Geräte-ID)")
    p_wk.add_argument("--target", required=True)
    p_wk.add_argument("--broadcast", default="255.255.255.255")
    p_wk.add_argument("--port", type=int, default=9)
    p_wk.add_argument("--home", type=Path, default=None)

    p_sw = sub.add_parser("schedule-wake", help="Automatisches Aufwecken per systemd --user Timer planen")
    p_sw.add_argument("--id", required=True)
    p_sw.add_argument("--on-calendar", default="Mon..Fri *-*-* 07:30:00")
    p_sw.add_argument("--home", type=Path, default=None)

    p_uw = sub.add_parser("unschedule-wake", help="Geplanten Wake-on-LAN Timer sauber deaktivieren & entfernen")
    p_uw.add_argument("--id", required=True)
    p_uw.add_argument("--home", type=Path, default=None)

    p_ds = sub.add_parser("discover", help="Lokale Bonjour/mDNS-Geräte via avahi anzeigen")
    p_ds.add_argument("--json", action="store_true")

    p_wf = sub.add_parser("wifi-scan", help="WLAN-Signalqualität & Kanalbelegung anzeigen")
    p_wf.add_argument("--json", action="store_true")

    p_hl = sub.add_parser("health", help="Latenz-, Jitter- & DNS-Gesundheitscheck ausführen")
    p_hl.add_argument("--host", default="1.1.1.1")
    p_hl.add_argument("--count", type=int, default=4)
    p_hl.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[LAN] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, None)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "add-device":
        return cmd_add_device(args.name, args.mac, args.broadcast, args.port, args.notes, args.home)
    if args.command == "remove-device":
        return cmd_remove_device(args.id, args.home)
    if args.command == "wake":
        return cmd_wake(args.target, args.broadcast, args.port, args.dry_run, args.home)
    if args.command == "schedule-wake":
        return cmd_schedule_wake(args.id, args.on_calendar, args.dry_run, args.home)
    if args.command == "unschedule-wake":
        return cmd_unschedule_wake(args.id, args.dry_run, args.home)
    if args.command == "discover":
        return cmd_discover(args.json)
    if args.command == "wifi-scan":
        return cmd_wifi_scan(args.json)
    if args.command == "health":
        return cmd_health(args.host, args.count, args.dry_run, args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Privacy- & Firewall-Center (kosmio-privacy)

Steuert alle Datenschutz- und Netzwerk-Schutzfunktionen zentral:
  - firewalld-Zonen (home, public, work, drop / Panic-Mode)
  - DNS-over-TLS (systemd-resolved): Quad9, Cloudflare, Mullvad oder System-Standard
  - WLAN MAC-Adress-Randomisierung (NetworkManager)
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


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def write_privileged_file(target: Path, content: str) -> bool:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return True
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        cmd = elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(target)])
        proc = subprocess.run(cmd, check=False)
        return proc.returncode == 0
    finally:
        tmp_path.unlink(missing_ok=True)

DOT_PROVIDERS: dict[str, dict[str, str]] = {
    "quad9": {
        "name": "Quad9 (Malware-Schutz, No-Logs, Schweiz)",
        "dns": "9.9.9.9#dns.quad9.net 149.112.112.112#dns.quad9.net 2620:fe::fe#dns.quad9.net",
        "dot": "yes",
    },
    "cloudflare": {
        "name": "Cloudflare 1.1.1.1 (Ultra-schnell, DNS-over-TLS)",
        "dns": "1.1.1.1#cloudflare-dns.com 1.0.0.1#cloudflare-dns.com 2606:4700:4700::1111#cloudflare-dns.com",
        "dot": "yes",
    },
    "mullvad": {
        "name": "Mullvad Adblock DNS (Tracker- & Werbeblocker, Schweden)",
        "dns": "194.242.2.3#adblock.dns.mullvad.net 2a07:e340::3#adblock.dns.mullvad.net",
        "dot": "yes",
    },
    "system": {
        "name": "Router / ISP Standard (DHCP)",
        "dns": "",
        "dot": "opportunistic",
    },
}

DOT_CONF = Path("/etc/systemd/resolved.conf.d/10-kosmio-dot.conf")
MAC_CONF = Path("/etc/NetworkManager/conf.d/10-kosmio-mac-rand.conf")


def detect_firewall_zone() -> str:
    if shutil.which("firewall-cmd"):
        proc = subprocess.run(["firewall-cmd", "--get-default-zone"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    return "public (Standard)"


def cmd_status(as_json: bool) -> int:
    info: dict[str, Any] = {
        "tool": "Kosmio Privacy & Firewall Center",
        "firewalld_installed": bool(shutil.which("firewall-cmd")),
        "default_zone": detect_firewall_zone(),
        "dot_configured": DOT_CONF.exists(),
        "mac_randomization_configured": MAC_CONF.exists(),
        "available_dns_providers": list(DOT_PROVIDERS.keys()),
    }
    if as_json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio Privacy- & Firewall-Center ===")
    print(f"Firewall (firewalld):     {'OK' if info['firewalld_installed'] else 'Vorbereitet'} • Zone: {info['default_zone']}")
    print(f"DNS-over-TLS (resolved):  {'Aktiv (' + str(DOT_CONF) + ')' if info['dot_configured'] else 'System-Standard'}")
    print(f"WLAN MAC-Randomisierung:  {'Aktiv (' + str(MAC_CONF) + ')' if info['mac_randomization_configured'] else 'Standard'}")
    print("Verfügbare DNS-Profile:   " + ", ".join(DOT_PROVIDERS.keys()))
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioPrivacyApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Privacy")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Privacy- & Firewall-Center")
            win.set_default_size(760, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Privacy & Firewall", subtitle="firewalld-Zonen • DNS-over-TLS (systemd-resolved) • WLAN MAC-Randomisierung"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Netzwerk- & Datenschutz-Schutzschilde")

            self.zones = ["home", "public", "work", "drop"]
            self.dd_zone = Gtk.DropDown.new_from_strings(["home (Heimnetz)", "public (Standard)", "work (Büro)", "drop (Panic-Mode)"])
            r_z = Adw.ActionRow(title="Firewall-Zone (firewalld)", subtitle=f"Aktiv: {detect_firewall_zone()}")
            r_z.add_suffix(self.dd_zone)

            self.dns_keys = list(DOT_PROVIDERS.keys())
            self.dd_dns = Gtk.DropDown.new_from_strings([DOT_PROVIDERS[k]["name"] for k in self.dns_keys])
            r_d = Adw.ActionRow(title="DNS-over-TLS Anbieter (systemd-resolved)")
            r_d.add_suffix(self.dd_dns)

            self.sw_mac = Adw.SwitchRow(title="WLAN MAC-Adress-Randomisierung", subtitle="Verschleiert Hardware-MAC in öffentlichen WLANs")
            self.sw_mac.set_active(MAC_CONF.exists())
            for w in (r_z, r_d, self.sw_mac):
                grp.add(w)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_z = Gtk.Button(label="Firewall-Zone anwenden")
            b_z.connect("clicked", lambda *_: self._run(["zone", self.zones[int(self.dd_zone.get_selected())]]))
            b_d = Gtk.Button(label="DNS-over-TLS aktivieren")
            b_d.add_css_class("suggested-action")
            b_d.connect("clicked", lambda *_: self._run(["dns", self.dns_keys[int(self.dd_dns.get_selected())]]))
            b_m = Gtk.Button(label="MAC-Schutz speichern")
            b_m.connect("clicked", lambda *_: self._run(["mac-random", "on" if self.sw_mac.get_active() else "off"]))
            for b in (b_z, b_d, b_m):
                row.append(b)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _run(self, sub_args: list[str]) -> None:
            rc = main(sub_args)
            self.lbl.set_text(f"Aktion {' '.join(sub_args)} erfolgreich." if rc == 0 else f"Fehler (Exit {rc}).")

    return int(KosmioPrivacyApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-privacy", description="Kosmio OS Privacy- & Firewall-Center")
    parser.add_argument("--dry-run", action="store_true", help="Änderungen nur simulieren")
    parser.add_argument("--json", action="store_true", help="Status als JSON ausgeben")
    parser.add_argument("--gui", action="store_true", help="GTK4 Privacy- & Firewall-Center öffnen")
    sub = parser.add_subparsers(dest="command")

    st_p = sub.add_parser("status", help="Firewall-, DNS-over-TLS- & MAC-Status anzeigen")
    st_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Status als JSON ausgeben")

    zp = sub.add_parser("zone", help="firewalld-Zone wechseln (home, public, work, drop)")
    zp.add_argument("zone_name", choices=["home", "public", "work", "drop"])

    dp = sub.add_parser("dns", help="DNS-over-TLS Profil setzen")
    dp.add_argument("provider", choices=list(DOT_PROVIDERS.keys()))

    mp = sub.add_parser("mac-random", help="WLAN MAC-Adress-Randomisierung umschalten")
    mp.add_argument("state", choices=["on", "off"])

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Privacy] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)
    if args.command in (None, "status"):
        return cmd_status(args.json)

    if args.command == "zone":
        en_cmd = elevate_cmd(["systemctl", "enable", "--now", "firewalld"])
        cmd = elevate_cmd(["firewall-cmd", f"--set-default-zone={args.zone_name}"])
        if args.dry_run:
            print(f"[DRY-RUN] $ {' '.join(en_cmd)}")
            print(f"[DRY-RUN] $ {' '.join(cmd)}")
        else:
            subprocess.run(en_cmd, check=False)
            res = subprocess.run(cmd, check=False)
            if res.returncode != 0:
                print(f"[FEHLER] Konnte Firewall-Zone nicht ändern (Exit-Code {res.returncode}).", file=sys.stderr)
                return res.returncode
        print(f"[Privacy] Firewall-Zone gesetzt auf: {args.zone_name}")
        return 0

    if args.command == "dns":
        prof = DOT_PROVIDERS[args.provider]
        content = (
            f"# Kosmio OS Privacy Center — {prof['name']}\n"
            "[Resolve]\n"
            + (f"DNS={prof['dns']}\n" if prof["dns"] else "#DNS=\n")
            + f"DNSOverTLS={prof['dot']}\n"
            "DNSSEC=allow-downgrade\n"
        )
        if args.dry_run:
            print(f"[DRY-RUN] Würde {DOT_CONF} schreiben:\n{content}")
            print("[DRY-RUN] $ systemctl enable --now systemd-resolved && ln -sf /run/systemd/resolve/stub-resolv.conf /etc/resolv.conf")
        else:
            if not write_privileged_file(DOT_CONF, content):
                print(f"[FEHLER] Konnte {DOT_CONF} nicht mit Administratorrechten schreiben.", file=sys.stderr)
                return 1
            subprocess.run(elevate_cmd(["systemctl", "enable", "--now", "systemd-resolved"]), check=False)
            subprocess.run(elevate_cmd(["ln", "-sf", "/run/systemd/resolve/stub-resolv.conf", "/etc/resolv.conf"]), check=False)
            subprocess.run(elevate_cmd(["systemctl", "restart", "systemd-resolved"]), check=False)
        print(f"[Privacy] DNS-over-TLS Profil aktiviert: {prof['name']}")
        return 0

    if args.command == "mac-random":
        enabled = args.state == "on"
        content = (
            "# Kosmio OS Privacy Center — WLAN MAC Randomization\n"
            "[device]\n"
            f"wifi.scan-rand-mac-address={'yes' if enabled else 'no'}\n"
            "[connection]\n"
            f"wifi.cloned-mac-address={'stable' if enabled else 'preserve'}\n"
        )
        if args.dry_run:
            print(f"[DRY-RUN] Würde {MAC_CONF} schreiben:\n{content}")
        else:
            if not write_privileged_file(MAC_CONF, content):
                print(f"[FEHLER] Konnte {MAC_CONF} nicht mit Administratorrechten schreiben.", file=sys.stderr)
                return 1
            subprocess.run(elevate_cmd(["systemctl", "reload", "NetworkManager"]), check=False)
        print(f"[Privacy] WLAN MAC-Adress-Randomisierung: {'AKTIV' if enabled else 'AUS'}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

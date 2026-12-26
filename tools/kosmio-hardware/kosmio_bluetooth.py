#!/usr/bin/env python3
"""
Kosmio OS Bluetooth-Audio- & Funk-Zentrale Pro (kosmio-bluetooth)
Copyright © 2026 Thomas Müller (itm)

Löst den klassischen Linux-Bluetooth-Audio-Schmerzpunkt (PipeWire/WirePlumber + BlueZ):
  - 1-Klick Codec- & Profil-Umschaltung: HiFi A2DP (LDAC, aptX HD, AAC, SBC-XQ) vs. Headset HFP/mSBC
  - HiFi-Schutz (WirePlumber Drop-in: bluetooth.autoswitch-to-headset-profile = false)
  - Geräte-Verwaltung via bluetoothctl (connect, disconnect, trust, untrust, block, remove)
  - 1-Klick Bluetooth-Controller- & WirePlumber-Stack-Reset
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

PROFILE_MAP: dict[str, tuple[str, str]] = {
    "a2dp-ldac": ("a2dp-sink-ldac", "HiFi A2DP — Sony LDAC (bis 990 kbps)"),
    "a2dp-aptx-hd": ("a2dp-sink-aptx_hd", "HiFi A2DP — Qualcomm aptX HD"),
    "a2dp-aptx": ("a2dp-sink-aptx", "HiFi A2DP — Qualcomm aptX"),
    "a2dp-aac": ("a2dp-sink-aac", "HiFi A2DP — Apple/AAC"),
    "a2dp-sbc-xq": ("a2dp-sink-sbc_xq", "HiFi A2DP — SBC-XQ (Hohe Bitrate)"),
    "a2dp-sbc": ("a2dp-sink-sbc", "HiFi A2DP — Standard SBC"),
    "hfp-msbc": ("headset-head-unit-msbc", "Headset HFP — mSBC (Mikrofon aktiv, Discord/Calls)"),
    "hfp-cvsd": ("headset-head-unit-cvsd", "Headset HFP — CVSD (Kompatibilitätsmodus)"),
    "off": ("off", "Deaktiviert (Audio getrennt)"),
}


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def default_wp_lock_file() -> Path:
    return Path.home() / ".config" / "wireplumber" / "wireplumber.conf.d" / "60-kosmio-bt-no-autoswitch.conf"


def parse_bluetoothctl_devices(text: str) -> list[dict[str, str]]:
    devices: list[dict[str, str]] = []
    for raw in text.splitlines():
        m = re.match(r"^\s*Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", raw.strip())
        if m:
            devices.append({"mac": m.group(1).upper(), "name": m.group(2).strip()})
    return devices


def parse_pactl_bt_cards(text: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_profiles = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("Card #"):
            if current and "bluez_card" in current.get("name", ""):
                cards.append(current)
            current = {"id": line.split("#", 1)[1].strip(), "name": "", "active_profile": "", "profiles": [], "description": ""}
            in_profiles = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("Name:"):
            current["name"] = stripped.split(":", 1)[1].strip()
            in_profiles = False
        elif stripped.startswith("device.description ="):
            current["description"] = stripped.split("=", 1)[1].strip().strip('"')
        elif stripped.startswith("Active Profile:"):
            current["active_profile"] = stripped.split(":", 1)[1].strip()
            in_profiles = False
        elif stripped == "Profiles:":
            in_profiles = True
        elif stripped.startswith("Ports:") or stripped.startswith("Properties:"):
            in_profiles = False
        elif in_profiles and ":" in stripped:
            prof_name = stripped.split(":", 1)[0].strip()
            if prof_name:
                current["profiles"].append(prof_name)
    if current and "bluez_card" in current.get("name", ""):
        cards.append(current)
    return cards


def collect_status(wp_lock_file: Path | None = None) -> dict[str, Any]:
    lock_file = wp_lock_file or default_wp_lock_file()
    devices: list[dict[str, str]] = []
    if shutil.which("bluetoothctl"):
        p = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            devices = parse_bluetoothctl_devices(p.stdout)
    cards: list[dict[str, Any]] = []
    if shutil.which("pactl"):
        p = subprocess.run(["pactl", "list", "cards"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            cards = parse_pactl_bt_cards(p.stdout)
    hifi_locked = lock_file.exists() and "autoswitch-to-headset-profile = false" in lock_file.read_text(encoding="utf-8", errors="replace")
    return {
        "tool": "Kosmio Bluetooth-Audio- & Funk-Zentrale Pro",
        "bluetoothctl_available": bool(shutil.which("bluetoothctl")),
        "pactl_available": bool(shutil.which("pactl")),
        "hifi_autoswitch_lock": hifi_locked,
        "wp_lock_file": str(lock_file),
        "devices": devices,
        "audio_cards": cards,
        "supported_profiles": {k: {"pipewire_profile": v[0], "label": v[1]} for k, v in PROFILE_MAP.items()},
    }


def cmd_set_profile(card: str, profile_key: str, dry_run: bool) -> int:
    pw_profile = PROFILE_MAP[profile_key][0] if profile_key in PROFILE_MAP else profile_key
    cmd = ["pactl", "set-card-profile", card, pw_profile]
    print(f"[Bluetooth/Audio] Setze PipeWire-Profil: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("pactl"):
        print("[FEHLER] pactl (pipewire-pulse) nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_lock_hifi(state: str, wp_lock_file: Path, dry_run: bool) -> int:
    if state == "on":
        content = (
            "# Kosmio OS Bluetooth HiFi-Schutz (verhindert automatisches Umschalten auf HFP-Blechdosen-Audio)\n"
            "wireplumber.settings = {\n"
            "  bluetooth.autoswitch-to-headset-profile = false\n"
            "}\n"
        )
        print(f"[Bluetooth/HiFi] Aktiviere HiFi-Auto-Switch-Schutz -> {wp_lock_file}")
        if dry_run:
            return 0
        wp_lock_file.parent.mkdir(parents=True, exist_ok=True)
        wp_lock_file.write_text(content, encoding="utf-8", newline="\n")
    else:
        print(f"[Bluetooth/HiFi] Deaktiviere HiFi-Auto-Switch-Schutz -> entferne {wp_lock_file}")
        if dry_run:
            return 0
        wp_lock_file.unlink(missing_ok=True)

    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "restart", "wireplumber.service"], check=False)
    return 0


def cmd_device(action: str, mac: str, dry_run: bool) -> int:
    if not re.match(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$", mac):
        print(f"[FEHLER] Ungültige Bluetooth-MAC-Adresse: {mac}", file=sys.stderr)
        return 1
    cmd = ["bluetoothctl", action, mac.upper()]
    print(f"[Bluetooth/Gerät] {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("bluetoothctl"):
        print("[FEHLER] bluetoothctl nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_reset_stack(dry_run: bool) -> int:
    steps = [
        ["rfkill", "unblock", "bluetooth"],
        elevate_cmd(["systemctl", "restart", "bluetooth.service"]),
        ["systemctl", "--user", "restart", "wireplumber.service"],
    ]
    print("[Bluetooth/Reset] Setze Bluetooth-Controller & WirePlumber-Audio-Stack sauber zurück...")
    for s in steps:
        print(f"  -> {' '.join(s)}")
        if not dry_run and shutil.which(s[0]):
            subprocess.run(s, check=False)
    return 0


def _write_system_file(target: Path, content: str) -> int:
    if os.access(target.parent, os.W_OK) or (not target.parent.exists() and str(target).startswith(str(Path.home()))):
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
            return 0
        except OSError:
            pass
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


def cmd_fix_gamepad(root_dir: Path, dry_run: bool, as_json: bool) -> int:
    """Bluetooth-Gamepad- & Kopfhörer-Turbo: disable_ertm=1 (Xbox/8BitDo), ClassicBondedOnly=false, UserspaceHID=true & udev/BlueZ Reload."""
    modprobe_path = root_dir / "etc" / "modprobe.d" / "70-kosmio-bt-gamepad.conf"
    input_conf_path = root_dir / "etc" / "bluetooth" / "input.conf"
    modprobe_txt = (
        "# Kosmio OS Bluetooth-Gamepad-Turbo (Xbox Series/One, 8BitDo, DualSense, Switch Pro)\n"
        "# Deaktiviert ERTM gegen Verbindungsabbrüche & Input-Lag auf Xbox-/Retro-Controllern\n"
        "options bluetooth disable_ertm=1\n"
    )
    input_txt = (
        "# Kosmio OS BlueZ HID-Input-Turbo (ermöglicht klassische & moderne Gamepads ohne Pairing-Blockade)\n"
        "[General]\n"
        "UserspaceHID=true\n"
        "ClassicBondedOnly=false\n"
        "IdleTimeout=0\n"
    )
    actions: list[dict[str, Any]] = [
        {"step": "modprobe_disable_ertm", "target": str(modprobe_path), "executed": False},
        {"step": "bluez_input_conf", "target": str(input_conf_path), "executed": False},
    ]
    if not dry_run:
        actions[0]["executed"] = _write_system_file(modprobe_path, modprobe_txt) == 0
        actions[1]["executed"] = _write_system_file(input_conf_path, input_txt) == 0
        if root_dir == Path("/"):
            sys_ertm = Path("/sys/module/bluetooth/parameters/disable_ertm")
            if sys_ertm.exists():
                subprocess.run(elevate_cmd(["sh", "-c", "echo 1 > /sys/module/bluetooth/parameters/disable_ertm"]), check=False)
            if shutil.which("systemctl"):
                subprocess.run(elevate_cmd(["systemctl", "restart", "bluetooth.service"]), check=False)
            if shutil.which("udevadm"):
                subprocess.run(elevate_cmd(["udevadm", "control", "--reload-rules"]), check=False)

    payload = {
        "tool": "Kosmio Bluetooth-Gamepad- & Kopfhörer-Turbo",
        "root_dir": str(root_dir),
        "dry_run": dry_run,
        "modprobe_file": str(modprobe_path),
        "input_conf_file": str(input_conf_path),
        "disable_ertm": True,
        "classic_bonded_only": False,
        "userspace_hid": True,
        "actions": actions,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Bluetooth-Gamepad- & Kopfhörer-Turbo ===")
    for a in actions:
        tag = "DRY-RUN" if dry_run else ("OK" if a["executed"] else "FEHLER")
        print(f"  [{tag}] {a['step']} -> {a['target']}")
    print("Ergebnis: ERTM deaktiviert (disable_ertm=1), ClassicBondedOnly=false & UserspaceHID=true aktiv.")
    return 0


def cmd_status(wp_lock_file: Path, as_json: bool) -> int:
    st = collect_status(wp_lock_file)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Bluetooth-Audio- & Funk-Zentrale Pro ===")
    print(f"HiFi Auto-Switch-Schutz : {'AKTIV (kein Zwangs-HFP)' if st['hifi_autoswitch_lock'] else 'Standard'}")
    print(f"Gekoppelte Geräte       : {len(st['devices'])}")
    for d in st["devices"]:
        print(f"  - {d['name']} ({d['mac']})")
    print(f"PipeWire BT-Audio-Karten: {len(st['audio_cards'])}")
    for c in st["audio_cards"]:
        print(f"  - {c['name']} ({c['description'] or 'BT-Audio'}): aktiv={c['active_profile']}")
    return 0


def run_gtk4_gui(wp_lock_file: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBluetoothApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.BluetoothPro")

        def do_activate(self) -> None:
            st = collect_status(wp_lock_file)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Bluetooth-Audio- & Funk-Zentrale Pro")
            win.set_default_size(840, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Bluetooth Pro", subtitle="LDAC • aptX HD • AAC • SBC-XQ • HFP/mSBC • HiFi-Auto-Switch-Schutz"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_hifi = Adw.PreferencesGroup(title="Audio-Codec & Profil-Steuerung (PipeWire / WirePlumber)")
            self.card_names = [c["name"] for c in st["audio_cards"]] or ["bluez_card.00_00_00_00_00_00"]
            card_labels = [f"{c['description'] or c['name']} [{c['active_profile']}]" for c in st["audio_cards"]] or ["Keine aktive Bluetooth-Audio-Karte erkannt"]
            self.dd_card = Gtk.DropDown.new_from_strings(card_labels)
            r_card = Adw.ActionRow(title="Bluetooth-Audio-Gerät")
            r_card.add_suffix(self.dd_card)

            self.prof_keys = list(PROFILE_MAP.keys())
            self.dd_prof = Gtk.DropDown.new_from_strings([PROFILE_MAP[k][1] for k in self.prof_keys])
            r_prof = Adw.ActionRow(title="Ziel-Codec / Profil")
            r_prof.add_suffix(self.dd_prof)

            self.sw_lock = Adw.SwitchRow(title="HiFi-Schutz aktivieren", subtitle="Verhindert automatisches Herunterschalten auf Headset-HFP (Blechdosen-Audio) in Discord/Browser")
            self.sw_lock.set_active(bool(st["hifi_autoswitch_lock"]))
            self.sw_lock.connect("notify::active", lambda r, _: (cmd_lock_hifi("on" if r.get_active() else "off", wp_lock_file, False), self.lbl.set_text("HiFi-Schutz aktualisiert & WirePlumber neu geladen.")))
            for w in (r_card, r_prof, self.sw_lock):
                grp_hifi.add(w)
            box.append(grp_hifi)

            row_a = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_apply = Gtk.Button(label="Codec / Profil anwenden")
            b_apply.add_css_class("suggested-action")
            b_apply.connect("clicked", self._on_apply_profile)
            b_reset = Gtk.Button(label="1-Klick Bluetooth-Stack zurücksetzen")
            b_reset.add_css_class("destructive-action")
            b_reset.connect("clicked", lambda *_: (cmd_reset_stack(False), self.lbl.set_text("Bluetooth- & WirePlumber-Stack neu gestartet.")))
            b_pad = Gtk.Button(label="Gamepad-Turbo (Xbox/DualSense/8BitDo)")
            b_pad.connect("clicked", lambda *_: (cmd_fix_gamepad(Path("/"), False, False), self.lbl.set_text("Bluetooth-Gamepad-Turbo (disable_ertm=1 & UserspaceHID) aktiviert.")))
            row_a.append(b_apply)
            row_a.append(b_pad)
            row_a.append(b_reset)
            box.append(row_a)

            grp_dev = Adw.PreferencesGroup(title=f"Gekoppelte Bluetooth-Geräte ({len(st['devices'])})")
            self.dev_macs = [d["mac"] for d in st["devices"]]
            if st["devices"]:
                for d in st["devices"][:15]:
                    r = Adw.ActionRow(title=d["name"], subtitle=d["mac"])
                    b_c = Gtk.Button(label="Verbinden", valign=Gtk.Align.CENTER)
                    b_c.connect("clicked", lambda *_, m=d["mac"]: (cmd_device("connect", m, False), self.lbl.set_text(f"Verbinde {m}…")))
                    b_d = Gtk.Button(label="Trennen", valign=Gtk.Align.CENTER)
                    b_d.connect("clicked", lambda *_, m=d["mac"]: (cmd_device("disconnect", m, False), self.lbl.set_text(f"Trenne {m}…")))
                    b_t = Gtk.Button(label="Vertrauen", valign=Gtk.Align.CENTER)
                    b_t.connect("clicked", lambda *_, m=d["mac"]: (cmd_device("trust", m, False), self.lbl.set_text(f"Vertraue {m}.")))
                    r.add_suffix(b_c)
                    r.add_suffix(b_d)
                    r.add_suffix(b_t)
                    grp_dev.add(r)
            else:
                grp_dev.add(Adw.ActionRow(title="Keine gekoppelten Geräte gefunden", subtitle="Kopple zuerst ein Bluetooth-Gerät in den COSMIC-Einstellungen."))
            box.append(grp_dev)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _on_apply_profile(self, *_: object) -> None:
            card = self.card_names[min(int(self.dd_card.get_selected()), len(self.card_names) - 1)]
            pkey = self.prof_keys[min(int(self.dd_prof.get_selected()), len(self.prof_keys) - 1)]
            rc = cmd_set_profile(card, pkey, False)
            self.lbl.set_text(f"Profil '{pkey}' auf {card} gesetzt (Exit {rc}).")

    return int(KosmioBluetoothApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-bluetooth", description="Kosmio OS Bluetooth-Audio- & Funk-Zentrale Pro")
    parser.add_argument("--wp-lock-file", default=str(default_wp_lock_file()), help="WirePlumber Drop-in-Pfad")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Bluetooth-Zentrale öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Bluetooth-Geräte, Audio-Codecs & HiFi-Schutz anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sp = sub.add_parser("set-profile", help="PipeWire Bluetooth-Audio-Codec / Profil setzen")
    p_sp.add_argument("--card", required=True, help="PipeWire Card-Name (z. B. bluez_card.AA_BB_CC_DD_EE_FF)")
    p_sp.add_argument("--profile", choices=list(PROFILE_MAP.keys()), required=True)

    p_lk = sub.add_parser("lock-hifi", help="HiFi-Auto-Switch-Schutz ein-/ausschalten")
    p_lk.add_argument("--state", choices=["on", "off"], required=True)

    p_dv = sub.add_parser("device", help="Gekoppeltes Bluetooth-Gerät steuern")
    p_dv.add_argument("--action", choices=["connect", "disconnect", "trust", "untrust", "block", "remove"], required=True)
    p_dv.add_argument("--mac", required=True, help="MAC-Adresse (AA:BB:CC:DD:EE:FF)")

    sub.add_parser("reset-stack", help="Bluetooth- & WirePlumber-Stack neu starten")

    p_gp = sub.add_parser("fix-gamepad", help="Bluetooth-Gamepad-Turbo (disable_ertm=1, ClassicBondedOnly=false, UserspaceHID=true)")
    p_gp.add_argument("--root-dir", default="/", help="Ziel-Root-Verzeichnis (Standard: /)")
    p_gp.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")

    args = parser.parse_args(argv)
    wp_lock = Path(args.wp_lock_file)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(wp_lock)
        except Exception as exc:
            print(f"[Bluetooth] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(wp_lock, False)

    if args.command in (None, "status"):
        return cmd_status(wp_lock, getattr(args, "json", False))
    if args.command == "set-profile":
        return cmd_set_profile(args.card, args.profile, args.dry_run)
    if args.command == "lock-hifi":
        return cmd_lock_hifi(args.state, wp_lock, args.dry_run)
    if args.command == "device":
        return cmd_device(args.action, args.mac, args.dry_run)
    if args.command == "reset-stack":
        return cmd_reset_stack(args.dry_run)
    if args.command == "fix-gamepad":
        return cmd_fix_gamepad(Path(args.root_dir), args.dry_run, args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

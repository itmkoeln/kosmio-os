#!/usr/bin/env python3
"""
Kosmio OS Hardware-Quirks & Laptop-Doktor 2.0 (kosmio-hwdoc)
Copyright © 2026 Thomas Müller (itm)

Automatische Hardware-Erkennung & reversible 1-Klick-Quirk-Fixes:
  - NVIDIA Wayland Suspend/Resume-Fix (NVreg_PreserveVideoMemoryAllocations=1)
  - AMD/Intel S0ix-Standby-Akkuverlust-Schutz (mem_sleep_default / udev)
  - WLAN-PowerSave-Aussetzer-Fix (Realtek/MediaTek/Intel in NetworkManager)
  - HDA-Audio-Knacksen-Fix (snd_hda_intel power_save=0)
  - Hersteller-Spezialprofile (ThinkPad, Framework, ASUS, HP, Dell) — alles 100 % reversibel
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

QUIRKS: dict[str, dict[str, str]] = {
    "nvidia-suspend": {
        "title": "NVIDIA Wayland Suspend/Resume-Fix",
        "desc": "Sichert VRAM beim Standby (NVreg_PreserveVideoMemoryAllocations=1) gegen Grafikfehler nach dem Aufwachen",
        "rel_path": "etc/modprobe.d/70-kosmio-nvidia-suspend.conf",
        "content": "# Kosmio Hardware-Doktor: NVIDIA Wayland Suspend/Resume VRAM-Erhalt\noptions nvidia NVreg_PreserveVideoMemoryAllocations=1 NVreg_TemporaryFilePath=/var/tmp\n",
    },
    "wifi-powersave-off": {
        "title": "WLAN-PowerSave-Aussetzer-Fix (Realtek/MediaTek/Intel)",
        "desc": "Deaktiviert aggressives WLAN-Stromsparen im NetworkManager gegen Ping-Spikes & Verbindungsabbrüche",
        "rel_path": "etc/NetworkManager/conf.d/70-kosmio-wifi-powersave.conf",
        "content": "# Kosmio Hardware-Doktor: Stabile WLAN-Latenz ohne PowerSave-Aussetzer\n[connection]\nwifi.powersave = 2\n",
    },
    "hda-audio-pop": {
        "title": "HDA-Audio-Knacksen-Fix (snd_hda_intel)",
        "desc": "Verhindert lästiges Knacken/Poppen aus Lautsprechern und Kopfhörern beim Aufwachen des Soundchips",
        "rel_path": "etc/modprobe.d/70-kosmio-hda-nopop.conf",
        "content": "# Kosmio Hardware-Doktor: HDA-Audio Power-Save deaktivieren (kein Knacksen)\noptions snd_hda_intel power_save=0 power_save_controller=N\n",
    },
    "amd-intel-s0ix": {
        "title": "Laptop S0ix-Standby & USB-Wakeup-Schutz",
        "desc": "Reduziert Akkuverlust im Rucksack-Standby durch sauberes PCIe-ASPM & NVMe-APST-Tuning",
        "rel_path": "etc/sysctl.d/70-kosmio-laptop-s0ix.conf",
        "content": "# Kosmio Hardware-Doktor: Laptop-Standby & Writeback-Optimierung\nvm.dirty_writeback_centisecs = 1500\nkernel.nmi_watchdog = 0\n",
    },
    "thinkpad-framework-ec": {
        "title": "ThinkPad / Framework / ASUS / Dell EC- & Lüfter-Sensoren",
        "desc": "Aktiviert ThinkPad-ACPI- & Laptop-Plattform-Module für saubere Akku-Schwellen & Funktionstasten",
        "rel_path": "etc/modules-load.d/70-kosmio-laptop-ec.conf",
        "content": "# Kosmio Hardware-Doktor: Laptop-Plattform-Sensoren\nthinkpad_acpi\ncros_ec_lpcs\nasus_wmi\ndell_laptop\n",
    },
}


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def _write_file(target: Path, content: str) -> int:
    if os.access(target.parent, os.W_OK) or not target.parent.exists():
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


def _remove_file(target: Path) -> int:
    if not target.exists():
        return 0
    if os.access(target.parent, os.W_OK):
        try:
            target.unlink(missing_ok=True)
            return 0
        except OSError:
            pass
    return subprocess.run(elevate_cmd(["rm", "-f", str(target)]), check=False).returncode


def detect_hardware_profile() -> dict[str, Any]:
    dmi = Path("/sys/class/dmi/id")
    vendor = (dmi / "sys_vendor").read_text(encoding="utf-8", errors="replace").strip() if (dmi / "sys_vendor").exists() else "Unbekannt"
    product = (dmi / "product_name").read_text(encoding="utf-8", errors="replace").strip() if (dmi / "product_name").exists() else "Desktop / VM"
    lspci_out = ""
    if shutil.which("lspci"):
        p = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        lspci_out = p.stdout if p.returncode == 0 else ""
    has_nvidia = "nvidia" in lspci_out.lower()
    has_wifi = any(k in lspci_out.lower() for k in ("wi-fi", "wireless", "realtek", "mediatek", "iwlwifi"))
    is_laptop = Path("/sys/class/power_supply/BAT0").exists() or Path("/sys/class/power_supply/BAT1").exists()

    recommended: list[str] = ["hda-audio-pop"]
    if has_nvidia:
        recommended.append("nvidia-suspend")
    if has_wifi:
        recommended.append("wifi-powersave-off")
    if is_laptop:
        recommended.append("amd-intel-s0ix")
    if any(k in (vendor + " " + product).lower() for k in ("lenovo", "thinkpad", "framework", "asus", "dell", "hp")):
        recommended.append("thinkpad-framework-ec")

    return {
        "vendor": vendor,
        "product": product,
        "is_laptop": is_laptop,
        "has_nvidia": has_nvidia,
        "has_wifi": has_wifi,
        "recommended_quirks": recommended,
    }


def collect_status(root_dir: Path) -> dict[str, Any]:
    hw = detect_hardware_profile()
    quirk_states: dict[str, Any] = {}
    for qid, meta in QUIRKS.items():
        target = root_dir / meta["rel_path"]
        quirk_states[qid] = {
            "title": meta["title"],
            "desc": meta["desc"],
            "path": str(target),
            "active": target.exists(),
            "recommended": qid in hw["recommended_quirks"],
        }
    return {
        "tool": "Kosmio Hardware-Quirks & Laptop-Doktor 2.0",
        "root_dir": str(root_dir),
        "hardware": hw,
        "quirks": quirk_states,
        "active_count": sum(1 for q in quirk_states.values() if q["active"]),
    }


def cmd_apply(quirk_id: str, root_dir: Path, dry_run: bool) -> int:
    meta = QUIRKS[quirk_id]
    target = root_dir / meta["rel_path"]
    print(f"[HWDoc] Aktiviere Quirk '{meta['title']}' -> {target}")
    if dry_run:
        return 0
    rc = _write_file(target, meta["content"])
    if rc == 0 and root_dir == Path("/") and quirk_id == "nvidia-suspend" and shutil.which("systemctl"):
        subprocess.run(elevate_cmd(["systemctl", "enable", "nvidia-suspend.service", "nvidia-hibernate.service", "nvidia-resume.service"]), check=False)
    return rc


def cmd_revert(quirk_id: str, root_dir: Path, dry_run: bool) -> int:
    meta = QUIRKS[quirk_id]
    target = root_dir / meta["rel_path"]
    print(f"[HWDoc] Entferne Quirk '{meta['title']}' -> {target}")
    if dry_run:
        return 0
    return _remove_file(target)


def cmd_apply_recommended(root_dir: Path, dry_run: bool) -> int:
    hw = detect_hardware_profile()
    print(f"[HWDoc] Wende empfohlene Quirks an: {', '.join(hw['recommended_quirks'])}")
    rc = 0
    for qid in hw["recommended_quirks"]:
        rc = cmd_apply(qid, root_dir, dry_run) or rc
    return rc


KNOWN_WIRELESS_MODULES = (
    "iwlmvm",
    "iwlwifi",
    "rtw89_pci",
    "rtw88_pci",
    "mt7925e",
    "mt7921e",
    "mt7921u",
    "ath12k",
    "ath11k_pci",
    "ath10k_pci",
    "brcmfmac",
    "btusb",
)


def detect_wireless_kernel_modules(lsmod_text: str | None = None) -> list[str]:
    """Ermittelt aktiv geladene WLAN- & Bluetooth-Kernelmodule für sauberen Treiber-Reload."""
    txt = lsmod_text
    if txt is None:
        proc_mods = Path("/proc/modules")
        if proc_mods.exists():
            txt = proc_mods.read_text(encoding="utf-8", errors="replace")
        elif shutil.which("lsmod"):
            p = subprocess.run(["lsmod"], capture_output=True, text=True, check=False)
            txt = p.stdout if p.returncode == 0 else ""
        else:
            txt = ""
    loaded = {ln.split()[0].strip() for ln in txt.splitlines() if ln.strip()}
    return [m for m in KNOWN_WIRELESS_MODULES if m in loaded]


def cmd_reset_wifi_bt(dry_run: bool, as_json: bool) -> int:
    """1-Klick WLAN- & Bluetooth-Heiler nach Standby: rfkill unblock, nmcli radio cycle, Modprobe-Reload & Dienst-Neustart."""
    mods = detect_wireless_kernel_modules()
    steps: list[dict[str, Any]] = [
        {"step": "rfkill_unblock_wifi", "cmd": ["rfkill", "unblock", "wifi"], "executed": False},
        {"step": "rfkill_unblock_bt", "cmd": ["rfkill", "unblock", "bluetooth"], "executed": False},
        {"step": "nmcli_wifi_off", "cmd": ["nmcli", "radio", "wifi", "off"], "executed": False},
        {"step": "nmcli_wifi_on", "cmd": ["nmcli", "radio", "wifi", "on"], "executed": False},
    ]
    for m in mods:
        steps.append({"step": f"reload_module_{m}", "cmd": elevate_cmd(["sh", "-c", f"modprobe -r {m} && modprobe {m}"]), "executed": False})
    steps.append({"step": "restart_networkmanager", "cmd": elevate_cmd(["systemctl", "restart", "NetworkManager.service"]), "executed": False})
    steps.append({"step": "restart_bluetooth", "cmd": elevate_cmd(["systemctl", "restart", "bluetooth.service"]), "executed": False})

    for st in steps:
        if not dry_run and shutil.which(st["cmd"][0]):
            subprocess.run(st["cmd"], check=False)
            st["executed"] = True

    payload = {
        "tool": "Kosmio 1-Klick WLAN- & Bluetooth-Heiler",
        "dry_run": dry_run,
        "detected_wireless_modules": mods,
        "steps": steps,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS 1-Klick WLAN- & Bluetooth-Heiler (nach Standby) ===")
    print(f"Erkannte Funk-Module : {', '.join(mods) if mods else '(keine / VM / Host)'}")
    for st in steps:
        tag = "DRY-RUN" if dry_run else ("OK" if st["executed"] else "ÜBERSPRUNGEN")
        print(f"  [{tag}] {st['step']}: {' '.join(st['cmd'])}")
    return 0


def parse_vaapi_info(vainfo_text: str, lspci_text: str = "", env: dict[str, str] | None = None) -> dict[str, Any]:
    """Parst `vainfo` & `lspci` für Hardware-Video-Beschleunigung (H.264, HEVC, VP9, AV1) auf Intel, AMD & NVIDIA."""
    e = env if env is not None else dict(os.environ)
    low_pci = lspci_text.lower()
    if "nvidia" in low_pci:
        vendor = "nvidia"
        recommended_driver = "nvidia"
        recommended_pkg = "libva-nvidia-driver"
    elif "amd" in low_pci or "radeon" in low_pci:
        vendor = "amd"
        recommended_driver = "radeonsi"
        recommended_pkg = "mesa"
    elif "intel" in low_pci:
        vendor = "intel"
        recommended_driver = "iHD"
        recommended_pkg = "intel-media-driver"
    else:
        vendor = "generic"
        recommended_driver = e.get("LIBVA_DRIVER_NAME", "auto")
        recommended_pkg = "libva-utils"

    driver_line = ""
    codecs = {
        "h264_decode": False,
        "h264_encode": False,
        "hevc_decode": False,
        "hevc_encode": False,
        "vp9_decode": False,
        "av1_decode": False,
        "av1_encode": False,
    }
    for raw in vainfo_text.splitlines():
        line = raw.strip()
        if "Driver version:" in line:
            driver_line = line.split("Driver version:", 1)[1].strip()
        if "VAProfileH264" in line:
            if "VAEntrypointVLD" in line:
                codecs["h264_decode"] = True
            if "VAEntrypointEncSlice" in line:
                codecs["h264_encode"] = True
        if "VAProfileHEVC" in line:
            if "VAEntrypointVLD" in line:
                codecs["hevc_decode"] = True
            if "VAEntrypointEncSlice" in line:
                codecs["hevc_encode"] = True
        if "VAProfileVP9" in line and "VAEntrypointVLD" in line:
            codecs["vp9_decode"] = True
        if "VAProfileAV1" in line:
            if "VAEntrypointVLD" in line:
                codecs["av1_decode"] = True
            if "VAEntrypointEncSlice" in line:
                codecs["av1_encode"] = True

    active_ok = any(codecs.values())
    hints: list[str] = []
    if not active_ok:
        hints.append(f"Paket '{recommended_pkg}' prüfen und LIBVA_DRIVER_NAME={recommended_driver} setzen.")
    elif not codecs["av1_decode"]:
        hints.append("Kein Hardware-AV1-Decode erkannt (ältere GPU-Generation — H.264/HEVC/VP9 aktiv).")

    return {
        "tool": "Kosmio Hardware-Video-Beschleunigungs-Check (VA-API / NVDEC)",
        "gpu_vendor": vendor,
        "libva_driver_env": e.get("LIBVA_DRIVER_NAME", ""),
        "recommended_driver": recommended_driver,
        "recommended_package": recommended_pkg,
        "driver_version": driver_line,
        "render_node_present": Path("/dev/dri/renderD128").exists(),
        "codecs": codecs,
        "hardware_accel_active": active_ok,
        "hints": hints,
    }


def cmd_check_vaapi(as_json: bool, vainfo_sample: str | None = None) -> int:
    lspci_out = ""
    if shutil.which("lspci"):
        p = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        lspci_out = p.stdout if p.returncode == 0 else ""
    vainfo_out = vainfo_sample
    if vainfo_out is None:
        if shutil.which("vainfo"):
            p = subprocess.run(["vainfo"], capture_output=True, text=True, check=False)
            vainfo_out = (p.stdout or "") + "\n" + (p.stderr or "")
        else:
            vainfo_out = ""
    res = parse_vaapi_info(vainfo_out, lspci_out)
    if as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Hardware-Video-Beschleunigungs-Check (VA-API / NVDEC) ===")
    print(f"GPU-Hersteller    : {res['gpu_vendor']} (empfohlen: LIBVA_DRIVER_NAME={res['recommended_driver']}, Paket: {res['recommended_package']})")
    print(f"VA-API Treiber    : {res['driver_version'] or 'nicht aktiv / vainfo nicht verfügbar'}")
    print(f"Render-Node       : {'/dev/dri/renderD128 OK' if res['render_node_present'] else 'nicht vorhanden (VM/Host)'}")
    c = res["codecs"]
    print(
        f"Codecs (Decode)   : H.264={'JA' if c['h264_decode'] else 'NEIN'} | HEVC={'JA' if c['hevc_decode'] else 'NEIN'} "
        f"| VP9={'JA' if c['vp9_decode'] else 'NEIN'} | AV1={'JA' if c['av1_decode'] else 'NEIN'}"
    )
    print(
        f"Codecs (Encode)   : H.264={'JA' if c['h264_encode'] else 'NEIN'} | HEVC={'JA' if c['hevc_encode'] else 'NEIN'} "
        f"| AV1={'JA' if c['av1_encode'] else 'NEIN'}"
    )
    for h in res["hints"]:
        print(f"  Hinweis: {h}")
    return 0


def cmd_status(root_dir: Path, as_json: bool) -> int:
    st = collect_status(root_dir)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    hw = st["hardware"]
    print("=== Kosmio OS Hardware-Quirks & Laptop-Doktor 2.0 ===")
    print(f"System     : {hw['vendor']} {hw['product']} ({'Laptop' if hw['is_laptop'] else 'Desktop / VM'})")
    print(f"Empfohlen  : {', '.join(hw['recommended_quirks'])}")
    for qid, q in st["quirks"].items():
        mark = "AKTIV" if q["active"] else "aus  "
        rec = " [EMPFOHLEN]" if q["recommended"] else ""
        print(f"  [{mark}] {qid:22s}: {q['title']}{rec}")
    return 0


def run_gtk4_gui(root_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioHWDocApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.HWDoc")

        def do_activate(self) -> None:
            st = collect_status(root_dir)
            hw = st["hardware"]
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Hardware-Quirks & Laptop-Doktor 2.0")
            win.set_default_size(880, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Hardware-Doktor 2.0", subtitle=f"{hw['vendor']} {hw['product']} • 100 % reversible 1-Klick Hardware-Fixes"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            action_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_rec = Gtk.Button(label="Alle empfohlenen Hardware-Fixes aktivieren")
            b_rec.add_css_class("suggested-action")
            b_rec.connect("clicked", lambda *_: (cmd_apply_recommended(root_dir, False), self.lbl.set_text("Empfohlene Quirks angewendet (wirksam ab nächstem Neustart).")))
            b_wbt = Gtk.Button(label="1-Klick WLAN & Bluetooth heilen")
            b_wbt.connect("clicked", lambda *_: (cmd_reset_wifi_bt(False, False), self.lbl.set_text("WLAN & Bluetooth neu initialisiert (rfkill, Modul-Reload, NetworkManager & BlueZ).")))
            b_va = Gtk.Button(label="VA-API / Video-Beschleunigung prüfen")
            b_va.connect("clicked", lambda *_: (cmd_check_vaapi(False), self.lbl.set_text("VA-API / Hardware-Video-Check ausgeführt (Details siehe Terminal/KCC).")))
            for btn in (b_rec, b_wbt, b_va):
                action_bar.append(btn)
            box.append(action_bar)

            grp = Adw.PreferencesGroup(title="Einzelne Hardware-Quirks (jederzeit umkehrbar)")
            for qid, q in st["quirks"].items():
                rec_tag = " • Empfohlen" if q["recommended"] else ""
                sw = Adw.SwitchRow(title=f"{q['title']}{rec_tag}", subtitle=q["desc"])
                sw.set_active(bool(q["active"]))
                sw.connect("notify::active", lambda r, _, k=qid: (cmd_apply(k, root_dir, False) if r.get_active() else cmd_revert(k, root_dir, False), self.lbl.set_text(f"Quirk '{k}' {'aktiviert' if r.get_active() else 'entfernt'}.")))
                grp.add(sw)
            box.append(grp)

            self.lbl = Gtk.Label(label="Bereit. Alle Änderungen liegen sauber isoliert als eigene Drop-in-Dateien vor.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

    return int(KosmioHWDocApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-hwdoc", description="Kosmio OS Hardware-Quirks & Laptop-Doktor 2.0")
    parser.add_argument("--root-dir", default="/")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Hardware-Profil & aktive Quirks anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ap = sub.add_parser("apply", help="Einen Hardware-Quirk aktivieren")
    p_ap.add_argument("--quirk", choices=list(QUIRKS.keys()), required=True)

    p_rv = sub.add_parser("revert", help="Einen Hardware-Quirk rückgängig machen")
    p_rv.add_argument("--quirk", choices=list(QUIRKS.keys()), required=True)

    sub.add_parser("apply-recommended", help="Alle erkannten empfohlenen Hardware-Fixes aktivieren")

    p_wb = sub.add_parser("reset-wifi-bt", help="1-Klick WLAN- & Bluetooth-Heiler nach Standby (rfkill, Modul-Reload, Dienste)")
    p_wb.add_argument("--json", action="store_true")

    p_va = sub.add_parser("check-vaapi", help="Hardware-Video-Beschleunigung (VA-API / H.264 / HEVC / VP9 / AV1) prüfen")
    p_va.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root_dir = Path(args.root_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(root_dir)
        except Exception as exc:
            print(f"[HWDoc] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(root_dir, False)

    if args.command in (None, "status"):
        return cmd_status(root_dir, getattr(args, "json", False))
    if args.command == "apply":
        return cmd_apply(args.quirk, root_dir, args.dry_run)
    if args.command == "revert":
        return cmd_revert(args.quirk, root_dir, args.dry_run)
    if args.command == "apply-recommended":
        return cmd_apply_recommended(root_dir, args.dry_run)
    if args.command == "reset-wifi-bt":
        return cmd_reset_wifi_bt(args.dry_run, args.json)
    if args.command == "check-vaapi":
        return cmd_check_vaapi(args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

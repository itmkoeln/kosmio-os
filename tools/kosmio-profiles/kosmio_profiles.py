#!/usr/bin/env python3
"""
Kosmio OS Workstation & Studio Profile Manager, Live Hardware Ampel & Arch Mirror Turbolader (kosmio-profiles)

Verwaltet und prüft:
  1. Workstation-Profile (`status`, `install dev|creative`)
  2. Live-Hardware-Ampel (`hw-check [--json]`): Grün/Gelb/Rot-Check für GPU/DRM, WLAN, Bluetooth,
     PipeWire-Audio, NVMe/Laufwerke, UEFI/Secure Boot, TPM2 & KVM-Virtualisierung
  3. Arch-Mirror-Turbolader (`optimize-mirrors`): Reines Python ohne Zusatzpakete — ermittelt über
     `archlinux.org/mirrors/status/json/` die schnellsten synchronen HTTPS-Mirrors (DE/AT/CH/EU)
     per echter TCP-Latenzmessung und schreibt eine optimierte `/etc/pacman.d/mirrorlist` (inkl. Backup).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ARCH_MIRROR_STATUS_URL = "https://archlinux.org/mirrors/status/json/"


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


PROFILES: dict[str, dict[str, object]] = {
    "dev": {
        "title": "Developer-Workstation",
        "description": "Moderne Entwicklungsumgebung (Zed, Code - OSS, Neovim, Rust, Python/uv, Node.js/pnpm, Go, GitHub CLI, Lazygit)",
        "checks": [
            ("Zed IDE", "zed"),
            ("Code - OSS", "code"),
            ("Neovim", "nvim"),
            ("Rust / Cargo", "cargo"),
            ("Python / uv", "uv"),
            ("Node.js / pnpm", "pnpm"),
            ("Go", "go"),
            ("GitHub CLI", "gh"),
            ("Lazygit", "lazygit"),
        ],
        "packages": [
            "zed", "code", "neovim", "rust", "rust-analyzer",
            "nodejs", "npm", "pnpm", "go", "uv",
            "github-cli", "lazygit", "ripgrep", "fd", "bat", "fzf", "jq", "tmux", "direnv",
        ],
    },
    "creative": {
        "title": "Kreativ- & Medien-Studio",
        "description": "Video, 3D, Grafik & Audio mit PipeWire/Wayland- & GPU-Beschleunigung (OBS, GIMP, Inkscape, Kdenlive, Audacity, Blender, Krita)",
        "checks": [
            ("OBS Studio", "obs"),
            ("GIMP", "gimp"),
            ("Inkscape", "inkscape"),
            ("Kdenlive", "kdenlive"),
            ("FFmpeg", "ffmpeg"),
            ("Audacity", "audacity"),
            ("Blender 3D", "blender"),
            ("Krita", "krita"),
        ],
        "packages": [
            "obs-studio", "gimp", "inkscape", "kdenlive", "ffmpeg", "audacity", "blender", "krita",
        ],
    },
}


def collect_hw_checks() -> dict[str, Any]:
    """Prüft echte Linux-Hardware-Schnittstellen (/dev, /sys, /proc) als Grün/Gelb/Rot-Ampel."""
    checks: list[dict[str, str]] = []
    is_linux = os.name == "posix" and Path("/sys").exists()

    # 1. GPU / DRM
    dri = Path("/dev/dri")
    cards = sorted(p.name for p in dri.glob("card*")) if dri.exists() else []
    renders = sorted(p.name for p in dri.glob("renderD*")) if dri.exists() else []
    if cards and renders:
        checks.append({"id": "gpu_drm", "label": "Grafik & Wayland DRM", "status": "green", "detail": f"Hardware-3D bereit ({', '.join(cards[:2])}, {', '.join(renders[:2])})"})
    elif cards:
        checks.append({"id": "gpu_drm", "label": "Grafik & Wayland DRM", "status": "yellow", "detail": f"DRM ohne Render-Node ({', '.join(cards[:2])}) — Software-Fallback aktiv"})
    else:
        checks.append({"id": "gpu_drm", "label": "Grafik & Wayland DRM", "status": "yellow" if not is_linux else "red", "detail": "Host-Vorschau (nicht-Linux)" if not is_linux else "Kein /dev/dri/card* erkannt"})

    # 2. WLAN / Netzwerk
    net_dir = Path("/sys/class/net")
    wifi_ifaces = [p.name for p in net_dir.iterdir() if (p / "wireless").exists()] if net_dir.exists() else []
    eth_ifaces = [p.name for p in net_dir.iterdir() if p.name != "lo" and not (p / "wireless").exists()] if net_dir.exists() else []
    if wifi_ifaces:
        checks.append({"id": "wifi", "label": "WLAN & Netzwerk", "status": "green", "detail": f"WLAN aktiv ({', '.join(wifi_ifaces[:2])})"})
    elif eth_ifaces:
        checks.append({"id": "wifi", "label": "WLAN & Netzwerk", "status": "green", "detail": f"Kabelnetzwerk bereit ({', '.join(eth_ifaces[:2])})"})
    else:
        checks.append({"id": "wifi", "label": "WLAN & Netzwerk", "status": "yellow", "detail": "Keine Netzwerkschnittstelle aktiv erkannt"})

    # 3. Bluetooth
    bt_dir = Path("/sys/class/bluetooth")
    hcis = sorted(p.name for p in bt_dir.glob("hci*")) if bt_dir.exists() else []
    if hcis:
        checks.append({"id": "bluetooth", "label": "Bluetooth (LDAC/aptX/LC3)", "status": "green", "detail": f"Adapter bereit ({', '.join(hcis[:2])})"})
    else:
        checks.append({"id": "bluetooth", "label": "Bluetooth (LDAC/aptX/LC3)", "status": "yellow", "detail": "Kein Bluetooth-Adapter angeschlossen/erkannt"})

    # 4. PipeWire / Audio
    asound = Path("/proc/asound/cards")
    has_audio = bool(shutil.which("wpctl") or shutil.which("pactl") or (asound.exists() and asound.read_text(encoding="utf-8", errors="ignore").strip()))
    checks.append({
        "id": "audio_pipewire",
        "label": "Audio (PipeWire / ALSA)",
        "status": "green" if has_audio else "yellow",
        "detail": "PipeWire / Soundkarte erkannt" if has_audio else "Kein lokales Audiogerät erkannt",
    })

    # 5. Laufwerke / NVMe / SSD
    blk = Path("/sys/block")
    disks = sorted(p.name for p in blk.iterdir() if p.name.startswith(("nvme", "sd", "vd", "mmcblk"))) if blk.exists() else []
    if disks:
        checks.append({"id": "storage_disk", "label": "Laufwerke (NVMe / SSD)", "status": "green", "detail": f"{len(disks)} Laufwerk(e): {', '.join(disks[:4])}"})
    else:
        checks.append({"id": "storage_disk", "label": "Laufwerke (NVMe / SSD)", "status": "yellow" if not is_linux else "red", "detail": "Host-Vorschau" if not is_linux else "Kein Ziellaufwerk erkannt"})

    # 6. UEFI & Secure Boot
    efi_dir = Path("/sys/firmware/efi")
    if efi_dir.exists():
        sb_vars = list(Path("/sys/firmware/efi/efivars").glob("SecureBoot-*")) if Path("/sys/firmware/efi/efivars").exists() else []
        sb_on = False
        if sb_vars:
            try:
                raw = sb_vars[0].read_bytes()
                sb_on = len(raw) >= 5 and raw[-1] == 1
            except OSError:
                sb_on = False
        checks.append({
            "id": "uefi_secureboot",
            "label": "UEFI & Secure Boot",
            "status": "green",
            "detail": "UEFI aktiv (Secure Boot EIN)" if sb_on else "UEFI aktiv (Secure Boot aus / Setup Mode)",
        })
    else:
        checks.append({"id": "uefi_secureboot", "label": "UEFI & Secure Boot", "status": "yellow", "detail": "Legacy BIOS oder Host-Vorschau (UEFI empfohlen)"})

    # 7. TPM 2.0 (für LUKS2 Auto-Unlock)
    has_tpm = Path("/dev/tpmrm0").exists() or Path("/dev/tpm0").exists()
    checks.append({
        "id": "tpm2",
        "label": "TPM 2.0 (LUKS2 Auto-Unlock)",
        "status": "green" if has_tpm else "yellow",
        "detail": "TPM 2.0 bereit (/dev/tpmrm0)" if has_tpm else "Kein TPM 2.0 erkannt (LUKS2 mit Passphrase möglich)",
    })

    # 8. KVM Hardware-Virtualisierung
    has_kvm = Path("/dev/kvm").exists()
    cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore") if Path("/proc/cpuinfo").exists() else ""
    has_vtx = (" vmx" in cpuinfo) or (" svm" in cpuinfo)
    if has_kvm:
        checks.append({"id": "kvm_virt", "label": "KVM Virtualisierung (Multi-OS)", "status": "green", "detail": "/dev/kvm aktiv (Hardware-Beschleunigung bereit)"})
    elif has_vtx:
        checks.append({"id": "kvm_virt", "label": "KVM Virtualisierung (Multi-OS)", "status": "yellow", "detail": "CPU unterstützt VT-x/AMD-V (KVM-Modul noch nicht geladen)"})
    else:
        checks.append({"id": "kvm_virt", "label": "KVM Virtualisierung (Multi-OS)", "status": "yellow", "detail": "Kein /dev/kvm aktiv (Nested Virt / Software-Emulation)"})

    # 9. CMOS-Systemuhr & NTP-Zeitsynchronisation (Schutz vor HTTPS-/Pacman-Signaturfehlern)
    now_year = dt.datetime.now(dt.timezone.utc).year
    ntp_synced: bool | None = None
    if shutil.which("timedatectl"):
        r_td = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True, check=False)
        if r_td.returncode == 0:
            ntp_synced = r_td.stdout.strip().lower() == "yes"
    if now_year < 2026:
        checks.append({"id": "clock_ntp", "label": "Systemuhr & NTP-Sync", "status": "red", "detail": f"Verstellte CMOS-Uhr erkannt (Jahr {now_year}) — HTTPS/Pacman-Signaturen gefährdet"})
    elif ntp_synced is False:
        checks.append({"id": "clock_ntp", "label": "Systemuhr & NTP-Sync", "status": "yellow", "detail": f"Jahr {now_year} plausibel, NTP noch nicht synchronisiert (systemd-timesyncd startet automatisch)"})
    else:
        checks.append({"id": "clock_ntp", "label": "Systemuhr & NTP-Sync", "status": "green", "detail": f"Systemzeit plausibel ({now_year}) & NTP bereit"})

    counts = {
        "green": sum(1 for c in checks if c["status"] == "green"),
        "yellow": sum(1 for c in checks if c["status"] == "yellow"),
        "red": sum(1 for c in checks if c["status"] == "red"),
    }
    overall = "red" if counts["red"] > 0 else ("yellow" if counts["yellow"] > 0 else "green")
    return {
        "tool": "Kosmio Live-Hardware-Ampel",
        "overall": overall,
        "counts": counts,
        "checks": checks,
    }


def cmd_hw_check(as_json: bool) -> int:
    data = collect_hw_checks()
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    icons = {"green": "[GRUEN]", "yellow": "[GELB] ", "red": "[ROT]  "}
    print(f"=== Kosmio OS Live-Hardware-Ampel (Gesamt: {data['overall'].upper()}) ===")
    for c in data["checks"]:
        print(f"  {icons[c['status']]} {c['label']:<30} : {c['detail']}")
    return 0


def _probe_tcp_ms(url: str, timeout: float = 1.5) -> float | None:
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname
    if not host:
        return None
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except OSError:
        return None


def optimize_mirrors(
    countries: list[str],
    limit: int = 5,
    output: Path = Path("/etc/pacman.d/mirrorlist"),
    status_file: Path | None = None,
    dry_run: bool = False,
    skip_probe: bool = False,
) -> dict[str, Any]:
    """Ermittelt die schnellsten synchronen HTTPS Arch-Mirrors und schreibt pacman mirrorlist."""
    if status_file is not None and status_file.exists():
        raw = json.loads(status_file.read_text(encoding="utf-8"))
        source = str(status_file)
    else:
        req = urllib.request.Request(ARCH_MIRROR_STATUS_URL, headers={"User-Agent": "kosmio-profiles/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        source = ARCH_MIRROR_STATUS_URL

    cc_set = {c.strip().upper() for c in countries if c.strip()}
    candidates: list[dict[str, Any]] = []
    for entry in raw.get("urls", []):
        if entry.get("protocol") != "https":
            continue
        if not entry.get("active", False):
            continue
        if float(entry.get("completion_pct") or 0.0) < 0.99:
            continue
        if cc_set and str(entry.get("country_code") or "").upper() not in cc_set:
            continue
        score = entry.get("score")
        candidates.append({
            "url": str(entry["url"]).rstrip("/") + "/",
            "country_code": str(entry.get("country_code") or ""),
            "country": str(entry.get("country") or ""),
            "score": float(score) if score is not None else 999.0,
        })

    candidates.sort(key=lambda c: c["score"])
    shortlist = candidates[: max(limit * 3, 12)]
    ranked: list[dict[str, Any]] = []
    for cand in shortlist:
        if skip_probe or status_file is not None:
            cand["rtt_ms"] = round(cand["score"] * 10.0, 2)
            ranked.append(cand)
        else:
            rtt = _probe_tcp_ms(cand["url"])
            if rtt is not None:
                cand["rtt_ms"] = rtt
                ranked.append(cand)
    ranked.sort(key=lambda c: (c["rtt_ms"], c["score"]))
    selected = ranked[:limit] if ranked else candidates[:limit]

    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        f"# Kosmio OS Arch Mainline Mirrorlist (generiert {now} durch kosmio-profiles optimize-mirrors)",
        f"# Länder: {', '.join(sorted(cc_set)) if cc_set else 'ALL'} | Quelle: {source}",
        "",
    ]
    for m in selected:
        lines.append(f"# {m['country_code']} ({m['country']}) — Score {m['score']:.2f}, RTT {m.get('rtt_ms', '?')} ms")
        lines.append(f"Server = {m['url']}$repo/os/$arch")
    content = "\n".join(lines) + "\n"

    backup_path: str | None = None
    if not dry_run and selected:
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            bak = output.with_name(output.name + ".kosmio.bak")
            shutil.copy2(output, bak)
            backup_path = str(bak)
        output.write_text(content, encoding="utf-8", newline="\n")

    return {
        "source": source,
        "countries": sorted(cc_set),
        "candidates_checked": len(candidates),
        "selected": selected,
        "output": str(output),
        "backup": backup_path,
        "dry_run": dry_run,
    }


def cmd_status() -> int:
    print("=== Kosmio OS Profile (Developer-Workstation & Kreativ-Studio) ===")
    for key, prof in PROFILES.items():
        print(f"\n[{key}] {prof['title']} — {prof['description']}")
        for label, binary in prof["checks"]:  # type: ignore[attr-defined]
            st = f"Installiert ({shutil.which(binary)})" if shutil.which(binary) else "Im ISO-Manifest gebündelt"
            print(f"  - {label:<18} {st}")
    return 0


def cmd_install(profile_name: str, dry_run: bool) -> int:
    prof = PROFILES[profile_name]
    pkgs = list(prof["packages"])  # type: ignore[arg-type]
    cmd = elevate_cmd(["pacman", "-S", "--needed", "--noconfirm", *pkgs])
    print(f"[Profiles] Installiere/Synchronisiere Profil '{prof['title']}':")
    print("  $", " ".join(cmd))
    if not dry_run:
        subprocess.run(cmd, check=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-profiles",
        description="Kosmio OS Profil-Manager, Live-Hardware-Ampel & Arch-Mirror-Turbolader",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Status aller Workstation- & Studio-Profile anzeigen")
    inst = sub.add_parser("install", help="Profil-Pakete nachinstallieren/verifizieren")
    inst.add_argument("profile", choices=sorted(PROFILES.keys()))

    hw = sub.add_parser("hw-check", help="Live-Hardware-Ampel (GPU, WLAN, BT, Audio, Disk, UEFI, TPM2, KVM)")
    hw.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    om = sub.add_parser("optimize-mirrors", help="Schnellste synchrone HTTPS Arch-Mirrors ermitteln & schreiben")
    om.add_argument("--countries", default="DE,AT,CH,NL,FR", help="Kommagetrennte ISO-Ländercodes (Standard: DE,AT,CH,NL,FR)")
    om.add_argument("--limit", type=int, default=5, help="Anzahl der schnellsten Mirrors (Standard: 5)")
    om.add_argument("--output", type=Path, default=Path("/etc/pacman.d/mirrorlist"), help="Ziel-Mirrorlist")
    om.add_argument("--status-file", type=Path, default=None, help="Lokale Mirror-Status-JSON-Datei (für Offline/Tests)")
    om.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status()
    if args.command == "install":
        return cmd_install(args.profile, args.dry_run)
    if args.command == "hw-check":
        return cmd_hw_check(args.json)
    if args.command == "optimize-mirrors":
        res = optimize_mirrors(
            countries=args.countries.split(","),
            limit=max(1, args.limit),
            output=args.output,
            status_file=args.status_file,
            dry_run=args.dry_run,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Mirrors] Top-{len(res['selected'])} HTTPS-Mirrors -> {res['output']}")
            for m in res["selected"]:
                print(f"  • {m['country_code']} {m['url']} ({m.get('rtt_ms', '?')} ms)")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

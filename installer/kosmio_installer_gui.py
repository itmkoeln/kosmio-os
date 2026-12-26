#!/usr/bin/env python3
"""
Kosmio OS — Geführter Grafischer Installer (kosmio-installer-gui)

Inspiriert vom openSUSE (Agama/YaST) und Ubuntu Installer:
- Linksseitige Schritt-Navigation mit Fortschrittsanzeige & Esperanto-Tier-Badge
- 8 geführte Schritte mit 16:9-Hero-Grafiken:
    1. Willkommen, Sprache & Tastatur
    2. Hardware, Treiber & Build-Time-Paket-Snapshot (Offline-Auslieferung)
    3. Multi-OS Subsysteme (Android, macOS, Windows)
    4. Laufwerk & Atomares Btrfs A/B-Layout
    5. Benutzerkonto & Hostname
    6. Zusammenfassung & Bestätigung
    7. Installation mit Live-Fortschritt & rotierender Feature-Slideshow
    8. Fertigstellung & Neustart
- Unterstützt:
    - Native GTK4 + Libadwaita GUI (Standard auf COSMIC Wayland)
    - --export-preview <datei.html> : Klickbare interaktive HTML-Vorschau
      des kompletten Installers (z. B. direkt unter Windows im Browser prüfbar)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def pango_esc(text: Any) -> str:
    """Escaped Sonderzeichen (&, <, >) für GTK4/Libadwaita Pango-Markup-Titel & Untertitel."""
    return html.escape(str(text), quote=False)


def format_eta_german(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "Voraussichtlich: wird berechnet…"
    sec = int(round(seconds))
    if sec < 5:
        return "Voraussichtlich noch wenige Sekunden"
    mins, rem = divmod(sec, 60)
    if mins <= 0:
        return f"Voraussichtlich noch ca. {rem} Sek."
    if rem == 0:
        return f"Voraussichtlich noch ca. {mins} Min."
    return f"Voraussichtlich noch ca. {mins} Min. {rem:02d} Sek."


def format_elapsed(seconds: float) -> str:
    sec = max(0, int(seconds))
    mins, rem = divmod(sec, 60)
    return f"{mins}:{rem:02d}"


def evaluate_password_strength(password: str) -> dict[str, Any]:
    """Bewertet die Passwortstärke (0-100) mit klarer deutscher Rückmeldung."""
    pw = password or ""
    if not pw:
        return {"score": 0, "level": "weak", "label": "Kein Passwort eingegeben (Standard 'kosmio' unsicher)"}
    score = 0
    if len(pw) >= 8:
        score += 30
    elif len(pw) >= 6:
        score += 15
    if len(pw) >= 12:
        score += 20
    if any(c.islower() for c in pw):
        score += 12
    if any(c.isupper() for c in pw):
        score += 13
    if any(c.isdigit() for c in pw):
        score += 12
    if any(not c.isalnum() for c in pw):
        score += 13
    if pw.lower() in ("kosmio", "password", "passwort", "123456", "12345678", "admin", "root"):
        score = min(score, 15)
    if score >= 75:
        return {"score": score, "level": "strong", "label": f"Stark ({score}/100) — sicher für System & LUKS2"}
    if score >= 45:
        return {"score": score, "level": "medium", "label": f"Mittel ({score}/100) — länger oder Sonderzeichen empfohlen"}
    return {"score": score, "level": "weak", "label": f"Schwach ({score}/100) — mindestens 8 Zeichen mit Zahlen/Großbuchstaben empfohlen"}


def parse_stats_line(line: str) -> dict[str, Any]:
    """Parst maschinenlesbare Telemetriezeilen (STATS:key=val:...) aus kosmio-install."""
    result: dict[str, Any] = {}
    if not line.startswith("STATS:"):
        return result
    for token in line[6:].split(":"):
        if "=" not in token:
            continue
        k, v = token.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k in ("done_pkgs", "total_pkgs", "pct"):
            try:
                result[k] = int(v)
            except ValueError:
                pass
        elif k in ("done_mb", "total_mb", "speed_mbs"):
            try:
                result[k] = float(v)
            except ValueError:
                pass
        else:
            result[k] = v
    return result


def apply_live_xkb_layout(keymap: str) -> None:
    """Synchronisiert das aktive COSMIC Wayland XKB-Tastaturlayout live (verhindert US-Layout/M[ller-Umlautfehler)."""
    km = (keymap or "de-latin1").strip().lower()
    if km == "de-latin1-nodeadkeys":
        layout, variant = "de", "nodeadkeys"
    elif km.startswith("de"):
        layout, variant = "de", ""
    else:
        layout, variant = "us", ""
    xkb_file = Path.home() / ".config" / "cosmic" / "com.system76.CosmicComp" / "v1" / "xkb_config"
    ron = (
        "(\n"
        '    rules: "",\n'
        '    model: "pc105",\n'
        f'    layout: "{layout}",\n'
        f'    variant: "{variant}",\n'
        "    options: None,\n"
        ")\n"
    )
    try:
        xkb_file.parent.mkdir(parents=True, exist_ok=True)
        xkb_file.write_text(ron, encoding="utf-8")
    except OSError:
        pass
    if shutil.which("localectl"):
        subprocess.Popen(["localectl", "set-keymap", keymap], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


STEPS = [
    ("welcome", "1. Willkommen", "Sprache, Tastatur & Zeitzone"),
    ("drivers", "2. Treiber & Pakete", "GPU, WLAN, USB4/TB & Pakete"),
    ("subsystems", "3. Subsysteme", "Android, macOS, Classic Mac, Win, DOSBox & iOS"),
    ("storage", "4. Laufwerk & Dual-Boot", "Koexistenz (Ubuntu-Stil) oder Btrfs A/B"),
    ("account", "5. Benutzerkonto", "Name, Passwort & Hostname"),
    ("summary", "6. Übersicht", "Einstellungen prüfen & starten"),
    ("install", "7. Installation", "System & Pakete werden installiert"),
    ("done", "8. Fertig", "Kosmio OS ist startklar"),
]


@dataclass
class InstallConfig:
    locale: str = "de_DE.UTF-8"
    keymap: str = "de-latin1"
    timezone: str = "Europe/Berlin"
    display_scale: str = "auto"
    bundle_offline_repo: bool = True
    enable_secure_boot: bool = True
    enable_luks: bool = True
    enable_tpm2: bool = True
    enable_luks_recovery_key: bool = True
    dualboot_local_rtc: bool = True
    luks_passphrase: str = ""
    enable_nvidia_kms: bool = True
    enable_gaming_stack: bool = True
    profile_developer: bool = True
    profile_creative_studio: bool = True
    enable_proaudio: bool = True
    enable_fido2: bool = True
    enable_local_ai: bool = True
    subsystem_android: bool = True
    subsystem_macos: bool = True
    subsystem_classic_macos: bool = True
    subsystem_windows: bool = True
    subsystem_dosbox: bool = True
    subsystem_ios: bool = False
    bundle_vivaldi: bool = False
    bundle_discord: bool = False
    bundle_docker_desktop: bool = False
    bundle_office_reading: bool = True
    install_mode: str = "erase"
    coexist_kosmio_gb: int = 120
    disk: str = "/dev/nvme0n1"
    fullname: str = "Kosmio Benutzer"
    username: str = "kosmio"
    hostname: str = "kosmio"
    password: str = ""


def resolve_paths(repo_root: Path | None) -> dict[str, Path]:
    if repo_root:
        return {
            "release": repo_root / "releases" / "current.env",
            "snapshot": repo_root / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "build-package-snapshot.json",
            "assets": repo_root / "installer" / "assets",
            "animals": repo_root / "bootscreen" / "assets" / "animals",
            "backend": repo_root / "installer" / "kosmio-install.sh",
        }
    return {
        "release": Path("/etc/kosmio-release"),
        "snapshot": Path("/usr/share/kosmio/build-package-snapshot.json"),
        "assets": Path("/usr/share/kosmio/installer/assets"),
        "animals": Path("/usr/share/kosmio/bootscreen/animals"),
        "backend": Path("/usr/local/bin/kosmio-install"),
    }


def load_release(path: Path) -> dict[str, str]:
    data = {
        "KOSMIO_NAME": "Kosmio OS",
        "KOSMIO_VERSION": "2026.1.0",
        "KOSMIO_CODENAME": "Lupo",
        "KOSMIO_CODENAME_DE": "Wolf",
        "KOSMIO_ASSET": "lupo.png",
        "KOSMIO_ACCENT_PRIMARY": "#00E5FF",
        "KOSMIO_ACCENT_SECONDARY": "#7C4DFF",
    }
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"')
    return data


def load_package_snapshot(path: Path) -> dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "mode": "bundled-offline-repo",
        "built_at": "Build-Zeitpunkt",
        "package_count": 0,
        "total_size_mb": 0.0,
        "repo_path": "/opt/kosmio-offline-repo",
        "packages": [],
    }


def _format_disk_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "?"
    gib = size_bytes / (1024 ** 3)
    if gib >= 1024:
        return f"{gib / 1024:.1f} TB"
    return f"{int(round(gib))} GB"


def _parse_size_gb(raw_size: Any) -> int:
    if isinstance(raw_size, (int, float)) and raw_size > 0:
        return max(20, int(round(float(raw_size) / (1024 ** 3))))
    txt = str(raw_size or "").strip().upper()
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*([TGMK])?", txt)
    if not m:
        return 250
    val = float(m.group(1))
    unit = m.group(2) or "G"
    if unit == "T":
        return max(20, int(round(val * 1024)))
    if unit == "M":
        return max(20, int(round(val / 1024)))
    return max(20, int(round(val)))


def detect_disks() -> list[dict[str, Any]]:
    if shutil.which("lsblk"):
        proc = subprocess.run(
            ["lsblk", "-J", "-b", "-d", "-o", "NAME,SIZE,MODEL,TYPE,TRAN"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            try:
                devices = json.loads(proc.stdout).get("blockdevices", [])
                disks: list[dict[str, Any]] = []
                for d in devices:
                    if d.get("type") != "disk":
                        continue
                    size_bytes = int(d.get("size") or 0)
                    size_gb = _parse_size_gb(size_bytes)
                    tran = (d.get("tran") or "disk").upper()
                    disks.append(
                        {
                            "path": f"/dev/{d['name']}",
                            "size": _format_disk_size(size_bytes) if size_bytes > 0 else "?",
                            "size_gb": size_gb,
                            "model": (d.get("model") or "Massenspeicher").strip(),
                            "tran": tran,
                        }
                    )
                if disks:
                    # Interne NVMe-/SATA-/VirtIO-SSDs zuerst, größte SSD oben
                    disks.sort(key=lambda item: (item["tran"] == "USB", -int(item["size_gb"])))
                    return disks
            except Exception:
                pass
    return [
        {"path": "/dev/nvme0n1", "size": "1.0 TB", "size_gb": 1000, "model": "NVMe SSD (Beispiel/Live-Erkennung)", "tran": "NVME"},
        {"path": "/dev/sda", "size": "512 GB", "size_gb": 512, "model": "SATA SSD (Beispiel/Live-Erkennung)", "tran": "SATA"},
    ]


def detect_existing_oses() -> list[str]:
    """Erkennt bestehende Betriebssysteme (Windows, Linux, macOS) für den Koexistenz-/Dual-Boot-Modus."""
    found: list[str] = []
    if shutil.which("os-prober"):
        proc = subprocess.run(["os-prober"], capture_output=True, text=True, check=False)
        for line in proc.stdout.splitlines():
            parts = line.split(":")
            if len(parts) >= 2 and parts[1].strip():
                found.append(f"{parts[1].strip()} ({parts[0].strip()})")
    if not found:
        found = ["Windows 11 / Bestehendes OS (Live-Erkennung via os-prober & EFI-Partition)"]
    return found


SCALE_OPTIONS = ["auto", "1.0", "1.25", "1.5", "1.75", "2.0"]
SCALE_LABELS = [
    "Automatisch (HiDPI empfohlen)",
    "100% (Standard)",
    "125% (QHD / 1440p)",
    "150% (HiDPI)",
    "175% (4K UHD empfohlen)",
    "200% (4K / 5K Retina)",
]


def normalize_scale_choice(raw: str | None) -> str:
    if not raw:
        return "auto"
    val = str(raw).strip().lower()
    if val in ("auto", "automatisch"):
        return "auto"
    if val.endswith("%"):
        try:
            num = float(val[:-1].strip()) / 100.0
        except ValueError:
            return "auto"
    else:
        try:
            num = float(val)
        except ValueError:
            return "auto"
    steps = [1.0, 1.25, 1.5, 1.75, 2.0]
    best = min(steps, key=lambda s: abs(s - num))
    return f"{best:.2f}".rstrip("0").rstrip(".") if best not in (1.0, 2.0) else f"{best:.1f}"


def compute_installer_ui_scale(
    monitor_width: int,
    monitor_height: int,
    monitor_scale_factor: int = 1,
    requested: str = "auto",
) -> float:
    """
    Berechnet den effektiven GTK4 UI-Skalierungsfaktor für den Kosmio Installer.
    Wenn der Wayland-Compositor (z. B. in VMware/QEMU/VBox auf 4K) mit scale_factor=1
    läuft, wird die Oberfläche automatisch anhand der Auflösung groß & lesbar skaliert.
    """
    choice = normalize_scale_choice(requested)
    if choice != "auto":
        return float(choice)
    # Wenn der Compositor bereits nativ HiDPI (>=2x) skaliert, keine doppelte Vergrößerung erzwingen
    if monitor_scale_factor >= 2:
        return 1.0
    if monitor_width >= 4800 or monitor_height >= 2600:
        return 2.0
    if monitor_width >= 3400 or monitor_height >= 1900:
        return 1.75
    if monitor_width >= 2800 or monitor_height >= 1550:
        return 1.5
    if monitor_width >= 2400 or monitor_height >= 1340:
        return 1.25
    return 1.0


def build_installer_hidpi_css(scale: float) -> str:
    """Erzeugt skalierungsfähiges GTK4/Libadwaita CSS für gestochen scharfes HiDPI-Rendering."""
    s = max(1.0, min(2.25, float(scale)))
    base_pt = round(10.5 * s, 1)
    t1_pt = round(19.0 * s, 1)
    t2_pt = round(15.0 * s, 1)
    t3_pt = round(12.5 * s, 1)
    small_pt = round(9.2 * s, 1)
    mono_pt = round(9.5 * s, 1)
    pad_v = max(6, int(round(7 * s)))
    pad_h = max(10, int(round(14 * s)))
    row_min_h = max(44, int(round(48 * s)))
    btn_min_h = max(34, int(round(36 * s)))
    rad = max(8, int(round(10 * s)))
    return f"""
window.kosmio-installer {{
    font-size: {base_pt}pt;
}}
window.kosmio-installer .title-1 {{
    font-size: {t1_pt}pt;
    font-weight: 700;
}}
window.kosmio-installer .title-2 {{
    font-size: {t2_pt}pt;
    font-weight: 700;
}}
window.kosmio-installer .title-3 {{
    font-size: {t3_pt}pt;
    font-weight: 700;
}}
window.kosmio-installer .dim-label,
window.kosmio-installer .subtitle {{
    font-size: {small_pt}pt;
}}
window.kosmio-installer button {{
    min-height: {btn_min_h}px;
    padding: {pad_v}px {pad_h}px;
    border-radius: {rad}px;
}}
window.kosmio-installer row {{
    min-height: {row_min_h}px;
    padding-top: {max(4, int(round(4 * s)))}px;
    padding-bottom: {max(4, int(round(4 * s)))}px;
}}
window.kosmio-installer textview {{
    font-size: {mono_pt}pt;
}}
window.kosmio-installer progressbar trough {{
    min-height: {max(10, int(round(10 * s)))}px;
}}
window.kosmio-installer .kosmio-zoom-btn {{
    min-height: {max(28, int(round(30 * s)))}px;
    min-width: {max(34, int(round(36 * s)))}px;
    padding: {max(3, int(round(4 * s)))}px {max(6, int(round(8 * s)))}px;
}}
"""


def detect_hardware_summary() -> tuple[str, str]:
    gpu = "NVIDIA (nvdriver) / Intel HD & Arc / AMD AMDGPU — Multi-GPU-Stack bereit"
    wifi = "Intel (iwlwifi) / AMD MediaTek (mt792x) / Qualcomm (ath10k-12k) 802.11n–be bereit"
    if shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            vgas = [ln.split(": ", 1)[-1] for ln in proc.stdout.splitlines() if "VGA" in ln or "3D controller" in ln]
            nets = [ln.split(": ", 1)[-1] for ln in proc.stdout.splitlines() if "Network controller" in ln or "Wi-Fi" in ln]
            if vgas:
                gpu = " | ".join(vgas[:2])
            if nets:
                wifi = " | ".join(nets[:2])
    return gpu, wifi


# ---------------------------------------------------------------------------
# Interaktive HTML-Vorschau (z. B. direkt auf Windows zum Testen & Ansehen!)
# ---------------------------------------------------------------------------
def export_html_preview(paths: dict[str, Path], rel: dict[str, str], snapshot: dict[str, Any], out_path: Path) -> int:
    accent1 = rel["KOSMIO_ACCENT_PRIMARY"]
    accent2 = rel["KOSMIO_ACCENT_SECONDARY"]
    gpu, wifi = detect_hardware_summary()
    disks = detect_disks()
    existing_oses = detect_existing_oses()
    os_badges = " • ".join(html.escape(o) for o in existing_oses)

    def img_uri(folder: Path, name: str) -> str:
        return "file:///" + (folder / name).resolve().as_posix()

    welcome_img = img_uri(paths["assets"], "welcome-banner.png")
    drivers_img = img_uri(paths["assets"], "drivers-gaming.png")
    subsys_img = img_uri(paths["assets"], "subsystems-worlds.png")
    btrfs_img = img_uri(paths["assets"], "btrfs-atomic.png")
    animal_img = img_uri(paths["animals"], rel["KOSMIO_ASSET"])

    disk_opts = "".join(
        f"<option value='{html.escape(d['path'])}'>{html.escape(d['path'])} — {html.escape(d['size'])} ({html.escape(d['model'])})</option>"
        for d in disks
    )
    sidebar_items = "".join(
        f"<div class='step-item' data-step='{idx}' onclick='goStep({idx})'>"
        f"<span class='dot'>{idx + 1}</span><div><strong>{html.escape(title.split('. ', 1)[1])}</strong><small>{html.escape(sub)}</small></div></div>"
        for idx, (_, title, sub) in enumerate(STEPS)
    )

    page = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])} — Grafischer Installer</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#070b14; color:#e9f0fb; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:1.5rem; }}
  .window {{ width:1120px; max-width:100%; min-height:690px; background:#0f1626; border:1px solid #24324d; border-radius:20px; overflow:hidden; display:grid; grid-template-columns:280px 1fr; box-shadow:0 30px 90px rgba(0,0,0,.65); }}
  .sidebar {{ background:#0b101d; border-right:1px solid #1e2a42; padding:1.4rem; display:flex; flex-direction:column; gap:.55rem; }}
  .brand {{ display:flex; align-items:center; gap:.85rem; padding-bottom:1rem; margin-bottom:.6rem; border-bottom:1px solid #1e2a42; }}
  .brand img {{ width:54px; height:54px; border-radius:12px; border:2px solid {accent1}; background:#000; }}
  .brand h2 {{ margin:0; font-size:1.15rem; background:linear-gradient(90deg,{accent1},{accent2}); -webkit-background-clip:text; color:transparent; }}
  .brand span {{ font-size:.8rem; color:#96aac7; }}
  .step-item {{ display:flex; gap:.75rem; align-items:center; padding:.6rem .7rem; border-radius:12px; cursor:pointer; transition:.2s; color:#9eb0cb; }}
  .step-item:hover {{ background:#151f33; }}
  .step-item.active {{ background:linear-gradient(90deg, rgba(0,229,255,.16), rgba(124,77,255,.14)); color:#fff; border:1px solid rgba(0,229,255,.35); }}
  .step-item.done .dot {{ background:#00e676; color:#04120a; }}
  .step-item .dot {{ width:26px; height:26px; border-radius:50%; background:#1b273e; display:grid; place-items:center; font-weight:700; font-size:.8rem; flex:none; }}
  .step-item.active .dot {{ background:{accent1}; color:#041019; }}
  .step-item small {{ display:block; font-size:.73rem; color:#7f93b2; }}
  .content {{ display:flex; flex-direction:column; justify-content:space-between; }}
  .pane {{ display:none; padding:1.6rem 2rem; animation:fade .22s ease; }}
  .pane.active {{ display:block; }}
  @keyframes fade {{ from {{ opacity:0; transform:translateY(6px); }} to {{ opacity:1; transform:none; }} }}
  .hero-img {{ width:100%; height:220px; object-fit:cover; border-radius:14px; border:1px solid #24334e; margin-bottom:1.1rem; }}
  h1 {{ margin:.2rem 0 .4rem; font-size:1.55rem; }}
  p.lead {{ color:#9eb2ce; margin-top:0; line-height:1.5; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:1rem; }}
  .card {{ background:#141e33; border:1px solid #243451; border-radius:14px; padding:1rem 1.1rem; }}
  .card label {{ display:block; font-size:.82rem; color:#92a8c8; margin-bottom:.35rem; }}
  select, input[type=text], input[type=password] {{ width:100%; padding:.6rem .75rem; border-radius:9px; border:1px solid #2d4061; background:#0a101d; color:#fff; font-size:.92rem; }}
  .toggle {{ display:flex; align-items:flex-start; gap:.75rem; padding:.75rem; border-radius:12px; background:#141e33; border:1px solid #243451; margin-bottom:.65rem; }}
  .toggle input {{ margin-top:4px; transform:scale(1.2); accent-color:{accent1}; }}
  .bar-layout {{ display:flex; height:28px; border-radius:9px; overflow:hidden; margin:.8rem 0; border:1px solid #2d4163; font-size:.72rem; font-weight:700; }}
  .bar-layout div {{ display:grid; place-items:center; color:#05101a; }}
  .footer {{ display:flex; justify-content:space-between; align-items:center; padding:1rem 2rem; border-top:1px solid #1e2a42; background:#0c1220; }}
  button {{ padding:.68rem 1.35rem; border-radius:10px; border:0; font-weight:600; cursor:pointer; font-size:.93rem; }}
  .btn-sec {{ background:#1a263d; color:#d7e3f5; }}
  .btn-pri {{ background:linear-gradient(90deg,{accent1},{accent2}); color:#04101a; }}
  .prog-track {{ width:100%; height:12px; background:#19253b; border-radius:999px; overflow:hidden; margin:1rem 0 .5rem; }}
  .prog-fill {{ height:100%; width:0%; background:linear-gradient(90deg,{accent1},{accent2}); transition:width .35s; }}
  .badge {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:.78rem; background:#192842; color:{accent1}; border:1px solid rgba(0,229,255,.3); }}
</style>
</head>
<body>
<div class="window">
  <aside class="sidebar">
    <div class="brand">
      <img src="{animal_img}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
      <div>
        <h2>{html.escape(rel['KOSMIO_NAME'])}</h2>
        <span>{html.escape(rel['KOSMIO_VERSION'])} • „{html.escape(rel['KOSMIO_CODENAME'])}“</span>
      </div>
    </div>
    {sidebar_items}
  </aside>
  <main class="content">
    <div>
      <!-- 0: Willkommen -->
      <section class="pane active" id="pane-0">
        <img class="hero-img" src="{welcome_img}" alt="Willkommen bei Kosmio OS">
        <span class="badge">Arch Mainline • COSMIC Wayland • Esperanto-Release „{html.escape(rel['KOSMIO_CODENAME'])}“</span>
        <h1>Willkommen bei {html.escape(rel['KOSMIO_NAME'])}</h1>
        <p class="lead">Dieser geführte Assistent richtet Kosmio OS mit atomarem Btrfs-A/B-System, aktuellen Build-Time-Paketen, allen Grafik-/WLAN-Treibern und deinen Wunsch-Subsystemen ein.</p>
        <div class="grid2">
          <div class="card">
            <label>Systemsprache</label>
            <select id="locale"><option value="de_DE.UTF-8">Deutsch (Deutschland)</option><option value="de_AT.UTF-8">Deutsch (Österreich)</option><option value="de_CH.UTF-8">Deutsch (Schweiz)</option><option value="en_US.UTF-8">English (US)</option></select>
          </div>
          <div class="card">
            <label>Tastaturlayout & Zeitzone</label>
            <select id="keymap"><option value="de-latin1">Deutsch (QWERTZ)</option><option value="us">English (US QWERTY)</option></select>
          </div>
          <div class="card" style="grid-column:span 2">
            <label>Anzeige-Skalierung (High DPI für 4K/5K &amp; VMs)</label>
            <select id="displayScale" onchange="applyPreviewScale(this.value)">
              <option value="auto" selected>Automatisch (HiDPI empfohlen — erkennt 4K/QHD automatisch)</option>
              <option value="1.0">100% (Standard)</option>
              <option value="1.25">125% (QHD / 1440p)</option>
              <option value="1.5">150% (HiDPI)</option>
              <option value="1.75">175% (4K UHD empfohlen)</option>
              <option value="2.0">200% (4K / 5K Retina)</option>
            </select>
          </div>
        </div>
      </section>

      <!-- 1: Treiber & Build-Time Pakete -->
      <section class="pane" id="pane-1">
        <img class="hero-img" src="{drivers_img}" alt="Treiber & Gaming">
        <h1>Hardware, Treiber & Offline-Paket-Snapshot</h1>
        <p class="lead"><strong>Grafik:</strong> {html.escape(gpu)}<br><strong>WLAN:</strong> {html.escape(wifi)}</p>
        <div class="toggle"><input type="checkbox" id="offlineRepo" checked><div><strong>Build-Time-Paket-Snapshot mit ausliefern ({snapshot.get('package_count', 0)} Pakete • {snapshot.get('total_size_mb', 0)} MiB)</strong><br><small>Kopiert das zum Build-Zeitpunkt tagesaktuelle Offline-Repo (<code>/opt/kosmio-offline-repo</code>) direkt auf das Zielsystem.</small></div></div>
        <div class="toggle"><input type="checkbox" id="gamingStack" checked><div><strong>Vivaldi Browser, MailCraft, LibreOffice, Steam/Proton &amp; Lutris/DOSBox/ScummVM</strong><br><small>Inkl. Gamescope, GameMode, MangoHud und 8 kuratierten LucasArts-/DOSBox-Lutris-Skripten.</small></div></div>
        <div class="toggle"><input type="checkbox" id="profDev" checked><div><strong>Developer-Workstation-Profil (Zed, Code - OSS, Neovim, Rust, Python/uv, Node.js/pnpm, Go, GitHub CLI)</strong><br><small>Sofort einsatzbereite Entwicklungsumgebung inkl. Docker Desktop, Lazygit, ripgrep &amp; tmux.</small></div></div>
        <div class="toggle"><input type="checkbox" id="profCreative" checked><div><strong>Kreativ- &amp; Medien-Studio (OBS Studio, GIMP, Inkscape, Kdenlive, Audacity, Blender, Krita)</strong><br><small>Hardware-beschleunigte Medienproduktion mit PipeWire/Wayland Screen-Capture.</small></div></div>
        <div class="toggle"><input type="checkbox" id="proAudio" checked><div><strong>Pro-Audio / DAW Low-Latency Studio (Ardour, Carla, Calf, LSP-Plugins, Yabridge &amp; Realtime-Tuning)</strong><br><small>PipeWire/JACK-Echtzeit-Limits (<code>rtprio 98</code>), MIDI &amp; Windows VST2/VST3-Unterstützung.</small></div></div>
        <div class="toggle"><input type="checkbox" id="fido2Hw" checked><div><strong>Hardware-Sicherheit &amp; Backup-Center (YubiKey/FIDO2 PAM/LUKS2 + Restic/Borg/Rclone)</strong><br><small>YubiKey/FIDO2-Touch für Login/sudo/LUKS2, Smartcard (<code>pcscd</code>) &amp; verschlüsselte Backups.</small></div></div>
        <div class="toggle"><input type="checkbox" id="localAi" checked><div><strong>Lokale KI-Suite (Ollama + Open WebUI, 100% Offline mit CUDA/ROCm/Vulkan Auto-Setup)</strong><br><small>Plus AirPrint/AirScan, Laptop-Energiecenter, Display-Pro (ICC/HDR), Tailscale/ZeroTier &amp; USBGuard/ClamAV.</small></div></div>
        <div class="toggle"><input type="checkbox" id="nvidiaKms" checked><div><strong>Multi-GPU-Stack (NVIDIA nvdriver KMS, Intel HD/Arc, AMD RADV)</strong><br><small>Automatische Wayland-KMS-Optimierung für COSMIC Desktop &amp; Plymouth.</small></div></div>
      </section>

      <!-- 2: Subsysteme -->
      <section class="pane" id="pane-2">
        <img class="hero-img" src="{subsys_img}" alt="Multi-OS Subsysteme">
        <h1>Multi-OS Subsysteme auswählen (6 Welten)</h1>
        <p class="lead">Wähle explizit aus, welche zusätzlichen Betriebssystem-Welten direkt auf Kosmio OS eingerichtet werden sollen:</p>
        <div class="toggle"><input type="checkbox" id="subAndroid" checked><div><strong>Android-Subsystem (Waydroid + LineageOS GAPPS + BinderFS)</strong><br><small>Native Android-Apps im Multi-Window-Modus direkt im COSMIC Wayland Desktop.</small></div></div>
        <div class="toggle"><input type="checkbox" id="subMacos" checked><div><strong>macOS / OS X Subsystem (Darling + KVM/QEMU Q35/OVMF)</strong><br><small>Open-Source Darling-Schicht für Mach-O/CLI plus Q35+OVMF-Assistent für eigenes macOS-Image.</small></div></div>
        <div class="toggle"><input type="checkbox" id="subClassicMac" checked><div><strong>Classic Mac OS Subsystem (System 7.1–Mac OS 9.2.2)</strong><br><small>PowerPC Mac99 + OpenBIOS (<code>qemu-system-ppc</code>, kein Apple-ROM nötig) &amp; 68k Quadra 800 (<code>qemu-system-m68k</code>) inkl. Platinum-Theme.</small></div></div>
        <div class="toggle"><input type="checkbox" id="subWindows" checked><div><strong>Windows-Subsystem (Wine-Staging + DXVK + VKD3D + Steam Proton)</strong><br><small>Direkter Start von <code>.exe</code>/<code>.msi</code>-Programmen und Bottles-Integration.</small></div></div>
        <div class="toggle"><input type="checkbox" id="subDosbox" checked><div><strong>DOSBox / Retro-DOS &amp; LucasArts Subsystem (DOSBox + ScummVM + FluidSynth)</strong><br><small>Klassische DOS-Spiele &amp; Programme inkl. 8 kuratierter LucasArts-Lutris-Skripte (Monkey Island, Indy, Day of the Tentacle …).</small></div></div>
        <div class="toggle"><input type="checkbox" id="subIos"><div><strong>iOS / iDroid Subsystem (Experimentell via qemu-system-aarch64 + VirGL)</strong><br><small>ARM64-QEMU-VM mit EDK2 AArch64 UEFI &amp; iDroid-Bootstrap (experimentell, eigenes iOS-IPSW erforderlich).</small></div></div>
      </section>

      <!-- 3: Laufwerk, Koexistenz (Dual-Boot) & Btrfs A/B -->
      <section class="pane" id="pane-3">
        <img class="hero-img" src="{btrfs_img}" alt="Atomares Btrfs A/B & Koexistenz">
        <h1>Installationsart, Koexistenz &amp; Btrfs A/B-Layout</h1>
        <p class="lead"><strong>Erkannte Systeme:</strong> {os_badges}</p>
        <div class="card" style="margin-bottom:.85rem">
          <label>Installationsmodus (automatischer Vorschlag: Komplette SSD nutzen)</label>
          <select id="installMode" onchange="updateCoexistUi()">
            <option value="erase" selected>Komplette SSD / Gesamtes Laufwerk für Kosmio OS nutzen (Empfohlen — GPT + EFI + Btrfs A/B)</option>
            <option value="coexist">Kosmio OS neben bestehendem Betriebssystem installieren (Dual-Boot / Koexistenz)</option>
          </select>
          <div id="coexistSliderBox" style="margin-top:.8rem;display:none">
            <label>Speicherplatz-Aufteilung (Dual-Boot): <strong id="coexistGbLbl">120 GB für Kosmio OS</strong></label>
            <input type="range" id="coexistGb" min="40" max="500" step="10" value="120" style="width:100%" oninput="updateCoexistUi()">
            <div class="bar-layout">
              <div id="barOther" style="width:65%;background:#3b82f6">Bestehendes OS (Windows/Linux) — bleibt erhalten</div>
              <div style="width:8%;background:#ffb300">EFI</div>
              <div id="barKosmio" style="width:27%;background:{accent1}">Kosmio Btrfs A/B (120G)</div>
            </div>
            <small style="color:#92a8c8">Nutzt die vorhandene EFI-Systempartition • <code>systemd-boot</code> &amp; <code>os-prober</code> zeigen beide Systeme im Bootmenü.</small>
          </div>
        </div>
        <div class="card">
          <label>Ziellaufwerk</label>
          <select id="disk">{disk_opts}</select>
          <div class="bar-layout">
            <div style="width:12%;background:#ffb300">EFI 1G</div>
            <div style="width:24%;background:{accent1}">@root-a</div>
            <div style="width:24%;background:{accent2}">@root-b</div>
            <div style="width:25%;background:#00e676">@home</div>
            <div style="width:15%;background:#ff6d00">@snapshots</div>
          </div>
          <small style="color:#92a8c8">Komprimiertes Btrfs (zstd:3) • USB 3.x / USB4 / Thunderbolt Boot-Unterstützung integriert.</small>
        </div>
        <div class="toggle" style="margin-top:.85rem"><input type="checkbox" id="secureBoot" checked><div><strong>UEFI Secure Boot aktivieren (sbctl + MOK + Microsoft-OEM-Keys)</strong><br><small>Signiert Kernel &amp; systemd-boot automatisch bei Installation, Updates und atomaren A/B-Upgrades.</small></div></div>
        <div class="toggle"><input type="checkbox" id="luksEnc" checked><div><strong>LUKS2-Vollverschlüsselung aktivieren (Argon2id + 32-Zeichen Recovery-Key)</strong><br><small>Verschlüsselt die Kosmio Btrfs-A/B-Partition inkl. /home &amp; Subsystemen.</small></div></div>
        <div class="toggle"><input type="checkbox" id="tpm2Auto" checked><div><strong>TPM2 Auto-Unlock aktivieren (systemd-cryptenroll PCR 7)</strong><br><small>Entsperrt die LUKS2-Partition automatisch auf dieser Hardware (wie BitLocker/FileVault); Recovery-Key bleibt als Fallback.</small></div></div>
      </section>

      <!-- 4: Benutzerkonto -->
      <section class="pane" id="pane-4">
        <h1>Benutzerkonto & Computername</h1>
        <p class="lead">Erstelle dein persönliches Administratorkonto für Kosmio OS.</p>
        <div class="grid2">
          <div class="card"><label>Vollständiger Name</label><input type="text" id="fullname" value="Kosmio Benutzer"></div>
          <div class="card"><label>Benutzername</label><input type="text" id="username" value="kosmio"></div>
          <div class="card"><label>Computername (Hostname)</label><input type="text" id="hostname" value="kosmio"></div>
          <div class="card"><label>Passwort</label><input type="password" id="password" value="kosmio"></div>
        </div>
      </section>

      <!-- 5: Übersicht -->
      <section class="pane" id="pane-5">
        <h1>Installations-Übersicht</h1>
        <p class="lead">Bitte prüfe deine Einstellungen vor dem Start der Installation:</p>
        <div class="card" id="summaryBox" style="line-height:1.8"></div>
        <div class="toggle" style="margin-top:1rem"><input type="checkbox" id="confirmErase" checked><div><strong>Ich bestätige, dass das ausgewählte Ziellaufwerk für das Kosmio Btrfs-A/B-Layout formatiert wird.</strong></div></div>
      </section>

      <!-- 6: Installation & Slideshow -->
      <section class="pane" id="pane-6">
        <img class="hero-img" id="slideImg" src="{welcome_img}" alt="Kosmio Slideshow">
        <h1 id="slideTitle">Kosmio OS wird installiert...</h1>
        <p class="lead" id="slideDesc">Richte atomares Btrfs A/B-Layout ein und liefere aktuelle Build-Time-Pakete aus.</p>
        <div class="prog-track"><div class="prog-fill" id="progFill"></div></div>
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:.5rem;margin-top:.35rem">
          <small id="progStatus" style="color:{accent1}">Bereit...</small>
          <small id="progEta" style="color:#a7bddf">Voraussichtlich noch ca. 2 Min. 10 Sek.</small>
        </div>
        <small id="progPkgStats" style="display:block;color:#8fa6cb;margin-top:.3rem">Pakete: 0 von {snapshot.get('package_count', 0)} • 0,0 von {snapshot.get('total_size_mb', 0)} MB</small>
      </section>

      <!-- 7: Fertig -->
      <section class="pane" id="pane-7" style="text-align:center;padding-top:2.5rem">
        <img src="{animal_img}" style="width:148px;height:148px;border-radius:20px;border:2px solid {accent1};background:#000" alt="Lupo">
        <h1>Installation abgeschlossen!</h1>
        <p class="lead"><strong>{html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])} „{html.escape(rel['KOSMIO_CODENAME'])}“</strong> ist in Btrfs <strong>Slot A</strong> installiert – inklusive aktuellem Paket-Snapshot, farbigem Bootscreen und Third-Party Notices.</p>
        <p><span class="badge">systemd-boot +3 Auto-Rollback aktiv</span> <span class="badge">UEFI Secure Boot signiert</span> <span class="badge">COSMIC Wayland bereit</span></p>
      </section>
    </div>

    <footer class="footer">
      <button class="btn-sec" id="btnBack" onclick="prevStep()">Zurück</button>
      <div style="display:flex;align-items:center;gap:.6rem">
        <span style="color:#7d91b0;font-size:.85rem" id="stepCounter">Schritt 1 von 8</span>
        <span style="color:#314466">|</span>
        <button class="btn-sec" style="padding:.3rem .65rem;font-size:.8rem" onclick="stepPreviewScale(-1)" title="Kleiner">A−</button>
        <span id="zoomBadge" style="font-size:.8rem;color:{accent1};min-width:52px;text-align:center">HiDPI</span>
        <button class="btn-sec" style="padding:.3rem .65rem;font-size:.8rem" onclick="stepPreviewScale(1)" title="Größer">A+</button>
      </div>
      <button class="btn-pri" id="btnNext" onclick="nextStep()">Weiter</button>
    </footer>
  </main>
</div>
<script>
let cur = 0;
const slides = [
  {{ img: "{welcome_img}", title: "COSMIC Desktop (Wayland)", desc: "Schnell, modern und ressourcenschonend auf Arch Mainline." }},
  {{ img: "{drivers_img}", title: "Gaming & Multi-GPU ab Werk", desc: "Vivaldi, Steam, Proton Experimental sowie NVIDIA, Intel & AMD Treiber sind direkt einsatzbereit." }},
  {{ img: "{subsys_img}", title: "Alle Welten vereint", desc: "Android (Waydroid), macOS (Darling + KVM) und Windows (Wine/DXVK/Proton) unter einem Dach." }},
  {{ img: "{btrfs_img}", title: "Sorgenfreie In-Place-Upgrades", desc: "Atomare Btrfs-A/B-Slots und Snapshots schützen zuverlässig vor Datenverlust und Paketkonflikten." }}
];
function updateCoexistUi() {{
  const isCoexist = document.getElementById('installMode').value === 'coexist';
  document.getElementById('coexistSliderBox').style.display = isCoexist ? 'block' : 'none';
  const gb = parseInt(document.getElementById('coexistGb').value, 10) || 120;
  document.getElementById('coexistGbLbl').textContent = `${{gb}} GB für Kosmio OS`;
  const kPct = Math.min(70, Math.max(18, Math.round(gb / 6)));
  document.getElementById('barKosmio').style.width = `${{kPct}}%`;
  document.getElementById('barKosmio').textContent = `Kosmio Btrfs A/B (${{gb}}G)`;
  document.getElementById('barOther').style.width = `${{92 - kPct}}%`;
}}
function applyPreviewScale(val) {{
  const winEl = document.querySelector('.window');
  const sel = document.getElementById('displayScale');
  if (sel && sel.value !== val) sel.value = val;
  const z = val === 'auto' ? 1.0 : Math.max(0.85, Math.min(1.4, parseFloat(val) || 1.0));
  winEl.style.zoom = z;
  document.getElementById('zoomBadge').textContent = val === 'auto' ? 'HiDPI' : Math.round((parseFloat(val) || 1.0) * 100) + '%';
}}
function stepPreviewScale(delta) {{
  const steps = ['1.0', '1.25', '1.5', '1.75', '2.0'];
  const curVal = document.getElementById('displayScale').value;
  let idx = steps.indexOf(curVal);
  if (idx < 0) idx = 0;
  idx = Math.max(0, Math.min(steps.length - 1, idx + delta));
  applyPreviewScale(steps[idx]);
}}
function renderSummary() {{
  const modeVal = document.getElementById('installMode').value;
  const modeDesc = modeVal === 'coexist'
    ? `Dual-Boot / Koexistenz (${{document.getElementById('coexistGb').value}} GB Kosmio neben bestehendem OS, EFI bleibt erhalten)`
    : 'Gesamtes Laufwerk löschen (GPT + EFI + Btrfs A/B)';
  document.getElementById('summaryBox').innerHTML =
    `<strong>Release:</strong> {html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])} („{html.escape(rel['KOSMIO_CODENAME'])}“)<br>` +
    `<strong>Sprache / Tastatur:</strong> ${{document.getElementById('locale').value}} / ${{document.getElementById('keymap').value}}<br>` +
    `<strong>Anzeige-Skalierung (HiDPI):</strong> ${{document.getElementById('displayScale').value}}<br>` +
    `<strong>Installationsart:</strong> ${{modeDesc}}<br>` +
    `<strong>Ziellaufwerk:</strong> ${{document.getElementById('disk').value}}<br>` +
    `<strong>Offline-Paket-Snapshot:</strong> ${{document.getElementById('offlineRepo').checked ? 'Ja (mit ausliefern)' : 'Nein'}}<br>` +
    `<strong>UEFI Secure Boot:</strong> ${{document.getElementById('secureBoot').checked ? 'Aktiv (sbctl + MOK + Microsoft-OEM-Keys)' : 'Deaktiviert'}}<br>` +
    `<strong>Verschlüsselung:</strong> ${{document.getElementById('luksEnc').checked ? ('LUKS2 Argon2id + Recovery-Key' + (document.getElementById('tpm2Auto').checked ? ' + TPM2 Auto-Unlock' : '')) : 'Unverschlüsselt'}}<br>` +
    `<strong>Subsysteme:</strong> ` +
    [
      document.getElementById('subAndroid').checked ? 'Android (Waydroid)' : null,
      document.getElementById('subMacos').checked ? 'macOS/OS X' : null,
      document.getElementById('subClassicMac').checked ? 'Classic Mac OS (Sys 7–9)' : null,
      document.getElementById('subWindows').checked ? 'Windows (Wine/Proton)' : null,
      document.getElementById('subDosbox').checked ? 'DOSBox & LucasArts' : null,
      document.getElementById('subIos').checked ? 'iOS/iDroid (exp.)' : null,
    ].filter(Boolean).join(', ') +
    `<br><strong>Benutzer:</strong> ${{document.getElementById('fullname').value}} (${{document.getElementById('username').value}}@${{document.getElementById('hostname').value}})`;
}}
function goStep(n) {{
  cur = Math.max(0, Math.min(7, n));
  if (cur === 5) renderSummary();
  document.querySelectorAll('.pane').forEach((p, i) => p.classList.toggle('active', i === cur));
  document.querySelectorAll('.step-item').forEach((s, i) => {{
    s.classList.toggle('active', i === cur);
    s.classList.toggle('done', i < cur);
  }});
  document.getElementById('stepCounter').textContent = `Schritt ${{cur + 1}} von 8`;
  document.getElementById('btnBack').style.visibility = cur === 0 || cur === 6 || cur === 7 ? 'hidden' : 'visible';
  const nextBtn = document.getElementById('btnNext');
  if (cur === 5) nextBtn.textContent = 'Jetzt installieren';
  else if (cur === 7) nextBtn.textContent = 'Jetzt neu starten';
  else nextBtn.textContent = 'Weiter';
  nextBtn.disabled = (cur === 6);
  if (cur === 6) runDemoInstall();
}}
function nextStep() {{ if (cur < 7) goStep(cur + 1); }}
function prevStep() {{ if (cur > 0) goStep(cur - 1); }}
function runDemoInstall() {{
  const totalPkgs = {int(snapshot.get('package_count', 0)) or 1680};
  const totalMb = {float(snapshot.get('total_size_mb', 0)) or 6045.1};
  const stages = [
    [15, 'Partitioniere komplette SSD & erstelle Btrfs A/B-Subvolumes...', 0, 0, 'Voraussichtlich noch ca. 1 Min. 50 Sek.'],
    [42, 'Kopiere Kosmio OS Systemdateien atomar nach @root-a...', Math.round(totalPkgs * 0.35), (totalMb * 0.35).toFixed(1), 'Voraussichtlich noch ca. 1 Min. 05 Sek.'],
    [70, 'Liefere aktuelle Build-Time-Paketversionen in /opt/kosmio-offline-repo aus...', Math.round(totalPkgs * 0.85), (totalMb * 0.85).toFixed(1), 'Voraussichtlich noch ca. 28 Sek.'],
    [88, 'Richte Benutzer, Subsysteme, Multithread-initramfs (-T0) & Secure Boot ein...', totalPkgs, totalMb.toFixed(1), 'Voraussichtlich noch ca. 10 Sek.'],
    [100, 'Installation in Btrfs Slot A abgeschlossen!', totalPkgs, totalMb.toFixed(1), 'Abgeschlossen']
  ];
  let idx = 0;
  const iv = setInterval(() => {{
    const s = slides[idx % slides.length];
    document.getElementById('slideImg').src = s.img;
    document.getElementById('slideTitle').textContent = s.title;
    document.getElementById('slideDesc').textContent = s.desc;
    const [pct, msg, doneP, doneM, etaTxt] = stages[idx];
    document.getElementById('progFill').style.width = pct + '%';
    document.getElementById('progStatus').textContent = `${{pct}}% — ${{msg}}`;
    document.getElementById('progEta').textContent = etaTxt;
    document.getElementById('progPkgStats').textContent = `Pakete: ${{doneP}} von ${{totalPkgs}} • ${{doneM}} von ${{totalMb.toFixed(1)}} MB`;
    idx++;
    if (idx >= stages.length) {{
      clearInterval(iv);
      setTimeout(() => goStep(7), 700);
    }}
  }}, 900);
}}
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"[Installer-UI] Interaktive HTML-Vorschau erstellt: {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Native GTK4 + Libadwaita Guided Graphical Installer (COSMIC Wayland)
# ---------------------------------------------------------------------------
def run_gtk4_installer(
    paths: dict[str, Path],
    rel: dict[str, str],
    snapshot: dict[str, Any],
    requested_scale: str = "auto",
) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk  # type: ignore

    cfg = InstallConfig(display_scale=normalize_scale_choice(requested_scale))
    disks = detect_disks()
    if disks:
        cfg.disk = disks[0]["path"]
    gpu_info, wifi_info = detect_hardware_summary()

    class KosmioInstallerApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Installer")
            self.step_idx = 0
            self.slide_idx = 0
            self.slide_source_id: int | None = None
            self.eta_source_id: int | None = None
            self.install_started_at: float | None = None
            self.install_pct: float = 0.0
            self.last_stats: dict[str, Any] = {
                "done_pkgs": 0,
                "total_pkgs": int(snapshot.get("package_count", 0) or 0),
                "done_mb": 0.0,
                "total_mb": float(snapshot.get("total_size_mb", 0.0) or 0.0),
                "speed_mbs": 0.0,
            }
            self.is_fullscreen: bool = True
            self.scale_choice: str = cfg.display_scale
            self.ui_scale: float = 1.0
            self.mon_w: int = 1920
            self.mon_h: int = 1080
            self.mon_scale: int = 1
            self.css_provider: Any = None
            self.banners: list[Any] = []
            self.mascot_pic: Any = None
            self.done_pic: Any = None
            self.sidebar: Any = None
            self.log_scroll: Any = None
            self._syncing_scale_ui = False

        def _detect_primary_monitor(self) -> tuple[int, int, int]:
            display = Gdk.Display.get_default()
            if display is not None:
                try:
                    monitors = display.get_monitors()
                    if monitors and monitors.get_n_items() > 0:
                        mon = monitors.get_item(0)
                        geom = mon.get_geometry()
                        s_fac = max(1, int(mon.get_scale_factor() or 1))
                        if geom.width > 0 and geom.height > 0:
                            return int(geom.width), int(geom.height), s_fac
                except Exception:
                    pass
            return 1920, 1080, 1

        def _apply_ui_scale(self, choice: str, notify_compositor: bool = False) -> None:
            self.scale_choice = normalize_scale_choice(choice)
            cfg.display_scale = self.scale_choice
            self.ui_scale = compute_installer_ui_scale(
                self.mon_w, self.mon_h, self.mon_scale, self.scale_choice
            )
            s = self.ui_scale

            # 1. GTK4 CSS live aktualisieren
            display = Gdk.Display.get_default()
            if display is not None:
                if self.css_provider is None:
                    self.css_provider = Gtk.CssProvider()
                    Gtk.StyleContext.add_provider_for_display(
                        display,
                        self.css_provider,
                        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
                    )
                self.css_provider.load_from_data(build_installer_hidpi_css(s).encode("utf-8"))

            # 2. Fenster, Sidebar, Banner & Maskottchen proportional skalieren
            target_w = min(int(round(1140 * s)), max(920, int(self.mon_w * 0.92)))
            target_h = min(int(round(740 * s)), max(620, int(self.mon_h * 0.90)))
            if hasattr(self, "win") and self.win is not None:
                self.win.set_default_size(target_w, target_h)
            if self.sidebar is not None:
                self.sidebar.set_size_request(int(round(285 * s)), -1)
            if self.mascot_pic is not None:
                ms = int(round(72 * s))
                self.mascot_pic.set_size_request(ms, ms)
            for pic in self.banners:
                pic.set_size_request(-1, int(round(215 * s)))
            if hasattr(self, "slide_pic") and self.slide_pic is not None:
                self.slide_pic.set_size_request(-1, int(round(235 * s)))
            if self.done_pic is not None:
                ds = int(round(160 * s))
                self.done_pic.set_size_request(ds, ds)
            if self.log_scroll is not None:
                self.log_scroll.set_min_content_height(int(round(150 * s)))

            # 3. UI-Anzeigen (Zoom-Label & Dropdown) synchron halten
            pct = int(round(s * 100))
            if hasattr(self, "lbl_zoom") and self.lbl_zoom is not None:
                tag = f"Auto ({pct}%)" if self.scale_choice == "auto" else f"{pct}%"
                self.lbl_zoom.set_label(tag)
            if hasattr(self, "dd_scale") and self.dd_scale is not None and not self._syncing_scale_ui:
                self._syncing_scale_ui = True
                try:
                    idx = SCALE_OPTIONS.index(self.scale_choice) if self.scale_choice in SCALE_OPTIONS else 0
                    self.dd_scale.set_selected(idx)
                finally:
                    self._syncing_scale_ui = False

            # 4. Optional Live-Desktop via kosmio-hidpi mitskalieren (non-blocking)
            if notify_compositor and shutil.which("kosmio-hidpi"):
                subprocess.Popen(
                    ["kosmio-hidpi", "apply", "--scale", self.scale_choice],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

        def _step_zoom(self, delta: int) -> None:
            fixed = ["1.0", "1.25", "1.5", "1.75", "2.0"]
            cur_eff = normalize_scale_choice(f"{self.ui_scale:.2f}")
            idx = fixed.index(cur_eff) if cur_eff in fixed else 0
            new_idx = max(0, min(len(fixed) - 1, idx + delta))
            self._apply_ui_scale(fixed[new_idx], notify_compositor=False)

        def _make_banner(self, filename: str) -> Gtk.Widget:
            img_path = paths["assets"] / filename
            if img_path.exists():
                pic = Gtk.Picture.new_for_filename(str(img_path))
                pic.set_size_request(-1, int(round(215 * self.ui_scale)))
                pic.set_content_fit(Gtk.ContentFit.COVER)
                self.banners.append(pic)
                frame = Gtk.Frame()
                frame.set_child(pic)
                return frame
            return Gtk.Label(label=f"[Grafik: {filename}]")

        def do_activate(self) -> None:
            self.mon_w, self.mon_h, self.mon_scale = self._detect_primary_monitor()
            self.ui_scale = compute_installer_ui_scale(
                self.mon_w, self.mon_h, self.mon_scale, self.scale_choice
            )

            win = Adw.ApplicationWindow(application=self)
            win.add_css_class("kosmio-installer")
            win.set_title(f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} — Geführter Installer")
            self.win = win

            # Tastenkürzel F11 (Vollbild) & Ctrl++ / Ctrl+- / Ctrl+0 für schnellen HiDPI-Zoom
            key_ctrl = Gtk.EventControllerKey()

            def _toggle_fullscreen() -> None:
                self.is_fullscreen = not self.is_fullscreen
                if self.is_fullscreen:
                    win.fullscreen()
                else:
                    win.unfullscreen()
                if hasattr(self, "btn_fs") and self.btn_fs is not None:
                    self.btn_fs.set_label("Fenster" if self.is_fullscreen else "Vollbild")

            self._toggle_fullscreen = _toggle_fullscreen

            def _on_key_pressed(_ctrl: Any, keyval: int, _keycode: int, state: Any) -> bool:
                if keyval == Gdk.KEY_F11:
                    self._toggle_fullscreen()
                    return True
                if state & Gdk.ModifierType.CONTROL_MASK:
                    if keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                        self._step_zoom(1)
                        return True
                    if keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                        self._step_zoom(-1)
                        return True
                    if keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
                        self._apply_ui_scale("auto")
                        return True
                return False

            key_ctrl.connect("key-pressed", _on_key_pressed)
            win.add_controller(key_ctrl)

            # Live-ISO: Deutsches QWERTZ-Tastaturlayout direkt beim Installer-Start aktivieren
            if Path("/run/archiso").exists():
                apply_live_xkb_layout(cfg.keymap)

            root_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)

            # --- Linke Schritt-Seitenleiste (openSUSE/Ubuntu Stil) ---
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sidebar.set_size_request(int(round(285 * self.ui_scale)), -1)
            sidebar.set_margin_top(18)
            sidebar.set_margin_bottom(18)
            sidebar.set_margin_start(14)
            sidebar.set_margin_end(14)
            self.sidebar = sidebar

            animal_file = paths["animals"] / rel["KOSMIO_ASSET"]
            if animal_file.exists():
                mascot = Gtk.Picture.new_for_filename(str(animal_file))
                ms = int(round(72 * self.ui_scale))
                mascot.set_size_request(ms, ms)
                mascot.set_halign(Gtk.Align.CENTER)
                self.mascot_pic = mascot
                sidebar.append(mascot)

            brand_lbl = Gtk.Label(label=f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']}")
            brand_lbl.add_css_class("title-3")
            sidebar.append(brand_lbl)

            code_lbl = Gtk.Label(label=f"Codename „{rel['KOSMIO_CODENAME']}“ ({rel['KOSMIO_CODENAME_DE']})")
            code_lbl.add_css_class("dim-label")
            sidebar.append(code_lbl)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.sidebar_rows: list[Gtk.Label] = []
            for _, title, sub in STEPS:
                lbl = Gtk.Label(label=f"○  {title}\n     {sub}", xalign=0)
                lbl.set_margin_top(4)
                lbl.set_margin_bottom(4)
                sidebar.append(lbl)
                self.sidebar_rows.append(lbl)

            # Flex-Spacer + High-DPI Zoom-Steuerung am unteren Ende der Seitenleiste
            spacer = Gtk.Box()
            spacer.set_vexpand(True)
            sidebar.append(spacer)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            zoom_title = Gtk.Label(label="Anzeige-Zoom (HiDPI)", xalign=0)
            zoom_title.add_css_class("dim-label")
            sidebar.append(zoom_title)

            zoom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            btn_z_out = Gtk.Button(label="A−")
            btn_z_out.add_css_class("kosmio-zoom-btn")
            btn_z_out.set_tooltip_text("Installer kleiner skalieren (Strg + -)")
            btn_z_out.connect("clicked", lambda _: self._step_zoom(-1))

            self.lbl_zoom = Gtk.Label(label="Auto")
            self.lbl_zoom.set_hexpand(True)

            btn_z_in = Gtk.Button(label="A+")
            btn_z_in.add_css_class("kosmio-zoom-btn")
            btn_z_in.set_tooltip_text("Installer größer skalieren (Strg + +)")
            btn_z_in.connect("clicked", lambda _: self._step_zoom(1))

            zoom_box.append(btn_z_out)
            zoom_box.append(self.lbl_zoom)
            zoom_box.append(btn_z_in)
            sidebar.append(zoom_box)

            self.btn_fs = Gtk.Button(label="Fenster (F11)")
            self.btn_fs.add_css_class("kosmio-zoom-btn")
            self.btn_fs.set_tooltip_text("Zwischen Vollbild und Fenster umschalten (F11)")
            self.btn_fs.connect("clicked", lambda _: self._toggle_fullscreen())
            sidebar.append(self.btn_fs)

            # Direkter WLAN-Verbinden-Button im Vollbild-Installer (nmcli)
            self.btn_wifi = Gtk.Button(label="WLAN verbinden")
            self.btn_wifi.add_css_class("kosmio-zoom-btn")
            self.btn_wifi.set_tooltip_text("Direkt aus dem Vollbild-Installer per nmcli mit einem WLAN verbinden")
            self.btn_wifi.connect("clicked", lambda _: self._open_wifi_dialog())
            sidebar.append(self.btn_wifi)
            self.captured_recovery_key: str = ""

            root_box.append(sidebar)
            root_box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

            # --- Rechter Inhaltsbereich + Footer ---
            right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            right_box.set_hexpand(True)

            self.stack = Gtk.Stack()
            self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
            self.stack.set_vexpand(True)

            self._build_pages()

            scroll = Gtk.ScrolledWindow()
            scroll.set_vexpand(True)
            scroll.set_hexpand(True)
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_child(self.stack)
            right_box.append(scroll)
            right_box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            footer.set_margin_top(12)
            footer.set_margin_bottom(12)
            footer.set_margin_start(20)
            footer.set_margin_end(20)

            self.btn_back = Gtk.Button(label="Zurück")
            self.btn_back.connect("clicked", lambda _: self.go_step(self.step_idx - 1))
            self.lbl_counter = Gtk.Label(label="Schritt 1 von 8")
            self.lbl_counter.set_hexpand(True)
            self.btn_next = Gtk.Button(label="Weiter")
            self.btn_next.add_css_class("suggested-action")
            self.btn_next.connect("clicked", self._on_next_clicked)

            footer.append(self.btn_back)
            footer.append(self.lbl_counter)
            footer.append(self.btn_next)
            right_box.append(footer)

            root_box.append(right_box)
            win.set_content(root_box)
            self._apply_ui_scale(self.scale_choice, notify_compositor=False)
            self.go_step(0)
            win.present()
            win.fullscreen()

        def _page_box(self) -> Gtk.Box:
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            b.set_margin_top(20)
            b.set_margin_bottom(20)
            b.set_margin_start(26)
            b.set_margin_end(26)
            return b

        def _build_pages(self) -> None:
            # 0: Willkommen
            p0 = self._page_box()
            p0.append(self._make_banner("welcome-banner.png"))
            t0 = Gtk.Label(label=f"Willkommen bei {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} („{rel['KOSMIO_CODENAME']}“)", xalign=0, wrap=True)
            t0.add_css_class("title-1")
            p0.append(t0)
            p0.append(Gtk.Label(label="Arch Mainline • COSMIC Desktop (Wayland) • Atomares Btrfs A/B-System", xalign=0, wrap=True))

            g0 = Adw.PreferencesGroup(title=pango_esc("Sprache, Tastatur & Region"))
            self.dd_locale = Gtk.DropDown.new_from_strings(["de_DE.UTF-8", "de_AT.UTF-8", "de_CH.UTF-8", "en_US.UTF-8"])
            r_loc = Adw.ActionRow(title=pango_esc("Systemsprache"))
            r_loc.add_suffix(self.dd_locale)
            g0.add(r_loc)

            self.dd_keymap = Gtk.DropDown.new_from_strings(["de-latin1", "de-latin1-nodeadkeys", "us"])
            _keymap_list = ["de-latin1", "de-latin1-nodeadkeys", "us"]
            self.dd_keymap.connect(
                "notify::selected",
                lambda dd, _p: apply_live_xkb_layout(_keymap_list[int(dd.get_selected())]),
            )
            r_km = Adw.ActionRow(
                title=pango_esc("Tastaturlayout"),
                subtitle=pango_esc("Wird sofort im Live-Installer (Umlaute ä/ö/ü) & im Zielsystem aktiviert"),
            )
            r_km.add_suffix(self.dd_keymap)
            g0.add(r_km)

            self.dd_tz = Gtk.DropDown.new_from_strings(["Europe/Berlin", "Europe/Vienna", "Europe/Zurich", "UTC"])
            r_tz = Adw.ActionRow(title=pango_esc("Zeitzone"))
            r_tz.add_suffix(self.dd_tz)
            g0.add(r_tz)

            self.dd_scale = Gtk.DropDown.new_from_strings(SCALE_LABELS)

            def _on_scale_selected(dd: Any, _pspec: Any) -> None:
                if self._syncing_scale_ui:
                    return
                idx = int(dd.get_selected())
                if 0 <= idx < len(SCALE_OPTIONS):
                    self._apply_ui_scale(SCALE_OPTIONS[idx], notify_compositor=True)

            self.dd_scale.connect("notify::selected", _on_scale_selected)
            r_scale = Adw.ActionRow(
                title=pango_esc("Anzeige-Skalierung (High DPI)"),
                subtitle=pango_esc(f"Erkannter Bildschirm: {self.mon_w}×{self.mon_h} (Scale {self.mon_scale}×) — wird auch ins installierte System übernommen"),
            )
            r_scale.add_suffix(self.dd_scale)
            g0.add(r_scale)
            p0.append(g0)

            # Live-Hardware-Ampel direkt auf Schritt 1 vor der Installation
            g_hw = Adw.PreferencesGroup(
                title=pango_esc("Live-Hardware-Ampel (Vorab-Prüfung dieser Maschine)"),
                description=pango_esc("Grün = sofort bereit • Gelb = optional / Fallback • Rot = Aufmerksamkeit erforderlich"),
            )
            hw_rows: list[dict[str, str]] = []
            try:
                prof_bin = shutil.which("kosmio-profiles") or "/usr/local/bin/kosmio-profiles"
                if Path(prof_bin).exists():
                    r_hw = subprocess.run([prof_bin, "hw-check", "--json"], capture_output=True, text=True, check=False, timeout=5)
                    if r_hw.returncode == 0:
                        hw_rows = json.loads(r_hw.stdout).get("checks", [])
            except Exception:
                hw_rows = []
            if not hw_rows:
                hw_rows = [
                    {"label": "Grafik & Wayland DRM", "status": "green", "detail": gpu_info},
                    {"label": "WLAN & Netzwerk", "status": "green", "detail": wifi_info},
                ]
            dot_map = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
            for hc in hw_rows:
                badge = dot_map.get(hc.get("status", "yellow"), "🟡")
                g_hw.add(Adw.ActionRow(title=pango_esc(f"{badge}  {hc.get('label', '')}"), subtitle=pango_esc(hc.get("detail", ""))))
            p0.append(g_hw)
            self.stack.add_named(p0, "welcome")

            # 1: Treiber & Build-Time-Paket-Snapshot
            p1 = self._page_box()
            p1.append(self._make_banner("drivers-gaming.png"))
            t1 = Gtk.Label(label="Hardware, Treiber & Build-Time-Paket-Snapshot", xalign=0, wrap=True)
            t1.add_css_class("title-2")
            p1.append(t1)

            g1 = Adw.PreferencesGroup(title=pango_esc("Erkannte Hardware & Software-Stack"))
            g1.add(Adw.ActionRow(title=pango_esc("Grafik-Stack"), subtitle=pango_esc(gpu_info)))
            g1.add(Adw.ActionRow(title=pango_esc("WLAN-Stack (802.11n–be)"), subtitle=pango_esc(wifi_info)))

            self.sw_offline = Adw.SwitchRow(
                title=pango_esc(f"Aktuelle Build-Time-Pakete mit ausliefern ({snapshot.get('package_count', 0)} Pakete • {snapshot.get('total_size_mb', 0)} MiB)"),
                subtitle=pango_esc(f"Offline-Repository /opt/kosmio-offline-repo (Stand: {snapshot.get('built_at', 'Build')})"),
            )
            self.sw_offline.set_active(True)
            g1.add(self.sw_offline)

            self.sw_gaming = Adw.SwitchRow(
                title=pango_esc("Vivaldi, MailCraft, LibreOffice, Steam/Proton & Lutris/DOSBox"),
                subtitle=pango_esc("Inklusive Gamescope, GameMode, MangoHud & LucasArts-Skripten"),
            )
            self.sw_gaming.set_active(True)
            g1.add(self.sw_gaming)

            self.sw_dev = Adw.SwitchRow(
                title=pango_esc("Developer-Workstation-Profil"),
                subtitle=pango_esc("Zed, Code - OSS, Neovim, Rust, Python/uv, Node.js/pnpm, Go, GitHub CLI & Lazygit"),
            )
            self.sw_dev.set_active(True)
            g1.add(self.sw_dev)

            self.sw_creative = Adw.SwitchRow(
                title=pango_esc("Kreativ- & Medien-Studio"),
                subtitle=pango_esc("OBS Studio (Hardware-AV1/New NVENC & Capture), Virtual Audio Cable, Darktable, GIMP, Kdenlive, Blender & Krita"),
            )
            self.sw_creative.set_active(True)
            g1.add(self.sw_creative)

            self.sw_proaudio = Adw.SwitchRow(
                title=pango_esc("Pro-Audio / DAW Low-Latency Studio (Ardour, Carla, Yabridge & Realtime)"),
                subtitle=pango_esc("PipeWire/JACK Realtime-Tuning (rtprio 98), KI-Mikrofon (RNNoise), MIDI, Calf/LSP-Plugins & Windows VST-Support"),
            )
            self.sw_proaudio.set_active(True)
            g1.add(self.sw_proaudio)

            self.sw_fido2 = Adw.SwitchRow(
                title=pango_esc("Hardware-Sicherheit (YubiKey/FIDO2) & Verschlüsseltes Backup-Center"),
                subtitle=pango_esc("pam-u2f, libfido2, ykman, pcscd Smartcard, mat2/ExifTool Privacy + Restic, BorgBackup & Rclone"),
            )
            self.sw_fido2.set_active(True)
            g1.add(self.sw_fido2)

            self.sw_local_ai = Adw.SwitchRow(
                title=pango_esc("Lokale KI-Suite (Ollama + Open WebUI) & Hardware-/Mesh-VPN-Tools"),
                subtitle=pango_esc("100% offline LLMs (CUDA/ROCm/Vulkan), AirPrint/AirScan, 80%-Akku, HDR, Tailscale/ZeroTier & USBGuard/ClamAV"),
            )
            self.sw_local_ai.set_active(True)
            g1.add(self.sw_local_ai)

            g_ondemand = Adw.PreferencesGroup(
                title=pango_esc("Nach Installation automatisch nachladen & konfigurieren (Slim-ISO)"),
                description=pango_esc("Nicht mitverteilte proprietäre EULA-Apps & Office-Suite werden beim ersten Login automatisch geladen & eingerichtet"),
            )
            self.sw_bundle_vivaldi = Adw.SwitchRow(
                title=pango_esc("Vivaldi Browser & FFmpeg-Codecs (EULA)"),
                subtitle=pango_esc("Lädt Vivaldi mit Wayland/VA-API-Flags nach und setzt ihn als Standardbrowser (sonst bleibt Firefox aktiv)"),
            )
            self.sw_bundle_vivaldi.set_active(False)
            g_ondemand.add(self.sw_bundle_vivaldi)

            self.sw_bundle_discord = Adw.SwitchRow(
                title=pango_esc("Discord Desktop Client (EULA)"),
                subtitle=pango_esc("Lädt Discord inkl. SKIP_HOST_UPDATE & PipeWire-ScreenShare-Flags beim ersten Login nach"),
            )
            self.sw_bundle_discord.set_active(False)
            g_ondemand.add(self.sw_bundle_discord)

            self.sw_bundle_docker_desktop = Adw.SwitchRow(
                title=pango_esc("Docker Desktop GUI (Docker EULA)"),
                subtitle=pango_esc("Lädt Docker Desktop + GPG/pass-Tresor nach (Open-Source Docker Engine & Compose sind bereits vorinstalliert)"),
            )
            self.sw_bundle_docker_desktop.set_active(False)
            g_ondemand.add(self.sw_bundle_docker_desktop)

            self.sw_bundle_office = Adw.SwitchRow(
                title=pango_esc("LibreOffice Fresh (Deutsch), Calibre & Xournal++"),
                subtitle=pango_esc("Vollständige Office-, E-Book- & Handschrift-Suite inkl. deutscher Büro-Voreinstellungen"),
            )
            self.sw_bundle_office.set_active(True)
            g_ondemand.add(self.sw_bundle_office)
            p1.append(g_ondemand)

            self.sw_nvidia_kms = Adw.SwitchRow(
                title=pango_esc("Multi-GPU & NVIDIA Wayland KMS (nvidia_drm.modeset=1)"),
                subtitle=pango_esc("Aktiviert DRM-KMS & Framebuffer-Device für NVIDIA/Intel/AMD unter COSMIC Wayland & Plymouth"),
            )
            self.sw_nvidia_kms.set_active(True)
            g1.add(self.sw_nvidia_kms)
            p1.append(g1)
            self.stack.add_named(p1, "drivers")

            # 2: Subsysteme
            p2 = self._page_box()
            p2.append(self._make_banner("subsystems-worlds.png"))
            t2 = Gtk.Label(label="Multi-OS Subsysteme", xalign=0, wrap=True)
            t2.add_css_class("title-2")
            p2.append(t2)

            g2 = Adw.PreferencesGroup(title=pango_esc("Zusätzliche OS-Welten explizit auswählen (6 Subsysteme)"))
            self.sw_android = Adw.SwitchRow(
                title=pango_esc("Android-Subsystem (Waydroid + LineageOS GAPPS + BinderFS)"),
                subtitle=pango_esc("Android-Apps direkt als Wayland-Fenster in COSMIC"),
            )
            self.sw_android.set_active(True)
            g2.add(self.sw_android)

            self.sw_macos = Adw.SwitchRow(
                title=pango_esc("macOS / OS X Subsystem (Darling + KVM/QEMU Q35/OVMF)"),
                subtitle=pango_esc("Darling für Mach-O/CLI plus Q35/OVMF-Assistent für eigenes macOS-Image"),
            )
            self.sw_macos.set_active(True)
            g2.add(self.sw_macos)

            self.sw_classic_macos = Adw.SwitchRow(
                title=pango_esc("Classic Mac OS Subsystem (System 7.1–Mac OS 9.2.2)"),
                subtitle=pango_esc("PowerPC Mac99 + OpenBIOS (qemu-system-ppc) & 68k Quadra 800 (qemu-system-m68k)"),
            )
            self.sw_classic_macos.set_active(True)
            g2.add(self.sw_classic_macos)

            self.sw_windows = Adw.SwitchRow(
                title=pango_esc("Windows-Subsystem (Wine-Staging + DXVK + VKD3D + Proton)"),
                subtitle=pango_esc("Direkter Start von .exe/.msi-Anwendungen und Bottles"),
            )
            self.sw_windows.set_active(True)
            g2.add(self.sw_windows)

            self.sw_dosbox = Adw.SwitchRow(
                title=pango_esc("DOSBox / Retro-DOS & LucasArts Subsystem"),
                subtitle=pango_esc("DOSBox, ScummVM, FluidSynth & 8 kuratierte LucasArts-Lutris-Skripte"),
            )
            self.sw_dosbox.set_active(True)
            g2.add(self.sw_dosbox)

            self.sw_ios = Adw.SwitchRow(
                title=pango_esc("iOS / iDroid Subsystem (Experimentell via ARM64-QEMU)"),
                subtitle=pango_esc("qemu-system-aarch64 + EDK2 AArch64 + VirGL 3D (eigenes iOS-IPSW nötig)"),
            )
            self.sw_ios.set_active(False)
            g2.add(self.sw_ios)
            p2.append(g2)
            self.stack.add_named(p2, "subsystems")

            # 3: Laufwerk, Koexistenz (Dual-Boot) & Btrfs A/B
            p3 = self._page_box()
            p3.append(self._make_banner("btrfs-atomic.png"))
            t3 = Gtk.Label(label="Laufwerk (Komplette SSD) & Atomares Btrfs A/B-Layout", xalign=0, wrap=True)
            t3.add_css_class("title-2")
            p3.append(t3)

            oses = detect_existing_oses()
            g3 = Adw.PreferencesGroup(
                title=pango_esc("Installationsart & Ziellaufwerk"),
                description=pango_esc(f"Vorschlag: Komplette SSD nutzen • Erkannte Systeme: {', '.join(oses)}"),
            )
            self.dd_install_mode = Gtk.DropDown.new_from_strings([
                "Komplette SSD / Gesamtes Laufwerk für Kosmio OS nutzen (Empfohlen)",
                "Koexistenz (Dual-Boot): Neben bestehendem OS installieren",
            ])
            r_mode = Adw.ActionRow(
                title=pango_esc("Installationsmodus"),
                subtitle=pango_esc("Standardmäßig wird automatisch die komplette SSD für GPT + EFI + Btrfs A/B vorgeschlagen"),
            )
            r_mode.add_suffix(self.dd_install_mode)
            g3.add(r_mode)

            disk_labels = [f"{d['path']} — {d['size']} ({d['model']})" for d in disks]
            self.dd_disk = Gtk.DropDown.new_from_strings(disk_labels)
            r_disk = Adw.ActionRow(title=pango_esc("Ziellaufwerk"))
            r_disk.add_suffix(self.dd_disk)
            g3.add(r_disk)

            init_gb = int(disks[0].get("size_gb", 250)) if disks else 250
            self.spin_coexist_gb = Gtk.SpinButton.new_with_range(40, max(2000, init_gb), 10)
            self.spin_coexist_gb.set_value(init_gb)
            self.r_gb = Adw.ActionRow(
                title=pango_esc("Kosmio-Speicherplatz bei Koexistenz (GB)"),
                subtitle=pango_esc("Nur im Dual-Boot-Modus: Größe der neuen Kosmio-Partition neben dem bestehenden OS"),
            )
            self.r_gb.add_suffix(self.spin_coexist_gb)
            g3.add(self.r_gb)

            self.r_ssd_info = Adw.ActionRow(
                title=pango_esc("Speicherbelegung"),
                subtitle=pango_esc(f"Komplette SSD ({disks[0]['path']} — {disks[0]['size']}) wird automatisch zu 100 % für Kosmio OS genutzt."),
            )
            g3.add(self.r_ssd_info)

            def _sync_storage_mode(*_args: Any) -> None:
                d_idx = min(int(self.dd_disk.get_selected()), len(disks) - 1) if disks else 0
                sel_disk = disks[d_idx] if disks else {"path": "/dev/nvme0n1", "size": "250 GB", "size_gb": 250}
                full_gb = max(40, int(sel_disk.get("size_gb", 250)))
                is_coexist = int(self.dd_install_mode.get_selected()) == 1
                self.r_gb.set_visible(is_coexist)
                self.r_ssd_info.set_visible(not is_coexist)
                self.spin_coexist_gb.set_range(40, max(full_gb, 40))
                if not is_coexist:
                    self.spin_coexist_gb.set_value(full_gb)
                    self.r_ssd_info.set_subtitle(
                        pango_esc(f"Komplette SSD ({sel_disk['path']} — {sel_disk['size']}) wird automatisch zu 100 % für GPT + EFI + Btrfs A/B genutzt.")
                    )
                else:
                    self.spin_coexist_gb.set_value(min(max(60, full_gb // 2), full_gb))

            self.dd_install_mode.connect("notify::selected", _sync_storage_mode)
            self.dd_disk.connect("notify::selected", _sync_storage_mode)
            _sync_storage_mode()

            self.sw_secureboot = Adw.SwitchRow(
                title=pango_esc("UEFI Secure Boot aktivieren (sbctl + MOK + Microsoft-OEM-Keys)"),
                subtitle=pango_esc("Signiert Kernel & systemd-boot bei Installation, Updates und A/B-Upgrades automatisch"),
            )
            self.sw_secureboot.set_active(True)
            g3.add(self.sw_secureboot)

            self.sw_luks = Adw.SwitchRow(
                title=pango_esc("LUKS2-Vollverschlüsselung (Argon2id + Recovery-Key)"),
                subtitle=pango_esc("Verschlüsselt Btrfs A/B, /home & Subsysteme; 32-Zeichen Recovery-Key wird erzeugt"),
            )
            self.sw_luks.set_active(True)
            g3.add(self.sw_luks)

            self.sw_tpm2 = Adw.SwitchRow(
                title=pango_esc("TPM2 Auto-Unlock (systemd-cryptenroll PCR 7)"),
                subtitle=pango_esc("Entsperrt LUKS2 automatisch auf dieser Hardware, Passphrase & Recovery-Key bleiben als Fallback"),
            )
            self.sw_tpm2.set_active(True)
            g3.add(self.sw_tpm2)

            self.sw_luks_recovery = Adw.SwitchRow(
                title=pango_esc("Optional: LUKS2-Notfall-Wiederherstellungsschlüssel (32 Zeichen)"),
                subtitle=pango_esc("BitLocker-artiger Notfallschlüssel in LUKS-Slot 1 — schützt vor Datenverlust nach BIOS-/UEFI-Updates"),
            )
            self.sw_luks_recovery.set_active(True)
            g3.add(self.sw_luks_recovery)

            self.sw_dualboot_rtc = Adw.SwitchRow(
                title=pango_esc("Dual-Boot Windows-Uhrzeit synchronisieren (Lokalzeit / RTC)"),
                subtitle=pango_esc("Verhindert 1–2 Stunden Zeitsprung zwischen Windows & Kosmio OS bei Dual-Boot"),
            )
            self.sw_dualboot_rtc.set_active(True)
            g3.add(self.sw_dualboot_rtc)

            self.en_luks_pass = Adw.PasswordEntryRow(title=pango_esc("LUKS2-Passphrase (leer = Benutzerpasswort)"))
            g3.add(self.en_luks_pass)
            p3.append(g3)
            self.stack.add_named(p3, "storage")

            # 4: Benutzerkonto
            p4 = self._page_box()
            t4 = Gtk.Label(label="Benutzerkonto & Systemname", xalign=0, wrap=True)
            t4.add_css_class("title-2")
            p4.append(t4)

            g4 = Adw.PreferencesGroup(title=pango_esc("Administrator-Konto"))
            self.en_fullname = Adw.EntryRow(title=pango_esc("Vollständiger Name"))
            self.en_fullname.set_text("Kosmio Benutzer")
            self.en_username = Adw.EntryRow(title=pango_esc("Benutzername"))
            self.en_username.set_text("kosmio")
            self.en_hostname = Adw.EntryRow(title=pango_esc("Computername (Hostname)"))
            self.en_hostname.set_text("kosmio")
            self.en_password = Adw.PasswordEntryRow(title=pango_esc("Passwort"))
            self.en_password.set_text("kosmio")
            self.en_password_confirm = Adw.PasswordEntryRow(title=pango_esc("Passwort bestätigen"))
            self.en_password_confirm.set_text("kosmio")
            self.lbl_pw_strength = Gtk.Label(xalign=0, wrap=True)
            self.lbl_pw_strength.add_css_class("dim-label")

            def _refresh_pw_ui(*_a: Any) -> None:
                pw1 = self.en_password.get_text()
                pw2 = self.en_password_confirm.get_text()
                st = evaluate_password_strength(pw1)
                match_txt = " • ✓ Passwörter stimmen überein" if pw1 == pw2 else " • ✗ Passwörter stimmen NICHT überein!"
                self.lbl_pw_strength.set_label(f"Passwortstärke: {st['label']}{match_txt}")

            self.en_password.connect("changed", _refresh_pw_ui)
            self.en_password_confirm.connect("changed", _refresh_pw_ui)
            _refresh_pw_ui()
            for w in (self.en_fullname, self.en_username, self.en_hostname, self.en_password, self.en_password_confirm):
                g4.add(w)
            p4.append(g4)
            p4.append(self.lbl_pw_strength)
            self.stack.add_named(p4, "account")

            # 5: Übersicht
            p5 = self._page_box()
            t5 = Gtk.Label(label="Installations-Übersicht", xalign=0, wrap=True)
            t5.add_css_class("title-2")
            p5.append(t5)
            self.lbl_summary = Gtk.Label(xalign=0, wrap=True)
            p5.append(self.lbl_summary)
            self.chk_confirm = Gtk.CheckButton(label="Ich bestätige, dass alle Daten auf dem gewählten Ziellaufwerk gelöscht werden.")
            p5.append(self.chk_confirm)
            self.stack.add_named(p5, "summary")

            # 6: Installation & Slideshow + Live ETA & Paket-/MB-Zähler
            p6 = self._page_box()
            self.slide_pic = Gtk.Picture.new_for_filename(str(paths["assets"] / "welcome-banner.png")) if (paths["assets"] / "welcome-banner.png").exists() else Gtk.Picture()
            self.slide_pic.set_size_request(-1, 230)
            self.slide_pic.set_content_fit(Gtk.ContentFit.COVER)
            p6.append(self.slide_pic)

            self.lbl_slide_title = Gtk.Label(label="Kosmio OS wird installiert...", xalign=0, wrap=True)
            self.lbl_slide_title.add_css_class("title-2")
            p6.append(self.lbl_slide_title)

            self.prog_bar = Gtk.ProgressBar()
            self.prog_bar.set_show_text(True)
            p6.append(self.prog_bar)

            telemetry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            self.lbl_prog_status = Gtk.Label(label="Starte Installation...", xalign=0, wrap=True)
            self.lbl_prog_status.set_hexpand(True)
            self.lbl_eta = Gtk.Label(label="Voraussichtlich: wird berechnet…", xalign=1)
            self.lbl_eta.add_css_class("heading")
            telemetry_row.append(self.lbl_prog_status)
            telemetry_row.append(self.lbl_eta)
            p6.append(telemetry_row)

            self.lbl_pkg_stats = Gtk.Label(
                label=f"Pakete: 0 von {int(snapshot.get('package_count', 0) or 0)}  •  0,0 von {float(snapshot.get('total_size_mb', 0.0) or 0.0):.1f} MB",
                xalign=0,
                wrap=True,
            )
            self.lbl_pkg_stats.add_css_class("dim-label")
            p6.append(self.lbl_pkg_stats)

            self.log_view = Gtk.TextView(editable=False, monospace=True)
            log_scroll = Gtk.ScrolledWindow()
            log_scroll.set_min_content_height(int(round(150 * self.ui_scale)))
            log_scroll.set_vexpand(True)
            log_scroll.set_child(self.log_view)
            self.log_scroll = log_scroll
            p6.append(log_scroll)
            self.stack.add_named(p6, "install")

            # 7: Fertig
            p7 = self._page_box()
            if (paths["animals"] / rel["KOSMIO_ASSET"]).exists():
                done_pic = Gtk.Picture.new_for_filename(str(paths["animals"] / rel["KOSMIO_ASSET"]))
                ds = int(round(160 * self.ui_scale))
                done_pic.set_size_request(ds, ds)
                done_pic.set_halign(Gtk.Align.CENTER)
                self.done_pic = done_pic
                p7.append(done_pic)
            t7 = Gtk.Label(label=f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} („{rel['KOSMIO_CODENAME']}“) ist installiert!", wrap=True)
            t7.add_css_class("title-1")
            p7.append(t7)
            p7.append(Gtk.Label(label="Aktiver Slot: Btrfs @root-a • Auto-Rollback (+3) & Offline-Paket-Snapshot eingerichtet.", wrap=True))
            self.grp_recovery_done = Adw.PreferencesGroup(
                title=pango_esc("LUKS2-Notfall-Wiederherstellungsschlüssel (sicher aufbewahren!)"),
                description=pango_esc("Falls ein BIOS-/UEFI-Update TPM2 zurücksetzt, entsperrt dieser 32-Zeichen-Schlüssel deine SSD."),
            )
            self.row_recovery_key = Adw.ActionRow(title=pango_esc("Wiederherstellungsschlüssel"), subtitle=pango_esc("—"))
            btn_save_rk = Gtk.Button(label="Als Datei / auf USB speichern")
            btn_save_rk.set_valign(Gtk.Align.CENTER)
            btn_save_rk.connect("clicked", lambda _: self._export_recovery_key())
            self.row_recovery_key.add_suffix(btn_save_rk)
            self.grp_recovery_done.add(self.row_recovery_key)
            self.grp_recovery_done.set_visible(False)
            p7.append(self.grp_recovery_done)
            self.stack.add_named(p7, "done")

        def _export_recovery_key(self) -> None:
            if not self.captured_recovery_key:
                return
            usb_mounts = [p for p in Path("/run/media").glob("*/*") if p.is_dir()] if Path("/run/media").exists() else []
            out_dir = usb_mounts[0] if usb_mounts else Path.home()
            out_file = out_dir / f"kosmio-luks-recovery-{self.en_hostname.get_text().strip() or 'kosmio'}.txt"
            try:
                out_file.write_text(
                    f"Kosmio OS LUKS2 Notfall-Wiederherstellungsschlüssel\n"
                    f"Hostname: {self.en_hostname.get_text().strip() or 'kosmio'}\n"
                    f"Key:      {self.captured_recovery_key}\n",
                    encoding="utf-8",
                    newline="\n",
                )
                os.chmod(out_file, 0o600)
                self.row_recovery_key.set_subtitle(pango_esc(f"{self.captured_recovery_key}  •  Gespeichert: {out_file}"))
            except OSError as exc:
                self.row_recovery_key.set_subtitle(pango_esc(f"Speichern fehlgeschlagen ({exc})"))

        def _open_wifi_dialog(self) -> None:
            dlg = Adw.Window(transient_for=self.win, modal=True, title="WLAN verbinden (NetworkManager)")
            dlg.set_default_size(520, 420)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=16, margin_bottom=16, margin_start=18, margin_end=18)
            hdr = Gtk.Label(label="Verfügbare WLAN-Netzwerke (nmcli)", xalign=0)
            hdr.add_css_class("title-3")
            box.append(hdr)
            ssids: list[str] = []
            if shutil.which("nmcli"):
                r = subprocess.run(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list"], capture_output=True, text=True, check=False)
                for ln in r.stdout.splitlines():
                    parts = ln.split(":")
                    if parts and parts[0].strip() and parts[0].strip() not in ssids:
                        ssids.append(parts[0].strip())
            dd_ssid = Gtk.DropDown.new_from_strings(ssids or ["(Kein WLAN gefunden)"])
            en_wpass = Adw.PasswordEntryRow(title=pango_esc("WLAN-Passwort"))
            lbl_wst = Gtk.Label(label="Wähle dein WLAN und gib das Passwort ein.", xalign=0, wrap=True)
            btn_conn = Gtk.Button(label="Verbinden")
            btn_conn.add_css_class("suggested-action")

            def _do_connect(_b: Any) -> None:
                if not ssids:
                    lbl_wst.set_label("Kein WLAN-Netzwerk zum Verbinden erkannt.")
                    return
                ssid = ssids[int(dd_ssid.get_selected())]
                wpass = en_wpass.get_text()
                lbl_wst.set_label(f"Verbinde mit '{ssid}' …")
                btn_conn.set_sensitive(False)

                def _w() -> None:
                    cmd = ["nmcli", "device", "wifi", "connect", ssid]
                    if wpass:
                        cmd.extend(["password", wpass])
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
                    msg = f"Verbunden mit '{ssid}'!" if res.returncode == 0 else f"Fehlgeschlagen: {(res.stderr or res.stdout).strip()[:120]}"
                    GLib.idle_add(lambda: (lbl_wst.set_label(msg), btn_conn.set_sensitive(True), False)[2])

                threading.Thread(target=_w, daemon=True).start()

            btn_conn.connect("clicked", _do_connect)
            box.append(dd_ssid)
            box.append(en_wpass)
            box.append(lbl_wst)
            box.append(btn_conn)
            dlg.set_content(box)
            dlg.present()

        def _collect_config(self) -> InstallConfig:
            locales = ["de_DE.UTF-8", "de_AT.UTF-8", "de_CH.UTF-8", "en_US.UTF-8"]
            keymaps = ["de-latin1", "de-latin1-nodeadkeys", "us"]
            tzs = ["Europe/Berlin", "Europe/Vienna", "Europe/Zurich", "UTC"]
            cfg.locale = locales[self.dd_locale.get_selected()]
            cfg.keymap = keymaps[self.dd_keymap.get_selected()]
            cfg.timezone = tzs[self.dd_tz.get_selected()]
            cfg.display_scale = SCALE_OPTIONS[self.dd_scale.get_selected()]
            cfg.bundle_offline_repo = self.sw_offline.get_active()
            cfg.enable_secure_boot = self.sw_secureboot.get_active()
            cfg.enable_luks = self.sw_luks.get_active()
            cfg.enable_tpm2 = self.sw_tpm2.get_active()
            cfg.enable_luks_recovery_key = self.sw_luks_recovery.get_active()
            cfg.dualboot_local_rtc = self.sw_dualboot_rtc.get_active()
            cfg.luks_passphrase = self.en_luks_pass.get_text()
            cfg.enable_gaming_stack = self.sw_gaming.get_active()
            cfg.profile_developer = self.sw_dev.get_active()
            cfg.profile_creative_studio = self.sw_creative.get_active()
            cfg.enable_proaudio = self.sw_proaudio.get_active()
            cfg.enable_fido2 = self.sw_fido2.get_active()
            cfg.enable_local_ai = self.sw_local_ai.get_active()
            cfg.enable_nvidia_kms = self.sw_nvidia_kms.get_active()
            cfg.subsystem_android = self.sw_android.get_active()
            cfg.subsystem_macos = self.sw_macos.get_active()
            cfg.subsystem_classic_macos = self.sw_classic_macos.get_active()
            cfg.subsystem_windows = self.sw_windows.get_active()
            cfg.subsystem_dosbox = self.sw_dosbox.get_active()
            cfg.subsystem_ios = self.sw_ios.get_active()
            cfg.bundle_vivaldi = self.sw_bundle_vivaldi.get_active()
            cfg.bundle_discord = self.sw_bundle_discord.get_active()
            cfg.bundle_docker_desktop = self.sw_bundle_docker_desktop.get_active()
            cfg.bundle_office_reading = self.sw_bundle_office.get_active()
            cfg.install_mode = "erase" if self.dd_install_mode.get_selected() == 0 else "coexist"
            cfg.coexist_kosmio_gb = int(self.spin_coexist_gb.get_value())
            cfg.disk = disks[self.dd_disk.get_selected()]["path"]
            cfg.fullname = self.en_fullname.get_text().strip() or "Kosmio Benutzer"
            cfg.username = self.en_username.get_text().strip() or "kosmio"
            cfg.hostname = self.en_hostname.get_text().strip() or "kosmio"
            cfg.password = self.en_password.get_text() or "kosmio"
            return cfg

        def go_step(self, idx: int) -> None:
            self.step_idx = max(0, min(len(STEPS) - 1, idx))
            key, _, _ = STEPS[self.step_idx]
            self.stack.set_visible_child_name(key)
            self.lbl_counter.set_label(f"Schritt {self.step_idx + 1} von {len(STEPS)}")

            for i, lbl in enumerate(self.sidebar_rows):
                _, title, sub = STEPS[i]
                marker = "✓" if i < self.step_idx else ("●" if i == self.step_idx else "○")
                lbl.set_label(f"{marker}  {title}\n     {sub}")

            self.btn_back.set_visible(self.step_idx not in (0, 6, 7))
            if self.step_idx == 5:
                c = self._collect_config()
                sel_d = disks[self.dd_disk.get_selected()] if disks else {"path": c.disk, "size": "?"}
                if c.install_mode == "erase":
                    self.chk_confirm.set_label(
                        f"Ich bestätige, dass die komplette SSD {sel_d['path']} ({sel_d['size']}) für Kosmio OS formatiert und vollständig genutzt wird."
                    )
                else:
                    self.chk_confirm.set_label(
                        f"Ich bestätige, dass auf {sel_d['path']} eine Kosmio-Partition ({c.coexist_kosmio_gb} GB) neben dem bestehenden OS angelegt wird."
                    )
                self.lbl_summary.set_label(
                    f"Release:                {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} ({rel['KOSMIO_CODENAME']})\n"
                    f"Sprache / Tastatur:     {c.locale} / {c.keymap} ({c.timezone})\n"
                    f"High-DPI Skalierung:    {c.display_scale} (aktiv im Installer: {int(round(self.ui_scale * 100))}%)\n"
                    f"Installationsart:       {'Dual-Boot / Koexistenz (' + str(c.coexist_kosmio_gb) + ' GB neben bestehendem OS)' if c.install_mode == 'coexist' else 'Komplette SSD nutzen (' + sel_d['size'] + ' — GPT + EFI + Btrfs A/B)'}\n"
                    f"Ziellaufwerk:           {c.disk}\n"
                    f"Offline-Paket-Snapshot: {'Ja (mit ausliefern)' if c.bundle_offline_repo else 'Nein'}\n"
                    f"UEFI Secure Boot:       {'Aktiv (sbctl + MOK)' if c.enable_secure_boot else 'Deaktiviert'}\n"
                    f"Verschlüsselung:        {('LUKS2 + Recovery-Key' + (' + TPM2 Auto-Unlock' if c.enable_tpm2 else '')) if c.enable_luks else 'Unverschlüsselt'}\n"
                    f"Subsysteme:             Android={c.subsystem_android}, macOS={c.subsystem_macos}, ClassicMac={c.subsystem_classic_macos}, Win={c.subsystem_windows}, DOSBox={c.subsystem_dosbox}, iOS={c.subsystem_ios}\n"
                    f"Benutzer:               {c.fullname} ({c.username}@{c.hostname})"
                )
                self.btn_next.set_label("Jetzt installieren")
                self.btn_next.set_sensitive(True)
            elif self.step_idx == 6:
                self.btn_next.set_label("Installation läuft…")
                self.btn_next.set_sensitive(False)
                self._start_installation()
            elif self.step_idx == 7:
                self.btn_next.set_label("Jetzt neu starten")
                self.btn_next.set_sensitive(True)
            else:
                self.btn_next.set_label("Weiter")
                self.btn_next.set_sensitive(True)

        def _on_next_clicked(self, _btn: Any) -> None:
            if self.step_idx == 4 and self.en_password.get_text() != self.en_password_confirm.get_text():
                self.lbl_pw_strength.set_label("✗ Bitte beide Passwortfelder identisch ausfüllen!")
                return
            if self.step_idx == 5 and not self.chk_confirm.get_active():
                self.lbl_summary.set_label(self.lbl_summary.get_label() + "\n\n[!] Bitte zuerst die Formatierung unten bestätigen.")
                return
            if self.step_idx == 7:
                subprocess.run(["systemctl", "reboot"], check=False)
                self.win.close()
                return
            self.go_step(self.step_idx + 1)

        def _rotate_slide(self) -> bool:
            if self.step_idx != 6:
                return False
            slides = [
                ("welcome-banner.png", "COSMIC Desktop (Wayland) auf Arch Mainline"),
                ("drivers-gaming.png", "Vivaldi, Steam, Proton & Multi-GPU/WLAN-Treiber"),
                ("subsystems-worlds.png", "Android, macOS & Windows Subsysteme integriert"),
                ("btrfs-atomic.png", "Atomare Btrfs A/B-Upgrades mit automatischem Rollback"),
            ]
            fname, title = slides[self.slide_idx % len(slides)]
            self.slide_idx += 1
            f = paths["assets"] / fname
            if f.exists():
                self.slide_pic.set_filename(str(f))
            self.lbl_slide_title.set_label(title)
            return True

        def _append_log(self, text: str) -> None:
            buf = self.log_view.get_buffer()
            buf.insert(buf.get_end_iter(), text + "\n")
            mark = buf.get_insert()
            self.log_view.scroll_to_mark(mark, 0.0, False, 0.0, 1.0)

        def _update_eta_ui(self) -> bool:
            if self.step_idx != 6:
                return False
            if self.install_started_at is None:
                return True
            elapsed = max(0.0, time.monotonic() - self.install_started_at)
            pct = max(0.0, min(1.0, self.install_pct))
            eta_sec: float | None = None
            if pct >= 0.05 and elapsed >= 2.0:
                eta_sec = elapsed * (1.0 - pct) / pct
            self.lbl_eta.set_label(f"{format_eta_german(eta_sec)}  •  Laufzeit {format_elapsed(elapsed)}")
            return True

        def _apply_stats_update(self, stats: dict[str, Any]) -> None:
            self.last_stats.update(stats)
            if "pct" in stats:
                self.install_pct = max(self.install_pct, min(1.0, float(stats["pct"]) / 100.0))
                self.prog_bar.set_fraction(self.install_pct)
            done_p = int(self.last_stats.get("done_pkgs", 0))
            tot_p = int(self.last_stats.get("total_pkgs", 0))
            done_mb = float(self.last_stats.get("done_mb", 0.0))
            tot_mb = float(self.last_stats.get("total_mb", 0.0))
            spd = float(self.last_stats.get("speed_mbs", 0.0))
            phase = str(self.last_stats.get("phase", "")).strip()
            parts: list[str] = []
            if tot_p > 0:
                parts.append(f"Pakete: {done_p} von {tot_p}")
            if tot_mb > 0:
                parts.append(f"{done_mb:,.1f} von {tot_mb:,.1f} MB".replace(",", "."))
            if spd > 0.1:
                parts.append(f"{spd:.1f} MB/s")
            if phase:
                parts.append(phase)
            if parts:
                self.lbl_pkg_stats.set_label("  •  ".join(parts))

        def _start_installation(self) -> None:
            c = self._collect_config()
            self.install_started_at = time.monotonic()
            self.install_pct = 0.02
            self.slide_source_id = GLib.timeout_add_seconds(5, self._rotate_slide)
            self.eta_source_id = GLib.timeout_add_seconds(1, self._update_eta_ui)
            cfg_file = Path(tempfile.gettempdir()) / "kosmio-install-config.json"
            cfg_file.write_text(json.dumps(asdict(c), indent=2), encoding="utf-8")

            def worker() -> None:
                if getattr(os, "geteuid", lambda: -1)() == 0:
                    cmd = [str(paths["backend"]), "--config", str(cfg_file)]
                elif Path("/run/archiso").exists() and shutil.which("sudo"):
                    # Live-ISO: automatische Root-/sudo-i-Autorisierung ohne Passwortabfrage
                    cmd = ["sudo", "-n", "-i", str(paths["backend"]), "--config", str(cfg_file)]
                else:
                    cmd = ["pkexec", str(paths["backend"]), "--config", str(cfg_file)]
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.rstrip()
                    if line.startswith("PROGRESS:"):
                        parts = line.split(":", 2)
                        pct = int(parts[1]) / 100.0
                        msg = parts[2] if len(parts) > 2 else ""
                        self.install_pct = max(self.install_pct, pct)
                        GLib.idle_add(self.prog_bar.set_fraction, pct)
                        GLib.idle_add(self.lbl_prog_status.set_label, msg)
                    elif line.startswith("RECOVERY_KEY:"):
                        self.captured_recovery_key = line.split(":", 1)[1].strip()
                        GLib.idle_add(self.row_recovery_key.set_subtitle, pango_esc(self.captured_recovery_key))
                        GLib.idle_add(self.grp_recovery_done.set_visible, True)
                        continue
                    elif line.startswith("STATS:"):
                        parsed = parse_stats_line(line)
                        if parsed:
                            GLib.idle_add(self._apply_stats_update, parsed)
                        continue
                    GLib.idle_add(self._append_log, line)
                rc = proc.wait()
                if rc == 0:
                    GLib.idle_add(self.go_step, 7)
                else:
                    GLib.idle_add(self.lbl_prog_status.set_label, f"Fehler bei der Installation (Exit-Code {rc})")
                    GLib.idle_add(self.btn_back.set_visible, True)

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioInstallerApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Geführter Grafischer Installer (GTK4/Libadwaita)")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Wurzelverzeichnis")
    parser.add_argument("--export-preview", type=Path, default=None, help="Interaktive HTML-Vorschau des Installers exportieren")
    parser.add_argument(
        "--scale",
        default=os.environ.get("KOSMIO_INSTALLER_SCALE") or os.environ.get("KOSMIO_HIDPI_SCALE") or "auto",
        help="UI-Skalierung (auto, 1.0, 1.25, 1.5, 1.75, 2.0 oder 100%%..200%%)",
    )
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else None
    if repo_root is None and not Path("/etc/kosmio-release").exists():
        here = Path(__file__).resolve()
        for parent in [here.parent, *here.parents]:
            if (parent / "releases" / "current.env").exists():
                repo_root = parent
                break

    paths = resolve_paths(repo_root)
    rel = load_release(paths["release"])
    snapshot = load_package_snapshot(paths["snapshot"])

    if args.export_preview:
        return export_html_preview(paths, rel, snapshot, args.export_preview)

    try:
        return run_gtk4_installer(paths, rel, snapshot, requested_scale=args.scale)
    except Exception as exc:
        print(f"[Installer-UI] GTK4/Display nicht verfügbar ({exc}).", file=sys.stderr)
        print("Nutze '--export-preview installer-preview.html' für die interaktive Browser-Vorschau.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

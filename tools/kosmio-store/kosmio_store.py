#!/usr/bin/env python3
"""
Kosmio OS Unified Software-Center (kosmio-store)
Copyright © 2026 Thomas Müller (itm)

Vereint alle 6 Paketwelten unter einer modernen GTK4/Libadwaita-Oberfläche & CLI:
  - Arch / Pacman (offizielle Core-, Extra- & Multilib-Repos)
  - Flathub / Flatpak (automatisch mit --user remote-add --if-not-exists flathub)
  - Snap (snapd)
  - .AppImage (direkt über kosmio-menuedit)
  - .deb & .rpm Pakete (direkt über kosmio-pkg)
  - Sicherheitsnetz: Automatischer Pre-Install Btrfs-Snapshot & 1-Klick-Rückgängig (undo-last)
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PARTNER_APPS: dict[str, dict[str, Any]] = {
    "girancora": {
        "name": "GirAncora",
        "repo": "itmkoeln/GirAncora-Releases",
        "pacman_pkg": "girancora",
        "license": "MIT",
        "asset_patterns": (".pkg.tar.zst", "linux", ".tar.gz"),
        "post_sync": ["kosmio-theme", "sync-girancora", "--theme", "kosmio-default", "--mode", "dark"],
    },
    "luxoraview": {
        "name": "LuxoraView",
        "repo": "itmkoeln/LuxoraView-Linux",
        "pacman_pkg": "luxoraview",
        "license": "MIT",
        "asset_patterns": (".pkg.tar.zst", "linux", ".tar.gz", ".appimage"),
        "post_sync": [],
    },
}


def _norm_semver(raw: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", raw or "")]
    return tuple(nums[:4]) if nums else (0,)


def _installed_pacman_version(pkg: str) -> str:
    if not shutil.which("pacman"):
        return ""
    p = subprocess.run(["pacman", "-Q", pkg], capture_output=True, text=True, check=False)
    if p.returncode == 0 and p.stdout.strip():
        parts = p.stdout.strip().split()
        if len(parts) >= 2:
            return parts[1].split("-", 1)[0]
    return ""


def parse_github_release_payload(app_id: str, release_json: dict[str, Any], installed_version: str = "") -> dict[str, Any]:
    """Wertet eine GitHub-Releases-API-Antwort für GirAncora/LuxoraView deterministisch aus."""
    meta = PARTNER_APPS[app_id]
    tag = str(release_json.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("vV")
    assets = release_json.get("assets") or []
    chosen_asset: dict[str, Any] | None = None
    sha_asset: dict[str, Any] | None = None
    for a in assets:
        nm = str(a.get("name", "")).lower()
        if "sha256" in nm or nm.endswith(".sha256") or nm.endswith(".sha256sum"):
            sha_asset = a
            continue
        if chosen_asset is None:
            for pat in meta["asset_patterns"]:
                if pat in nm:
                    chosen_asset = a
                    break
    if chosen_asset is None and assets:
        chosen_asset = next((a for a in assets if "sha256" not in str(a.get("name", "")).lower()), None)

    update_available = bool(latest_ver) and (not installed_version or _norm_semver(latest_ver) > _norm_semver(installed_version))
    return {
        "app_id": app_id,
        "name": meta["name"],
        "repo": meta["repo"],
        "license": meta["license"],
        "installed_version": installed_version or "nicht erkannt",
        "latest_tag": tag,
        "latest_version": latest_ver,
        "update_available": update_available,
        "release_url": str(release_json.get("html_url") or f"https://github.com/{meta['repo']}/releases/latest"),
        "asset_name": str(chosen_asset.get("name", "")) if chosen_asset else "",
        "asset_url": str(chosen_asset.get("browser_download_url", "")) if chosen_asset else "",
        "sha256_url": str(sha_asset.get("browser_download_url", "")) if sha_asset else "",
    }


def _fetch_latest_github_release(repo: str) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers={"User-Agent": "Kosmio-OS-Store/2026", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cmd_update_partner_apps(
    app_filter: str,
    check_only: bool,
    dry_run: bool,
    as_json: bool,
    sample_file: Path | None = None,
) -> int:
    """Prüft & aktualisiert die vorinstallierten MIT-Partner-Apps GirAncora & LuxoraView direkt von GitHub Releases."""
    selected = list(PARTNER_APPS.keys()) if app_filter == "all" else [app_filter]
    sample_data: dict[str, Any] = {}
    if sample_file and sample_file.exists():
        sample_data = json.loads(sample_file.read_text(encoding="utf-8"))

    results: list[dict[str, Any]] = []
    for aid in selected:
        meta = PARTNER_APPS[aid]
        inst_ver = _installed_pacman_version(meta["pacman_pkg"])
        if aid in sample_data:
            rel_json = sample_data[aid]
        elif dry_run and not sample_data:
            rel_json = {"tag_name": "v0.0.0-dry-run", "html_url": f"https://github.com/{meta['repo']}/releases/latest", "assets": []}
        else:
            try:
                rel_json = _fetch_latest_github_release(meta["repo"])
            except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
                results.append({"app_id": aid, "name": meta["name"], "repo": meta["repo"], "status": "offline", "error": str(exc), "update_available": False})
                continue
        info = parse_github_release_payload(aid, rel_json, installed_version=inst_ver)
        info["status"] = "update-available" if info["update_available"] else "up-to-date"

        if not check_only and not dry_run and info["update_available"] and info["asset_url"]:
            with tempfile.TemporaryDirectory() as td:
                dl_path = Path(td) / (info["asset_name"] or f"{aid}.pkg")
                req = urllib.request.Request(info["asset_url"], headers={"User-Agent": "Kosmio-OS-Store/2026"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    blob = resp.read()
                dl_path.write_bytes(blob)
                dl_sha = hashlib.sha256(blob).hexdigest()
                info["downloaded_sha256"] = dl_sha
                if info["sha256_url"]:
                    sreq = urllib.request.Request(info["sha256_url"], headers={"User-Agent": "Kosmio-OS-Store/2026"})
                    with urllib.request.urlopen(sreq, timeout=15) as sresp:
                        stxt = sresp.read().decode("utf-8", errors="replace").lower()
                    if dl_sha not in stxt:
                        info["status"] = "sha256-mismatch"
                        results.append(info)
                        continue
                if dl_path.name.endswith(".pkg.tar.zst") and shutil.which("pacman"):
                    rc = subprocess.run(elevate_cmd(["pacman", "-U", "--noconfirm", str(dl_path)]), check=False).returncode
                    info["status"] = "updated" if rc == 0 else f"install-failed({rc})"
                else:
                    info["status"] = "downloaded"
                if info["status"] == "updated" and meta["post_sync"] and shutil.which(meta["post_sync"][0]):
                    subprocess.run(meta["post_sync"], check=False)
        results.append(info)

    payload = {
        "tool": "Kosmio Partner-App GitHub-Updater (GirAncora & LuxoraView)",
        "check_only": check_only,
        "dry_run": dry_run,
        "apps": results,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Partner-App GitHub-Updater (GirAncora & LuxoraView) ===")
    for r in results:
        print(
            f"  - {r['name']:12s} ({r['repo']}): installiert={r.get('installed_version', '?')} "
            f"| aktuell={r.get('latest_version', '?')} | Status={r['status']}"
        )
    return 0

CURATED_CATALOG: list[dict[str, str]] = [
    {"id": "steam", "name": "Steam", "source": "arch", "category": "Gaming", "license": "Proprietary", "summary": "PC-Gaming-Plattform mit Valve Proton Experimental"},
    {"id": "com.heroicgameslauncher.hgl", "name": "Heroic Games Launcher", "source": "flatpak", "category": "Gaming", "license": "GPL-3.0", "summary": "Open-Source Launcher für Epic Games, GOG & Amazon Prime Gaming"},
    {"id": "lutris", "name": "Lutris", "source": "arch", "category": "Gaming", "license": "GPL-3.0", "summary": "Universelle Gaming-Plattform für Wine, Proton, DOSBox & Retro"},
    {"id": "retroarch", "name": "RetroArch", "source": "arch", "category": "Gaming", "license": "GPL-3.0", "summary": "Multi-System-Emulator mit Vulkan, PipeWire & Shader-Bibliothek"},
    {"id": "obs-studio", "name": "OBS Studio", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-2.0", "summary": "Streaming & Hardware-AV1/NVENC-Aufnahme unter Wayland"},
    {"id": "kdenlive", "name": "Kdenlive", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-3.0", "summary": "Professioneller nicht-linearer Videoschnitt mit GPU-Export"},
    {"id": "blender", "name": "Blender 3D", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-3.0", "summary": "3D-Modellierung, Animation, Rendering & Compositing"},
    {"id": "gimp", "name": "GIMP", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-3.0", "summary": "Professionelle Bildbearbeitung & Grafikdesign"},
    {"id": "darktable", "name": "Darktable", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-3.0", "summary": "Nicht-destruktive RAW-Fotoentwicklung & Fotobibliothek"},
    {"id": "ardour", "name": "Ardour DAW", "source": "arch", "category": "Kreativ & Studio", "license": "GPL-2.0", "summary": "Mehrspur-Tonstudio (DAW) für PipeWire/JACK Pro-Audio"},
    {"id": "libreoffice-fresh", "name": "LibreOffice Fresh", "source": "arch", "category": "Büro & Alltag", "license": "MPL-2.0", "summary": "Komplette Office-Suite (Text, Tabellen, Präsentationen, PDF)"},
    {"id": "org.localsend.localsend_app", "name": "LocalSend", "source": "flatpak", "category": "Büro & Alltag", "license": "MIT", "summary": "AirDrop-Alternative im lokalen WLAN ohne Cloud (iOS/Android/Win/Mac)"},
    {"id": "bitwarden", "name": "Bitwarden", "source": "arch", "category": "System & Sicherheit", "license": "GPL-3.0", "summary": "Open-Source Passwort- & Passkey-Tresor"},
    {"id": "com.github.tchx84.Flatseal", "name": "Flatseal", "source": "flatpak", "category": "System & Sicherheit", "license": "GPL-3.0", "summary": "Grafische Berechtigungs- & Sandbox-Verwaltung für Flatpak-Apps"},
    {"id": "zed", "name": "Zed Editor", "source": "arch", "category": "Entwicklung", "license": "GPL-3.0", "summary": "Ultraschneller Rust-Code-Editor mit GPU-Rendering"},
    {"id": "code", "name": "Code - OSS", "source": "arch", "category": "Entwicklung", "license": "MIT", "summary": "Open-Source Visual Studio Code Entwicklungsumgebung"},
    {"id": "spotify", "name": "Spotify", "source": "snap", "category": "Büro & Alltag", "license": "Proprietary", "summary": "Musik- & Podcast-Streaming-Client (Snap)"},
    {"id": "discord", "name": "Discord", "source": "arch", "category": "Büro & Alltag", "license": "Proprietary", "summary": "Sprach-, Video- & Community-Chat mit PipeWire-Audio"},
]


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def default_history_path() -> Path:
    return Path.home() / ".local" / "share" / "kosmio" / "store-history.json"


def load_history(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def append_history(path: Path, entry: dict[str, Any]) -> None:
    items = load_history(path)
    items.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items[-100:], indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def detect_backends() -> dict[str, bool]:
    return {
        "arch_pacman": bool(shutil.which("pacman")),
        "flatpak": bool(shutil.which("flatpak")),
        "snap": bool(shutil.which("snap")),
        "deb_rpm_kosmio_pkg": bool(shutil.which("kosmio-pkg")),
        "appimage_kosmio_menuedit": bool(shutil.which("kosmio-menuedit")),
        "btrfs_snapshots": bool(shutil.which("kosmio-snapshots") or shutil.which("snapper")),
    }


def create_pre_install_snapshot(description: str, dry_run: bool) -> str:
    label = f"Kosmio Store: {description}"
    if shutil.which("kosmio-snapshots"):
        cmd = elevate_cmd(["kosmio-snapshots", "create", "--description", label])
    elif shutil.which("snapper"):
        cmd = elevate_cmd(["snapper", "-c", "root", "create", "--description", label])
    else:
        print(f"[Store/Snapshot] Hinweis: snapper/kosmio-snapshots nicht aktiv — fahre ohne Snapshot fort ({label}).")
        return ""
    print(f"[Store/Snapshot] Erstelle Pre-Install Btrfs-Snapshot: {' '.join(cmd)}")
    if dry_run:
        return "dry-run-snapshot"
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return p.stdout.strip() or ("created" if p.returncode == 0 else "")


def search_catalog(query: str, source_filter: str = "all", category: str = "all", live: bool = False) -> list[dict[str, str]]:
    q = query.strip().lower()
    results: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str]] = set()

    for item in CURATED_CATALOG:
        if source_filter != "all" and item["source"] != source_filter:
            continue
        if category != "all" and item["category"].lower() != category.lower():
            continue
        hay = f"{item['id']} {item['name']} {item['category']} {item['summary']} {item['source']}".lower()
        if not q or q in hay:
            results.append(dict(item))
            seen_keys.add((item["source"], item["id"]))

    if live and q:
        if source_filter in ("all", "arch") and shutil.which("pacman"):
            p = subprocess.run(["pacman", "-Ss", q], capture_output=True, text=True, check=False)
            lines = p.stdout.splitlines()
            for i in range(0, len(lines) - 1, 2):
                hdr = lines[i].strip()
                desc = lines[i + 1].strip() if i + 1 < len(lines) else ""
                if "/" in hdr:
                    pkg = hdr.split("/", 1)[1].split()[0]
                    if ("arch", pkg) not in seen_keys:
                        results.append({"id": pkg, "name": pkg, "source": "arch", "category": "Arch Repo", "license": "OSS", "summary": desc})
                        seen_keys.add(("arch", pkg))
                        if len(results) >= 40:
                            break
        if source_filter in ("all", "flatpak") and shutil.which("flatpak"):
            p = subprocess.run(["flatpak", "search", "--columns=application,name,description", q], capture_output=True, text=True, check=False)
            for ln in p.stdout.splitlines()[:15]:
                parts = ln.split("\t")
                if len(parts) >= 2:
                    app_id = parts[0].strip()
                    if ("flatpak", app_id) not in seen_keys:
                        results.append({"id": app_id, "name": parts[1].strip(), "source": "flatpak", "category": "Flathub", "license": "Flatpak", "summary": parts[2].strip() if len(parts) > 2 else ""})
                        seen_keys.add(("flatpak", app_id))
    return results


def ensure_flathub_user(dry_run: bool) -> None:
    cmd = ["flatpak", "--user", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"]
    print(f"[Store/Flathub] {' '.join(cmd)}")
    if not dry_run and shutil.which("flatpak"):
        subprocess.run(cmd, check=False)


def cmd_install(pkg_id: str, source: str, with_snapshot: bool, history_path: Path, dry_run: bool) -> int:
    snap_ref = create_pre_install_snapshot(f"install {source}:{pkg_id}", dry_run) if with_snapshot else ""
    rc = 0
    if source == "arch":
        cmd = elevate_cmd(["pacman", "-S", "--needed", "--noconfirm", pkg_id])
        print(f"[Store/Arch] {' '.join(cmd)}")
        if not dry_run:
            rc = subprocess.run(cmd, check=False).returncode if shutil.which("pacman") else 1
    elif source == "flatpak":
        ensure_flathub_user(dry_run)
        cmd = ["flatpak", "--user", "install", "-y", "flathub", pkg_id]
        print(f"[Store/Flatpak] {' '.join(cmd)}")
        if not dry_run:
            rc = subprocess.run(cmd, check=False).returncode if shutil.which("flatpak") else 1
    elif source == "snap":
        cmd = elevate_cmd(["snap", "install", pkg_id])
        print(f"[Store/Snap] {' '.join(cmd)}")
        if not dry_run:
            rc = subprocess.run(cmd, check=False).returncode if shutil.which("snap") else 1
    else:
        print(f"[FEHLER] Unbekannte Paketquelle: {source}", file=sys.stderr)
        return 1

    if rc == 0 and not dry_run:
        append_history(
            history_path,
            {
                "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
                "action": "install",
                "source": source,
                "id": pkg_id,
                "snapshot": snap_ref,
            },
        )
    return rc


def cmd_remove(pkg_id: str, source: str, history_path: Path, dry_run: bool) -> int:
    rc = 0
    if source == "arch":
        cmd = elevate_cmd(["pacman", "-Rs", "--noconfirm", pkg_id])
    elif source == "flatpak":
        cmd = ["flatpak", "--user", "uninstall", "-y", pkg_id]
    elif source == "snap":
        cmd = elevate_cmd(["snap", "remove", pkg_id])
    else:
        print(f"[FEHLER] Unbekannte Quelle: {source}", file=sys.stderr)
        return 1
    print(f"[Store/Remove] {' '.join(cmd)}")
    if not dry_run:
        rc = subprocess.run(cmd, check=False).returncode
        if rc == 0:
            append_history(
                history_path,
                {"timestamp": datetime.datetime.now().isoformat(timespec="seconds"), "action": "remove", "source": source, "id": pkg_id, "snapshot": ""},
            )
    return rc


def cmd_install_file(file_path: Path, with_snapshot: bool, history_path: Path, dry_run: bool) -> int:
    low = file_path.name.lower()
    if with_snapshot:
        create_pre_install_snapshot(f"file {file_path.name}", dry_run)
    if low.endswith(".deb") or low.endswith(".rpm"):
        cmd = [shutil.which("kosmio-pkg") or "kosmio-pkg", "install", str(file_path)]
        source = "deb-rpm"
    elif low.endswith(".appimage"):
        cmd = [shutil.which("kosmio-menuedit") or "kosmio-menuedit", "integrate-appimage", "--file", str(file_path)]
        source = "appimage"
    else:
        print(f"[FEHLER] Nicht unterstütztes Paketformat (erwartet .deb, .rpm oder .AppImage): {file_path.name}", file=sys.stderr)
        return 1
    print(f"[Store/Lokal] {' '.join(cmd)}")
    if dry_run:
        return 0
    rc = subprocess.run(cmd, check=False).returncode
    if rc == 0:
        append_history(
            history_path,
            {"timestamp": datetime.datetime.now().isoformat(timespec="seconds"), "action": "install-file", "source": source, "id": str(file_path), "snapshot": ""},
        )
    return rc


def cmd_undo_last(history_path: Path, dry_run: bool) -> int:
    hist = load_history(history_path)
    installs = [h for h in hist if h.get("action") == "install"]
    if not installs:
        print("[Store/Undo] Keine vorherige Installation im Verlauf gefunden.")
        return 0
    last = installs[-1]
    print(f"[Store/Undo] Mache letzte Installation rückgängig: {last['source']}:{last['id']}")
    return cmd_remove(str(last["id"]), str(last["source"]), history_path, dry_run)


def cmd_upgrade_all(with_snapshot: bool, dry_run: bool) -> int:
    if with_snapshot:
        create_pre_install_snapshot("System- & App-Updates", dry_run)
    steps: list[list[str]] = []
    if shutil.which("pacman") or dry_run:
        steps.append(elevate_cmd(["pacman", "-Syu", "--noconfirm"]))
    if shutil.which("flatpak") or dry_run:
        steps.append(["flatpak", "update", "-y"])
    if shutil.which("snap") or dry_run:
        steps.append(elevate_cmd(["snap", "refresh"]))
    for s in steps:
        print(f"[Store/Update] {' '.join(s)}")
        if not dry_run:
            subprocess.run(s, check=False)
    return 0


def collect_status(history_path: Path) -> dict[str, Any]:
    hist = load_history(history_path)
    return {
        "tool": "Kosmio Unified Software-Center",
        "supported_worlds": ["arch", "flatpak", "snap", "appimage", "deb", "rpm"],
        "backends": detect_backends(),
        "catalog_count": len(CURATED_CATALOG),
        "categories": sorted({c["category"] for c in CURATED_CATALOG}),
        "history_count": len(hist),
        "recent_history": hist[-10:],
    }


def cmd_status(history_path: Path, as_json: bool) -> int:
    st = collect_status(history_path)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Unified Software-Center (Alle 6 Paketwelten) ===")
    print(f"Kuratierte Apps : {st['catalog_count']} ({', '.join(st['categories'])})")
    print(f"Paketwelten     : {', '.join(st['supported_worlds'])}")
    print(f"Backends aktiv  : {', '.join(k for k, v in st['backends'].items() if v) or 'Testmodus'}")
    print(f"Verlauf         : {st['history_count']} Transaktionen")
    return 0


def run_gtk4_gui(history_path: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioStoreApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.SoftwareStore")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Unified Software-Center")
            win.set_default_size(980, 700)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # Tab 1: Entdecken & Suche
            p_disc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=14, margin_bottom=14, margin_start=18, margin_end=18)
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.search = Gtk.SearchEntry(placeholder_text="Apps in Arch, Flathub & Snap durchsuchen…", hexpand=True)
            self.sources = ["all", "arch", "flatpak", "snap"]
            self.dd_src = Gtk.DropDown.new_from_strings(["Alle Quellen", "Arch Repo", "Flathub", "Snap"])
            self.sw_snap = Gtk.Switch(active=True, valign=Gtk.Align.CENTER)
            lbl_sn = Gtk.Label(label="Auto-Snapshot")
            b_go = Gtk.Button(label="Suchen")
            b_go.add_css_class("suggested-action")
            b_go.connect("clicked", lambda *_: self._refresh_results())
            self.search.connect("activate", lambda *_: self._refresh_results())
            for w in (self.search, self.dd_src, lbl_sn, self.sw_snap, b_go):
                bar.append(w)
            p_disc.append(bar)

            self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sc1 = Gtk.ScrolledWindow(vexpand=True)
            sc1.set_child(self.list_box)
            p_disc.append(sc1)
            stack.add_titled_with_icon(p_disc, "discover", "Entdecken", "system-software-install-symbolic")

            # Tab 2: Updates
            p_upd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_u = Adw.PreferencesGroup(title="Zentrale Update-Warteschlange (Arch + Flatpak + Snap)")
            grp_u.add(Adw.ActionRow(title="Alle Quellen gemeinsam aktualisieren", subtitle="Legt optional automatisch einen Btrfs-Wiederherstellungspunkt an"))
            p_upd.append(grp_u)
            b_u = Gtk.Button(label="Alle Updates mit Btrfs-Snapshot installieren")
            b_u.add_css_class("suggested-action")
            b_u.connect("clicked", lambda *_: (cmd_upgrade_all(True, False), self.lbl.set_text("System- & App-Updates ausgeführt.")))
            b_partner = Gtk.Button(label="GirAncora & LuxoraView prüfen / aktualisieren (GitHub)")
            b_partner.connect("clicked", lambda *_: (cmd_update_partner_apps("all", False, False, False), self.lbl.set_text("GirAncora & LuxoraView gegen GitHub Releases geprüft.")))
            p_upd.append(b_u)
            p_upd.append(b_partner)
            stack.add_titled_with_icon(p_upd, "updates", "Updates", "software-update-available-symbolic")

            # Tab 3: Lokale Dateien (.deb / .rpm / .AppImage)
            p_loc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_l = Adw.PreferencesGroup(title="Lokale Pakete installieren (.deb, .rpm & .AppImage)")
            self.ent_file = Adw.EntryRow(title="Pfad zur .deb-, .rpm- oder .AppImage-Datei")
            b_pick = Gtk.Button(label="Datei wählen…", valign=Gtk.Align.CENTER)
            b_pick.connect("clicked", lambda *_: self._pick_file(win))
            self.ent_file.add_suffix(b_pick)
            grp_l.add(self.ent_file)
            p_loc.append(grp_l)
            b_lf = Gtk.Button(label="Lokales Paket installieren")
            b_lf.add_css_class("suggested-action")
            b_lf.connect("clicked", lambda *_: (cmd_install_file(Path(self.ent_file.get_text().strip()), self.sw_snap.get_active(), history_path, False), self.lbl.set_text("Lokale Datei verarbeitet.")))
            p_loc.append(b_lf)
            stack.add_titled_with_icon(p_loc, "local", ".deb/.rpm/AppImage", "package-x-generic-symbolic")

            # Tab 4: Verlauf & Rückgängig
            p_hist = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            b_undo = Gtk.Button(label="Letzte Installation rückgängig machen")
            b_undo.add_css_class("destructive-action")
            b_undo.connect("clicked", lambda *_: (cmd_undo_last(history_path, False), self.lbl.set_text("Letzte Installation rückgängig gemacht.")))
            p_hist.append(b_undo)
            grp_h = Adw.PreferencesGroup(title="Installations-Verlauf")
            for h in reversed(load_history(history_path)[-15:]):
                grp_h.add(Adw.ActionRow(title=f"[{h.get('source', '')}] {h.get('id', '')}", subtitle=f"{h.get('timestamp', '')} • {h.get('action', '')}"))
            p_hist.append(grp_h)
            stack.add_titled_with_icon(p_hist, "history", "Verlauf & Undo", "edit-undo-symbolic")

            self.lbl = Gtk.Label(label="Bereit — 6 Paketwelten aktiv (Arch, Flathub, Snap, AppImage, .deb, .rpm).", xalign=0.0, margin_start=16, margin_bottom=8)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.append(stack)
            outer.append(self.lbl)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            self._refresh_results()
            win.present()

        def _refresh_results(self) -> None:
            while (child := self.list_box.get_first_child()) is not None:
                self.list_box.remove(child)
            src = self.sources[int(self.dd_src.get_selected())]
            q = self.search.get_text().strip()
            items = search_catalog(q, src, "all", live=bool(q))
            grp = Adw.PreferencesGroup(title=f"Ergebnisse ({len(items)})")
            for it in items[:25]:
                r = Adw.ActionRow(title=f"{it['name']}  [{it['source'].upper()}]", subtitle=f"{it['category']} • {it['license']} — {it['summary']}")
                b_in = Gtk.Button(label="Installieren", valign=Gtk.Align.CENTER)
                b_in.add_css_class("suggested-action")
                b_in.connect("clicked", lambda *_, pid=it["id"], s=it["source"]: (cmd_install(pid, s, self.sw_snap.get_active(), history_path, False), self.lbl.set_text(f"Installiere {s}:{pid}…")))
                r.add_suffix(b_in)
                grp.add(r)
            self.list_box.append(grp)

        def _pick_file(self, win: Any) -> None:
            dlg = Gtk.FileDialog(title="Lokales Paket (.deb, .rpm, .AppImage) wählen")

            def _done(d: Any, res: Any) -> None:
                try:
                    f = d.open_finish(res)
                    if f and f.get_path():
                        self.ent_file.set_text(f.get_path())
                except Exception:
                    pass

            dlg.open(win, None, _done)

    return int(KosmioStoreApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-store", description="Kosmio OS Unified Software-Center (Alle 6 Paketwelten)")
    parser.add_argument("--history-file", default=str(default_history_path()), help="Pfad zur Verlaufsdatei")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Paketwelten, Katalog & Verlauf anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_sr = sub.add_parser("search", help="In Katalog, Arch & Flathub suchen")
    p_sr.add_argument("--query", default="")
    p_sr.add_argument("--source", choices=["all", "arch", "flatpak", "snap"], default="all")
    p_sr.add_argument("--category", default="all")
    p_sr.add_argument("--live", action="store_true")
    p_sr.add_argument("--json", action="store_true")

    p_in = sub.add_parser("install", help="App aus Arch, Flathub oder Snap installieren")
    p_in.add_argument("--id", required=True)
    p_in.add_argument("--source", choices=["arch", "flatpak", "snap"], required=True)
    p_in.add_argument("--with-snapshot", action="store_true")

    p_rm = sub.add_parser("remove", help="App entfernen")
    p_rm.add_argument("--id", required=True)
    p_rm.add_argument("--source", choices=["arch", "flatpak", "snap"], required=True)

    p_lf = sub.add_parser("install-file", help="Lokale .deb-, .rpm- oder .AppImage-Datei installieren")
    p_lf.add_argument("--file", required=True)
    p_lf.add_argument("--with-snapshot", action="store_true")

    p_up = sub.add_parser("upgrade-all", help="Alle Quellen (Arch + Flatpak + Snap) aktualisieren")
    p_up.add_argument("--with-snapshot", action="store_true")

    sub.add_parser("undo-last", help="Letzte Store-Installation rückgängig machen")

    p_pa = sub.add_parser("update-partner-apps", help="GirAncora & LuxoraView direkt über GitHub Releases prüfen/aktualisieren")
    p_pa.add_argument("--app", choices=["all", "girancora", "luxoraview"], default="all")
    p_pa.add_argument("--check-only", action="store_true", help="Nur auf neuere GitHub-Releases prüfen")
    p_pa.add_argument("--sample-file", type=Path, default=None, help="Lokale JSON-Beispieldatei für Offline-/CI-Tests")
    p_pa.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    hist_path = Path(args.history_file)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(hist_path)
        except Exception as exc:
            print(f"[Store] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(hist_path, False)

    if args.command in (None, "status"):
        return cmd_status(hist_path, getattr(args, "json", False))
    if args.command == "search":
        res = search_catalog(args.query, args.source, args.category, args.live)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            for r in res:
                print(f"[{r['source'].upper():7s}] {r['name']} ({r['id']}) — {r['summary']}")
        return 0
    if args.command == "install":
        return cmd_install(args.id, args.source, args.with_snapshot, hist_path, args.dry_run)
    if args.command == "remove":
        return cmd_remove(args.id, args.source, hist_path, args.dry_run)
    if args.command == "install-file":
        return cmd_install_file(Path(args.file), args.with_snapshot, hist_path, args.dry_run)
    if args.command == "upgrade-all":
        return cmd_upgrade_all(args.with_snapshot, args.dry_run)
    if args.command == "undo-last":
        return cmd_undo_last(hist_path, args.dry_run)
    if args.command == "update-partner-apps":
        return cmd_update_partner_apps(args.app, args.check_only, args.dry_run, args.json, sample_file=args.sample_file)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

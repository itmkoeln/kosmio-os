#!/usr/bin/env python3
"""
Kosmio OS About Dialog (kosmio-about)

Zeigt Systeminformationen, das aktuelle Esperanto-Tier-Maskottchen, aktive
Subsysteme (Android, macOS, Windows) und jederzeit aktuelle Third-Party Notices
mit Live-Suche, Lizenzdetails und Aktualisieren-Button an.

Unterstützt:
- Native GTK4 / Libadwaita GUI (Standard auf COSMIC Wayland)
- --cli        : Kompakte Terminal-Ansicht
- --export-html: Eigenständige HTML-Vorschau des About-Dialogs
"""

from __future__ import annotations

import argparse
import html
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def resolve_paths(repo_root: Path | None) -> dict[str, Path]:
    if repo_root:
        return {
            "release": repo_root / "releases" / "current.env",
            "releases_json": repo_root / "releases" / "releases.json",
            "changelog": repo_root / "CHANGELOG.md",
            "notices": repo_root / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "third-party-notices.json",
            "animals": repo_root / "bootscreen" / "assets" / "animals",
            "notices_bin": repo_root / "tools" / "kosmio-notices" / "generate_notices.py",
        }
    return {
        "release": Path("/etc/kosmio-release"),
        "releases_json": Path("/usr/share/kosmio/releases.json"),
        "changelog": Path("/usr/share/kosmio/CHANGELOG.md"),
        "notices": Path("/usr/share/kosmio/third-party-notices.json"),
        "animals": Path("/usr/share/kosmio/bootscreen/animals"),
        "notices_bin": Path("/usr/local/bin/kosmio-notices"),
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
        "KOSMIO_BUILD_DATE": "2026-12-19",
    }
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"')
    return data


def load_notices(path: Path, notices_bin: Path, repo_root: Path | None) -> dict[str, Any]:
    if not path.exists() and notices_bin.exists():
        cmd = [sys.executable, str(notices_bin)] if notices_bin.suffix == ".py" else [str(notices_bin)]
        if repo_root:
            cmd.extend(["--repo-root", str(repo_root)])
        subprocess.run(cmd, check=False)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "generated_at": "unbekannt",
        "source_mode": "none",
        "total_entries": 0,
        "entries": [],
    }


def detect_subsystem_status() -> list[tuple[str, str]]:
    return [
        ("Android (Waydroid)", "Bereit" if shutil.which("waydroid") else "Vorbereitet (kosmio-subsystem android init)"),
        ("macOS (Darling)", "Bereit" if shutil.which("darling") else "Vorbereitet (kosmio-subsystem macos darling-install)"),
        ("macOS / OS X (KVM/QEMU)", "Bereit" if shutil.which("qemu-system-x86_64") else "Vorbereitet (QEMU/Libvirt)"),
        ("Classic Mac OS (Sys 7–OS 9)", "Bereit (QEMU PPC/m68k)" if shutil.which("qemu-system-ppc") else "Vorbereitet (qemu-system-ppc Mac99 + qemu-system-m68k Q800)"),
        ("iOS / iDroid (ARM64-QEMU)", "Bereit (experimentell)" if shutil.which("qemu-system-aarch64") else "Vorbereitet (qemu-system-aarch64 + edk2-aarch64)"),
        ("Windows (Wine/Proton)", "Bereit" if shutil.which("wine") else "Vorbereitet (Wine-Staging/Steam Proton)"),
    ]


def detect_secure_boot_status() -> str:
    if shutil.which("sbctl"):
        proc = subprocess.run(["sbctl", "status", "--json"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            try:
                st = json.loads(proc.stdout)
                sb = "Aktiv" if st.get("secure_boot") else "Bereit (deaktiviert)"
                sm = " • Setup Mode" if st.get("setup_mode") else ""
                return f"UEFI Secure Boot: {sb}{sm} (sbctl)"
            except Exception:
                pass
    if Path("/sys/firmware/efi").exists():
        return "UEFI erkannt • Secure Boot Support integriert (sbctl / MOK)"
    return "UEFI Secure Boot Support integriert (sbctl / sbsign / MOK)"


def run_cli(rel: dict[str, str], notices: dict[str, Any]) -> int:
    print(f"=== {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} — \"{rel['KOSMIO_CODENAME']}\" ({rel['KOSMIO_CODENAME_DE']}) ===")
    print("Copyright © 2026 Thomas Müller (itm)")
    print(f"Build-Datum:    {rel['KOSMIO_BUILD_DATE']}")
    print(f"Kernel / Host:  {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Desktop:        COSMIC Desktop Environment (Wayland)")
    print(f"Sicherheit:     {detect_secure_boot_status()}")
    print(f"Bootscreen:     {rel['KOSMIO_ASSET']} ({rel['KOSMIO_ACCENT_PRIMARY']} / {rel['KOSMIO_ACCENT_SECONDARY']})")
    print("\nSubsysteme:")
    for name, status in detect_subsystem_status():
        print(f"  - {name:<24} {status}")
    print(
        f"\nThird-Party Notices: {notices.get('total_entries', 0)} Einträge "
        f"(Stand: {notices.get('generated_at', 'unbekannt')}, Modus: {notices.get('source_mode', 'n/a')})"
    )
    for entry in notices.get("entries", []):
        if entry.get("featured"):
            print(f"  * {entry['name']} [{entry['license']}]")
    return 0


def load_releases_history(path: Path) -> list[dict[str, Any]]:
    if path.exists():
        try:
            return list(reversed(json.loads(path.read_text(encoding="utf-8")).get("releases", [])))
        except Exception:
            pass
    return []


def default_last_seen_path() -> Path:
    return Path.home() / ".local" / "state" / "kosmio" / "last-seen-version.txt"


def build_whats_new_payload(
    rel: dict[str, str],
    history: list[dict[str, Any]],
    state_file: Path,
) -> dict[str, Any]:
    """Ermittelt die Neuerungen seit der zuletzt gesehenen Kosmio-Version für den 'Was ist neu?'-Dialog."""
    cur_ver = rel.get("KOSMIO_VERSION", "2026.1.0")
    last_seen = state_file.read_text(encoding="utf-8", errors="replace").strip() if state_file.exists() else ""
    upgraded = bool(last_seen) and last_seen != cur_ver
    new_releases: list[dict[str, Any]] = []
    for entry in history:
        if last_seen and str(entry.get("version", "")) == last_seen:
            break
        new_releases.append(entry)
        if not last_seen and len(new_releases) >= 1:
            break
    if not new_releases and history:
        new_releases = [history[0]]
    latest = new_releases[0] if new_releases else {"version": cur_ver, "codename": rel.get("KOSMIO_CODENAME", ""), "codename_german": rel.get("KOSMIO_CODENAME_DE", ""), "highlights": []}
    return {
        "tool": "Kosmio OS — Was ist neu?",
        "current_version": cur_ver,
        "codename": rel.get("KOSMIO_CODENAME", ""),
        "codename_german": rel.get("KOSMIO_CODENAME_DE", ""),
        "asset": rel.get("KOSMIO_ASSET", ""),
        "last_seen_version": last_seen,
        "upgraded_since_last_seen": upgraded,
        "new_releases_count": len(new_releases),
        "latest_highlights": latest.get("highlights", []),
        "releases": new_releases[:5],
        "state_file": str(state_file),
    }


def _mark_version_seen(state_file: Path, version: str) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(version + "\n", encoding="utf-8", newline="\n")


def run_whats_new_gtk4(paths: dict[str, Path], payload: dict[str, Any]) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioWhatsNewApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.WhatsNew")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(f"Was ist neu in Kosmio OS {payload['current_version']}?")
            win.set_default_size(680, 500)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title=f"Neu in Kosmio OS {payload['current_version']}",
                    subtitle=f"Codename „{payload['codename']}“ ({payload['codename_german']})",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            animal_file = paths["animals"] / payload["asset"]
            if animal_file.exists():
                pic = Gtk.Picture.new_for_filename(str(animal_file))
                pic.set_size_request(112, 112)
                pic.set_halign(Gtk.Align.CENTER)
                box.append(pic)
            for entry in payload["releases"]:
                grp = Adw.PreferencesGroup(title=html.escape(f"{entry['version']} — „{entry['codename']}“ ({entry['codename_german']})", quote=False))
                for hl in entry.get("highlights", []):
                    grp.add(Adw.ActionRow(title=html.escape(str(hl), quote=False)))
                box.append(grp)
            b_ok = Gtk.Button(label="Verstanden & schließen")
            b_ok.add_css_class("suggested-action")
            b_ok.connect("clicked", lambda *_: win.close())
            box.append(b_ok)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

    return int(KosmioWhatsNewApp().run([]))


def export_html_preview(
    rel: dict[str, str],
    notices: dict[str, Any],
    history: list[dict[str, Any]],
    out_path: Path,
    animals_dir: Path,
) -> int:
    accent1 = rel["KOSMIO_ACCENT_PRIMARY"]
    accent2 = rel["KOSMIO_ACCENT_SECONDARY"]
    asset_path = (animals_dir / rel["KOSMIO_ASSET"]).resolve()
    rows = []
    for entry in notices.get("entries", []):
        badge = "KERN" if entry.get("featured") else "PAKET"
        rows.append(
            f"<tr data-search='{html.escape((entry['name'] + ' ' + entry['license'] + ' ' + entry.get('category', '')).lower())}'>"
            f"<td><strong>{html.escape(entry['name'])}</strong> <span class='tag'>{badge}</span></td>"
            f"<td>{html.escape(entry.get('version', ''))}</td>"
            f"<td>{html.escape(entry.get('license', ''))}</td>"
            f"<td>{html.escape(entry.get('notice', '')[:180])}</td>"
            "</tr>"
        )
    subsystems_html = "".join(
        f"<li><strong>{html.escape(n)}:</strong> {html.escape(s)}</li>" for n, s in detect_subsystem_status()
    )
    changelog_cards = "".join(
        f"<div class='cl-card'><h3>{html.escape(r['version'])} — „{html.escape(r['codename'])}“ ({html.escape(r['codename_german'])}) "
        f"<span class='tag'>{('NEW FEATURE' if r.get('release_type') == 'milestone' else 'FIX')}</span></h3>"
        f"<ul>{''.join('<li>' + html.escape(h) + '</li>' for h in r.get('highlights', []))}</ul></div>"
        for r in history
    )
    doc = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Über {html.escape(rel['KOSMIO_NAME'])} {html.escape(rel['KOSMIO_VERSION'])}</title>
<style>
  body {{ margin:0; font-family:system-ui,sans-serif; background:#0b0f17; color:#e6edf7; }}
  .wrap {{ max-width:960px; margin:2rem auto; padding:2rem; background:#121826; border-radius:18px; border:1px solid #26324a; }}
  .hero {{ display:flex; gap:1.5rem; align-items:center; border-bottom:1px solid #243047; padding-bottom:1.5rem; }}
  .hero img {{ width:112px; height:112px; border-radius:16px; border:2px solid {accent1}; background:#000; }}
  h1 {{ margin:0; background:linear-gradient(90deg,{accent1},{accent2}); -webkit-background-clip:text; color:transparent; }}
  .pill {{ display:inline-block; padding:4px 10px; border-radius:999px; background:#1b263b; color:{accent1}; font-size:.85rem; margin-top:.4rem; }}
  .search {{ width:100%; padding:.7rem 1rem; border-radius:10px; border:1px solid #2c3a55; background:#0c111c; color:#fff; margin:1rem 0; box-sizing:border-box; }}
  table {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
  th,td {{ text-align:left; padding:.6rem; border-bottom:1px solid #1e293d; vertical-align:top; }}
  .tag {{ font-size:.7rem; padding:2px 6px; border-radius:6px; background:#1e2d45; color:{accent1}; margin-left:6px; }}
  .cl-card {{ background:#0e1524; border:1px solid #22314d; border-radius:12px; padding:.9rem 1.1rem; margin-bottom:.8rem; }}
  .cl-card h3 {{ margin:0 0 .45rem; font-size:1rem; }}
  .cl-card ul {{ margin:0; padding-left:1.25rem; color:#bfd0e8; line-height:1.5; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <img src="file:///{asset_path.as_posix()}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
    <div>
      <h1>{html.escape(rel['KOSMIO_NAME'])}</h1>
      <div class="pill">Version {html.escape(rel['KOSMIO_VERSION'])} • Codename „{html.escape(rel['KOSMIO_CODENAME'])}“ ({html.escape(rel['KOSMIO_CODENAME_DE'])})</div>
      <p style="color:#9fb0c8;margin-bottom:.35rem">Arch Mainline • COSMIC Desktop (Wayland) • 10 Light/Dark Oberflächen-Themes • Atomic Btrfs In-Place Upgrade • UEFI Secure Boot</p>
      <p style="color:{accent1};font-weight:600;margin-top:0">Copyright &copy; 2026 Thomas Müller (itm)</p>
    </div>
  </div>
  <p style="color:#9fb0c8;margin-top:1rem"><strong>Boot-Sicherheit:</strong> {html.escape(detect_secure_boot_status())}</p>
  <h2>Subsysteme</h2>
  <ul>{subsystems_html}</ul>
  <h2>Changelog ({len(history)} Shippings — Format Jahr.NewFeature.Fix)</h2>
  {changelog_cards}
  <h2>Third-Party Notices ({notices.get('total_entries', 0)} Einträge • Stand: {html.escape(str(notices.get('generated_at', '')))})</h2>
  <input class="search" id="q" placeholder="Pakete, Treiber oder Lizenzen durchsuchen..." oninput="filterRows()">
  <table>
    <thead><tr><th>Komponente / Paket</th><th>Version</th><th>Lizenz</th><th>Hinweis</th></tr></thead>
    <tbody id="tb">{''.join(rows)}</tbody>
  </table>
</div>
<script>
function filterRows() {{
  const q = document.getElementById('q').value.toLowerCase();
  for (const tr of document.querySelectorAll('#tb tr')) {{
    tr.style.display = tr.dataset.search.includes(q) ? '' : 'none';
  }}
}}
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    print(f"[About] HTML-Vorschau geschrieben: {out_path}")
    return 0


def run_gtk4_gui(paths: dict[str, Path], rel: dict[str, str], notices: dict[str, Any], repo_root: Path | None) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioAboutApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.About")
            self.notices_data = notices

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(f"Über {rel['KOSMIO_NAME']}")
            win.set_default_size(760, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            switcher = Adw.ViewSwitcher()
            stack = Adw.ViewStack()
            switcher.set_stack(stack)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # --- Tab 1: Übersicht ---
            ov_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            ov_box.set_margin_top(24)
            ov_box.set_margin_bottom(24)
            ov_box.set_margin_start(28)
            ov_box.set_margin_end(28)

            animal_file = paths["animals"] / rel["KOSMIO_ASSET"]
            if animal_file.exists():
                pic = Gtk.Picture.new_for_filename(str(animal_file))
                pic.set_size_request(144, 144)
                pic.set_halign(Gtk.Align.CENTER)
                ov_box.append(pic)

            title_lbl = Gtk.Label(label=f"{rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']}")
            title_lbl.add_css_class("title-1")
            ov_box.append(title_lbl)

            sub_lbl = Gtk.Label(
                label=f"Esperanto-Codename: {rel['KOSMIO_CODENAME']} ({rel['KOSMIO_CODENAME_DE']}) • Arch Mainline + COSMIC Wayland"
            )
            sub_lbl.add_css_class("dim-label")
            ov_box.append(sub_lbl)

            copy_lbl = Gtk.Label(label="Copyright © 2026 Thomas Müller (itm)")
            copy_lbl.add_css_class("heading")
            ov_box.append(copy_lbl)

            info_group = Adw.PreferencesGroup(title=html.escape("System & Subsysteme", quote=False))
            for k, v in [
                ("Copyright", "Copyright © 2026 Thomas Müller (itm)"),
                ("Release-Format", f"{rel['KOSMIO_VERSION']} (Jahr.Milestone.FixShipping)"),
                ("Build-Datum", rel["KOSMIO_BUILD_DATE"]),
                ("Boot-Sicherheit", detect_secure_boot_status() + " • LUKS2+TPM2 • WireGuard • Privacy/Firewall"),
                ("Btrfs-Zeitreise & KCC", "Snapper @snapshots (kosmio-timemachine) • Kosmio Control Center & Welcome Assistent"),
                ("Virtualisierung", "VMware, QEMU, VirtualBox, Hyper-V & KVM Gast-/Host-Tools"),
                ("Container & Pakete", "Docker Desktop • Flatpak + Flathub • Snap (snapd) • .deb & .rpm Support"),
                ("Kernel", f"{platform.system()} {platform.release()}"),
                ("Apps, Office & Remote", "Vivaldi • MailCraft • Discord • Bitwarden • LibreOffice • Steam/Proton • Lutris/DOSBox/ScummVM • RustDesk • Remmina (RDP/VNC)"),
                ("Workstation, Studio & Audio", "Dev (Zed, Code, Neovim, Rust, Go) • Studio (OBS AV1/New NVENC, HDMI Capture, Virtual Audio Cable + qpwgraph, Blender, Krita)"),
                ("Dateisysteme & Verschlüsselung", "ReFS (OpenReFS R/W), NTFS (ntfs3 + ntfs-3g R/W), FAT32 (vfat/mtools R/W), exFAT & VeraCrypt Images (.hc/.tc)"),
                ("Themes & Hintergründe", "11 Light/Dark Oberflächen-Themes (macOS X, Classic Mac OS 9, Win 98–11, Ubuntu) inkl. 4K & 21:9 Wallpapers (kosmio-theme)"),
                ("Kosmio Control Center", "Moderne GTK4/Libadwaita-Oberfläche für alle Custom-Funktionen (kosmio-control)"),
                ("Grafik, WLAN, BT & 4G/5G", "NVIDIA/Intel/AMD • Intel/AMD/Qualcomm Wi-Fi n–be • BT 5.x (LDAC/aptX/LC3) • 4G/5G WWAN (QMI/MBIM/MHI)"),
                ("USB 3.x, USB4 & Thunderbolt", "xHCI/UAS USB 3.x • Thunderbolt 3/4 & USB4 (bolt/boltd) • Dual-Boot Koexistenz (os-prober/NTFS)"),
                *detect_subsystem_status(),
            ]:
                row = Adw.ActionRow(title=html.escape(str(k), quote=False), subtitle=html.escape(str(v), quote=False))
                info_group.add(row)
            ov_box.append(info_group)

            ov_scroll = Gtk.ScrolledWindow()
            ov_scroll.set_child(ov_box)
            stack.add_titled(ov_scroll, "overview", "System")

            # --- Tab 2: Third-Party Notices ---
            n_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            n_box.set_margin_top(14)
            n_box.set_margin_bottom(14)
            n_box.set_margin_start(18)
            n_box.set_margin_end(18)

            top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            search_entry = Gtk.SearchEntry(placeholder_text="Pakete, Treiber oder Lizenzen filtern...")
            search_entry.set_hexpand(True)
            refresh_btn = Gtk.Button(label="Notices aktualisieren")
            top_bar.append(search_entry)
            top_bar.append(refresh_btn)
            n_box.append(top_bar)

            meta_lbl = Gtk.Label(xalign=0)
            meta_lbl.add_css_class("dim-label")
            n_box.append(meta_lbl)

            list_box = Gtk.ListBox()
            list_box.add_css_class("boxed-list")

            def populate(query: str = "") -> None:
                while (child := list_box.get_first_child()) is not None:
                    list_box.remove(child)
                q = query.strip().lower()
                entries = self.notices_data.get("entries", [])
                shown = 0
                for entry in entries:
                    hay = f"{entry.get('name', '')} {entry.get('license', '')} {entry.get('category', '')}".lower()
                    if q and q not in hay:
                        continue
                    exp = Adw.ExpanderRow(
                        title=html.escape(f"{entry.get('name', '')} ({entry.get('version', '')})", quote=False),
                        subtitle=html.escape(f"{entry.get('category', '')} • {entry.get('license', '')}", quote=False),
                    )
                    detail = Gtk.Label(
                        label=f"URL: {entry.get('url', '-')}\n\n{entry.get('notice', '')}",
                        wrap=True,
                        xalign=0,
                        selectable=True,
                    )
                    detail.set_margin_top(8)
                    detail.set_margin_bottom(8)
                    detail.set_margin_start(12)
                    detail.set_margin_end(12)
                    exp.add_row(detail)
                    list_box.append(exp)
                    shown += 1
                    if shown >= 250:
                        break
                meta_lbl.set_label(
                    f"Angezeigt: {shown} von {self.notices_data.get('total_entries', 0)} Einträgen • "
                    f"Stand: {self.notices_data.get('generated_at', 'unbekannt')}"
                )

            def on_refresh(_btn: Any) -> None:
                if paths["notices_bin"].exists():
                    cmd = (
                        [sys.executable, str(paths["notices_bin"])]
                        if paths["notices_bin"].suffix == ".py"
                        else [str(paths["notices_bin"])]
                    )
                    if repo_root:
                        cmd.extend(["--repo-root", str(repo_root)])
                    subprocess.run(cmd, check=False)
                self.notices_data = load_notices(paths["notices"], paths["notices_bin"], repo_root)
                populate(search_entry.get_text())

            search_entry.connect("search-changed", lambda e: populate(e.get_text()))
            refresh_btn.connect("clicked", on_refresh)
            populate()

            n_scroll = Gtk.ScrolledWindow()
            n_scroll.set_vexpand(True)
            n_scroll.set_child(list_box)
            n_box.append(n_scroll)
            stack.add_titled(n_box, "notices", "Third-Party Notices")

            # --- Tab 3: Changelog ---
            cl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            cl_box.set_margin_top(16)
            cl_box.set_margin_bottom(16)
            cl_box.set_margin_start(20)
            cl_box.set_margin_end(20)
            history = load_releases_history(paths["releases_json"])
            for entry in history:
                kind = "NewFeature" if entry.get("release_type") == "milestone" else "FixShipping"
                grp = Adw.PreferencesGroup(
                    title=html.escape(f"{entry['version']} — „{entry['codename']}“ ({entry['codename_german']}) [{kind}]", quote=False),
                    description=html.escape(entry.get("decision_rationale", ""), quote=False),
                )
                for hl in entry.get("highlights", []):
                    grp.add(Adw.ActionRow(title=html.escape(str(hl), quote=False)))
                cl_box.append(grp)
            cl_scroll = Gtk.ScrolledWindow()
            cl_scroll.set_vexpand(True)
            cl_scroll.set_child(cl_box)
            stack.add_titled(cl_scroll, "changelog", "Changelog")

            toolbar.set_content(stack)
            win.set_content(toolbar)
            win.present()

    app = KosmioAboutApp()
    return int(app.run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS About Dialog & Live Third-Party Notices")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Wurzelverzeichnis")
    parser.add_argument("--cli", action="store_true", help="Im Terminal anzeigen")
    parser.add_argument("--export-html", type=Path, default=None, help="HTML-Vorschau exportieren")
    parser.add_argument("--whats-new", action="store_true", help="Kompakten 'Was ist neu?'-Dialog für das aktuelle Release anzeigen")
    parser.add_argument("--if-upgraded", action="store_true", help="In Kombination mit --whats-new nur anzeigen, wenn sich die Version seit letztem Login geändert hat")
    parser.add_argument("--state-file", type=Path, default=None, help="Optionaler Pfad für last-seen-version.txt")
    parser.add_argument("--json", action="store_true", help="Als JSON ausgeben (für --whats-new)")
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
    notices = load_notices(paths["notices"], paths["notices_bin"], repo_root)
    history = load_releases_history(paths["releases_json"])

    if args.whats_new:
        st_file = args.state_file or default_last_seen_path()
        wn = build_whats_new_payload(rel, history, st_file)
        if args.if_upgraded and not wn["upgraded_since_last_seen"]:
            if not wn["last_seen_version"]:
                _mark_version_seen(st_file, wn["current_version"])
            if args.json:
                print(json.dumps({**wn, "shown": False}, indent=2, ensure_ascii=False))
            return 0
        _mark_version_seen(st_file, wn["current_version"])
        if args.json:
            print(json.dumps({**wn, "shown": True}, indent=2, ensure_ascii=False))
            return 0
        if args.cli or (not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")):
            print(f"=== Was ist neu in Kosmio OS {wn['current_version']} („{wn['codename']}“ / {wn['codename_german']}) ===")
            for entry in wn["releases"]:
                print(f"\n[{entry['version']} — {entry['codename']}]")
                for hl in entry.get("highlights", []):
                    print(f"  * {hl}")
            return 0
        try:
            return run_whats_new_gtk4(paths, wn)
        except Exception:
            for hl in wn["latest_highlights"]:
                print(f"  * {hl}")
            return 0

    if args.export_html:
        return export_html_preview(rel, notices, history, args.export_html, paths["animals"])
    if args.cli or not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return run_cli(rel, notices)

    try:
        return run_gtk4_gui(paths, rel, notices, repo_root)
    except Exception as exc:
        print(f"[About] GTK4 nicht verfügbar ({exc}), wechsle auf CLI-Ausgabe:\n", file=sys.stderr)
        return run_cli(rel, notices)


if __name__ == "__main__":
    raise SystemExit(main())

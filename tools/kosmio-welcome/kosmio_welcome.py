#!/usr/bin/env python3
"""
Kosmio OS Welcome Assistent (kosmio-welcome)

Startet beim ersten Desktop-Login automatisch (--autostart, abschaltbar über
~/.config/kosmio/.welcome-dismissed) und steht jederzeit dauerhaft als eigene
App im Startmenü neben dem Kosmio Control Center (KCC) bereit.

5 geführte Schritte:
  1. Willkommen & Hardware-Check (GPU, WLAN, BT 5.x, 4G/5G, Secure Boot/LUKS2)
  2. Look & Feel: 11 OS-Oberflächen-Themes + Light/Dark Mode direkt anwenden
  3. Privacy, Firewall & Btrfs-Zeitreise (Quad9/Mullvad DoT, MAC-Rand, Snapshot)
  4. Multi-OS Subsysteme (Android, macOS, Classic Mac OS, Windows, iOS/iDroid)
  5. Fertig — Direkt-Sprung ins Kosmio Control Center (KCC) oder Desktop
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

DISMISS_MARKER = Path.home() / ".config" / "kosmio" / ".welcome-dismissed"


def resolve_paths(repo_root: Path | None) -> dict[str, Path]:
    if repo_root:
        r = repo_root.resolve()
        return {
            "release": r / "releases" / "current.env",
            "themes_catalog": r / "tools" / "kosmio-theme" / "themes_catalog.json",
            "animals": r / "bootscreen" / "assets" / "animals",
        }
    if Path("/etc/kosmio-release").exists():
        return {
            "release": Path("/etc/kosmio-release"),
            "themes_catalog": Path("/usr/share/kosmio/themes/themes_catalog.json"),
            "animals": Path("/usr/share/kosmio/bootscreen/animals"),
        }
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "releases" / "current.env").exists():
            return resolve_paths(parent)
    return {
        "release": Path("/etc/kosmio-release"),
        "themes_catalog": Path("/usr/share/kosmio/themes/themes_catalog.json"),
        "animals": Path("/usr/share/kosmio/bootscreen/animals"),
    }


def load_release(path: Path) -> dict[str, str]:
    data = {
        "KOSMIO_NAME": "Kosmio OS",
        "KOSMIO_VERSION": "2026.14.0",
        "KOSMIO_CODENAME": "Orko",
        "KOSMIO_CODENAME_DE": "Orca",
        "KOSMIO_ASSET": "orko.png",
        "KOSMIO_ACCENT_PRIMARY": "#40C4FF",
        "KOSMIO_ACCENT_SECONDARY": "#E0F7FA",
    }
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"')
    return data


def load_themes(path: Path) -> list[dict[str, Any]]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("themes", [])
    return []


def export_html_preview(rel: dict[str, str], themes: list[dict[str, Any]], out_path: Path) -> int:
    a1 = rel["KOSMIO_ACCENT_PRIMARY"]
    a2 = rel["KOSMIO_ACCENT_SECONDARY"]
    animal_rel = f"../bootscreen/assets/animals/{rel['KOSMIO_ASSET']}"
    themes_json = json.dumps(themes, ensure_ascii=False)

    doc = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Kosmio OS Welcome Assistent — {html.escape(rel['KOSMIO_VERSION'])} „{html.escape(rel['KOSMIO_CODENAME'])}“</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#070c16; color:#eaf3ff; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:1.5rem; }}
  .win {{ width:960px; max-width:100%; background:#0f1728; border:1px solid rgba(64,196,255,.28); border-radius:22px; overflow:hidden; box-shadow:0 28px 80px rgba(0,0,0,.65); }}
  .top {{ display:flex; align-items:center; justify-content:space-between; padding:1rem 1.5rem; background:#0b1220; border-bottom:1px solid rgba(130,175,255,.15); }}
  .dots {{ display:flex; gap:.45rem; }}
  .dot {{ width:10px; height:10px; border-radius:50%; background:#233352; transition:.2s; }}
  .dot.active {{ width:28px; border-radius:99px; background:linear-gradient(90deg,{a1},{a2}); }}
  .body {{ padding:2rem 2.2rem; min-height:460px; }}
  .pane {{ display:none; }}
  .pane.active {{ display:block; }}
  .hero {{ display:flex; align-items:center; gap:1.4rem; margin-bottom:1.3rem; }}
  .hero img {{ width:96px; height:96px; border-radius:18px; background:#000; border:2px solid {a1}; }}
  h1 {{ margin:0; font-size:1.55rem; background:linear-gradient(90deg,{a1},{a2}); -webkit-background-clip:text; color:transparent; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:.9rem; margin-top:1rem; }}
  .card {{ background:#142038; border:1px solid rgba(130,175,255,.18); border-radius:14px; padding:.95rem 1.05rem; }}
  .t-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:.7rem; margin-top:.9rem; max-height:260px; overflow:auto; }}
  .t-item {{ border-radius:12px; overflow:hidden; border:2px solid transparent; background:#142038; cursor:pointer; }}
  .t-item.sel {{ border-color:{a1}; }}
  .t-item img {{ width:100%; aspect-ratio:16/9; object-fit:cover; display:block; }}
  .t-item div {{ padding:.45rem .6rem; font-size:.78rem; font-weight:600; }}
  .foot {{ display:flex; align-items:center; justify-content:space-between; padding:1rem 1.6rem; background:#0b1220; border-top:1px solid rgba(130,175,255,.15); }}
  button {{ padding:.6rem 1.2rem; border-radius:10px; border:1px solid rgba(130,175,255,.25); background:#162440; color:#eaf3ff; font-weight:600; cursor:pointer; }}
  button.pri {{ background:linear-gradient(90deg,{a1},{a2}); color:#04101a; border-color:transparent; }}
  .status {{ font-family:ui-monospace,monospace; font-size:.82rem; color:{a1}; margin-top:.8rem; }}
</style>
</head>
<body>
<div class="win">
  <div class="top">
    <strong>Kosmio OS Welcome Assistent • {html.escape(rel['KOSMIO_VERSION'])} „{html.escape(rel['KOSMIO_CODENAME'])}“</strong>
    <div class="dots" id="dots"></div>
  </div>
  <div class="body">
    <section class="pane active" id="p0">
      <div class="hero">
        <img src="{html.escape(animal_rel)}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
        <div>
          <h1>Willkommen bei {html.escape(rel['KOSMIO_NAME'])}!</h1>
          <p style="color:#9cb3d1;margin:.35rem 0 0">Arch Mainline • COSMIC Wayland • Btrfs A/B + LUKS2/TPM2 • Copyright &copy; 2026 Thomas Müller (itm)</p>
        </div>
      </div>
      <div class="cards">
        <div class="card"><strong>Grafik &amp; Funk</strong><p style="color:#9cb3d1;font-size:.86rem">NVIDIA/Intel/AMD, Wi-Fi n–be, BT 5.x (LDAC/aptX/LC3) &amp; 4G/5G WWAN bereit.</p></div>
        <div class="card"><strong>Standard-Apps</strong><p style="color:#9cb3d1;font-size:.86rem">Vivaldi (Browser) &amp; MailCraft (E-Mail) vorkonfiguriert.</p></div>
        <div class="card"><strong>Jederzeit startbar</strong><p style="color:#9cb3d1;font-size:.86rem">Über das Startmenü neben dem Kosmio Control Center (KCC) wieder aufrufbar.</p></div>
      </div>
    </section>

    <section class="pane" id="p1">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:1rem">
        <div><h1>Dein Desktop-Stil ({len(themes)} Themes)</h1><p style="color:#9cb3d1;margin:.25rem 0 0">Wähle ein Oberflächen-Theme inkl. 4K/21:9-Hintergrund im Light oder Dark Mode:</p></div>
        <div><button onclick="setMode('dark')">Dark</button> <button onclick="setMode('light')">Light</button></div>
      </div>
      <div class="t-grid" id="tgrid"></div>
      <div class="status" id="themeStatus">Ausgewählt: macOS / Mac OS X (DARK)</div>
    </section>

    <section class="pane" id="p2">
      <h1>Sicherheit, Privacy &amp; Btrfs-Zeitreise</h1>
      <div class="cards">
        <div class="card"><strong>Firewall (firewalld)</strong><p style="color:#9cb3d1;font-size:.86rem">Standard-Zone „public“ aktiv; 1-Klick-Wechsel im KCC.</p><button onclick="setMsg('kosmio-privacy zone home')">Zone: Home</button></div>
        <div class="card"><strong>DNS-over-TLS</strong><p style="color:#9cb3d1;font-size:.86rem">Verschlüsselte DNS-Anfragen via Quad9 oder Mullvad Adblock.</p><button class="pri" onclick="setMsg('kosmio-privacy dns quad9')">Quad9 aktivieren</button></div>
        <div class="card"><strong>Btrfs-Zeitreise</strong><p style="color:#9cb3d1;font-size:.86rem">Ersten Read-Only-Snapshot direkt nach Einrichtung anlegen.</p><button onclick="setMsg('kosmio-timemachine create --desc First-Boot')">Snapshot erstellen</button></div>
      </div>
      <div class="status" id="privStatus">Bereit.</div>
    </section>

    <section class="pane" id="p3">
      <h1>6 OS-Welten &amp; Studio vereint</h1>
      <div class="cards">
        <div class="card"><strong>Android (Waydroid)</strong><p style="color:#9cb3d1;font-size:.85rem">Offline-LineageOS-GAPPS-Images im Multi-Window-Modus.</p></div>
        <div class="card"><strong>macOS &amp; Classic Mac OS 9</strong><p style="color:#9cb3d1;font-size:.85rem">Darling, KVM/QEMU sowie PowerPC Mac99 &amp; 68k Quadra 800.</p></div>
        <div class="card"><strong>Windows, DOSBox &amp; iOS/iDroid</strong><p style="color:#9cb3d1;font-size:.85rem">Wine-Staging/VKD3D/Proton, DOSBox/ScummVM &amp; experimentelle ARM64-QEMU-VM.</p></div>
      </div>
    </section>

    <section class="pane" id="p4" style="text-align:center;padding-top:1.8rem">
      <img src="{html.escape(animal_rel)}" style="width:110px;height:110px;border-radius:18px;background:#000;border:2px solid {a1}" alt="{html.escape(rel['KOSMIO_CODENAME'])}">
      <h1 style="margin-top:.8rem">Alles startklar!</h1>
      <p style="color:#9cb3d1">Öffne jetzt das <strong>Kosmio Control Center (KCC)</strong> oder starte direkt auf deinem COSMIC-Desktop.</p>
      <label style="display:inline-flex;align-items:center;gap:.5rem;color:#9cb3d1;margin:.8rem 0"><input type="checkbox" checked> Beim nächsten Start automatisch anzeigen</label><br>
      <a href="control-center-preview.html" style="text-decoration:none"><button class="pri">Kosmio Control Center (KCC) öffnen</button></a>
    </section>
  </div>
  <div class="foot">
    <button id="bPrev" onclick="go(step-1)">Zurück</button>
    <span style="color:#8ca4c4;font-size:.85rem" id="lblStep">Schritt 1 von 5</span>
    <button class="pri" id="bNext" onclick="go(step+1)">Weiter</button>
  </div>
</div>
<script>
const themes = {themes_json};
let step = 0, mode = 'dark', selTheme = 'macos-x';
function setMode(m) {{ mode = m; renderThemes(); }}
function setMsg(cmd) {{ document.getElementById('privStatus').textContent = '[Ausgeführt] $ ' + cmd; }}
function renderThemes() {{
  document.getElementById('tgrid').innerHTML = themes.map(t => `
    <div class="t-item ${{t.id === selTheme ? 'sel' : ''}}" onclick="selTheme='${{t.id}}'; renderThemes(); document.getElementById('themeStatus').textContent='Ausgewählt: ${{t.name}} ('+mode.toUpperCase()+') → kosmio-theme apply ${{t.id}} --mode '+mode;">
      <img src="../wallpapers/themes/${{t.id}}/${{mode}}/kosmio-${{t.id}}-${{mode}}-3840x2160.jpg" alt="${{t.name}}">
      <div>${{t.name}}</div>
    </div>`).join('');
}}
function go(n) {{
  step = Math.max(0, Math.min(4, n));
  for (let i = 0; i < 5; i++) document.getElementById('p'+i).classList.toggle('active', i === step);
  document.getElementById('dots').innerHTML = [0,1,2,3,4].map(i => `<span class="dot ${{i===step?'active':''}}"></span>`).join('');
  document.getElementById('lblStep').textContent = `Schritt ${{step+1}} von 5`;
  document.getElementById('bPrev').style.visibility = step === 0 ? 'hidden' : 'visible';
  document.getElementById('bNext').style.visibility = step === 4 ? 'hidden' : 'visible';
}}
renderThemes();
go(0);
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    print(f"[Welcome] Interaktive HTML-Vorschau erstellt: {out_path}")
    return 0


def run_gtk4_gui(paths: dict[str, Path], rel: dict[str, str], themes: list[dict[str, Any]]) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioWelcomeApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Welcome")
            self.step = 0
            self.mode = "dark"
            self.status_lbl: Any = None

        def _run_action_async(self, cmd: list[str], label: str) -> None:
            if self.status_lbl is not None:
                self.status_lbl.set_label(f"[Läuft] {label}...")

            def worker() -> None:
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                    msg = (proc.stdout or proc.stderr or "").strip().splitlines()
                    tail = msg[-1] if msg else f"Exit-Code {proc.returncode}"
                    prefix = "[OK]" if proc.returncode == 0 else "[Hinweis]"
                    GLib.idle_add(self.status_lbl.set_label, f"{prefix} {label}: {tail}")
                except Exception as exc:
                    GLib.idle_add(self.status_lbl.set_label, f"[Fehler] {label}: {exc}")

            threading.Thread(target=worker, daemon=True).start()

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(f"Willkommen bei {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']}")
            win.set_default_size(860, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Welcome Assistent", subtitle=f"{rel['KOSMIO_VERSION']} „{rel['KOSMIO_CODENAME']}“"))
            toolbar.add_top_bar(header)

            self.stack = Gtk.Stack()
            self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
            self.stack.set_vexpand(True)

            # Page 0: Welcome
            p0 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=24, margin_bottom=20, margin_start=28, margin_end=28)
            af = paths["animals"] / rel["KOSMIO_ASSET"]
            if af.exists():
                pic = Gtk.Picture.new_for_filename(str(af))
                pic.set_size_request(120, 120)
                pic.set_halign(Gtk.Align.CENTER)
                p0.append(pic)
            h0 = Gtk.Label(label=f"Willkommen bei {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} („{rel['KOSMIO_CODENAME']}“)")
            h0.add_css_class("title-1")
            p0.append(h0)
            p0.append(Gtk.Label(label="Arch Mainline • COSMIC Wayland • Btrfs A/B + LUKS2/TPM2 • Copyright © 2026 Thomas Müller (itm)", wrap=True))
            p0.append(Gtk.Label(label="Dieser Assistent lässt sich jederzeit über das Startmenü neben dem Kosmio Control Center (KCC) wieder starten.", wrap=True))
            self.stack.add_named(p0, "s0")

            # Page 1: Theme selector
            p1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=16, margin_bottom=16, margin_start=24, margin_end=24)
            sw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            t1 = Gtk.Label(label=f"Oberflächen-Theme wählen ({len(themes)} OS-Stile)", xalign=0)
            t1.add_css_class("title-2")
            t1.set_hexpand(True)
            sw_lbl = Gtk.Label(label="Dark Mode")
            sw = Gtk.Switch(active=True)
            sw.connect("notify::active", lambda s, _p: (setattr(self, "mode", "dark" if s.get_active() else "light"), sw_lbl.set_label("Dark Mode" if self.mode == "dark" else "Light Mode")))
            sw_row.append(t1); sw_row.append(sw_lbl); sw_row.append(sw)
            p1.append(sw_row)
            grp = Adw.PreferencesGroup(title=html.escape("1-Klick Theme & Wallpaper", quote=False))
            for th in themes:
                r = Adw.ActionRow(
                    title=html.escape(str(th["name"]), quote=False),
                    subtitle=html.escape(str(th["layout"]), quote=False),
                )
                b = Gtk.Button(label="Anwenden")
                b.set_valign(Gtk.Align.CENTER)
                b.connect("clicked", lambda _b, tid=th["id"], tname=th["name"]: self._run_action_async(["kosmio-theme", "apply", tid, "--mode", self.mode], f"Theme {tname} ({self.mode})"))
                r.add_suffix(b)
                grp.add(r)
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(grp)
            p1.append(sc)
            self.stack.add_named(p1, "s1")

            # Page 2: Privacy & TimeMachine
            p2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=20, margin_bottom=20, margin_start=24, margin_end=24)
            g2 = Adw.PreferencesGroup(title=html.escape("Sicherheit, Privacy & Btrfs-Zeitreise", quote=False))
            for title, sub, cmd in [
                ("Quad9 DNS-over-TLS aktivieren", "Verschlüsselte DNS-Anfragen mit Malware-Schutz", ["kosmio-privacy", "dns", "quad9"]),
                ("WLAN MAC-Randomisierung aktivieren", "Schützt deine Hardware-Adresse in öffentlichen WLANs", ["kosmio-privacy", "mac-random", "on"]),
                ("Ersten Btrfs-Zeitreise-Snapshot anlegen", "Legt einen sicheren Ausgangspunkt in @snapshots an", ["kosmio-timemachine", "create", "--desc", "First-Boot"]),
                ("UEFI Secure Boot & DKMS MOK-Status prüfen", "Prüft MOK-Schlüssel & DKMS-Signierung für NVIDIA/v4l2loopback", ["kosmio-secureboot", "check-mok"]),
                ("Studio Virtual Audio Cables anlegen", "Erstellt PipeWire Kabel A (OBS/Discord) & B (Game/Browser)", ["kosmio-audio-cable", "presets"]),
            ]:
                row = Adw.ActionRow(title=html.escape(title, quote=False), subtitle=html.escape(sub, quote=False))
                btn = Gtk.Button(label="Starten")
                btn.set_valign(Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, c=cmd, t=title: self._run_action_async(c, t))
                row.add_suffix(btn)
                g2.add(row)
            p2.append(g2)
            self.stack.add_named(p2, "s2")

            # Page 3: Subsystems
            p3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=20, margin_bottom=20, margin_start=24, margin_end=24)
            g3 = Adw.PreferencesGroup(title=html.escape("Multi-OS Subsysteme & Studio-Tools direkt einrichten", quote=False))
            for title, sub, cmd in [
                ("Nachlade-Assistent: Vivaldi, Discord, Steam, Docker Desktop & Suiten", "Lädt nicht in der Slim-ISO enthaltene EULA-Apps & Suiten per 1-Klick nach und konfiguriert sie fertig", ["kosmio-first-run", "--gui"]),
                ("Android-Subsystem (Waydroid) prüfen", "Zeigt Status von Waydroid & LineageOS GAPPS", ["kosmio-subsystem", "android", "status"]),
                ("Windows-Subsystem (Wine/VKD3D) initialisieren", "Erstellt das 64-Bit Wine-Staging + DirectX-12-Prefix", ["kosmio-subsystem", "windows", "init"]),
                ("OBS Hardware-AV1 & New NVENC konfigurieren", "Erkennt GPU & HDMI Capture Karte und aktiviert OBS-Profil", ["kosmio-obs-setup", "configure-obs", "--encoder", "auto"]),
            ]:
                row = Adw.ActionRow(title=html.escape(title, quote=False), subtitle=html.escape(sub, quote=False))
                btn = Gtk.Button(label="Ausführen")
                btn.set_valign(Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, c=cmd, t=title: self._run_action_async(c, t))
                row.add_suffix(btn)
                g3.add(row)
            p3.append(g3)
            self.stack.add_named(p3, "s3")

            # Page 4: Finish & KCC
            p4 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=24, margin_bottom=20, margin_start=28, margin_end=28)
            h4 = Gtk.Label(label="Alles startklar — Kosmio Control Center (KCC)")
            h4.add_css_class("title-2")
            p4.append(h4)
            p4.append(Gtk.Label(label="Alle 6 OS-Welten, Virtual Audio Cables, ReFS/NTFS/VeraCrypt, Bitwarden, WireGuard & A/B-Upgrades stehen im KCC bereit.", wrap=True))
            kcc_btn = Gtk.Button(label="Kosmio Control Center (KCC) öffnen")
            kcc_btn.add_css_class("suggested-action")
            kcc_btn.set_halign(Gtk.Align.CENTER)
            kcc_btn.connect("clicked", lambda _b: subprocess.Popen([shutil.which("kosmio-control-root") or "kosmio-control"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
            p4.append(kcc_btn)
            chk_auto = Gtk.CheckButton(label="Beim nächsten Desktop-Login wieder automatisch starten", active=not DISMISS_MARKER.exists())

            def on_auto_toggled(cb: Any) -> None:
                if cb.get_active():
                    DISMISS_MARKER.unlink(missing_ok=True)
                else:
                    DISMISS_MARKER.parent.mkdir(parents=True, exist_ok=True)
                    DISMISS_MARKER.write_text("dismissed\n", encoding="utf-8")

            chk_auto.connect("toggled", on_auto_toggled)
            p4.append(chk_auto)
            self.stack.add_named(p4, "s4")

            self.status_lbl = Gtk.Label(label="Bereit — wähle eine Aktion oder klicke auf Weiter.", xalign=0, wrap=True, margin_start=18, margin_end=18)
            self.status_lbl.add_css_class("dim-label")

            foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10, margin_top=8, margin_bottom=12, margin_start=18, margin_end=18)
            btn_prev = Gtk.Button(label="Zurück")
            lbl_step = Gtk.Label(label="Schritt 1 von 5", hexpand=True)
            btn_next = Gtk.Button(label="Weiter")
            btn_next.add_css_class("suggested-action")

            def go(idx: int) -> None:
                self.step = max(0, min(4, idx))
                self.stack.set_visible_child_name(f"s{self.step}")
                lbl_step.set_label(f"Schritt {self.step + 1} von 5")
                btn_prev.set_sensitive(self.step > 0)
                btn_next.set_label("Fertig" if self.step == 4 else "Weiter")

            btn_prev.connect("clicked", lambda _b: go(self.step - 1))
            btn_next.connect("clicked", lambda _b: win.close() if self.step == 4 else go(self.step + 1))
            foot.append(btn_prev); foot.append(lbl_step); foot.append(btn_next)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            outer.append(self.stack)
            outer.append(self.status_lbl)
            outer.append(foot)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            go(0)
            win.present()

    return int(KosmioWelcomeApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-welcome", description="Kosmio OS First-Launch & Welcome Assistent")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Pfad")
    parser.add_argument("--autostart", action="store_true", help="Autostart-Modus (überspringt Start, wenn abgeschaltet)")
    parser.add_argument("--cli", action="store_true", help="Kompakte CLI-Zusammenfassung")
    parser.add_argument("--export-preview", type=Path, default=None, help="Interaktive HTML-Vorschau schreiben")
    args = parser.parse_args(argv)

    if args.autostart and (DISMISS_MARKER.exists() or Path("/run/archiso").exists()):
        return 0

    paths = resolve_paths(args.repo_root)
    rel = load_release(paths["release"])
    themes = load_themes(paths["themes_catalog"])

    if args.export_preview:
        return export_html_preview(rel, themes, args.export_preview)

    if args.cli or (not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")):
        print(f"=== Kosmio OS Welcome Assistent — {rel['KOSMIO_NAME']} {rel['KOSMIO_VERSION']} „{rel['KOSMIO_CODENAME']}“ ===")
        print("Copyright © 2026 Thomas Müller (itm)")
        print(f"Verfügbare Themes: {len(themes)} (Light & Dark) | KCC-Start: kosmio-control | Startmenü: jederzeit wieder startbar")
        return 0

    try:
        return run_gtk4_gui(paths, rel, themes)
    except Exception as exc:
        print(f"[Welcome] GTK4 nicht verfügbar ({exc}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

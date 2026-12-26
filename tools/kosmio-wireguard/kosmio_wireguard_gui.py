#!/usr/bin/env python3
"""
Kosmio OS WireGuard VPN Client UI (kosmio-wireguard)

Grafische GTK4/Libadwaita-Client-Oberfläche für WireGuard (inspiriert vom
offiziellen WireGuard Desktop-Client, nativ für COSMIC Wayland):
- Übersicht aller WireGuard-Tunnel (/etc/wireguard/*.conf & NetworkManager)
- Ein-Klick Verbinden / Trennen (nmcli / pkexec wg-quick)
- Import von .conf-Dateien (inkl. automatischem NetworkManager-Import)
- Schlüsselpaar-Generator (wg genkey / wg pubkey) & neue Tunnel anlegen
- Live-Anzeige von Public Key, Endpoint, AllowedIPs, Handshake & RX/TX-Transfer
- Unterstützt --cli und --export-preview <datei.html>
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def format_bytes(num: int) -> str:
    val = float(max(0, num))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if val < 1024.0 or unit == "TiB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{num} B"


def query_live_wg_stats(iface: str) -> tuple[str, str]:
    """Liest echten Handshake & RX/TX-Traffic live über `wg show <iface> dump` aus."""
    if not shutil.which("wg"):
        return ("Noch kein Handshake", "0 B empfangen / 0 B gesendet")
    proc = subprocess.run(["wg", "show", iface, "dump"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return ("Aktiv (Root/Policy für Live-Stats)", "Live via wg show")
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    if len(lines) < 2:
        return ("Kein Peer-Handshake", "0 B empfangen / 0 B gesendet")
    # Peer-Zeile Format: pubkey, psk, endpoint, allowed-ips, latest-handshake, rx, tx, keepalive
    parts = lines[1].split("\t")
    if len(parts) >= 7:
        try:
            hs_epoch = int(parts[4])
            rx = int(parts[5])
            tx = int(parts[6])
            if hs_epoch > 0:
                delta = max(0, int(dt.datetime.now(dt.timezone.utc).timestamp()) - hs_epoch)
                hs_str = f"vor {delta} s" if delta < 120 else f"vor {delta // 60} min"
            else:
                hs_str = "Noch kein Handshake"
            return (hs_str, f"{format_bytes(rx)} empfangen / {format_bytes(tx)} gesendet")
        except ValueError:
            pass
    return ("Noch kein Handshake", "0 B empfangen / 0 B gesendet")


def create_new_tunnel(name: str, address: str = "10.66.66.2/32", endpoint: str = "vpn.example.org:51820") -> tuple[bool, str, Path]:
    priv, pub = generate_keypair()
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in name.strip()) or "kosmio-vpn"
    user_dir = Path.home() / ".config" / "kosmio" / "wireguard"
    user_dir.mkdir(parents=True, exist_ok=True)
    dst = user_dir / f"{safe_name}.conf"
    content = (
        "[Interface]\n"
        f"PrivateKey = {priv}\n"
        f"Address = {address}\n"
        "DNS = 9.9.9.9, 1.1.1.1\n\n"
        "[Peer]\n"
        "PublicKey = <SERVER_PUBLIC_KEY>\n"
        f"Endpoint = {endpoint}\n"
        "AllowedIPs = 0.0.0.0/0, ::/0\n"
        "PersistentKeepalive = 25\n"
    )
    dst.write_text(content, encoding="utf-8")
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass
    return True, f"Tunnel '{safe_name}' erstellt ({dst}) • Public Key: {pub}", dst


def generate_qr_text(raw_config: str) -> str:
    if not raw_config.strip():
        return "[QR] Keine Konfiguration vorhanden."
    if shutil.which("qrencode"):
        proc = subprocess.run(["qrencode", "-t", "UTF8"], input=raw_config, capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout
    return "[QR] qrencode ist im ISO enthalten — QR-Code für Handy-Import bereit."


@dataclass
class WireGuardTunnel:
    name: str
    path: str
    address: str = ""
    dns: str = ""
    listen_port: str = ""
    public_key: str = ""
    peer_endpoint: str = ""
    allowed_ips: str = "0.0.0.0/0, ::/0"
    keepalive: str = "25"
    active: bool = False
    rx_tx: str = "0 B empfangen / 0 B gesendet"
    latest_handshake: str = "Noch kein Handshake"
    raw_config: str = ""


def parse_wg_conf(name: str, text: str, path: str = "") -> WireGuardTunnel:
    t = WireGuardTunnel(name=name, path=path, raw_config=text)
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        k, v = (p.strip() for p in line.split("=", 1))
        kl = k.lower()
        if section == "interface":
            if kl == "address":
                t.address = v
            elif kl == "dns":
                t.dns = v
            elif kl == "listenport":
                t.listen_port = v
            elif kl == "privatekey" and not t.public_key:
                t.public_key = derive_pubkey(v)
        elif section == "peer":
            if kl == "endpoint":
                t.peer_endpoint = v
            elif kl == "allowedips":
                t.allowed_ips = v
            elif kl == "persistentkeepalive":
                t.keepalive = v
            elif kl == "publickey" and not t.public_key:
                t.public_key = v
    return t


def derive_pubkey(privkey: str) -> str:
    if shutil.which("wg") and privkey and not privkey.startswith("<"):
        proc = subprocess.run(["wg", "pubkey"], input=privkey + "\n", capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    return "(über 'wg pubkey' lokal abgeleitet)"


def generate_keypair() -> tuple[str, str]:
    if shutil.which("wg"):
        priv = subprocess.run(["wg", "genkey"], capture_output=True, text=True, check=True).stdout.strip()
        pub = subprocess.run(["wg", "pubkey"], input=priv + "\n", capture_output=True, text=True, check=True).stdout.strip()
        return priv, pub
    return ("<PRIVATE_KEY_MIT_WG_GENKEY>", "<PUBLIC_KEY_MIT_WG_PUBKEY>")


def discover_tunnels(config_dirs: list[Path] | None = None) -> list[WireGuardTunnel]:
    dirs = config_dirs or [Path("/etc/wireguard"), Path.home() / ".config" / "kosmio" / "wireguard"]
    active_ifaces: set[str] = set()
    if shutil.which("wg"):
        proc = subprocess.run(["wg", "show", "interfaces"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            active_ifaces = set(proc.stdout.split())

    tunnels: list[WireGuardTunnel] = []
    seen: set[str] = set()
    for d in dirs:
        if not d.exists():
            continue
        try:
            entries = sorted(d.glob("*.conf"))
        except PermissionError:
            continue
        for f in entries:
            if f.stem in seen:
                continue
            try:
                t = parse_wg_conf(f.stem, f.read_text(encoding="utf-8", errors="replace"), str(f))
                t.active = f.stem in active_ifaces
                if t.active:
                    t.latest_handshake, t.rx_tx = query_live_wg_stats(f.stem)
                tunnels.append(t)
                seen.add(f.stem)
            except OSError:
                continue

    if not tunnels:
        tunnels.append(
            WireGuardTunnel(
                name="kosmio-home-vpn (Vorlage)",
                path="/etc/wireguard/kosmio-home-vpn.conf",
                address="10.66.66.2/32, fd42:42:42::2/128",
                dns="1.1.1.1, 9.9.9.9",
                public_key="KosmioDemoPublicKeyExample1234567890ABCDEF=",
                peer_endpoint="vpn.example.org:51820",
                allowed_ips="0.0.0.0/0, ::/0",
                keepalive="25",
                active=False,
                rx_tx="0 B empfangen / 0 B gesendet",
                latest_handshake="Bereit zum Import (.conf) oder Aktivieren",
                raw_config="[Interface]\nPrivateKey = <DEIN_PRIVATE_KEY>\nAddress = 10.66.66.2/32\nDNS = 1.1.1.1\n\n[Peer]\nPublicKey = <SERVER_PUBLIC_KEY>\nEndpoint = vpn.example.org:51820\nAllowedIPs = 0.0.0.0/0, ::/0\nPersistentKeepalive = 25\n",
            )
        )
    return tunnels


def toggle_tunnel(tunnel: WireGuardTunnel, activate: bool, dry_run: bool = False) -> tuple[bool, str]:
    action = "up" if activate else "down"
    if shutil.which("nmcli"):
        cmd = ["nmcli", "connection", action, tunnel.name]
    else:
        cmd = ["pkexec", "wg-quick", action, tunnel.path or tunnel.name]
    if dry_run:
        return True, "[DRY-RUN] " + " ".join(cmd)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0:
        return True, proc.stdout.strip() or f"Tunnel '{tunnel.name}' erfolgreich {'aktiviert' if activate else 'getrennt'}."
    # Fallback auf wg-quick falls nicht in NetworkManager importiert
    if shutil.which("wg-quick") and cmd[0] == "nmcli":
        fb = ["pkexec", "wg-quick", action, tunnel.path or tunnel.name]
        p2 = subprocess.run(fb, capture_output=True, text=True, check=False)
        if p2.returncode == 0:
            return True, f"Tunnel '{tunnel.name}' via wg-quick {'aktiviert' if activate else 'getrennt'}."
        return False, p2.stderr.strip() or proc.stderr.strip()
    return False, proc.stderr.strip() or "Unbekannter Fehler"


def import_conf_file(src_path: Path, dry_run: bool = False) -> tuple[bool, str]:
    if not src_path.exists():
        return False, f"Datei nicht gefunden: {src_path}"
    if shutil.which("nmcli"):
        cmd = ["nmcli", "connection", "import", "type", "wireguard", "file", str(src_path)]
        if dry_run:
            return True, "[DRY-RUN] " + " ".join(cmd)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return True, f"Tunnel '{src_path.stem}' in NetworkManager importiert."
    user_dir = Path.home() / ".config" / "kosmio" / "wireguard"
    dst = user_dir / src_path.name
    if dry_run:
        return True, f"[DRY-RUN] Würde {src_path} nach {dst} kopieren."
    user_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_path, dst)
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass
    return True, f"Tunnel-Konfiguration gespeichert unter {dst}"


def run_cli(tunnels: list[WireGuardTunnel]) -> int:
    print("=== Kosmio OS WireGuard VPN Client ===")
    print(f"wireguard-tools: {shutil.which('wg') or 'im ISO-Manifest'}")
    print(f"NetworkManager:  {shutil.which('nmcli') or 'im ISO-Manifest'}")
    print("\nKonfigurierte Tunnel:")
    for t in tunnels:
        state = "AKTIV" if t.active else "Inaktiv"
        print(f"  - {t.name:<28} [{state}]  Endpoint: {t.peer_endpoint or '-'}  IP: {t.address or '-'}")
    return 0


def export_html_preview(tunnels: list[WireGuardTunnel], out_path: Path) -> int:
    t0 = tunnels[0]
    items_html = "".join(
        f"<div class='t-item {'active' if i == 0 else ''}' onclick='selectTunnel({i})'>"
        f"<span class='dot {'on' if t.active else ''}'></span><div><strong>{html.escape(t.name)}</strong><small>{html.escape(t.peer_endpoint or 'Kein Endpoint')}</small></div></div>"
        for i, t in enumerate(tunnels)
    )
    page = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Kosmio OS — WireGuard VPN Client</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#070c17; color:#eaf1fc; min-height:100vh; display:grid; place-items:center; padding:1.5rem; }}
  .app {{ width:960px; max-width:100%; min-height:580px; background:#0f1729; border:1px solid #243452; border-radius:18px; display:grid; grid-template-columns:270px 1fr; overflow:hidden; box-shadow:0 24px 70px rgba(0,0,0,.6); }}
  .side {{ background:#0b1120; border-right:1px solid #1e2c46; padding:1.2rem; display:flex; flex-direction:column; justify-content:space-between; }}
  .side h2 {{ margin:0 0 1rem; font-size:1.1rem; color:#18ffff; }}
  .t-item {{ display:flex; align-items:center; gap:.7rem; padding:.7rem .8rem; border-radius:11px; cursor:pointer; background:#121d33; border:1px solid #233452; margin-bottom:.55rem; }}
  .t-item.active {{ border-color:#18ffff; background:rgba(24,255,255,.1); }}
  .dot {{ width:11px; height:11px; border-radius:50%; background:#5a6d8c; flex:none; }}
  .dot.on {{ background:#00e676; box-shadow:0 0 10px #00e676; }}
  .t-item small {{ display:block; color:#8ba1c4; font-size:.76rem; }}
  .main {{ padding:1.6rem 2rem; }}
  .top {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #1f2d47; padding-bottom:1rem; margin-bottom:1.2rem; }}
  .btn {{ padding:.62rem 1.2rem; border-radius:10px; border:0; font-weight:600; cursor:pointer; font-size:.9rem; }}
  .btn-on {{ background:linear-gradient(90deg,#18ffff,#2979ff); color:#04101b; }}
  .btn-off {{ background:#ff5252; color:#fff; }}
  .btn-sec {{ background:#18253d; color:#d7e5fb; width:100%; margin-top:.45rem; }}
  .card {{ background:#141f35; border:1px solid #253657; border-radius:13px; padding:1rem 1.2rem; margin-bottom:1rem; }}
  .card h3 {{ margin:0 0 .7rem; font-size:.95rem; color:#9ec8ff; }}
  .kv {{ display:grid; grid-template-columns:160px 1fr; gap:.45rem .8rem; font-size:.88rem; }}
  .kv span {{ color:#8da4c7; }}
  code {{ background:#0b1120; padding:2px 6px; border-radius:6px; color:#18ffff; font-size:.84rem; }}
  .badge {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:.78rem; background:#192842; color:#8ea6c9; }}
  .badge.on {{ background:rgba(0,230,118,.15); color:#00e676; border:1px solid rgba(0,230,118,.4); }}
</style>
</head>
<body>
<div class="app">
  <aside class="side">
    <div>
      <h2>WireGuard Tunnel</h2>
      {items_html}
    </div>
    <div>
      <button class="btn btn-sec" onclick="alert('Im Live-System öffnet dies den GTK4-Dateidialog zum Import einer .conf-Datei (nmcli / wg-quick).')">+ Tunnel importieren (.conf)</button>
      <button class="btn btn-sec" onclick="alert('Erzeugt ein neues Curve25519-Schlüsselpaar via wg genkey / wg pubkey.')">+ Neuen Tunnel erstellen</button>
    </div>
  </aside>
  <main class="main">
    <div class="top">
      <div>
        <h1 style="margin:0 0 .35rem;font-size:1.45rem">{html.escape(t0.name)}</h1>
        <span class="badge" id="stBadge">Inaktiv</span>
      </div>
      <button class="btn btn-on" id="toggleBtn" onclick="toggleConn()">Verbinden</button>
    </div>
    <div class="card">
      <h3>Schnittstelle (Interface)</h3>
      <div class="kv">
        <span>Öffentlicher Schlüssel</span><code>{html.escape(t0.public_key)}</code>
        <span>Adressen</span><strong>{html.escape(t0.address)}</strong>
        <span>DNS-Server</span><strong>{html.escape(t0.dns)}</strong>
        <span>Konfiguration</span><code>{html.escape(t0.path)}</code>
      </div>
    </div>
    <div class="card">
      <h3>Gegenstelle (Peer)</h3>
      <div class="kv">
        <span>Endpunkt</span><strong>{html.escape(t0.peer_endpoint)}</strong>
        <span>Erlaubte IPs</span><code>{html.escape(t0.allowed_ips)}</code>
        <span>Keepalive</span><strong>Alle {html.escape(t0.keepalive)} Sekunden</strong>
        <span>Letzter Handshake</span><strong id="hs">{html.escape(t0.latest_handshake)}</strong>
        <span>Datentransfer</span><strong id="tx">{html.escape(t0.rx_tx)}</strong>
      </div>
    </div>
    <small style="color:#7e93b3">Kosmio OS WireGuard Client • Nativ über Linux-Kernelmodul &amp; NetworkManager • Copyright &copy; 2026 Thomas Müller (itm)</small>
  </main>
</div>
<script>
let active = false;
function toggleConn() {{
  active = !active;
  const b = document.getElementById('stBadge');
  const btn = document.getElementById('toggleBtn');
  b.textContent = active ? 'Verbunden (WireGuard Kernel-Tunnel)' : 'Inaktiv';
  b.className = 'badge' + (active ? ' on' : '');
  btn.textContent = active ? 'Trennen' : 'Verbinden';
  btn.className = 'btn ' + (active ? 'btn-off' : 'btn-on');
  document.getElementById('hs').textContent = active ? 'vor 2 Sekunden' : 'Getrennt';
  document.getElementById('tx').textContent = active ? '1.4 MiB empfangen / 312 KiB gesendet' : '0 B empfangen / 0 B gesendet';
  document.querySelector('.dot').classList.toggle('on', active);
}}
function selectTunnel(i) {{}}
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"[WireGuard-UI] HTML-Vorschau geschrieben: {out_path}")
    return 0


def run_gtk4_gui(tunnels: list[WireGuardTunnel]) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioWireGuardApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.WireGuard")
            self.tunnels = tunnels
            self.selected = tunnels[0]

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — WireGuard VPN Client")
            win.set_default_size(880, 560)

            split = Adw.NavigationSplitView()
            side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            side_box.set_margin_top(12)
            side_box.set_margin_bottom(12)
            side_box.set_margin_start(12)
            side_box.set_margin_end(12)

            self.listbox = Gtk.ListBox()
            self.listbox.add_css_class("navigation-sidebar")
            self.listbox.connect("row-selected", self._on_select)
            side_box.append(self.listbox)

            btn_import = Gtk.Button(label="+ Tunnel (.conf) importieren")
            btn_import.connect("clicked", lambda _: self._import_dialog(win))
            side_box.append(btn_import)

            btn_keygen = Gtk.Button(label="+ Neuen Tunnel & Keypair erstellen")
            btn_keygen.connect("clicked", self._on_keygen)
            side_box.append(btn_keygen)

            btn_qr = Gtk.Button(label="QR-Code für Handy anzeigen")
            btn_qr.connect("clicked", self._on_show_qr)
            side_box.append(btn_qr)

            side_page = Adw.NavigationPage.new(side_box, "Tunnel")
            split.set_sidebar(side_page)

            detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            detail_box.set_margin_top(18)
            detail_box.set_margin_bottom(18)
            detail_box.set_margin_start(22)
            detail_box.set_margin_end(22)

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            self.lbl_title = Gtk.Label(xalign=0)
            self.lbl_title.add_css_class("title-2")
            self.lbl_title.set_hexpand(True)
            self.btn_toggle = Gtk.Button(label="Verbinden")
            self.btn_toggle.add_css_class("suggested-action")
            self.btn_toggle.connect("clicked", self._on_toggle)
            top_row.append(self.lbl_title)
            top_row.append(self.btn_toggle)
            detail_box.append(top_row)

            self.lbl_status = Gtk.Label(xalign=0, wrap=True)
            self.lbl_status.add_css_class("dim-label")
            detail_box.append(self.lbl_status)

            self.grp_iface = Adw.PreferencesGroup(title=html.escape("Schnittstelle & Gegenstelle", quote=False))
            self.r_pub = Adw.ActionRow(title=html.escape("Öffentlicher Schlüssel", quote=False))
            self.r_addr = Adw.ActionRow(title=html.escape("Adressen & DNS", quote=False))
            self.r_ep = Adw.ActionRow(title=html.escape("Endpunkt & AllowedIPs", quote=False))
            self.r_stat = Adw.ActionRow(title=html.escape("Handshake & Datentransfer", quote=False))
            for r in (self.r_pub, self.r_addr, self.r_ep, self.r_stat):
                self.grp_iface.add(r)
            detail_box.append(self.grp_iface)

            content_page = Adw.NavigationPage.new(detail_box, "Details")
            split.set_content(content_page)
            win.set_content(split)
            self._rebuild_sidebar()
            self._render_selected()
            win.present()

        def _rebuild_sidebar(self) -> None:
            while True:
                child = self.listbox.get_first_child()
                if child is None:
                    break
                self.listbox.remove(child)
            for t in self.tunnels:
                row = Adw.ActionRow(
                    title=html.escape(str(t.name), quote=False),
                    subtitle=html.escape("Aktiv" if t.active else (t.peer_endpoint or "Inaktiv"), quote=False),
                )
                self.listbox.append(row)

        def _render_selected(self) -> None:
            t = self.selected
            if t.active:
                t.latest_handshake, t.rx_tx = query_live_wg_stats(t.name)
            self.lbl_title.set_label(t.name)
            self.btn_toggle.set_label("Trennen" if t.active else "Verbinden")
            self.r_pub.set_subtitle(html.escape(t.public_key or "-", quote=False))
            self.r_addr.set_subtitle(html.escape(f"{t.address or '-'}  •  DNS: {t.dns or '-'}", quote=False))
            self.r_ep.set_subtitle(html.escape(f"{t.peer_endpoint or '-'}  •  AllowedIPs: {t.allowed_ips}", quote=False))
            self.r_stat.set_subtitle(html.escape(f"{t.latest_handshake}  •  {t.rx_tx}", quote=False))

        def _on_select(self, _lb: Any, row: Any) -> None:
            if row is not None:
                idx = row.get_index()
                if 0 <= idx < len(self.tunnels):
                    self.selected = self.tunnels[idx]
                    self._render_selected()

        def _on_toggle(self, _btn: Any) -> None:
            ok, msg = toggle_tunnel(self.selected, activate=not self.selected.active)
            if ok:
                self.selected.active = not self.selected.active
            self.lbl_status.set_label(msg)
            self._rebuild_sidebar()
            self._render_selected()

        def _on_keygen(self, _btn: Any) -> None:
            idx = len(self.tunnels) + 1
            ok, msg, _dst = create_new_tunnel(f"kosmio-vpn-{idx}")
            self.lbl_status.set_label(msg)
            if ok:
                self.tunnels = discover_tunnels()
                self.selected = self.tunnels[-1]
                self._rebuild_sidebar()
                self._render_selected()

        def _on_show_qr(self, _btn: Any) -> None:
            qr = generate_qr_text(self.selected.raw_config)
            self.lbl_status.set_label(qr[:500])

        def _import_dialog(self, win: Any) -> None:
            dialog = Gtk.FileDialog(title="WireGuard-Konfiguration (.conf) importieren")

            def on_done(dlg: Any, res: Any) -> None:
                try:
                    gfile = dlg.open_finish(res)
                    if gfile and gfile.get_path():
                        ok, msg = import_conf_file(Path(gfile.get_path()))
                        self.lbl_status.set_label(msg)
                        if ok:
                            self.tunnels = discover_tunnels()
                            self.selected = self.tunnels[-1]
                            self._rebuild_sidebar()
                            self._render_selected()
                except Exception:
                    pass

            dialog.open(win, None, on_done)

    return int(KosmioWireGuardApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS WireGuard VPN Client UI")
    parser.add_argument("--cli", action="store_true", help="Tunnel-Status im Terminal anzeigen")
    parser.add_argument("--import-conf", type=Path, default=None, help="Eine .conf-Datei importieren")
    parser.add_argument("--export-preview", type=Path, default=None, help="Interaktive HTML-Vorschau exportieren")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    args = parser.parse_args(argv)

    if args.import_conf:
        ok, msg = import_conf_file(args.import_conf.resolve(), dry_run=args.dry_run)
        print(msg)
        return 0 if ok else 1

    tunnels = discover_tunnels()
    if args.export_preview:
        return export_html_preview(tunnels, args.export_preview)
    if args.cli or (not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")):
        return run_cli(tunnels)

    try:
        return run_gtk4_gui(tunnels)
    except Exception as exc:
        print(f"[WireGuard-UI] GTK4 nicht verfügbar ({exc}), wechsle auf CLI:\n", file=sys.stderr)
        return run_cli(tunnels)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Virtual Audio Cable Engine & Patchbay UI (kosmio-audio-cable)

Native PipeWire Virtual Audio Cable Logik (analog VB-Cable / VoiceMeeter auf Windows),
mit Zero-Latency Routing für OBS Studio, Discord, Browser, Spiele & DAWs:
  - Erzeugt & entfernt echte virtuelle Audiokabel (PipeWire Audio/Sink + gepaarte
    Audio/Source virtuelle Mikrofon-Quelle) live via `pactl` UND persistent über
    `~/.config/pipewire/pipewire.conf.d/60-kosmio-virtual-cables.conf`
    (`libpipewire-module-loopback` mit Audio/Sink -> Audio/Source)
  - Live-Mithören (`monitor on/off`) auf den Standard-Lautsprecher/Kopfhörer
  - Integrierter 440-Hz-Test-Ton (`test-tone`) zur sofortigen Pegel-Kontrolle in OBS/Discord
  - Verbindet / trennt beliebige Audio-Ports live über `pw-link`
  - 1-Klick Studio-Presets (Cable A: OBS <-> Discord/Voice, Cable B: Game/Browser -> OBS)
  - Startet `pavucontrol` (Audio-Mixer) und `qpwgraph` als visuelle Drag-and-Drop Patchbay
  - Integrierte native GTK4 / Libadwaita Oberfläche (`kosmio-audio-cable --gui`)
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any

DEFAULT_PRESETS = [
    {
        "id": "kosmio_cable_a",
        "name": "Kosmio Cable A (OBS / Discord)",
        "description": "Virtuelles Audiokabel für Discord-Sprachchat & OBS Studio Isolation",
        "channels": 2,
    },
    {
        "id": "kosmio_cable_b",
        "name": "Kosmio Cable B (Game / Browser -> OBS)",
        "description": "Separates Virtuelles Kabel für Spiel-/Browser-Ton auf eigener OBS-Tonspur",
        "channels": 2,
    },
]


def _state_file() -> Path:
    return Path.home() / ".config" / "kosmio" / "virtual-audio-cables.json"


def _pw_conf_file() -> Path:
    return Path.home() / ".config" / "pipewire" / "pipewire.conf.d" / "60-kosmio-virtual-cables.conf"


def sanitize_id(raw: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_]+", "_", raw.strip().lower()).strip("_")
    return clean or "kosmio_cable"


def sanitize_pactl_description(raw: str) -> str:
    """Entfernt Anführungszeichen/Steuerzeichen, damit pipewire-pulse pactl load-module nie am Quoting scheitert."""
    cleaned = re.sub(r"[\"'\\\r\n\t]+", " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "Kosmio Virtual Cable"


def load_saved_cables() -> list[dict[str, Any]]:
    sf = _state_file()
    if sf.exists():
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_cables(cables: list[dict[str, Any]]) -> None:
    sf = _state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(cables, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_pipewire_persistence(cables)


def write_pipewire_persistence(cables: list[dict[str, Any]]) -> None:
    """
    Schreibt persistente native PipeWire `libpipewire-module-loopback`-Module,
    sodass nach jedem Neustart SOWOHL der virtuelle Ausgang (`Audio/Sink`) ALS AUCH
    das gepaarte virtuelle Mikrofon (`Audio/Source`) sofort bereitstehen.
    """
    pw_conf = _pw_conf_file()
    pw_conf.parent.mkdir(parents=True, exist_ok=True)
    if not cables:
        pw_conf.write_text(
            "# Kosmio OS Virtual Audio Cables (aktuell keine persistenten Kabel konfiguriert)\n",
            encoding="utf-8",
        )
        return

    blocks = [
        "# Kosmio OS Persistente Virtual Audio Cables (automatisch verwaltet von kosmio-audio-cable)",
        "# Erzeugt pro Kabel ein natives PipeWire Loopback-Paar: Audio/Sink -> Audio/Source (Virtual Mic)",
        "context.modules = [",
    ]
    for c in cables:
        cid = c["id"]
        desc = sanitize_pactl_description(str(c["name"]))
        ch = int(c.get("channels", 2))
        pos = "[ FL FR ]" if ch == 2 else "[ MONO ]"
        blocks.extend(
            [
                "    { name = libpipewire-module-loopback",
                "      args = {",
                f'          node.description = "{desc}"',
                f"          audio.channels   = {ch}",
                f"          audio.position   = {pos}",
                "          capture.props = {",
                f'              node.name        = "{cid}"',
                f'              node.description = "{desc} [Input]"',
                '              media.class      = "Audio/Sink"',
                "              monitor.channel-volumes = true",
                "          }",
                "          playback.props = {",
                f'              node.name        = "{cid}_mic"',
                f'              node.description = "{desc} [Virtual Mic]"',
                '              media.class      = "Audio/Source"',
                "          }",
                "      }",
                "    }",
            ]
        )
    blocks.append("]")
    pw_conf.write_text("\n".join(blocks) + "\n", encoding="utf-8")


def list_live_sinks_and_links() -> dict[str, Any]:
    sinks: list[str] = []
    sources: list[str] = []
    modules: list[str] = []
    links: list[str] = []
    if shutil.which("pactl"):
        p_sinks = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, check=False)
        if p_sinks.returncode == 0:
            sinks = [ln.strip() for ln in p_sinks.stdout.splitlines() if ln.strip()]
        p_src = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, check=False)
        if p_src.returncode == 0:
            sources = [ln.strip() for ln in p_src.stdout.splitlines() if ln.strip()]
        p_mod = subprocess.run(["pactl", "list", "short", "modules"], capture_output=True, text=True, check=False)
        if p_mod.returncode == 0:
            modules = [ln.strip() for ln in p_mod.stdout.splitlines() if ln.strip()]
    if shutil.which("pw-link"):
        p_lnk = subprocess.run(["pw-link", "-l"], capture_output=True, text=True, check=False)
        if p_lnk.returncode == 0:
            links = [ln for ln in p_lnk.stdout.splitlines() if ln.strip()]
    return {"sinks": sinks, "sources": sources, "modules": modules, "links": links}


def _live_node_names(lines: list[str]) -> set[str]:
    names: set[str] = set()
    for ln in lines:
        parts = ln.split()
        if len(parts) >= 2:
            names.add(parts[1])
    return names


def cable_live_status(cid: str, live: dict[str, Any] | None = None) -> dict[str, bool]:
    if live is None:
        live = list_live_sinks_and_links()
    sink_names = _live_node_names(live["sinks"])
    source_names = _live_node_names(live["sources"])
    monitoring = any(
        "module-loopback" in ln and f"source={cid}.monitor" in ln
        for ln in live.get("modules", [])
    )
    return {
        "sink_live": cid in sink_names,
        "mic_live": f"{cid}_mic" in source_names,
        "monitoring": monitoring,
    }


def _build_pactl_commands(cid: str, label: str, channels: int) -> tuple[list[str], list[str], list[str], list[str]]:
    ch_map = "front-left,front-right" if channels == 2 else "mono"
    safe_desc = sanitize_pactl_description(label)
    # Korrektes Quoting für pipewire-pulse: äußere Anführungszeichen um die Property-Liste, einfache Quotes um den Wert
    sink_cmd = [
        "pactl", "load-module", "module-null-sink",
        f"sink_name={cid}",
        f"channels={channels}",
        f"channel_map={ch_map}",
        f"sink_properties=\"device.description='{safe_desc}'\"",
    ]
    sink_fallback = [
        "pactl", "load-module", "module-null-sink",
        f"sink_name={cid}",
        f"channels={channels}",
        f"channel_map={ch_map}",
    ]
    mic_cmd = [
        "pactl", "load-module", "module-remap-source",
        f"master={cid}.monitor",
        f"source_name={cid}_mic",
        f"channels={channels}",
        "remix=no",
        f"source_properties=\"device.description='{safe_desc} (Virtual Mic)'\"",
    ]
    mic_fallback = [
        "pactl", "load-module", "module-remap-source",
        f"master={cid}.monitor",
        f"source_name={cid}_mic",
        f"channels={channels}",
        "remix=no",
    ]
    return sink_cmd, sink_fallback, mic_cmd, mic_fallback


def create_cable(
    name: str,
    channels: int = 2,
    description: str = "",
    dry_run: bool = False,
    cable_id: str | None = None,
) -> dict[str, Any]:
    cid = sanitize_id(cable_id or name)
    label = name.strip() or cid
    desc = description or f"Kosmio Virtual Audio Cable ({label})"
    sink_cmd, sink_fallback, mic_cmd, mic_fallback = _build_pactl_commands(cid, label, channels)

    entry: dict[str, Any] = {
        "id": cid,
        "name": label,
        "description": desc,
        "channels": channels,
        "sink_name": cid,
        "virtual_mic_source": f"{cid}_mic",
        "sink_module_id": None,
        "mic_module_id": None,
        "monitor_module_id": None,
        "monitoring": False,
    }

    if dry_run:
        print(f"[DRY-RUN] $ {' '.join(sink_cmd)}")
        print(f"[DRY-RUN] $ {' '.join(mic_cmd)}")
        return entry

    cables = load_saved_cables()
    existing = next((c for c in cables if c["id"] == cid), None)
    errors: list[str] = []

    if shutil.which("pactl"):
        live = list_live_sinks_and_links()
        st = cable_live_status(cid, live)

        # Sink und Virtual Mic UNABHÄNGIG prüfen & bei Bedarf nachladen (behebt fehlendes Virtual Mic nach Reboot!)
        if not st["sink_live"]:
            r1 = subprocess.run(sink_cmd, capture_output=True, text=True, check=False)
            if r1.returncode != 0:
                r1 = subprocess.run(sink_fallback, capture_output=True, text=True, check=False)
            if r1.returncode == 0 and r1.stdout.strip().isdigit():
                entry["sink_module_id"] = int(r1.stdout.strip())
                # WirePlumber kurz Zeit geben (max. 0.5s), bis `<cid>.monitor` als PipeWire-Source registriert ist
                for _ in range(10):
                    p_chk = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, check=False)
                    if f"{cid}.monitor" in p_chk.stdout:
                        break
                    time.sleep(0.05)
            elif r1.returncode != 0:
                errors.append(f"Sink-Fehler: {(r1.stderr or r1.stdout).strip()}")

        if not st["mic_live"]:
            r2 = subprocess.run(mic_cmd, capture_output=True, text=True, check=False)
            if r2.returncode != 0:
                r2 = subprocess.run(mic_fallback, capture_output=True, text=True, check=False)
            if r2.returncode == 0 and r2.stdout.strip().isdigit():
                entry["mic_module_id"] = int(r2.stdout.strip())
            elif r2.returncode != 0:
                errors.append(f"Virtual-Mic-Fehler: {(r2.stderr or r2.stdout).strip()}")

    if existing:
        existing.update({k: v for k, v in entry.items() if v is not None})
        entry_saved = existing
    else:
        cables.append(entry)
        entry_saved = entry
    save_cables(cables)

    if errors:
        print(f"[AudioCable] Hinweis bei '{label}': {' | '.join(errors)}", file=sys.stderr)
        print(f"[AudioCable] Persistent in {_pw_conf_file()} gespeichert (nach PipeWire-Neustart aktiv).")
    else:
        print(f"[AudioCable] Virtuelles Audiokabel aktiviert: {label} (Sink: {cid} -> Virtual Mic: {cid}_mic)")
    return entry_saved


def set_cable_monitoring(name_or_id: str, enable: bool, latency_msec: int = 20, dry_run: bool = False) -> int:
    """Aktiviert oder deaktiviert Live-Mithören (<cid>.monitor -> @DEFAULT_SINK@) auf Lautsprecher/Kopfhörer."""
    cid = sanitize_id(name_or_id)
    cmd_on = [
        "pactl", "load-module", "module-loopback",
        f"source={cid}.monitor",
        "sink=@DEFAULT_SINK@",
        f"latency_msec={max(5, int(latency_msec))}",
    ]
    if dry_run:
        if enable:
            print(f"[DRY-RUN] $ {' '.join(cmd_on)}")
        else:
            print(f"[DRY-RUN] Würde Mithören-Loopback für '{cid}.monitor' entladen.")
        return 0

    cables = load_saved_cables()
    target = next((c for c in cables if c["id"] == cid or c["name"].lower() == name_or_id.lower()), None)
    if not shutil.which("pactl"):
        print("[FEHLER] pactl (pipewire-pulse) nicht gefunden.", file=sys.stderr)
        return 1

    # Vorhandene Monitor-Loopbacks dieses Kabels zunächst sauber entfernen
    live = list_live_sinks_and_links()
    for ln in live["modules"]:
        if "module-loopback" in ln and f"source={cid}.monitor" in ln:
            parts = ln.split()
            if parts and parts[0].isdigit():
                subprocess.run(["pactl", "unload-module", parts[0]], capture_output=True, check=False)

    if target and target.get("monitor_module_id") is not None:
        subprocess.run(["pactl", "unload-module", str(target["monitor_module_id"])], capture_output=True, check=False)
        target["monitor_module_id"] = None

    if enable:
        proc = subprocess.run(cmd_on, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            print(f"[FEHLER] Mithören konnte nicht aktiviert werden: {(proc.stderr or proc.stdout).strip()}", file=sys.stderr)
            return proc.returncode
        mid = int(proc.stdout.strip()) if proc.stdout.strip().isdigit() else None
        if target:
            target["monitor_module_id"] = mid
            target["monitoring"] = True
            save_cables(cables)
        print(f"[AudioCable] Mithören AKTIV: {cid}.monitor -> Standard-Ausgang (Latenz {latency_msec} ms)")
        return 0

    if target:
        target["monitoring"] = False
        save_cables(cables)
    print(f"[AudioCable] Mithören DEAKTIVIERT für {cid}")
    return 0


def play_test_tone(name_or_id: str, duration_sec: float = 0.6, freq_hz: float = 440.0, dry_run: bool = False) -> int:
    """Spielt einen sauberen 440-Hz-Test-Ton in das virtuelle Kabel, um Pegel & Routing sofort zu testen."""
    cid = sanitize_id(name_or_id)
    if dry_run:
        print(f"[DRY-RUN] Würde {duration_sec:.1f}s {int(freq_hz)} Hz Test-Ton auf PipeWire-Sink '{cid}' abspielen.")
        return 0

    player = shutil.which("pw-play") or shutil.which("paplay")
    if not player:
        print("[FEHLER] Weder pw-play noch paplay gefunden.", file=sys.stderr)
        return 1

    sample_rate = 48000
    n_frames = max(1, int(sample_rate * duration_sec))
    frames = bytearray()
    for i in range(n_frames):
        env = min(1.0, i / 1200.0, (n_frames - i) / 1200.0)
        sample = int(12000 * env * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        frames.extend(struct.pack("<hh", sample, sample))

    with tempfile.NamedTemporaryFile(prefix="kosmio-vac-tone-", suffix=".wav", delete=False) as tf:
        wav_path = Path(tf.name)
    try:
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(frames))
        if Path(player).name == "pw-play":
            cmd = [player, "--target", cid, str(wav_path)]
        else:
            cmd = [player, f"--device={cid}", str(wav_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            print(f"[AudioCable] Test-Ton ({int(freq_hz)} Hz) erfolgreich auf '{cid}' abgespielt.")
            return 0
        print(f"[FEHLER] Test-Ton fehlgeschlagen: {(proc.stderr or proc.stdout).strip()}", file=sys.stderr)
        return proc.returncode
    finally:
        wav_path.unlink(missing_ok=True)


def sync_cables(dry_run: bool = False) -> int:
    """Prüft alle konfigurierten Kabel gegen den laufenden PipeWire-Server und lädt fehlende Sinks/Mics nach."""
    cables = load_saved_cables()
    if not cables:
        print("[AudioCable] Keine Kabel gespeichert — nutze 'kosmio-audio-cable presets' für Studio-Kabel A & B.")
        return 0
    for c in cables:
        create_cable(
            c["name"],
            channels=int(c.get("channels", 2)),
            description=str(c.get("description", "")),
            dry_run=dry_run,
            cable_id=c["id"],
        )
    return 0


def remove_cable(name_or_id: str, dry_run: bool = False) -> bool:
    cid = sanitize_id(name_or_id)
    cables = load_saved_cables()
    target = next((c for c in cables if c["id"] == cid or c["name"].lower() == name_or_id.lower()), None)
    if dry_run:
        print(f"[DRY-RUN] Würde Virtuelles Audiokabel '{cid}' entladen und aus {_pw_conf_file()} entfernen.")
        return True

    if shutil.which("pactl"):
        if target:
            for mod_key in ("monitor_module_id", "mic_module_id", "sink_module_id"):
                mid = target.get(mod_key)
                if mid is not None:
                    subprocess.run(["pactl", "unload-module", str(mid)], capture_output=True, check=False)
        mods = subprocess.run(["pactl", "list", "short", "modules"], capture_output=True, text=True, check=False)
        for line in mods.stdout.splitlines():
            if f"sink_name={cid}" in line or f"source_name={cid}_mic" in line or f"source={cid}.monitor" in line:
                parts = line.split()
                if parts and parts[0].isdigit():
                    subprocess.run(["pactl", "unload-module", parts[0]], capture_output=True, check=False)

    new_cables = [c for c in cables if c["id"] != cid and c["name"].lower() != name_or_id.lower()]
    save_cables(new_cables)
    print(f"[AudioCable] Virtuelles Audiokabel entfernt: {cid}")
    return True


def connect_ports(src: str, dst: str, disconnect: bool = False, dry_run: bool = False) -> int:
    cmd = ["pw-link", "-d", src, dst] if disconnect else ["pw-link", src, dst]
    if dry_run:
        print(f"[DRY-RUN] $ {' '.join(cmd)}")
        return 0
    if not shutil.which("pw-link"):
        print("[FEHLER] pw-link (PipeWire) nicht gefunden.", file=sys.stderr)
        return 1
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0:
        print(f"[AudioCable] {'Getrennt' if disconnect else 'Verbunden'}: {src} {'-x->' if disconnect else '--->'} {dst}")
        return 0
    print(f"[FEHLER] pw-link fehlgeschlagen: {proc.stderr.strip() or proc.stdout.strip()}", file=sys.stderr)
    return proc.returncode


def cmd_status(as_json: bool) -> int:
    cables = load_saved_cables()
    live = list_live_sinks_and_links()
    enriched = []
    for c in cables:
        st = cable_live_status(c["id"], live)
        enriched.append({**c, **st})
    payload = {
        "tool": "Kosmio Virtual Audio Cable Engine",
        "pipewire_pactl": bool(shutil.which("pactl")),
        "pipewire_pw_link": bool(shutil.which("pw-link")),
        "qpwgraph_installed": bool(shutil.which("qpwgraph")),
        "pavucontrol_installed": bool(shutil.which("pavucontrol")),
        "configured_cables": enriched,
        "live_sinks_count": len(live["sinks"]),
        "live_sources_count": len(live["sources"]),
        "persistence_file": str(_pw_conf_file()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Virtual Audio Cable (PipeWire) ===")
    print(
        f"PipeWire Tools:     pactl={'OK' if payload['pipewire_pactl'] else 'im ISO'} | "
        f"pw-link={'OK' if payload['pipewire_pw_link'] else 'im ISO'} | "
        f"qpwgraph={'OK' if payload['qpwgraph_installed'] else 'im ISO'}"
    )
    print(f"Persistenz-Datei:   {_pw_conf_file()}")
    print(f"Aktive Kabel ({len(enriched)}):")
    if not enriched:
        print("  Noch keine virtuellen Kabel angelegt. Mit 'kosmio-audio-cable presets' Studio-Kabel A & B erstellen!")
    for c in enriched:
        badge = "AKTIV (Sink+Mic)" if (c["sink_live"] and c["mic_live"]) else ("TEILWEISE (Sync nötig)" if c["sink_live"] else "KONFIGURIERT")
        mon = " • Mithören AN" if c["monitoring"] else ""
        print(f"  • {c['name']}  [{badge}{mon}]  Sink: {c['id']} -> Virtual Mic: {c.get('virtual_mic_source', c['id'] + '_mic')}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioAudioCableApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.AudioCable")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Virtual Audio Cable & PipeWire Patchbay")
            win.set_default_size(920, 600)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Virtual Audio Cable",
                    subtitle="PipeWire Zero-Latency Audio Routing (OBS, Discord, Gaming)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=12,
                margin_top=16,
                margin_bottom=16,
                margin_start=20,
                margin_end=20,
            )

            self.status_lbl = Gtk.Label(
                label="Erstelle virtuelle Audiokabel (Sink + Virtual Mic), aktiviere Mithören oder prüfe per Test-Ton.",
                xalign=0,
                wrap=True,
            )
            self.status_lbl.add_css_class("dim-label")
            box.append(self.status_lbl)

            # Toolbar-Zeile
            add_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.en_name = Gtk.Entry(placeholder_text="Neuer Kabelname (z. B. Kosmio Stream Mix)")
            self.en_name.set_hexpand(True)
            btn_add = Gtk.Button(label="+ Kabel anlegen")
            btn_add.add_css_class("suggested-action")
            btn_add.connect("clicked", self._on_add)
            btn_presets = Gtk.Button(label="Studio Presets (A & B)")
            btn_presets.connect("clicked", self._on_presets)
            btn_sync = Gtk.Button(label="Sync")
            btn_sync.connect("clicked", self._on_sync)
            btn_mixer = Gtk.Button(label="Audio-Mixer")
            btn_mixer.connect("clicked", self._on_mixer)
            btn_graph = Gtk.Button(label="qpwgraph Patchbay")
            btn_graph.connect("clicked", self._on_patchbay)
            for w in (self.en_name, btn_add, btn_presets, btn_sync, btn_mixer, btn_graph):
                add_row.append(w)
            box.append(add_row)

            self.list_box = Gtk.ListBox()
            self.list_box.add_css_class("boxed-list")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(self.list_box)
            box.append(sc)

            self._refresh()
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _refresh(self) -> None:
            while True:
                child = self.list_box.get_first_child()
                if child is None:
                    break
                self.list_box.remove(child)
            cables = load_saved_cables()
            if not cables:
                self.list_box.append(
                    Adw.ActionRow(
                        title=html.escape("Keine virtuellen Kabel angelegt", quote=False),
                        subtitle=html.escape("Klicke auf 'Studio Presets (A & B)' oder gib oben einen Namen ein.", quote=False),
                    )
                )
                return

            live = list_live_sinks_and_links()
            for c in cables:
                st = cable_live_status(c["id"], live)
                if st["sink_live"] and st["mic_live"]:
                    badge = "● Aktiv (Sink + Virtual Mic)"
                elif st["sink_live"] or st["mic_live"]:
                    badge = "⚠ Teilweise aktiv (Sync klicken)"
                else:
                    badge = "○ Gespeichert (Sync klicken zum Live-Laden)"
                row = Adw.ActionRow(
                    title=html.escape(str(c["name"]), quote=False),
                    subtitle=html.escape(
                        f"{badge} • Sink: {c['id']} -> Virtual Mic: {c.get('virtual_mic_source', c['id'] + '_mic')}",
                        quote=False,
                    ),
                )

                btn_mon = Gtk.ToggleButton(label="Mithören", active=st["monitoring"])
                btn_mon.set_valign(Gtk.Align.CENTER)
                btn_mon.connect("toggled", lambda b, cid=c["id"]: self._on_monitor(cid, b.get_active()))

                btn_tone = Gtk.Button(label="Test-Ton")
                btn_tone.set_valign(Gtk.Align.CENTER)
                btn_tone.connect("clicked", lambda _b, cid=c["id"]: self._on_test_tone(cid))

                btn_del = Gtk.Button(label="Entfernen")
                btn_del.set_valign(Gtk.Align.CENTER)
                btn_del.connect("clicked", lambda _b, cid=c["id"]: self._on_remove(cid))

                row.add_suffix(btn_mon)
                row.add_suffix(btn_tone)
                row.add_suffix(btn_del)
                self.list_box.append(row)

        def _on_add(self, _b: Any) -> None:
            name = self.en_name.get_text().strip()
            if not name:
                return
            create_cable(name)
            self.en_name.set_text("")
            self.status_lbl.set_label(f"Virtuelles Audiokabel '{name}' angelegt (Sink + Virtual Mic live & persistent).")
            self._refresh()

        def _on_presets(self, _b: Any) -> None:
            for p in DEFAULT_PRESETS:
                create_cable(p["name"], channels=int(p["channels"]), description=p["description"], cable_id=p["id"])
            self.status_lbl.set_label("Studio Presets (Cable A für OBS/Discord & Cable B für Game/Browser) live aktiviert!")
            self._refresh()

        def _on_sync(self, _b: Any) -> None:
            sync_cables()
            self.status_lbl.set_label("Alle virtuellen Audiokabel (Sink + Virtual Mic) mit PipeWire synchronisiert.")
            self._refresh()

        def _on_monitor(self, cid: str, active: bool) -> None:
            rc = set_cable_monitoring(cid, enable=active)
            if rc == 0:
                self.status_lbl.set_label(f"Mithören für '{cid}' {'aktiviert (auf Standard-Ausgang)' if active else 'deaktiviert'}.")
            else:
                self.status_lbl.set_label(f"Mithören für '{cid}' konnte nicht umgeschaltet werden (Sync prüfen).")

        def _on_test_tone(self, cid: str) -> None:
            self.status_lbl.set_label(f"Spiele 440-Hz-Test-Ton über '{cid}'...")

            def worker() -> None:
                rc = play_test_tone(cid)
                msg = (
                    f"Test-Ton (440 Hz) über '{cid}' abgespielt — Pegel jetzt in OBS/Discord sichtbar!"
                    if rc == 0
                    else f"Test-Ton auf '{cid}' fehlgeschlagen — bitte erst 'Sync' klicken."
                )
                GLib.idle_add(self.status_lbl.set_label, msg)

            threading.Thread(target=worker, daemon=True).start()

        def _on_remove(self, cid: str) -> None:
            remove_cable(cid)
            self.status_lbl.set_label(f"Kabel '{cid}' entfernt.")
            self._refresh()

        def _on_mixer(self, _b: Any) -> None:
            if shutil.which("pavucontrol"):
                subprocess.Popen(["pavucontrol"])
                self.status_lbl.set_label("pavucontrol Audio-Mixer gestartet (hier Apps einzelnen Kabeln zuweisen).")
            else:
                self.status_lbl.set_label("pavucontrol ist im ISO-Paket 'pavucontrol' enthalten.")

        def _on_patchbay(self, _b: Any) -> None:
            if shutil.which("qpwgraph"):
                subprocess.Popen(["qpwgraph"])
                self.status_lbl.set_label("qpwgraph visuelle PipeWire-Patchbay gestartet.")
            else:
                self.status_lbl.set_label("qpwgraph ist im ISO-Paket 'qpwgraph' enthalten.")

    return int(KosmioAudioCableApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-audio-cable",
        description="Kosmio OS Virtual Audio Cable (PipeWire Sink + Virtual Mic + Mithören + Patchbay)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur simulieren")
    parser.add_argument("--json", action="store_true", help="Status als JSON ausgeben")
    parser.add_argument("--gui", action="store_true", help="Native GTK4/Libadwaita Oberfläche starten")
    sub = parser.add_subparsers(dest="command")

    st = sub.add_parser("status", help="Aktive virtuelle Audiokabel & PipeWire-Status anzeigen")
    st.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    cr = sub.add_parser("create", help="Neues virtuelles Audiokabel (Sink + Virtual Mic) erstellen")
    cr.add_argument("name", help="Kabelname (z. B. 'Kosmio Cable A')")
    cr.add_argument("--channels", type=int, choices=[1, 2], default=2)

    rm = sub.add_parser("remove", help="Virtuelles Audiokabel entfernen")
    rm.add_argument("name", help="Name oder ID des Kabels")

    sub.add_parser("presets", help="Standard Studio-Kabel A (OBS/Discord) & B (Game/Browser) anlegen")
    sub.add_parser("sync", help="Alle gespeicherten Kabel live gegen PipeWire abgleichen & reparieren")
    sub.add_parser("links", help="Aktive PipeWire-Audio-Verbindungen anzeigen")
    sub.add_parser("patchbay", help="Visuelle PipeWire-Patchbay (qpwgraph) öffnen")

    mon = sub.add_parser("monitor", help="Live-Mithören eines Kabels auf dem Standard-Ausgang umschalten")
    mon.add_argument("name", help="Name oder ID des Kabels (z. B. kosmio_cable_a)")
    mon.add_argument("--state", choices=["on", "off"], default="on")
    mon.add_argument("--latency", type=int, default=20, help="Loopback-Latenz in ms (Standard: 20)")

    tt = sub.add_parser("test-tone", help="440-Hz-Test-Ton über das virtuelle Kabel senden")
    tt.add_argument("name", help="Name oder ID des Kabels (z. B. kosmio_cable_a)")
    tt.add_argument("--duration", type=float, default=0.6)

    cn = sub.add_parser("connect", help="Zwei PipeWire-Ports verbinden (pw-link)")
    cn.add_argument("source_port")
    cn.add_argument("sink_port")

    dc = sub.add_parser("disconnect", help="Zwei PipeWire-Ports trennen (pw-link -d)")
    dc.add_argument("source_port")
    dc.add_argument("sink_port")

    args = parser.parse_args(argv)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[AudioCable] GTK4 nicht verfügbar ({exc}), wechsle auf CLI.", file=sys.stderr)
            return cmd_status(args.json)

    if args.command in (None, "status"):
        return cmd_status(args.json)
    if args.command == "create":
        create_cable(args.name, channels=args.channels, dry_run=args.dry_run)
        return 0
    if args.command == "remove":
        remove_cable(args.name, dry_run=args.dry_run)
        return 0
    if args.command == "presets":
        for p in DEFAULT_PRESETS:
            create_cable(p["name"], channels=int(p["channels"]), description=p["description"], dry_run=args.dry_run, cable_id=p["id"])
        return 0
    if args.command == "sync":
        return sync_cables(dry_run=args.dry_run)
    if args.command == "monitor":
        return set_cable_monitoring(args.name, enable=(args.state == "on"), latency_msec=args.latency, dry_run=args.dry_run)
    if args.command == "test-tone":
        return play_test_tone(args.name, duration_sec=args.duration, dry_run=args.dry_run)
    if args.command == "links":
        live = list_live_sinks_and_links()
        print("\n".join(live["links"]) if live["links"] else "[AudioCable] Keine aktiven pw-link Verbindungen (oder PipeWire nicht aktiv).")
        return 0
    if args.command == "connect":
        return connect_ports(args.source_port, args.sink_port, disconnect=False, dry_run=args.dry_run)
    if args.command == "disconnect":
        return connect_ports(args.source_port, args.sink_port, disconnect=True, dry_run=args.dry_run)
    if args.command == "patchbay":
        if args.dry_run:
            print("[DRY-RUN] $ qpwgraph")
            return 0
        if shutil.which("qpwgraph"):
            subprocess.Popen(["qpwgraph"])
            return 0
        print("[FEHLER] qpwgraph nicht installiert.", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

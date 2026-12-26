#!/usr/bin/env python3
"""
Kosmio OS Per-App Audio-Mixer & Ausgangs-Profile (kosmio-mixer)
Copyright © 2026 Thomas Müller (itm)

EarTrumpet-ähnliche PipeWire/PulseAudio-Steuerung für COSMIC Wayland:
  - Lautstärke, Stummschaltung & Live-Ausgangs-Umleitung pro laufender Anwendung
  - Standard-Ausgang (Sink) & Standard-Mikrofon (Source) mit 1 Klick umschalten
  - Persistente 1-Klick Audio-Szenen (Desktop-Boxen, Gaming-Headset, Wohnzimmer-TV, Studio)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_PROFILES: dict[str, dict[str, Any]] = {
    "desktop-speakers": {
        "label": "Desktop-Boxen",
        "sink_hint": "analog",
        "source_hint": "",
        "volume_pct": 70,
    },
    "gaming-headset": {
        "label": "Gaming-Headset",
        "sink_hint": "usb",
        "source_hint": "usb",
        "volume_pct": 85,
    },
    "livingroom-tv": {
        "label": "Wohnzimmer-TV (HDMI)",
        "sink_hint": "hdmi",
        "source_hint": "",
        "volume_pct": 65,
    },
    "studio-streaming": {
        "label": "Studio / Streaming (Cable A)",
        "sink_hint": "kosmio_cable_a",
        "source_hint": "rnnoise",
        "volume_pct": 80,
    },
}


def default_profiles_path() -> Path:
    return Path.home() / ".config" / "kosmio" / "audio-profiles.json"


def load_profiles(path: Path) -> dict[str, dict[str, Any]]:
    merged = {k: dict(v) for k, v in DEFAULT_PROFILES.items()}
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, dict):
                        merged[str(k)] = dict(v)
        except (OSError, json.JSONDecodeError):
            pass
    return merged


def save_profiles(path: Path, data: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _extract_volume_pct(line: str) -> int | None:
    m = re.search(r"(\d+)%", line)
    return int(m.group(1)) if m else None


def parse_pactl_nodes(text: str, header_prefix: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith(header_prefix):
            if cur is not None:
                nodes.append(cur)
            cur = {"id": line.split("#", 1)[1].strip(), "name": "", "description": "", "volume_pct": 100, "muted": False}
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("Name:"):
            cur["name"] = s.split(":", 1)[1].strip()
        elif s.startswith("Description:"):
            cur["description"] = s.split(":", 1)[1].strip()
        elif s.startswith("Mute:"):
            cur["muted"] = s.split(":", 1)[1].strip().lower() == "yes"
        elif s.startswith("Volume:") and "Base Volume" not in s:
            pct = _extract_volume_pct(s)
            if pct is not None:
                cur["volume_pct"] = pct
    if cur is not None:
        nodes.append(cur)
    return nodes


def parse_pactl_sink_inputs(text: str) -> list[dict[str, Any]]:
    streams: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("Sink Input #"):
            if cur is not None:
                streams.append(cur)
            cur = {"index": line.split("#", 1)[1].strip(), "sink_id": "", "app_name": "Anwendung", "binary": "", "media_name": "", "volume_pct": 100, "muted": False}
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("Sink:"):
            cur["sink_id"] = s.split(":", 1)[1].strip()
        elif s.startswith("Mute:"):
            cur["muted"] = s.split(":", 1)[1].strip().lower() == "yes"
        elif s.startswith("Volume:"):
            pct = _extract_volume_pct(s)
            if pct is not None:
                cur["volume_pct"] = pct
        elif s.startswith("application.name ="):
            cur["app_name"] = s.split("=", 1)[1].strip().strip('"')
        elif s.startswith("application.process.binary ="):
            cur["binary"] = s.split("=", 1)[1].strip().strip('"')
        elif s.startswith("media.name ="):
            cur["media_name"] = s.split("=", 1)[1].strip().strip('"')
    if cur is not None:
        streams.append(cur)
    return streams


def _pactl_out(*args: str) -> str:
    if not shutil.which("pactl"):
        return ""
    p = subprocess.run(["pactl", *args], capture_output=True, text=True, check=False)
    return p.stdout if p.returncode == 0 else ""


def collect_status(profiles_path: Path) -> dict[str, Any]:
    sinks = parse_pactl_nodes(_pactl_out("list", "sinks"), "Sink #")
    sources = [s for s in parse_pactl_nodes(_pactl_out("list", "sources"), "Source #") if ".monitor" not in s["name"]]
    apps = parse_pactl_sink_inputs(_pactl_out("list", "sink-inputs"))
    default_sink = _pactl_out("get-default-sink").strip()
    default_source = _pactl_out("get-default-source").strip()
    profiles = load_profiles(profiles_path)
    return {
        "tool": "Kosmio Per-App Audio-Mixer & Ausgangs-Profile",
        "pactl_available": bool(shutil.which("pactl")),
        "default_sink": default_sink,
        "default_source": default_source,
        "sinks": sinks,
        "sources": sources,
        "app_streams": apps,
        "profiles_path": str(profiles_path),
        "profiles": profiles,
    }


def cmd_set_default(sink: str, source: str, dry_run: bool) -> int:
    rc = 0
    if sink:
        cmd = ["pactl", "set-default-sink", sink]
        print(f"[Mixer] Standard-Ausgang: {' '.join(cmd)}")
        if not dry_run and shutil.which("pactl"):
            rc = subprocess.run(cmd, check=False).returncode
    if source:
        cmd = ["pactl", "set-default-source", source]
        print(f"[Mixer] Standard-Mikrofon: {' '.join(cmd)}")
        if not dry_run and shutil.which("pactl"):
            rc = subprocess.run(cmd, check=False).returncode or rc
    return rc


def cmd_set_volume(target: str, target_id: str, percent: int, dry_run: bool) -> int:
    pct = max(0, min(150, int(percent)))
    sub = {"sink": "set-sink-volume", "source": "set-source-volume", "app": "set-sink-input-volume"}[target]
    cmd = ["pactl", sub, target_id, f"{pct}%"]
    print(f"[Mixer] Lautstärke: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("pactl"):
        print("[FEHLER] pactl (pipewire-pulse) nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_mute(target: str, target_id: str, state: str, dry_run: bool) -> int:
    sub = {"sink": "set-sink-mute", "source": "set-source-mute", "app": "set-sink-input-mute"}[target]
    val = {"on": "1", "off": "0", "toggle": "toggle"}[state]
    cmd = ["pactl", sub, target_id, val]
    print(f"[Mixer] Stummschaltung: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("pactl"):
        print("[FEHLER] pactl (pipewire-pulse) nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_move_app(stream_index: str, sink: str, dry_run: bool) -> int:
    cmd = ["pactl", "move-sink-input", stream_index, sink]
    print(f"[Mixer] Leite App-Stream #{stream_index} um auf '{sink}': {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("pactl"):
        print("[FEHLER] pactl (pipewire-pulse) nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_save_profile(name: str, label: str, sink: str, source: str, volume_pct: int, profiles_path: Path, dry_run: bool) -> int:
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or "custom"
    profiles = load_profiles(profiles_path)
    profiles[slug] = {
        "label": label or name,
        "sink_hint": sink,
        "source_hint": source,
        "volume_pct": max(0, min(150, int(volume_pct))),
    }
    print(f"[Mixer] Speichere Audio-Profil '{slug}' ({profiles[slug]['label']}) -> {profiles_path}")
    if dry_run:
        return 0
    save_profiles(profiles_path, profiles)
    return 0


def _match_node(nodes: list[dict[str, Any]], hint: str) -> str:
    if not hint:
        return ""
    hl = hint.lower()
    for n in nodes:
        if hl == n["name"].lower() or hl in n["name"].lower() or hl in n["description"].lower():
            return n["name"]
    return hint


def cmd_apply_profile(name: str, profiles_path: Path, dry_run: bool) -> int:
    profiles = load_profiles(profiles_path)
    prof = profiles.get(name)
    if not prof:
        print(f"[FEHLER] Audio-Profil nicht gefunden: {name}", file=sys.stderr)
        return 1
    st = collect_status(profiles_path)
    sink = _match_node(st["sinks"], str(prof.get("sink_hint", "")))
    source = _match_node(st["sources"], str(prof.get("source_hint", "")))
    vol = int(prof.get("volume_pct", 75))
    print(f"[Mixer] Aktiviere Audio-Szene '{prof['label']}' (Sink={sink or '-'}, Source={source or '-'}, Pegel={vol}%)")
    rc = cmd_set_default(sink, source, dry_run)
    if sink:
        rc = cmd_set_volume("sink", sink, vol, dry_run) or rc
    return rc


PREFERRED_A2DP_PROFILES = (
    "a2dp-sink-ldac",
    "a2dp-sink-aptx_hd",
    "a2dp-sink-aptx",
    "a2dp-sink-aac",
    "a2dp-sink-sbc_xq",
    "a2dp-sink-sbc",
    "a2dp-sink",
)


def find_hfp_stuck_bt_cards(cards_text: str) -> list[dict[str, str]]:
    """Erkennt Bluetooth-Audio-Karten im HFP/HSP-Blechdosen-Modus und ermittelt das beste verfügbare HiFi-A2DP-Profil."""
    stuck: list[dict[str, str]] = []
    cur_name = ""
    cur_active = ""
    cur_profiles: list[str] = []
    in_profiles = False

    def _flush() -> None:
        if not cur_name or "bluez_card" not in cur_name:
            return
        act = cur_active.lower()
        if any(k in act for k in ("headset-head-unit", "handsfree", "hfp", "hsp")):
            chosen = ""
            for pref in PREFERRED_A2DP_PROFILES:
                if pref in cur_profiles:
                    chosen = pref
                    break
            if not chosen:
                chosen = next((p for p in cur_profiles if "a2dp" in p.lower()), "a2dp-sink")
            stuck.append({"card": cur_name, "from_profile": cur_active, "to_profile": chosen})

    for raw in cards_text.splitlines():
        line = raw.rstrip()
        if line.startswith("Card #"):
            _flush()
            cur_name = ""
            cur_active = ""
            cur_profiles = []
            in_profiles = False
            continue
        s = line.strip()
        if s.startswith("Name:"):
            cur_name = s.split(":", 1)[1].strip()
            in_profiles = False
        elif s.startswith("Active Profile:"):
            cur_active = s.split(":", 1)[1].strip()
            in_profiles = False
        elif s == "Profiles:":
            in_profiles = True
        elif s.startswith("Ports:") or s.startswith("Properties:"):
            in_profiles = False
        elif in_profiles and ":" in s:
            pname = s.split(":", 1)[0].strip()
            if pname:
                cur_profiles.append(pname)
    _flush()
    return stuck


def cmd_heal(skip_test_tone: bool, dry_run: bool, as_json: bool) -> int:
    """1-Klick-Audio- & Bluetooth-Blechdosen-Heiler: PipeWire/WirePlumber-Reset, HFP->A2DP, Unmute & Testton."""
    actions: list[dict[str, Any]] = []
    reset_cmd = ["systemctl", "--user", "restart", "pipewire.service", "pipewire-pulse.service", "wireplumber.service"]
    actions.append({"step": "pipewire_restart", "cmd": reset_cmd, "executed": False})
    if not dry_run and shutil.which("systemctl"):
        subprocess.run(reset_cmd, check=False)
        actions[-1]["executed"] = True

    cards_txt = _pactl_out("list", "cards")
    hfp_cards = find_hfp_stuck_bt_cards(cards_txt)
    for card_fix in hfp_cards:
        cmd = ["pactl", "set-card-profile", card_fix["card"], card_fix["to_profile"]]
        actions.append({"step": "bt_hfp_to_a2dp", "cmd": cmd, "card": card_fix["card"], "from": card_fix["from_profile"], "to": card_fix["to_profile"], "executed": False})
        if not dry_run and shutil.which("pactl"):
            subprocess.run(cmd, check=False)
            actions[-1]["executed"] = True

    unmute_cmd = ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"]
    actions.append({"step": "unmute_default_sink", "cmd": unmute_cmd, "executed": False})
    if not dry_run and shutil.which("pactl"):
        subprocess.run(unmute_cmd, check=False)
        actions[-1]["executed"] = True

    # Falls Standard-Sink auf 0 % steht, auf sichere 65 % anheben
    sinks_now = parse_pactl_nodes(_pactl_out("list", "sinks"), "Sink #")
    def_sink = _pactl_out("get-default-sink").strip()
    cur_sink = next((s for s in sinks_now if s["name"] == def_sink), sinks_now[0] if sinks_now else None)
    if cur_sink is not None and int(cur_sink.get("volume_pct", 100)) == 0:
        vol_cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "65%"]
        actions.append({"step": "raise_zero_volume", "cmd": vol_cmd, "executed": False})
        if not dry_run and shutil.which("pactl"):
            subprocess.run(vol_cmd, check=False)
            actions[-1]["executed"] = True

    if not skip_test_tone:
        test_sound = Path("/usr/share/sounds/freedesktop/stereo/audio-channel-front-left.oga")
        if shutil.which("pw-play") and test_sound.exists():
            tone_cmd = ["pw-play", str(test_sound)]
        else:
            tone_cmd = ["speaker-test", "-t", "wav", "-c", "2", "-l", "1"]
        actions.append({"step": "test_tone", "cmd": tone_cmd, "executed": False})
        if not dry_run and shutil.which(tone_cmd[0]):
            subprocess.run(tone_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)
            actions[-1]["executed"] = True

    payload = {
        "tool": "Kosmio Audio- & Bluetooth-Blechdosen-Heiler",
        "dry_run": dry_run,
        "hfp_cards_healed": hfp_cards,
        "actions": actions,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS 1-Klick Audio- & Bluetooth-Blechdosen-Heiler ===")
    for a in actions:
        tag = "DRY-RUN" if dry_run else ("OK" if a["executed"] else "ÜBERSPRUNGEN")
        print(f"  [{tag}] {a['step']}: {' '.join(a['cmd'])}")
    print(f"Ergebnis: PipeWire/WirePlumber geprüft, {len(hfp_cards)} Bluetooth-HFP-Karte(n) auf HiFi-A2DP korrigiert, Stummschaltung aufgehoben.")
    return 0


def cmd_status(profiles_path: Path, as_json: bool) -> int:
    st = collect_status(profiles_path)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Per-App Audio-Mixer & Ausgangs-Profile ===")
    print(f"Standard-Ausgang  : {st['default_sink'] or '(kein PipeWire aktiv)'}")
    print(f"Standard-Mikrofon : {st['default_source'] or '(kein Mikrofon aktiv)'}")
    print(f"Ausgänge ({len(st['sinks'])})     : {', '.join(s['description'] or s['name'] for s in st['sinks']) or '-'}")
    print(f"Aktive Apps ({len(st['app_streams'])})  :")
    for a in st["app_streams"]:
        print(f"  - #{a['index']} {a['app_name']} ({a['volume_pct']}%, {'STUMM' if a['muted'] else 'AN'}) -> Sink #{a['sink_id']}")
    print(f"Audio-Szenen ({len(st['profiles'])}) : {', '.join(st['profiles'].keys())}")
    return 0


def run_gtk4_gui(profiles_path: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioMixerApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.AudioMixer")

        def do_activate(self) -> None:
            st = collect_status(profiles_path)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Per-App Audio-Mixer & Ausgangs-Profile")
            win.set_default_size(900, 680)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Audio-Mixer", subtitle="Per-App Lautstärke & Routing (EarTrumpet-Stil) • 1-Klick Audio-Szenen"))
            toolbar.add_top_bar(header)

            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            # 1-Klick Audio-Szenen
            scene_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for pid, pmeta in list(st["profiles"].items())[:5]:
                b = Gtk.Button(label=str(pmeta.get("label", pid)))
                b.add_css_class("suggested-action" if pid == "desktop-speakers" else "pill")
                b.connect("clicked", lambda *_, p=pid: (cmd_apply_profile(p, profiles_path, False), self.lbl.set_text(f"Audio-Szene '{p}' aktiviert.")))
                scene_bar.append(b)
            box.append(scene_bar)

            # Ausgabegeräte
            grp_sinks = Adw.PreferencesGroup(title=f"Ausgabegeräte / Sinks ({len(st['sinks'])})")
            sink_names = [s["name"] for s in st["sinks"]] or ["@DEFAULT_SINK@"]
            sink_labels = [s["description"] or s["name"] for s in st["sinks"]] or ["Standard-Ausgang"]
            for s in st["sinks"]:
                r = Adw.ActionRow(title=s["description"] or s["name"], subtitle=f"{s['volume_pct']}% {'(Stumm)' if s['muted'] else ''}")
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 150, 5)
                sc.set_size_request(160, -1)
                sc.set_value(float(s["volume_pct"]))
                sc.connect("value-changed", lambda w, sn=s["name"]: cmd_set_volume("sink", sn, int(w.get_value()), False))
                b_def = Gtk.Button(label="Standard", valign=Gtk.Align.CENTER)
                b_def.connect("clicked", lambda *_, sn=s["name"]: (cmd_set_default(sn, "", False), self.lbl.set_text(f"Standard-Ausgang: {sn}")))
                b_m = Gtk.Button(label="Stumm", valign=Gtk.Align.CENTER)
                b_m.connect("clicked", lambda *_, sn=s["name"]: cmd_mute("sink", sn, "toggle", False))
                r.add_suffix(sc)
                r.add_suffix(b_m)
                r.add_suffix(b_def)
                grp_sinks.add(r)
            if not st["sinks"]:
                grp_sinks.add(Adw.ActionRow(title="Keine PipeWire-Ausgänge erkannt", subtitle="Starte PipeWire / pipewire-pulse für Live-Steuerung."))
            box.append(grp_sinks)

            # Laufende Apps (Per-App-Routing)
            grp_apps = Adw.PreferencesGroup(title=f"Laufende Anwendungen — Per-App-Lautstärke & Ausgang ({len(st['app_streams'])})")
            for a in st["app_streams"]:
                r = Adw.ActionRow(title=f"{a['app_name']} (#{a['index']})", subtitle=a["media_name"] or a["binary"])
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 150, 5)
                sc.set_size_request(140, -1)
                sc.set_value(float(a["volume_pct"]))
                sc.connect("value-changed", lambda w, idx=a["index"]: cmd_set_volume("app", idx, int(w.get_value()), False))
                dd = Gtk.DropDown.new_from_strings(sink_labels)
                dd.set_valign(Gtk.Align.CENTER)
                b_mv = Gtk.Button(label="Umleiten", valign=Gtk.Align.CENTER)
                b_mv.connect("clicked", lambda *_, idx=a["index"], d=dd: (cmd_move_app(idx, sink_names[min(int(d.get_selected()), len(sink_names) - 1)], False), self.lbl.set_text(f"App #{idx} umgeleitet.")))
                r.add_suffix(sc)
                r.add_suffix(dd)
                r.add_suffix(b_mv)
                grp_apps.add(r)
            if not st["app_streams"]:
                grp_apps.add(Adw.ActionRow(title="Aktuell spielt keine Anwendung Audio ab", subtitle="Sobald Browser, Spiel, Discord oder Musik laufen, erscheinen sie hier."))
            box.append(grp_apps)

            # Neues Profil speichern
            grp_new = Adw.PreferencesGroup(title="Eigene Audio-Szene speichern")
            self.ent_pname = Adw.EntryRow(title="Profil-Name (z. B. Abend-Kopfhörer)")
            self.ent_psink = Adw.EntryRow(title="Ausgangs-Suchbegriff oder Sink-Name (z. B. bluez oder hdmi)")
            grp_new.add(self.ent_pname)
            grp_new.add(self.ent_psink)
            box.append(grp_new)

            b_save = Gtk.Button(label="Audio-Szene speichern")
            b_save.connect("clicked", self._on_save_prof)
            b_heal = Gtk.Button(label="1-Klick Audio- & BT-Blechdosen-Heiler")
            b_heal.add_css_class("suggested-action")
            b_heal.connect("clicked", lambda *_: (cmd_heal(False, False, False), self.lbl.set_text("PipeWire/WirePlumber neu gestartet, BT-A2DP geprüft, Unmute & Testton ausgeführt.")))
            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_row.append(b_save)
            btn_row.append(b_heal)
            box.append(btn_row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            scroll.set_child(box)
            toolbar.set_content(scroll)
            win.set_content(toolbar)
            win.present()

        def _on_save_prof(self, *_: object) -> None:
            nm = self.ent_pname.get_text().strip()
            sk = self.ent_psink.get_text().strip()
            if not nm:
                self.lbl.set_text("Bitte einen Profil-Namen eingeben.")
                return
            cmd_save_profile(nm, nm, sk, "", 75, profiles_path, False)
            self.lbl.set_text(f"Audio-Szene '{nm}' gespeichert.")

    return int(KosmioMixerApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-mixer", description="Kosmio OS Per-App Audio-Mixer & Ausgangs-Profile")
    parser.add_argument("--profiles-file", default=str(default_profiles_path()), help="Pfad zu audio-profiles.json")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Audio-Mixer öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Ausgänge, Mikrofone, laufende Apps & Audio-Szenen anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_df = sub.add_parser("set-default", help="Standard-Ausgang / -Mikrofon wechseln")
    p_df.add_argument("--sink", default="")
    p_df.add_argument("--source", default="")

    p_vol = sub.add_parser("set-volume", help="Lautstärke setzen (0-150 %%)")
    p_vol.add_argument("--target", choices=["sink", "source", "app"], required=True)
    p_vol.add_argument("--id", required=True)
    p_vol.add_argument("--percent", type=int, required=True)

    p_mu = sub.add_parser("mute", help="Stummschaltung steuern")
    p_mu.add_argument("--target", choices=["sink", "source", "app"], required=True)
    p_mu.add_argument("--id", required=True)
    p_mu.add_argument("--state", choices=["on", "off", "toggle"], default="toggle")

    p_mv = sub.add_parser("move-app", help="Laufende App auf anderen Audio-Ausgang umleiten")
    p_mv.add_argument("--index", required=True, help="Sink-Input Index")
    p_mv.add_argument("--sink", required=True, help="Ziel-Sink Name oder ID")

    p_sp = sub.add_parser("save-profile", help="Eigene Audio-Szene speichern")
    p_sp.add_argument("--name", required=True)
    p_sp.add_argument("--label", default="")
    p_sp.add_argument("--sink", required=True)
    p_sp.add_argument("--source", default="")
    p_sp.add_argument("--volume", type=int, default=75)

    p_ap = sub.add_parser("apply-profile", help="Gespeicherte Audio-Szene mit 1 Klick aktivieren")
    p_ap.add_argument("--name", required=True)

    p_hl = sub.add_parser("heal", help="1-Klick Audio- & Bluetooth-Blechdosen-Heiler (PipeWire-Reset, HFP->A2DP, Unmute, Testton)")
    p_hl.add_argument("--no-test-tone", action="store_true", help="Keinen Stereo-Testton abspielen")
    p_hl.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")

    args = parser.parse_args(argv)
    prof_path = Path(args.profiles_file)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(prof_path)
        except Exception as exc:
            print(f"[Mixer] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(prof_path, False)

    if args.command in (None, "status"):
        return cmd_status(prof_path, getattr(args, "json", False))
    if args.command == "set-default":
        return cmd_set_default(args.sink, args.source, args.dry_run)
    if args.command == "set-volume":
        return cmd_set_volume(args.target, args.id, args.percent, args.dry_run)
    if args.command == "mute":
        return cmd_mute(args.target, args.id, args.state, args.dry_run)
    if args.command == "move-app":
        return cmd_move_app(args.index, args.sink, args.dry_run)
    if args.command == "save-profile":
        return cmd_save_profile(args.name, args.label, args.sink, args.source, args.volume, prof_path, args.dry_run)
    if args.command == "apply-profile":
        return cmd_apply_profile(args.name, prof_path, args.dry_run)
    if args.command == "heal":
        return cmd_heal(args.no_test_tone, args.dry_run, args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio ToneGen (Akustik- & Raummoden-Labor) — Sinus-Sweeps (20 Hz–20 kHz), Rosa Rauschen, Polaritäts-/Phasen-Check & Subwoofer-Übergangstest
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOL_ID = 'kosmio-tonegen'
TOOL_TITLE = 'Kosmio ToneGen (Akustik- & Raummoden-Labor)'
TOOL_SUBTITLE = 'Sinus-Sweeps (20 Hz–20 kHz), Rosa Rauschen, Polaritäts-/Phasen-Check & Subwoofer-Übergangstest'
APP_ID = 'org.kosmio.Tonegen'
DEPENDENCY_BINS = ['speaker-test', 'ffmpeg']
DEFAULT_PRESET = 'room-mode-bass-sweep'
CONFIG_ARTIFACT_REL = '.config/kosmio/tonegen.conf'

PRESETS: dict[str, dict[str, Any]] = json.loads('{\n    "room-mode-bass-sweep": {\n        "name": "Subwoofer- & Raummoden-Sweep (20 – 200 Hz)",\n        "desc": "Findet dröhnende Bass-Frequenzen im Zimmer für gezielte EQ-Absenkung.",\n        "params": {\n            "f_start_hz": 20,\n            "f_end_hz": 200,\n            "level_dbfs": -18.0,\n            "waveform": "sine-sweep"\n        },\n        "commands": [\n            [\n                "speaker-test",\n                "-c",\n                "2",\n                "-t",\n                "sine",\n                "-f",\n                "60",\n                "-l",\n                "1"\n            ]\n        ]\n    },\n    "pink-noise-polarity": {\n        "name": "Rosa Rauschen & Links/Rechts-Phasen-Check",\n        "desc": "Prüft Lautsprecher-Verpolung & Pegelgleichheit beider Kanäle.",\n        "params": {\n            "signal": "pink-noise",\n            "level_dbfs": -20.0,\n            "polarity_test": true\n        },\n        "commands": [\n            [\n                "speaker-test",\n                "-c",\n                "2",\n                "-t",\n                "pink",\n                "-l",\n                "1"\n            ]\n        ]\n    }\n}')


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / f"{TOOL_ID}.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    base = dict(PRESETS[DEFAULT_PRESET])
    return {
        "tool": TOOL_ID,
        "active": False,
        "preset": DEFAULT_PRESET,
        "params": base.get("params", {}),
        "updated_at": None,
    }


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def render_native_config(preset_id: str, params: dict[str, Any]) -> str:
    return json.dumps({
        "tool": TOOL_ID,
        "preset": preset_id,
        "sample_rate": 48000,
        "bit_depth": 16,
        "params": params,
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
    }, indent=2, ensure_ascii=False) + "\n"



def apply_preset(home: Path, explicit: Path | None, preset_id: str, overrides: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if preset_id not in PRESETS:
        raise ValueError(f"Unbekanntes Preset '{preset_id}'. Verfügbar: {', '.join(sorted(PRESETS))}")
    pr = PRESETS[preset_id]
    params = dict(pr.get("params", {}))
    params.update(overrides)
    state = {
        "tool": TOOL_ID,
        "active": True,
        "preset": preset_id,
        "preset_name": pr["name"],
        "params": params,
    }
    saved = save_state(home, explicit, state)
    artifact_path = home / CONFIG_ARTIFACT_REL
    if not dry_run:
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        rendered = render_native_config(preset_id, params)
        artifact_path.write_text(rendered, encoding="utf-8", newline="\n")
        if rendered.startswith("#!/"):
            try:
                artifact_path.chmod(0o755)
            except OSError:
                pass
    exec_results: list[dict[str, Any]] = []
    for cmd in pr.get("commands", []):
        if dry_run:
            exec_results.append({"cmd": cmd, "status": "dry-run"})
        else:
            exe = shutil.which(cmd[0]) if cmd else None
            if not exe:
                exec_results.append({"cmd": cmd, "status": "skipped-not-installed"})
            else:
                daemon_bins = {
                    "pw-loopback", "mpvpaper", "wl-mirror", "swayidle", "cava",
                    "scx_lavd", "scx_bpfland", "pw-top", "evtest", "obs", "mpv",
                    "retroarch", "kdenlive", "blender", "inkscape", "xournalpp",
                    "antimicrox", "evince", "loupe", "openrgb", "picard", "dosbox",
                    "cec-client", "speaker-test",
                }
                try:
                    if cmd[0] in daemon_bins:
                        proc = subprocess.Popen(
                            [exe, *cmd[1:]],
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        exec_results.append({"cmd": cmd, "status": "started", "pid": proc.pid})
                    else:
                        proc = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, check=False, timeout=15)
                        out_txt = (proc.stdout or proc.stderr or "").strip()[:300]
                        exec_results.append({
                            "cmd": cmd,
                            "status": "ok" if proc.returncode == 0 else "error",
                            "returncode": proc.returncode,
                            "output": out_txt,
                        })
                except subprocess.TimeoutExpired:
                    exec_results.append({"cmd": cmd, "status": "timeout"})
                except OSError as exc:
                    exec_results.append({"cmd": cmd, "status": "error", "error": str(exc)})
    return {
        "tool": TOOL_ID,
        "preset": preset_id,
        "name": pr["name"],
        "params": params,
        "state_file": str(saved),
        "artifact_file": str(artifact_path),
        "commands": pr.get("commands", []),
        "executions": exec_results,
        "dry_run": dry_run,
    }


def disable_tool(home: Path, explicit: Path | None) -> dict[str, Any]:
    state = load_state(home, explicit)
    state["active"] = False
    saved = save_state(home, explicit, state)
    artifact_path = home / CONFIG_ARTIFACT_REL
    removed = False
    if artifact_path.exists():
        artifact_path.unlink()
        removed = True
    return {"tool": TOOL_ID, "active": False, "state_file": str(saved), "artifact_removed": removed}


def list_gui_domain_actions() -> list[dict[str, Any]]:
    parser = build_parser()
    std_cmds = {"status", "list", "list-presets", "apply", "disable", "export-config"}
    actions: list[dict[str, Any]] = []
    for act in getattr(parser, "_actions", []):
        choices = getattr(act, "choices", None)
        if isinstance(choices, dict):
            for cname, subp in choices.items():
                if cname in std_cmds:
                    continue
                opts: list[dict[str, Any]] = []
                for sa in getattr(subp, "_actions", []):
                    if not sa.option_strings or "-h" in sa.option_strings or "--json" in sa.option_strings:
                        continue
                    flag = sa.option_strings[-1]
                    is_bool = getattr(sa, "nargs", None) == 0
                    opts.append({
                        "flag": flag,
                        "help": str(getattr(sa, "help", "") or flag),
                        "default": "" if sa.default in (None, False, argparse.SUPPRESS) else str(sa.default),
                        "is_bool": is_bool,
                    })
                actions.append({"name": cname, "help": str(getattr(subp, "description", "") or cname), "options": opts})
    return actions


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[{TOOL_ID}] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioModuleApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(TOOL_TITLE)
            win.set_default_size(780, 540)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(
                Adw.WindowTitle(
                    title=TOOL_TITLE,
                    subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            tb.add_top_bar(hb)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            st = load_state(home, explicit)
            status_lbl = Gtk.Label(
                label=f"Status: {'Aktiv' if st.get('active') else 'Bereit'} | Preset: {st.get('preset')}",
                xalign=0,
            )
            status_lbl.add_css_class("title-4")
            status_lbl.set_wrap(True)
            box.append(status_lbl)

            grp = Adw.PreferencesGroup(title="1-Klick-Profile & Modi")
            for pid, pr in PRESETS.items():
                row = Adw.ActionRow(title=pr["name"], subtitle=pr["desc"])
                btn = Gtk.Button(label="Aktivieren")
                btn.set_valign(Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect(
                    "clicked",
                    lambda _b, k=pid: status_lbl.set_text(
                        f"Aktiviert: {apply_preset(home, explicit, k, {}, dry_run)['name']}"
                    ),
                )
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            off_btn = Gtk.Button(label="Deaktivieren / Zurücksetzen")
            off_btn.connect("clicked", lambda _b: (disable_tool(home, explicit), status_lbl.set_text("Deaktiviert & sauber zurückgesetzt.")))
            box.append(off_btn)

            # Live-Konfigurationsvorschau (echtes natives Zielformat)
            cfg_grp = Adw.PreferencesGroup(title="Aktive native Linux-Konfiguration")
            cfg_buf = Gtk.TextBuffer()
            cfg_buf.set_text(render_native_config(st.get("preset", DEFAULT_PRESET), st.get("params", {})))
            cfg_view = Gtk.TextView(buffer=cfg_buf, editable=False, monospace=True)
            cfg_view.set_top_margin(8)
            cfg_view.set_bottom_margin(8)
            cfg_view.set_left_margin(8)
            cfg_view.set_right_margin(8)
            cfg_grp.add(cfg_view)
            box.append(cfg_grp)

            # Domain-Aktions-Panel (alle echten Subcommands direkt in GTK4 bedienbar)
            domain_actions = list_gui_domain_actions()
            if domain_actions:
                out_buf = Gtk.TextBuffer()
                out_buf.set_text("Bereit — Domain-Aktion wählen und ausführen.")
                dom_grp = Adw.PreferencesGroup(title="Werkzeuge & Domain-Aktionen")
                for dact in domain_actions:
                    exp = Adw.ExpanderRow(title=dact["name"], subtitle=dact["help"])
                    entries: list[tuple[str, Any, bool]] = []
                    for opt in dact["options"]:
                        if opt["is_bool"]:
                            sw = Gtk.Switch(active=False, valign=Gtk.Align.CENTER)
                            orow = Adw.ActionRow(title=opt["flag"], subtitle=opt["help"])
                            orow.add_suffix(sw)
                            exp.add_row(orow)
                            entries.append((opt["flag"], sw, True))
                        else:
                            ent = Gtk.Entry(placeholder_text=opt["help"], text=opt["default"])
                            ent.set_hexpand(True)
                            orow = Adw.ActionRow(title=opt["flag"])
                            orow.add_suffix(ent)
                            exp.add_row(orow)
                            entries.append((opt["flag"], ent, False))
                    run_row = Adw.ActionRow(title=f"'{dact['name']}' ausführen")
                    run_btn = Gtk.Button(label="Ausführen", valign=Gtk.Align.CENTER)
                    run_btn.add_css_class("suggested-action")

                    def _exec_domain(_b: Any, cname: str = dact["name"], ents: list[tuple[str, Any, bool]] = entries) -> None:
                        argv_cmd = [sys.executable, str(Path(__file__).resolve()), cname]
                        html_out: str | None = None
                        for flg, wgt, is_b in ents:
                            if is_b:
                                if wgt.get_active():
                                    argv_cmd.append(flg)
                            else:
                                val = wgt.get_text().strip()
                                if val:
                                    argv_cmd.extend([flg, val])
                                    if flg == "--output" and val.lower().endswith(".html"):
                                        html_out = val
                        r = subprocess.run(argv_cmd, capture_output=True, text=True, check=False, timeout=30)
                        txt_out = (r.stdout or r.stderr or f"Exit-Code {r.returncode}").strip()
                        out_buf.set_text(txt_out)
                        status_lbl.set_text(f"{cname}: {'OK' if r.returncode == 0 else f'Fehler ({r.returncode})'}")
                        if html_out and r.returncode == 0 and shutil.which("xdg-open"):
                            subprocess.Popen(["xdg-open", html_out], start_new_session=True)

                    run_btn.connect("clicked", _exec_domain)
                    run_row.add_suffix(run_btn)
                    exp.add_row(run_row)
                    dom_grp.add(exp)
                box.append(dom_grp)
                out_grp = Adw.PreferencesGroup(title="Live-Ergebnis")
                out_view = Gtk.TextView(buffer=out_buf, editable=False, monospace=True)
                out_view.set_top_margin(8)
                out_view.set_bottom_margin(8)
                out_view.set_left_margin(8)
                out_view.set_right_margin(8)
                out_grp.add(out_view)
                box.append(out_grp)

            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            tb.set_content(sc)
            win.set_content(tb)
            win.present()

    return int(KosmioModuleApp().run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=TOOL_ID, description=f"{TOOL_TITLE} — {TOOL_SUBTITLE}")
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis für Benutzerkonfiguration")
    p.add_argument("--config-file", type=Path, default=None, help="Expliziter Pfad zur Zustandsdatei (JSON)")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Befehle ohne Dateien zu verändern")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4/Libadwaita-Oberfläche")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt aktuellen Zustand, Preset & verfügbare Werkzeuge")
    st.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ls = sub.add_parser("list", help="Listet alle verfügbaren Profile und Parameter auf")
    ls.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ap = sub.add_parser("apply", help="Aktiviert ein Preset und schreibt das Konfigurations-Artefakt")
    ap.add_argument("--preset", required=True, choices=sorted(PRESETS), help="Profil-ID")
    ap.add_argument("--set", action="append", default=[], help="Parameter-Override im Format KEY=VALUE")
    ap.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ds = sub.add_parser("disable", help="Deaktiviert das Profil und entfernt das Artefakt rückstandsfrei")
    ds.add_argument("--json", action="store_true", dest="as_json", help="JSON-Ausgabe")

    ex = sub.add_parser("export-config", help="Exportiert die generierte Linux-Konfiguration in eine Datei")
    ex.add_argument("--preset", choices=sorted(PRESETS), default=None, help="Preset-ID (Standard: aktives Preset)")
    ex.add_argument("--output", type=Path, required=True, help="Ausgabepfad")
    gn = sub.add_parser("generate", help="Synthetisiert echte 48-kHz-WAV-Testsignale (Sweep, Rosa Rauschen, Phase)")
    gn.add_argument("--kind", choices=("sine-sweep", "pink-noise", "polarity-check"), default="sine-sweep")
    gn.add_argument("--seconds", type=float, default=1.0)
    gn.add_argument("--output", type=Path, required=True)
    gn.add_argument("--json", action="store_true", dest="as_json")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)

    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        payload = {
            **st,
            "presets_count": len(PRESETS),
            "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS},
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Aktiv={st.get('active')} | Preset={st.get('preset')}")
        return 0

    if args.cmd == "list":
        items = [{"id": k, "name": v["name"], "desc": v["desc"], "params": v.get("params", {})} for k, v in PRESETS.items()]
        print(json.dumps(items, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" - {i['id']}: {i['name']}" for i in items))
        return 0

    if args.cmd == "apply":
        overrides: dict[str, Any] = {}
        for kv in args.set:
            if "=" in kv:
                k, v = kv.split("=", 1)
                overrides[k.strip()] = v.strip()
        res = apply_preset(args.home, args.config_file, args.preset, overrides, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Aktiviert: {res['name']} -> {res['artifact_file']}")
        return 0

    if args.cmd == "disable":
        res = disable_tool(args.home, args.config_file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Deaktiviert.")
        return 0

    if args.cmd == "export-config":
        st = load_state(args.home, args.config_file)
        pid = args.preset or st.get("preset") or DEFAULT_PRESET
        params = dict(PRESETS[pid].get("params", {}))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_native_config(pid, params), encoding="utf-8", newline="\n")
        print(f"[{TOOL_ID}] Konfiguration exportiert: {args.output}")
        return 0

    if args.cmd == "generate":
        import math, random, struct, wave
        sr = 48000
        n = max(1000, int(args.seconds * sr))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        frames = bytearray()
        if args.kind == "sine-sweep":
            k = math.log(200.0 / 20.0) / max(0.1, args.seconds)
            for i in range(n):
                v = int(0.35 * 32767 * math.sin(2.0 * math.pi * 20.0 * (math.exp(k * (i / sr)) - 1.0) / k))
                frames.extend(struct.pack("<hh", v, v))
        elif args.kind == "pink-noise":
            rng = random.Random(42)
            b0 = b1 = b2 = 0.0
            for _ in range(n):
                w = rng.uniform(-1.0, 1.0)
                b0 = 0.997 * b0 + w * 0.029; b1 = 0.985 * b1 + w * 0.032; b2 = 0.950 * b2 + w * 0.048
                v = max(-32767, min(32767, int((b0 + b1 + b2 + w * 0.05) * 18000)))
                frames.extend(struct.pack("<hh", v, v))
        else:
            half = n // 2
            for i in range(n):
                s = int(0.35 * 32767 * math.sin(2.0 * math.pi * 440.0 * i / sr))
                frames.extend(struct.pack("<hh", s, s if i < half else -s))
        with wave.open(str(args.output), "wb") as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(bytes(frames))
        res = {"kind": args.kind, "output": str(args.output), "bytes": args.output.stat().st_size, "sample_rate": sr}
        print(json.dumps(res, indent=2) if args.as_json else f"[ToneGen] WAV erstellt: {args.output}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

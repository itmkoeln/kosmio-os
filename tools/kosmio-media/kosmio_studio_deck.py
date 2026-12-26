#!/usr/bin/env python3
"""
Kosmio Studio-Deck — Lokales HTML5-Touch-StreamDeck & Allowlist-HTTP-Server fürs Heimnetz (0 Cloud)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import http.server
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOL_ID = "kosmio-studio-deck"
TOOL_TITLE = "Kosmio Studio-Deck (Digitales StreamDeck)"
TOOL_SUBTITLE = "Lokaler Touch-Webclient im Heimnetz (ohne App) für OBS, VAC, RNNoise, Soundboard & Szenen"
APP_ID = "org.kosmio.StudioDeck"
DEPENDENCY_BINS = ["kosmio-scenes", "kosmio-soundboard"]
DEFAULT_PRESET = "stream-15key"
CONFIG_ARTIFACT_REL = ".config/kosmio/studio-deck.conf"

# Strikte Allowlist sicherer Kosmio-Aktionen (kein beliebiges Shell-Ausführen!)
DECK_PADS: list[dict[str, Any]] = [
    {"id": "mic-mute", "label": "Mikro Stumm", "color": "#FF5252", "cmd": ["kosmio-meeting", "mic-mute", "--state", "toggle"]},
    {"id": "rnnoise", "label": "KI-Mikro AN", "color": "#00E5FF", "cmd": ["kosmio-rnnoise", "enable", "--vad", "50"]},
    {"id": "scene-work", "label": "Szene Arbeit", "color": "#448AFF", "cmd": ["kosmio-scenes", "activate", "--scene", "work"]},
    {"id": "scene-game", "label": "Szene Gaming", "color": "#7C4DFF", "cmd": ["kosmio-scenes", "activate", "--scene", "gaming"]},
    {"id": "scene-studio", "label": "Szene Studio", "color": "#00E676", "cmd": ["kosmio-scenes", "activate", "--scene", "studio"]},
    {"id": "space-stream", "label": "Livestream Space", "color": "#FF6D00", "cmd": ["kosmio-spaces", "switch", "--id", "livestream"]},
    {"id": "dnd-on", "label": "DND An", "color": "#FFB300", "cmd": ["kosmio-notify", "dnd", "--state", "on"]},
    {"id": "dnd-off", "label": "DND Aus", "color": "#69F0AE", "cmd": ["kosmio-notify", "dnd", "--state", "off"]},
    {"id": "clip-clear", "label": "Clip Leeren", "color": "#E040FB", "cmd": ["kosmio-spaces", "reset-clipboard"]},
    {"id": "teleprompter", "label": "Teleprompter", "color": "#26C6DA", "cmd": ["kosmio-meeting", "teleprompter"]},
    {"id": "stage-live", "label": "Stage LIVE", "color": "#FF4081", "cmd": ["kosmio-stage", "start"]},
    {"id": "curtain", "label": "OLED Vorhang", "color": "#536DFE", "cmd": ["kosmio-curtain", "apply", "--preset", "secondary-blackout"]},
]
PAD_MAP = {p["id"]: p for p in DECK_PADS}

PRESETS: dict[str, dict[str, Any]] = {
    "stream-15key": {
        "name": "15-Tasten Stream-Regiepult (LAN Port 8765)",
        "desc": "Touch-Kacheln für OBS-Szenen, Mikro-Mute, Soundboard-Pads & Instant-Replay.",
        "params": {"bind": "0.0.0.0", "port": 8765, "grid": "5x3", "pin_auth": True},
        "commands": [["kosmio-scenes", "status"]],
    },
    "meeting-9key": {
        "name": "9-Tasten Homeoffice & Teleprompter-Deck",
        "desc": "Große Tasten für Kamera-Bokeh, Mikro-Stumm, DND & Teleprompter-Tempo.",
        "params": {"bind": "0.0.0.0", "port": 8765, "grid": "3x3", "pin_auth": True},
        "commands": [["kosmio-scenes", "status"]],
    },
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def state_path_for(home: Path, explicit: Path | None) -> Path:
    return explicit if explicit is not None else home / ".config" / "kosmio" / f"{TOOL_ID}.json"


def load_state(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = state_path_for(home, explicit)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"tool": TOOL_ID, "active": False, "preset": DEFAULT_PRESET, "params": dict(PRESETS[DEFAULT_PRESET]["params"]), "updated_at": None}


def save_state(home: Path, explicit: Path | None, state: dict[str, Any]) -> Path:
    path = state_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _now_iso()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def render_touch_html(pin_required: bool = False) -> str:
    cards = "\n".join(
        f'<button class="pad" style="--c:{p["color"]}" onclick="triggerPad(\'{p["id"]}\')">{html.escape(p["label"])}</button>'
        for p in DECK_PADS
    )
    pin_html = '<input id="pin" type="password" placeholder="PIN" style="padding:8px;border-radius:8px;border:1px solid #334;background:#0d1424;color:#fff">' if pin_required else ""
    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>Kosmio Studio-Deck</title>
<style>
  body {{ margin:0; font-family:system-ui,sans-serif; background:#070c16; color:#eaf2ff; padding:16px; }}
  header {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; gap:10px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(130px,1fr)); gap:12px; }}
  .pad {{ height:104px; border-radius:16px; border:2px solid var(--c); background:#111a2e; color:#fff; font-size:1rem; font-weight:700; cursor:pointer; box-shadow:0 0 14px color-mix(in srgb,var(--c) 35%,transparent); }}
  .pad:active {{ transform:scale(0.95); background:var(--c); color:#051018; }}
  #log {{ margin-top:14px; font-family:monospace; color:#64ffda; font-size:.85rem; }}
  footer {{ margin-top:16px; font-size:.75rem; opacity:.65; }}
</style>
</head>
<body>
<header><strong>Kosmio Studio-Deck (LAN Touch)</strong>{pin_html}</header>
<div class="grid">
{cards}
</div>
<div id="log">Bereit — tippe eine Kachel an.</div>
<footer>Copyright &copy; 2026 Thomas Müller (itm) • 100 % Lokal im Heimnetz</footer>
<script>
async function triggerPad(id) {{
  const pinEl = document.getElementById('pin');
  const r = await fetch('/api/trigger', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pad:id, pin:pinEl?pinEl.value:''}}) }});
  const d = await r.json();
  document.getElementById('log').textContent = `[${{d.status}}] ${{id}} -> ${{(d.cmd||[]).join(' ')}}`;
}}
</script>
</body>
</html>
"""


def execute_pad(pad_id: str, dry_run: bool) -> dict[str, Any]:
    pad = PAD_MAP.get(pad_id)
    if not pad:
        raise ValueError(f"Unbekanntes Pad: {pad_id}")
    cmd = list(pad["cmd"])
    if dry_run:
        return {"pad": pad_id, "cmd": cmd, "status": "dry-run"}
    exe = shutil.which(cmd[0])
    if not exe:
        return {"pad": pad_id, "cmd": cmd, "status": "not-installed"}
    subprocess.Popen([exe, *cmd[1:]])
    return {"pad": pad_id, "cmd": cmd, "status": "triggered"}


def serve_deck(bind: str, port: int, pin: str, dry_run: bool) -> int:
    html_bytes = render_touch_html(pin_required=bool(pin)).encode("utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html_bytes)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self) -> None:
            if self.path != "/api/trigger":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if pin and body.get("pin") != pin:
                self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "forbidden"}).encode("utf-8"))
                return
            try:
                res = execute_pad(str(body.get("pad", "")), dry_run)
                self.send_response(200)
            except ValueError as err:
                res = {"status": f"error:{err}"}
                self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(res).encode("utf-8"))

        def log_message(self, _fmt: str, *_args: Any) -> None:
            return

    server = http.server.ThreadingHTTPServer((bind, port), Handler)
    print(f"[Studio-Deck] Läuft lokal auf http://{bind}:{port}/ (Strg+C zum Beenden)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def render_native_config(preset_id: str, params: dict[str, Any]) -> str:
    pr = PRESETS[preset_id]
    lines = [f"# {TOOL_TITLE} — {pr['name']}", "# Copyright © 2026 Thomas Müller (itm)", f"# Preset: {preset_id}", ""]
    for k, v in sorted(params.items()):
        lines.append(f"{k}={v}")
    return "\n".join(lines) + "\n"


def apply_preset(home: Path, explicit: Path | None, preset_id: str, overrides: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    pr = PRESETS[preset_id]
    params = dict(pr["params"])
    params.update(overrides)
    st = load_state(home, explicit)
    st.update({"active": True, "preset": preset_id, "preset_name": pr["name"], "params": params})
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    if not dry_run:
        art.parent.mkdir(parents=True, exist_ok=True)
        art.write_text(render_native_config(preset_id, params), encoding="utf-8", newline="\n")
    return {"tool": TOOL_ID, "preset": preset_id, "name": pr["name"], "params": params, "state_file": str(saved), "artifact_file": str(art), "dry_run": dry_run}


def disable_tool(home: Path, explicit: Path | None) -> dict[str, Any]:
    st = load_state(home, explicit)
    st["active"] = False
    saved = save_state(home, explicit, st)
    art = home / CONFIG_ARTIFACT_REL
    removed = False
    if art.exists():
        art.unlink()
        removed = True
    return {"tool": TOOL_ID, "active": False, "state_file": str(saved), "artifact_removed": removed}


def launch_gui(home: Path, explicit: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title(TOOL_TITLE)
            win.set_default_size(780, 540)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title=TOOL_TITLE, subtitle=f"{TOOL_SUBTITLE} — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            lbl = Gtk.Label(label=f"{len(DECK_PADS)} sichere Allowlist-Touch-Kacheln bereit für Tablet & Smartphone im LAN.", xalign=0)
            box.append(lbl)
            grp = Adw.PreferencesGroup(title="Touch-Kacheln direkt testen")
            for pad in DECK_PADS[:8]:
                row = Adw.ActionRow(title=pad["label"], subtitle=" ".join(pad["cmd"]))
                btn = Gtk.Button(label="Auslösen", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, pid=pad["id"]: lbl.set_text(str(execute_pad(pid, dry_run))))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            tb.set_content(sc)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog=TOOL_ID, description=f"{TOOL_TITLE} — {TOOL_SUBTITLE}")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--config-file", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    for name in ("status", "list", "disable"):
        sp = sub.add_parser(name)
        sp.add_argument("--json", action="store_true", dest="as_json")

    ap = sub.add_parser("apply")
    ap.add_argument("--preset", required=True, choices=sorted(PRESETS))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--json", action="store_true", dest="as_json")

    ex = sub.add_parser("export-config")
    ex.add_argument("--preset", choices=sorted(PRESETS), default=None)
    ex.add_argument("--output", type=Path, required=True)

    ru = sub.add_parser("render-ui", help="Exportiert die responsive HTML5-Touch-Oberfläche")
    ru.add_argument("--output", type=Path, required=True)
    ru.add_argument("--pin", action="store_true")

    sv = sub.add_parser("serve", help="Startet den lokalen LAN-Touch-Webserver")
    sv.add_argument("--bind", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--pin", default="")

    tr = sub.add_parser("trigger", help="Löst ein Allowlist-Pad direkt aus")
    tr.add_argument("--pad", required=True, choices=sorted(PAD_MAP))
    tr.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home, args.config_file, args.dry_run)
    if not args.cmd or args.cmd == "status":
        st = load_state(args.home, args.config_file)
        out = {**st, "pads_count": len(DECK_PADS), "presets_count": len(PRESETS), "tools_available": {b: bool(shutil.which(b)) for b in DEPENDENCY_BINS}, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2, ensure_ascii=False) if getattr(args, "as_json", False) else f"[{TOOL_ID}] Pads={len(DECK_PADS)}")
        return 0
    if args.cmd == "list":
        items = [{"id": k, "name": v["name"], "desc": v["desc"], "params": v["params"]} for k, v in PRESETS.items()]
        print(json.dumps(items, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" - {i['id']}: {i['name']}" for i in items))
        return 0
    if args.cmd == "apply":
        ov = {kv.split("=", 1)[0].strip(): kv.split("=", 1)[1].strip() for kv in args.set if "=" in kv}
        res = apply_preset(args.home, args.config_file, args.preset, ov, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Aktiviert: {res['name']}")
        return 0
    if args.cmd == "disable":
        res = disable_tool(args.home, args.config_file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] Deaktiviert.")
        return 0
    if args.cmd == "export-config":
        st = load_state(args.home, args.config_file)
        pid = args.preset or st.get("preset") or DEFAULT_PRESET
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_native_config(pid, dict(PRESETS[pid]["params"])), encoding="utf-8", newline="\n")
        return 0
    if args.cmd == "render-ui":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_touch_html(args.pin), encoding="utf-8", newline="\n")
        print(f"[{TOOL_ID}] Touch-UI geschrieben: {args.output}")
        return 0
    if args.cmd == "serve":
        return serve_deck(args.bind, args.port, args.pin, args.dry_run)
    if args.cmd == "trigger":
        res = execute_pad(args.pad, args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[{TOOL_ID}] {res['pad']}: {res['status']}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

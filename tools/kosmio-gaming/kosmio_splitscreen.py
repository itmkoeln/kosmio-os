#!/usr/bin/env python3
"""
Kosmio SplitScreen — Lokaler Couch-Koop (Nucleus-Co-op-Stil) via Gamescope + isolierte Wine-Prefixes
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

LAYOUTS = {
    "side-by-side": {"name": "Nebeneinander (2× 960×1080 auf 1080p / 2× 1920×2160 auf 4K)", "p1": (1920, 2160), "p2": (1920, 2160)},
    "top-bottom": {"name": "Übereinander (2× 3840×1080)", "p1": (3840, 1080), "p2": (3840, 1080)},
    "dual-monitor": {"name": "Dual-Monitor (Spieler 1 Monitor A, Spieler 2 Monitor B)", "p1": (1920, 1080), "p2": (1920, 1080)},
}


def _slug(val: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", val.strip().lower()).strip("-") or "coop"


def create_session(home: Path, name: str, exe: str, layout: str) -> dict[str, Any]:
    skey = _slug(name)
    lay = LAYOUTS[layout]
    base = home / ".local" / "share" / "kosmio" / "splitscreen" / skey
    base.mkdir(parents=True, exist_ok=True)
    w1, h1 = lay["p1"]
    w2, h2 = lay["p2"]
    script = base / f"launch-{skey}-coop.sh"
    content = (
        "#!/usr/bin/env bash\n"
        f"# Kosmio SplitScreen Couch-Koop Starter ({name} / {layout})\n"
        "# Copyright © 2026 Thomas Müller (itm)\n"
        "set -euo pipefail\n"
        f'PREFIX_P1="{base}/prefix_p1"\n'
        f'PREFIX_P2="{base}/prefix_p2"\n'
        'mkdir -p "$PREFIX_P1" "$PREFIX_P2"\n'
        f'WINEPREFIX="$PREFIX_P1" SDL_GAMECONTROLLER_USE_BUTTON_LABELS=1 gamescope -W {w1} -H {h1} -- wine "{exe}" &\n'
        "sleep 3\n"
        f'WINEPREFIX="$PREFIX_P2" SDL_GAMECONTROLLER_USE_BUTTON_LABELS=1 gamescope -W {w2} -H {h2} -- wine "{exe}" &\n'
        "wait\n"
    )
    script.write_text(content, encoding="utf-8", newline="\n")
    try:
        os.chmod(script, 0o755)
    except OSError:
        pass
    meta = {"session": skey, "name": name, "exe": exe, "layout": layout, "launcher_script": str(script), "prefix_p1": str(base / "prefix_p1"), "prefix_p2": str(base / "prefix_p2")}
    (base / "session.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta


def launch_gui(home: Path) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Splitscreen")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio SplitScreen — Lokaler Couch-Koop")
            win.set_default_size(760, 480)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio SplitScreen", subtitle="2 isolierte Gamescope-/Wine-Instanzen für Couch-Koop — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            n_e = Gtk.Entry(placeholder_text="Spielname (z. B. Borderlands2)")
            x_e = Gtk.Entry(placeholder_text="Pfad zur Spiel-.exe")
            lbl = Gtk.Label(label="Erstellt 2 getrennte Wine-Prefixes + Gamescope-Starter für 2 Gamepads.", xalign=0)
            btn = Gtk.Button(label="SplitScreen-Session erzeugen")
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _b: lbl.set_text(f"Starter erstellt: {create_session(home, n_e.get_text(), x_e.get_text(), 'side-by-side')['launcher_script']}") if n_e.get_text().strip() and x_e.get_text().strip() else lbl.set_text("Bitte Spielname & .exe angeben."))
            for w in (n_e, x_e, btn, lbl):
                box.append(w)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-splitscreen", description="Kosmio SplitScreen — Lokaler Couch-Koop über Gamescope & Wine")
    p.add_argument("--home", type=Path, default=Path.home())
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    cr = sub.add_parser("create-session", help="Erstellt eine 2-Spieler-SplitScreen-Session inkl. Launcher-Skript")
    cr.add_argument("--name", required=True)
    cr.add_argument("--exe", required=True)
    cr.add_argument("--layout", choices=sorted(LAYOUTS), default="side-by-side")
    cr.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui(args.home)
    if not args.cmd or args.cmd == "status":
        out = {"layouts": sorted(LAYOUTS), "gamescope": bool(shutil.which("gamescope")), "wine": bool(shutil.which("wine")), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[SplitScreen] Layouts={out['layouts']}")
        return 0
    if args.cmd == "create-session":
        res = create_session(args.home, args.name, args.exe, args.layout)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[SplitScreen] Starter: {res['launcher_script']}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

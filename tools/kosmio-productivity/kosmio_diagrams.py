#!/usr/bin/env python3
"""
Kosmio OS Mindmap- & Flussdiagramm-Studio (kosmio-diagrams)

Strukturierte Ideen, Projektpläne & Architektur-Diagramme aus offiziellen Arch-Extra-Paketen:
  - VYM (`vym` — View Your Mind): Interaktive Mindmaps mit Export nach PDF, HTML & Bild
  - Graphviz (`dot`): Rendert .dot-Flussdiagramme & Organigramme präzise nach SVG, PNG & PDF
  - 1-Klick-Vorlagen (Projekt-Flowchart, Organigramm, System-Architektur) + GTK4-GUI
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DOT_TEMPLATES: dict[str, str] = {
    "flowchart": (
        'digraph KosmioFlow {\n'
        '  rankdir=LR;\n'
        '  node [shape=box, style="rounded,filled", fillcolor="#121b2e", fontcolor="#eaf2ff", color="#00D4FF"];\n'
        '  Idee -> Planung -> Umsetzung -> Audit -> Release;\n'
        '}\n'
    ),
    "orgchart": (
        'digraph KosmioOrg {\n'
        '  node [shape=box, style="rounded,filled", fillcolor="#121b2e", fontcolor="#eaf2ff", color="#00E676"];\n'
        '  Leitung -> { Entwicklung Design Betrieb };\n'
        '  Entwicklung -> { Frontend Backend QA };\n'
        '}\n'
    ),
    "architecture": (
        'digraph KosmioArch {\n'
        '  rankdir=TB;\n'
        '  node [shape=box, style="rounded,filled", fillcolor="#0d1424", fontcolor="#eaf2ff", color="#7C4DFF"];\n'
        '  "COSMIC Desktop" -> "Kosmio Control Center";\n'
        '  "Kosmio Control Center" -> { "Multi-OS Subsysteme" "Btrfs A/B" "PipeWire Studio" };\n'
        '}\n'
    ),
}


def cmd_write_template(template: str, out_dot: Path, dry_run: bool) -> int:
    print(f"[Diagrams] Erzeuge Vorlage '{template}' -> {out_dot}")
    if dry_run:
        return 0
    out_dot.parent.mkdir(parents=True, exist_ok=True)
    out_dot.write_text(DOT_TEMPLATES[template], encoding="utf-8", newline="\n")
    print(f"[Diagrams] Gespeichert: {out_dot}")
    return 0


def cmd_render(inp: Path, out: Path, fmt: str, dry_run: bool) -> int:
    cmd = ["dot", f"-T{fmt}", str(inp), "-o", str(out)]
    print(f"[Diagrams/Graphviz] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("dot"):
        print("[FEHLER] graphviz (dot) ist nicht installiert.", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode


def cmd_vym(map_file: Path | None, dry_run: bool) -> int:
    args = ["vym"] + ([str(map_file)] if map_file else [])
    print(f"[Diagrams] Starte {' '.join(args)}...")
    if dry_run:
        return 0
    exe = shutil.which("vym")
    if not exe:
        print("[FEHLER] vym ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe] + ([str(map_file)] if map_file else []),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Mindmap- & Flussdiagramm-Studio",
        "vym_installed": bool(shutil.which("vym")),
        "graphviz_installed": bool(shutil.which("dot")),
        "templates": sorted(DOT_TEMPLATES.keys()),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Mindmap- & Flussdiagramm-Studio ===")
    print(f"VYM (Mindmaps)   : {'OK' if payload['vym_installed'] else 'Im ISO enthalten'}")
    print(f"Graphviz (dot)   : {'OK' if payload['graphviz_installed'] else 'Im ISO enthalten'}")
    print(f"Vorlagen         : {', '.join(payload['templates'])}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioDiagramsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Diagrams")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Mindmap- & Flussdiagramm-Studio")
            win.set_default_size(840, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Mindmap- & Diagramm-Studio",
                    subtitle="VYM (Interaktive Mindmaps) • Graphviz (.dot → SVG/PNG/PDF)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_vym = Gtk.Button(label="VYM Mindmap-Editor öffnen")
            b_vym.add_css_class("suggested-action")
            b_vym.connect("clicked", lambda _b: cmd_vym(None, False))
            self.dd_tpl = Gtk.DropDown.new_from_strings(sorted(DOT_TEMPLATES.keys()))
            b_tpl = Gtk.Button(label="Vorlage laden")
            b_tpl.connect("clicked", self._on_load_tpl)
            b_ren = Gtk.Button(label="Als SVG rendern")
            b_ren.connect("clicked", self._on_render)
            for w in (b_vym, self.dd_tpl, b_tpl, b_ren):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.NONE)
            self.buf = tv.get_buffer()
            self.buf.set_text(DOT_TEMPLATES["flowchart"])
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_load_tpl(self, _b: Any) -> None:
            keys = sorted(DOT_TEMPLATES.keys())
            k = keys[int(self.dd_tpl.get_selected())]
            self.buf.set_text(DOT_TEMPLATES[k])

        def _on_render(self, _b: Any) -> None:
            out_dir = Path.home() / "Dokumente" / "Diagramme"
            out_dir.mkdir(parents=True, exist_ok=True)
            dot_file = out_dir / "kosmio-diagram.dot"
            svg_file = out_dir / "kosmio-diagram.svg"
            text = self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), True)
            dot_file.write_text(text, encoding="utf-8", newline="\n")
            rc = cmd_render(dot_file, svg_file, "svg", False)
            self.lbl.set_text(f"Gerendert: {svg_file}" if rc == 0 else f"Render-Fehler (Exit {rc}).")
            if rc == 0 and shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(svg_file)], start_new_session=True)

    return int(KosmioDiagramsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-diagrams",
        description="Kosmio OS Mindmap- & Flussdiagramm-Studio (VYM & Graphviz)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Diagramm-Studio öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von VYM & Graphviz anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_vy = sub.add_parser("vym", help="VYM Mindmap-Editor öffnen")
    p_vy.add_argument("--file", type=Path, default=None)

    p_tp = sub.add_parser("template", help="Graphviz .dot-Vorlage speichern")
    p_tp.add_argument("--name", choices=sorted(DOT_TEMPLATES.keys()), default="flowchart")
    p_tp.add_argument("--output", type=Path, required=True)

    p_rn = sub.add_parser("render", help=".dot-Diagramm nach SVG, PNG oder PDF rendern")
    p_rn.add_argument("--input", type=Path, required=True)
    p_rn.add_argument("--output", type=Path, required=True)
    p_rn.add_argument("--format", choices=["svg", "png", "pdf"], default="svg")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Diagrams] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "vym":
        return cmd_vym(args.file.expanduser() if args.file else None, args.dry_run)
    if args.command == "template":
        return cmd_write_template(args.name, args.output.expanduser(), args.dry_run)
    if args.command == "render":
        return cmd_render(args.input.expanduser(), args.output.expanduser(), args.format, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

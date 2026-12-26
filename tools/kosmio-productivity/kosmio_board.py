#!/usr/bin/env python3
"""
Kosmio OS Whiteboard — Digitales Tafel- & Skizzenbrett (kosmio-board)

Leichtgewichtiges GTK4/Cairo-Whiteboard für Meetings, Schule/Uni, Beamer & Grafiktabletts:
  - Werkzeuge: Freihand-Stift (`pen`), Textmarker (`highlighter`), Linie/Pfeil (`arrow`), Rechteck (`rect`), Text (`text`)
  - Hintergründe: Dunkle Tafel (`dark`), Weißes Whiteboard (`light`), Punktraster (`dots`), Karopapier (`grid`)
  - Mehrseitige Boards (Folien hinzufügen, blättern, Undo/Redo, JSON-Projektdatei `.kboard.json`)
  - 1-Klick-Export: Vektor-SVG (pro Seite), PNG-Serie (via `rsvg-convert`/`cairo`) oder mehrseitiges PDF (komplett ohne Extra-Pakete!)
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

BACKGROUNDS: dict[str, dict[str, str]] = {
    "dark": {"label": "Dunkle Tafel", "fill": "#0d1424", "grid": "#1e2c48", "default_ink": "#00E5FF"},
    "light": {"label": "Weißes Whiteboard", "fill": "#f8fafc", "grid": "#cbd5e1", "default_ink": "#0f172a"},
    "dots": {"label": "Punktraster (Hell)", "fill": "#ffffff", "grid": "#94a3b8", "default_ink": "#1e293b"},
    "grid": {"label": "Karopapier (Tafel)", "fill": "#0b1917", "grid": "#1b3b36", "default_ink": "#69F0AE"},
}

TOOLS: tuple[str, ...] = ("pen", "highlighter", "arrow", "rect", "text")
PALETTE: list[tuple[str, str]] = [
    ("Cyan", "#00E5FF"),
    ("Smaragd", "#00E676"),
    ("Gold", "#FFD600"),
    ("Koralle", "#FF5252"),
    ("Violett", "#D500F9"),
    ("Weiß", "#FFFFFF"),
    ("Tinte", "#0F172A"),
]


def default_boards_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Dokumente" / "Kosmio-Whiteboards"


def _safe_slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()).strip("-") or "whiteboard"


def new_board_doc(title: str, background: str = "dark", width: int = 1920, height: int = 1080) -> dict[str, Any]:
    bg = background if background in BACKGROUNDS else "dark"
    return {
        "format": "kosmio-board-v1",
        "title": title.strip() or "Unbenanntes Whiteboard",
        "width": int(width),
        "height": int(height),
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "pages": [{"name": "Folie 1", "background": bg, "strokes": []}],
    }


def load_board(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_board(doc: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def render_page_svg(page: dict[str, Any], width: int = 1920, height: int = 1080) -> str:
    bg_key = str(page.get("background", "dark"))
    bg = BACKGROUNDS.get(bg_key, BACKGROUNDS["dark"])
    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'  <rect width="{width}" height="{height}" fill="{bg["fill"]}"/>',
    ]
    if bg_key == "grid":
        for x in range(0, width + 1, 48):
            lines.append(f'  <line x1="{x}" y1="0" x2="{x}" y2="{height}" stroke="{bg["grid"]}" stroke-width="1"/>')
        for y in range(0, height + 1, 48):
            lines.append(f'  <line x1="0" y1="{y}" x2="{width}" y2="{y}" stroke="{bg["grid"]}" stroke-width="1"/>')
    elif bg_key == "dots":
        for x in range(40, width, 48):
            for y in range(40, height, 48):
                lines.append(f'  <circle cx="{x}" cy="{y}" r="1.6" fill="{bg["grid"]}"/>')

    for st in page.get("strokes", []):
        tool = str(st.get("tool", "pen"))
        color = str(st.get("color", bg["default_ink"]))
        size = float(st.get("size", 4.0))
        pts = st.get("points") or []
        opacity = "0.35" if tool == "highlighter" else "1.0"
        if tool in ("pen", "highlighter") and len(pts) >= 2:
            d = "M " + " L ".join(f"{float(p[0]):.1f} {float(p[1]):.1f}" for p in pts)
            lines.append(
                f'  <path d="{d}" fill="none" stroke="{html.escape(color)}" stroke-width="{size:.1f}" '
                f'stroke-linecap="round" stroke-linejoin="round" stroke-opacity="{opacity}"/>'
            )
        elif tool == "arrow" and len(pts) >= 2:
            x1, y1 = float(pts[0][0]), float(pts[0][1])
            x2, y2 = float(pts[-1][0]), float(pts[-1][1])
            ang = math.atan2(y2 - y1, x2 - x1)
            hlen = max(14.0, size * 4.0)
            ax1, ay1 = x2 - hlen * math.cos(ang - 0.45), y2 - hlen * math.sin(ang - 0.45)
            ax2, ay2 = x2 - hlen * math.cos(ang + 0.45), y2 - hlen * math.sin(ang + 0.45)
            lines.append(f'  <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{html.escape(color)}" stroke-width="{size:.1f}" stroke-linecap="round"/>')
            lines.append(f'  <polygon points="{x2:.1f},{y2:.1f} {ax1:.1f},{ay1:.1f} {ax2:.1f},{ay2:.1f}" fill="{html.escape(color)}"/>')
        elif tool == "rect" and len(pts) >= 2:
            x1, y1 = float(pts[0][0]), float(pts[0][1])
            x2, y2 = float(pts[-1][0]), float(pts[-1][1])
            rx, ry = min(x1, x2), min(y1, y2)
            rw, rh = abs(x2 - x1), abs(y2 - y1)
            lines.append(f'  <rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="8" fill="none" stroke="{html.escape(color)}" stroke-width="{size:.1f}"/>')
        elif tool == "text" and pts:
            tx, ty = float(pts[0][0]), float(pts[0][1])
            txt = html.escape(str(st.get("text", "")))
            fsize = max(18.0, size * 6.0)
            lines.append(f'  <text x="{tx:.1f}" y="{ty:.1f}" fill="{html.escape(color)}" font-family="sans-serif" font-size="{fsize:.1f}" font-weight="600">{txt}</text>')
    lines.append("</svg>\n")
    return "\n".join(lines)


def _hex_to_rgb01(h: str) -> tuple[float, float, float]:
    c = h.lstrip("#")
    if len(c) != 6:
        return (1.0, 1.0, 1.0)
    return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)


def export_board_pdf(doc: dict[str, Any], out_pdf: Path) -> None:
    """Reiner, abhängigkeitsfreier mehrseitiger Vektor-PDF-1.4-Exporter für Kosmio Whiteboards."""
    w = int(doc.get("width", 1920))
    h = int(doc.get("height", 1080))
    pw, ph = 842.0, 595.0  # A4 Querformat in Punkten
    sx, sy = pw / max(1, w), ph / max(1, h)
    pages = doc.get("pages") or [{"name": "Folie 1", "background": "dark", "strokes": []}]

    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    catalog_id = add_obj(b"")  # Platzhalter 1
    pages_id = add_obj(b"")    # Platzhalter 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for pg in pages:
        bg_key = str(pg.get("background", "dark"))
        bg = BACKGROUNDS.get(bg_key, BACKGROUNDS["dark"])
        br, bgr, bb = _hex_to_rgb01(bg["fill"])
        ops: list[str] = [f"{br:.3f} {bgr:.3f} {bb:.3f} rg 0 0 {pw:.1f} {ph:.1f} re f"]
        for st in pg.get("strokes", []):
            tool = str(st.get("tool", "pen"))
            r, g, b = _hex_to_rgb01(str(st.get("color", bg["default_ink"])))
            lw = max(0.8, float(st.get("size", 4.0)) * sx)
            pts = st.get("points") or []
            if tool in ("pen", "highlighter", "arrow") and len(pts) >= 2:
                ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w 1 J 1 j")
                x0, y0 = float(pts[0][0]) * sx, ph - float(pts[0][1]) * sy
                ops.append(f"{x0:.1f} {y0:.1f} m")
                for p in pts[1:]:
                    ops.append(f"{float(p[0]) * sx:.1f} {ph - float(p[1]) * sy:.1f} l")
                ops.append("S")
            elif tool == "rect" and len(pts) >= 2:
                x1, y1 = float(pts[0][0]) * sx, ph - float(pts[0][1]) * sy
                x2, y2 = float(pts[-1][0]) * sx, ph - float(pts[-1][1]) * sy
                ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w {min(x1, x2):.1f} {min(y1, y2):.1f} {abs(x2 - x1):.1f} {abs(y2 - y1):.1f} re S")
            elif tool == "text" and pts:
                tx, ty = float(pts[0][0]) * sx, ph - float(pts[0][1]) * sy
                safe_t = str(st.get("text", "")).encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                ops.append(f"BT /F1 18 Tf {r:.3f} {g:.3f} {b:.3f} rg {tx:.1f} {ty:.1f} Td ({safe_t}) Tj ET")
        stream_bytes = ("\n".join(ops) + "\n").encode("latin-1")
        cont_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"endstream")
        pid = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {pw:.0f} {ph:.0f}] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {cont_id} 0 R >>".encode("ascii")
        )
        page_ids.append(pid)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objs[pages_id - 1] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [ {kids} ] >>".encode("ascii")

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objs, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.write_bytes(bytes(buf))


def cmd_new(title: str, background: str, out_file: Path | None, home: Path | None) -> int:
    dest = out_file or (default_boards_dir(home) / f"{_safe_slug(title)}.kboard.json")
    doc = new_board_doc(title, background)
    save_board(doc, dest)
    print(f"[Board] Neues Whiteboard erstellt: {dest} (Hintergrund: {background})")
    return 0


def cmd_add_stroke(board_file: Path, page_idx: int, tool: str, color: str, size: float, points_raw: str, text: str) -> int:
    doc = load_board(board_file)
    while len(doc["pages"]) <= page_idx:
        doc["pages"].append({"name": f"Folie {len(doc['pages']) + 1}", "background": doc["pages"][0]["background"], "strokes": []})
    pts: list[list[float]] = []
    for pair in points_raw.split(";"):
        if "," in pair:
            xs, ys = pair.split(",", 1)
            pts.append([float(xs.strip()), float(ys.strip())])
    doc["pages"][page_idx]["strokes"].append({"tool": tool, "color": color, "size": float(size), "points": pts, "text": text})
    save_board(doc, board_file)
    print(f"[Board] Element ({tool}) auf Folie {page_idx + 1} gespeichert ({board_file}).")
    return 0


def cmd_export(board_file: Path, fmt: str, out_path: Path) -> int:
    doc = load_board(board_file)
    w, h = int(doc.get("width", 1920)), int(doc.get("height", 1080))
    if fmt == "pdf":
        export_board_pdf(doc, out_path)
        print(f"[Board] Mehrseitiges PDF exportiert: {out_path} ({len(doc.get('pages', []))} Folie(n))")
        return 0
    out_path.mkdir(parents=True, exist_ok=True)
    rsvg = shutil.which("rsvg-convert")
    for idx, pg in enumerate(doc.get("pages", []), start=1):
        svg_txt = render_page_svg(pg, w, h)
        svg_file = out_path / f"folie-{idx:02d}.svg"
        svg_file.write_text(svg_txt, encoding="utf-8", newline="\n")
        if fmt == "png" and rsvg:
            subprocess.run([rsvg, "-w", str(w), "-h", str(h), "-o", str(out_path / f"folie-{idx:02d}.png"), str(svg_file)], check=False)
    print(f"[Board] Export ({fmt.upper()}) abgeschlossen -> {out_path}")
    return 0


def cmd_status(as_json: bool, home: Path | None) -> int:
    bdir = default_boards_dir(home)
    boards = sorted(bdir.glob("*.kboard.json")) if bdir.exists() else []
    payload = {
        "tool": "Kosmio OS Whiteboard — Digitales Tafel- & Skizzenbrett",
        "boards_dir": str(bdir),
        "boards_count": len(boards),
        "boards": [b.name for b in boards],
        "backgrounds": list(BACKGROUNDS.keys()),
        "tools": list(TOOLS),
        "rsvg_convert_installed": bool(shutil.which("rsvg-convert")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Whiteboard Status ===")
    print(f"Ablageordner : {bdir} ({len(boards)} gespeicherte Boards)")
    print(f"Hintergründe : {', '.join(BACKGROUNDS.keys())} | Werkzeuge: {', '.join(TOOLS)}")
    return 0


def run_gtk4_gui(initial_file: Path | None = None) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBoardApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Board")
            self.board_file = initial_file or (default_boards_dir() / "schnell-skizze.kboard.json")
            self.doc = load_board(self.board_file) if self.board_file.exists() else new_board_doc("Schnell-Skizze", "dark")
            self.page_idx = 0
            self.tool = "pen"
            self.color = "#00E5FF"
            self.size = 5.0
            self.active_pts: list[list[float]] = []

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Whiteboard — Digitales Tafel- & Skizzenbrett")
            win.set_default_size(1160, 760)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Whiteboard", subtitle="Freihand • Marker • Pfeile • Formen • Multi-Folien • PDF/SVG-Export"))
            toolbar.add_top_bar(header)

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=8, margin_bottom=4, margin_start=10, margin_end=10)
            for tk, lbl in (("pen", "Stift"), ("highlighter", "Marker"), ("arrow", "Pfeil"), ("rect", "Rahmen")):
                b = Gtk.Button(label=lbl)
                b.connect("clicked", lambda _b, _t=tk: setattr(self, "tool", _t))
                bar.append(b)

            dd_col = Gtk.DropDown.new_from_strings([c[0] for c in PALETTE])
            dd_col.connect("notify::selected", lambda d, _: setattr(self, "color", PALETTE[int(d.get_selected())][1]))
            bar.append(dd_col)

            bg_keys = list(BACKGROUNDS.keys())
            dd_bg = Gtk.DropDown.new_from_strings([BACKGROUNDS[k]["label"] for k in bg_keys])
            dd_bg.connect("notify::selected", lambda d, _: self._set_bg(bg_keys[int(d.get_selected())]))
            bar.append(dd_bg)

            b_undo = Gtk.Button(label="Rückgängig")
            b_undo.connect("clicked", lambda *_: self._undo())
            b_addp = Gtk.Button(label="+ Folie")
            b_addp.connect("clicked", lambda *_: self._add_page())
            b_prev = Gtk.Button(label="◀")
            b_prev.connect("clicked", lambda *_: self._step_page(-1))
            b_next = Gtk.Button(label="▶")
            b_next.connect("clicked", lambda *_: self._step_page(1))
            b_pdf = Gtk.Button(label="PDF exportieren")
            b_pdf.add_css_class("suggested-action")
            b_pdf.connect("clicked", lambda *_: self._export_pdf())
            self.lbl_pg = Gtk.Label(label="Folie 1/1")
            for w in (b_undo, b_prev, self.lbl_pg, b_next, b_addp, b_pdf):
                bar.append(w)
            vbox.append(bar)

            self.area = Gtk.DrawingArea(hexpand=True, vexpand=True)
            self.area.set_draw_func(self._draw)
            drag = Gtk.GestureDrag()
            drag.connect("drag-begin", self._on_begin)
            drag.connect("drag-update", self._on_update)
            drag.connect("drag-end", self._on_end)
            self.area.add_controller(drag)
            vbox.append(self.area)

            toolbar.set_content(vbox)
            win.set_content(toolbar)
            win.present()

        def _cur_page(self) -> dict[str, Any]:
            return self.doc["pages"][self.page_idx]

        def _set_bg(self, bg_key: str) -> None:
            self._cur_page()["background"] = bg_key
            self.area.queue_draw()

        def _undo(self) -> None:
            st = self._cur_page()["strokes"]
            if st:
                st.pop()
                self.area.queue_draw()

        def _add_page(self) -> None:
            self.doc["pages"].append({"name": f"Folie {len(self.doc['pages']) + 1}", "background": self._cur_page()["background"], "strokes": []})
            self.page_idx = len(self.doc["pages"]) - 1
            self.lbl_pg.set_text(f"Folie {self.page_idx + 1}/{len(self.doc['pages'])}")
            self.area.queue_draw()

        def _step_page(self, delta: int) -> None:
            self.page_idx = max(0, min(len(self.doc["pages"]) - 1, self.page_idx + delta))
            self.lbl_pg.set_text(f"Folie {self.page_idx + 1}/{len(self.doc['pages'])}")
            self.area.queue_draw()

        def _export_pdf(self) -> None:
            save_board(self.doc, self.board_file)
            pdf_out = self.board_file.with_suffix(".pdf")
            export_board_pdf(self.doc, pdf_out)
            self.lbl_pg.set_text(f"PDF gespeichert: {pdf_out.name}")

        def _on_begin(self, _g: Any, x: float, y: float) -> None:
            self.start_x, self.start_y = x, y
            self.active_pts = [[x, y]]

        def _on_update(self, _g: Any, dx: float, dy: float) -> None:
            self.active_pts.append([self.start_x + dx, self.start_y + dy])
            self.area.queue_draw()

        def _on_end(self, _g: Any, dx: float, dy: float) -> None:
            self.active_pts.append([self.start_x + dx, self.start_y + dy])
            self._cur_page()["strokes"].append({"tool": self.tool, "color": self.color, "size": 16.0 if self.tool == "highlighter" else self.size, "points": list(self.active_pts)})
            self.active_pts = []
            save_board(self.doc, self.board_file)
            self.area.queue_draw()

        def _draw(self, _area: Any, cr: Any, w: int, h: int) -> None:
            pg = self._cur_page()
            bg = BACKGROUNDS.get(pg.get("background", "dark"), BACKGROUNDS["dark"])
            r, g, b = _hex_to_rgb01(bg["fill"])
            cr.set_source_rgb(r, g, b)
            cr.rectangle(0, 0, w, h)
            cr.fill()
            strokes = list(pg.get("strokes", []))
            if self.active_pts:
                strokes.append({"tool": self.tool, "color": self.color, "size": 16.0 if self.tool == "highlighter" else self.size, "points": self.active_pts})
            for st in strokes:
                pts = st.get("points") or []
                if len(pts) < 2:
                    continue
                sr, sg, sb = _hex_to_rgb01(str(st.get("color", "#00E5FF")))
                cr.set_source_rgba(sr, sg, sb, 0.35 if st.get("tool") == "highlighter" else 1.0)
                cr.set_line_width(float(st.get("size", 5.0)))
                if st.get("tool") == "rect":
                    x1, y1 = pts[0]
                    x2, y2 = pts[-1]
                    cr.rectangle(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                else:
                    cr.move_to(pts[0][0], pts[0][1])
                    for px, py in pts[1:]:
                        cr.line_to(px, py)
                cr.stroke()

    return int(KosmioBoardApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-board", description="Kosmio OS Whiteboard — Digitales Tafel- & Skizzenbrett")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--file", type=Path, default=None)
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Whiteboard-Ordner & gespeicherte Boards anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_nw = sub.add_parser("new", help="Neues mehrseitiges Whiteboard anlegen")
    p_nw.add_argument("--title", required=True)
    p_nw.add_argument("--background", choices=list(BACKGROUNDS.keys()), default="dark")
    p_nw.add_argument("--out", type=Path, default=None)
    p_nw.add_argument("--home", type=Path, default=None)

    p_ad = sub.add_parser("add-stroke", help="Zeichenelement (Stift, Pfeil, Rechteck, Text) hinzufügen")
    p_ad.add_argument("--board", type=Path, required=True)
    p_ad.add_argument("--page", type=int, default=0)
    p_ad.add_argument("--tool", choices=list(TOOLS), default="pen")
    p_ad.add_argument("--color", default="#00E5FF")
    p_ad.add_argument("--size", type=float, default=5.0)
    p_ad.add_argument("--points", required=True, help="x1,y1;x2,y2;...")
    p_ad.add_argument("--text", default="")

    p_ex = sub.add_parser("export", help="Whiteboard als SVG, PNG-Serie oder mehrseitiges PDF exportieren")
    p_ex.add_argument("--board", type=Path, required=True)
    p_ex.add_argument("--format", choices=["svg", "png", "pdf"], default="pdf")
    p_ex.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(args.file)
        except Exception as exc:
            print(f"[Board] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, None)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "new":
        return cmd_new(args.title, args.background, args.out, args.home)
    if args.command == "add-stroke":
        return cmd_add_stroke(args.board, args.page, args.tool, args.color, args.size, args.points, args.text)
    if args.command == "export":
        return cmd_export(args.board, args.format, args.out)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

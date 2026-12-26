#!/usr/bin/env python3
"""
Kosmio FontPair — Typografie-, Variable-Font-Inspektor (SFNT/fvar) & Lizenz-Studio (100 % lokal)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import html
import json
import struct
import sys
from pathlib import Path
from typing import Any

CURATED_PAIRINGS = [
    {"id": "modern-ui", "name": "Modern UI & Docs", "heading": "Inter", "body": "IBM Plex Sans", "mono": "JetBrains Mono", "license": "OFL-1.1"},
    {"id": "editorial", "name": "Editorial & Buch", "heading": "Caladea", "body": "Open Sans", "mono": "Fira Code", "license": "Apache-2.0 / OFL-1.1"},
    {"id": "ubuntu-clean", "name": "Humanist Desktop", "heading": "Ubuntu", "body": "Roboto", "mono": "Cascadia Code", "license": "Ubuntu / Apache-2.0 / OFL-1.1"},
]


def inspect_sfnt_font(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if len(raw) < 12:
        raise ValueError("Datei zu klein für gültige TTF/OTF-Schriftart.")
    sfnt_ver = raw[:4]
    if sfnt_ver == b"\x00\x01\x00\x00":
        fmt = "TrueType (TTF)"
    elif sfnt_ver == b"OTTO":
        fmt = "OpenType CFF (OTF)"
    else:
        raise ValueError(f"Unbekannter SFNT-Header: {sfnt_ver!r}")
    num_tables = struct.unpack(">H", raw[4:6])[0]
    tables: dict[str, tuple[int, int]] = {}
    pos = 12
    for _ in range(num_tables):
        if pos + 16 > len(raw):
            break
        tag = raw[pos:pos + 4].decode("ascii", errors="replace")
        offset, length = struct.unpack(">II", raw[pos + 8:pos + 16])
        tables[tag] = (offset, length)
        pos += 16

    axes: list[dict[str, Any]] = []
    if "fvar" in tables:
        f_off, f_len = tables["fvar"]
        if f_off + 16 <= len(raw):
            axes_off, _, axis_cnt, axis_sz = struct.unpack(">HHHH", raw[f_off + 4:f_off + 12])
            a_pos = f_off + axes_off
            for _ in range(axis_cnt):
                if a_pos + 20 > len(raw):
                    break
                atag = raw[a_pos:a_pos + 4].decode("ascii", errors="replace")
                mn, df, mx = struct.unpack(">iii", raw[a_pos + 4:a_pos + 16])
                axes.append({
                    "tag": atag,
                    "min": round(mn / 65536.0, 2),
                    "default": round(df / 65536.0, 2),
                    "max": round(mx / 65536.0, 2),
                })
                a_pos += max(20, axis_sz)

    return {
        "file": str(path),
        "format": fmt,
        "num_tables": num_tables,
        "tables": sorted(tables),
        "is_variable_font": "fvar" in tables,
        "axes": axes,
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
    }


def render_specimen_html(heading: str, body: str, mono: str, output: Path) -> Path:
    doc = (
        "<!doctype html><html lang=\"de\"><head><meta charset=\"utf-8\"><title>Kosmio FontPair Studio</title>"
        "<style>body{margin:0;padding:2rem;background:#0a101d;color:#eaf2ff;font-family:system-ui;transition:.2s}"
        "body.light{background:#f5f7fb;color:#141b2d}.ctl{display:flex;gap:1.2rem;flex-wrap:wrap;padding:1rem;"
        "background:rgba(128,150,200,.12);border-radius:14px;margin-bottom:2rem}label{display:flex;flex-direction:column;gap:.3rem;font-size:13px}"
        f"h1{{font-family:'{html.escape(heading)}',sans-serif;font-size:52px;margin:.2rem 0}}"
        f"p{{font-family:'{html.escape(body)}',sans-serif;font-size:19px;max-width:68ch;line-height:1.6}}"
        f"pre{{font-family:'{html.escape(mono)}',monospace;background:rgba(0,229,255,.08);padding:1rem;border-radius:10px}}"
        "</style></head><body><div class=\"ctl\">"
        "<label>Gewicht (wght): <input id=\"w\" type=\"range\" min=\"100\" max=\"900\" value=\"600\"></label>"
        "<label>Größe (px): <input id=\"s\" type=\"range\" min=\"14\" max=\"42\" value=\"19\"></label>"
        "<label>Zeilenabstand: <input id=\"lh\" type=\"range\" min=\"11\" max=\"22\" value=\"16\"></label>"
        "<button onclick=\"document.body.classList.toggle('light')\">Hell / Dunkel</button></div>"
        f"<h1 id=\"h\">Ein Kosmos. Alle Welten. ({html.escape(heading)})</h1>"
        f"<p id=\"p\">Zwölf Boxkämpfer jagen Viktor quer über den großen Sylter Deich. 0123456789 — {html.escape(body)}.</p>"
        f"<pre>fn kosmio_fontpair() -&gt; &amp;'static str {{ \"{html.escape(mono)} // 0O 1lI != =&gt;\" }}</pre>"
        "<footer>Copyright &copy; 2026 Thomas Müller (itm)</footer>"
        "<script>const w=document.getElementById('w'),s=document.getElementById('s'),lh=document.getElementById('lh'),"
        "h=document.getElementById('h'),p=document.getElementById('p');"
        "const upd=()=>{h.style.fontWeight=w.value;p.style.fontWeight=w.value;p.style.fontSize=s.value+'px';p.style.lineHeight=(lh.value/10);};"
        "[w,s,lh].forEach(el=>el.addEventListener('input',upd));upd();</script></body></html>\n"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(doc, encoding="utf-8", newline="\n")
    return output


def launch_gui() -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Fontpair")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio FontPair — Typografie- & Variable-Font-Studio")
            win.set_default_size(780, 500)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio FontPair", subtitle="SFNT/fvar Variable-Font-Inspektor & Schriftpaarungen — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            grp = Adw.PreferencesGroup(title="Kuratierte Schriftpaarungen")
            lbl = Gtk.Label(label="Wähle eine Paarung oder inspiziere eine lokale .ttf/.otf-Datei.", xalign=0)
            for pair in CURATED_PAIRINGS:
                row = Adw.ActionRow(title=pair["name"], subtitle=f"{pair['heading']} + {pair['body']} + {pair['mono']} ({pair['license']})")
                btn = Gtk.Button(label="HTML5-Vorschau", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, pr=pair: lbl.set_text(f"Specimen erstellt: {render_specimen_html(pr['heading'], pr['body'], pr['mono'], Path.home() / '.cache' / 'kosmio-fontpair.html')}"))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)
            box.append(lbl)
            tb.set_content(box)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-fontpair", description="Kosmio FontPair — Typografie- & Variable-Font-Studio")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    inf = sub.add_parser("inspect-font", help="Analysiert TTF/OTF SFNT-Tabellen & Variable-Font-Achsen (fvar)")
    inf.add_argument("--file", type=Path, required=True)
    inf.add_argument("--json", action="store_true", dest="as_json")

    rs = sub.add_parser("render-specimen", help="Erzeugt 100%% offline HTML5-Schriftpaarungs- & Achsen-Studio")
    rs.add_argument("--heading", default="Inter")
    rs.add_argument("--body", default="IBM Plex Sans")
    rs.add_argument("--mono", default="JetBrains Mono")
    rs.add_argument("--output", type=Path, required=True)

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui()
    if not args.cmd or args.cmd == "status":
        out = {"tool": "kosmio-fontpair", "pairings": len(CURATED_PAIRINGS), "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[FontPair] {out['pairings']} kuratierte Paarungen bereit")
        return 0
    if args.cmd == "inspect-font":
        res = inspect_sfnt_font(args.file)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[FontPair] {res['format']} | Variable={res['is_variable_font']} | Achsen={res['axes']}")
        return 0
    if args.cmd == "render-specimen":
        out_p = render_specimen_html(args.heading, args.body, args.mono, args.output)
        print(f"[FontPair] HTML5-Specimen geschrieben -> {out_p}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

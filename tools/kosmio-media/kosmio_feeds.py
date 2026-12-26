#!/usr/bin/env python3
"""
Kosmio OS Webradio-, Podcast- & RSS-Nachrichten-Zentrale (kosmio-feeds)

Schlanke, werbefreie Medien- & Nachrichten-Zentrale (nur offizielle Arch-Extra-Pakete):
  - NewsFlash (`newsflash`): Moderner GTK4/Libadwaita RSS-/Atom-Reader
  - Shortwave (`shortwave`): Modernes GTK4/Libadwaita Internet-Radio (30.000+ Sender)
  - gPodder (`gpodder`): Schlanker GTK Podcast-Manager mit Offline-Download
  - OPML 2.0 Import/Export & optionaler kuratierter Starter-Katalog (Linux, Tech, Nachrichten, Podcasts)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

FEED_APPS: dict[str, dict[str, Any]] = {
    "newsflash": {
        "label": "NewsFlash (RSS & Atom Reader)",
        "binaries": ("io.gitlab.news_flash.NewsFlash", "newsflash"),
        "desc": "Moderner Libadwaita-Reader für RSS, Atom & lokale Feeds",
    },
    "shortwave": {
        "label": "Shortwave (Internet-Radio)",
        "binaries": ("shortwave",),
        "desc": "30.000+ Webradio-Sender mit Aufnahme & Chromecast",
    },
    "gpodder": {
        "label": "gPodder (Podcast-Manager)",
        "binaries": ("gpodder",),
        "desc": "Podcasts abonnieren, offline laden & synchronisieren",
    },
}

STARTER_FEEDS: dict[str, list[dict[str, str]]] = {
    "linux": [
        {"title": "Arch Linux News", "xmlUrl": "https://archlinux.org/feeds/news/", "htmlUrl": "https://archlinux.org/news/"},
        {"title": "System76 Blog (COSMIC Desktop)", "xmlUrl": "https://blog.system76.com/rss", "htmlUrl": "https://blog.system76.com/"},
        {"title": "LWN.net", "xmlUrl": "https://lwn.net/headlines/rss", "htmlUrl": "https://lwn.net/"},
        {"title": "Phoronix", "xmlUrl": "https://www.phoronix.com/rss.php", "htmlUrl": "https://www.phoronix.com/"},
    ],
    "tech": [
        {"title": "heise online", "xmlUrl": "https://www.heise.de/rss/heise-atom.xml", "htmlUrl": "https://www.heise.de/"},
        {"title": "Golem.de", "xmlUrl": "https://rss.golem.de/rss.php?feed=ATOM1.0", "htmlUrl": "https://www.golem.de/"},
    ],
    "news": [
        {"title": "tagesschau.de", "xmlUrl": "https://www.tagesschau.de/infoservices/alle-meldungen-100~rss2.xml", "htmlUrl": "https://www.tagesschau.de/"},
        {"title": "Deutschlandfunk Nachrichten", "xmlUrl": "https://www.deutschlandfunk.de/nachrichten-100.rss", "htmlUrl": "https://www.deutschlandfunk.de/"},
    ],
    "podcasts": [
        {"title": "Chaosradio (CCC)", "xmlUrl": "https://chaosradio.de/feed/m4a", "htmlUrl": "https://chaosradio.de/"},
        {"title": "Logbuch:Netzpolitik", "xmlUrl": "https://feeds.metaebene.me/lnp/m4a", "htmlUrl": "https://logbuch-netzpolitik.de/"},
    ],
}


def _find_app_binary(app_key: str) -> str | None:
    for cand in FEED_APPS[app_key]["binaries"]:
        found = shutil.which(cand)
        if found:
            return found
    return None


def default_opml_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "kosmio" / "feeds" / "kosmio-starter.opml"


def build_opml_xml(category: str = "all") -> str:
    root = ET.Element("opml", version="2.0")
    head = ET.SubElement(root, "head")
    ET.SubElement(head, "title").text = "Kosmio OS Starter-Feeds (OPML 2.0)"
    ET.SubElement(head, "dateCreated").text = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    body = ET.SubElement(root, "body")

    cats = list(STARTER_FEEDS.keys()) if category == "all" else [category]
    for cat in cats:
        folder = ET.SubElement(body, "outline", text=cat.capitalize(), title=cat.capitalize())
        for feed in STARTER_FEEDS.get(cat, []):
            ET.SubElement(
                folder,
                "outline",
                type="rss",
                text=feed["title"],
                title=feed["title"],
                xmlUrl=feed["xmlUrl"],
                htmlUrl=feed["htmlUrl"],
            )
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def parse_opml(opml_path: Path) -> list[dict[str, str]]:
    tree = ET.parse(opml_path)
    feeds: list[dict[str, str]] = []
    for elem in tree.getroot().iter("outline"):
        xml_url = elem.attrib.get("xmlUrl") or elem.attrib.get("xmlurl")
        if xml_url:
            feeds.append(
                {
                    "title": elem.attrib.get("title") or elem.attrib.get("text") or xml_url,
                    "xmlUrl": xml_url,
                    "htmlUrl": elem.attrib.get("htmlUrl", ""),
                }
            )
    return feeds


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    opml = default_opml_path(home)
    apps_ok = {key: bool(_find_app_binary(key)) for key in FEED_APPS}
    payload: dict[str, Any] = {
        "tool": "Kosmio Webradio-, Podcast- & RSS-Zentrale",
        "apps": apps_ok,
        "starter_categories": list(STARTER_FEEDS.keys()),
        "starter_feed_count": sum(len(v) for v in STARTER_FEEDS.values()),
        "opml_path": str(opml),
        "opml_exists": opml.exists(),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Webradio-, Podcast- & RSS-Zentrale ===")
    for key, meta in FEED_APPS.items():
        print(f"{meta['label']:<34}: {'OK' if apps_ok[key] else 'Im ISO enthalten'}")
    print(f"{'Kuratierte Starter-Feeds':<34}: {payload['starter_feed_count']} Feeds ({', '.join(STARTER_FEEDS.keys())})")
    print(f"{'OPML-Datei':<34}: {opml} ({'vorhanden' if opml.exists() else 'noch nicht exportiert'})")
    return 0


def cmd_launch(app_key: str, dry_run: bool) -> int:
    meta = FEED_APPS[app_key]
    print(f"[Feeds] Starte {meta['label']}...")
    if dry_run:
        return 0
    exe = _find_app_binary(app_key)
    if not exe:
        print(f"[FEHLER] {meta['label']} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def cmd_export_opml(out_path: Path, category: str, dry_run: bool) -> int:
    xml_text = build_opml_xml(category)
    print(f"[Feeds/OPML] Exportiere Starter-OPML ({category}) -> {out_path}")
    if dry_run:
        return 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(xml_text, encoding="utf-8", newline="\n")
    print(f"[Feeds/OPML] Gespeichert ({len(parse_opml(out_path))} Feeds). Direkt importierbar in NewsFlash & gPodder.")
    return 0


def cmd_import_opml(opml_path: Path, as_json: bool) -> int:
    if not opml_path.exists():
        print(f"[FEHLER] OPML-Datei nicht gefunden: {opml_path}", file=sys.stderr)
        return 1
    feeds = parse_opml(opml_path)
    if as_json:
        print(json.dumps({"file": str(opml_path), "count": len(feeds), "feeds": feeds}, indent=2, ensure_ascii=False))
        return 0
    print(f"=== {len(feeds)} Feeds in {opml_path.name} ===")
    for f in feeds:
        print(f"  - {f['title']}: {f['xmlUrl']}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioFeedsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Feeds")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Webradio, Podcasts & RSS-Zentrale")
            win.set_default_size(800, 560)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Feeds & Radio-Zentrale",
                    subtitle="NewsFlash (RSS) • Shortwave (30.000+ Webradios) • gPodder (Podcasts) • OPML 2.0",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Medien- & Nachrichten-Apps")
            for key, meta in FEED_APPS.items():
                row = Adw.ActionRow(title=meta["label"], subtitle=meta["desc"])
                btn = Gtk.Button(label="Starten", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, k=key: cmd_launch(k, False))
                row.add_suffix(btn)
                grp.add(row)
            box.append(grp)

            btn_opml = Gtk.Button(label="Kuratierte Starter-OPML exportieren (Linux, Tech, News & Podcasts)")
            btn_opml.add_css_class("suggested-action")
            btn_opml.connect("clicked", self._on_export)
            box.append(btn_opml)

            self.lbl_info = Gtk.Label(label=f"OPML-Ziel: {default_opml_path()}", xalign=0.0)
            box.append(self.lbl_info)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_export(self, _b: Any) -> None:
            out = default_opml_path()
            rc = cmd_export_opml(out, "all", False)
            self.lbl_info.set_text(f"Exportiert nach {out}" if rc == 0 else "Fehler beim Export.")

    return int(KosmioFeedsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-feeds",
        description="Kosmio OS Webradio-, Podcast- & RSS-Nachrichten-Zentrale (NewsFlash, Shortwave, gPodder)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Feeds & Radio-Zentrale öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von NewsFlash, Shortwave, gPodder & OPML-Katalog")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="NewsFlash, Shortwave oder gPodder direkt starten")
    p_ln.add_argument("--app", choices=list(FEED_APPS.keys()), required=True)

    p_ex = sub.add_parser("export-starter-opml", help="Kuratierte OPML 2.0 Starter-Feeds exportieren")
    p_ex.add_argument("--out", type=Path, default=None)
    p_ex.add_argument("--category", choices=["all", *STARTER_FEEDS.keys()], default="all")

    p_im = sub.add_parser("import-opml", help="OPML 2.0 Datei prüfen & enthaltene Feeds anzeigen")
    p_im.add_argument("--file", type=Path, required=True)
    p_im.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Feeds] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.app, args.dry_run)
    if args.command == "export-starter-opml":
        out = args.out.expanduser() if args.out else default_opml_path()
        return cmd_export_opml(out, args.category, args.dry_run)
    if args.command == "import-opml":
        return cmd_import_opml(args.file.expanduser(), args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

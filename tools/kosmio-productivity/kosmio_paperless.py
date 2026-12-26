#!/usr/bin/env python3
"""
Kosmio OS Papierloses Büro & „Spotlight“-Volltextsuche (kosmio-paperless)

100 % lokale Dokumenten-Archivierung & Blitz-Volltextsuche (nur offizielle Arch-Pakete):
  - Durchsuchbare PDF/A-Erzeugung via Poppler (`pdftoppm`, `pdfunite`) + Tesseract (DE/EN) + Ghostscript
  - Automatische Verarbeitung von ~/Dokumente/Posteingang -> ~/Dokumente/Archiv (mit Datums-Präfix)
  - Blitz-Volltextsuche über PDF, LibreOffice (.odt/.docx/.xlsx), EPUB & Text via `ripgrep-all` (`rga`)
  - Native GTK4/Libadwaita-Oberfläche für Sofortsuche & 1-Klick-Posteingang
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

SUPPORTED_INBOX_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
TEXT_SEARCH_EXTS = {".txt", ".md", ".csv", ".json", ".xml", ".html", ".log"}
OFFICE_ZIP_EXTS = {".odt", ".docx", ".xlsx", ".epub"}


def default_inbox_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Dokumente" / "Posteingang"


def default_archive_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Dokumente" / "Archiv"


def sanitize_slug(name: str) -> str:
    stem = Path(name).stem.strip()
    cleaned = re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "_", stem).strip("_")
    return cleaned or "dokument"


def pdf_has_text_layer(pdf_path: Path) -> bool:
    if not shutil.which("pdftotext"):
        return False
    res = subprocess.run(
        ["pdftotext", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return len(res.stdout.strip()) >= 25


def ocr_to_searchable_pdf(
    input_path: Path,
    output_path: Path,
    lang: str = "deu+eng",
    pdfa: bool = True,
    dpi: int = 300,
    dry_run: bool = False,
) -> int:
    print(f"[Paperless/OCR] Quelle: {input_path} -> Ziel: {output_path} (Sprache: {lang}, PDF/A: {pdfa})")
    if dry_run:
        return 0
    if not input_path.exists():
        print(f"[FEHLER] Eingabedatei nicht gefunden: {input_path}", file=sys.stderr)
        return 1
    if not shutil.which("tesseract"):
        print("[FEHLER] tesseract ist nicht installiert.", file=sys.stderr)
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ext = input_path.suffix.lower()

    with tempfile.TemporaryDirectory(prefix="kosmio-paperless-") as tmp:
        tmp_dir = Path(tmp)
        page_images: list[Path] = []
        if ext == ".pdf":
            if not shutil.which("pdftoppm") or not shutil.which("pdfunite"):
                print("[FEHLER] poppler (pdftoppm/pdfunite) ist nicht installiert.", file=sys.stderr)
                return 1
            prefix = tmp_dir / "page"
            res = subprocess.run(
                ["pdftoppm", "-png", "-r", str(max(150, min(600, dpi))), str(input_path), str(prefix)],
                check=False,
            )
            if res.returncode != 0:
                return res.returncode
            page_images = sorted(tmp_dir.glob("page-*.png"))
        else:
            page_images = [input_path]

        if not page_images:
            print("[FEHLER] Keine Seiten zum OCR-Scannen gefunden.", file=sys.stderr)
            return 1

        page_pdfs: list[Path] = []
        for idx, img in enumerate(page_images, start=1):
            out_base = tmp_dir / f"ocr_{idx:04d}"
            rc = subprocess.run(
                ["tesseract", str(img), str(out_base), "-l", lang, "pdf"],
                check=False,
            ).returncode
            if rc != 0:
                return rc
            page_pdfs.append(out_base.with_suffix(".pdf"))

        merged_pdf = tmp_dir / "merged.pdf"
        if len(page_pdfs) == 1:
            shutil.copy2(page_pdfs[0], merged_pdf)
        else:
            rc = subprocess.run(
                ["pdfunite", *[str(p) for p in page_pdfs], str(merged_pdf)],
                check=False,
            ).returncode
            if rc != 0:
                return rc

        if pdfa and shutil.which("gs"):
            rc = subprocess.run(
                [
                    "gs",
                    "-dPDFA=2",
                    "-dBATCH",
                    "-dNOPAUSE",
                    "-dNOOUTERSAVE",
                    "-sColorConversionStrategy=UseDeviceIndependentColor",
                    "-sDEVICE=pdfwrite",
                    "-dPDFACompatibilityPolicy=1",
                    f"-sOutputFile={output_path}",
                    str(merged_pdf),
                ],
                check=False,
            ).returncode
            if rc == 0:
                print(f"[Paperless/OCR] Durchsuchbares PDF/A erstellt: {output_path}")
                return 0

        shutil.copy2(merged_pdf, output_path)
        print(f"[Paperless/OCR] Durchsuchbares PDF erstellt: {output_path}")
        return 0


def cmd_process_inbox(
    inbox: Path,
    archive: Path,
    lang: str,
    pdfa: bool,
    dry_run: bool,
) -> int:
    print(f"[Paperless/Inbox] Prüfe Posteingang: {inbox} -> Archiv: {archive}")
    if not inbox.exists():
        if not dry_run:
            inbox.mkdir(parents=True, exist_ok=True)
            archive.mkdir(parents=True, exist_ok=True)
        print("[Paperless/Inbox] Ordner bereitgestellt — noch keine Dokumente im Posteingang.")
        return 0

    files = sorted(p for p in inbox.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_INBOX_EXTS)
    if not files:
        print("[Paperless/Inbox] Keine neuen Dokumente (.pdf/.png/.jpg/.tif) im Posteingang.")
        return 0

    today = dt.date.today().isoformat()
    processed: list[dict[str, str]] = []
    for src in files:
        slug = sanitize_slug(src.name)
        target_name = f"{slug}.pdf" if re.match(r"^\d{4}-\d{2}-\d{2}_", slug) else f"{today}_{slug}.pdf"
        dst = archive / target_name
        if dry_run:
            print(f"  [Dry-Run] {src.name} -> {dst}")
            processed.append({"source": str(src), "target": str(dst), "mode": "dry-run"})
            continue

        archive.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() == ".pdf" and pdf_has_text_layer(src):
            shutil.copy2(src, dst)
            mode = "copied-searchable"
        else:
            rc = ocr_to_searchable_pdf(src, dst, lang=lang, pdfa=pdfa, dry_run=False)
            if rc != 0:
                print(f"[WARNUNG] OCR fehlgeschlagen für {src.name} (Exit {rc})", file=sys.stderr)
                continue
            mode = "ocr-pdfa" if pdfa else "ocr-pdf"
        src.unlink(missing_ok=True)
        processed.append({"source": str(src), "target": str(dst), "mode": mode})

    if not dry_run and processed:
        log_path = archive / ".kosmio-paperless-index.json"
        existing: list[dict[str, str]] = []
        if log_path.exists():
            try:
                existing = json.loads(log_path.read_text(encoding="utf-8"))
            except Exception:
                existing = []
        existing.extend(processed)
        log_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    print(f"[Paperless/Inbox] {len(processed)} Dokument(e) verarbeitet.")
    return 0


def _fallback_extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in TEXT_SEARCH_EXTS:
        return path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".pdf" and shutil.which("pdftotext"):
        res = subprocess.run(
            ["pdftotext", str(path), "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            check=False,
        )
        return res.stdout
    if ext in OFFICE_ZIP_EXTS:
        chunks: list[str] = []
        try:
            with zipfile.ZipFile(path, "r") as zf:
                for name in zf.namelist():
                    if name.endswith((".xml", ".xhtml", ".html", ".txt")):
                        raw = zf.read(name).decode("utf-8", errors="ignore")
                        try:
                            root = ET.fromstring(raw)
                            chunks.append(" ".join(t.strip() for t in root.itertext() if t.strip()))
                        except ET.ParseError:
                            chunks.append(re.sub(r"<[^>]+>", " ", raw))
        except Exception:
            return ""
        return "\n".join(chunks)
    return ""


def search_documents(query: str, search_root: Path, max_results: int = 50) -> list[dict[str, Any]]:
    needle = query.strip()
    if not needle or not search_root.exists():
        return []

    hits: list[dict[str, Any]] = []
    if shutil.which("rga"):
        res = subprocess.run(
            ["rga", "--ignore-case", "--line-number", "--no-heading", "--color", "never", needle, str(search_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            check=False,
        )
        for line in res.stdout.splitlines():
            parts = line.split(":", 2)
            if len(parts) >= 3:
                hits.append({"file": parts[0], "line": parts[1], "snippet": parts[2].strip()[:180]})
            elif line.strip():
                hits.append({"file": str(search_root), "line": "-", "snippet": line.strip()[:180]})
            if len(hits) >= max_results:
                break
        return hits

    needle_lower = needle.lower()
    for p in sorted(search_root.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (TEXT_SEARCH_EXTS | OFFICE_ZIP_EXTS | {".pdf"}):
            continue
        text = _fallback_extract_text(p)
        if not text:
            continue
        for idx, ln in enumerate(text.splitlines(), start=1):
            if needle_lower in ln.lower():
                hits.append({"file": str(p), "line": str(idx), "snippet": ln.strip()[:180]})
                break
        if len(hits) >= max_results:
            break
    return hits


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    inbox = default_inbox_dir(home)
    archive = default_archive_dir(home)
    payload: dict[str, Any] = {
        "tool": "Kosmio Papierloses Büro & Volltextsuche",
        "rga_installed": bool(shutil.which("rga")),
        "poppler_installed": bool(shutil.which("pdftotext") and shutil.which("pdftoppm") and shutil.which("pdfunite")),
        "tesseract_installed": bool(shutil.which("tesseract")),
        "ghostscript_installed": bool(shutil.which("gs")),
        "inbox_dir": str(inbox),
        "archive_dir": str(archive),
        "inbox_pending": len([p for p in inbox.iterdir() if p.is_file()]) if inbox.exists() else 0,
        "archive_count": len([p for p in archive.glob("*.pdf")]) if archive.exists() else 0,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Papierloses Büro & Dokumenten-Volltextsuche ===")
    print(f"ripgrep-all (rga Volltext) : {'OK' if payload['rga_installed'] else 'Im ISO enthalten (Python-Fallback aktiv)'}")
    print(f"Poppler (PDF-Engine)       : {'OK' if payload['poppler_installed'] else 'Im ISO enthalten'}")
    print(f"Tesseract OCR (DE/EN)      : {'OK' if payload['tesseract_installed'] else 'Im ISO enthalten'}")
    print(f"Ghostscript (PDF/A-2b)     : {'OK' if payload['ghostscript_installed'] else 'Im ISO enthalten'}")
    print(f"Posteingang                : {inbox} ({payload['inbox_pending']} wartend)")
    print(f"Archiv                     : {archive} ({payload['archive_count']} PDFs)")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioPaperlessApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Paperless")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Papierloses Büro & Dokumenten-Suche")
            win.set_default_size(900, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Paperless & Spotlight-Suche",
                    subtitle="100 % lokale Volltextsuche in PDF, ODT, DOCX, EPUB + Auto-OCR PDF/A",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.en_query = Gtk.Entry(placeholder_text="Stichwort in Rechnungen, Verträgen, PDFs & Dokumenten suchen...")
            self.en_query.set_hexpand(True)
            self.en_query.connect("activate", self._on_search)
            btn_search = Gtk.Button(label="Suchen")
            btn_search.add_css_class("suggested-action")
            btn_search.connect("clicked", self._on_search)
            btn_inbox = Gtk.Button(label="Posteingang OCR-archivieren")
            btn_inbox.connect("clicked", self._on_process_inbox)
            for w in (self.en_query, btn_search, btn_inbox):
                row.append(w)
            box.append(row)

            self.lbl_info = Gtk.Label(label=f"Suchordner: {Path.home() / 'Dokumente'}", xalign=0.0)
            box.append(self.lbl_info)

            self.listbox = Gtk.ListBox()
            self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
            self.listbox.add_css_class("boxed-list")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(self.listbox)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _clear_results(self) -> None:
            child = self.listbox.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.listbox.remove(child)
                child = nxt

        def _show_results(self, hits: list[dict[str, Any]], query: str) -> bool:
            self._clear_results()
            self.lbl_info.set_text(f"{len(hits)} Treffer für „{query}“")
            for item in hits:
                p = Path(item["file"])
                ar = Adw.ActionRow(title=p.name, subtitle=f"Zeile {item['line']} — {item['snippet']}")
                btn_open = Gtk.Button(label="Öffnen", valign=Gtk.Align.CENTER)
                btn_open.connect("clicked", lambda _b, fp=str(p): subprocess.Popen(["xdg-open", fp], start_new_session=True))
                ar.add_suffix(btn_open)
                self.listbox.append(ar)
            return False

        def _on_search(self, _w: Any) -> None:
            q = self.en_query.get_text().strip()
            if not q:
                return
            self.lbl_info.set_text(f"Durchsuche Dokumente nach „{q}“...")
            root = Path.home() / "Dokumente"

            def worker() -> None:
                hits = search_documents(q, root, max_results=50)
                GLib.idle_add(self._show_results, hits, q)

            threading.Thread(target=worker, daemon=True).start()

        def _on_process_inbox(self, _b: Any) -> None:
            self.lbl_info.set_text("Verarbeite ~/Dokumente/Posteingang mit OCR (DE/EN)...")

            def worker() -> None:
                rc = cmd_process_inbox(default_inbox_dir(), default_archive_dir(), "deu+eng", True, False)
                msg = "Posteingang erfolgreich per OCR archiviert." if rc == 0 else f"Fehler beim Archivieren (Exit {rc})."
                GLib.idle_add(self.lbl_info.set_text, msg)

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioPaperlessApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-paperless",
        description="Kosmio OS Papierloses Büro & Dokumenten-Volltextsuche (Poppler, Tesseract, Ghostscript, ripgrep-all)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Dokumenten-Suche & Posteingang öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von rga, Poppler, Tesseract, Posteingang & Archiv")
    p_st.add_argument("--json", action="store_true")

    p_ocr = sub.add_parser("ocr-pdf", help="PDF oder Bild in durchsuchbares PDF/A mit OCR-Textschicht umwandeln")
    p_ocr.add_argument("--input", type=Path, required=True)
    p_ocr.add_argument("--output", type=Path, default=None)
    p_ocr.add_argument("--lang", default="deu+eng")
    p_ocr.add_argument("--pdfa", action="store_true", default=True)
    p_ocr.add_argument("--dpi", type=int, default=300)

    p_in = sub.add_parser("process-inbox", help="Alle Dokumente im Posteingang per OCR ins Archiv übernehmen")
    p_in.add_argument("--inbox", type=Path, default=None)
    p_in.add_argument("--archive", type=Path, default=None)
    p_in.add_argument("--lang", default="deu+eng")
    p_in.add_argument("--no-pdfa", action="store_true")

    p_sr = sub.add_parser("search", help="Blitz-Volltextsuche über PDF, ODT, DOCX, EPUB & Textdateien")
    p_sr.add_argument("--query", required=True)
    p_sr.add_argument("--path", type=Path, default=Path.home() / "Dokumente")
    p_sr.add_argument("--max-results", type=int, default=50)
    p_sr.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Paperless] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "ocr-pdf":
        out = args.output or args.input.with_name(f"{args.input.stem}_searchable.pdf")
        return ocr_to_searchable_pdf(args.input.expanduser(), out.expanduser(), args.lang, args.pdfa, args.dpi, args.dry_run)
    if args.command == "process-inbox":
        inbox = args.inbox.expanduser() if args.inbox else default_inbox_dir()
        archive = args.archive.expanduser() if args.archive else default_archive_dir()
        return cmd_process_inbox(inbox, archive, args.lang, not args.no_pdfa, args.dry_run)
    if args.command == "search":
        hits = search_documents(args.query, args.path.expanduser(), args.max_results)
        if args.json:
            print(json.dumps({"query": args.query, "count": len(hits), "hits": hits}, indent=2, ensure_ascii=False))
        else:
            print(f"=== {len(hits)} Treffer für „{args.query}“ in {args.path} ===")
            for h in hits:
                print(f"  {h['file']}:{h['line']} — {h['snippet']}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

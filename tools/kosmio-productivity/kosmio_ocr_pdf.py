#!/usr/bin/env python3
"""
Kosmio OS Screenshot-OCR & PDF-Pro-Suite (kosmio-ocr-pdf)

Bietet:
  1. Live Screenshot-OCR unter Wayland (slurp + grim + Tesseract DE/EN + wl-copy) —
     markierten Text direkt aus beliebigen Fenstern, Bildern oder Videos kopieren!
  2. Datei-OCR für PNG/JPG/TIFF/WebP via Tesseract (deu + eng)
  3. PDF-Pro-Suite: PDF Arranger (Zusammenführen, Teilen, Drehen, Zuschneiden) & Evince Viewer
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def list_tesseract_langs() -> list[str]:
    if shutil.which("tesseract"):
        p = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return [ln.strip() for ln in p.stdout.splitlines()[1:] if ln.strip()]
    return []


def cmd_status(as_json: bool) -> int:
    langs = list_tesseract_langs()
    payload: dict[str, Any] = {
        "tool": "Kosmio Screenshot-OCR & PDF-Pro-Suite",
        "tesseract_installed": bool(shutil.which("tesseract")),
        "ocr_languages": langs,
        "grim_installed": bool(shutil.which("grim")),
        "slurp_installed": bool(shutil.which("slurp")),
        "wl_copy_installed": bool(shutil.which("wl-copy")),
        "pdfarranger_installed": bool(shutil.which("pdfarranger")),
        "evince_installed": bool(shutil.which("evince")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Screenshot-OCR & PDF-Pro-Suite ===")
    print(f"Tesseract OCR        : {'OK (' + ', '.join(langs) + ')' if payload['tesseract_installed'] else 'Im ISO enthalten (deu + eng)'}")
    print(f"Wayland Capture      : grim={payload['grim_installed']}, slurp={payload['slurp_installed']}, wl-copy={payload['wl_copy_installed']}")
    print(f"PDF-Pro Apps         : pdfarranger={payload['pdfarranger_installed']}, evince={payload['evince_installed']}")
    return 0


def cmd_screenshot_ocr(lang: str, dry_run: bool) -> int:
    print(f"[OCR] Screenshot-Text-Extraktor (Wayland slurp -> grim -> tesseract -l {lang} -> wl-copy)")
    if dry_run:
        print(f"  [DRY-RUN] $ region=$(slurp) && grim -g \"$region\" - | tesseract stdin stdout -l {lang} | wl-copy")
        return 0

    for req in ("slurp", "grim", "tesseract"):
        if not shutil.which(req):
            print(f"[FEHLER] Benötigtes Werkzeug '{req}' nicht installiert.", file=sys.stderr)
            return 1

    sel = subprocess.run(["slurp"], capture_output=True, text=True, check=False)
    if sel.returncode != 0 or not sel.stdout.strip():
        print("[OCR] Auswahl abgebrochen.")
        return 0
    geom = sel.stdout.strip()

    with tempfile.TemporaryDirectory(prefix="kosmio-ocr-") as td:
        shot = Path(td) / "capture.png"
        g_res = subprocess.run(["grim", "-g", geom, str(shot)], capture_output=True, text=True, check=False)
        if g_res.returncode != 0 or not shot.exists():
            print(f"[FEHLER] Screenshot fehlgeschlagen: {g_res.stderr.strip()}", file=sys.stderr)
            return g_res.returncode or 1

        ocr = subprocess.run(["tesseract", str(shot), "stdout", "-l", lang], capture_output=True, text=True, check=False)
        if ocr.returncode != 0:
            print(f"[FEHLER] Tesseract OCR fehlgeschlagen: {ocr.stderr.strip()}", file=sys.stderr)
            return ocr.returncode
        text = ocr.stdout.strip()

    if not text:
        print("[OCR] Kein Text im markierten Bereich erkannt.")
        return 0

    if shutil.which("wl-copy"):
        subprocess.run(["wl-copy"], input=text, text=True, check=False)
    if shutil.which("notify-send"):
        preview = (text[:110] + "…") if len(text) > 110 else text
        subprocess.run(["notify-send", "Kosmio Screenshot-OCR", f"In Zwischenablage kopiert:\n{preview}"], check=False)
    print(text)
    return 0


def cmd_ocr_image(input_path: str, lang: str, copy_clip: bool, dry_run: bool) -> int:
    cmd = ["tesseract", input_path, "stdout", "-l", lang]
    print(f"[OCR] Extrahiere Text aus '{input_path}' ({lang}): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("tesseract"):
        print("[FEHLER] tesseract ist nicht installiert.", file=sys.stderr)
        return 1
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        print(res.stderr.strip(), file=sys.stderr)
        return res.returncode
    text = res.stdout.strip()
    if copy_clip and text and shutil.which("wl-copy"):
        subprocess.run(["wl-copy"], input=text, text=True, check=False)
    print(text)
    return 0


def cmd_pdf_arrange(files: list[str], dry_run: bool) -> int:
    cmd = ["pdfarranger", *files]
    print(f"[PDF-Pro] Starte PDF Arranger: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("pdfarranger"):
        print("[FEHLER] pdfarranger ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_pdf_view(file_path: str | None, dry_run: bool) -> int:
    cmd = ["evince", *([file_path] if file_path else [])]
    print(f"[PDF-Pro] Starte Dokumentenbetrachter (Evince): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("evince"):
        print("[FEHLER] evince ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-ocr-pdf",
        description="Kosmio OS Screenshot-OCR (Tesseract DE/EN) & PDF-Pro-Suite (PDF Arranger + Evince)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="OCR-Sprachen, Wayland-Capture & PDF-Pro Status anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_sc = sub.add_parser("screenshot-ocr", help="Bildschirmbereich markieren, Text erkennen & kopieren")
    p_sc.add_argument("--lang", default="deu+eng", help="Tesseract-Sprachen (Standard: deu+eng)")

    p_im = sub.add_parser("ocr-image", help="Text aus einer Bilddatei extrahieren")
    p_im.add_argument("--input", required=True, help="Pfad zur Bilddatei")
    p_im.add_argument("--lang", default="deu+eng", help="Tesseract-Sprachen")
    p_im.add_argument("--copy", action="store_true", help="Ergebnis direkt in Zwischenablage kopieren")

    p_pa = sub.add_parser("pdf-arrange", help="PDF Arranger öffnen (Zusammenführen, Teilen, Drehen, Zuschneiden)")
    p_pa.add_argument("files", nargs="*", help="Optionale PDF-Dateien")

    p_pv = sub.add_parser("pdf-view", help="PDF Dokumentenbetrachter (Evince) öffnen")
    p_pv.add_argument("--file", default=None, help="Optionale PDF-Datei")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "screenshot-ocr":
        return cmd_screenshot_ocr(args.lang, args.dry_run)
    if args.command == "ocr-image":
        return cmd_ocr_image(args.input, args.lang, args.copy, args.dry_run)
    if args.command == "pdf-arrange":
        return cmd_pdf_arrange(args.files, args.dry_run)
    if args.command == "pdf-view":
        return cmd_pdf_view(args.file, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

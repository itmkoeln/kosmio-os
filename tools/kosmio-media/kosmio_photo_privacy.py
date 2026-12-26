#!/usr/bin/env python3
"""
Kosmio OS RAW-Foto-Studio & Privacy-Metadaten-Cleaner (kosmio-photo-privacy)

Vereint:
  - Darktable (Professionelle nicht-destruktive RAW-Entwicklung & Fotoverwaltung)
  - mat2 (Metadata Anonymisation Toolkit 2 — entfernt GPS, Kameraseriennummern, PDF/Office-Autoren)
  - ExifTool (Tiefenanalyse & Fallback-Bereinigung für Fotos, RAWs, PDFs & Mediendateien)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


SENSITIVE_KEYS = (
    "GPS",
    "Make",
    "Model",
    "SerialNumber",
    "Lens",
    "Author",
    "Creator",
    "Producer",
    "Software",
    "Artist",
    "OwnerName",
    "CreateDate",
    "ModifyDate",
)


def default_cleaned_path(src: Path) -> Path:
    return src.with_name(f"{src.stem}.cleaned{src.suffix}")


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio RAW-Foto-Studio & Privacy-Metadaten-Cleaner",
        "darktable_installed": bool(shutil.which("darktable")),
        "mat2_installed": bool(shutil.which("mat2")),
        "exiftool_installed": bool(shutil.which("exiftool")),
        "supported_privacy_formats": ["JPEG", "PNG", "WebP", "HEIC", "TIFF", "PDF", "DOCX/ODT", "MP4", "MP3", "FLAC"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS RAW-Foto-Studio & Privacy-Metadaten-Cleaner ===")
    print(f"Darktable (RAW-Studio)   : {'OK' if payload['darktable_installed'] else 'Im ISO enthalten'}")
    print(f"mat2 (Metadaten-Cleaner) : {'OK' if payload['mat2_installed'] else 'Im ISO enthalten'}")
    print(f"ExifTool (EXIF/XMP/PDF)  : {'OK' if payload['exiftool_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_darktable(path: str | None, dry_run: bool) -> int:
    cmd = ["darktable"] + ([path] if path else [])
    print(f"[RAW-Studio] Starte Darktable: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("darktable"):
        print("[FEHLER] darktable ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def cmd_inspect(file_path: Path, as_json: bool, dry_run: bool) -> int:
    if not file_path.is_file():
        print(f"[FEHLER] Datei nicht gefunden: {file_path}", file=sys.stderr)
        return 2
    if dry_run:
        payload = {"file": str(file_path), "dry_run": True, "tool": "exiftool/mat2"}
        print(json.dumps(payload, indent=2, ensure_ascii=False) if as_json else f"[Metadaten] Dry-Run Analyse: {file_path}")
        return 0
    if shutil.which("exiftool"):
        res = subprocess.run(["exiftool", "-j", str(file_path)], capture_output=True, text=True, check=False)
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout)[0]
            sensitive = {k: v for k, v in data.items() if any(tag.lower() in k.lower() for tag in SENSITIVE_KEYS)}
            if as_json:
                print(json.dumps({"file": str(file_path), "sensitive_metadata": sensitive, "total_tags": len(data)}, indent=2, ensure_ascii=False))
                return 0
            print(f"=== Metadaten-Analyse: {file_path.name} ({len(data)} Tags gesamt) ===")
            if not sensitive:
                print("Keine sensiblen GPS-, Kamera- oder Autoren-Metadaten gefunden.")
            else:
                for k, v in sensitive.items():
                    print(f"  {k}: {v}")
            return 0
    if shutil.which("mat2"):
        return subprocess.run(["mat2", "-s", str(file_path)], check=False).returncode
    print("[FEHLER] Weder exiftool noch mat2 installiert.", file=sys.stderr)
    return 1


def cmd_clean(file_path: Path, inplace: bool, output: Path | None, dry_run: bool) -> int:
    if not file_path.is_file():
        print(f"[FEHLER] Datei nicht gefunden: {file_path}", file=sys.stderr)
        return 2
    target = file_path if inplace else (output or default_cleaned_path(file_path))
    print(f"[Privacy-Cleaner] Bereinige Metadaten: {file_path} -> {target} (inplace={inplace})")
    if dry_run:
        return 0

    if shutil.which("mat2"):
        if inplace:
            rc = subprocess.run(["mat2", "--inplace", str(file_path)], check=False).returncode
        else:
            rc = subprocess.run(["mat2", str(file_path)], check=False).returncode
            produced = default_cleaned_path(file_path)
            if rc == 0 and output and produced.exists() and produced.resolve() != output.resolve():
                shutil.move(str(produced), str(output))
        if rc == 0:
            print(f"[Privacy-Cleaner] Metadaten erfolgreich via mat2 entfernt -> {target}")
            return 0

    if shutil.which("exiftool"):
        if not inplace:
            shutil.copy2(file_path, target)
        rc = subprocess.run(["exiftool", "-all=", "-overwrite_original", str(target)], check=False).returncode
        if rc == 0:
            print(f"[Privacy-Cleaner] Metadaten erfolgreich via ExifTool entfernt -> {target}")
        return rc

    print("[FEHLER] Weder mat2 noch exiftool installiert.", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-photo-privacy",
        description="Kosmio OS RAW-Foto-Studio (Darktable) & Privacy-Metadaten-Cleaner (mat2 + ExifTool)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen, keine Dateien ändern")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status von Darktable, mat2 & ExifTool anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_dt = sub.add_parser("darktable", help="Darktable RAW-Foto-Studio öffnen")
    p_dt.add_argument("--path", default=None, help="Optionales Bild oder Foto-Verzeichnis")

    p_in = sub.add_parser("inspect", help="Sensible GPS-, Kamera- & Autoren-Metadaten einer Datei anzeigen")
    p_in.add_argument("--file", type=Path, required=True, help="Zu prüfende Datei")
    p_in.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_cl = sub.add_parser("clean", help="Alle identifizierenden Metadaten aus Bild/PDF/Media entfernen")
    p_cl.add_argument("--file", type=Path, required=True, help="Zu bereinigende Datei")
    p_cl.add_argument("--inplace", action="store_true", help="Originaldatei direkt überschreiben")
    p_cl.add_argument("--output", type=Path, default=None, help="Optionaler Zielpfad für bereinigte Kopie")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "darktable":
        return cmd_darktable(args.path, args.dry_run)
    if args.command == "inspect":
        return cmd_inspect(args.file, args.json, args.dry_run)
    if args.command == "clean":
        return cmd_clean(args.file, args.inplace, args.output, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

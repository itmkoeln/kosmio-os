#!/usr/bin/env python3
"""
Kosmio OS Waydroid Android Image Pre-Seeder (download_waydroid_images.py)

Lädt beim ISO-Build die aktuellen offiziellen x86_64-Images (LineageOS System +
Mainline Vendor) von ota.waydro.id herunter und entpackt `system.img` sowie
`vendor.img` nach `/usr/share/waydroid-extra/images/`.

Besonderheiten:
- Nutzt `curl` mit echtem Fortschritt, `--connect-timeout`, `--speed-limit` &
  `-A "curl/8.0"` (verhindert SourceForge-HTML-Redirects und ewige Hänger!).
- Persistenter Download-Cache (`--cache-dir`): lädt die ~1,5 GB nur einmalig
  herunter und nutzt das geprüfte ZIP bei weiteren ISO-Builds sofort wieder.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

SYSTEM_URLS = {
    "GAPPS": "https://ota.waydro.id/system/lineage/waydroid_x86_64/GAPPS.json",
    "VANILLA": "https://ota.waydro.id/system/lineage/waydroid_x86_64/VANILLA.json",
}
VENDOR_URL = "https://ota.waydro.id/vendor/waydroid_x86_64/MAINLINE.json"


def log(msg: str, err: bool = False) -> None:
    print(msg, file=sys.stderr if err else sys.stdout, flush=True)


def fetch_latest_entry(ota_url: str) -> dict[str, str]:
    req = urllib.request.Request(ota_url, headers={"User-Agent": "curl/8.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    entries = data.get("response", [])
    if not entries:
        raise RuntimeError(f"Keine OTA-Einträge gefunden in {ota_url}")
    entries.sort(key=lambda e: int(e.get("datetime", 0)), reverse=True)
    return entries[0]


def download_zip(zip_url: str, dest_zip: Path, max_seconds: int = 300) -> None:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    part_zip = dest_zip.with_suffix(dest_zip.suffix + ".part")

    if dest_zip.exists() and zipfile.is_zipfile(dest_zip):
        mb = dest_zip.stat().st_size // (1024 * 1024)
        log(f"[Waydroid-DL] Nutze gecachtes Archiv: {dest_zip.name} ({mb} MiB)")
        return

    log(f"[Waydroid-DL] Lade {dest_zip.name} ({zip_url}) ...")
    if shutil.which("curl"):
        cmd = [
            "curl", "-fL",
            "-A", "curl/8.0",
            "--connect-timeout", "20",
            "--speed-limit", "20480",
            "--speed-time", "30",
            "--max-time", str(max_seconds),
            "--retry", "2",
            "--retry-delay", "3",
            "--progress-bar",
            "-o", str(part_zip),
            zip_url,
        ]
        proc = subprocess.run(cmd, check=False)
        if proc.returncode != 0 or not part_zip.exists():
            part_zip.unlink(missing_ok=True)
            raise RuntimeError(f"curl abgebrochen/Timeout (Exit-Code {proc.returncode}) für {zip_url}")
    else:
        req = urllib.request.Request(zip_url, headers={"User-Agent": "curl/8.0"})
        downloaded = 0
        with urllib.request.urlopen(req, timeout=30) as resp, part_zip.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if downloaded % (50 * 1024 * 1024) < 1024 * 1024:
                    log(f"[Waydroid-DL]   ... {downloaded // (1024 * 1024)} MiB geladen")

    if not zipfile.is_zipfile(part_zip):
        part_zip.unlink(missing_ok=True)
        raise RuntimeError(f"Geladene Datei ist kein gültiges ZIP (Mirror-Redirect?): {zip_url}")

    shutil.move(str(part_zip), str(dest_zip))


def download_and_extract_img(
    entry: dict[str, str],
    target_img: Path,
    cache_dir: Path | None,
    max_seconds: int = 300,
) -> None:
    zip_url = entry["url"]
    fname = entry.get("filename") or f"{target_img.stem}.zip"
    target_img.parent.mkdir(parents=True, exist_ok=True)

    if cache_dir is not None:
        zpath = cache_dir / fname
        download_zip(zip_url, zpath, max_seconds=max_seconds)
        extract_img_from_zip(zpath, target_img)
    else:
        with tempfile.TemporaryDirectory(prefix="kosmio-waydroid-dl-") as td:
            zpath = Path(td) / fname
            download_zip(zip_url, zpath, max_seconds=max_seconds)
            extract_img_from_zip(zpath, target_img)


def extract_img_from_zip(zpath: Path, target_img: Path) -> None:
    log(f"[Waydroid-DL] Entpacke {zpath.name} -> {target_img.name} ...")
    with zipfile.ZipFile(zpath, "r") as zf:
        img_members = [m for m in zf.namelist() if m.endswith(".img")]
        if not img_members:
            raise RuntimeError(f"Keine .img-Datei im Archiv {zpath}")
        with zf.open(img_members[0]) as src, target_img.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
    log(f"[Waydroid-DL] Fertig -> {target_img} ({target_img.stat().st_size // (1024 * 1024)} MiB)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Waydroid x86_64 Offline Image Downloader")
    parser.add_argument("--out-dir", type=Path, required=True, help="Zielverzeichnis (z. B. airootfs/usr/share/waydroid-extra/images)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Persistentes Cache-Verzeichnis für ZIP-Archive")
    parser.add_argument("--variant", choices=["GAPPS", "VANILLA"], default="GAPPS", help="Android-Variante (Standard: GAPPS)")
    parser.add_argument("--max-seconds", type=int, default=300, help="Timeout pro Archiv in Sekunden (Standard: 300)")
    parser.add_argument("--check-only", action="store_true", help="Nur Konfiguration prüfen, nichts laden")
    args = parser.parse_args(argv)

    if args.check_only:
        log(f"[Waydroid-DL] Check-Only: Ziel={args.out_dir}, Variante={args.variant}, OTA={SYSTEM_URLS[args.variant]}")
        return 0

    try:
        log(f"[Waydroid-DL] Frage aktuelle OTA-Metadaten für {args.variant} & MAINLINE ab...")
        sys_entry = fetch_latest_entry(SYSTEM_URLS[args.variant])
        ven_entry = fetch_latest_entry(VENDOR_URL)
        download_and_extract_img(sys_entry, args.out_dir / "system.img", args.cache_dir, max_seconds=args.max_seconds)
        download_and_extract_img(ven_entry, args.out_dir / "vendor.img", args.cache_dir, max_seconds=args.max_seconds)
        meta = {
            "variant": args.variant,
            "system_filename": sys_entry.get("filename", ""),
            "system_version": sys_entry.get("version", ""),
            "vendor_filename": ven_entry.get("filename", ""),
        }
        (args.out_dir / "kosmio-waydroid-images.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        log("[Waydroid-DL] Android-System- & Vendor-Images vollständig in der ISO vorabgepackt!")
        return 0
    except Exception as exc:
        log(f"[Waydroid-DL] Hinweis: Offline-Download übersprungen ({exc}) – Waydroid lädt Images beim ersten Start nach.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

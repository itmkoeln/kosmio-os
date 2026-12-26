#!/usr/bin/env python3
"""
Kosmio Studio-Ingest — Automatische SD-/CFexpress-Kamera-Pipeline mit Doppel-Kopie, SHA-256 & Proxies
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

RAW_EXTS = {".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2", ".pef", ".srw", ".iiq"}
PHOTO_EXTS = {".jpg", ".jpeg", ".heif", ".heic", ".tif", ".tiff", ".png"}
VIDEO_EXTS = {".mp4", ".mov", ".mxf", ".mts", ".m2ts", ".mkv", ".braw", ".r3d", ".avi"}
ALL_MEDIA_EXTS = RAW_EXTS | PHOTO_EXTS | VIDEO_EXTS


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()).strip("_")
    return cleaned or "Studio_Ingest"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def media_category(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in RAW_EXTS:
        return "RAW"
    if ext in VIDEO_EXTS:
        return "VIDEO"
    if ext in PHOTO_EXTS:
        return "PHOTO"
    return None


def detect_camera_cards() -> list[dict[str, Any]]:
    roots: list[Path] = []
    for base in (Path("/run/media"), Path("/media")):
        if base.exists():
            try:
                for p in base.rglob("*"):
                    if p.is_dir() and p.name.upper() in ("DCIM", "M4ROOT", "AVCHD"):
                        roots.append(p.parent)
            except PermissionError:
                pass
    seen: set[str] = set()
    cards: list[dict[str, Any]] = []
    for r in roots:
        key = str(r)
        if key not in seen:
            seen.add(key)
            cards.append({"mount": key, "name": r.name})
    return cards


def scan_source(source: Path) -> dict[str, Any]:
    if not source.exists():
        raise FileNotFoundError(f"Quellordner nicht gefunden: {source}")
    files: list[dict[str, Any]] = []
    counts = {"RAW": 0, "VIDEO": 0, "PHOTO": 0}
    total_bytes = 0
    for p in sorted(source.rglob("*")):
        if not p.is_file():
            continue
        cat = media_category(p)
        if not cat:
            continue
        st = p.stat()
        counts[cat] += 1
        total_bytes += st.st_size
        files.append(
            {
                "rel": str(p.relative_to(source)).replace("\\", "/"),
                "path": str(p),
                "category": cat,
                "size": st.st_size,
                "mtime": dt.datetime.fromtimestamp(st.st_mtime, tz=dt.timezone.utc).strftime("%Y-%m-%d"),
            }
        )
    return {
        "source": str(source),
        "total_files": len(files),
        "total_bytes": total_bytes,
        "counts": counts,
        "files": files,
    }


def _build_proxy_cmd(src: Path, dst: Path, codec: str) -> list[str]:
    if codec == "nvenc":
        vcodec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "24"]
    elif codec == "vaapi":
        vcodec = ["-vaapi_device", "/dev/dri/renderD128", "-vf", "format=nv12,hwupload,scale_vaapi=w=1280:h=-2", "-c:v", "h264_vaapi", "-qp", "24"]
    else:
        vcodec = ["-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24"]
    return ["ffmpeg", "-y", "-i", str(src), *vcodec, "-c:a", "aac", "-b:a", "128k", str(dst)]


def run_ingest(
    source: Path,
    dest: Path,
    backup_dest: Path | None,
    project: str,
    proxies: bool,
    proxy_codec: str,
    eject_device: str | None,
    dry_run: bool,
) -> dict[str, Any]:
    scan = scan_source(source)
    date_tag = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    batch_name = f"{date_tag}_{_slug(project)}"
    primary_root = dest / batch_name
    backup_root = (backup_dest / batch_name) if backup_dest is not None else None

    entries: list[dict[str, Any]] = []
    proxy_jobs: list[dict[str, Any]] = []
    verified_all = True

    if not dry_run:
        primary_root.mkdir(parents=True, exist_ok=True)
        if backup_root is not None:
            backup_root.mkdir(parents=True, exist_ok=True)

    for item in scan["files"]:
        src_path = Path(item["path"])
        cat = item["category"]
        rel_name = Path(item["rel"]).name
        p_target = primary_root / cat / rel_name
        b_target = (backup_root / cat / rel_name) if backup_root is not None else None

        src_hash = sha256_file(src_path)
        p_hash = src_hash
        b_hash = src_hash if b_target is not None else None

        if not dry_run:
            p_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, p_target)
            p_hash = sha256_file(p_target)
            if p_hash != src_hash:
                verified_all = False

            if b_target is not None:
                b_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, b_target)
                b_hash = sha256_file(b_target)
                if b_hash != src_hash:
                    verified_all = False

        entry = {
            "category": cat,
            "source": str(src_path),
            "primary": str(p_target),
            "backup": str(b_target) if b_target is not None else None,
            "size": item["size"],
            "sha256": src_hash,
            "primary_verified": p_hash == src_hash,
            "backup_verified": (b_hash == src_hash) if b_target is not None else None,
        }
        entries.append(entry)

        if proxies and cat == "VIDEO":
            proxy_out = primary_root / "PROXIES" / f"{src_path.stem}_proxy.mp4"
            cmd = _build_proxy_cmd(p_target if not dry_run else src_path, proxy_out, proxy_codec)
            job_status = "dry-run"
            if not dry_run:
                proxy_out.parent.mkdir(parents=True, exist_ok=True)
                if shutil.which("ffmpeg"):
                    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                    job_status = "ok" if proc.returncode == 0 else f"rc={proc.returncode}"
                else:
                    job_status = "skipped-no-ffmpeg"
            proxy_jobs.append({"source": str(p_target), "proxy": str(proxy_out), "cmd": cmd, "status": job_status})

    manifest = {
        "tool": "kosmio-ingest",
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
        "created_at": _now_iso(),
        "project": project,
        "batch_name": batch_name,
        "source": str(source),
        "primary_root": str(primary_root),
        "backup_root": str(backup_root) if backup_root is not None else None,
        "total_files": len(entries),
        "total_bytes": scan["total_bytes"],
        "verified_100_percent": verified_all,
        "dry_run": dry_run,
        "entries": entries,
        "proxies": proxy_jobs,
    }

    manifest_path = primary_root / "INGEST_MANIFEST.json"
    sums_path = primary_root / "SHA256SUMS.txt"
    if not dry_run:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        sums_lines = [f"{e['sha256']}  {e['category']}/{Path(e['primary']).name}" for e in entries]
        sums_path.write_text("\n".join(sums_lines) + ("\n" if sums_lines else ""), encoding="utf-8", newline="\n")
        if backup_root is not None:
            (backup_root / "INGEST_MANIFEST.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )

    eject_result: dict[str, Any] | None = None
    if eject_device:
        if not verified_all:
            eject_result = {"device": eject_device, "status": "blocked-verification-failed"}
        elif dry_run:
            eject_result = {"device": eject_device, "status": "dry-run-safe-eject"}
        elif shutil.which("udisksctl"):
            u1 = subprocess.run(["udisksctl", "unmount", "-b", eject_device], capture_output=True, text=True, check=False)
            u2 = subprocess.run(["udisksctl", "power-off", "-b", eject_device], capture_output=True, text=True, check=False)
            eject_result = {"device": eject_device, "unmount_rc": u1.returncode, "poweroff_rc": u2.returncode}
        else:
            eject_result = {"device": eject_device, "status": "skipped-no-udisksctl"}

    manifest["manifest_path"] = str(manifest_path)
    manifest["eject"] = eject_result
    return manifest


def verify_manifest(manifest_path: Path) -> dict[str, Any]:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    ok = 0
    corrupted: list[str] = []
    missing: list[str] = []
    for entry in data.get("entries", []):
        p = Path(entry["primary"])
        if not p.exists():
            missing.append(str(p))
            continue
        if sha256_file(p) == entry["sha256"]:
            ok += 1
        else:
            corrupted.append(str(p))
    return {
        "manifest": str(manifest_path),
        "total": len(data.get("entries", [])),
        "ok": ok,
        "corrupted": corrupted,
        "missing": missing,
        "valid": len(corrupted) == 0 and len(missing) == 0,
    }


def launch_gui(dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Studio-Ingest] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioIngestApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.StudioIngest")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Studio-Ingest — Kamera- & Karten-Pipeline")
            win.set_default_size(780, 560)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Studio-Ingest",
                    subtitle="Doppel-Kopie • SHA-256 Verifikation • Kdenlive-Proxies — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            cards = detect_camera_cards()
            card_text = ", ".join(c["mount"] for c in cards) if cards else "Keine SD-/CFexpress-Karte unter /run/media erkannt."
            box.append(Gtk.Label(label=f"Erkannte Speicherkarten: {card_text}", xalign=0))

            src_entry = Gtk.Entry(placeholder_text="Quellordner (z. B. /run/media/$USER/EOS_DIGITAL)")
            dst_entry = Gtk.Entry(placeholder_text="Primär-Ziel (z. B. ~/Videos/Studio)")
            bak_entry = Gtk.Entry(placeholder_text="Optionales Backup-Ziel (z. B. /mnt/NAS/Archiv)")
            prj_entry = Gtk.Entry(text="Drehtag")
            proxy_chk = Gtk.CheckButton(label="Kdenlive-Proxies (1280p) automatisch erzeugen")
            out_lbl = Gtk.Label(label="Bereit für SHA-256-verifizierten Kamera-Ingest.", xalign=0)
            out_lbl.set_wrap(True)

            for w in (src_entry, dst_entry, bak_entry, prj_entry, proxy_chk):
                box.append(w)

            run_btn = Gtk.Button(label="Ingest & SHA-256 Verifikation starten")
            run_btn.add_css_class("suggested-action")

            def on_start(_b: Any) -> None:
                s = src_entry.get_text().strip()
                d = dst_entry.get_text().strip()
                if not s or not d:
                    out_lbl.set_text("Bitte Quelle und Primär-Ziel angeben.")
                    return
                b_txt = bak_entry.get_text().strip()
                try:
                    res = run_ingest(
                        Path(s).expanduser(),
                        Path(d).expanduser(),
                        Path(b_txt).expanduser() if b_txt else None,
                        prj_entry.get_text().strip() or "Drehtag",
                        bool(proxy_chk.get_active()),
                        "auto",
                        None,
                        dry_run,
                    )
                    out_lbl.set_text(
                        f"Fertig: {res['total_files']} Dateien kopiert & verifiziert ({'100 % OK' if res['verified_100_percent'] else 'FEHLER'}) -> {res['primary_root']}"
                    )
                except Exception as err:
                    out_lbl.set_text(f"Fehler: {err}")

            run_btn.connect("clicked", on_start)
            box.append(run_btn)
            box.append(out_lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    app = KosmioIngestApp()
    return int(app.run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kosmio-ingest",
        description="Kosmio Studio-Ingest — Automatische SD-/CFexpress-Kamera-Pipeline mit SHA-256-Verifikation",
    )
    p.add_argument("--dry-run", action="store_true", help="Simuliert Kopie, Proxies & Auswerfen ohne Dateien zu schreiben")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4 Studio-Ingest-Oberfläche")

    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt erkannte Speicherkarten & Encoder-Verfügbarkeit")
    st.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    sc = sub.add_parser("scan", help="Scannt eine Speicherkarte nach RAWs, Fotos & Videos")
    sc.add_argument("--source", type=Path, required=True, help="Quellverzeichnis der Speicherkarte")
    sc.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    ig = sub.add_parser("ingest", help="Kopiert Medien auf 1–2 Ziele inkl. 100%% SHA-256-Verifikation")
    ig.add_argument("--source", type=Path, required=True, help="Quellordner (Speicherkarte)")
    ig.add_argument("--dest", type=Path, required=True, help="Primäres Zielverzeichnis")
    ig.add_argument("--backup-dest", type=Path, default=None, help="Zweites Backup-Zielverzeichnis")
    ig.add_argument("--project", default="Drehtag", help="Projektname für den Zielordner")
    ig.add_argument("--proxies", action="store_true", help="Erzeugt Kdenlive-Proxies für Videos")
    ig.add_argument("--proxy-codec", choices=("auto", "vaapi", "nvenc", "x264"), default="auto", help="Hardware-Encoder für Proxies")
    ig.add_argument("--eject-device", default=None, help="Block-Gerät zum sicheren Auswerfen nach 100%%-Prüfung")
    ig.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    vf = sub.add_parser("verify", help="Verifiziert ein bestehendes INGEST_MANIFEST.json auf Bitfehler")
    vf.add_argument("--manifest", type=Path, required=True, help="Pfad zur INGEST_MANIFEST.json")
    vf.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        return launch_gui(args.dry_run)

    if not args.cmd or args.cmd == "status":
        payload = {
            "cards": detect_camera_cards(),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "udisksctl": bool(shutil.which("udisksctl")),
            "supported_raw": sorted(RAW_EXTS),
            "supported_video": sorted(VIDEO_EXTS),
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        if getattr(args, "as_json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"[Studio-Ingest] Karten: {len(payload['cards'])} | ffmpeg: {payload['ffmpeg']} | udisksctl: {payload['udisksctl']}")
        return 0

    if args.cmd == "scan":
        res = scan_source(args.source)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Studio-Ingest] {res['total_files']} Dateien ({res['counts']}) — {res['total_bytes']} Bytes")
        return 0

    if args.cmd == "ingest":
        res = run_ingest(
            args.source,
            args.dest,
            args.backup_dest,
            args.project,
            args.proxies,
            args.proxy_codec,
            args.eject_device,
            args.dry_run,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(
                f"[Studio-Ingest] {res['total_files']} Dateien -> {res['primary_root']} "
                f"(Verifikation: {'100 % OK' if res['verified_100_percent'] else 'FEHLER'})"
            )
        return 0 if res["verified_100_percent"] else 2

    if args.cmd == "verify":
        res = verify_manifest(args.manifest)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Studio-Ingest] Verify: {res['ok']}/{res['total']} OK | Korrupt: {len(res['corrupted'])} | Fehlend: {len(res['missing'])}")
        return 0 if res["valid"] else 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

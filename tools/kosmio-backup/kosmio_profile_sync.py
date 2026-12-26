#!/usr/bin/env python3
"""
Kosmio OS 1-Klick Profil-Export & -Import (kosmio-profile-sync)
Copyright © 2026 Thomas Müller (itm)

Sichert & überträgt das komplette persönliche Kosmio-Setup als komprimiertes
`.kosmio-profile.tar.zst` Archiv inkl. SHA-256-Integritäts-Manifest & Backup:
  - GirAncora Konfiguration (~/.config/GirAncora)
  - Kosmio Themes, GTK3/4, Qt5/6 & LuxoraView (~/.config/kosmio, gtk-*, qt*ct, LuxoraView)
  - COSMIC Desktop-Layout, Panel, Dock & Hotkeys (~/.config/cosmic)
  - PipeWire, WirePlumber & EasyEffects Audio-Presets
  - OBS Studio Profile & Szenen (~/.config/obs-studio)
  - Nachlade-Bundle-Status (~/.local/state/kosmio/pending-bundles.json & /etc/kosmio/first-install-bundles.conf)
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROFILE_SCOPES: dict[str, list[str]] = {
    "girancora": [".config/GirAncora"],
    "theme": [".config/kosmio", ".config/gtk-3.0", ".config/gtk-4.0", ".config/qt5ct", ".config/qt6ct", ".config/LuxoraView"],
    "cosmic": [".config/cosmic"],
    "pipewire": [".config/pipewire", ".config/wireplumber", ".config/easyeffects"],
    "obs": [".config/obs-studio"],
    "bundles": [".local/state/kosmio/pending-bundles.json", ".config/kosmio/first-install-bundles.conf"],
}
MANIFEST_NAME = "KOSMIO_PROFILE_MANIFEST.json"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compress_zstd_or_gz(raw_tar: bytes) -> tuple[bytes, str]:
    """Komprimiert tar-Bytes bevorzugt als echtes Zstandard (Python 3.14 compression.zstd oder zstd CLI), sonst gzip."""
    try:
        from compression import zstd as _py_zstd  # type: ignore

        return _py_zstd.compress(raw_tar, level=3), "zstd"
    except Exception:
        pass
    if shutil.which("zstd"):
        p = subprocess.run(["zstd", "-q", "-3", "-c"], input=raw_tar, capture_output=True, check=False)
        if p.returncode == 0 and p.stdout.startswith(ZSTD_MAGIC):
            return p.stdout, "zstd"
    import gzip

    return gzip.compress(raw_tar, compresslevel=6), "gzip"


def _decompress_archive_bytes(blob: bytes) -> tuple[bytes, str]:
    if blob.startswith(ZSTD_MAGIC):
        try:
            from compression import zstd as _py_zstd  # type: ignore

            return _py_zstd.decompress(blob), "zstd"
        except Exception:
            pass
        if shutil.which("zstd"):
            p = subprocess.run(["zstd", "-q", "-d", "-c"], input=blob, capture_output=True, check=False)
            if p.returncode == 0:
                return p.stdout, "zstd"
        raise RuntimeError("Zstandard-Archiv erkannt, aber weder Python compression.zstd noch 'zstd' verfügbar.")
    if blob.startswith(b"\x1f\x8b"):
        import gzip

        return gzip.decompress(blob), "gzip"
    return blob, "tar"


def export_profile(
    output_path: Path,
    home: Path | None = None,
    scopes: list[str] | None = None,
    system_bundles_conf: Path = Path("/etc/kosmio/first-install-bundles.conf"),
    dry_run: bool = False,
) -> dict[str, Any]:
    target_home = (home or Path.home()).resolve()
    chosen_scopes = [s for s in (scopes or list(PROFILE_SCOPES.keys())) if s in PROFILE_SCOPES]
    if not chosen_scopes:
        chosen_scopes = list(PROFILE_SCOPES.keys())

    entries: list[tuple[str, bytes]] = []
    manifest_files: dict[str, str] = {}

    for scope in chosen_scopes:
        for rel in PROFILE_SCOPES[scope]:
            src = target_home / rel
            if not src.exists():
                continue
            if src.is_file():
                arc = f"home/{rel}"
                data = src.read_bytes()
                entries.append((arc, data))
                manifest_files[arc] = _sha256_bytes(data)
            elif src.is_dir():
                for fp in sorted(src.rglob("*")):
                    if not fp.is_file() or fp.is_symlink():
                        continue
                    rel_fp = fp.relative_to(target_home).as_posix()
                    arc = f"home/{rel_fp}"
                    data = fp.read_bytes()
                    entries.append((arc, data))
                    manifest_files[arc] = _sha256_bytes(data)

    if "bundles" in chosen_scopes and system_bundles_conf.exists() and system_bundles_conf.is_file():
        arc = "system/first-install-bundles.conf"
        data = system_bundles_conf.read_bytes()
        entries.append((arc, data))
        manifest_files[arc] = _sha256_bytes(data)

    manifest = {
        "format": "kosmio-profile-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scopes": chosen_scopes,
        "files_count": len(manifest_files),
        "sha256": manifest_files,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    result: dict[str, Any] = {
        "tool": "Kosmio Profil-Export",
        "output": str(output_path),
        "home": str(target_home),
        "scopes": chosen_scopes,
        "files_count": len(manifest_files),
        "dry_run": dry_run,
    }
    if dry_run:
        return result

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        mi = tarfile.TarInfo(name=MANIFEST_NAME)
        mi.size = len(manifest_bytes)
        tf.addfile(mi, io.BytesIO(manifest_bytes))
        for arc, data in entries:
            ti = tarfile.TarInfo(name=arc)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))

    compressed, codec = _compress_zstd_or_gz(buf.getvalue())
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(compressed)
    result["codec"] = codec
    result["archive_bytes"] = len(compressed)
    result["archive_sha256"] = _sha256_bytes(compressed)
    return result


def inspect_profile(archive_path: Path) -> dict[str, Any]:
    raw_tar, codec = _decompress_archive_bytes(archive_path.read_bytes())
    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
        m_member = tf.getmember(MANIFEST_NAME)
        m_file = tf.extractfile(m_member)
        assert m_file is not None
        manifest = json.loads(m_file.read().decode("utf-8"))
        verified = 0
        mismatches: list[str] = []
        for arc, exp_hash in manifest.get("sha256", {}).items():
            f_obj = tf.extractfile(arc)
            if f_obj is None:
                mismatches.append(arc)
                continue
            if _sha256_bytes(f_obj.read()) == exp_hash:
                verified += 1
            else:
                mismatches.append(arc)
    return {
        "archive": str(archive_path),
        "codec": codec,
        "format": manifest.get("format"),
        "created_at": manifest.get("created_at"),
        "scopes": manifest.get("scopes", []),
        "files_count": manifest.get("files_count", 0),
        "verified_files": verified,
        "integrity_ok": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def import_profile(
    archive_path: Path,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    target_home = (home or Path.home()).resolve()
    raw_tar, codec = _decompress_archive_bytes(archive_path.read_bytes())
    restored: list[str] = []
    backed_up: list[str] = []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup_dir = target_home / ".local" / "state" / "kosmio" / f"profile-import-backup-{stamp}"

    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
        m_file = tf.extractfile(MANIFEST_NAME)
        if m_file is None:
            raise ValueError("Kein gültiges KOSMIO_PROFILE_MANIFEST.json im Archiv.")
        manifest = json.loads(m_file.read().decode("utf-8"))
        sha_map: dict[str, str] = manifest.get("sha256", {})

        for arc, exp_hash in sha_map.items():
            if not arc.startswith("home/"):
                continue
            rel = arc.removeprefix("home/")
            rel_path = Path(rel)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                raise ValueError(f"Unsicherer Archivpfad blockiert: {arc}")
            f_obj = tf.extractfile(arc)
            if f_obj is None:
                continue
            data = f_obj.read()
            if _sha256_bytes(data) != exp_hash:
                raise ValueError(f"SHA-256-Prüfsummenfehler für {arc} — Import abgebrochen!")
            dst = (target_home / rel_path).resolve()
            if target_home not in dst.parents:
                raise ValueError(f"Zielpfad außerhalb von HOME blockiert: {dst}")
            if not dry_run:
                if dst.exists():
                    bkp = backup_dir / rel_path
                    bkp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, bkp)
                    backed_up.append(rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
            restored.append(rel)

    return {
        "tool": "Kosmio Profil-Import",
        "archive": str(archive_path),
        "codec": codec,
        "home": str(target_home),
        "dry_run": dry_run,
        "restored_count": len(restored),
        "backed_up_count": len(backed_up),
        "backup_dir": str(backup_dir) if backed_up else "",
        "restored_files": restored,
    }


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioProfileSyncApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.ProfileSync")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — 1-Klick Profil-Export & -Import")
            win.set_default_size(780, 480)
            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Profil-Backup & Umzug",
                    subtitle="GirAncora • Themes • COSMIC • PipeWire • OBS • Nachlade-Bundles (.kosmio-profile.tar.zst)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Profil-Archiv (.kosmio-profile.tar.zst)")
            default_out = str(Path.home() / "Dokumente" / "kosmio-mein-profil.kosmio-profile.tar.zst")
            self.ent_path = Adw.EntryRow(title="Archiv-Pfad")
            self.ent_path.set_text(default_out)
            grp.add(self.ent_path)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            b_exp = Gtk.Button(label="1-Klick Profil exportieren")
            b_exp.add_css_class("suggested-action")
            b_exp.connect("clicked", self._on_export)
            b_imp = Gtk.Button(label="Profil sicher importieren (mit Backup)")
            b_imp.connect("clicked", self._on_import)
            row.append(b_exp)
            row.append(b_imp)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit. Alle Dateien werden beim Import per SHA-256 geprüft.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_export(self, *_: object) -> None:
            p = Path(self.ent_path.get_text().strip()).expanduser()
            res = export_profile(p)
            self.lbl.set_text(f"Exportiert: {res['files_count']} Dateien ({res.get('codec', 'zstd')}) -> {p}")

        def _on_import(self, *_: object) -> None:
            p = Path(self.ent_path.get_text().strip()).expanduser()
            if not p.exists():
                self.lbl.set_text(f"Archiv nicht gefunden: {p}")
                return
            res = import_profile(p)
            self.lbl.set_text(f"Importiert: {res['restored_count']} Dateien (SHA-256 OK, {res['backed_up_count']} vorher gesichert).")

    return int(KosmioProfileSyncApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-profile-sync", description="Kosmio OS 1-Klick Profil-Export & -Import (.kosmio-profile.tar.zst)")
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Profil-Sync-Oberfläche öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Unterstützte Profil-Bereiche anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ex = sub.add_parser("export", help="Komplettes Kosmio-Profil als .kosmio-profile.tar.zst exportieren")
    p_ex.add_argument("--output", required=True, help="Ziel-Archivpfad (.kosmio-profile.tar.zst)")
    p_ex.add_argument("--home", type=Path, default=None, help="Alternatives Benutzer-Home")
    p_ex.add_argument("--scopes", default="", help="Kommagetrennte Bereiche (Standard: alle)")
    p_ex.add_argument("--json", action="store_true")

    p_in = sub.add_parser("inspect", help="Profil-Archiv prüfen (Manifest & SHA-256)")
    p_in.add_argument("--archive", required=True, help="Pfad zum Profil-Archiv")
    p_in.add_argument("--json", action="store_true")

    p_im = sub.add_parser("import", help="Profil-Archiv mit SHA-256-Prüfung & Auto-Backup importieren")
    p_im.add_argument("--archive", required=True, help="Pfad zum Profil-Archiv")
    p_im.add_argument("--home", type=Path, default=None, help="Alternatives Ziel-Home")
    p_im.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[ProfileSync] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)

    if args.command in (None, "status"):
        payload = {"tool": "Kosmio 1-Klick Profil-Export & -Import", "scopes": PROFILE_SCOPES}
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print("=== Kosmio OS Profil-Export & -Import (.kosmio-profile.tar.zst) ===")
            for k, paths in PROFILE_SCOPES.items():
                print(f"  - {k:10s}: {', '.join(paths)}")
        return 0

    if args.command == "export":
        scopes = [s.strip() for s in args.scopes.split(",") if s.strip()] or None
        res = export_profile(Path(args.output), home=args.home, scopes=scopes, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[ProfileSync] Exportiert: {res['files_count']} Dateien ({res.get('codec', 'dry-run')}) -> {res['output']}")
        return 0

    if args.command == "inspect":
        res = inspect_profile(Path(args.archive))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[ProfileSync] Archiv: {res['archive']} | Codec: {res['codec']} | Dateien: {res['files_count']} | SHA-256: {'OK' if res['integrity_ok'] else 'FEHLER'}")
        return 0 if res["integrity_ok"] else 2

    if args.command == "import":
        res = import_profile(Path(args.archive), home=args.home, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[ProfileSync] Importiert: {res['restored_count']} Dateien nach {res['home']} (Backup: {res['backed_up_count']})")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS Gaming-Tresor: GE-Proton Updater & Savegame-Backup (kosmio-gamevault)

Verwaltet ohne externe AUR-Helper das komplette Gaming-Ökosystem:
  - 1-Klick GE-Proton Release-Downloader & SHA-512-verifizierte Installation für Steam, Lutris & Heroic
  - Versioniertes Savegame-Backup & sicheres Restore (Steam/Proton, Wine-Prefix, DOSBox, ScummVM, RetroArch)
  - 1-Klick-Bereinigung alter Steam Shader-Caches & temporärer Prefix-Caches
  - Native GTK4/Libadwaita-Oberfläche + CLI
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

GE_PROTON_API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases"
USER_AGENT = "Kosmio-OS-GameVault/2026"


def discover_proton_dirs(home: Path | None = None) -> dict[str, Path]:
    h = home or Path.home()
    return {
        "steam": h / ".local" / "share" / "Steam" / "compatibilitytools.d",
        "lutris": h / ".local" / "share" / "lutris" / "runners" / "wine",
        "heroic": h / ".config" / "heroic" / "tools" / "proton",
    }


def discover_save_sources(home: Path | None = None) -> dict[str, Path]:
    h = home or Path.home()
    return {
        "steam": h / ".local" / "share" / "Steam" / "userdata",
        "wine": h / ".local" / "share" / "kosmio" / "winprefix" / "drive_c" / "users",
        "dosbox": h / ".local" / "share" / "kosmio" / "dosbox",
        "scummvm": h / ".local" / "share" / "scummvm" / "saves",
        "retroarch": h / ".config" / "retroarch" / "saves",
    }


def default_vault_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Dokumente" / "Kosmio-GameVault"


def list_installed_protons(home: Path | None = None) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for target, folder in discover_proton_dirs(home).items():
        if folder.exists():
            result[target] = sorted(p.name for p in folder.iterdir() if p.is_dir())
        else:
            result[target] = []
    return result


def fetch_remote_ge_releases(limit: int = 8) -> list[dict[str, str]]:
    req = urllib.request.Request(f"{GE_PROTON_API}?per_page={max(1, min(20, limit))}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    releases: list[dict[str, str]] = []
    for item in data:
        tar_url = ""
        sha_url = ""
        for asset in item.get("assets", []):
            name = str(asset.get("name", ""))
            if name.endswith(".tar.gz"):
                tar_url = str(asset.get("browser_download_url", ""))
            elif name.endswith(".sha512sum"):
                sha_url = str(asset.get("browser_download_url", ""))
        if tar_url:
            releases.append(
                {
                    "tag": str(item.get("tag_name", "")),
                    "published_at": str(item.get("published_at", "")),
                    "tar_url": tar_url,
                    "sha_url": sha_url,
                }
            )
    return releases


def _sha512_file(path: Path) -> str:
    h = hashlib.sha512()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_install_proton(tag: str, target: str, dry_run: bool, home: Path | None = None) -> int:
    dirs = discover_proton_dirs(home)
    selected = list(dirs.keys()) if target == "all" else [target]
    print(f"[GameVault/Proton] Gewünschte Version: {tag} | Ziele: {', '.join(selected)}")
    if dry_run:
        for t in selected:
            print(f"  [Dry-Run] Würde GE-Proton ({tag}) nach {dirs[t]} installieren.")
        return 0

    releases = fetch_remote_ge_releases(limit=15)
    if not releases:
        print("[FEHLER] Konnte keine GE-Proton Releases von GitHub abrufen.")
        return 1
    chosen = releases[0] if tag == "latest" else next((r for r in releases if r["tag"] == tag), None)
    if not chosen:
        print(f"[FEHLER] GE-Proton Tag '{tag}' nicht gefunden.")
        return 1

    print(f"[GameVault/Proton] Lade {chosen['tag']} herunter...")
    with tempfile.TemporaryDirectory(prefix="kosmio-geproton-") as tmp:
        tmp_dir = Path(tmp)
        tar_path = tmp_dir / f"{chosen['tag']}.tar.gz"
        req = urllib.request.Request(chosen["tar_url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as resp, tar_path.open("wb") as out:
            shutil.copyfileobj(resp, out)

        if chosen["sha_url"]:
            sreq = urllib.request.Request(chosen["sha_url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(sreq, timeout=20) as sresp:
                expected = sresp.read().decode("utf-8").strip().split()[0].lower()
            actual = _sha512_file(tar_path).lower()
            if actual != expected:
                print(f"[FEHLER] SHA-512 Prüfsumme ungültig! Erwartet {expected[:16]}..., erhalten {actual[:16]}...")
                return 1
            print("[GameVault/Proton] SHA-512 Prüfsumme verifiziert (OK).")

        primary_dir = dirs[selected[0]]
        primary_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tar_path, "r:gz") as tf:
            tf.extractall(path=primary_dir, filter="data")
        extracted = primary_dir / chosen["tag"]
        print(f"[GameVault/Proton] Installiert nach {extracted}")

        for extra_target in selected[1:]:
            extra_dir = dirs[extra_target]
            extra_dir.mkdir(parents=True, exist_ok=True)
            link_path = extra_dir / chosen["tag"]
            if not link_path.exists():
                try:
                    link_path.symlink_to(extracted)
                except OSError:
                    shutil.copytree(extracted, link_path)
            print(f"[GameVault/Proton] Bereitgestellt für {extra_target}: {link_path}")
    return 0


def cmd_backup_saves(
    out_dir: Path,
    sources_filter: list[str],
    dry_run: bool,
    home: Path | None = None,
) -> int:
    sources = discover_save_sources(home)
    active = {k: v for k, v in sources.items() if k in sources_filter and v.exists()}
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    archive_path = out_dir / f"kosmio-saves-{stamp}.zip"

    print(f"[GameVault/Backup] Quellen: {', '.join(active.keys()) if active else '(keine gefunden)'}")
    print(f"[GameVault/Backup] Ziel-Archiv: {archive_path}")
    if dry_run:
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sources": list(active.keys()),
        "files": [],
    }
    file_count = 0
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src_name, src_dir in active.items():
            for fp in sorted(src_dir.rglob("*")):
                if not fp.is_file():
                    continue
                rel = fp.relative_to(src_dir).as_posix()
                arc_name = f"saves/{src_name}/{rel}"
                zf.write(fp, arcname=arc_name)
                digest = hashlib.sha256(fp.read_bytes()).hexdigest()
                manifest["files"].append({"source": src_name, "rel": rel, "sha256": digest, "bytes": fp.stat().st_size})
                file_count += 1
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    print(f"[GameVault/Backup] Fertig: {file_count} Spielstand-Datei(en) gesichert in {archive_path}")
    return 0


def cmd_restore_saves(archive_path: Path, dry_run: bool, home: Path | None = None) -> int:
    if not archive_path.exists():
        print(f"[FEHLER] Archiv nicht gefunden: {archive_path}")
        return 1
    sources = discover_save_sources(home)
    restored = 0
    with zipfile.ZipFile(archive_path, "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        for entry in manifest.get("files", []):
            src_name = str(entry["source"])
            rel = str(entry["rel"])
            if src_name not in sources or ".." in Path(rel).parts or Path(rel).is_absolute():
                continue
            target = sources[src_name] / rel
            arc_name = f"saves/{src_name}/{rel}"
            if dry_run:
                print(f"  [Dry-Run] Restore {arc_name} -> {target}")
                restored += 1
                continue
            raw = zf.read(arc_name)
            if hashlib.sha256(raw).hexdigest() != entry.get("sha256"):
                print(f"[WARNUNG] SHA-256 Abweichung bei {arc_name} — übersprungen.")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            restored += 1
    print(f"[GameVault/Restore] {restored} Datei(en) wiederhergestellt.")
    return 0


def cmd_clean_caches(dry_run: bool, home: Path | None = None) -> int:
    h = home or Path.home()
    cache_dirs = [
        h / ".local" / "share" / "Steam" / "steamapps" / "shadercache",
        h / ".cache" / "mesa_shader_cache",
        h / ".cache" / "nvidia",
        h / ".cache" / "lutris",
    ]
    total_bytes = 0
    for cdir in cache_dirs:
        if not cdir.exists():
            continue
        size = sum(p.stat().st_size for p in cdir.rglob("*") if p.is_file())
        total_bytes += size
        print(f"[GameVault/Cache] {cdir}: {size / (1024 * 1024):.1f} MiB")
        if not dry_run:
            for item in cdir.iterdir():
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
    action = "würden freigegeben" if dry_run else "freigegeben"
    print(f"[GameVault/Cache] Gesamt: {total_bytes / (1024 * 1024):.1f} MiB {action}.")
    return 0


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    protons = list_installed_protons(home)
    saves = discover_save_sources(home)
    vault = default_vault_dir(home)
    backups = sorted(vault.glob("kosmio-saves-*.zip")) if vault.exists() else []
    payload: dict[str, Any] = {
        "tool": "Kosmio Gaming-Tresor (GE-Proton & Savegame-Backup)",
        "installed_protons": protons,
        "save_sources_present": {k: v.exists() for k, v in saves.items()},
        "vault_dir": str(vault),
        "backup_count": len(backups),
        "latest_backup": str(backups[-1]) if backups else None,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Gaming-Tresor (GE-Proton & Savegames) ===")
    for k, items in protons.items():
        print(f"GE-Proton ({k:<6}) : {len(items)} installiert ({', '.join(items[:3]) if items else 'bereit für 1-Klick-Download'})")
    present = [k for k, ok in payload["save_sources_present"].items() if ok]
    print(f"Savegame-Quellen   : {', '.join(present) if present else 'werden beim ersten Spielstart erkannt'}")
    print(f"Tresor-Backups     : {len(backups)} in {vault}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioGameVaultApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.GameVault")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Gaming-Tresor (GE-Proton & Savegames)")
            win.set_default_size(840, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Gaming-Tresor",
                    subtitle="GE-Proton 1-Klick-Updater • Versioniertes Savegame-Backup • Shader-Cache-Cleaner",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_ge = Gtk.Button(label="Neuestes GE-Proton installieren (Steam/Lutris/Heroic)")
            btn_ge.add_css_class("suggested-action")
            btn_ge.connect("clicked", lambda _b: self._run_task("Installiere GE-Proton...", lambda: cmd_install_proton("latest", "all", False)))
            btn_bk = Gtk.Button(label="Alle Spielstände sichern")
            btn_bk.connect("clicked", lambda _b: self._run_task("Sichere Spielstände...", lambda: cmd_backup_saves(default_vault_dir(), list(discover_save_sources().keys()), False)))
            btn_cl = Gtk.Button(label="Shader-Caches bereinigen")
            btn_cl.connect("clicked", lambda _b: self._run_task("Bereinige Shader-Caches...", lambda: cmd_clean_caches(False)))
            for w in (btn_ge, btn_bk, btn_cl):
                row.append(w)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            self.buf.set_text("Bereit — wähle eine Aktion oben (GE-Proton Update, Savegame-Backup oder Cache-Bereinigung).\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _append(self, text: str) -> bool:
            self.buf.insert(self.buf.get_end_iter(), text + "\n")
            return False

        def _run_task(self, title: str, fn: Any) -> None:
            self._append(f"\n>>> {title}")

            def worker() -> None:
                try:
                    rc = fn()
                    GLib.idle_add(self._append, f"[{'OK' if rc == 0 else 'FEHLER'}] Fertig (Exit {rc}).")
                except Exception as exc:
                    GLib.idle_add(self._append, f"[FEHLER] {exc}")

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioGameVaultApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-gamevault",
        description="Kosmio OS Gaming-Tresor: GE-Proton Updater, Savegame-Backup & Shader-Cache-Cleaner",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Gaming-Tresor GUI öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Installierte GE-Proton-Versionen & Savegame-Backups anzeigen")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--home", type=Path, default=None)

    p_lp = sub.add_parser("list-proton", help="Lokale oder aktuelle Remote GE-Proton-Versionen auflisten")
    p_lp.add_argument("--remote", action="store_true")
    p_lp.add_argument("--limit", type=int, default=8)
    p_lp.add_argument("--json", action="store_true")

    p_ip = sub.add_parser("install-proton", help="GE-Proton herunterladen, prüfen & installieren")
    p_ip.add_argument("--tag", default="latest")
    p_ip.add_argument("--target", choices=["all", "steam", "lutris", "heroic"], default="all")
    p_ip.add_argument("--home", type=Path, default=None)

    p_bk = sub.add_parser("backup-saves", help="Versioniertes Spielstand-Backup (ZIP + SHA-256 Manifest)")
    p_bk.add_argument("--out-dir", type=Path, default=None)
    p_bk.add_argument("--sources", default="steam,wine,dosbox,scummvm,retroarch")
    p_bk.add_argument("--home", type=Path, default=None)

    p_rs = sub.add_parser("restore-saves", help="Spielstand-Backup verifiziert wiederherstellen")
    p_rs.add_argument("--archive", type=Path, required=True)
    p_rs.add_argument("--home", type=Path, default=None)

    p_cl = sub.add_parser("clean-caches", help="Steam/Mesa/NVIDIA/Lutris Shader-Caches sicher bereinigen")
    p_cl.add_argument("--home", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[GameVault] GTK4 nicht verfügbar ({exc}), wechsle auf Status:")
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), getattr(args, "home", None))
    if args.command == "list-proton":
        if args.remote:
            rels = fetch_remote_ge_releases(args.limit)
            if args.json:
                print(json.dumps(rels, indent=2, ensure_ascii=False))
            else:
                for r in rels:
                    print(f"  {r['tag']} ({r['published_at'][:10]})")
            return 0
        installed = list_installed_protons()
        if args.json:
            print(json.dumps(installed, indent=2, ensure_ascii=False))
        else:
            for k, items in installed.items():
                print(f"{k}: {', '.join(items) if items else '(keine)'}")
        return 0
    if args.command == "install-proton":
        return cmd_install_proton(args.tag, args.target, args.dry_run, args.home)
    if args.command == "backup-saves":
        out = args.out_dir.expanduser() if args.out_dir else default_vault_dir(args.home)
        srcs = [s.strip() for s in args.sources.split(",") if s.strip()]
        return cmd_backup_saves(out, srcs, args.dry_run, args.home)
    if args.command == "restore-saves":
        return cmd_restore_saves(args.archive.expanduser(), args.dry_run, args.home)
    if args.command == "clean-caches":
        return cmd_clean_caches(args.dry_run, args.home)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

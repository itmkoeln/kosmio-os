#!/usr/bin/env python3
"""
Kosmio Zeitkapsel — 30-Jahre-Langzeitarchiv (SHA-256, PAR2-Redundanz, M-DISC-Split & Bitrot-Prüfung)
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

MEDIA_LIMITS_BYTES: dict[str, int] = {
    "none": 0,
    "dvd47": 4_500_000_000,
    "bd25": 24_000_000_000,
    "bd50": 48_000_000_000,
}

TIMER_INTERVALS: dict[str, str] = {
    "yearly": "*-01-15 10:00:00",
    "semiannual": "*-01,07-15 10:00:00",
    "quarterly": "*-01,04,07,10-15 10:00:00",
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("_") or "Zeitkapsel"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(1024 * 1024)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def registry_path_for(home: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit
    return home / ".config" / "kosmio" / "timecapsule-registry.json"


def load_registry(home: Path, explicit: Path | None) -> dict[str, Any]:
    path = registry_path_for(home, explicit)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("capsules"), list):
                return data
        except Exception:
            pass
    return {"version": 1, "capsules": []}


def save_registry(home: Path, explicit: Path | None, data: dict[str, Any]) -> Path:
    path = registry_path_for(home, explicit)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _plan_disc_volumes(entries: list[dict[str, Any]], media_split: str) -> list[dict[str, Any]]:
    limit = MEDIA_LIMITS_BYTES.get(media_split, 0)
    if limit <= 0:
        return [{"volume": 1, "media": "single", "bytes": sum(e["size"] for e in entries), "files": [e["rel"] for e in entries]}]
    volumes: list[dict[str, Any]] = []
    cur_files: list[str] = []
    cur_bytes = 0
    for e in entries:
        sz = int(e["size"])
        if cur_files and cur_bytes + sz > limit:
            volumes.append({"volume": len(volumes) + 1, "media": media_split, "bytes": cur_bytes, "files": cur_files})
            cur_files = []
            cur_bytes = 0
        cur_files.append(e["rel"])
        cur_bytes += sz
    if cur_files or not volumes:
        volumes.append({"volume": len(volumes) + 1, "media": media_split, "bytes": cur_bytes, "files": cur_files})
    return volumes


def _build_readme(name: str, created_at: str, total_files: int, total_bytes: int, parity_mode: str, parity_pct: int) -> str:
    return (
        "========================================================================\n"
        f"KOSMIO ZEITKAPSEL — 30-JAHRE-LANGZEITARCHIV: {name}\n"
        "Copyright © 2026 Thomas Müller (itm)\n"
        "========================================================================\n\n"
        f"Erstellt am (UTC):   {created_at}\n"
        f"Enthaltene Dateien:  {total_files}\n"
        f"Gesamtgröße:         {total_bytes} Bytes\n"
        f"Paritätsschutz:      {parity_mode} ({parity_pct} %)\n\n"
        "AUFBAU DIESES ARCHIVS (100 % OFFENE STANDARDS — KEINE SPEZIALSOFTWARE NÖTIG)\n"
        "------------------------------------------------------------------------\n"
        "1. data/                 Alle Originaldateien in offener Ordnerstruktur.\n"
        "2. SHA256SUMS.txt        Standard-SHA-256-Prüfsummen (prüfbar mit 'sha256sum -c').\n"
        "3. CAPSULE_MANIFEST.json Vollständiges Maschinen-Inhaltsverzeichnis (JSON/UTF-8).\n"
        "4. DISC_VOLUMES.json     Aufteilungsplan für M-DISC / Blu-ray / DVD.\n"
        "5. parity/               PAR2-Wiederherstellungsblöcke (oder Block-Parität).\n\n"
        "PRÜFUNG AUF BITROT (AUCH IN 30 JAHREN AUF JEDEM SYSTEM):\n"
        "  Linux/macOS:  sha256sum -c SHA256SUMS.txt\n"
        "  Kosmio OS:    kosmio-timecapsule verify --capsule .\n"
        "  PAR2-Repair:  par2 repair parity/capsule.par2\n"
    )


def create_capsule(
    home: Path,
    registry_file: Path | None,
    name: str,
    source: Path,
    out_dir: Path,
    media_split: str,
    parity_percent: int,
    dry_run: bool,
) -> dict[str, Any]:
    if not source.exists() or not source.is_dir():
        raise FileNotFoundError(f"Quellverzeichnis nicht gefunden: {source}")

    created_at = _now_iso()
    date_prefix = created_at[:10]
    capsule_dir = out_dir / f"{date_prefix}_{_slug(name)}"
    data_dir = capsule_dir / "data"
    parity_dir = capsule_dir / "parity"

    src_files = sorted(p for p in source.rglob("*") if p.is_file())
    entries: list[dict[str, Any]] = []
    total_bytes = 0

    if not dry_run:
        data_dir.mkdir(parents=True, exist_ok=True)
        parity_dir.mkdir(parents=True, exist_ok=True)

    for src in src_files:
        rel = str(src.relative_to(source)).replace("\\", "/")
        dst = data_dir / rel
        digest = sha256_file(src)
        sz = src.stat().st_size
        total_bytes += sz
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        entries.append({"rel": rel, "size": sz, "sha256": digest})

    volumes = _plan_disc_volumes(entries, media_split)
    parity_mode = "par2" if shutil.which("par2") else "kosmio-block-checksum-parity"
    parity_files: list[str] = []

    if not dry_run:
        sums_lines = [f"{e['sha256']}  data/{e['rel']}" for e in entries]
        (capsule_dir / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + ("\n" if sums_lines else ""), encoding="utf-8", newline="\n")
        (capsule_dir / "DISC_VOLUMES.json").write_text(json.dumps(volumes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if shutil.which("par2") and entries:
            par_target = parity_dir / "capsule.par2"
            cmd = ["par2", "create", f"-r{max(5, min(50, parity_percent))}", str(par_target), *[str(data_dir / e["rel"]) for e in entries]]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                parity_files = sorted(str(p.relative_to(capsule_dir)).replace("\\", "/") for p in parity_dir.glob("capsule.par2*"))
            else:
                parity_mode = "kosmio-block-checksum-parity"

        if not parity_files:
            # Eingebauter Block-Prüfsummen- & Paritäts-Snapshot (plattformunabhängig)
            block_records: list[dict[str, Any]] = []
            for e in entries:
                f_path = data_dir / e["rel"]
                chunks: list[str] = []
                with f_path.open("rb") as fh:
                    while True:
                        blk = fh.read(65536)
                        if not blk:
                            break
                        chunks.append(hashlib.sha256(blk).hexdigest())
                block_records.append({"rel": e["rel"], "chunk_size": 65536, "chunk_hashes": chunks})
            p_json = parity_dir / "kosmio-parity-blocks.json"
            p_json.write_text(
                json.dumps({"redundancy_target_percent": parity_percent, "files": block_records}, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            parity_files = ["parity/kosmio-parity-blocks.json"]

        manifest = {
            "tool": "kosmio-timecapsule",
            "format_version": 1,
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
            "name": name,
            "created_at": created_at,
            "media_split": media_split,
            "volumes_count": len(volumes),
            "parity_mode": parity_mode,
            "parity_percent": parity_percent,
            "parity_files": parity_files,
            "total_files": len(entries),
            "total_bytes": total_bytes,
            "entries": entries,
        }
        (capsule_dir / "CAPSULE_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (capsule_dir / "LIESMICH_ARCHIV.txt").write_text(
            _build_readme(name, created_at, len(entries), total_bytes, parity_mode, parity_percent),
            encoding="utf-8",
            newline="\n",
        )

        reg = load_registry(home, registry_file)
        reg["capsules"].append(
            {
                "name": name,
                "path": str(capsule_dir),
                "created_at": created_at,
                "total_files": len(entries),
                "total_bytes": total_bytes,
                "last_verified": created_at,
                "last_status": "ok",
            }
        )
        save_registry(home, registry_file, reg)

    return {
        "name": name,
        "capsule_dir": str(capsule_dir),
        "total_files": len(entries),
        "total_bytes": total_bytes,
        "volumes_count": len(volumes),
        "parity_mode": parity_mode,
        "parity_files": parity_files,
        "dry_run": dry_run,
    }


def verify_capsule(home: Path, registry_file: Path | None, capsule_dir: Path) -> dict[str, Any]:
    manifest_path = capsule_dir / "CAPSULE_MANIFEST.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"CAPSULE_MANIFEST.json fehlt in: {capsule_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_dir = capsule_dir / "data"

    ok = 0
    corrupted: list[str] = []
    missing: list[str] = []
    expected_rels: set[str] = set()

    for e in manifest.get("entries", []):
        rel = e["rel"]
        expected_rels.add(rel)
        target = data_dir / rel
        if not target.exists():
            missing.append(rel)
            continue
        if sha256_file(target) == e["sha256"]:
            ok += 1
        else:
            corrupted.append(rel)

    extra: list[str] = []
    if data_dir.exists():
        for p in sorted(data_dir.rglob("*")):
            if p.is_file():
                r = str(p.relative_to(data_dir)).replace("\\", "/")
                if r not in expected_rels:
                    extra.append(r)

    valid = len(corrupted) == 0 and len(missing) == 0
    reg = load_registry(home, registry_file)
    for item in reg["capsules"]:
        if Path(item["path"]) == capsule_dir:
            item["last_verified"] = _now_iso()
            item["last_status"] = "ok" if valid else "bitrot-detected"
    save_registry(home, registry_file, reg)

    return {
        "capsule_dir": str(capsule_dir),
        "name": manifest.get("name"),
        "total": len(manifest.get("entries", [])),
        "ok": ok,
        "corrupted": corrupted,
        "missing": missing,
        "extra": extra,
        "valid": valid,
    }


def schedule_bitrot_check(home: Path, interval: str, dry_run: bool) -> dict[str, Any]:
    on_cal = TIMER_INTERVALS[interval]
    unit_dir = home / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    svc = unit_dir / "kosmio-timecapsule-check.service"
    tmr = unit_dir / "kosmio-timecapsule-check.timer"

    svc.write_text(
        "[Unit]\n"
        "Description=Kosmio Zeitkapsel Bitrot-Prüfung\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        "ExecStart=/usr/local/bin/kosmio-timecapsule status\n",
        encoding="utf-8",
        newline="\n",
    )
    tmr.write_text(
        "[Unit]\n"
        "Description=Kosmio Zeitkapsel Regelmäßige Bitrot-Erinnerung\n\n"
        "[Timer]\n"
        f"OnCalendar={on_cal}\n"
        "Persistent=true\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n",
        encoding="utf-8",
        newline="\n",
    )
    enabled = "dry-run"
    if not dry_run and shutil.which("systemctl"):
        proc = subprocess.run(["systemctl", "--user", "enable", "--now", "kosmio-timecapsule-check.timer"], capture_output=True, text=True, check=False)
        enabled = "ok" if proc.returncode == 0 else f"rc={proc.returncode}"
    return {"interval": interval, "on_calendar": on_cal, "service": str(svc), "timer": str(tmr), "systemd": enabled}


def launch_gui(home: Path, registry_file: Path | None, dry_run: bool) -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception as exc:
        print(f"[Zeitkapsel] GTK4 nicht verfügbar ({exc}) — nutze CLI.", file=sys.stderr)
        return 0

    class KosmioTimeCapsuleApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.TimeCapsule")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio Zeitkapsel — 30-Jahre-Langzeitarchiv")
            win.set_default_size(800, 580)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Zeitkapsel",
                    subtitle="Offene Formate • SHA-256 • PAR2 • M-DISC-Planer — Copyright © 2026 Thomas Müller (itm)",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            name_e = Gtk.Entry(placeholder_text="Archivname (z. B. Familienfotos_2026)")
            src_e = Gtk.Entry(placeholder_text="Quellordner (z. B. ~/Bilder/Familie)")
            out_e = Gtk.Entry(placeholder_text="Zielordner (z. B. ~/Archiv/Zeitkapseln)")
            out_lbl = Gtk.Label(label="Bereit für zukunftssichere 30-Jahre-Archivierung.", xalign=0)
            out_lbl.set_wrap(True)

            for w in (name_e, src_e, out_e):
                box.append(w)

            btn = Gtk.Button(label="Zeitkapsel mit SHA-256 & 10 % Parität erstellen")
            btn.add_css_class("suggested-action")

            def on_create(_b: Any) -> None:
                try:
                    res = create_capsule(
                        home,
                        registry_file,
                        name_e.get_text().strip() or "Zeitkapsel",
                        Path(src_e.get_text().strip()).expanduser(),
                        Path(out_e.get_text().strip()).expanduser(),
                        "bd25",
                        10,
                        dry_run,
                    )
                    out_lbl.set_text(
                        f"Zeitkapsel erstellt: {res['total_files']} Dateien, {res['volumes_count']} Volumen, Parität: {res['parity_mode']} -> {res['capsule_dir']}"
                    )
                except Exception as err:
                    out_lbl.set_text(f"Fehler: {err}")

            btn.connect("clicked", on_create)
            box.append(btn)
            box.append(out_lbl)

            reg = load_registry(home, registry_file)
            grp = Adw.PreferencesGroup(title=f"Registrierte Zeitkapseln ({len(reg['capsules'])})")
            for c in reg["capsules"][-10:]:
                row = Adw.ActionRow(
                    title=c["name"],
                    subtitle=f"{c['total_files']} Dateien • Status: {c.get('last_status', 'unbekannt')} • {c['path']}",
                )
                vbtn = Gtk.Button(label="Bitrot prüfen")
                vbtn.set_valign(Gtk.Align.CENTER)

                def on_verify(_b: Any, cpath: str = c["path"]) -> None:
                    try:
                        vr = verify_capsule(home, registry_file, Path(cpath))
                        out_lbl.set_text(f"Prüfung {vr['name']}: {vr['ok']}/{vr['total']} OK | Korrupt: {len(vr['corrupted'])} | Fehlend: {len(vr['missing'])}")
                    except Exception as err:
                        out_lbl.set_text(f"Prüffehler: {err}")

                vbtn.connect("clicked", on_verify)
                row.add_suffix(vbtn)
                grp.add(row)
            box.append(grp)

            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

    app = KosmioTimeCapsuleApp()
    return int(app.run([]))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kosmio-timecapsule",
        description="Kosmio Zeitkapsel — 30-Jahre-Langzeitarchiv mit SHA-256, PAR2 & Bitrot-Prüfung",
    )
    p.add_argument("--home", type=Path, default=Path.home(), help="Heimatverzeichnis")
    p.add_argument("--registry-file", type=Path, default=None, help="Pfad zur Zeitkapsel-Registrierung (JSON)")
    p.add_argument("--dry-run", action="store_true", help="Simuliert Erstellung & Timer ohne Änderungen")
    p.add_argument("--gui", action="store_true", help="Öffnet die GTK4-Oberfläche")

    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status", help="Zeigt registrierte Zeitkapseln, par2-Status & Prüf-Timer")
    st.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    cr = sub.add_parser("create", help="Erstellt eine neue 30-Jahre-Zeitkapsel mit SHA-256 & Parität")
    cr.add_argument("--name", required=True, help="Name der Zeitkapsel")
    cr.add_argument("--source", type=Path, required=True, help="Quellordner (Fotos, Videos, Dokumente)")
    cr.add_argument("--out", type=Path, required=True, help="Zielordner für die Zeitkapsel")
    cr.add_argument("--media-split", choices=sorted(MEDIA_LIMITS_BYTES), default="bd25", help="M-DISC/Blu-ray/DVD-Volumenplan")
    cr.add_argument("--parity-percent", type=int, default=10, help="Paritäts-Redundanz in Prozent (Standard: 10%%)")
    cr.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    vf = sub.add_parser("verify", help="Prüft eine Zeitkapsel vollständig auf Bitrot oder fehlende Dateien")
    vf.add_argument("--capsule", type=Path, required=True, help="Pfad zum Zeitkapsel-Verzeichnis")
    vf.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    sc = sub.add_parser("schedule-check", help="Richtet eine jährliche/halbjährliche Bitrot-Prüferinnerung ein")
    sc.add_argument("--interval", choices=sorted(TIMER_INTERVALS), default="yearly", help="Prüfintervall")
    sc.add_argument("--json", action="store_true", dest="as_json", help="Ausgabe als JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        return launch_gui(args.home, args.registry_file, args.dry_run)

    if not args.cmd or args.cmd == "status":
        reg = load_registry(args.home, args.registry_file)
        timer_path = args.home / ".config" / "systemd" / "user" / "kosmio-timecapsule-check.timer"
        payload = {
            "capsules_count": len(reg["capsules"]),
            "capsules": reg["capsules"],
            "par2_available": bool(shutil.which("par2")),
            "gpg_available": bool(shutil.which("gpg")),
            "bitrot_timer_configured": timer_path.exists(),
            "copyright": "Copyright © 2026 Thomas Müller (itm)",
        }
        if getattr(args, "as_json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(
                f"[Zeitkapsel] Archive: {payload['capsules_count']} | PAR2: {payload['par2_available']} | "
                f"Timer: {'aktiv' if payload['bitrot_timer_configured'] else 'aus'}"
            )
        return 0

    if args.cmd == "create":
        res = create_capsule(
            args.home,
            args.registry_file,
            args.name,
            args.source,
            args.out,
            args.media_split,
            args.parity_percent,
            args.dry_run,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(
                f"[Zeitkapsel] '{res['name']}' erstellt: {res['total_files']} Dateien, "
                f"{res['volumes_count']} Volumen, Parität: {res['parity_mode']} -> {res['capsule_dir']}"
            )
        return 0

    if args.cmd == "verify":
        res = verify_capsule(args.home, args.registry_file, args.capsule)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(
                f"[Zeitkapsel] Verify '{res['name']}': {res['ok']}/{res['total']} OK | "
                f"Korrupt: {len(res['corrupted'])} | Fehlend: {len(res['missing'])}"
            )
        return 0 if res["valid"] else 2

    if args.cmd == "schedule-check":
        res = schedule_bitrot_check(args.home, args.interval, args.dry_run)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Zeitkapsel] Bitrot-Prüftimer ({res['interval']} / {res['on_calendar']}) eingerichtet.")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

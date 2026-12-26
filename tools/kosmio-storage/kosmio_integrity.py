#!/usr/bin/env python3
"""
Kosmio OS Daten-Integritäts-, Prüfsummen- & Langzeit-Archiv-Schutz (kosmio-integrity)

Schützt Downloads & Langzeit-Archive gegen Manipulation und Bitrot:
  - Collision (`collision`): GNOME Circle GTK4/Libadwaita Hash-Prüfer (SHA-256, SHA-512, BLAKE3, MD5, CRC32)
  - PAR 2.0 (`par2cmdline`): Erzeugt Reparaturblöcke (z. B. 10 % Redundanz), verifiziert & repariert Archive
  - Nativer Python Hash-Prüfer (`hash`: SHA-256, SHA-512, BLAKE2b, MD5) inkl. Vergleich gegen Soll-Hash
  - Sicheres Datei-Überschreiben (`shred`) mit Bestätigungspflicht
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ALGORITHMS = ("sha256", "sha512", "blake2b", "md5")


def compute_hash(file_path: Path, algo: str = "sha256") -> str:
    h = hashlib.new(algo)
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_hash(file_path: Path, algo: str, expected: str | None, as_json: bool) -> int:
    if not file_path.exists():
        print(f"[FEHLER] Datei nicht gefunden: {file_path}", file=sys.stderr)
        return 1
    digest = compute_hash(file_path, algo)
    match: bool | None = None
    if expected:
        match = digest.lower() == expected.strip().lower()
    payload: dict[str, Any] = {
        "file": str(file_path),
        "algorithm": algo,
        "digest": digest,
        "expected": expected.strip().lower() if expected else None,
        "match": match,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"{algo.upper()}: {digest}  {file_path.name}")
        if match is True:
            print("[OK] Prüfsumme stimmt exakt überein!")
        elif match is False:
            print("[FEHLER] Prüfsumme weicht vom Sollwert ab!", file=sys.stderr)
    return 0 if match is not False else 2


def cmd_par2(action: str, target: Path, redundancy: int, dry_run: bool) -> int:
    red = max(5, min(50, int(redundancy)))
    if action == "create":
        cmd = ["par2", "create", f"-r{red}", str(target)]
    elif action == "verify":
        cmd = ["par2", "verify", str(target)]
    else:
        cmd = ["par2", "repair", str(target)]
    print(f"[Integrity/PAR2] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("par2"):
        print("[FEHLER] par2cmdline (par2) ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_shred(file_path: Path, passes: int, confirm: bool, dry_run: bool) -> int:
    n = max(1, min(7, int(passes)))
    cmd = ["shred", "-v", "-u", "-z", "-n", str(n), str(file_path)]
    print(f"[Integrity/Shred] $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not confirm:
        print("[ABBRUCH] Sicheres Überschreiben erfordert --confirm.", file=sys.stderr)
        return 2
    if not file_path.exists():
        print(f"[FEHLER] Datei nicht gefunden: {file_path}", file=sys.stderr)
        return 1
    if shutil.which("shred"):
        return subprocess.run(cmd, check=False).returncode
    size = file_path.stat().st_size
    with file_path.open("r+b") as fh:
        fh.write(os.urandom(size))
        fh.flush()
    file_path.unlink()
    print(f"[Integrity/Shred] Datei sicher überschrieben & entfernt: {file_path}")
    return 0


def cmd_collision(dry_run: bool) -> int:
    print("[Integrity] Starte Collision (GTK4 Prüfsummen-Prüfer)...")
    if dry_run:
        return 0
    exe = shutil.which("collision") or shutil.which("dev.geopjr.Collision")
    if not exe:
        print("[FEHLER] collision ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Daten-Integrität, Prüfsummen & PAR2-Langzeitschutz",
        "collision_installed": bool(shutil.which("collision") or shutil.which("dev.geopjr.Collision")),
        "par2_installed": bool(shutil.which("par2")),
        "shred_installed": bool(shutil.which("shred")),
        "algorithms": list(ALGORITHMS),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Daten-Integrität & Langzeit-Archiv-Schutz ===")
    print(f"Collision (GTK4 Hash-GUI): {'OK' if payload['collision_installed'] else 'Im ISO enthalten'}")
    print(f"PAR 2.0 (Bitrot-Schutz)  : {'OK' if payload['par2_installed'] else 'Im ISO enthalten'}")
    print(f"shred (Sicheres Löschen) : {'OK' if payload['shred_installed'] else 'Python-Fallback aktiv'}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioIntegrityApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Integrity")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Daten-Integrität & PAR2-Archiv-Schutz")
            win.set_default_size(800, 540)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Daten-Integrität & PAR2",
                    subtitle="Collision (SHA-256/SHA-512/BLAKE3) • PAR 2.0 Bitrot-Schutz • Sicheres Schreddern",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            btn_col = Gtk.Button(label="Collision Hash-Prüfer (GTK4) öffnen")
            btn_col.add_css_class("suggested-action")
            btn_col.connect("clicked", lambda _b: cmd_collision(False))
            box.append(btn_col)

            grp = Adw.PreferencesGroup(title="Direkt-Prüfung & PAR2-Schutz")
            self.en_file = Adw.EntryRow(title="Dateipfad (ISO, ZIP, Archiv...)")
            self.en_exp = Adw.EntryRow(title="Erwarteter SHA-256 Hash (optional)")
            grp.add(self.en_file)
            grp.add(self.en_exp)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_hash = Gtk.Button(label="SHA-256 berechnen / prüfen")
            b_hash.connect("clicked", self._on_hash)
            b_par = Gtk.Button(label="PAR2-Schutz anlegen (10 %)")
            b_par.connect("clicked", self._on_par2)
            row.append(b_hash)
            row.append(b_par)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0, selectable=True)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_hash(self, _b: Any) -> None:
            p = Path(self.en_file.get_text().strip()).expanduser()
            if not p.is_file():
                self.lbl.set_text("Datei nicht gefunden.")
                return
            d = compute_hash(p, "sha256")
            exp = self.en_exp.get_text().strip().lower()
            if exp:
                status = "MATCH (OK)" if d == exp else "ABWEICHUNG!"
                self.lbl.set_text(f"{status}\nSHA-256: {d}")
            else:
                self.lbl.set_text(f"SHA-256: {d}")

        def _on_par2(self, _b: Any) -> None:
            p = Path(self.en_file.get_text().strip()).expanduser()
            if not p.exists():
                self.lbl.set_text("Datei nicht gefunden.")
                return
            rc = cmd_par2("create", p, 10, False)
            self.lbl.set_text("PAR2-Reparaturblöcke erstellt (10 %)." if rc == 0 else f"PAR2 Fehler (Exit {rc}).")

    return int(KosmioIntegrityApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-integrity",
        description="Kosmio OS Daten-Integritäts-, Prüfsummen- & PAR2-Langzeit-Archiv-Schutz",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Integritäts-Werkstatt öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von Collision, PAR2 & shred anzeigen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("collision", help="Collision GTK4 Prüfsummen-Prüfer starten")

    p_hs = sub.add_parser("hash", help="Prüfsumme berechnen und optional gegen Soll-Hash vergleichen")
    p_hs.add_argument("--file", type=Path, required=True)
    p_hs.add_argument("--algo", choices=list(ALGORITHMS), default="sha256")
    p_hs.add_argument("--expected", default=None)
    p_hs.add_argument("--json", action="store_true")

    p_p2 = sub.add_parser("par2", help="PAR 2.0 Bitrot-Reparaturblöcke erstellen, prüfen oder reparieren")
    p_p2.add_argument("--action", choices=["create", "verify", "repair"], default="create")
    p_p2.add_argument("--file", type=Path, required=True)
    p_p2.add_argument("--redundancy", type=int, default=10)

    p_sh = sub.add_parser("shred", help="Datei sicher überschreiben und entfernen")
    p_sh.add_argument("--file", type=Path, required=True)
    p_sh.add_argument("--passes", type=int, default=3)
    p_sh.add_argument("--confirm", action="store_true")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Integrity] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "collision":
        return cmd_collision(args.dry_run)
    if args.command == "hash":
        return cmd_hash(args.file.expanduser(), args.algo, args.expected, args.json)
    if args.command == "par2":
        return cmd_par2(args.action, args.file.expanduser(), args.redundancy, args.dry_run)
    if args.command == "shred":
        return cmd_shred(args.file.expanduser(), args.passes, args.confirm, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

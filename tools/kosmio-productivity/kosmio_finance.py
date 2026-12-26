#!/usr/bin/env python3
"""
Kosmio OS Privates Haushaltsbuch & Bank-CSV-Assistent (kosmio-finance)

100 % lokale Finanzübersicht ohne Cloud-Zwang:
  - HomeBank (`homebank`): Schlankes natives GTK-Haushaltsbuch mit Budgets, Konten & Diagrammen
  - Bank-CSV-Konverter für deutsche Banken (Sparkasse, ING, DKB, Volksbank/VR -> HomeBank CSV)
  - Direkte Anbindung an das Kosmio Paperless Rechnungs- & Belegarchiv (~/Dokumente/Archiv)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

BANK_PRESETS: dict[str, dict[str, Any]] = {
    "generic-de": {
        "label": "Standard Deutsche Bank-CSV (Semikolon)",
        "delimiter": ";",
        "date_cols": ("Buchungstag", "Buchungsdatum", "Valutadatum", "Datum", "Date"),
        "payee_cols": ("Beguenstigter/Zahlungspflichtiger", "Empfänger", "Auftraggeber/Empfänger", "Zahlungsempfänger", "Payee"),
        "memo_cols": ("Verwendungszweck", "Buchungstext", "Memo", "Beschreibung"),
        "amount_cols": ("Betrag", "Betrag (EUR)", "Umsatz", "Amount"),
    },
    "sparkasse": {
        "label": "Sparkasse (CSV-CAMT / MT940)",
        "delimiter": ";",
        "date_cols": ("Buchungstag", "Valutadatum"),
        "payee_cols": ("Beguenstigter/Zahlungspflichtiger", "Begünstigter/Zahlungspflichtiger"),
        "memo_cols": ("Verwendungszweck", "Buchungstext"),
        "amount_cols": ("Betrag",),
    },
    "ing": {
        "label": "ING-DiBa Girokonto CSV",
        "delimiter": ";",
        "date_cols": ("Buchung", "Valuta"),
        "payee_cols": ("Auftraggeber/Empfänger",),
        "memo_cols": ("Verwendungszweck", "Buchungstext"),
        "amount_cols": ("Betrag",),
    },
    "dkb": {
        "label": "DKB Girokonto / Visa CSV",
        "delimiter": ";",
        "date_cols": ("Buchungsdatum", "Buchungstag", "Wertstellung"),
        "payee_cols": ("Zahlungsempfänger*in", "Auftraggeber / Begünstigter"),
        "memo_cols": ("Verwendungszweck",),
        "amount_cols": ("Betrag (€)", "Betrag (EUR)", "Betrag"),
    },
    "volksbank": {
        "label": "Volksbank / Raiffeisenbank (VR-NetWorld)",
        "delimiter": ";",
        "date_cols": ("Buchungstag", "Valuta"),
        "payee_cols": ("Name Zahlungsbeteiligter", "Empfänger/Zahlungspflichtiger"),
        "memo_cols": ("Verwendungszweck",),
        "amount_cols": ("Betrag",),
    },
}


def _normalize_date(raw: str) -> str:
    txt = raw.strip()
    for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(txt, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return txt


def _normalize_amount(raw: str) -> str:
    cleaned = raw.strip().replace("EUR", "").replace("€", "").replace(" ", "")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    return f"{float(cleaned):.2f}"


def _pick_col(row: dict[str, str], candidates: tuple[str, ...]) -> str:
    lower_map = {k.strip().lower(): v for k, v in row.items() if k}
    for cand in candidates:
        val = lower_map.get(cand.lower())
        if val is not None and val.strip():
            return val.strip()
    return ""


def convert_bank_csv_to_homebank(input_csv: Path, output_csv: Path, bank: str = "generic-de", dry_run: bool = False) -> int:
    preset = BANK_PRESETS[bank]
    print(f"[Finance/CSV] Konvertiere {input_csv} ({preset['label']}) -> {output_csv}")
    if dry_run:
        return 0
    if not input_csv.exists():
        print(f"[FEHLER] CSV-Datei nicht gefunden: {input_csv}", file=sys.stderr)
        return 1

    raw_bytes = input_csv.read_bytes()
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    # Überspringe optionale Bank-Kopfzeilen vor dem eigentlichen CSV-Header
    lines = text.splitlines()
    start_idx = 0
    for idx, ln in enumerate(lines):
        if preset["delimiter"] in ln and any(c.lower() in ln.lower() for c in preset["amount_cols"]):
            start_idx = idx
            break
    csv_body = "\n".join(lines[start_idx:])
    reader = csv.DictReader(io.StringIO(csv_body), delimiter=preset["delimiter"])

    out_rows: list[list[str]] = []
    for row in reader:
        raw_amt = _pick_col(row, preset["amount_cols"])
        raw_date = _pick_col(row, preset["date_cols"])
        if not raw_amt or not raw_date:
            continue
        try:
            amt = _normalize_amount(raw_amt)
        except ValueError:
            continue
        payee = _pick_col(row, preset["payee_cols"])
        memo = _pick_col(row, preset["memo_cols"])
        # HomeBank CSV Format: date;payment;info;payee;memo;amount;category;tags
        out_rows.append([_normalize_date(raw_date), "4", "", payee, memo, amt, "", "kosmio-import"])

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.writer(fh, delimiter=";", lineterminator="\n")
        for r in out_rows:
            writer.writerow(r)

    print(f"[Finance/CSV] {len(out_rows)} Buchung(en) im HomeBank-Format geschrieben: {output_csv}")
    return 0


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Privates Haushaltsbuch & Bank-CSV-Assistent",
        "homebank_installed": bool(shutil.which("homebank")),
        "bank_presets": sorted(BANK_PRESETS.keys()),
        "paperless_archive": str(Path.home() / "Dokumente" / "Archiv"),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Privates Haushaltsbuch & Finanzen ===")
    print(f"HomeBank (GTK)   : {'OK' if payload['homebank_installed'] else 'Im ISO enthalten'}")
    print(f"Bank-CSV-Profile : {', '.join(payload['bank_presets'])}")
    print(f"Beleg-Archiv     : {payload['paperless_archive']}")
    return 0


def cmd_launch_homebank(dry_run: bool) -> int:
    print("[Finance] Starte HomeBank...")
    if dry_run:
        return 0
    exe = shutil.which("homebank")
    if not exe:
        print("[FEHLER] homebank ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioFinanceApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Finance")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Privates Haushaltsbuch & Bank-CSV")
            win.set_default_size(780, 500)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Haushaltsbuch & Finanzen",
                    subtitle="HomeBank (100 % Lokal) • Sparkasse/ING/DKB/VR CSV-Konverter • Beleg-Archiv",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            btn_hb = Gtk.Button(label="HomeBank Haushaltsbuch öffnen")
            btn_hb.add_css_class("suggested-action")
            btn_hb.connect("clicked", lambda _b: cmd_launch_homebank(False))
            box.append(btn_hb)

            grp = Adw.PreferencesGroup(title="Bank-CSV -> HomeBank Konverter")
            self.dd_bank = Gtk.DropDown.new_from_strings([f"{k} — {v['label']}" for k, v in BANK_PRESETS.items()])
            row_bank = Adw.ActionRow(title="Bank-Profil")
            row_bank.add_suffix(self.dd_bank)
            self.en_in = Adw.EntryRow(title="Pfad zur Bank-CSV (z. B. ~/Downloads/umsaetze.csv)")
            grp.add(row_bank)
            grp.add(self.en_in)
            box.append(grp)

            btn_conv = Gtk.Button(label="Für HomeBank konvertieren")
            btn_conv.connect("clicked", self._on_convert)
            box.append(btn_conv)

            self.lbl = Gtk.Label(label="Bereit — komplett lokal & offline.", xalign=0.0)
            box.append(self.lbl)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_convert(self, _b: Any) -> None:
            src_txt = self.en_in.get_text().strip()
            if not src_txt:
                self.lbl.set_text("Bitte Pfad zu einer CSV-Datei eingeben.")
                return
            src = Path(src_txt).expanduser()
            dst = src.with_name(f"{src.stem}_homebank.csv")
            bank_key = list(BANK_PRESETS.keys())[int(self.dd_bank.get_selected())]
            rc = convert_bank_csv_to_homebank(src, dst, bank_key, False)
            self.lbl.set_text(f"Fertig: {dst}" if rc == 0 else "Fehler beim Konvertieren.")

    return int(KosmioFinanceApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-finance",
        description="Kosmio OS Privates Haushaltsbuch & Bank-CSV-Konverter (HomeBank)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Finanz- & CSV-Assistent öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status von HomeBank & unterstützten Bank-CSV-Profilen")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("homebank", help="HomeBank Haushaltsbuch direkt öffnen")

    p_cv = sub.add_parser("convert-csv", help="Deutsche Bank-CSV ins HomeBank-Importformat umwandeln")
    p_cv.add_argument("--input", type=Path, required=True)
    p_cv.add_argument("--output", type=Path, default=None)
    p_cv.add_argument("--bank", choices=list(BANK_PRESETS.keys()), default="generic-de")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Finance] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "homebank":
        return cmd_launch_homebank(args.dry_run)
    if args.command == "convert-csv":
        inp = args.input.expanduser()
        out = args.output.expanduser() if args.output else inp.with_name(f"{inp.stem}_homebank.csv")
        return convert_bank_csv_to_homebank(inp, out, args.bank, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

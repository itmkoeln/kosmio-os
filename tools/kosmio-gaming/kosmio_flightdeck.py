#!/usr/bin/env python3
"""
Kosmio FlightDeck — Offline-METAR-Decoder, Top-of-Descent-Rechner, Treibstoff-Planer & Cockpit-Checklisten
Copyright © 2026 Thomas Müller (itm)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

CHECKLISTS: dict[str, list[str]] = {
    "preflight": ["Parkbremse GESETZT", "Batterie & Avionik EIN", "Treibstoffmenge & Balance GEPRÜFT", "ATIS / METAR & QNH EINGESTELLT", "Steuerflächen FREIGÄNGIG"],
    "takeoff": ["Klappen auf Start-Position", "Trimmung auf TAKEOFF", "Lande- & Strobe-Lichter EIN", "Transponder auf TA/RA", "Triebwerkswerte GRÜN"],
    "approach": ["QNH Zielflughafen EINGESTELLT", "Autobrake & Spoiler ARMED", "Fahrwerk AUSGEFAHREN (3 Grün)", "Landeklappen GESETZT", "Go-Around-Höhe EINGEDREHT"],
}


def decode_metar(raw: str) -> dict[str, Any]:
    tokens = raw.strip().upper().split()
    icao = tokens[0] if tokens else "UNKNOWN"
    wind = next((t for t in tokens if re.match(r"^(\d{3}|VRB)\d{2,3}(G\d{2,3})?KT$", t)), "CALM")
    qnh_m = next((re.match(r"^Q(\d{4})$", t) for t in tokens if re.match(r"^Q(\d{4})$", t)), None)
    temp_m = next((re.match(r"^(M?\d{2})/(M?\d{2})$", t) for t in tokens if re.match(r"^(M?\d{2})/(M?\d{2})$", t)), None)
    vis = next((t for t in tokens if re.match(r"^\d{4}$", t) and t != icao), "CAVOK" if "CAVOK" in tokens else "?")
    clouds = [t for t in tokens if re.match(r"^(FEW|SCT|BKN|OVC)\d{3}", t)]

    def _t(val: str) -> int:
        return -int(val[1:]) if val.startswith("M") else int(val)

    return {
        "raw": raw.strip(),
        "icao": icao,
        "wind": wind,
        "visibility_m": vis,
        "clouds": clouds,
        "temp_c": _t(temp_m.group(1)) if temp_m else None,
        "dewpoint_c": _t(temp_m.group(2)) if temp_m else None,
        "qnh_hpa": int(qnh_m.group(1)) if qnh_m else None,
        "copyright": "Copyright © 2026 Thomas Müller (itm)",
    }


def calc_descent(cruise_ft: int, target_ft: int, groundspeed_kt: int, slope_deg: float = 3.0) -> dict[str, Any]:
    delta_ft = max(0, cruise_ft - target_ft)
    # 3-Grad-Standardregel: (Delta_ft / 1000) * 3 NM; VS ≈ GS * 5 ft/min
    factor = 3.0 * (3.0 / max(1.0, slope_deg))
    tod_nm = round((delta_ft / 1000.0) * factor, 1)
    vs_fpm = -int(round(groundspeed_kt * (5.0 * (slope_deg / 3.0))))
    minutes = round((tod_nm / max(60.0, float(groundspeed_kt))) * 60.0, 1)
    return {
        "cruise_ft": cruise_ft,
        "target_ft": target_ft,
        "altitude_loss_ft": delta_ft,
        "groundspeed_kt": groundspeed_kt,
        "slope_deg": slope_deg,
        "tod_distance_nm": tod_nm,
        "vertical_speed_fpm": vs_fpm,
        "est_descent_minutes": minutes,
    }


def launch_gui() -> int:
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # type: ignore
    except Exception:
        return 0

    class App(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Flightdeck")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio FlightDeck — Offline-Cockpit-Begleiter")
            win.set_default_size(800, 560)
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            hb.set_title_widget(Adw.WindowTitle(title="Kosmio FlightDeck", subtitle="METAR-Decoder • TOD-Rechner • Checklisten — Copyright © 2026 Thomas Müller (itm)"))
            tb.add_top_bar(hb)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            m_e = Gtk.Entry(text="EDDF 261050Z 24012KT 9999 FEW035 08/02 Q1018 NOSIG")
            out_lbl = Gtk.Label(label="METAR eingeben und dekodieren.", xalign=0)
            out_lbl.set_wrap(True)
            btn = Gtk.Button(label="METAR offline dekodieren")
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _b: out_lbl.set_text(json.dumps(decode_metar(m_e.get_text()), indent=2, ensure_ascii=False)))
            box.append(m_e)
            box.append(btn)
            box.append(out_lbl)
            grp = Adw.PreferencesGroup(title="Preflight-Checkliste")
            for item in CHECKLISTS["preflight"]:
                grp.add(Adw.ActionRow(title=item))
            box.append(grp)
            sc = Gtk.ScrolledWindow()
            sc.set_child(box)
            tb.set_content(sc)
            win.set_content(tb)
            win.present()

    return int(App().run([]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kosmio-flightdeck", description="Kosmio FlightDeck — Flugsimulator METAR-Decoder, TOD-Rechner & Checklisten")
    p.add_argument("--gui", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", dest="as_json")

    dm = sub.add_parser("decode-metar", help="Dekodiert eine METAR-Wetterzeile 100%% offline")
    dm.add_argument("--metar", required=True)
    dm.add_argument("--json", action="store_true", dest="as_json")

    cd = sub.add_parser("calc-descent", help="Berechnet Top-of-Descent (NM) & Sinkrate (ft/min)")
    cd.add_argument("--cruise-ft", type=int, required=True)
    cd.add_argument("--target-ft", type=int, required=True)
    cd.add_argument("--groundspeed-kt", type=int, default=420)
    cd.add_argument("--slope-deg", type=float, default=3.0)
    cd.add_argument("--json", action="store_true", dest="as_json")

    cl = sub.add_parser("checklist", help="Zeigt Cockpit-Checkliste für eine Flugphase")
    cl.add_argument("--phase", choices=sorted(CHECKLISTS), default="preflight")
    cl.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    if args.gui:
        return launch_gui()
    if not args.cmd or args.cmd == "status":
        out = {"phases": sorted(CHECKLISTS), "offline_ready": True, "copyright": "Copyright © 2026 Thomas Müller (itm)"}
        print(json.dumps(out, indent=2) if getattr(args, "as_json", False) else f"[FlightDeck] Checklisten={out['phases']}")
        return 0
    if args.cmd == "decode-metar":
        res = decode_metar(args.metar)
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else f"[FlightDeck] {res['icao']}: Wind {res['wind']} | QNH {res['qnh_hpa']} hPa | {res['temp_c']}°C")
        return 0
    if args.cmd == "calc-descent":
        res = calc_descent(args.cruise_ft, args.target_ft, args.groundspeed_kt, args.slope_deg)
        print(json.dumps(res, indent=2) if args.as_json else f"[FlightDeck] TOD={res['tod_distance_nm']} NM | VS={res['vertical_speed_fpm']} ft/min ({res['est_descent_minutes']} min)")
        return 0
    if args.cmd == "checklist":
        res = {"phase": args.phase, "items": CHECKLISTS[args.phase]}
        print(json.dumps(res, indent=2, ensure_ascii=False) if args.as_json else "\n".join(f" [ ] {i}" for i in res["items"]))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

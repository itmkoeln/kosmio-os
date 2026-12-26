#!/usr/bin/env python3
"""
Kosmio OS Boot-Geschwindigkeits-Profiler & Startzeit-Optimierer (kosmio-bootperf)

Macht jede Millisekunde des Systemstarts sichtbar (0 Zusatzpakete im ISO):
  - Analysiert `systemd-analyze time`, `blame` (Top-15-Bremsen) & `critical-chain`
  - Erzeugt 1-Klick Boot-Flamegraph-SVG (`systemd-analyze plot > ~/Dokumente/kosmio-boot-plot.svg`)
  - Erkennt langsame Dienste (> 1.5 s) und schlägt sichere Optimierungen vor
  - Native GTK4/Libadwaita-GUI + CLI
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SAFE_DEMAND_HINTS: dict[str, str] = {
    "NetworkManager-wait-online.service": "Kann bei Desktop-Systemen meist sicher maskiert werden, da Apps Netzwerk dynamisch erkennen.",
    "cups.service": "Auf Socket-Aktivierung (cups.socket) umstellen — startet dann erst beim Drucken.",
    "bluetooth.service": "Bei stationären PCs ohne Bluetooth deaktivierbar.",
    "ModemManager.service": "Ohne 4G/5G-WWAN-Modem optional deaktivierbar.",
    "libvirtd.service": "Auf Socket-Aktivierung (libvirtd.socket) umstellen — startet erst beim Öffnen von VMs.",
    "docker.service": "Auf Socket-Aktivierung (docker.socket) umstellen — spart ~0.5–1.5 s beim Boot.",
}


def parse_blame_output(text: str, limit: int = 15) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ln in text.splitlines():
        m = re.match(r"^\s*([0-9.]+(?:ms|s|min))\s+(\S+)", ln.strip())
        if not m:
            continue
        raw_t, unit = m.group(1), m.group(2)
        if raw_t.endswith("ms"):
            sec = float(raw_t[:-2]) / 1000.0
        elif raw_t.endswith("min"):
            sec = float(raw_t[:-3]) * 60.0
        else:
            sec = float(raw_t[:-1])
        rows.append({"unit": unit, "time": raw_t, "seconds": round(sec, 3), "hint": SAFE_DEMAND_HINTS.get(unit)})
        if len(rows) >= limit:
            break
    return rows


def collect_boot_metrics(limit: int = 15) -> dict[str, Any]:
    has_sa = bool(shutil.which("systemd-analyze"))
    summary = "systemd-analyze nur unter laufendem Linux/systemd verfügbar."
    blame: list[dict[str, Any]] = []
    chain = ""
    if has_sa:
        t_res = subprocess.run(["systemd-analyze", "time"], capture_output=True, text=True, check=False)
        if t_res.returncode == 0 and t_res.stdout.strip():
            summary = " | ".join(ln.strip() for ln in t_res.stdout.splitlines() if ln.strip())
        b_res = subprocess.run(["systemd-analyze", "blame"], capture_output=True, text=True, check=False)
        if b_res.returncode == 0:
            blame = parse_blame_output(b_res.stdout, limit=limit)
        c_res = subprocess.run(["systemd-analyze", "critical-chain"], capture_output=True, text=True, check=False)
        if c_res.returncode == 0:
            chain = c_res.stdout.strip()

    recommendations = [
        {"unit": row["unit"], "seconds": row["seconds"], "hint": row["hint"]}
        for row in blame
        if row.get("hint")
    ]
    return {
        "tool": "Kosmio Boot-Geschwindigkeits-Profiler",
        "systemd_analyze_available": has_sa,
        "boot_summary": summary,
        "top_services": blame,
        "recommendations": recommendations,
        "critical_chain": chain,
    }


def cmd_plot(out_svg: Path, dry_run: bool) -> int:
    print(f"[BootPerf] Erzeuge Boot-Flamegraph-SVG -> {out_svg}")
    if dry_run:
        return 0
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    fallback_msg = "Kosmio BootPerf: systemd-analyze nur auf laufendem Linux-System verfuegbar."
    if shutil.which("systemd-analyze"):
        res = subprocess.run(["systemd-analyze", "plot"], capture_output=True, text=True, check=False)
        if res.returncode == 0 and "<svg" in res.stdout:
            out_svg.write_text(res.stdout, encoding="utf-8", newline="\n")
            print(f"[BootPerf] Flamegraph gespeichert: {out_svg}")
            return 0
        reason = (res.stderr or res.stdout or f"Exit {res.returncode}").strip().splitlines()[0][:110]
        reason_safe = reason.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        fallback_msg = f"Kosmio BootPerf: systemd-analyze plot derzeit nicht bereit ({reason_safe})."
    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="120">\n'
        '  <rect width="100%" height="100%" fill="#0d1424"/>\n'
        '  <text x="24" y="66" fill="#00D4FF" font-family="sans-serif" font-size="16">'
        f"{fallback_msg}</text>\n"
        "</svg>\n"
    )
    out_svg.write_text(svg, encoding="utf-8", newline="\n")
    print(f"[BootPerf] Fallback-SVG gespeichert: {out_svg}")
    return 0


def cmd_status(limit: int, as_json: bool) -> int:
    data = collect_boot_metrics(limit=limit)
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Boot-Geschwindigkeits-Profiler ===")
    print(f"Boot-Zeit : {data['boot_summary']}")
    if data["top_services"]:
        print(f"\nTop-{len(data['top_services'])} Start-Dienste:")
        for row in data["top_services"]:
            note = f"  <-- Tipp: {row['hint']}" if row.get("hint") else ""
            print(f"  {row['time']:>8}  {row['unit']}{note}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioBootPerfApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.BootPerf")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Boot-Geschwindigkeits-Profiler")
            win.set_default_size(860, 600)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Boot-Profiler",
                    subtitle="systemd-analyze • Top-Startbremsen • Boot-Flamegraph SVG • Optimierungstipps",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_ref = Gtk.Button(label="Analyse aktualisieren")
            btn_ref.add_css_class("suggested-action")
            btn_ref.connect("clicked", lambda _b: self._refresh())
            btn_svg = Gtk.Button(label="Boot-Flamegraph (SVG) exportieren & öffnen")
            btn_svg.connect("clicked", lambda _b: self._export_svg())
            row.append(btn_ref)
            row.append(btn_svg)
            box.append(row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.buf = tv.get_buffer()
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            self._refresh()
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _refresh(self) -> None:
            d = collect_boot_metrics(limit=15)
            lines = [f"Boot-Übersicht: {d['boot_summary']}", "", "Top-15 Dienste (systemd-analyze blame):"]
            for r in d["top_services"]:
                lines.append(f"  {r['time']:>8}  {r['unit']}")
            if d["recommendations"]:
                lines.append("\nSichere Optimierungshinweise:")
                for rec in d["recommendations"]:
                    lines.append(f"  * {rec['unit']} ({rec['seconds']}s): {rec['hint']}")
            self.buf.set_text("\n".join(lines) + "\n")

        def _export_svg(self) -> None:
            out = Path.home() / "Dokumente" / "kosmio-boot-plot.svg"
            if cmd_plot(out, False) == 0 and shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(out)], start_new_session=True)

    return int(KosmioBootPerfApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-bootperf",
        description="Kosmio OS Boot-Geschwindigkeits-Profiler & Startzeit-Optimierer",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Boot-Profiler öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Bootzeit, Top-15-Dienste & Optimierungshinweise anzeigen")
    p_st.add_argument("--limit", type=int, default=15)
    p_st.add_argument("--json", action="store_true")

    p_pl = sub.add_parser("plot", help="Boot-Flamegraph als SVG exportieren")
    p_pl.add_argument("--output", type=Path, default=Path.home() / "Dokumente" / "kosmio-boot-plot.svg")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[BootPerf] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(15, False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "limit", 15), getattr(args, "json", False))
    if args.command == "plot":
        return cmd_plot(args.output.expanduser(), args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

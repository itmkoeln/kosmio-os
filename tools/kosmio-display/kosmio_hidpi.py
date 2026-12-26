#!/usr/bin/env python3
"""
Kosmio OS High-DPI Scaling Manager (kosmio-hidpi)

Automatische & manuelle High-DPI-Anzeigeskalierung für COSMIC Wayland,
den grafischen Kosmio OS Installer sowie GTK4/GTK3/Qt/Electron-Apps.

Besonders wichtig für 4K/5K/Ultrawide-Monitore und virtuelle Maschinen
(VMware Workstation, QEMU/KVM, VirtualBox, Hyper-V), bei denen EDID oft keine
physischen Abmessungen (mm) liefert und Wayland sonst auf 100% (1.0x) bleibt.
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

VALID_SCALES = ("auto", "1.0", "1.25", "1.5", "1.75", "2.0")
SYSTEM_CONF = Path("/etc/kosmio/hidpi.conf")


def user_conf_path() -> Path:
    return Path.home() / ".config" / "kosmio" / "hidpi.conf"


def user_env_path() -> Path:
    return Path.home() / ".config" / "environment.d" / "70-kosmio-hidpi.conf"


def user_previous_state_path() -> Path:
    return Path.home() / ".config" / "kosmio" / "hidpi-previous.json"


def _build_scale_commands(displays: list[dict[str, Any]], token: str) -> tuple[list[list[str]], float]:
    commands: list[list[str]] = []
    chosen_scales: list[float] = []
    for d in displays:
        if not d.get("enabled", True):
            continue
        w = int(d.get("width", 0))
        h = int(d.get("height", 0))
        cur_s = float(d.get("scale", 1.0))
        target_s = (
            compute_recommended_scale(w, h, cur_s, d.get("physical_width_mm"))
            if token == "auto"
            else float(token)
        )
        chosen_scales.append(target_s)
        if w > 0 and h > 0:
            if shutil.which("cosmic-randr"):
                commands.append(["cosmic-randr", "mode", str(d["name"]), str(w), str(h), "--scale", f"{target_s:.2f}"])
            elif shutil.which("wlr-randr"):
                commands.append(["wlr-randr", "--output", str(d["name"]), "--scale", f"{target_s:.2f}"])
    effective = max(chosen_scales) if chosen_scales else (1.0 if token == "auto" else float(token))
    return commands, effective


def _save_previous_snapshot(prev_scale: str, displays: list[dict[str, Any]], conf_path: Path, env_path: Path, snap_path: Path) -> None:
    payload = {
        "previous_scale": prev_scale,
        "displays": displays,
        "conf_existed": conf_path.exists(),
        "conf_text": conf_path.read_text(encoding="utf-8", errors="replace") if conf_path.exists() else "",
        "env_existed": env_path.exists(),
        "env_text": env_path.read_text(encoding="utf-8", errors="replace") if env_path.exists() else "",
    }
    snap_path.parent.mkdir(parents=True, exist_ok=True)
    snap_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _prompt_confirm_scale(timeout_sec: int, scale_label: str, override_response: str | None = None) -> bool:
    """Fragt den Benutzer innerhalb von timeout_sec Sekunden nach Bestätigung; bei Timeout -> False (Rollback)."""
    if override_response is not None:
        return override_response.strip().lower() in ("keep", "yes", "y", "ja", "ok", "1", "true")
    sec = max(1, int(timeout_sec))
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("zenity"):
        proc = subprocess.run(
            [
                "zenity",
                "--question",
                "--title=Kosmio OS Display-Skalierung bestätigen",
                f"--text=Neue Skalierung ({scale_label}) behalten?\nOhne Bestätigung wird in {sec} Sekunden automatisch zurückgesetzt.",
                "--ok-label=Behalten",
                "--cancel-label=Zurücksetzen",
                f"--timeout={sec}",
            ],
            check=False,
        )
        return proc.returncode == 0
    if not sys.stdin.isatty():
        return False
    print(f"[HiDPI] Neue Skalierung ({scale_label}) innerhalb von {sec} s mit 'j' bestätigen (sonst automatischer Rollback): ", end="", flush=True)
    if os.name == "posix":
        import select

        ready, _, _ = select.select([sys.stdin], [], [], sec)
        if not ready:
            print("\n[HiDPI] Zeitüberschreitung — setze Skalierung automatisch zurück.")
            return False
        ans = sys.stdin.readline().strip().lower()
        return ans in ("j", "ja", "y", "yes", "k", "keep")
    ans = sys.stdin.readline().strip().lower()
    return ans in ("j", "ja", "y", "yes", "k", "keep")


def parse_scale_token(value: str | float | None) -> str:
    """Normalisiert Eingaben wie '150%', '1.5', 'auto' auf einen kanonischen Scale-Wert."""
    if value is None:
        return "auto"
    raw = str(value).strip().lower()
    if not raw or raw == "auto":
        return "auto"
    if raw.endswith("%"):
        try:
            num = float(raw[:-1].strip()) / 100.0
        except ValueError:
            return "auto"
    else:
        try:
            num = float(raw)
        except ValueError:
            return "auto"
    # Auf nächsten unterstützten Schritt snappen (1.0 .. 2.0 in 0.25-Schritten)
    candidates = [1.0, 1.25, 1.5, 1.75, 2.0]
    best = min(candidates, key=lambda c: abs(c - num))
    return f"{best:.2f}".rstrip("0").rstrip(".") if best != 1.0 and best != 2.0 else f"{best:.1f}"


def compute_recommended_scale(
    width: int,
    height: int,
    current_scale: float = 1.0,
    physical_width_mm: int | None = None,
) -> float:
    """
    Berechnet den optimalen HiDPI-Faktor für eine Anzeige.
    - Wenn der Compositor bereits skaliert (current_scale >= 1.25), wird dieser Faktor respektiert.
    - Falls physische Breite (mm) bekannt ist und >= 135 DPI ergibt, wird anhand der DPI skaliert.
    - Bei fehlender physischer Größe (z. B. VMware/QEMU/VirtualBox/Hyper-V) wird nach Auflösung skaliert.
    """
    if current_scale >= 1.25:
        return round(current_scale * 4.0) / 4.0

    if physical_width_mm and physical_width_mm > 50 and width > 0:
        dpi = width / (physical_width_mm / 25.4)
        if dpi >= 200:
            return 2.0
        if dpi >= 165:
            return 1.75
        if dpi >= 140:
            return 1.5
        if dpi >= 118:
            return 1.25
        if width < 2560:
            return 1.0

    # Auflösungsbasierte HiDPI-Heuristik (insbesondere für 4K/5K/QHD in VMs & Desktop-Monitoren)
    if width >= 4800 or height >= 2600:
        return 2.0
    if width >= 3400 or height >= 1900:
        return 1.75
    if width >= 2500 or height >= 1380:
        return 1.25
    return 1.0


def parse_cosmic_randr_output(text: str) -> list[dict[str, Any]]:
    """Parst `cosmic-randr list` Ausgaben robust in eine Liste von Outputs."""
    outputs: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        # Output-Header beginnt ohne führende Leerzeichen, z. B. "Virtual-1 (enabled)" oder "DP-1"
        if not raw_line.startswith((" ", "\t")):
            if cur:
                outputs.append(cur)
            name = line.split()[0].rstrip(":")
            enabled = "disabled" not in line.lower()
            cur = {
                "name": name,
                "enabled": enabled,
                "width": 0,
                "height": 0,
                "scale": 1.0,
                "physical_width_mm": None,
            }
            continue
        if cur is None:
            continue
        m_scale = re.search(r"scale\s*:\s*([0-9]+(?:\.[0-9]+)?)", line, re.IGNORECASE)
        if m_scale:
            try:
                cur["scale"] = float(m_scale.group(1))
            except ValueError:
                pass
        m_phys = re.search(r"physical\s+size\s*:\s*(\d+)\s*x\s*(\d+)\s*mm", line, re.IGNORECASE)
        if m_phys:
            cur["physical_width_mm"] = int(m_phys.group(1))
        m_mode = re.search(r"(\d{3,5})x(\d{3,5})(?:@\d+(?:\.\d+)?)?.*?\(current\)", line, re.IGNORECASE)
        if m_mode:
            cur["width"] = int(m_mode.group(1))
            cur["height"] = int(m_mode.group(2))
        elif cur["width"] == 0:
            m_res = re.search(r"(?:mode|size|resolution)\s*:\s*(\d{3,5})x(\d{3,5})", line, re.IGNORECASE)
            if m_res:
                cur["width"] = int(m_res.group(1))
                cur["height"] = int(m_res.group(2))
    if cur:
        outputs.append(cur)
    return outputs


def detect_displays() -> list[dict[str, Any]]:
    """Erkennt aktive Monitore via cosmic-randr, wlr-randr oder DRM sysfs."""
    if shutil.which("cosmic-randr"):
        proc = subprocess.run(["cosmic-randr", "list"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = parse_cosmic_randr_output(proc.stdout)
            if parsed:
                return parsed

    if shutil.which("wlr-randr"):
        proc = subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            try:
                raw = json.loads(proc.stdout)
                outs: list[dict[str, Any]] = []
                for item in raw:
                    w, h = 0, 0
                    for mode in item.get("modes", []):
                        if mode.get("current"):
                            w = int(mode.get("width", 0))
                            h = int(mode.get("height", 0))
                            break
                    phys = item.get("physical_size") or {}
                    outs.append(
                        {
                            "name": str(item.get("name", "Display-1")),
                            "enabled": bool(item.get("enabled", True)),
                            "width": w,
                            "height": h,
                            "scale": float(item.get("scale", 1.0) or 1.0),
                            "physical_width_mm": int(phys.get("width", 0)) or None,
                        }
                    )
                if outs:
                    return outs
            except Exception:
                pass

    # Fallback: Linux DRM sysfs (/sys/class/drm/card*-*/modes)
    drm_root = Path("/sys/class/drm")
    if drm_root.exists():
        outs = []
        for status_file in sorted(drm_root.glob("card*-*/status")):
            try:
                if status_file.read_text(encoding="utf-8").strip() != "connected":
                    continue
                modes_file = status_file.parent / "modes"
                if not modes_file.exists():
                    continue
                first_mode = next((ln.strip() for ln in modes_file.read_text(encoding="utf-8").splitlines() if "x" in ln), "")
                if "x" in first_mode:
                    w_s, h_s = first_mode.split("x", 1)
                    h_clean = re.match(r"(\d+)", h_s)
                    if w_s.isdigit() and h_clean:
                        outs.append(
                            {
                                "name": status_file.parent.name,
                                "enabled": True,
                                "width": int(w_s),
                                "height": int(h_clean.group(1)),
                                "scale": 1.0,
                                "physical_width_mm": None,
                            }
                        )
            except OSError:
                continue
        if outs:
            return outs

    return []


def load_saved_scale() -> str:
    """Liest die konfigurierte Skalierung (Benutzer vor System)."""
    for conf in (user_conf_path(), SYSTEM_CONF):
        if conf.exists():
            try:
                for line in conf.read_text(encoding="utf-8").splitlines():
                    if line.strip().startswith("KOSMIO_HIDPI_SCALE="):
                        val = line.split("=", 1)[1].strip().strip('"').strip("'")
                        return parse_scale_token(val)
            except OSError:
                continue
    env_val = os.environ.get("KOSMIO_HIDPI_SCALE")
    if env_val:
        return parse_scale_token(env_val)
    return "auto"


def write_hidpi_config(scale_token: str, effective_scale: float, target_conf: Path | None = None, target_env: Path | None = None) -> None:
    """Schreibt persistente Kosmio-HiDPI- und Wayland/Qt/Electron-Umgebungsvariablen."""
    conf_file = target_conf or user_conf_path()
    env_file = target_env or user_env_path()
    conf_file.parent.mkdir(parents=True, exist_ok=True)
    conf_file.write_text(
        f"# Kosmio OS High-DPI Konfiguration\n"
        f"KOSMIO_HIDPI_SCALE={scale_token}\n"
        f"KOSMIO_HIDPI_EFFECTIVE={effective_scale:.2f}\n",
        encoding="utf-8",
    )
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(
        f"# Kosmio OS High-DPI Umgebung (GTK / Qt / Electron)\n"
        f"KOSMIO_HIDPI_SCALE={scale_token}\n"
        f"QT_ENABLE_HIGHDPI_SCALING=1\n"
        f"QT_AUTO_SCREEN_SCALE_FACTOR=1\n"
        f"ELECTRON_OZONE_PLATFORM_HINT=auto\n",
        encoding="utf-8",
    )


def cmd_status(as_json: bool) -> int:
    saved = load_saved_scale()
    displays = detect_displays()
    recs: list[dict[str, Any]] = []
    for d in displays:
        rec = compute_recommended_scale(
            int(d.get("width", 0)),
            int(d.get("height", 0)),
            float(d.get("scale", 1.0)),
            d.get("physical_width_mm"),
        )
        recs.append({**d, "recommended_scale": rec})

    effective = (
        float(saved)
        if saved != "auto"
        else (max((r["recommended_scale"] for r in recs), default=1.0))
    )
    payload = {
        "configured_scale": saved,
        "effective_scale": effective,
        "cosmic_randr": bool(shutil.which("cosmic-randr")),
        "displays": recs,
        "user_conf": str(user_conf_path()),
        "system_conf": str(SYSTEM_CONF),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS High-DPI Scaling Status ===")
    print(f"Konfigurierte Skalierung : {saved} (effektiv: {int(round(effective * 100))}%)")
    print(f"cosmic-randr verfügbar   : {'Ja' if payload['cosmic_randr'] else 'Nein (Fallback aktiv)'}")
    if recs:
        for r in recs:
            print(
                f"  - {r['name']}: {r['width']}x{r['height']} | aktiv: {int(round(r['scale'] * 100))}% "
                f"| empfohlen: {int(round(r['recommended_scale'] * 100))}%"
            )
    else:
        print("  - Keine aktive Wayland/DRM-Ausgabe erkannt (Headless / Windows-Host).")
    return 0


def cmd_apply(
    scale_arg: str,
    persist: bool,
    dry_run: bool,
    confirm: bool = False,
    confirm_timeout: int = 15,
    confirm_response: str | None = None,
) -> int:
    prev_scale = load_saved_scale()
    conf_p = user_conf_path()
    env_p = user_env_path()
    snap_p = user_previous_state_path()
    prev_conf_existed = conf_p.exists()
    prev_conf_text = conf_p.read_text(encoding="utf-8", errors="replace") if prev_conf_existed else ""
    prev_env_existed = env_p.exists()
    prev_env_text = env_p.read_text(encoding="utf-8", errors="replace") if prev_env_existed else ""

    token = parse_scale_token(scale_arg)
    if token == "auto":
        if prev_scale != "auto":
            token = prev_scale
    displays = detect_displays()
    commands, effective = _build_scale_commands(displays, token)

    print(f"[HiDPI] Ziel-Skalierung: {token} (effektiv: {int(round(effective * 100))}%)")
    if confirm and not dry_run:
        _save_previous_snapshot(prev_scale, displays, conf_p, env_p, snap_p)

    for cmd in commands:
        print(f"  -> {' '.join(cmd)}")
        if not dry_run:
            subprocess.run(cmd, check=False)

    if persist:
        print(f"  -> Persistiere Konfiguration nach {conf_p} & {env_p}")
        if not dry_run:
            write_hidpi_config(token, effective, target_conf=conf_p, target_env=env_p)

    # GTK/GNOME Text-Skalierungs-Fallback für Desktop-Sessions ohne cosmic-randr
    if not commands and shutil.which("gsettings") and effective > 1.0:
        g_cmd = ["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", f"{effective:.2f}"]
        print(f"  -> {' '.join(g_cmd)}")
        if not dry_run:
            subprocess.run(g_cmd, check=False)

    if confirm:
        scale_label = f"{int(round(effective * 100))}%"
        if dry_run:
            print(f"[HiDPI/Schutz] [DRY-RUN] {confirm_timeout}s Bestätigungs-Timer aktiv (Auto-Rollback auf '{prev_scale}').")
            return 0
        kept = _prompt_confirm_scale(confirm_timeout, scale_label, override_response=confirm_response)
        if kept:
            snap_p.unlink(missing_ok=True)
            print(f"[HiDPI/Schutz] Skalierung {scale_label} bestätigt und beibehalten.")
            return 0
        # Automatischer Rollback auf vorherige Skalierung & Dateien
        print(f"[HiDPI/Schutz] Keine Bestätigung erhalten -> automatischer Rollback auf '{prev_scale}'...")
        rb_cmds, _ = _build_scale_commands(displays, prev_scale)
        for cmd in rb_cmds:
            subprocess.run(cmd, check=False)
        if not rb_cmds and shutil.which("gsettings"):
            rb_eff = 1.0 if prev_scale == "auto" else float(prev_scale)
            subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", f"{rb_eff:.2f}"], check=False)
        if prev_conf_existed:
            conf_p.parent.mkdir(parents=True, exist_ok=True)
            conf_p.write_text(prev_conf_text, encoding="utf-8", newline="\n")
        else:
            conf_p.unlink(missing_ok=True)
        if prev_env_existed:
            env_p.parent.mkdir(parents=True, exist_ok=True)
            env_p.write_text(prev_env_text, encoding="utf-8", newline="\n")
        else:
            env_p.unlink(missing_ok=True)
        snap_p.unlink(missing_ok=True)
        print(f"[HiDPI/Schutz] Rollback abgeschlossen (vorheriger Zustand '{prev_scale}' wiederhergestellt).")
        return 2

    return 0


def cmd_reset(scale_arg: str, dry_run: bool) -> int:
    """Notfall-Reset: Setzt alle Displays & Konfigurationsdateien sofort sicher auf 100 % (1.0) zurück."""
    token = parse_scale_token(scale_arg)
    if token == "auto":
        token = "1.0"
    displays = detect_displays()
    commands, effective = _build_scale_commands(displays, token)
    print(f"[HiDPI/Notfall-Reset] Setze alle Displays & HiDPI-Dateien sofort auf {int(round(effective * 100))}% ({token}) zurück...")
    for cmd in commands:
        print(f"  -> {' '.join(cmd)}")
        if not dry_run:
            subprocess.run(cmd, check=False)
    if shutil.which("gsettings"):
        g_cmd = ["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", f"{effective:.2f}"]
        print(f"  -> {' '.join(g_cmd)}")
        if not dry_run:
            subprocess.run(g_cmd, check=False)
    conf_p = user_conf_path()
    env_p = user_env_path()
    snap_p = user_previous_state_path()
    if not dry_run:
        write_hidpi_config(token, effective, target_conf=conf_p, target_env=env_p)
        snap_p.unlink(missing_ok=True)
    print(f"[HiDPI/Notfall-Reset] Fertig ({conf_p}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-hidpi",
        description="Kosmio OS High-DPI Display & Installer Scaling Manager",
    )
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur simulieren und ausgeben")
    sub = parser.add_subparsers(dest="command", required=True)

    p_stat = sub.add_parser("status", help="Erkannte Displays & empfohlene HiDPI-Skalierung anzeigen")
    p_stat.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_app = sub.add_parser("apply", help="HiDPI-Skalierung anwenden (auto oder 1.0..2.0 / 100%%..200%%)")
    p_app.add_argument("--scale", default="auto", help="auto, 1.0, 1.25, 1.5, 1.75, 2.0 oder 100%%..200%%")
    p_app.add_argument("--persist", action="store_true", help="Skalierung dauerhaft speichern")
    p_app.add_argument("--confirm", action="store_true", help="15-Sekunden-Bestätigungs-Schutz mit automatischem Rollback")
    p_app.add_argument("--confirm-timeout", type=int, default=15, help="Timeout in Sekunden für --confirm (Standard: 15)")
    p_app.add_argument("--confirm-response", choices=["keep", "revert"], default=None, help="Nicht-interaktive Antwort für Tests/Skripte")

    p_rst = sub.add_parser("reset", help="Notfall-Reset: Alle Displays sofort sicher auf 100%% (1.0) zurücksetzen")
    p_rst.add_argument("--scale", default="1.0", help="Ziel-Reset-Skalierung (Standard: 1.0)")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "apply":
        return cmd_apply(
            args.scale,
            args.persist,
            args.dry_run,
            confirm=args.confirm,
            confirm_timeout=args.confirm_timeout,
            confirm_response=args.confirm_response,
        )
    if args.command == "reset":
        return cmd_reset(args.scale, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

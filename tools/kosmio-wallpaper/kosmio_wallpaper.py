#!/usr/bin/env python3
"""
Kosmio OS Smart Wallpaper & Display Aspect-Ratio Selector (kosmio-wallpaper)

Erkennt automatisch Auflösung & Seitenverhältnis des angeschlossenen Monitors
(via cosmic-randr, wlr-randr, xrandr oder /sys/class/drm) und wählt die
optimale Variante jedes Kosmio-Hintergrunds:
  - 21:9 Ultrawide (> 3840 px Breite) : 5120x2160 (5K2K WUHD)
  - 21:9 Ultrawide (<= 3840 px Breite): 3440x1440 (UWQHD)
  - 16:9 / 16:10 (> 1080p Höhe)       : 3840x2160 (4K UHD)
  - 16:9 (<= 1080p)                   : 1920x1080 (Full HD)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

STYLES = [
    "macos-x",
    "classic-macos",
    "ubuntu",
    "windows-98",
    "windows-2000",
    "windows-xp",
    "windows-vista",
    "windows-7",
    "windows-8",
    "windows-10",
    "windows-11",
]


def detect_display_resolution() -> tuple[int, int]:
    """Ermittelt primäre Bildschirmauflösung (Breite, Höhe)."""
    for cmd in (["cosmic-randr", "list"], ["wlr-randr"], ["xrandr", "--current"]):
        if shutil.which(cmd[0]):
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                m = re.search(r"(\d{3,4})x(\d{3,4})\s+.*?(?:\*|current)", proc.stdout)
                if not m:
                    m = re.search(r"(\d{3,4})x(\d{3,4})", proc.stdout)
                if m:
                    return (int(m.group(1)), int(m.group(2)))

    drm = Path("/sys/class/drm")
    if drm.exists():
        for modes in drm.glob("card*-*/modes"):
            try:
                first = modes.read_text(encoding="utf-8").splitlines()[0].strip()
                m = re.match(r"(\d{3,4})x(\d{3,4})", first)
                if m:
                    return (int(m.group(1)), int(m.group(2)))
            except Exception:
                continue
    return (3840, 2160)


def list_codename_ids(base_dir: Path) -> list[str]:
    manifest = base_dir / "codenames" / "codenames-wallpapers.json"
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            return [str(a["id"]) for a in data.get("animals", [])]
        except Exception:
            pass
    cdir = base_dir / "codenames"
    if cdir.exists():
        return sorted(p.name for p in cdir.iterdir() if p.is_dir() and not p.name.startswith("_"))
    return []


def select_codename_variant(
    codename: str,
    width: int,
    height: int,
    base_dir: Path,
    tone: str = "color",
) -> tuple[str, Path]:
    """Wählt für einen Release-Codenamen das echte Tier-Wallpaper (Full Color oder Greyscale) in optimaler Auflösung."""
    cid = codename.strip().lower()
    t = "greyscale" if tone == "greyscale" else "color"
    aspect = width / max(1, height)
    if aspect >= 2.1:
        tag = "5120x2160" if width > 3840 else "3440x1440"
    elif height > 1080 or width > 1920:
        tag = "3840x2160"
    else:
        tag = "1920x1080"
    path = base_dir / "codenames" / cid / t / f"kosmio-codename-{cid}-{t}-{tag}.jpg"
    return (f"codename-{t} ({tag})", path)


def select_best_variant(style: str, width: int, height: int, base_dir: Path, mode: str | None = None) -> tuple[str, Path]:
    """Wählt anhand von Auflösung, Seitenverhältnis und optional Light/Dark-Mode die passende Wallpaper-Datei."""
    aspect = width / max(1, height)
    if mode in ("light", "dark"):
        res_tag = "3440x1440" if aspect >= 2.1 else "3840x2160"
        themed = base_dir / "themes" / style / mode / f"kosmio-{style}-{mode}-{res_tag}.jpg"
        if themed.exists():
            return (f"{mode} ({res_tag})", themed)

    if aspect >= 2.1:
        if width > 3840:
            tier = "ultrawide-5k2k (5120x2160, 21:9)"
            rel = Path("ultrawide-5k2k") / f"kosmio-{style}-5120x2160.jpg"
        else:
            tier = "ultrawide-21x9 (3440x1440, 21:9)"
            rel = Path("ultrawide-21x9") / f"kosmio-{style}-3440x1440.jpg"
    elif height > 1080 or width > 1920:
        tier = "4k-16x9 (3840x2160, 16:9)"
        rel = Path("4k-16x9") / f"kosmio-{style}-3840x2160.jpg"
    else:
        tier = "fhd-16x9 (1920x1080, 16:9)"
        rel = Path(f"kosmio-{style}.png")

    candidate = base_dir / rel
    if candidate.exists():
        return (tier, candidate)
    res_tag = "3440x1440" if aspect >= 2.1 else "3840x2160"
    for fallback_mode in ("dark", "light"):
        themed_fb = base_dir / "themes" / style / fallback_mode / f"kosmio-{style}-{fallback_mode}-{res_tag}.jpg"
        if themed_fb.exists():
            return (f"theme-{fallback_mode} ({res_tag})", themed_fb)
    return ("fallback-fhd", base_dir / f"kosmio-{style}.png")


def _format_cosmic_bg_ron(output_name: str, image_path: Path) -> str:
    return (
        "(\n"
        f'    output: "{output_name}",\n'
        f'    source: Path("{image_path.as_posix()}"),\n'
        "    filter_by_theme: false,\n"
        "    rotation_frequency: 300,\n"
        "    filter_method: Lanczos,\n"
        "    scaling_mode: Zoom,\n"
        "    sampling_method: Alphanumeric,\n"
        ")\n"
    )


def apply_cosmic_wallpaper(image_path: Path, dry_run: bool) -> None:
    bg_dir = Path.home() / ".config" / "cosmic" / "com.system76.CosmicBackground" / "v1"
    cfg_path = bg_dir / "all"
    if dry_run:
        print(f"[DRY-RUN] Würde COSMIC-Hintergrund in {cfg_path} (inkl. same-on-all=true) auf {image_path} setzen.")
        return
    bg_dir.mkdir(parents=True, exist_ok=True)
    (bg_dir / "same-on-all").write_text("true\n", encoding="utf-8")
    (bg_dir / "backgrounds").write_text("[]\n", encoding="utf-8")
    cfg_path.write_text(_format_cosmic_bg_ron("all", image_path), encoding="utf-8")
    for out_file in bg_dir.glob("output.*"):
        out_name = out_file.name.removeprefix("output.")
        try:
            out_file.write_text(_format_cosmic_bg_ron(out_name, image_path), encoding="utf-8")
        except OSError:
            pass
    print(f"[Wallpaper] COSMIC-Hintergrund gesetzt -> {image_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-wallpaper",
        description="Kosmio OS Smart Wallpaper Selector (Full HD, 4K UHD, 21:9 UWQHD & 5K2K)",
    )
    parser.add_argument("--base-dir", type=Path, default=None, help="Wallpaper-Basisverzeichnis")
    parser.add_argument("--resolution", default=None, help="Auflösung manuell angeben, z. B. 3440x1440 oder 5120x2160")
    parser.add_argument("--mode", choices=["light", "dark"], default=None, help="Optional Light- oder Dark-Mode-Theme-Hintergrund wählen")
    parser.add_argument("--dry-run", action="store_true", help="Nur Auswahl anzeigen, nicht anwenden")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Alle verfügbaren Stile und Auflösungen anzeigen")
    sub.add_parser("list-codenames", help="Alle echten Tier-Wallpapers (Full Color & Greyscale) für alle Build-Codenamen auflisten")
    set_p = sub.add_parser("set", help="Wallpaper-Stil passend zur Monitor-Auflösung setzen")
    set_p.add_argument("style", choices=STYLES, help="Gewünschter OS-Stil")
    cn_p = sub.add_parser("codename", help="Echtes Tier-Wallpaper für einen Build-Codenamen setzen (Full Color oder Greyscale)")
    cn_p.add_argument("name", help="Esperanto-Tiername (z. B. lupo, aglo, flamingo, pavo)")
    cn_p.add_argument("--tone", choices=["color", "greyscale"], default="color", help="Farbmodus: color (Full Color) oder greyscale")
    auto_p = sub.add_parser("auto", help="Standard-Hintergrund optimal für den erkannten Monitor einstellen")
    auto_p.add_argument("--style", choices=STYLES, default="macos-x", help="Stil (Standard: macos-x)")

    args = parser.parse_args(argv)
    base_dir = args.base_dir.resolve() if args.base_dir else Path("/usr/share/backgrounds/kosmio")
    if not base_dir.exists():
        here = Path(__file__).resolve()
        for parent in [here.parent, *here.parents]:
            if (parent / "wallpapers" / "wallpapers.json").exists():
                base_dir = parent / "wallpapers"
                break

    if args.resolution:
        m = re.match(r"^(\d{3,4})x(\d{3,4})$", args.resolution.strip())
        if not m:
            raise SystemExit(f"Ungültiges Auflösungsformat: {args.resolution}")
        w, h = int(m.group(1)), int(m.group(2))
    else:
        w, h = detect_display_resolution()

    if args.command == "list":
        print(f"Erkannte/gewählte Auflösung: {w}x{h} (Seitenverhältnis {w/h:.2f}:1)")
        for st in STYLES:
            tier, path = select_best_variant(st, w, h, base_dir, mode=args.mode)
            print(f"  - {st:<15} -> {tier:<34} ({path.name})")
        cnames = list_codename_ids(base_dir)
        if cnames:
            print(f"\nZusätzlich verfügbar: {len(cnames)} echte Tier-Codename-Wallpapers (jeweils color & greyscale in 4 Auflösungen).")
        return 0

    if args.command == "list-codenames":
        cnames = list_codename_ids(base_dir)
        print(f"Echte Tier-Wallpapers ({len(cnames)} Codenamen, Auflösung {w}x{h}):")
        for cid in cnames:
            tier_c, pc = select_codename_variant(cid, w, h, base_dir, tone="color")
            _, pg = select_codename_variant(cid, w, h, base_dir, tone="greyscale")
            print(f"  - {cid:<12} -> {tier_c:<26} | color={pc.name} | grey={pg.name}")
        return 0

    if args.command == "codename":
        tier, chosen = select_codename_variant(args.name, w, h, base_dir, tone=args.tone)
        if not chosen.exists() and not args.dry_run:
            raise SystemExit(f"Codename-Wallpaper nicht gefunden: {chosen}")
        print(f"[Wallpaper] Monitor: {w}x{h} ({w/h:.2f}:1) -> Codename '{args.name}' ({args.tone}) -> {tier}")
        apply_cosmic_wallpaper(chosen, dry_run=args.dry_run)
        return 0

    style = args.style if args.command in ("set", "auto") else "macos-x"
    tier, chosen = select_best_variant(style, w, h, base_dir, mode=args.mode)
    print(f"[Wallpaper] Monitor: {w}x{h} ({w/h:.2f}:1) -> Stil '{style}' -> {tier}")
    apply_cosmic_wallpaper(chosen, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

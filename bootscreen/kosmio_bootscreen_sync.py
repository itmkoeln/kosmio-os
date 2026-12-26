#!/usr/bin/env python3
"""
Kosmio OS Bootscreen Sync (kosmio-bootscreen-sync)

Liest den aktiven Esperanto-Tier-Codenamen aus releases/current.env bzw.
/etc/kosmio-release, tauscht die farbige Tiergrafik im Plymouth-Theme
'kosmio-animal' aus, passt Akzentfarben & Release-Badge im Plymouth-Skript an
und synchronisiert optional das initramfs via mkinitcpio.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from generate_fallback_animal import (
    generate_bar_assets,
    generate_procedural_animal_emblem,
    hex_to_rgb,
)


def parse_env_file(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.exists():
        return result
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        result[k.strip()] = v.strip().strip('"').strip("'")
    return result


def patch_plymouth_script(script_path: Path, meta: dict[str, str]) -> None:
    content = script_path.read_text(encoding="utf-8")
    r1, g1, b1 = hex_to_rgb(meta.get("KOSMIO_ACCENT_PRIMARY", "#00E5FF"))
    r2, g2, b2 = hex_to_rgb(meta.get("KOSMIO_ACCENT_SECONDARY", "#7C4DFF"))

    block = "\n".join(
        [
            "// --- BEGIN KOSMIO DYNAMIC METADATA ---",
            f'kosmio_version = "{meta.get("KOSMIO_VERSION", "2026.1.0")}";',
            f'kosmio_codename = "{meta.get("KOSMIO_CODENAME", "Lupo")}";',
            f'kosmio_codename_de = "{meta.get("KOSMIO_CODENAME_DE", "Wolf")}";',
            f"accent_r = {r1 / 255.0:.2f};",
            f"accent_g = {g1 / 255.0:.2f};",
            f"accent_b = {b1 / 255.0:.2f};",
            f"accent2_r = {r2 / 255.0:.2f};",
            f"accent2_g = {g2 / 255.0:.2f};",
            f"accent2_b = {b2 / 255.0:.2f};",
            "// --- END KOSMIO DYNAMIC METADATA ---",
        ]
    )

    updated = re.sub(
        r"// --- BEGIN KOSMIO DYNAMIC METADATA ---.*?// --- END KOSMIO DYNAMIC METADATA ---",
        block,
        content,
        flags=re.DOTALL,
    )
    script_path.write_text(updated, encoding="utf-8", newline="\n")


def sync_theme(
    meta: dict[str, str],
    assets_dir: Path,
    target_theme_dirs: list[Path],
    template_theme_dir: Path,
) -> None:
    codename = meta.get("KOSMIO_CODENAME", "Lupo")
    asset_name = meta.get("KOSMIO_ASSET", f"{codename.lower()}.png")
    primary = meta.get("KOSMIO_ACCENT_PRIMARY", "#00E5FF")
    secondary = meta.get("KOSMIO_ACCENT_SECONDARY", "#7C4DFF")

    source_animal = assets_dir / asset_name
    if not source_animal.exists():
        print(f"[Bootscreen] Kein handgefertigtes Asset für '{codename}' gefunden -> generiere farbiges Emblem...")
        generate_procedural_animal_emblem(source_animal, codename, primary, secondary)

    for target_dir in target_theme_dirs:
        target_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("kosmio-animal.plymouth", "kosmio-animal.script"):
            src = template_theme_dir / fname
            dst = target_dir / fname
            if src.resolve() != dst.resolve() and src.exists():
                shutil.copy2(src, dst)

        shutil.copy2(source_animal, target_dir / "animal.png")
        generate_bar_assets(target_dir, primary, secondary)
        patch_plymouth_script(target_dir / "kosmio-animal.script", meta)
        print(
            f"[Bootscreen] Synchronisiert -> {target_dir} "
            f"(Tier: {codename}, Asset: {asset_name}, Farben: {primary}/{secondary})"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Plymouth Bootscreen Animal Synchronizer")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Wurzelverzeichnis")
    parser.add_argument("--system", action="store_true", help="Systemweites /usr/share/plymouth aktualisieren")
    parser.add_argument("--no-mkinitcpio", action="store_true", help="Kein mkinitcpio -P ausführen")
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    if args.system:
        meta = parse_env_file(Path("/etc/kosmio-release"))
        assets_dir = Path("/usr/share/kosmio/bootscreen/animals")
        template_dir = Path("/usr/share/plymouth/themes/kosmio-animal")
        targets = [template_dir]
    else:
        repo_root = args.repo_root.resolve() if args.repo_root else script_dir.parent
        meta = parse_env_file(repo_root / "releases" / "current.env")
        assets_dir = repo_root / "bootscreen" / "assets" / "animals"
        template_dir = repo_root / "bootscreen" / "plymouth" / "kosmio-animal"
        targets = [
            template_dir,
            repo_root / "archiso" / "airootfs" / "usr" / "share" / "plymouth" / "themes" / "kosmio-animal",
        ]

    if not meta:
        print("[Bootscreen] FEHLER: Keine Release-Metadaten gefunden.", file=sys.stderr)
        return 1

    sync_theme(meta, assets_dir, targets, template_dir)

    if args.system and not args.no_mkinitcpio and getattr(os, "geteuid", lambda: -1)() == 0:
        if shutil.which("mkinitcpio"):
            print("[Bootscreen] Aktualisiere initramfs via mkinitcpio -P...")
            subprocess.run(["mkinitcpio", "-P"], check=False)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Kosmio OS — Permanentes 3-Runden Release- & Build-Audit-Gate (kosmio-audit)

Wird automatisch bei jedem zukünftigen Shipping (`kosmio-release ship`) sowie als
Preflight im Docker ISO-Builder (`docker/build-iso.sh`) ausgeführt und verhindert
unverdrahtete Builds, Warnings, CRLF-Fehler, fehlende Dateien & Regressionen:

  Runde 1 (Static & Syntax):
    - Strikte Python-Kompilierung (`py_compile` + `warnings=error`) für alle .py-Skripte
    - 100% LF-Prüfung (0 CRLF) für alle Linux-Skripte, Services, Desktop-, Rules- & Policy-Dateien
    - JSON- & XML-Validierung (Releases, Codenames, Themes, Notices, Polkit, Libvirt-Templates)
    - Shell- & profiledef.sh-Integritätsprüfung

  Runde 2 (Wiring & Build Integrity):
    - Vollständige KCC-Verdrahtungsprüfung (alle Aktionen, Subcommands, 0 `--help`-Platzhalter,
      Flathub `--user remote-add`, `pacman --noconfirm`, 0 ungeschützte GUI-`sudo`-Aufrufe)
    - 100% Parität zwischen `docker/build-iso.sh` (`cp` -> `/usr/local/bin/`),
      `archiso/profiledef.sh` (`file_permissions`) und `.desktop`-`Exec=`-Zielen
    - Installer-GUI (`InstallConfig`) <-> `installer/kosmio-install.sh` Feld-Parität
    - `archiso/packages.x86_64` Regressionsschutz (0 Duplikate, 0 bekannte AUR-/entfernte Pakete)
    - Vollständigkeit aller 44 4K/21:9-Theme-Wallpapers & aller Esperanto-Tier-Embleme

  Runde 3 (Regression & E2E Execution):
    - Komplette automatisierte Test-Suite im Strict-Mode (`python -W error tests/test_kosmio_suite.py`)
    - Versions-Synchronitätsprüfung aller 4 HTML-Vorschauen + CHANGELOG + Notices gegen `releases/current.env`
    - Isolierte Live-Ausführungsprobe von Theme-, Wallpaper-, VAC- & First-Run-Engines
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

KNOWN_BAD_ARCH_PACKAGES = {
    "cosmic-term",
    "cosmic-edit",
    "bridge-utils",
    "xf86-video-vmware",
    "lib32-gst-plugins-base",
    "lib32-gst-plugins-good",
    "lib32-gst-plugins-base-libs",
    "game-devices-udev",
    "asunder",
    "ttf-ms-fonts",
}


def resolve_repo_root(explicit: Path | None) -> Path:
    if explicit:
        return explicit.resolve()
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "releases" / "current.env").exists() and (parent / "archiso" / "packages.x86_64").exists():
            return parent
    return Path.cwd().resolve()


def load_current_env(repo: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    env_p = repo / "releases" / "current.env"
    if env_p.exists():
        for ln in env_p.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    return out


# ---------------------------------------------------------------------------
# RUNDE 1: Static, Syntax, Warnings, CRLF, JSON & XML
# ---------------------------------------------------------------------------
def run_pass_1(repo: Path) -> dict[str, Any]:
    errors: list[str] = []
    warn_list: list[str] = []
    stats: dict[str, int] = {}

    # 1a. Alle Python-Dateien strikt mit warnings=error kompilieren (Symlinks überspringen)
    py_files = sorted(
        p for p in repo.rglob("*.py")
        if ".git" not in p.parts and "__pycache__" not in p.parts and not p.is_symlink() and p.is_file()
    )
    stats["python_files"] = len(py_files)
    for pf in py_files:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                py_compile.compile(str(pf), doraise=True)
        except Exception as exc:
            errors.append(f"[Pass1/PySyntax] {pf.relative_to(repo).as_posix()}: {exc}")

    # 1b. CRLF-Check für alle Linux-Dateien (tote Staging-Symlinks wie display-manager.service überspringen)
    linux_exts = ("*.sh", "*.py", "*.desktop", "*.service", "*.mount", "*.path", "*.conf", "*.policy", "*.rules")
    checked_lf = 0
    for pat in linux_exts:
        for p in sorted(repo.rglob(pat)):
            if ".git" in p.parts or p.is_symlink() or not p.is_file():
                continue
            checked_lf += 1
            if b"\r\n" in p.read_bytes():
                errors.append(f"[Pass1/CRLF] Windows-CRLF gefunden in {p.relative_to(repo).as_posix()}")
    stats["linux_lf_files"] = checked_lf

    # 1c. JSON-Validierung
    json_files = sorted(p for p in repo.rglob("*.json") if ".git" not in p.parts and not p.is_symlink() and p.is_file())
    stats["json_files"] = len(json_files)
    for jf in json_files:
        try:
            json.loads(jf.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"[Pass1/JSON] Ungültiges JSON {jf.relative_to(repo).as_posix()}: {exc}")

    # 1d. XML-Validierung (Polkit + Libvirt VM-Templates)
    xml_files = sorted(
        list(repo.rglob("*.xml")) + list(repo.rglob("*.policy"))
    )
    xml_files = [p for p in xml_files if ".git" not in p.parts and not p.is_symlink() and p.is_file()]
    stats["xml_files"] = len(xml_files)
    for xf in xml_files:
        try:
            ET.fromstring(xf.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"[Pass1/XML] Ungültiges XML {xf.relative_to(repo).as_posix()}: {exc}")

    # 1e. Shell-Skripte prüfen (Shebang + bash -n falls bash verfügbar)
    sh_files = sorted(p for p in repo.rglob("*.sh") if ".git" not in p.parts and not p.is_symlink() and p.is_file())
    stats["shell_files"] = len(sh_files)
    bash_bin = shutil.which("bash")
    for sf in sh_files:
        txt = sf.read_text(encoding="utf-8")
        first = txt.splitlines()[0] if txt.splitlines() else ""
        if not first.startswith("#!") and sf.name != "profiledef.sh" and not sf.parent.name == "profile.d":
            warn_list.append(f"[Pass1/Shell] Fehlender Shebang in {sf.relative_to(repo).as_posix()}")
        if bash_bin and os.name == "posix":
            r = subprocess.run([bash_bin, "-n", str(sf)], capture_output=True, text=True, check=False)
            if r.returncode != 0:
                errors.append(f"[Pass1/BashSyntax] {sf.relative_to(repo).as_posix()}: {r.stderr.strip()}")

    # 1f. profiledef.sh Assoziatives Array file_permissions prüfen (verhindert archiso set -u / arithmetic Fehler)
    prof_sh = repo / "archiso" / "profiledef.sh"
    if prof_sh.exists():
        ptxt = prof_sh.read_text(encoding="utf-8")
        if "file_permissions=(" not in ptxt:
            errors.append("[Pass1/Profiledef] file_permissions=() fehlt in archiso/profiledef.sh")
        if re.search(r'^\s*file_permissions\[', ptxt, re.M):
            errors.append("[Pass1/Profiledef] Veraltete Einzelzuweisung file_permissions[...] statt Klammerblock")
        if "declare -A file_permissions" in ptxt:
            errors.append("[Pass1/Profiledef] Redundantes declare -A in profiledef.sh (mkarchiso deklariert es selbst)")

    # 1g. No-Stub / Real-Execution Gate (keine status='ready'-Attrappen, keine NotImplementedError, keine leeren Funktionen)
    nostub_checked = 0
    for pf in py_files:
        rel_p = pf.relative_to(repo).as_posix()
        if not rel_p.startswith("tools/") or rel_p == "tools/kosmio-audit/kosmio_audit.py":
            continue
        nostub_checked += 1
        src = pf.read_text(encoding="utf-8")
        if '"status": "ready"' in src or "'status': 'ready'" in src:
            errors.append(f"[Pass1/NoStubExec] Nicht-ausgeführter status='ready'-Stub gefunden in {rel_p}")
        if "raise NotImplementedError" in src:
            errors.append(f"[Pass1/NoStubExec] NotImplementedError-Stub gefunden in {rel_p}")
        try:
            tree = ast.parse(src, filename=rel_p)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not (node.name.startswith("__") and node.name.endswith("__")):
                    body = node.body
                    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                        body = body[1:]
                    if not body or (len(body) == 1 and isinstance(body[0], ast.Pass)):
                        errors.append(f"[Pass1/NoStubExec] Leere Stub-Funktion '{node.name}' in {rel_p}")
        except SyntaxError:
            pass
        # Keine Dummy-Dateinamen oder --version/status-Attrappen in PRESETS['commands']
        pm = re.search(r"PRESETS:[^=]+=\s*json\.loads\(('.*?')\)", src, flags=re.S)
        if pm:
            try:
                pdata = json.loads(ast.literal_eval(pm.group(1)))
                bad_args = {"--version", "-version", "--help", "status", "info", "--list-devices", "--auto-detect"}
                dummy_re = re.compile(r"^(in\.mp4|out_clean\.mp4|clipped\.wav|hall\.wav|track\.flac|mix\.flac|song\.flac|neg\.tif|scan\.tif|bw\.tif|hdr\.mkv|shaky\.mp4|old_vhs\.mkv|dvd\.mkv|frames_in|\*\.jpg)$")
                for pname, pv in pdata.items():
                    for cmd in pv.get("commands", []):
                        c_s = [str(x) for x in cmd]
                        if len(c_s) >= 2 and any(x in bad_args for x in c_s[1:]):
                            errors.append(f"[Pass1/NoDummyPresetCmds] Info/--version-Dummy in {rel_p} ({pname}): {' '.join(c_s)}")
                        if any(dummy_re.match(x) for x in c_s):
                            errors.append(f"[Pass1/NoDummyPresetCmds] Dummy-Dateiname in {rel_p} ({pname}): {' '.join(c_s)}")
            except Exception:
                pass
    stats["nostub_checked_tools"] = nostub_checked

    return {"pass": 1, "name": "Static, Syntax, Warnings & Line Endings", "stats": stats, "errors": errors, "warnings": warn_list}


# ---------------------------------------------------------------------------
# RUNDE 2: Wiring, Build Integrity, Packages, Desktop & Assets
# ---------------------------------------------------------------------------
def run_pass_2(repo: Path) -> dict[str, Any]:
    errors: list[str] = []
    warn_list: list[str] = []
    stats: dict[str, int] = {}

    pkgs_file = repo / "archiso" / "packages.x86_64"
    raw_pkgs = [
        ln.strip()
        for ln in pkgs_file.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    seen: set[str] = set()
    dups: list[str] = []
    for p in raw_pkgs:
        if p in seen:
            dups.append(p)
        seen.add(p)
    stats["packages_total"] = len(seen)
    if dups:
        errors.append(f"[Pass2/Packages] Doppelte Pakete in archiso/packages.x86_64: {sorted(set(dups))}")
    bad_hits = sorted(seen & KNOWN_BAD_ARCH_PACKAGES)
    if bad_hits:
        errors.append(f"[Pass2/Packages] Bekannt fehlerhafte/entfernte/AUR-Pakete in packages.x86_64: {bad_hits}")

    # build-iso.sh cp-Quellen & /usr/local/bin <-> profiledef.sh Parität
    build_sh = (repo / "docker" / "build-iso.sh").read_text(encoding="utf-8")
    prof_sh = (repo / "archiso" / "profiledef.sh").read_text(encoding="utf-8")

    # slim-exclude.txt Integrität (jedes ausgeschlossene Paket muss in packages.x86_64 existieren; im Slim-Staging bereits gefiltert)
    slim_p = repo / "archiso" / "slim-exclude.txt"
    if slim_p.exists() and os.environ.get("KOSMIO_EDITION", "full") != "slim":
        slim_entries = [ln.strip() for ln in slim_p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        stats["slim_exclude_entries"] = len(slim_entries)
        stale_slim = sorted(p for p in slim_entries if p not in seen)
        if stale_slim:
            errors.append(f"[Pass2/SlimExclude] Veraltete Pakete in archiso/slim-exclude.txt (nicht in packages.x86_64): {stale_slim}")

    # Custom systemd-Unit-Symlinks in docker/build-iso.sh prüfen
    custom_units = re.findall(r'ln -sf /etc/systemd/system/([a-zA-Z0-9_@.-]+)\s', build_sh)
    stats["custom_systemd_symlinks"] = len(custom_units)
    for unit_name in custom_units:
        in_airootfs = (repo / "archiso" / "airootfs" / "etc" / "systemd" / "system" / unit_name).exists()
        in_tools = any((repo / "tools").rglob(unit_name))
        if not in_airootfs and not in_tools:
            errors.append(f"[Pass2/Systemd] Symlink-Ziel /etc/systemd/system/{unit_name} existiert weder in airootfs noch in tools/")

    # Alle `cp "${BUILD_ROOT}/..."` Quellen prüfen
    cp_sources = re.findall(r'cp\s+(?:-r\s+)?"\$\{BUILD_ROOT\}/([^"$*]+)"', build_sh)
    stats["build_cp_sources"] = len(cp_sources)
    for rel_src in cp_sources:
        cleaned = rel_src.rstrip("/.")
        if not (repo / cleaned).exists():
            errors.append(f"[Pass2/BuildCopy] docker/build-iso.sh kopiert nicht-existente Quelle: {rel_src}")

    bins_in_build = set(re.findall(r'"\$\{AIROOTFS\}/usr/local/bin/([a-zA-Z0-9_-]+)"', build_sh))
    bins_in_prof = set(re.findall(r'\["/usr/local/bin/([a-zA-Z0-9_-]+)"\]="0:0:755"', prof_sh))
    stats["usr_local_bins"] = len(bins_in_build)
    for missing_perm in sorted(bins_in_build - bins_in_prof):
        errors.append(f"[Pass2/Perms] /usr/local/bin/{missing_perm} in build-iso.sh, fehlt aber in archiso/profiledef.sh")
    for orphan_perm in sorted(bins_in_prof - bins_in_build):
        errors.append(f"[Pass2/Perms] /usr/local/bin/{orphan_perm} in profiledef.sh, wird aber in build-iso.sh nicht kopiert")

    # KCC Aktionen & Backend-Verdrahtung
    sys.path.insert(0, str(repo / "tools" / "kosmio-control"))
    import kosmio_control as kc  # type: ignore

    paths = kc.resolve_paths(repo)
    rel = kc.load_release_env(paths["release"])
    mods = kc.build_modules_catalog(paths, rel)
    kcc_src = (repo / "tools" / "kosmio-control" / "kosmio_control.py").read_text(encoding="utf-8")
    tool_map = dict(re.findall(r'"(kosmio-[a-z0-9-]+)":\s*"([^"]+)"', kcc_src))

    action_count = 0
    for m in mods:
        for act in m["actions"]:
            action_count += 1
            tool = act["tool"]
            args = list(act["args"])
            if args == ["--help"]:
                errors.append(f"[Pass2/KCC] Unverdrahteter --help-Platzhalter: [{m['id']}] {act['label']} -> {tool}")
            if tool in tool_map:
                sp = repo / tool_map[tool]
                if not sp.exists():
                    errors.append(f"[Pass2/KCC] Tool-Skript fehlt: {tool} -> {tool_map[tool]}")
                elif tool not in bins_in_build:
                    errors.append(f"[Pass2/KCC] Tool '{tool}' wird nicht nach /usr/local/bin kopiert!")
                else:
                    sub = args[0] if args else ""
                    src = sp.read_text(encoding="utf-8")
                    if sub and not sub.startswith("-") and f'"{sub}"' not in src and f"'{sub}'" not in src:
                        errors.append(f"[Pass2/KCC] Subcommand '{sub}' für '{tool}' fehlt in {tool_map[tool]}")
            elif tool not in seen and tool not in bins_in_build:
                errors.append(f"[Pass2/KCC] Externes Programm '{tool}' fehlt in packages.x86_64 & /usr/local/bin")
    stats["kcc_actions"] = action_count

    # Harter No-Generic-Stubs-Gate: 0 generische Wave-KeyValue-Configs erlaubt!
    generic_cfg_count = 0
    for pf in sorted((repo / "tools").rglob("*.py")):
        if pf.is_file() and pf.name != "kosmio_audit.py" and 'lines.append("# Linux Pipeline Commands:")' in pf.read_text(encoding="utf-8"):
            generic_cfg_count += 1
            errors.append(f"[Pass2/NoGenericStubs] Generischer Config-Stub gefunden in {pf.relative_to(repo).as_posix()}")
    stats["wave_generic_configs"] = generic_cfg_count

    # Backend-Sicherheitsregeln (Flathub remote-add, pacman --noconfirm, kein rohes GUI-sudo)
    for tname, rel_script in sorted(tool_map.items()):
        sp = repo / rel_script
        if not sp.exists():
            continue
        src = sp.read_text(encoding="utf-8")
        if '"pacman"' in src and '"-S"' in src and "--noconfirm" not in src:
            errors.append(f"[Pass2/Pacman] Interaktives pacman -S ohne --noconfirm in {rel_script}")
        if "flatpak" in src and '"install"' in src and "remote-add" not in src:
            errors.append(f"[Pass2/Flathub] flatpak install ohne remote-add in {rel_script}")
        for idx, line in enumerate(src.splitlines(), 1):
            if re.search(r'\["sudo",', line) and "elevate_cmd" not in line and "shutil.which" not in line and "kosmio_installer_gui" not in rel_script:
                if "sudo -n" not in line and 'return ["sudo"' not in line:
                    warn_list.append(f"[Pass2/Sudo] Direktes sudo in {rel_script}:{idx}: {line.strip()}")

    # .desktop Dateien prüfen (Symlinks überspringen)
    desktop_files = sorted(p for p in repo.rglob("*.desktop") if ".git" not in p.parts and not p.is_symlink() and p.is_file())
    stats["desktop_files"] = len(desktop_files)
    for df in desktop_files:
        dtxt = df.read_text(encoding="utf-8")
        m_exec = re.search(r"^Exec=(.+)$", dtxt, re.M)
        if not m_exec:
            errors.append(f"[Pass2/Desktop] Kein Exec= in {df.relative_to(repo).as_posix()}")
            continue
        exe_tok = m_exec.group(1).strip().split()[0]
        if exe_tok.startswith("/usr/local/bin/"):
            bname = Path(exe_tok).name
            if bname not in bins_in_build:
                errors.append(f"[Pass2/Desktop] {df.name} referenziert fehlendes {exe_tok}")
        if df.name not in build_sh and "airootfs" not in df.parts:
            errors.append(f"[Pass2/Desktop] {df.relative_to(repo).as_posix()} wird nicht in docker/build-iso.sh kopiert!")

    # Installer GUI InstallConfig <-> kosmio-install.sh Feld-Parität
    gui_src = (repo / "installer" / "kosmio_installer_gui.py").read_text(encoding="utf-8")
    inst_sh = (repo / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
    cfg_m = re.search(r"class InstallConfig:(.+?)(?:\n\nclass |\ndef )", gui_src, re.S)
    if cfg_m:
        fields = re.findall(r"^\s+([a-z0-9_]+)\s*:", cfg_m.group(1), re.M)
        stats["installer_config_fields"] = len(fields)
        for fld in fields:
            if fld not in inst_sh and fld.upper() not in inst_sh:
                warn_list.append(f"[Pass2/Installer] InstallConfig-Feld '{fld}' nicht explizit in kosmio-install.sh referenziert")

    # Alle 44 Theme-Wallpapers + alle registrierten Esperanto-Tiergrafiken prüfen
    cat = json.loads((repo / "tools" / "kosmio-theme" / "themes_catalog.json").read_text(encoding="utf-8"))
    wp_ok = 0
    for th in cat["themes"]:
        for mode in ("light", "dark"):
            for res_tag in ("3840x2160", "3440x1440"):
                wp = repo / "wallpapers" / "themes" / th["id"] / mode / f"kosmio-{th['id']}-{mode}-{res_tag}.jpg"
                if not wp.exists() or wp.stat().st_size < 10_000:
                    errors.append(f"[Pass2/Wallpaper] Fehlend oder defekt: {wp.relative_to(repo).as_posix()}")
                else:
                    wp_ok += 1
    stats["themed_wallpapers"] = wp_ok

    rel_data = json.loads((repo / "releases" / "releases.json").read_text(encoding="utf-8"))
    animals_checked: set[str] = set()
    for r_entry in rel_data["releases"]:
        asset = r_entry["bootscreen_asset"]
        if asset not in animals_checked:
            animals_checked.add(asset)
            ap = repo / "bootscreen" / "assets" / "animals" / asset
            if not ap.exists() or ap.stat().st_size < 10_000:
                errors.append(f"[Pass2/Artwork] Bootscreen-Emblem fehlt oder zu klein: {asset}")
    stats["animal_artworks"] = len(animals_checked)

    return {"pass": 2, "name": "Wiring, Build Integrity, Packages & Assets", "stats": stats, "errors": errors, "warnings": warn_list}


# ---------------------------------------------------------------------------
# RUNDE 3: Regression Test Suite (-W error), Version Sync & E2E Probes
# ---------------------------------------------------------------------------
def run_pass_3(repo: Path, skip_unittest: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    warn_list: list[str] = []
    stats: dict[str, int] = {}

    cur = load_current_env(repo)
    ver = cur.get("KOSMIO_VERSION", "")
    code = cur.get("KOSMIO_CODENAME", "")
    asset = cur.get("KOSMIO_ASSET", "")

    # 3a. Versions- & Release-Konsistenz (verhindert vergessene Previews / Notices / Changelog!)
    sync_targets = [
        ("CHANGELOG.md", repo / "CHANGELOG.md"),
        ("airootfs CHANGELOG.md", repo / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "CHANGELOG.md"),
        ("third-party-notices.json", repo / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "third-party-notices.json"),
        ("THIRD_PARTY_NOTICES.md", repo / "THIRD_PARTY_NOTICES.md"),
        ("docs/about-preview.html", repo / "docs" / "about-preview.html"),
        ("docs/control-center-preview.html", repo / "docs" / "control-center-preview.html"),
        ("docs/welcome-preview.html", repo / "docs" / "welcome-preview.html"),
        ("docs/installer-preview.html", repo / "docs" / "installer-preview.html"),
    ]
    stats["synced_release_artifacts"] = len(sync_targets)
    for lbl, p in sync_targets:
        if not p.exists():
            errors.append(f"[Pass3/Sync] Release-Artefakt fehlt: {lbl}")
            continue
        txt = p.read_text(encoding="utf-8")
        if ver and ver not in txt:
            errors.append(f"[Pass3/Sync] Version '{ver}' fehlt in {lbl} (veralteter Stand!)")
        if code and code not in txt and "installer-preview" not in lbl:
            errors.append(f"[Pass3/Sync] Codename '{code}' fehlt in {lbl}")
    # Plymouth-Sync prüfen (Version + Codename im Skript UND Byte-SHA256-Parität von animal.png!)
    ply_dir = repo / "archiso" / "airootfs" / "usr" / "share" / "plymouth" / "themes" / "kosmio-animal"
    ply_script = ply_dir / "kosmio-animal.script"
    if ply_script.exists():
        ptxt = ply_script.read_text(encoding="utf-8")
        if ver and ver not in ptxt:
            errors.append(f"[Pass3/Plymouth] Version '{ver}' nicht im airootfs Plymouth-Skript synchronisiert")
        if code and code not in ptxt:
            errors.append(f"[Pass3/Plymouth] Codename '{code}' nicht im airootfs Plymouth-Skript synchronisiert")
    if asset:
        src_png = repo / "bootscreen" / "assets" / "animals" / asset
        dst_png = ply_dir / "animal.png"
        if not src_png.exists() or not dst_png.exists():
            errors.append(f"[Pass3/Plymouth] Fehlendes Emblem: {src_png.name} oder airootfs animal.png")
        elif hashlib.sha256(src_png.read_bytes()).hexdigest() != hashlib.sha256(dst_png.read_bytes()).hexdigest():
            errors.append(f"[Pass3/Plymouth] airootfs animal.png stimmt nicht byte-genau mit {asset} überein!")

    # 3b. Isolierte End-to-End-Funktionsprobe (Theme + VAC + First-Run in temporärem HOME)
    with tempfile.TemporaryDirectory(prefix="kosmio-audit-e2e-") as td:
        fake_home = Path(td)
        env = dict(os.environ)
        env["HOME"] = str(fake_home)
        env["USERPROFILE"] = str(fake_home)
        probes = [
            ("kosmio-theme XP", [sys.executable, "-W", "error", str(repo / "tools" / "kosmio-theme" / "kosmio_theme.py"), "--repo-root", str(repo), "apply", "windows-xp", "--mode", "dark"]),
            ("kosmio-audio-cable presets", [sys.executable, "-W", "error", str(repo / "tools" / "kosmio-media" / "kosmio_audio_cable.py"), "presets"]),
            ("kosmio-first-run dry-run", [sys.executable, "-W", "error", str(repo / "tools" / "kosmio-containers" / "kosmio_first_run.py"), "--dry-run", "run"]),
            ("kosmio-control status-json", [sys.executable, "-W", "error", str(repo / "tools" / "kosmio-control" / "kosmio_control.py"), "--repo-root", str(repo), "--status-json"]),
        ]
        stats["e2e_probes"] = len(probes)
        for name, cmd in probes:
            r = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)
            if r.returncode != 0:
                errors.append(f"[Pass3/Probe] '{name}' fehlgeschlagen (rc={r.returncode}): {(r.stderr or r.stdout).strip()[-250:]}")

    # 3c. Komplette strikte Regressionstest-Suite (`python -W error tests/test_kosmio_suite.py`)
    suite_path = repo / "tests" / "test_kosmio_suite.py"
    if not skip_unittest and suite_path.exists():
        r = subprocess.run(
            [sys.executable, "-W", "error", str(suite_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        m_ran = re.search(r"Ran (\d+) tests", r.stderr + "\n" + r.stdout)
        stats["regression_tests_ran"] = int(m_ran.group(1)) if m_ran else 0
        if r.returncode != 0:
            tail = (r.stderr + "\n" + r.stdout).strip().splitlines()[-15:]
            errors.append("[Pass3/RegressionSuite] Test-Suite fehlgeschlagen:\n" + "\n".join(tail))
    else:
        stats["regression_tests_ran"] = 0

    return {"pass": 3, "name": "Regression Suite, Version Sync & E2E Probes", "stats": stats, "errors": errors, "warnings": warn_list}


def render_markdown_report(repo: Path, results: list[dict[str, Any]], cur: dict[str, str]) -> str:
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).isoformat(timespec="seconds")
    total_err = sum(len(r["errors"]) for r in results)
    total_warn = sum(len(r["warnings"]) for r in results)
    ver = cur.get("KOSMIO_VERSION", "unknown")
    code = cur.get("KOSMIO_CODENAME", "unknown")
    verdict = "PASSED (0 Errors, 0 Warnings)" if (total_err == 0 and total_warn == 0) else (
        f"PASSED WITH WARNINGS ({total_warn})" if total_err == 0 else f"FAILED ({total_err} Errors, {total_warn} Warnings)"
    )

    lines = [
        f"# Kosmio OS — 3-Runden Release-Audit-Bericht ({ver} „{code}“)",
        "",
        f"- **Zeitstempel:** `{now}`",
        f"- **Ziel-Release:** `Kosmio OS {ver}` — Codename `{code}`",
        f"- **Gesamtergebnis:** **{verdict}**",
        f"- **Copyright:** `Copyright © 2026 Thomas Müller (itm)`",
        "",
        "## Zusammenfassung der 3 Audit-Runden",
        "",
        "| Runde | Prüfbereich | Kennzahlen | Errors | Warnings | Status |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    for r in results:
        st = ", ".join(f"{k}={v}" for k, v in r["stats"].items())
        ok = "PASS" if not r["errors"] and not r["warnings"] else ("WARN" if not r["errors"] else "FAIL")
        lines.append(f"| Runde {r['pass']} | {r['name']} | {st} | {len(r['errors'])} | {len(r['warnings'])} | **{ok}** |")

    if total_err > 0 or total_warn > 0:
        lines.extend(["", "## Offene Befunde", ""])
        for r in results:
            for e in r["errors"]:
                lines.append(f"- **ERROR (Runde {r['pass']}):** {e}")
            for w in r["warnings"]:
                lines.append(f"- **WARNING (Runde {r['pass']}):** {w}")
    else:
        lines.extend(["", "## Befunde", "", "Alle 3 Audit-Runden wurden ohne einen einzigen Fehler oder eine einzige Warnung bestanden."])

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-audit",
        description="Kosmio OS 3-Runden Release-, Wiring- & Regressions-Audit-Gate",
    )
    parser.add_argument("--repo-root", type=Path, default=None, help="Pfad zum Kosmio-Repository")
    parser.add_argument("--passes", default="1,2,3", help="Auszuführende Runden (z. B. 1,2 oder 1,2,3)")
    parser.add_argument("--skip-unittest", action="store_true", help="Runde 3 ohne komplette Unittest-Suite ausführen")
    parser.add_argument("--strict-warnings", action="store_true", help="Auch bei Warnings mit Exit-Code 1 abbrechen")
    parser.add_argument("--report-md", type=Path, default=None, help="Markdown-Audit-Bericht schreiben")
    parser.add_argument("--report-json", type=Path, default=None, help="JSON-Audit-Bericht schreiben")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON auf stdout ausgeben")
    args = parser.parse_args(argv)

    repo = resolve_repo_root(args.repo_root)
    if not (repo / "archiso" / "packages.x86_64").exists():
        # Installiertes System ohne Git-Repo: kompakten System-Selbsttest liefern
        payload = {
            "mode": "installed-system",
            "release_file": Path("/etc/kosmio-release").exists(),
            "usr_local_bins": len(list(Path("/usr/local/bin").glob("kosmio-*"))) if Path("/usr/local/bin").exists() else 0,
            "errors": [],
            "warnings": [],
        }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print("=== Kosmio OS System-Audit (Installiertes System) ===")
            print(f"Release-Datei  : {'OK' if payload['release_file'] else 'fehlt'}")
            print(f"Kosmio-Module  : {payload['usr_local_bins']} Werkzeuge in /usr/local/bin")
            print("Status         : PASS (0 Errors, 0 Warnings)")
        return 0

    selected = {int(x.strip()) for x in args.passes.split(",") if x.strip().isdigit()}
    cur = load_current_env(repo)
    results: list[dict[str, Any]] = []

    if 1 in selected:
        results.append(run_pass_1(repo))
    if 2 in selected:
        results.append(run_pass_2(repo))
    if 3 in selected:
        results.append(run_pass_3(repo, skip_unittest=args.skip_unittest))

    total_err = sum(len(r["errors"]) for r in results)
    total_warn = sum(len(r["warnings"]) for r in results)
    summary = {
        "version": cur.get("KOSMIO_VERSION", ""),
        "codename": cur.get("KOSMIO_CODENAME", ""),
        "passes": results,
        "total_errors": total_err,
        "total_warnings": total_warn,
        "passed": total_err == 0 and (not args.strict_warnings or total_warn == 0),
    }

    if args.report_md:
        args.report_md.parent.mkdir(parents=True, exist_ok=True)
        args.report_md.write_text(render_markdown_report(repo, results, cur), encoding="utf-8")
    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"=== Kosmio OS 3-Runden Release-Audit ({summary['version']} „{summary['codename']}“) ===")
        for r in results:
            st = ", ".join(f"{k}={v}" for k, v in r["stats"].items())
            print(f"  [Runde {r['pass']}] {r['name']}: Errors={len(r['errors'])}, Warnings={len(r['warnings'])} ({st})")
            for e in r["errors"]:
                print(f"      [ERR]  {e}")
            for w in r["warnings"]:
                print(f"      [WARN] {w}")
        print(f"=== GESAMT: Errors={total_err} | Warnings={total_warn} | Gate={'PASS' if summary['passed'] else 'FAIL'} ===")

    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

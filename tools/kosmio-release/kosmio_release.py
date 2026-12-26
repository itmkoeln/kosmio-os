#!/usr/bin/env python3
"""
Kosmio OS Release & Esperanto Codename Manager (kosmio-release)

Format: YYYY.Milestone.FixShipping (e.g. 2026.1.0, 2026.1.1, 2026.2.0)

Entscheidet bei jedem Shipping anhand der Änderungen (oder expliziter Flags),
ob es sich um ein neues Milestone-Release (mit neuem Esperanto-Tiernamen und
neuem Bootscreen-Tier) oder um ein FixShipping (gleicher Milestone & Tiername,
FixShipping + 1) handelt.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def find_repo_root() -> Path:
    env_root = os.environ.get("KOSMIO_ROOT")
    if env_root:
        return Path(env_root).resolve()
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "releases" / "codenames.json").exists():
            return parent
    return Path("/usr/share/kosmio")


@dataclass(frozen=True)
class KosmioVersion:
    year: int
    milestone: int
    fix_shipping: int

    @classmethod
    def parse(cls, raw: str) -> "KosmioVersion":
        parts = raw.strip().split(".")
        if len(parts) != 3:
            raise ValueError(f"Ungültiges Versionsformat '{raw}' (erwartet YYYY.Milestone.FixShipping)")
        try:
            year, milestone, fix = (int(p) for p in parts)
        except ValueError as exc:
            raise ValueError(f"Versionskomponenten müssen Ganzzahlen sein: '{raw}'") from exc
        if year < 2026 or milestone < 1 or fix < 0:
            raise ValueError(f"Ungültiger Wertebereich in Version '{raw}'")
        return cls(year=year, milestone=milestone, fix_shipping=fix)

    def __str__(self) -> str:
        return f"{self.year}.{self.milestone}.{self.fix_shipping}"

    def as_tuple(self) -> tuple[int, int, int]:
        return (self.year, self.milestone, self.fix_shipping)


MILESTONE_TRIGGERS = {
    "kernel_major": "Kernel-Major-Upgrade (Arch Mainline)",
    "cosmic_major": "COSMIC Desktop Milestone-Update",
    "subsystem_change": "Neues oder grundlegend erweitertes Subsystem (Android/macOS/Windows)",
    "driver_stack": "Großes GPU-/WLAN-Treiber-Stack-Update",
    "breaking_schema": "System-/Upgrade-Schema-Änderung",
    "feature_bundle": "Neues Feature-Paket / Major-Shipping",
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pick_next_animal(codenames_data: dict[str, Any], used_codenames: set[str]) -> dict[str, Any]:
    animals = codenames_data["animals"]
    for animal in animals:
        if animal["codename"] not in used_codenames:
            return animal
    # Zyklus mit Generationenzähler falls alle Tiere einmal verwendet wurden
    idx = len(used_codenames) % len(animals)
    base = dict(animals[idx])
    cycle = (len(used_codenames) // len(animals)) + 1
    base["codename"] = f"{base['codename']}-{cycle}"
    return base


def evaluate_shipping_decision(
    current: KosmioVersion,
    now_year: int,
    triggers: list[str],
    force_kind: str | None = None,
) -> tuple[str, KosmioVersion, str]:
    """
    Entscheidet, ob das Shipping ein neues Milestone-Release oder ein FixShipping ist.
    Returns: (release_type, next_version, rationale)
    """
    if force_kind == "milestone":
        is_milestone = True
        rationale = "Explizit als neues Milestone-Release angefordert."
    elif force_kind == "fix":
        if now_year > current.year:
            is_milestone = True
            rationale = f"Jahreswechsel ({current.year} -> {now_year}) erzwingt neues Milestone-Release."
        else:
            is_milestone = False
            rationale = "Explizit als FixShipping angefordert (gleicher Milestone & Tier-Codename)."
    else:
        valid_triggers = [t for t in triggers if t in MILESTONE_TRIGGERS]
        if now_year > current.year:
            is_milestone = True
            rationale = f"Neues Release-Jahr {now_year} eröffnet automatisch Milestone {now_year}.1.0."
        elif valid_triggers:
            is_milestone = True
            reasons = ", ".join(MILESTONE_TRIGGERS[t] for t in valid_triggers)
            rationale = f"Milestone-Kriterien erfüllt ({reasons}) -> neues Release mit neuem Esperanto-Tiernamen."
        else:
            is_milestone = False
            rationale = "Nur Bugfixes, Sicherheits- oder Treiber-Patches -> FixShipping unter aktuellem Tier-Codenamen."

    if is_milestone:
        if now_year > current.year:
            next_ver = KosmioVersion(year=now_year, milestone=1, fix_shipping=0)
        else:
            next_ver = KosmioVersion(year=current.year, milestone=current.milestone + 1, fix_shipping=0)
        return ("milestone", next_ver, rationale)

    next_ver = KosmioVersion(year=current.year, milestone=current.milestone, fix_shipping=current.fix_shipping + 1)
    return ("fix", next_ver, rationale)


def write_release_files(repo_root: Path, release_entry: dict[str, Any]) -> None:
    """Schreibt current.env sowie /etc/kosmio-release und /etc/os-release im archiso-Overlay."""
    build_date = release_entry["released_at"][:10]
    env_content = "\n".join(
        [
            'KOSMIO_NAME="Kosmio OS"',
            'KOSMIO_ID="kosmio"',
            f'KOSMIO_VERSION="{release_entry["version"]}"',
            f'KOSMIO_YEAR="{release_entry["year"]}"',
            f'KOSMIO_MILESTONE="{release_entry["milestone"]}"',
            f'KOSMIO_FIX_SHIPPING="{release_entry["fix_shipping"]}"',
            f'KOSMIO_CODENAME="{release_entry["codename"]}"',
            f'KOSMIO_CODENAME_DE="{release_entry["codename_german"]}"',
            f'KOSMIO_ASSET="{release_entry["bootscreen_asset"]}"',
            f'KOSMIO_ACCENT_PRIMARY="{release_entry["accent_primary"]}"',
            f'KOSMIO_ACCENT_SECONDARY="{release_entry["accent_secondary"]}"',
            f'KOSMIO_BUILD_DATE="{build_date}"',
        ]
    ) + "\n"

    (repo_root / "releases" / "current.env").write_text(env_content, encoding="utf-8")

    airootfs_etc = repo_root / "archiso" / "airootfs" / "etc"
    if airootfs_etc.exists():
        (airootfs_etc / "kosmio-release").write_text(env_content, encoding="utf-8")
        os_release = "\n".join(
            [
                'NAME="Kosmio OS"',
                f'PRETTY_NAME="Kosmio OS {release_entry["version"]} ({release_entry["codename"]})"',
                'ID=kosmio',
                'ID_LIKE=arch',
                f'VERSION="{release_entry["version"]} ({release_entry["codename"]})"',
                f'VERSION_ID="{release_entry["version"]}"',
                f'VERSION_CODENAME="{release_entry["codename"].lower()}"',
                f'BUILD_ID="{release_entry["version"]}"',
                'ANSI_COLOR="38;2;0;229;255"',
                'HOME_URL="https://kosmio-os.local"',
                'DOCUMENTATION_URL="https://kosmio-os.local/docs"',
                'LOGO=kosmio-logo',
            ]
        ) + "\n"
        (airootfs_etc / "os-release").write_text(os_release, encoding="utf-8")


def render_changelog_markdown(releases_data: dict[str, Any]) -> str:
    lines = [
        "# Kosmio OS — Changelog",
        "",
        f"- **Aktuelles Release:** `{releases_data['current_version']}` — Esperanto-Codename **„{releases_data['current_codename']}“**",
        "- **Versionsschema:** `Jahr.NewFeature.Fix` (neues Feature = neuer Esperanto-Tiername & Bootscreen; Fix = gleicher Tiername, Fix + 1)",
        "- **Copyright:** `Copyright © 2026 Thomas Müller (itm)`",
        "",
        "---",
        "",
    ]
    for rel in reversed(releases_data.get("releases", [])):
        kind_badge = "NEW FEATURE / MILESTONE" if rel.get("release_type") == "milestone" else "FIX SHIPPING"
        date_str = str(rel.get("released_at", ""))[:10]
        lines.append(
            f"## {rel['version']} — „{rel['codename']}“ ({rel['codename_german']}) · `{kind_badge}` · {date_str}"
        )
        lines.append("")
        if rel.get("decision_rationale"):
            lines.append(f"> {rel['decision_rationale']}")
            lines.append("")
        lines.append(
            f"*Bootscreen-Tier:* `{rel.get('bootscreen_asset', '')}` "
            f"(`{rel.get('accent_primary', '')}` / `{rel.get('accent_secondary', '')}`)"
        )
        lines.append("")
        for item in rel.get("highlights", []):
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_changelog_files(repo_root: Path, releases_data: dict[str, Any]) -> None:
    md = render_changelog_markdown(releases_data)
    (repo_root / "CHANGELOG.md").write_text(md, encoding="utf-8")
    for rel_target in (
        Path("archiso/airootfs/usr/share/kosmio/CHANGELOG.md"),
        Path("archiso/airootfs/usr/share/doc/kosmio/CHANGELOG.md"),
    ):
        dst = repo_root / rel_target
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(md, encoding="utf-8")


def sync_bootscreen_if_available(repo_root: Path) -> None:
    sync_script = repo_root / "bootscreen" / "kosmio_bootscreen_sync.py"
    if sync_script.exists():
        subprocess.run(
            [sys.executable, str(sync_script), "--repo-root", str(repo_root), "--no-mkinitcpio"],
            check=False,
        )


def sync_notices_if_available(repo_root: Path) -> None:
    notices_script = repo_root / "tools" / "kosmio-notices" / "generate_notices.py"
    if notices_script.exists():
        subprocess.run(
            [sys.executable, str(notices_script), "--repo-root", str(repo_root)],
            check=False,
        )


def regenerate_html_previews_if_available(repo_root: Path) -> None:
    """Aktualisiert alle 4 HTML-Vorschauen automatisch bei jedem Release-Shipping."""
    jobs = [
        (repo_root / "tools" / "kosmio-about" / "kosmio_about.py", ["--export-html", str(repo_root / "docs" / "about-preview.html")]),
        (repo_root / "tools" / "kosmio-control" / "kosmio_control.py", ["--export-preview", str(repo_root / "docs" / "control-center-preview.html")]),
        (repo_root / "tools" / "kosmio-welcome" / "kosmio_welcome.py", ["--export-preview", str(repo_root / "docs" / "welcome-preview.html")]),
        (repo_root / "installer" / "kosmio_installer_gui.py", ["--export-preview", str(repo_root / "docs" / "installer-preview.html")]),
    ]
    for script, extra_args in jobs:
        if script.exists():
            subprocess.run([sys.executable, str(script), "--repo-root", str(repo_root), *extra_args], check=False)


def run_release_audit_gate(repo_root: Path, passes: str, write_reports: bool = False, skip_unittest: bool = False) -> int:
    """Führt das permanente 3-Runden Release-Audit-Gate (kosmio-audit) aus."""
    audit_script = repo_root / "tools" / "kosmio-audit" / "kosmio_audit.py"
    if not audit_script.exists() or not (repo_root / "archiso" / "packages.x86_64").exists():
        return 0
    cmd = [sys.executable, "-W", "error", str(audit_script), "--repo-root", str(repo_root), "--passes", passes, "--strict-warnings"]
    if skip_unittest:
        cmd.append("--skip-unittest")
    if write_reports:
        cmd.extend([
            "--report-md", str(repo_root / "docs" / "AUDIT_REPORT.md"),
            "--report-json", str(repo_root / "docs" / "audit-report.json"),
        ])
    return subprocess.run(cmd, check=False).returncode


def cmd_status(repo_root: Path) -> int:
    releases_data = load_json(repo_root / "releases" / "releases.json")
    latest = releases_data["releases"][-1]
    print(f"Projekt:      {releases_data['project']}")
    print(f"Version:      {latest['version']} (Format: YYYY.Milestone.FixShipping)")
    print(f"Codename:     {latest['codename']} (Esperanto für '{latest['codename_german']}')")
    print(f"Typ:          {latest['release_type']}")
    print(f"Bootscreen:   {latest['bootscreen_asset']} ({latest['accent_primary']} / {latest['accent_secondary']})")
    print(f"Veröffentlicht: {latest['released_at']}")
    print(f"Gesamt-Releases: {len(releases_data['releases'])}")
    return 0


def cmd_ship(repo_root: Path, args: argparse.Namespace) -> int:
    codenames_path = repo_root / "releases" / "codenames.json"
    releases_path = repo_root / "releases" / "releases.json"

    codenames_data = load_json(codenames_path)
    releases_data = load_json(releases_path)

    latest = releases_data["releases"][-1]
    current_ver = KosmioVersion.parse(latest["version"])
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
    target_year = args.year or now.year

    release_type, next_ver, rationale = evaluate_shipping_decision(
        current=current_ver,
        now_year=target_year,
        triggers=args.trigger or [],
        force_kind=args.kind,
    )

    if release_type == "milestone":
        used = {r["codename"] for r in releases_data["releases"]}
        animal = pick_next_animal(codenames_data, used)
        prev_milestone = f"{current_ver.year}.{current_ver.milestone}.0"
    else:
        animal = next(
            (a for a in codenames_data["animals"] if a["codename"] == latest["codename"]),
            {
                "codename": latest["codename"],
                "german": latest["codename_german"],
                "asset": latest["bootscreen_asset"],
                "accent_primary": latest["accent_primary"],
                "accent_secondary": latest["accent_secondary"],
            },
        )
        prev_milestone = latest.get("requires_previous_milestone")

    new_entry = {
        "version": str(next_ver),
        "year": next_ver.year,
        "milestone": next_ver.milestone,
        "fix_shipping": next_ver.fix_shipping,
        "codename": animal["codename"],
        "codename_german": animal["german"],
        "release_type": release_type,
        "released_at": now.isoformat(timespec="seconds"),
        "requires_previous_milestone": prev_milestone,
        "bootscreen_asset": animal["asset"],
        "accent_primary": animal["accent_primary"],
        "accent_secondary": animal["accent_secondary"],
        "decision_rationale": rationale,
        "highlights": args.note or [f"{'Milestone' if release_type == 'milestone' else 'Fix'}-Shipping {next_ver}"],
    }

    print("=== Kosmio OS Shipping-Entscheidung ===")
    print(f"Bisherige Version: {current_ver} ({latest['codename']})")
    print(f"Entscheidung:      {release_type.upper()} -> {next_ver} ({animal['codename']} / {animal['german']})")
    print(f"Begründung:        {rationale}")
    print(f"Bootscreen-Tier:   {animal['asset']} (Farben: {animal['accent_primary']} / {animal['accent_secondary']})")

    if args.dry_run:
        print("\n[DRY-RUN] Keine Dateien wurden verändert.")
        return 0

    # Permanentes Pre-Ship Audit-Gate (Runde 1 & 2) vor jedem Shipping
    if not getattr(args, "skip_audit", False):
        print("\n[Audit-Gate] Starte Pre-Ship Audit (Runde 1 & 2)...")
        pre_rc = run_release_audit_gate(repo_root, passes="1,2", write_reports=False)
        if pre_rc != 0:
            print("[ABBRUCH] Shipping blockiert: Pre-Ship Audit (Runde 1/2) meldete Fehler oder Warnungen!", file=sys.stderr)
            return pre_rc

    releases_data["current_version"] = str(next_ver)
    releases_data["current_codename"] = animal["codename"]
    releases_data["releases"].append(new_entry)

    save_json(releases_path, releases_data)
    write_release_files(repo_root, new_entry)
    write_changelog_files(repo_root, releases_data)
    sync_bootscreen_if_available(repo_root)
    sync_notices_if_available(repo_root)
    regenerate_html_previews_if_available(repo_root)

    # Permanentes Post-Ship 3-Runden Voll-Audit (Runde 1, 2 & 3 + Bericht docs/AUDIT_REPORT.md)
    if not getattr(args, "skip_audit", False):
        print("\n[Audit-Gate] Starte vollständiges 3-Runden Release-Audit (Runde 1, 2 & 3)...")
        post_rc = run_release_audit_gate(
            repo_root,
            passes="1,2,3",
            write_reports=True,
            skip_unittest=getattr(args, "skip_unittest", False),
        )
        if post_rc != 0:
            print("[WARNUNG/FEHLER] Post-Ship 3-Runden Audit fehlgeschlagen — bitte Befunde beheben!", file=sys.stderr)
            return post_rc

    print(f"\nShipping {next_ver} ('{animal['codename']}') erfolgreich registriert, 3-Runden-Audit bestanden, Changelog & Previews synchronisiert.")
    return 0


def cmd_sync(repo_root: Path) -> int:
    """Synchronisiert current.env, /etc/*-release, CHANGELOG.md, Bootscreen & Third-Party Notices aus releases.json."""
    releases_data = load_json(repo_root / "releases" / "releases.json")
    latest = releases_data["releases"][-1]
    releases_data["current_version"] = latest["version"]
    releases_data["current_codename"] = latest["codename"]
    save_json(repo_root / "releases" / "releases.json", releases_data)
    write_release_files(repo_root, latest)
    write_changelog_files(repo_root, releases_data)
    sync_bootscreen_if_available(repo_root)
    sync_notices_if_available(repo_root)
    print(f"[Release] Alle Dateien, CHANGELOG.md, Bootscreen & Notices auf {latest['version']} ('{latest['codename']}') synchronisiert.")
    return 0


def cmd_list_codenames(repo_root: Path) -> int:
    codenames_data = load_json(repo_root / "releases" / "codenames.json")
    releases_data = load_json(repo_root / "releases" / "releases.json")
    used_map = {r["codename"]: r["version"] for r in releases_data["releases"]}

    print(f"{'Esperanto':<12} {'Deutsch':<10} {'Farben':<19} {'Status'}")
    print("-" * 62)
    for a in codenames_data["animals"]:
        status = f"Vergeben ({used_map[a['codename']]})" if a["codename"] in used_map else "Verfügbar"
        colors = f"{a['accent_primary']}/{a['accent_secondary']}"
        print(f"{a['codename']:<12} {a['german']:<10} {colors:<19} {status}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kosmio-release",
        description="Kosmio OS Release- & Esperanto-Tiernamen-Manager (YYYY.Milestone.FixShipping)",
    )
    parser.add_argument("--repo-root", type=Path, default=None, help="Pfad zum Kosmio-Repository")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Aktuelles Release und Esperanto-Codename anzeigen")
    sub.add_parser("codenames", help="Alle Esperanto-Tiernamen und deren Status anzeigen")
    sub.add_parser("sync", help="Release-Dateien, CHANGELOG.md, Bootscreen & Third-Party Notices aus releases.json synchronisieren")

    ship_p = sub.add_parser("ship", help="Neues Shipping bewerten und erzeugen")
    ship_p.add_argument(
        "--kind",
        choices=["milestone", "fix"],
        default=None,
        help="Erzwingt Milestone-Release oder FixShipping (sonst automatische Entscheidung anhand --trigger)",
    )
    ship_p.add_argument(
        "--trigger",
        action="append",
        choices=sorted(MILESTONE_TRIGGERS.keys()),
        help="Änderungs-Trigger zur automatischen Entscheidung (mehrfach angebbar)",
    )
    ship_p.add_argument("--note", action="append", help="Release-Highlight / Changelog-Eintrag (mehrfach angebbar)")
    ship_p.add_argument("--year", type=int, default=None, help="Zieljahr überschreiben (für Tests/Jahreswechsel)")
    ship_p.add_argument("--dry-run", action="store_true", help="Nur Entscheidung simulieren, nichts schreiben")
    ship_p.add_argument("--skip-audit", action="store_true", help="3-Runden Audit-Gate überspringen (nur für isolierte Tests)")
    ship_p.add_argument("--skip-unittest", action="store_true", help="Runde 3 ohne Unittest-Suite ausführen")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve() if args.repo_root else find_repo_root()

    if args.command == "status":
        return cmd_status(repo_root)
    if args.command == "codenames":
        return cmd_list_codenames(repo_root)
    if args.command == "sync":
        return cmd_sync(repo_root)
    if args.command == "ship":
        return cmd_ship(repo_root, args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

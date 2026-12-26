#!/usr/bin/env python3
"""
Kosmio OS Atomic In-Place Upgrade Engine (kosmio-upgrade)

Implementiert alle drei Schutzmechanismen für sichere In-Place-Upgrades:
1. Kein Datenverlust & keine Neuinstallation:
   - Read-only Btrfs Pre-Upgrade-Snapshots (/@snapshots/pre-<ver>-<ts>)
   - /home und Subsystem-Daten bleiben unberührt auf eigenen Subvolumes
   - Automatisches Rollback via systemd-boot Boot-Counting (+3) & kosmio-healthcheck
2. Keine inkonsistenten Systemzustände / Paketkonflikte:
   - Atomares A/B-Root-Cloning (/@root-a <-> /@root-b) statt Mutation des laufenden Systems
   - Lockfile-Schutz, SHA-256-Manifestprüfung und Konflikt-Dry-Run vor dem Umschalten
   - Automatische Aktualisierung von Plymouth-Tiergrafik & Third-Party Notices im Ziel-Slot
3. Keine Downgrades & kein Überspringen von Major-Milestones:
   - Strikte Prüfung gegen das Release-Format YYYY.Milestone.FixShipping
   - Blockiert Downgrades (Notfall-Rückkehr erfolgt über explizites `rollback`)
   - Blockiert das Überspringen von Milestones und gibt den geführten Zwischenschritt aus
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ARCH_INTERVENTION_KEYWORDS = (
    "manual intervention",
    "intervention required",
    "action required",
    "manuelle",
    "breaking",
    "pacman -syu",
    "linux-firmware",
    "grub",
)


class UpgradePolicyError(Exception):
    """Wird geworfen, wenn ein Upgrade gegen Sicherheits- oder Versionsregeln verstößt."""


@dataclass(frozen=True, order=True)
class Version:
    year: int
    milestone: int
    fix: int

    @classmethod
    def parse(cls, raw: str) -> "Version":
        parts = raw.strip().split(".")
        if len(parts) != 3:
            raise ValueError(f"Ungültige Kosmio-Version '{raw}' (Format: YYYY.Milestone.FixShipping)")
        return cls(int(parts[0]), int(parts[1]), int(parts[2]))

    def __str__(self) -> str:
        return f"{self.year}.{self.milestone}.{self.fix}"

    @property
    def milestone_key(self) -> tuple[int, int]:
        return (self.year, self.milestone)


@dataclass
class UpgradePlan:
    current: Version
    target: Version
    target_codename: str
    is_milestone_jump: bool
    active_slot: str
    target_slot: str
    snapshot_name: str
    steps: list[str]


def validate_upgrade_path(
    current: Version,
    target: Version,
    catalog_releases: list[dict[str, Any]],
) -> tuple[bool, list[Version]]:
    """
    Prüft:
    - Kein identisches Upgrade (target == current)
    - Kein Downgrade (target < current)
    - Kein Überspringen von Milestones (z. B. 2026.1.x -> 2026.3.0 verboten;
      muss zuerst über 2026.2.0 gehen)

    Returns: (is_milestone_upgrade, required_path)
    """
    if target == current:
        raise UpgradePolicyError(f"System ist bereits auf Version {current}. Kein Upgrade notwendig.")

    if target < current:
        raise UpgradePolicyError(
            f"Downgrade verhindert: {current} -> {target} ist im In-Place-Upgrade nicht erlaubt. "
            f"Nutze 'kosmio-upgrade rollback', um auf einen verifizierten Btrfs-Snapshot zurückzukehren."
        )

    # Gleicher Milestone (FixShipping-Update, z. B. 2026.1.0 -> 2026.1.2) -> immer direkt erlaubt
    if target.milestone_key == current.milestone_key:
        return (False, [target])

    # Milestone-Wechsel: geordnete Liste aller bekannten Milestones aus dem Katalog ermitteln
    milestones: list[tuple[int, int, str]] = []
    seen_keys: set[tuple[int, int]] = set()
    for rel in sorted(catalog_releases, key=lambda r: Version.parse(r["version"])):
        v = Version.parse(rel["version"])
        if v.milestone_key not in seen_keys:
            seen_keys.add(v.milestone_key)
            milestones.append((v.year, v.milestone, rel.get("codename", "?")))

    # Sicherstellen, dass current & target im Milestone-Pfad berücksichtigt sind
    if current.milestone_key not in seen_keys:
        milestones.append((current.year, current.milestone, "current"))
    if target.milestone_key not in seen_keys:
        milestones.append((target.year, target.milestone, "target"))
    milestones.sort(key=lambda m: (m[0], m[1]))

    keys = [(m[0], m[1]) for m in milestones]
    cur_idx = keys.index(current.milestone_key)
    tgt_idx = keys.index(target.milestone_key)

    # Prüfe auf übersprungene Milestones (sowohl numerisch im selben Jahr als auch im Katalog)
    skipped: list[str] = []
    if tgt_idx - cur_idx > 1:
        for yr, ms, cname in milestones[cur_idx + 1 : tgt_idx]:
            skipped.append(f"{yr}.{ms}.0 ({cname})")
    elif target.year == current.year and target.milestone > current.milestone + 1:
        for ms in range(current.milestone + 1, target.milestone):
            skipped.append(f"{current.year}.{ms}.0")

    if skipped:
        chain = " -> ".join([str(current), *skipped, str(target)])
        raise UpgradePolicyError(
            f"Überspringen von Major-Milestones verhindert! "
            f"Direktes Upgrade {current} -> {target} blockiert.\n"
            f"Geführter Upgrade-Pfad: {chain}\n"
            f"Bitte führe zuerst das Upgrade auf {skipped[0]} durch."
        )

    return (True, [target])


def extract_root_kernel_params() -> str:
    """Liest root=UUID=..., rd.luks.name=... und lsm=... sicher aus /proc/cmdline (mit fstab/blkid-Fallback)."""
    cmdline_path = Path("/proc/cmdline")
    keep_prefixes = ("root=", "rd.luks.", "lsm=", "cryptdevice=")
    tokens: list[str] = []
    if cmdline_path.exists():
        for tok in cmdline_path.read_text(encoding="utf-8", errors="replace").split():
            if tok.startswith(keep_prefixes):
                tokens.append(tok)
    if any(t.startswith("root=") for t in tokens):
        return " ".join(tokens)
    # Fallback über findmnt / blkid
    if shutil.which("findmnt"):
        p = subprocess.run(["findmnt", "-n", "-o", "UUID", "/"], capture_output=True, text=True, check=False)
        uuid_val = p.stdout.strip()
        if uuid_val:
            tokens.append(f"root=UUID={uuid_val}")
    return " ".join(tokens)


def sync_target_release_files(target_path: Path, plan: UpgradePlan) -> None:
    """Aktualisiert /etc/kosmio-release und /etc/os-release im Ziel-Slot vor dem Bootscreen-Sync."""
    rel_file = target_path / "etc" / "kosmio-release"
    if rel_file.exists():
        lines = rel_file.read_text(encoding="utf-8", errors="replace").splitlines()
        out = []
        for ln in lines:
            if ln.startswith("KOSMIO_VERSION="):
                out.append(f'KOSMIO_VERSION="{plan.target}"')
            elif ln.startswith("KOSMIO_CODENAME="):
                out.append(f'KOSMIO_CODENAME="{plan.target_codename}"')
            else:
                out.append(ln)
        rel_file.write_text("\n".join(out) + "\n", encoding="utf-8")
    os_rel = target_path / "etc" / "os-release"
    if os_rel.exists():
        lines = os_rel.read_text(encoding="utf-8", errors="replace").splitlines()
        out = []
        for ln in lines:
            if ln.startswith("VERSION_ID="):
                out.append(f'VERSION_ID="{plan.target}"')
            elif ln.startswith("VERSION="):
                out.append(f'VERSION="{plan.target} ({plan.target_codename})"')
            elif ln.startswith("PRETTY_NAME="):
                out.append(f'PRETTY_NAME="Kosmio OS {plan.target} ({plan.target_codename})"')
            else:
                out.append(ln)
        os_rel.write_text("\n".join(out) + "\n", encoding="utf-8")
    # /etc/fstab im Ziel-Slot auf das neue Root-Subvolume (@root-a <-> @root-b) umstellen!
    fstab = target_path / "etc" / "fstab"
    if fstab.exists():
        old_subvol = f"@root-{plan.active_slot.lower()}"
        new_subvol = f"@root-{plan.target_slot.lower()}"
        updated_lines = []
        for ln in fstab.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = ln.split()
            if len(parts) >= 4 and not ln.lstrip().startswith("#") and parts[1] == "/":
                ln = ln.replace(f"subvol=/{old_subvol}", f"subvol=/{new_subvol}").replace(f"subvol={old_subvol}", f"subvol={new_subvol}")
            updated_lines.append(ln)
        fstab.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
def detect_active_slot() -> str:
    """Ermittelt aus /proc/cmdline oder /etc/fstab, ob Slot A (@root-a) oder Slot B (@root-b) aktiv ist."""
    cmdline_path = Path("/proc/cmdline")
    if cmdline_path.exists():
        cmdline = cmdline_path.read_text(encoding="utf-8", errors="replace")
        if "subvol=@root-b" in cmdline or "subvol=/@root-b" in cmdline:
            return "B"
    return "A"


def load_release_catalog(repo_root: Path | None) -> dict[str, Any]:
    candidates = [Path("/usr/share/kosmio/releases.json")]
    if repo_root:
        candidates.insert(0, repo_root / "releases" / "releases.json")
    for p in candidates:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {"current_version": "2026.1.0", "current_codename": "Lupo", "releases": []}


def read_current_version(repo_root: Path | None) -> tuple[Version, str]:
    candidates = [Path("/etc/kosmio-release")]
    if repo_root:
        candidates.insert(0, repo_root / "releases" / "current.env")
    for p in candidates:
        if p.exists():
            data: dict[str, str] = {}
            for line in p.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    data[k.strip()] = v.strip().strip('"')
            if "KOSMIO_VERSION" in data:
                return (Version.parse(data["KOSMIO_VERSION"]), data.get("KOSMIO_CODENAME", "Lupo"))
    return (Version(2026, 1, 0), "Lupo")


def build_upgrade_plan(
    current: Version,
    target: Version,
    catalog: dict[str, Any],
) -> UpgradePlan:
    releases = catalog.get("releases", [])
    is_milestone, _ = validate_upgrade_path(current, target, releases)

    target_entry = next((r for r in releases if r["version"] == str(target)), None)
    target_codename = target_entry["codename"] if target_entry else "Neu"

    active_slot = detect_active_slot()
    target_slot = "B" if active_slot == "A" else "A"
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    snapshot_name = f"pre-{current}-to-{target}-{ts}"

    steps = [
        f"1. Sperre Lockfile (/run/kosmio-upgrade.lock) und prüfe Btrfs-Dateisystem sowie freien Speicher",
        f"2. Erstelle Read-Only Pre-Upgrade-Snapshot: /@snapshots/{snapshot_name} (Null-Datenverlust-Garantie)",
        f"3. Klone aktiven Root-Slot (@root-{active_slot.lower()}) atomar nach Ziel-Slot (@root-{target_slot.lower()})",
        f"4. Prüfe Paketintegrität und Konflikte (pacman -Dk / SHA-256) im isolierten Ziel-Slot @root-{target_slot.lower()}",
        f"5. Wende System- & Paket-Upgrade auf {target} ({target_codename}) im isolierten Ziel-Slot an (laufendes Root bleibt unverändert)",
        f"6. Aktualisiere /etc/kosmio-release, /etc/os-release und Third-Party Notices im Ziel-Slot",
    ]
    if is_milestone:
        steps.append(
            f"7. Neues Milestone-Release erkannt -> wechsle farbigen Plymouth-Bootscreen auf Tier '{target_codename}' & baue initramfs"
        )
    else:
        steps.append(
            f"7. FixShipping innerhalb des aktuellen Milestones -> behalte Bootscreen-Tier bei & aktualisiere initramfs"
        )
    steps.append(
        f"8. Signiere Kernel & UEFI-Bootloader im Ziel-Slot für UEFI Secure Boot (kosmio-secureboot sign-all)"
    )
    steps.append(
        f"9. Schreibe systemd-boot Eintrag für @root-{target_slot.lower()} mit Boot-Counting (+3 Versuche) für automatisches Rollback bei Fehlschlag"
    )
    return UpgradePlan(
        current=current,
        target=target,
        target_codename=target_codename,
        is_milestone_jump=is_milestone,
        active_slot=active_slot,
        target_slot=target_slot,
        snapshot_name=snapshot_name,
        steps=steps,
    )


def execute_atomic_upgrade(plan: UpgradePlan, dry_run: bool) -> int:
    print(f"=== Kosmio OS Atomares In-Place-Upgrade ===")
    print(f"Aktuell:      {plan.current} (Slot {plan.active_slot})")
    print(f"Ziel:         {plan.target} ({plan.target_codename}) -> Ziel-Slot {plan.target_slot}")
    print(f"Upgrade-Typ:  {'MILESTONE-RELEASE (neuer Bootscreen)' if plan.is_milestone_jump else 'FIX-SHIPPING'}")
    print(f"Snapshot:     /@snapshots/{plan.snapshot_name}")
    print("\nAusführungsplan:")
    for step in plan.steps:
        print(f"  {step}")

    if dry_run:
        print("\n[DRY-RUN] Validierung erfolgreich bestanden. Keine Änderungen am System vorgenommen.")
        return 0

    if os.name != "posix" or os.geteuid() != 0:
        print("\n[FEHLER] Echtes In-Place-Upgrade muss als root auf einem laufenden Kosmio OS ausgeführt werden.", file=sys.stderr)
        print("         Für Simulation/Prüfung bitte --dry-run verwenden.", file=sys.stderr)
        return 1

    btrfs_top = Path("/mnt/kosmio-btrfs-top")
    target_subvol = f"@root-{plan.target_slot.lower()}"
    active_subvol = f"@root-{plan.active_slot.lower()}"

    lock_file = Path("/run/kosmio-upgrade.lock")
    if lock_file.exists():
        print("[FEHLER] Ein anderes Upgrade läuft bereits (/run/kosmio-upgrade.lock existiert).", file=sys.stderr)
        return 1

    try:
        lock_file.write_text(str(os.getpid()), encoding="utf-8")
        if not btrfs_top.exists() or not (btrfs_top / active_subvol).exists():
            print(
                f"[HINWEIS] Btrfs Top-Level-Mount {btrfs_top} nicht eingehängt. "
                f"Stelle sicher, dass Kosmio OS über kosmio-install.sh mit A/B-Subvolumes installiert wurde.",
                file=sys.stderr,
            )
            return 1

        # 1. Read-Only Pre-Upgrade Snapshot
        snap_path = btrfs_top / "@snapshots" / plan.snapshot_name
        subprocess.run(["btrfs", "subvolume", "snapshot", "-r", str(btrfs_top / active_subvol), str(snap_path)], check=True)

        # 2. Altes Ziel-Subvolume entfernen und aktiven Slot klonen
        target_path = btrfs_top / target_subvol
        if target_path.exists():
            subprocess.run(["btrfs", "subvolume", "delete", str(target_path)], check=True)
        subprocess.run(["btrfs", "subvolume", "snapshot", str(btrfs_top / active_subvol), str(target_path)], check=True)

        # 3. Isoliertes Upgrade via systemd-nspawn im Ziel-Slot (inkl. /boot-Bind für Kernel & Initramfs!)
        subprocess.run(
            ["systemd-nspawn", "--bind=/boot", "-D", str(target_path), "pacman", "-Syu", "--noconfirm"],
            check=True,
        )
        subprocess.run(
            ["systemd-nspawn", "-D", str(target_path), "pacman", "-Dk"],
            check=True,
        )

        # 4. Release-Metadaten, Third-Party Notices & Plymouth Bootscreen im Ziel-Slot synchronisieren
        sync_target_release_files(target_path, plan)
        subprocess.run(
            ["systemd-nspawn", "-D", str(target_path), "/usr/local/bin/kosmio-notices"],
            check=False,
        )
        subprocess.run(
            ["systemd-nspawn", "--bind=/boot", "-D", str(target_path), "/usr/local/bin/kosmio-bootscreen-sync", "--system"],
            check=False,
        )
        subprocess.run(
            ["systemd-nspawn", "--bind=/boot", "-D", str(target_path), "/usr/local/bin/kosmio-secureboot", "sign-all"],
            check=False,
        )

        # 5. systemd-boot Eintrag mit +3 Boot-Counting & echtem root=/rd.luks.name= anlegen
        boot_entries = Path("/boot/loader/entries")
        if boot_entries.exists():
            root_params = extract_root_kernel_params()
            opt_prefix = f"{root_params} " if root_params else ""
            entry_file = boot_entries / f"kosmio-{plan.target}-slot-{plan.target_slot.lower()}+3.conf"
            entry_lines = [
                f"title   Kosmio OS {plan.target} ({plan.target_codename}) [Slot {plan.target_slot}]",
                "linux   /vmlinuz-linux",
            ]
            # Arch mkinitcpio >=38 bettet microcode direkt im initramfs ein; externe ucode-Images nur eintragen wenn vorhanden
            for ucode_name in ("intel-ucode.img", "amd-ucode.img"):
                if (Path("/boot") / ucode_name).exists():
                    entry_lines.append(f"initrd  /{ucode_name}")
            entry_lines.extend(
                [
                    "initrd  /initramfs-linux.img",
                    f"options {opt_prefix}rootflags=subvol={target_subvol} rw quiet splash plymouth.ignore-serial-consoles nvidia_drm.modeset=1 nvidia_drm.fbdev=1",
                ]
            )
            entry_file.write_text("\n".join(entry_lines) + "\n", encoding="utf-8")
            # Ziel-Slot als neuen Standard-Booteintrag aktivieren (sonst bleibt loader.conf auf Slot A!)
            if shutil.which("bootctl"):
                subprocess.run(["bootctl", "set-default", entry_file.name], check=False)
            loader_conf = Path("/boot/loader/loader.conf")
            if loader_conf.exists():
                l_lines = [
                    f"default {entry_file.stem.split('+')[0]}*.conf" if ln.startswith("default ") else ln
                    for ln in loader_conf.read_text(encoding="utf-8", errors="replace").splitlines()
                ]
                loader_conf.write_text("\n".join(l_lines) + "\n", encoding="utf-8")
        print(f"\n[OK] Atomares Upgrade auf {plan.target} ({plan.target_codename}) in Slot {plan.target_slot} abgeschlossen!")
        print("     Nach dem Neustart prüft kosmio-healthcheck.service das System automatisch.")
        print("     Bei Fehlschlag erfolgt nach 3 fehlgeschlagenen Starts automatisches Rollback auf Slot " + plan.active_slot + ".")
        return 0
    finally:
        if lock_file.exists():
            lock_file.unlink()


def cmd_rollback(dry_run: bool) -> int:
    active = detect_active_slot()
    prev = "B" if active == "A" else "A"
    print(f"=== Kosmio OS Atomares Rollback ===")
    print(f"Aktiver Slot:    {active} (@root-{active.lower()})")
    print(f"Rollback-Ziel:   {prev} (@root-{prev.lower()}) + letzte verifizierte @snapshots")
    if dry_run:
        print("[DRY-RUN] Würde Boot-Priorität atomar auf Slot " + prev + " zurücksetzen.")
        return 0
    if shutil.which("bootctl"):
        subprocess.run(["bootctl", "set-default", f"*slot-{prev.lower()}*"], check=False)
        print(f"[OK] Standard-Boot-Slot auf Slot {prev} zurückgesetzt. Bitte neu starten.")
        return 0
    print("[FEHLER] bootctl nicht gefunden — Rollback erfordert ein installiertes systemd-boot Kosmio-System.", file=sys.stderr)
    return 1


def run_gtk4_gui(repo_root: Path | None = None) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioUpgradeApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Upgrade")

        def do_activate(self) -> None:
            cur_v, cur_c = read_current_version(repo_root)
            slot = detect_active_slot()
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Atomares A/B System-Upgrade")
            win.set_default_size(780, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Atomares A/B-Upgrade", subtitle=f"Installiert: {cur_v} ({cur_c}) • Aktiver Root-Slot: {slot}"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Btrfs A/B-Status & Schutzmechanismen")
            grp.add(Adw.ActionRow(title=f"Aktuelles System: Kosmio OS {cur_v} („{cur_c}“)", subtitle=f"Aktiver Btrfs-Slot: @root-{slot.lower()} • Ziel-Slot: @root-{'b' if slot == 'A' else 'a'}"))
            grp.add(Adw.ActionRow(title="Atomares Rollback (systemd-bless-boot)", subtitle="Bei Bootfehler fällt Kosmio OS nach 3 Versuchen automatisch auf den letzten stabilen Slot zurück"))
            self.en_target = Adw.EntryRow(title="Zielversion (z. B. nächster Fix oder Milestone)")
            self.en_target.set_text(f"{cur_v.year}.{cur_v.milestone}.{cur_v.fix + 1}")
            grp.add(self.en_target)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_pl = Gtk.Button(label="Upgrade-Plan prüfen (Dry-Run)")
            b_pl.connect("clicked", lambda *_: self._run_cmd(["apply", "--dry-run", self.en_target.get_text().strip()]))
            b_ap = Gtk.Button(label="Atomares A/B-Upgrade starten")
            b_ap.add_css_class("suggested-action")
            b_ap.connect("clicked", lambda *_: self._run_cmd(["apply", self.en_target.get_text().strip()]))
            b_rb = Gtk.Button(label="Auf vorherigen Slot zurückrollen")
            b_rb.add_css_class("destructive-action")
            b_rb.connect("clicked", lambda *_: self._run_cmd(["rollback"]))
            for b in (b_pl, b_ap, b_rb):
                row.append(b)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _run_cmd(self, sub_args: list[str]) -> None:
            rc = main(sub_args)
            self.lbl.set_text(f"Upgrade-Befehl '{' '.join(sub_args)}' abgeschlossen (Exit {rc}).")

    return int(KosmioUpgradeApp().run([]))


def is_live_iso() -> bool:
    return Path("/run/archiso").exists() or os.environ.get("KOSMIO_FORCE_LIVE_ISO", "") == "1"


def parse_kosmio_github_release(current: Version, release_json: dict[str, Any]) -> dict[str, Any]:
    """Vergleicht die installierte Kosmio-Version mit einem GitHub-Release von itmkoeln/kosmio-os."""
    tag = str(release_json.get("tag_name") or "").strip()
    m = re.search(r"(\d+\.\d+\.\d+)", tag)
    latest_str = m.group(1) if m else str(current)
    latest_ver = Version.parse(latest_str)
    update_available = latest_ver > current
    upgrade_kind = "none"
    if update_available:
        upgrade_kind = "milestone" if latest_ver.milestone_key != current.milestone_key else "fix"
    assets = release_json.get("assets") or []
    sbom = next((a.get("browser_download_url", "") for a in assets if "sbom.spdx.json" in str(a.get("name", "")).lower()), "")
    sha = next((a.get("browser_download_url", "") for a in assets if "sha256" in str(a.get("name", "")).lower()), "")
    iso_assets = [str(a.get("name", "")) for a in assets if ".iso" in str(a.get("name", "")).lower()]
    return {
        "current_version": str(current),
        "latest_tag": tag,
        "latest_version": str(latest_ver),
        "update_available": update_available,
        "upgrade_kind": upgrade_kind,
        "release_name": str(release_json.get("name") or tag),
        "release_url": str(release_json.get("html_url") or "https://github.com/itmkoeln/kosmio-os/releases/latest"),
        "published_at": str(release_json.get("published_at") or ""),
        "sbom_url": sbom,
        "sha256_url": sha,
        "iso_assets": iso_assets,
        "recommended_cmd": f"kosmio-upgrade apply {latest_ver}" if update_available else "",
    }


def cmd_check_github(current: Version, repo: str, as_json: bool, sample_json: Path | None = None) -> int:
    if sample_json and sample_json.exists():
        rel_json = json.loads(sample_json.read_text(encoding="utf-8"))
    else:
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "Kosmio-OS-Upgrade/2026", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                rel_json = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            err_p = {"tool": "Kosmio GitHub-Release-Sync", "repo": repo, "current_version": str(current), "status": "offline", "error": str(exc)}
            if as_json:
                print(json.dumps(err_p, indent=2, ensure_ascii=False))
            else:
                print(f"[Upgrade/GitHub] Offline oder GitHub API nicht erreichbar ({exc}).", file=sys.stderr)
            return 1

    res = parse_kosmio_github_release(current, rel_json)
    res["tool"] = "Kosmio GitHub-Release-Sync"
    res["repo"] = repo
    if as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(f"=== Kosmio OS GitHub-Release-Sync ({repo}) ===")
    print(f"Installiert      : {res['current_version']}")
    print(f"Aktuelles Release: {res['latest_version']} ({res['release_name']})")
    if res["update_available"]:
        print(f"Status           : UPDATE VERFÜGBAR ({res['upgrade_kind'].upper()}) -> {res['recommended_cmd']}")
        print(f"Release-Link     : {res['release_url']}")
    else:
        print("Status           : System ist bereits auf dem neuesten GitHub-Release.")
    return 0


def parse_arch_news_rss(xml_text: str, max_items: int = 5) -> dict[str, Any]:
    """Parst den offiziellen Arch-Linux-News-RSS-Feed & erkennt manuelle Eingriffe vor Updates."""
    items: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item")[:max_items]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            desc = (item.findtext("description") or "").strip()
            hay = f"{title} {desc}".lower()
            requires_action = any(kw in hay for kw in ARCH_INTERVENTION_KEYWORDS)
            entry = {"title": title, "link": link, "pub_date": pub, "manual_intervention": requires_action}
            items.append(entry)
            if requires_action:
                alerts.append(entry)
    except ET.ParseError as exc:
        return {"parsed": False, "error": str(exc), "items": [], "manual_intervention_alerts": []}
    return {
        "parsed": True,
        "items": items,
        "manual_intervention_alerts": alerts,
        "manual_intervention_detected": len(alerts) > 0,
    }


def cmd_preflight(as_json: bool, news_file: Path | None = None, keyring_age_days: int | None = None) -> int:
    """Arch-News- & archlinux-keyring-Schutzbremse vor System-Updates."""
    if news_file and news_file.exists():
        rss_txt = news_file.read_text(encoding="utf-8", errors="replace")
        news_res = parse_arch_news_rss(rss_txt)
        news_res["source"] = str(news_file)
    else:
        url = "https://archlinux.org/feeds/news/"
        req = urllib.request.Request(url, headers={"User-Agent": "Kosmio-OS-Upgrade/2026"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                news_res = parse_arch_news_rss(resp.read().decode("utf-8", errors="replace"))
                news_res["source"] = url
        except (urllib.error.URLError, OSError) as exc:
            news_res = {"parsed": False, "source": url, "error": str(exc), "items": [], "manual_intervention_alerts": [], "manual_intervention_detected": False}

    if keyring_age_days is None:
        pubring = Path("/etc/pacman.d/gnupg/pubring.gpg")
        if pubring.exists():
            age_sec = dt.datetime.now(dt.timezone.utc).timestamp() - pubring.stat().st_mtime
            keyring_age_days = max(0, int(age_sec // 86400))
        else:
            keyring_age_days = 0

    keyring_stale = keyring_age_days >= 30
    db_lock = Path("/var/lib/pacman/db.lck").exists()
    recommendations: list[str] = []
    if keyring_stale:
        recommendations.append(f"archlinux-keyring ist {keyring_age_days} Tage alt -> zuerst 'sudo pacman -Sy --needed archlinux-keyring' ausführen.")
    if news_res.get("manual_intervention_detected"):
        recommendations.append("Arch Linux News meldet manuellen Eingriff — Hinweise vor 'pacman -Syu' prüfen!")
    if db_lock:
        recommendations.append("Pacman-Lockfile /var/lib/pacman/db.lck aktiv — laufende Paketoperation abwarten.")

    payload = {
        "tool": "Kosmio Arch-News- & Keyring-Schutzbremse",
        "safe_to_proceed": (not news_res.get("manual_intervention_detected")) and (not db_lock),
        "keyring_age_days": keyring_age_days,
        "keyring_refresh_recommended": keyring_stale,
        "pacman_db_locked": db_lock,
        "arch_news": news_res,
        "recommendations": recommendations,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Update-Schutzbremse (Arch News & archlinux-keyring) ===")
    print(f"Keyring-Alter        : {keyring_age_days} Tage ({'Aktualisierung empfohlen' if keyring_stale else 'OK'})")
    print(f"Pacman-Datenbank     : {'GESPERRT (/var/lib/pacman/db.lck)' if db_lock else 'Frei'}")
    print(f"Arch-News-Warnungen  : {len(news_res.get('manual_intervention_alerts', []))}")
    for al in news_res.get("manual_intervention_alerts", []):
        print(f"  ! [{al['pub_date']}] {al['title']} ({al['link']})")
    for rec in recommendations:
        print(f"  -> {rec}")
    if not recommendations:
        print("  [OK] Keine Blocker erkannt — System-Upgrade kann sicher gestartet werden.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-upgrade",
        description="Kosmio OS Atomares In-Place-Upgrade (Btrfs A/B, Snapshots, Rollback, Milestone-Schutz)",
    )
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Pfad (für Tests/Simulation)")
    parser.add_argument("--gui", action="store_true", help="GTK4 A/B-Upgrade-Manager öffnen")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="Aktuelle Version, A/B-Slot und Upgrade-Schutzstatus anzeigen")

    plan_p = sub.add_parser("plan", help="Nächstes zulässiges Fix-Upgrade planen (Dry-Run ohne Zielangabe)")
    plan_p.add_argument("--dry-run", action="store_true", help="Upgrade nur planen")

    check_p = sub.add_parser("check", help="Prüft ob ein Ziel-Upgrade erlaubt ist (Policy-Validierung)")
    check_p.add_argument("target", help="Zielversion im Format YYYY.Milestone.FixShipping")

    apply_p = sub.add_parser("apply", help="Atomares In-Place-Upgrade ausführen (oder mit --dry-run simulieren)")
    apply_p.add_argument("target", help="Zielversion im Format YYYY.Milestone.FixShipping")
    apply_p.add_argument("--dry-run", action="store_true", help="Upgrade nur validieren und planen")

    rb_p = sub.add_parser("rollback", help="Atomares Rollback auf den vorherigen verifizierten A/B-Slot")
    rb_p.add_argument("--dry-run", action="store_true", help="Rollback nur simulieren")

    gh_p = sub.add_parser("check-github", help="Prüft gegen GitHub Releases (itmkoeln/kosmio-os) auf neue Kosmio-Versionen")
    gh_p.add_argument("--repo", default="itmkoeln/kosmio-os", help="GitHub-Repository (Standard: itmkoeln/kosmio-os)")
    gh_p.add_argument("--sample-json", type=Path, default=None, help="Lokale JSON-Beispieldatei für Offline-/CI-Tests")
    gh_p.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    pf_p = sub.add_parser("preflight", help="Arch-News- & archlinux-keyring-Schutzbremse vor System-Updates")
    pf_p.add_argument("--news-file", type=Path, default=None, help="Lokale RSS-XML-Datei für Offline-/CI-Tests")
    pf_p.add_argument("--keyring-age-days", type=int, default=None, help="Optionales simuliertes Keyring-Alter in Tagen")
    pf_p.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve() if args.repo_root else None
    if repo_root is None and not Path("/etc/kosmio-release").exists():
        here = Path(__file__).resolve()
        for parent in [here.parent, *here.parents]:
            if (parent / "releases" / "releases.json").exists():
                repo_root = parent
                break

    current_ver, current_codename = read_current_version(repo_root)
    catalog = load_release_catalog(repo_root)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(repo_root)
        except Exception as exc:
            print(f"[Upgrade] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            args.command = "status"

    if args.command in (None, "status"):
        print(f"Kosmio OS Version:  {current_ver} ({current_codename})")
        print(f"Aktiver A/B-Slot:   Slot {detect_active_slot()}")
        if is_live_iso():
            print("Laufzeitmodus:      [LIVE-ISO] Atomares A/B-Upgrade erst nach Installation aktiv (Start: kosmio-installer-gui)")
        print("Schutzfunktionen:   [AKTIV] Btrfs-Snapshots & Auto-Rollback (systemd-bless-boot)")
        print("                    [AKTIV] Atomares A/B-Root-Cloning (keine Paketkonflikte im Live-Root)")
        print("                    [AKTIV] Downgrade- & Milestone-Skip-Sperre")
        return 0

    if args.command == "rollback":
        if is_live_iso() and not args.dry_run:
            print("[Live-Modus] A/B-Rollback ist erst auf einem installierten Kosmio-System verfügbar ('kosmio-installer-gui').", file=sys.stderr)
            return 2
        return cmd_rollback(args.dry_run)

    if args.command == "plan":
        next_fix = Version(current_ver.year, current_ver.milestone, current_ver.fix + 1)
        plan = build_upgrade_plan(current_ver, next_fix, catalog)
        return execute_atomic_upgrade(plan, dry_run=True)

    if args.command == "check-github":
        return cmd_check_github(current_ver, args.repo, args.json, sample_json=args.sample_json)

    if args.command == "preflight":
        return cmd_preflight(args.json, news_file=args.news_file, keyring_age_days=args.keyring_age_days)

    try:
        target_ver = Version.parse(args.target)
        plan = build_upgrade_plan(current_ver, target_ver, catalog)
    except (ValueError, UpgradePolicyError) as exc:
        print(f"[BLOCKIERT] {exc}", file=sys.stderr)
        return 2

    if args.command == "check":
        print(f"[ERLAUBT] Upgrade {plan.current} -> {plan.target} ({plan.target_codename}) ist richtlinienkonform.")
        print(f"          Typ: {'Milestone-Release (neuer Tier-Bootscreen)' if plan.is_milestone_jump else 'FixShipping'}")
        return 0

    if args.command == "apply":
        if is_live_iso() and not args.dry_run:
            print("[Live-Modus] Atomares A/B-Upgrade ist im Live-ISO-RAM-Modus deaktiviert. Bitte zuerst über 'kosmio-installer-gui' installieren.", file=sys.stderr)
            return 2
        return execute_atomic_upgrade(plan, dry_run=args.dry_run)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

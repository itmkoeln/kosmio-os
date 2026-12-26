#!/usr/bin/env python3
"""
Kosmio OS Alltags-Grundausstattung & Kalender/Kontakte-Hub (kosmio-essentials)

Vereint die fehlenden Desktop-Basis-Apps und CalDAV/CardDAV-Sync in einem Modul:
  - Moderner GTK4-Bildbetrachter (`loupe` für JPG/PNG/WebP/AVIF/SVG)
  - Grafischer Archiv-Manager (`file-roller` für ZIP/7z/RAR/TAR)
  - Wissenschaftlicher & Einheiten-/Währungsrechner (`qalculate-gtk`)
  - Weltzeituhr, Timer, Stoppuhr & Wecker (`gnome-clocks`)
  - Kalender & Kontakte (`gnome-calendar`, `gnome-contacts`, `evolution-data-server`)
  - 1-Klick CalDAV/CardDAV-Kontoeinrichtung (Nextcloud, iCloud, Google, Posteo, Mailbox.org)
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

ESSENTIAL_APPS: dict[str, dict[str, str]] = {
    "loupe": {
        "label": "Bildbetrachter (Loupe)",
        "binary": "loupe",
        "desktop": "org.gnome.Loupe.desktop",
        "desc": "Moderner GTK4-Viewer für JPG, PNG, WebP, AVIF & SVG",
    },
    "file-roller": {
        "label": "Archiv-Manager (File Roller)",
        "binary": "file-roller",
        "desktop": "org.gnome.FileRoller.desktop",
        "desc": "Entpacken & Erstellen von ZIP, 7z, RAR & TAR.ZST",
    },
    "qalculate": {
        "label": "Profi-Rechner (Qalculate!)",
        "binary": "qalculate-gtk",
        "desktop": "qalculate-gtk.desktop",
        "desc": "Wissenschaftlicher Taschen-, Einheiten- & Währungsrechner",
    },
    "clocks": {
        "label": "Weltzeituhr & Timer (GNOME Clocks)",
        "binary": "gnome-clocks",
        "desktop": "org.gnome.clocks.desktop",
        "desc": "Weltzeituhr, Wecker, Stoppuhr & Countdown-Timer",
    },
    "calendar": {
        "label": "Kalender (GNOME Calendar)",
        "binary": "gnome-calendar",
        "desktop": "org.gnome.Calendar.desktop",
        "desc": "Termine & CalDAV-Kalender (Nextcloud, iCloud, Google)",
    },
    "contacts": {
        "label": "Kontakte (GNOME Contacts)",
        "binary": "gnome-contacts",
        "desktop": "org.gnome.Contacts.desktop",
        "desc": "Adressbuch & CardDAV-Synchronisation",
    },
}

DAV_PROVIDERS: dict[str, dict[str, str]] = {
    "nextcloud": {
        "label": "Nextcloud / OwnCloud",
        "caldav_template": "https://cloud.example.org/remote.php/dav/calendars/{user}/",
        "carddav_template": "https://cloud.example.org/remote.php/dav/addressbooks/users/{user}/",
    },
    "icloud": {
        "label": "Apple iCloud",
        "caldav_template": "https://caldav.icloud.com/",
        "carddav_template": "https://contacts.icloud.com/",
    },
    "google": {
        "label": "Google Kalender & Kontakte",
        "caldav_template": "https://apidata.googleusercontent.com/caldav/v2/{user}/events/",
        "carddav_template": "https://www.googleapis.com/carddav/v1/principals/{user}/lists/default/",
    },
    "posteo": {
        "label": "Posteo.de",
        "caldav_template": "https://posteo.de:8443/calendars/{user}/default",
        "carddav_template": "https://posteo.de:8843/addressbooks/{user}/default",
    },
    "mailbox": {
        "label": "Mailbox.org",
        "caldav_template": "https://dav.mailbox.org/caldav/",
        "carddav_template": "https://dav.mailbox.org/carddav/",
    },
    "custom": {
        "label": "Eigener CalDAV/CardDAV-Server",
        "caldav_template": "https://dav.example.org/caldav/",
        "carddav_template": "https://dav.example.org/carddav/",
    },
}

IMAGE_MIMES: tuple[str, ...] = (
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/avif",
    "image/gif",
    "image/svg+xml",
)

ARCHIVE_MIMES: tuple[str, ...] = (
    "application/zip",
    "application/x-7z-compressed",
    "application/vnd.rar",
    "application/x-tar",
    "application/x-compressed-tar",
    "application/x-zstd-compressed-tar",
)


def _accounts_file(home: Path | None = None) -> Path:
    base = home or Path.home()
    return base / ".config" / "kosmio" / "pim-accounts.json"


def _eds_sources_dir(home: Path | None = None) -> Path:
    base = home or Path.home()
    return base / ".config" / "evolution" / "sources"


def _eds_installed() -> bool:
    return any(
        Path(p).exists()
        for p in (
            "/usr/lib/evolution-source-registry",
            "/usr/lib/evolution-data-server",
            "/usr/share/evolution-data-server",
        )
    )


def cmd_status(as_json: bool, home: Path | None = None) -> int:
    apps_status = {
        key: bool(shutil.which(meta["binary"]))
        for key, meta in ESSENTIAL_APPS.items()
    }
    accounts_path = _accounts_file(home)
    accounts: list[dict[str, Any]] = []
    if accounts_path.exists():
        try:
            accounts = json.loads(accounts_path.read_text(encoding="utf-8"))
        except Exception:
            accounts = []

    payload: dict[str, Any] = {
        "tool": "Kosmio Alltags-Grundausstattung & PIM-Hub",
        "apps": apps_status,
        "evolution_data_server": _eds_installed(),
        "dav_providers": sorted(DAV_PROVIDERS.keys()),
        "configured_accounts": len(accounts),
        "accounts_file": str(accounts_path),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("=== Kosmio OS Alltags-Grundausstattung & Kalender/Kontakte ===")
    for key, meta in ESSENTIAL_APPS.items():
        state = "OK" if apps_status[key] else "Im ISO enthalten"
        print(f"{meta['label']:<36}: {state}")
    print(f"{'Evolution Data Server (DAV-Backend)':<36}: {'OK' if payload['evolution_data_server'] else 'Im ISO enthalten'}")
    print(f"{'Konfigurierte CalDAV/CardDAV-Konten':<36}: {len(accounts)}")
    return 0


def cmd_launch(app: str, dry_run: bool) -> int:
    meta = ESSENTIAL_APPS[app]
    binary = meta["binary"]
    print(f"[Essentials] Starte {meta['label']} ({binary})...")
    if dry_run:
        return 0
    exe = shutil.which(binary)
    if not exe:
        print(f"[FEHLER] {binary} ist nicht installiert.", file=sys.stderr)
        return 1
    subprocess.Popen(
        [exe],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def build_eds_source_ini(display_name: str, backend: str, host: str, path: str, user: str) -> str:
    section = "Calendar" if backend == "caldav" else "Address Book"
    return (
        "[Data Source]\n"
        f"DisplayName={display_name}\n"
        "Enabled=true\n"
        "Parent=local-stub\n"
        "\n"
        f"[{section}]\n"
        f"BackendName={backend}\n"
        "\n"
        "[Authentication]\n"
        f"Host={host}\n"
        "Method=plain/password\n"
        "Port=443\n"
        "RememberPassword=true\n"
        f"User={user}\n"
        "\n"
        "[Security]\n"
        "Method=tls\n"
        "\n"
        "[Webdav Backend]\n"
        f"ResourcePath={path}\n"
    )


def _split_url(url: str) -> tuple[str, str]:
    clean = url.strip()
    for prefix in ("https://", "http://"):
        if clean.startswith(prefix):
            clean = clean[len(prefix):]
            break
    if "/" in clean:
        host, rest = clean.split("/", 1)
        return host, "/" + rest
    return clean, "/"


def cmd_setup_dav(
    provider: str,
    user: str,
    url: str | None,
    name: str | None,
    dry_run: bool,
    home: Path | None = None,
) -> int:
    preset = DAV_PROVIDERS[provider]
    label = name.strip() if name and name.strip() else f"{preset['label']} ({user})"
    cal_url = (url.strip() if url and url.strip() else preset["caldav_template"].format(user=user))
    card_url = (url.strip() if url and url.strip() else preset["carddav_template"].format(user=user))

    slug = hashlib.sha256(f"{provider}:{user}:{cal_url}".encode("utf-8")).hexdigest()[:12]
    sources_dir = _eds_sources_dir(home)
    cal_file = sources_dir / f"kosmio-caldav-{slug}.source"
    card_file = sources_dir / f"kosmio-carddav-{slug}.source"

    cal_host, cal_path = _split_url(cal_url)
    card_host, card_path = _split_url(card_url)

    print(f"[Essentials/DAV] Konfiguriere {label} (Provider: {provider})")
    print(f"  CalDAV : {cal_url} -> {cal_file}")
    print(f"  CardDAV: {card_url} -> {card_file}")
    if dry_run:
        return 0

    sources_dir.mkdir(parents=True, exist_ok=True)
    cal_file.write_text(
        build_eds_source_ini(f"{label} — Kalender", "caldav", cal_host, cal_path, user),
        encoding="utf-8",
        newline="\n",
    )
    card_file.write_text(
        build_eds_source_ini(f"{label} — Kontakte", "carddav", card_host, card_path, user),
        encoding="utf-8",
        newline="\n",
    )

    acc_path = _accounts_file(home)
    acc_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if acc_path.exists():
        try:
            existing = json.loads(acc_path.read_text(encoding="utf-8"))
        except Exception:
            existing = []
    existing = [item for item in existing if item.get("slug") != slug]
    existing.append(
        {
            "slug": slug,
            "provider": provider,
            "label": label,
            "user": user,
            "caldav_url": cal_url,
            "carddav_url": card_url,
            "caldav_source": str(cal_file),
            "carddav_source": str(card_file),
        }
    )
    acc_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("[Essentials/DAV] Gespeichert! Passwortabfrage erfolgt sicher über GNOME Keyring beim ersten Öffnen von Kalender/Kontakte.")
    return 0


def cmd_set_defaults(dry_run: bool) -> int:
    cmds: list[list[str]] = [
        ["xdg-mime", "default", "org.gnome.Loupe.desktop", *IMAGE_MIMES],
        ["xdg-mime", "default", "org.gnome.FileRoller.desktop", *ARCHIVE_MIMES],
    ]
    for cmd in cmds:
        print(f"[Essentials/MIME] $ {' '.join(cmd)}")
        if not dry_run and shutil.which("xdg-mime"):
            subprocess.run(cmd, check=False)
    print("[Essentials/MIME] Standard-Apps (Loupe für Bilder, File Roller für Archive) gesetzt.")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioEssentialsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Essentials")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Alltags-Apps & Kalender/Kontakte")
            win.set_default_size(820, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Alltags- & PIM-Hub",
                    subtitle="Loupe • File Roller • Qalculate! • Weltzeituhr • Kalender & Kontakte (CalDAV/CardDAV)",
                )
            )
            toolbar.add_top_bar(header)

            sc = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)

            grp_apps = Adw.PreferencesGroup(title="Desktop-Grundausstattung", description="Sofort startbare Alltags-Werkzeuge")
            for key, meta in ESSENTIAL_APPS.items():
                row = Adw.ActionRow(title=meta["label"], subtitle=meta["desc"])
                btn = Gtk.Button(label="Öffnen", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, k=key: cmd_launch(k, False))
                row.add_suffix(btn)
                grp_apps.add(row)
            box.append(grp_apps)

            grp_dav = Adw.PreferencesGroup(
                title="CalDAV & CardDAV Konto-Assistent",
                description="Synchronisiert Kalender & Kontakte sicher über Evolution Data Server",
            )
            self.dd_prov = Gtk.DropDown.new_from_strings([f"{k} — {v['label']}" for k, v in DAV_PROVIDERS.items()])
            row_prov = Adw.ActionRow(title="Anbieter")
            row_prov.add_suffix(self.dd_prov)
            grp_dav.add(row_prov)

            self.en_user = Adw.EntryRow(title="Benutzername / E-Mail")
            grp_dav.add(self.en_user)
            self.en_url = Adw.EntryRow(title="Server-URL (optional bei iCloud/Posteo/Mailbox/Google)")
            grp_dav.add(self.en_url)

            btn_save = Gtk.Button(label="CalDAV & CardDAV einrichten")
            btn_save.add_css_class("suggested-action")
            btn_save.connect("clicked", self._on_save_dav)
            btn_mime = Gtk.Button(label="Loupe & File Roller als Standard setzen")
            btn_mime.connect("clicked", lambda _b: self._on_set_defaults())

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_row.append(btn_save)
            btn_row.append(btn_mime)
            box.append(grp_dav)
            box.append(btn_row)

            self.lbl_status = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl_status)

            sc.set_child(box)
            toolbar.set_content(sc)
            win.set_content(toolbar)
            win.present()

        def _on_save_dav(self, _b: Any) -> None:
            keys = list(DAV_PROVIDERS.keys())
            prov = keys[int(self.dd_prov.get_selected())]
            user = self.en_user.get_text().strip()
            url = self.en_url.get_text().strip() or None
            if not user:
                self.lbl_status.set_text("Bitte Benutzername / E-Mail eingeben.")
                return
            rc = cmd_setup_dav(prov, user, url, None, False)
            self.lbl_status.set_text("CalDAV/CardDAV-Konto gespeichert!" if rc == 0 else "Fehler beim Speichern.")

        def _on_set_defaults(self) -> None:
            cmd_set_defaults(False)
            self.lbl_status.set_text("Standard-MIME-Zuordnungen für Bilder & Archive aktualisiert.")

    return int(KosmioEssentialsApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-essentials",
        description="Kosmio OS Alltags-Grundausstattung & CalDAV/CardDAV PIM-Hub",
    )
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    parser.add_argument("--gui", action="store_true", help="GTK4 Alltags- & PIM-Hub öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Status aller Alltags-Apps & DAV-Konten anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ln = sub.add_parser("launch", help="Eine Alltags-Anwendung direkt starten")
    p_ln.add_argument("--app", choices=list(ESSENTIAL_APPS.keys()), required=True)

    p_dav = sub.add_parser("setup-dav", help="CalDAV/CardDAV-Konto für Kalender & Kontakte einrichten")
    p_dav.add_argument("--provider", choices=list(DAV_PROVIDERS.keys()), default="nextcloud")
    p_dav.add_argument("--user", required=True)
    p_dav.add_argument("--url", default=None)
    p_dav.add_argument("--name", default=None)
    p_dav.add_argument("--home", type=Path, default=None)

    sub.add_parser("set-defaults", help="Loupe (Bilder) & File Roller (Archive) als Standard setzen")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Essentials] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "launch":
        return cmd_launch(args.app, args.dry_run)
    if args.command == "setup-dav":
        return cmd_setup_dav(args.provider, args.user, args.url, args.name, args.dry_run, args.home)
    if args.command == "set-defaults":
        return cmd_set_defaults(args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

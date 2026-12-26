#!/usr/bin/env python3
"""
Kosmio OS AppImage-Integrator & Startmenü-Editor (kosmio-menuedit)
Copyright © 2026 Thomas Müller (itm)

Vervollständigt das Kosmio App-Ökosystem neben Pacman, Flatpak, Snap, .deb & .rpm:
  - 1-Klick .AppImage-Integration nach ~/Applications/ inkl. chmod +x & COSMIC-Startmenü-Eintrag
  - Sauberes Entfernen integrierter AppImages
  - Grafischer COSMIC-Startmenü-Editor: eigene Starter (inkl. Umgebungsvariablen) erstellen
  - Bestehende System-Menüeinträge sauber per User-Override (NoDisplay=true) ausblenden
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def default_apps_home() -> Path:
    return Path.home() / "Applications"


def default_user_desktop_dir() -> Path:
    return Path.home() / ".local" / "share" / "applications"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "custom-app"


def parse_desktop(path: Path) -> dict[str, Any]:
    data: dict[str, str] = {}
    in_entry = False
    try:
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("["):
                in_entry = s == "[Desktop Entry]"
                continue
            if in_entry and "=" in s:
                k, v = s.split("=", 1)
                data[k.strip()] = v.strip()
    except OSError:
        pass
    return {
        "file": path.name,
        "path": str(path),
        "name": data.get("Name", path.stem),
        "exec": data.get("Exec", ""),
        "icon": data.get("Icon", "application-x-executable"),
        "categories": data.get("Categories", "Utility;"),
        "hidden": data.get("NoDisplay", "false").lower() == "true",
        "is_appimage": data.get("X-Kosmio-AppImage", "false").lower() == "true",
        "appimage_path": data.get("X-Kosmio-AppImage-Path", ""),
    }


def collect_status(apps_home: Path, desktop_dir: Path) -> dict[str, Any]:
    entries = [parse_desktop(p) for p in sorted(desktop_dir.glob("*.desktop"))] if desktop_dir.exists() else []
    appimages = [e for e in entries if e["is_appimage"]]
    hidden = [e for e in entries if e["hidden"]]
    custom = [e for e in entries if not e["is_appimage"] and not e["hidden"]]
    return {
        "tool": "Kosmio AppImage-Integrator & Startmenü-Editor",
        "apps_home": str(apps_home),
        "desktop_dir": str(desktop_dir),
        "appimage_count": len(appimages),
        "custom_entries_count": len(custom),
        "hidden_overrides_count": len(hidden),
        "appimages": appimages,
        "custom_entries": custom,
        "hidden_overrides": hidden,
    }


def _refresh_desktop_db(desktop_dir: Path) -> None:
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(desktop_dir)], capture_output=True, check=False)


def cmd_integrate_appimage(src_file: Path, name: str, category: str, icon: str, apps_home: Path, desktop_dir: Path, dry_run: bool) -> int:
    if not src_file.exists():
        print(f"[FEHLER] AppImage nicht gefunden: {src_file}", file=sys.stderr)
        return 1
    display_name = name.strip() or re.sub(r"[-_]?(\d+\.\d+.*)?\.appimage$", "", src_file.name, flags=re.IGNORECASE).replace("-", " ").replace("_", " ").strip() or src_file.stem
    slug = slugify(display_name)
    dst_app = apps_home / f"{slug}.AppImage"
    dst_desk = desktop_dir / f"kosmio-appimage-{slug}.desktop"
    cat = category if category.endswith(";") else f"{category};"

    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={display_name}\n"
        f"Comment=Integriertes AppImage ({src_file.name})\n"
        f"Exec={shlex.quote(str(dst_app))} %U\n"
        f"TryExec={dst_app}\n"
        f"Icon={icon or 'application-x-executable'}\n"
        f"Categories={cat}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        "X-Kosmio-AppImage=true\n"
        f"X-Kosmio-AppImage-Path={dst_app}\n"
    )
    print(f"[MenuEdit/AppImage] Integriere '{display_name}': {src_file} -> {dst_app} & {dst_desk}")
    if dry_run:
        return 0
    apps_home.mkdir(parents=True, exist_ok=True)
    desktop_dir.mkdir(parents=True, exist_ok=True)
    if src_file.resolve() != dst_app.resolve():
        shutil.copy2(src_file, dst_app)
    if os.name == "posix":
        os.chmod(dst_app, 0o755)
    dst_desk.write_text(desktop_content, encoding="utf-8", newline="\n")
    _refresh_desktop_db(desktop_dir)
    return 0


def cmd_remove_appimage(slug: str, apps_home: Path, desktop_dir: Path, dry_run: bool) -> int:
    clean = slugify(slug)
    dst_app = apps_home / f"{clean}.AppImage"
    dst_desk = desktop_dir / f"kosmio-appimage-{clean}.desktop"
    print(f"[MenuEdit/AppImage] Entferne AppImage '{clean}' ({dst_app}, {dst_desk})")
    if dry_run:
        return 0
    dst_app.unlink(missing_ok=True)
    dst_desk.unlink(missing_ok=True)
    _refresh_desktop_db(desktop_dir)
    return 0


def cmd_create_entry(name: str, exec_cmd: str, icon: str, categories: str, envs: list[str], terminal: bool, desktop_dir: Path, dry_run: bool) -> int:
    slug = slugify(name)
    dst_desk = desktop_dir / f"kosmio-custom-{slug}.desktop"
    full_exec = f"env {' '.join(envs)} {exec_cmd}" if envs else exec_cmd
    cat = categories if categories.endswith(";") else f"{categories};"
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={name}\n"
        f"Exec={full_exec}\n"
        f"Icon={icon or 'application-x-executable'}\n"
        f"Categories={cat}\n"
        f"Terminal={'true' if terminal else 'false'}\n"
        "StartupNotify=true\n"
    )
    print(f"[MenuEdit] Erstelle Startmenü-Starter: {dst_desk}")
    if dry_run:
        return 0
    desktop_dir.mkdir(parents=True, exist_ok=True)
    dst_desk.write_text(content, encoding="utf-8", newline="\n")
    _refresh_desktop_db(desktop_dir)
    return 0


def cmd_set_visibility(desktop_name: str, hidden: bool, desktop_dir: Path, system_apps_dir: Path, dry_run: bool) -> int:
    fname = desktop_name if desktop_name.endswith(".desktop") else f"{desktop_name}.desktop"
    user_file = desktop_dir / fname
    sys_file = system_apps_dir / fname
    src = user_file if user_file.exists() else (sys_file if sys_file.exists() else None)
    if src is not None:
        lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        lines = ["[Desktop Entry]", "Type=Application", f"Name={Path(fname).stem}"]
    out: list[str] = []
    replaced = False
    for ln in lines:
        if ln.startswith("NoDisplay="):
            out.append(f"NoDisplay={'true' if hidden else 'false'}")
            replaced = True
        else:
            out.append(ln)
    if not replaced:
        out.append(f"NoDisplay={'true' if hidden else 'false'}")
    print(f"[MenuEdit] Setze Sichtbarkeit für {fname}: NoDisplay={'true' if hidden else 'false'} -> {user_file}")
    if dry_run:
        return 0
    desktop_dir.mkdir(parents=True, exist_ok=True)
    user_file.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    _refresh_desktop_db(desktop_dir)
    return 0


def cmd_status(apps_home: Path, desktop_dir: Path, as_json: bool) -> int:
    st = collect_status(apps_home, desktop_dir)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS AppImage-Integrator & Startmenü-Editor ===")
    print(f"Integrierte AppImages  : {st['appimage_count']} ({apps_home})")
    for a in st["appimages"]:
        print(f"  - {a['name']} -> {a['appimage_path']}")
    print(f"Eigene Startmenü-Apps  : {st['custom_entries_count']}")
    print(f"Ausgeblendete Einträge : {st['hidden_overrides_count']}")
    return 0


def run_gtk4_gui(apps_home: Path, desktop_dir: Path, system_apps_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioMenuEditApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.MenuEdit")

        def do_activate(self) -> None:
            st = collect_status(apps_home, desktop_dir)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — AppImage-Integrator & Startmenü-Editor")
            win.set_default_size(880, 650)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # Tab 1: AppImage Integrator
            p_ai = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_ai = Adw.PreferencesGroup(title="Neues .AppImage ins COSMIC-Startmenü integrieren")
            self.ent_ai_path = Adw.EntryRow(title="Pfad zur .AppImage-Datei")
            b_pick = Gtk.Button(label="Datei wählen…", valign=Gtk.Align.CENTER)
            b_pick.connect("clicked", lambda *_: self._pick_appimage(win))
            self.ent_ai_path.add_suffix(b_pick)
            self.ent_ai_name = Adw.EntryRow(title="Anzeigename im Startmenü (optional)")
            self.ent_ai_cat = Adw.EntryRow(title="Kategorie (z. B. Utility; oder Game; oder Development;)")
            self.ent_ai_cat.set_text("Utility;")
            for w in (self.ent_ai_path, self.ent_ai_name, self.ent_ai_cat):
                grp_ai.add(w)
            p_ai.append(grp_ai)

            b_int = Gtk.Button(label="AppImage nach ~/Applications/ integrieren")
            b_int.add_css_class("suggested-action")
            b_int.connect("clicked", self._on_integrate)
            p_ai.append(b_int)

            grp_list = Adw.PreferencesGroup(title=f"Bereits integrierte AppImages ({st['appimage_count']})")
            for a in st["appimages"]:
                r = Adw.ActionRow(title=a["name"], subtitle=a["appimage_path"])
                b_rm = Gtk.Button(label="Entfernen", valign=Gtk.Align.CENTER)
                b_rm.connect("clicked", lambda *_, s=slugify(a["name"]): (cmd_remove_appimage(s, apps_home, desktop_dir, False), self.lbl.set_text(f"AppImage '{s}' entfernt.")))
                r.add_suffix(b_rm)
                grp_list.add(r)
            p_ai.append(grp_list)
            sc1 = Gtk.ScrolledWindow()
            sc1.set_child(p_ai)
            stack.add_titled_with_icon(sc1, "appimages", "AppImages", "application-x-executable-symbolic")

            # Tab 2: Startmenü-Editor
            p_ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_new = Adw.PreferencesGroup(title="Neuen Startmenü-Starter anlegen")
            self.ent_name = Adw.EntryRow(title="App-Name")
            self.ent_exec = Adw.EntryRow(title="Befehl / Pfad zum Skript")
            self.ent_env = Adw.EntryRow(title="Umgebungsvariable (optional, z. B. DRI_PRIME=1)")
            self.sw_term = Adw.SwitchRow(title="Im Terminal ausführen")
            for w in (self.ent_name, self.ent_exec, self.ent_env, self.sw_term):
                grp_new.add(w)
            p_ed.append(grp_new)
            b_cr = Gtk.Button(label="Starter speichern")
            b_cr.add_css_class("suggested-action")
            b_cr.connect("clicked", self._on_create)
            p_ed.append(b_cr)

            grp_hid = Adw.PreferencesGroup(title="System-Eintrag im Startmenü aus- oder einblenden")
            self.ent_hide = Adw.EntryRow(title=".desktop-Dateiname (z. B. avahi-discover.desktop)")
            grp_hid.add(self.ent_hide)
            p_ed.append(grp_hid)
            h_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_h = Gtk.Button(label="Ausblenden (NoDisplay=true)")
            b_h.connect("clicked", lambda *_: (cmd_set_visibility(self.ent_hide.get_text().strip(), True, desktop_dir, system_apps_dir, False), self.lbl.set_text("Eintrag ausgeblendet.")))
            b_s = Gtk.Button(label="Wieder einblenden")
            b_s.connect("clicked", lambda *_: (cmd_set_visibility(self.ent_hide.get_text().strip(), False, desktop_dir, system_apps_dir, False), self.lbl.set_text("Eintrag eingeblendet.")))
            h_row.append(b_h)
            h_row.append(b_s)
            p_ed.append(h_row)
            sc2 = Gtk.ScrolledWindow()
            sc2.set_child(p_ed)
            stack.add_titled_with_icon(sc2, "menuedit", "Startmenü-Editor", "view-app-grid-symbolic")

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0, margin_start=16, margin_bottom=8)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.append(stack)
            outer.append(self.lbl)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

        def _pick_appimage(self, win: Any) -> None:
            dlg = Gtk.FileDialog(title="AppImage auswählen")

            def _done(d: Any, res: Any) -> None:
                try:
                    f = d.open_finish(res)
                    if f and f.get_path():
                        self.ent_ai_path.set_text(f.get_path())
                except Exception:
                    pass

            dlg.open(win, None, _done)

        def _on_integrate(self, *_: object) -> None:
            p = self.ent_ai_path.get_text().strip()
            if not p:
                self.lbl.set_text("Bitte eine .AppImage-Datei auswählen.")
                return
            rc = cmd_integrate_appimage(Path(p), self.ent_ai_name.get_text(), self.ent_ai_cat.get_text(), "", apps_home, desktop_dir, False)
            self.lbl.set_text(f"AppImage integriert (Exit {rc}).")

        def _on_create(self, *_: object) -> None:
            nm = self.ent_name.get_text().strip()
            ex = self.ent_exec.get_text().strip()
            if not nm or not ex:
                self.lbl.set_text("Bitte Name und Befehl angeben.")
                return
            ev = [self.ent_env.get_text().strip()] if self.ent_env.get_text().strip() else []
            rc = cmd_create_entry(nm, ex, "", "Utility;", ev, self.sw_term.get_active(), desktop_dir, False)
            self.lbl.set_text(f"Starter '{nm}' erstellt (Exit {rc}).")

    return int(KosmioMenuEditApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-menuedit", description="Kosmio OS AppImage-Integrator & Startmenü-Editor")
    parser.add_argument("--apps-home", default=str(default_apps_home()), help="Zielordner für AppImages (Standard: ~/Applications)")
    parser.add_argument("--desktop-dir", default=str(default_user_desktop_dir()), help="User-applications-Ordner")
    parser.add_argument("--system-apps-dir", default="/usr/share/applications")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Integrierte AppImages & eigene Starter anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_ai = sub.add_parser("integrate-appimage", help=".AppImage nach ~/Applications/ kopieren & ins Startmenü eintragen")
    p_ai.add_argument("--file", required=True)
    p_ai.add_argument("--name", default="")
    p_ai.add_argument("--category", default="Utility;")
    p_ai.add_argument("--icon", default="")

    p_rm = sub.add_parser("remove-appimage", help="Integriertes AppImage sauber entfernen")
    p_rm.add_argument("--slug", required=True)

    p_cr = sub.add_parser("create-entry", help="Eigenen Startmenü-Starter erstellen")
    p_cr.add_argument("--name", required=True)
    p_cr.add_argument("--exec", dest="exec_cmd", required=True)
    p_cr.add_argument("--icon", default="")
    p_cr.add_argument("--categories", default="Utility;")
    p_cr.add_argument("--env", action="append", default=[])
    p_cr.add_argument("--terminal", action="store_true")

    p_vis = sub.add_parser("set-visibility", help="Menü-Eintrag ein- oder ausblenden (User-Override)")
    p_vis.add_argument("--desktop", required=True)
    p_vis.add_argument("--hidden", choices=["on", "off"], required=True)

    args = parser.parse_args(argv)
    apps_home = Path(args.apps_home)
    desktop_dir = Path(args.desktop_dir)
    sys_apps = Path(args.system_apps_dir)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(apps_home, desktop_dir, sys_apps)
        except Exception as exc:
            print(f"[MenuEdit] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(apps_home, desktop_dir, False)

    if args.command in (None, "status"):
        return cmd_status(apps_home, desktop_dir, getattr(args, "json", False))
    if args.command == "integrate-appimage":
        return cmd_integrate_appimage(Path(args.file), args.name, args.category, args.icon, apps_home, desktop_dir, args.dry_run)
    if args.command == "remove-appimage":
        return cmd_remove_appimage(args.slug, apps_home, desktop_dir, args.dry_run)
    if args.command == "create-entry":
        return cmd_create_entry(args.name, args.exec_cmd, args.icon, args.categories, args.env, args.terminal, desktop_dir, args.dry_run)
    if args.command == "set-visibility":
        return cmd_set_visibility(args.desktop, args.hidden == "on", desktop_dir, sys_apps, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

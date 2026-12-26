#!/usr/bin/env python3
"""
Kosmio OS Benutzer-, Gruppen-, SSH-Keys & Autologin-Center (kosmio-users)
Copyright © 2026 Thomas Müller (itm)

Zentrale Konten-, Rechte- & Hardware-Gruppen-Verwaltung (bewusst ohne Gast-Session):
  - Benutzerkonten anzeigen & neue lokale Benutzer anlegen (useradd + pkexec)
  - 1-Klick-Schalter für Kosmio-Systemgruppen (wheel, docker, libvirt, kvm, realtime, video, audio, input, plugdev)
  - Verwaltung der eigenen ~/.ssh/authorized_keys (mit Key-Validierung & 0700/0600 Rechten)
  - Sicherer Ein-/Ausschalter für automatische Anmeldung (greetd / cosmic-greeter)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

KOSMIO_GROUPS: dict[str, str] = {
    "wheel": "Administrator-Rechte (sudo & pkexec)",
    "docker": "Docker Engine & Container ohne sudo",
    "libvirt": "KVM / QEMU Virtuelle Maschinen & Win-Legacy",
    "kvm": "Hardware-Virtualisierung (/dev/kvm)",
    "realtime": "Pro-Audio Echtzeit-Prioritäten (rtprio 98)",
    "video": "GPU-, Kamera- & Hardware-Beschleunigung",
    "audio": "Direkter Audio-Hardware-Zugriff",
    "input": "Gamepads, DualSense & Grafiktabletts",
    "plugdev": "USB-Geräte, FIDO2 & Hardware-Sicherheitsschlüssel",
}

VALID_SSH_KEY_PREFIXES = (
    "ssh-ed25519 ",
    "ssh-rsa ",
    "ecdsa-sha2-nistp256 ",
    "ecdsa-sha2-nistp384 ",
    "ecdsa-sha2-nistp521 ",
    "sk-ssh-ed25519@openssh.com ",
    "sk-ecdsa-sha2-nistp256@openssh.com ",
)


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def _write_privileged_file(target: Path, content: str) -> int:
    if os.access(target.parent, os.W_OK) or not target.parent.exists():
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
            return 0
        except OSError:
            pass
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        return subprocess.run(elevate_cmd(["install", "-D", "-m", "644", str(tmp_path), str(target)]), check=False).returncode
    finally:
        tmp_path.unlink(missing_ok=True)


def parse_passwd_users(passwd_path: Path) -> list[dict[str, Any]]:
    users: list[dict[str, Any]] = []
    if not passwd_path.exists():
        return users
    for raw in passwd_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split(":")
        if len(parts) < 7:
            continue
        name, _, uid_s, gid_s, gecos, home, shell = parts[:7]
        try:
            uid = int(uid_s)
        except ValueError:
            continue
        if uid < 1000 or name in ("nobody", "nfsnobody"):
            continue
        users.append(
            {
                "username": name,
                "uid": uid,
                "gid": int(gid_s) if gid_s.isdigit() else 0,
                "fullname": gecos.split(",")[0] or name,
                "home": home,
                "shell": shell,
            }
        )
    return users


def parse_group_members(group_path: Path) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    if not group_path.exists():
        return groups
    for raw in group_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split(":")
        if len(parts) < 4:
            continue
        gname = parts[0].strip()
        members = [m.strip() for m in parts[3].split(",") if m.strip()]
        groups[gname] = members
    return groups


def parse_greetd_autologin(greetd_cfg: Path) -> dict[str, Any]:
    if not greetd_cfg.exists():
        return {"enabled": False, "user": "", "path": str(greetd_cfg)}
    text = greetd_cfg.read_text(encoding="utf-8", errors="replace")
    in_initial = False
    user = ""
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("["):
            in_initial = s == "[initial_session]"
            continue
        if in_initial and s.startswith("user"):
            m = re.match(r'^user\s*=\s*"([^"]+)"', s)
            if m:
                user = m.group(1).strip()
    return {"enabled": bool(user), "user": user, "path": str(greetd_cfg)}


def render_greetd_config(existing_text: str, enable: bool, username: str) -> str:
    # Vorhandenen [initial_session]-Abschnitt sauber entfernen
    kept: list[str] = []
    skip = False
    for line in existing_text.splitlines():
        s = line.strip()
        if s.startswith("["):
            skip = s == "[initial_session]"
        if not skip:
            kept.append(line)
    base = "\n".join(kept).strip()
    if not base:
        base = (
            "[terminal]\n"
            "vt = 1\n\n"
            "[default_session]\n"
            'command = "cosmic-greeter"\n'
            'user = "cosmic-greeter"'
        )
    if enable and username:
        block = (
            "\n\n[initial_session]\n"
            'command = "start-cosmic"\n'
            f'user = "{username}"'
        )
        return base + block + "\n"
    return base + "\n"


def list_ssh_keys(home_dir: Path) -> list[dict[str, Any]]:
    ak = home_dir / ".ssh" / "authorized_keys"
    if not ak.exists():
        return []
    keys: list[dict[str, Any]] = []
    for idx, raw in enumerate(ak.read_text(encoding="utf-8", errors="replace").splitlines()):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        keys.append(
            {
                "index": idx,
                "type": parts[0] if parts else "unknown",
                "comment": parts[2] if len(parts) >= 3 else "(ohne Kommentar)",
                "preview": (parts[1][:24] + "…") if len(parts) >= 2 else s[:24],
                "raw": s,
            }
        )
    return keys


def collect_status(root_dir: Path, home_dir: Path) -> dict[str, Any]:
    users = parse_passwd_users(root_dir / "etc" / "passwd")
    groups = parse_group_members(root_dir / "etc" / "group")
    for u in users:
        uname = u["username"]
        u["groups"] = [g for g in KOSMIO_GROUPS if uname in groups.get(g, [])]
        u["is_admin"] = "wheel" in u["groups"]
    autologin = parse_greetd_autologin(root_dir / "etc" / "greetd" / "config.toml")
    ssh_keys = list_ssh_keys(home_dir)
    return {
        "tool": "Kosmio Benutzer-, Gruppen-, SSH-Keys & Autologin-Center",
        "root_dir": str(root_dir),
        "users": users,
        "managed_groups": KOSMIO_GROUPS,
        "autologin": autologin,
        "ssh_keys_count": len(ssh_keys),
        "ssh_keys": ssh_keys,
    }


def cmd_create_user(username: str, fullname: str, is_admin: bool, extra_groups: list[str], dry_run: bool) -> int:
    if not re.match(r"^[a-z_][a-z0-9_-]{0,31}$", username):
        print(f"[FEHLER] Ungültiger Benutzername: {username}", file=sys.stderr)
        return 1
    grps = list(dict.fromkeys((["wheel"] if is_admin else []) + [g for g in extra_groups if g in KOSMIO_GROUPS]))
    cmd = ["useradd", "-m", "-s", "/bin/bash", "-c", fullname or username]
    if grps:
        cmd.extend(["-G", ",".join(grps)])
    cmd.append(username)
    print(f"[Users] Lege lokalen Benutzer an: {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(elevate_cmd(cmd), check=False).returncode


def cmd_set_group(username: str, group: str, state: str, dry_run: bool) -> int:
    if group not in KOSMIO_GROUPS:
        print(f"[FEHLER] Nicht verwaltete Gruppe: {group}", file=sys.stderr)
        return 1
    cmd = ["usermod", "-aG", group, username] if state == "add" else ["gpasswd", "-d", username, group]
    print(f"[Users/Gruppe] {' '.join(cmd)}")
    if dry_run:
        return 0
    return subprocess.run(elevate_cmd(cmd), check=False).returncode


def cmd_autologin(state: str, username: str, root_dir: Path, dry_run: bool) -> int:
    cfg_path = root_dir / "etc" / "greetd" / "config.toml"
    enable = state == "on"
    if enable and not re.match(r"^[a-z_][a-z0-9_-]{0,31}$", username):
        print(f"[FEHLER] Ungültiger Autologin-Benutzername: {username}", file=sys.stderr)
        return 1
    existing = cfg_path.read_text(encoding="utf-8", errors="replace") if cfg_path.exists() else ""
    rendered = render_greetd_config(existing, enable, username)
    print(f"[Users/Autologin] Setze greetd Autologin={state} (user={username or '-'}) -> {cfg_path}")
    if dry_run:
        return 0
    return _write_privileged_file(cfg_path, rendered)


def cmd_ssh_key(action: str, key: str, index: int, home_dir: Path, dry_run: bool) -> int:
    ak = home_dir / ".ssh" / "authorized_keys"
    if action == "list":
        keys = list_ssh_keys(home_dir)
        print(f"[Users/SSH] {len(keys)} autorisierte Schlüssel in {ak}:")
        for k in keys:
            print(f"  [{k['index']}] {k['type']} {k['preview']} {k['comment']}")
        return 0
    if action == "add":
        clean = key.strip()
        if not any(clean.startswith(pref) for pref in VALID_SSH_KEY_PREFIXES):
            print("[FEHLER] Ungültiger SSH Public Key (erwartet z. B. ssh-ed25519 AAAA...).", file=sys.stderr)
            return 1
        print(f"[Users/SSH] Füge SSH-Schlüssel zu {ak} hinzu")
        if dry_run:
            return 0
        ak.parent.mkdir(parents=True, exist_ok=True)
        existing = ak.read_text(encoding="utf-8", errors="replace").splitlines() if ak.exists() else []
        if clean not in existing:
            existing.append(clean)
        ak.write_text("\n".join(existing).rstrip() + "\n", encoding="utf-8", newline="\n")
        if os.name == "posix":
            os.chmod(ak.parent, 0o700)
            os.chmod(ak, 0o600)
        return 0
    if action == "remove":
        if not ak.exists():
            print("[Users/SSH] Keine authorized_keys-Datei vorhanden.")
            return 0
        lines = ak.read_text(encoding="utf-8", errors="replace").splitlines()
        if index < 0 or index >= len(lines):
            print(f"[FEHLER] Ungültiger Schlüssel-Index: {index}", file=sys.stderr)
            return 1
        print(f"[Users/SSH] Entferne Eintrag #{index} aus {ak}")
        if dry_run:
            return 0
        del lines[index]
        ak.write_text(("\n".join(lines).rstrip() + "\n") if lines else "", encoding="utf-8", newline="\n")
        return 0
    return 1


def cmd_status(root_dir: Path, home_dir: Path, as_json: bool) -> int:
    st = collect_status(root_dir, home_dir)
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Benutzer-, Gruppen-, SSH-Keys & Autologin-Center ===")
    print(f"Lokale Benutzer ({len(st['users'])}):")
    for u in st["users"]:
        role = "Admin" if u["is_admin"] else "Standard"
        print(f"  - {u['username']} ({u['fullname']}, UID {u['uid']}, {role}) | Gruppen: {', '.join(u['groups']) or '-'}")
    al = st["autologin"]
    print(f"Autologin (greetd) : {'AKTIV (' + al['user'] + ')' if al['enabled'] else 'Aus'}")
    print(f"SSH Authorized Keys: {st['ssh_keys_count']}")
    return 0


def run_gtk4_gui(root_dir: Path, home_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioUsersApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Users")

        def do_activate(self) -> None:
            st = collect_status(root_dir, home_dir)
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Benutzer-, Gruppen- & Autologin-Center")
            win.set_default_size(880, 660)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            stack = Adw.ViewStack()
            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)
            toolbar.add_top_bar(header)

            # Tab 1: Benutzer & Hardware-Gruppen
            p_u = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            self.usernames = [u["username"] for u in st["users"]] or [os.environ.get("USER", "kosmio")]
            self.dd_user = Gtk.DropDown.new_from_strings(self.usernames)
            grp_sel = Adw.PreferencesGroup(title="Aktiver Benutzer & Hardware-Gruppen")
            r_u = Adw.ActionRow(title="Benutzerkonto auswählen")
            r_u.add_suffix(self.dd_user)
            grp_sel.add(r_u)
            first_groups = set(st["users"][0]["groups"]) if st["users"] else set()
            for gname, gdesc in KOSMIO_GROUPS.items():
                sw = Adw.SwitchRow(title=gname, subtitle=gdesc)
                sw.set_active(gname in first_groups)
                sw.connect("notify::active", lambda r, _, g=gname: self._on_group_toggle(g, r.get_active()))
                grp_sel.add(sw)
            p_u.append(grp_sel)

            grp_add = Adw.PreferencesGroup(title="Neues lokales Benutzerkonto anlegen")
            self.ent_new_user = Adw.EntryRow(title="Benutzername (kleingeschrieben, z. B. anna)")
            self.ent_new_full = Adw.EntryRow(title="Vollständiger Name")
            self.sw_admin = Adw.SwitchRow(title="Administrator-Rechte (wheel)")
            grp_add.add(self.ent_new_user)
            grp_add.add(self.ent_new_full)
            grp_add.add(self.sw_admin)
            p_u.append(grp_add)
            b_cr = Gtk.Button(label="Benutzerkonto anlegen")
            b_cr.add_css_class("suggested-action")
            b_cr.connect("clicked", self._on_create_user)
            p_u.append(b_cr)
            sc1 = Gtk.ScrolledWindow()
            sc1.set_child(p_u)
            stack.add_titled_with_icon(sc1, "users", "Benutzer & Gruppen", "system-users-symbolic")

            # Tab 2: Autologin
            p_al = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_al = Adw.PreferencesGroup(title="Automatische Anmeldung (cosmic-greeter / greetd)")
            self.sw_al = Adw.SwitchRow(title="Autologin beim Systemstart aktivieren", subtitle=f"Konfiguration: {st['autologin']['path']}")
            self.sw_al.set_active(bool(st["autologin"]["enabled"]))
            self.ent_al_user = Adw.EntryRow(title="Ziel-Benutzername für Autologin")
            self.ent_al_user.set_text(st["autologin"]["user"] or self.usernames[0])
            grp_al.add(self.sw_al)
            grp_al.add(self.ent_al_user)
            p_al.append(grp_al)
            b_al = Gtk.Button(label="Autologin-Einstellung speichern")
            b_al.add_css_class("suggested-action")
            b_al.connect("clicked", self._on_save_autologin)
            p_al.append(b_al)
            stack.add_titled_with_icon(p_al, "autologin", "Autologin", "avatar-default-symbolic")

            # Tab 3: SSH Authorized Keys
            p_ssh = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp_ssh = Adw.PreferencesGroup(title=f"Autorisierte SSH-Schlüssel ({st['ssh_keys_count']})")
            for k in st["ssh_keys"]:
                r = Adw.ActionRow(title=f"{k['type']} — {k['comment']}", subtitle=k["preview"])
                b_rm = Gtk.Button(label="Entfernen", valign=Gtk.Align.CENTER)
                b_rm.connect("clicked", lambda *_, idx=k["index"]: (cmd_ssh_key("remove", "", idx, home_dir, False), self.lbl.set_text(f"SSH-Key #{idx} entfernt.")))
                r.add_suffix(b_rm)
                grp_ssh.add(r)
            self.ent_ssh = Adw.EntryRow(title="Neuer SSH Public Key (ssh-ed25519 AAAA...)")
            grp_ssh.add(self.ent_ssh)
            p_ssh.append(grp_ssh)
            b_ssh = Gtk.Button(label="SSH-Schlüssel hinzufügen")
            b_ssh.add_css_class("suggested-action")
            b_ssh.connect("clicked", self._on_add_ssh)
            p_ssh.append(b_ssh)
            stack.add_titled_with_icon(p_ssh, "ssh", "SSH-Schlüssel", "dialog-password-symbolic")

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0, margin_start=16, margin_bottom=8)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.append(stack)
            outer.append(self.lbl)
            toolbar.set_content(outer)
            win.set_content(toolbar)
            win.present()

        def _selected_user(self) -> str:
            return self.usernames[min(int(self.dd_user.get_selected()), len(self.usernames) - 1)]

        def _on_group_toggle(self, grp: str, active: bool) -> None:
            rc = cmd_set_group(self._selected_user(), grp, "add" if active else "remove", False)
            self.lbl.set_text(f"Gruppe {grp} für {self._selected_user()} aktualisiert (Exit {rc}).")

        def _on_create_user(self, *_: object) -> None:
            u = self.ent_new_user.get_text().strip()
            fn = self.ent_new_full.get_text().strip()
            rc = cmd_create_user(u, fn, self.sw_admin.get_active(), ["video", "audio", "input"], False)
            self.lbl.set_text(f"Benutzer '{u}' anlegen -> Exit {rc}.")

        def _on_save_autologin(self, *_: object) -> None:
            rc = cmd_autologin("on" if self.sw_al.get_active() else "off", self.ent_al_user.get_text().strip(), root_dir, False)
            self.lbl.set_text(f"Autologin gespeichert (Exit {rc}).")

        def _on_add_ssh(self, *_: object) -> None:
            rc = cmd_ssh_key("add", self.ent_ssh.get_text().strip(), -1, home_dir, False)
            self.lbl.set_text(f"SSH-Schlüssel hinzugefügt (Exit {rc}).")

    return int(KosmioUsersApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-users", description="Kosmio OS Benutzer-, Gruppen-, SSH-Keys & Autologin-Center")
    parser.add_argument("--root-dir", default="/", help="System-Root (Standard: /)")
    parser.add_argument("--home", default=str(Path.home()), help="Home-Verzeichnis für SSH-Keys")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Benutzer-Center öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Benutzer, Gruppen, Autologin & SSH-Keys anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_cu = sub.add_parser("create-user", help="Neues lokales Benutzerkonto anlegen")
    p_cu.add_argument("--username", required=True)
    p_cu.add_argument("--fullname", default="")
    p_cu.add_argument("--admin", action="store_true")
    p_cu.add_argument("--groups", default="", help="Komma-getrennte Gruppen (z. B. docker,libvirt)")

    p_sg = sub.add_parser("set-group", help="Benutzer zu Kosmio-Hardware-Gruppe hinzufügen/entfernen")
    p_sg.add_argument("--username", required=True)
    p_sg.add_argument("--group", choices=list(KOSMIO_GROUPS.keys()), required=True)
    p_sg.add_argument("--state", choices=["add", "remove"], required=True)

    p_al = sub.add_parser("autologin", help="cosmic-greeter / greetd Autologin ein- oder ausschalten")
    p_al.add_argument("--state", choices=["on", "off"], required=True)
    p_al.add_argument("--username", default="")

    p_ssh = sub.add_parser("ssh-key", help="SSH authorized_keys verwalten")
    p_ssh.add_argument("--action", choices=["list", "add", "remove"], required=True)
    p_ssh.add_argument("--key", default="")
    p_ssh.add_argument("--index", type=int, default=-1)

    args = parser.parse_args(argv)
    root_dir = Path(args.root_dir)
    home_dir = Path(args.home)

    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui(root_dir, home_dir)
        except Exception as exc:
            print(f"[Users] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(root_dir, home_dir, False)

    if args.command in (None, "status"):
        return cmd_status(root_dir, home_dir, getattr(args, "json", False))
    if args.command == "create-user":
        extra = [g.strip() for g in args.groups.split(",") if g.strip()]
        return cmd_create_user(args.username, args.fullname, args.admin, extra, args.dry_run)
    if args.command == "set-group":
        return cmd_set_group(args.username, args.group, args.state, args.dry_run)
    if args.command == "autologin":
        return cmd_autologin(args.state, args.username, root_dir, args.dry_run)
    if args.command == "ssh-key":
        return cmd_ssh_key(args.action, args.key, args.index, home_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

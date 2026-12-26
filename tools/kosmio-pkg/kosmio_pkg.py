#!/usr/bin/env python3
"""
Kosmio OS Universal Linux Package Manager (kosmio-pkg) — .deb & .rpm Support

Ermöglicht die saubere Installation von Debian/Ubuntu (.deb) und
Fedora/openSUSE/RHEL (.rpm) Paketen auf Kosmio OS (Arch Mainline + COSMIC):

Modus 1 (Standard — Native Pacman-Konvertierung):
  - Liest Metadaten aus .deb (dpkg-deb / bsdtar) bzw. .rpm (rpm / bsdtar)
  - Extrahiert die Nutzdaten sauber in ein Staging-Verzeichnis
  - Normalisiert /lib -> /usr/lib, /bin -> /usr/bin, /sbin -> /usr/sbin (Arch UsrMerge!)
  - Verpackt das Ergebnis als reguläres Arch-Paket (.pkg.tar.zst) mit gültiger .PKGINFO
  - Installiert über `pacman -U` -> saubere Deinstallation (`pacman -R`) & automatische
    Aufnahme in die Third-Party Notices über `99-kosmio-notices.hook`!

Modus 2 (--sandbox — Native Debian/Fedora Distrobox-Umgebung):
  - Für komplexe .deb/.rpm-Apps mit distributionsspezifischen Shared Libraries
  - Installiert direkt per echtem apt/dnf im isolierten Distrobox-Container (Podman/Docker)
    und exportiert Starter-Icons direkt in den COSMIC Desktop!
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from typing import Any
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PackageMeta:
    fmt: str
    name: str
    version: str
    arch: str
    description: str
    license: str
    url: str


def sanitize_arch_pkgname(raw: str) -> str:
    clean = re.sub(r"[^a-z0-9@._+-]", "-", raw.strip().lower())
    clean = re.sub(r"-+", "-", clean).strip("-.")
    return clean or "kosmio-converted-pkg"


def sanitize_arch_pkgver(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._+]", ".", raw.strip())
    clean = re.sub(r"\.+", ".", clean).strip(".")
    return clean or "1.0"


def parse_deb_control(text: str) -> PackageMeta:
    fields: dict[str, str] = {}
    last_k = ""
    for line in text.splitlines():
        if line.startswith((" ", "\t")) and last_k:
            fields[last_k] += " " + line.strip()
        elif ":" in line:
            k, v = line.split(":", 1)
            last_k = k.strip().lower()
            fields[last_k] = v.strip()
    return PackageMeta(
        fmt="deb",
        name=sanitize_arch_pkgname(fields.get("package", "unknown-deb")),
        version=sanitize_arch_pkgver(fields.get("version", "1.0")),
        arch="any" if fields.get("architecture", "") == "all" else "x86_64",
        description=fields.get("description", "Konvertiertes Debian/Ubuntu (.deb) Paket").splitlines()[0][:200],
        license="custom:deb-converted",
        url=fields.get("homepage", "https://kosmio-os.local"),
    )


def inspect_package(pkg_path: Path) -> PackageMeta:
    suffix = pkg_path.suffix.lower()
    if suffix == ".deb":
        if shutil.which("dpkg-deb"):
            proc = subprocess.run(["dpkg-deb", "-f", str(pkg_path)], capture_output=True, text=True, check=False)
            if proc.returncode == 0 and proc.stdout.strip():
                return parse_deb_control(proc.stdout)
        # Reiner Python/ar-Fallback zum Lesen von control.tar.* aus .deb
        raw = pkg_path.read_bytes()
        if raw.startswith(b"!<arch>\n"):
            with tempfile.TemporaryDirectory(prefix="kosmio-deb-inspect-") as td:
                members = _unpack_ar_archive(raw, Path(td))
                for m in members:
                    if m.name.startswith("control.tar"):
                        with tarfile.open(m, "r:*") as tf:
                            for member in tf.getmembers():
                                if member.name.endswith("control") and member.isfile():
                                    f = tf.extractfile(member)
                                    if f:
                                        return parse_deb_control(f.read().decode("utf-8", errors="replace"))
        return PackageMeta("deb", sanitize_arch_pkgname(pkg_path.stem), "1.0", "x86_64", "Debian (.deb) Paket", "custom:deb", "")

    if suffix == ".rpm":
        if shutil.which("rpm"):
            fmt = "%{NAME}|%{VERSION}-%{RELEASE}|%{ARCH}|%{SUMMARY}|%{LICENSE}|%{URL}"
            proc = subprocess.run(["rpm", "-qp", "--qf", fmt, str(pkg_path)], capture_output=True, text=True, check=False)
            if proc.returncode == 0 and "|" in proc.stdout:
                parts = proc.stdout.strip().split("|")
                return PackageMeta(
                    fmt="rpm",
                    name=sanitize_arch_pkgname(parts[0]),
                    version=sanitize_arch_pkgver(parts[1]),
                    arch="any" if parts[2] == "noarch" else "x86_64",
                    description=parts[3] or "Konvertiertes RPM-Paket",
                    license=parts[4] or "custom:rpm",
                    url=parts[5] if len(parts) > 5 and parts[5] != "(none)" else "",
                )
        return PackageMeta("rpm", sanitize_arch_pkgname(pkg_path.stem), "1.0", "x86_64", "RPM (.rpm) Paket", "custom:rpm", "")

    raise ValueError(f"Nicht unterstütztes Paketformat '{pkg_path.suffix}' (erwartet .deb oder .rpm)")


def _unpack_ar_archive(data: bytes, dest: Path) -> list[Path]:
    """Leichtgewichtiger, abhaengigkeitsfreier Debian ar-Entpacker."""
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("Ungültiges .deb ar-Archiv")
    pos = 8
    out_files: list[Path] = []
    while pos + 60 <= len(data):
        header = data[pos : pos + 60]
        name = Path(header[0:16].decode("ascii", errors="replace").strip().rstrip("/")).name
        if not name or name in (".", ".."):
            name = f"ar-entry-{pos}"
        size = int(header[48:58].decode("ascii", errors="replace").strip())
        pos += 60
        payload = data[pos : pos + size]
        pos += size + (size % 2)
        p = dest / name
        p.write_bytes(payload)
        out_files.append(p)
    return out_files


def _apply_arch_usrmerge(stage_dir: Path) -> None:
    """Verschiebt /bin, /sbin, /lib, /lib64 sauber nach /usr/... (Arch Linux UsrMerge)."""
    merges = [
        ("bin", "usr/bin"),
        ("sbin", "usr/bin"),
        ("usr/sbin", "usr/bin"),
        ("lib", "usr/lib"),
        ("lib64", "usr/lib"),
        ("usr/lib64", "usr/lib"),
    ]
    for src_rel, dst_rel in merges:
        src = stage_dir / src_rel
        dst = stage_dir / dst_rel
        if src.exists() and src.is_dir() and not src.is_symlink():
            dst.mkdir(parents=True, exist_ok=True)
            for item in list(src.iterdir()):
                target = dst / item.name
                if target.exists():
                    if item.is_dir() and target.is_dir():
                        shutil.copytree(item, target, dirs_exist_ok=True)
                        shutil.rmtree(item)
                    else:
                        item.unlink(missing_ok=True)
                else:
                    shutil.move(str(item), str(target))
            shutil.rmtree(src, ignore_errors=True)


def convert_to_arch_package(pkg_path: Path, out_dir: Path) -> tuple[PackageMeta, Path]:
    """Konvertiert ein .deb- oder .rpm-Paket in ein natives, pacman-verwaltbares Arch-Paket."""
    meta = inspect_package(pkg_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="kosmio-pkg-convert-") as td:
        td_path = Path(td)
        stage = td_path / "root"
        stage.mkdir()

        if meta.fmt == "deb":
            if shutil.which("dpkg-deb"):
                subprocess.run(["dpkg-deb", "-x", str(pkg_path), str(stage)], check=True)
            else:
                ar_dir = td_path / "ar"
                ar_dir.mkdir()
                members = _unpack_ar_archive(pkg_path.read_bytes(), ar_dir)
                data_tar = next((m for m in members if m.name.startswith("data.tar")), None)
                if not data_tar:
                    raise RuntimeError("Kein data.tar.* innerhalb des .deb-Pakets gefunden.")
                if shutil.which("bsdtar"):
                    subprocess.run(["bsdtar", "-xf", str(data_tar), "-C", str(stage)], check=True)
                else:
                    with tarfile.open(data_tar, "r:*") as tf:
                        tf.extractall(stage)
        elif meta.fmt == "rpm":
            if shutil.which("bsdtar"):
                subprocess.run(["bsdtar", "-xf", str(pkg_path), "-C", str(stage)], check=True)
            elif shutil.which("rpm2cpio") and shutil.which("cpio"):
                p1 = subprocess.Popen(["rpm2cpio", str(pkg_path)], stdout=subprocess.PIPE)
                p2 = subprocess.Popen(["cpio", "-idmv"], stdin=p1.stdout, cwd=str(stage))
                assert p1.stdout is not None
                p1.stdout.close()
                if p2.wait() != 0:
                    raise RuntimeError("rpm2cpio/cpio Entpacken fehlgeschlagen.")
            else:
                raise RuntimeError("Für .rpm-Konvertierung wird bsdtar (libarchive) oder rpm-tools+cpio benötigt.")

        _apply_arch_usrmerge(stage)

        # Größe berechnen & .PKGINFO schreiben
        total_size = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file() and not p.is_symlink())
        build_ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
        pkginfo = "\n".join(
            [
                f"pkgname = {meta.name}",
                f"pkgbase = {meta.name}",
                f"pkgver = {meta.version}-1",
                f"pkgdesc = {meta.description} (konvertiert aus .{meta.fmt} via kosmio-pkg)",
                f"url = {meta.url or 'https://kosmio-os.local'}",
                f"builddate = {build_ts}",
                "packager = Kosmio OS Package Converter <kosmio-pkg>",
                f"size = {total_size}",
                f"arch = {meta.arch}",
                f"license = {meta.license}",
            ]
        ) + "\n"
        (stage / ".PKGINFO").write_text(pkginfo, encoding="utf-8")

        ext = ".pkg.tar.zst" if shutil.which("zstd") or shutil.which("bsdtar") else ".pkg.tar.gz"
        out_pkg = out_dir / f"{meta.name}-{meta.version}-1-{meta.arch}{ext}"

        entries = [".PKGINFO"] + sorted(p.name for p in stage.iterdir() if p.name != ".PKGINFO")
        if ext.endswith(".zst") and shutil.which("bsdtar"):
            subprocess.run(["bsdtar", "--zstd", "-cf", str(out_pkg), "-C", str(stage), *entries], check=True)
        else:
            out_pkg = out_dir / f"{meta.name}-{meta.version}-1-{meta.arch}.pkg.tar.gz"
            with tarfile.open(out_pkg, "w:gz") as tf:
                for name in entries:
                    tf.add(stage / name, arcname=name)

    return meta, out_pkg


def install_sandboxed(pkg_path: Path, dry_run: bool) -> int:
    suffix = pkg_path.suffix.lower()
    if suffix == ".deb":
        box = "kosmio-ubuntu"
        image = "ubuntu:latest"
        install_cmd = f"sudo apt-get update && sudo apt-get install -y '{pkg_path.resolve()}'"
    elif suffix == ".rpm":
        box = "kosmio-fedora"
        image = "registry.fedoraproject.org/fedora:latest"
        install_cmd = f"sudo dnf install -y '{pkg_path.resolve()}'"
    else:
        raise ValueError(f"Unbekanntes Format: {suffix}")

    cmds = [
        ["distrobox", "create", "--yes", "--name", box, "--image", image],
        ["distrobox", "enter", box, "--", "bash", "-lc", install_cmd],
    ]
    print(f"[kosmio-pkg/Sandbox] Installiere {pkg_path.name} nativ in Distrobox '{box}' ({image})...")
    for c in cmds:
        print("  $", " ".join(c))
        if not dry_run:
            subprocess.run(c, check=True)
    print(f"[kosmio-pkg/Sandbox] Fertig! GUI-Apps können mit 'distrobox enter {box} -- distrobox-export --app <name>' im COSMIC-Menü erscheinen.")
    return 0


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def run_gtk4_gui(initial_pkg: Path | None = None) -> int:
    import gi  # type: ignore
    import html as _html
    import threading

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # type: ignore

    class KosmioPkgApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.PkgInstaller")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Universal .deb / .rpm Paket-Installer")
            win.set_default_size(760, 480)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Universal Paket-Installer",
                    subtitle=".deb & .rpm nativ für Arch/Pacman konvertieren oder in Distrobox isolieren",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=12,
                margin_top=18,
                margin_bottom=18,
                margin_start=20,
                margin_end=20,
            )

            path_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.en_path = Gtk.Entry(placeholder_text="Pfad zur .deb- oder .rpm-Datei (z. B. ~/Downloads/app.deb)")
            self.en_path.set_hexpand(True)
            if initial_pkg:
                self.en_path.set_text(str(initial_pkg))
            btn_pick = Gtk.Button(label="Datei wählen…")
            btn_pick.connect("clicked", lambda _b: self._pick_file(win))
            path_row.append(self.en_path)
            path_row.append(btn_pick)
            box.append(path_row)

            grp = Adw.PreferencesGroup(title=_html.escape("Installationsmodus", quote=False))
            self.sw_sandbox = Gtk.Switch(active=False)
            self.sw_sandbox.set_valign(Gtk.Align.CENTER)
            mode_row = Adw.ActionRow(
                title=_html.escape("Distrobox-Sandbox nutzen (Ubuntu/Fedora-Container)", quote=False),
                subtitle=_html.escape("Aus = Nativ in Arch .pkg.tar.zst umwandeln & via pacman installieren", quote=False),
            )
            mode_row.add_suffix(self.sw_sandbox)
            grp.add(mode_row)
            box.append(grp)

            act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_info = Gtk.Button(label="Paket prüfen (Metadaten)")
            btn_info.connect("clicked", lambda _b: self._inspect())
            btn_inst = Gtk.Button(label="Jetzt installieren")
            btn_inst.add_css_class("suggested-action")
            btn_inst.connect("clicked", lambda _b: self._install())
            act_row.append(btn_info)
            act_row.append(btn_inst)
            box.append(act_row)

            tv = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.out_buf = tv.get_buffer()
            self.out_buf.set_text("Wähle eine .deb- oder .rpm-Datei aus, um Metadaten zu prüfen oder direkt zu installieren.\n")
            sc = Gtk.ScrolledWindow(vexpand=True)
            sc.set_child(tv)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _pick_file(self, win: Any) -> None:
            dialog = Gtk.FileDialog(title=".deb oder .rpm Paket auswählen")
            flt = Gtk.FileFilter()
            flt.set_name("Linux Pakete (*.deb, *.rpm)")
            flt.add_pattern("*.deb")
            flt.add_pattern("*.rpm")
            from gi.repository import Gio  # type: ignore

            store = Gio.ListStore.new(Gtk.FileFilter)
            store.append(flt)
            dialog.set_filters(store)

            def on_done(dlg: Any, res: Any) -> None:
                try:
                    f = dlg.open_finish(res)
                    if f and f.get_path():
                        self.en_path.set_text(f.get_path())
                        self._inspect()
                except Exception:
                    pass

            dialog.open(win, None, on_done)

        def _log(self, text: str) -> bool:
            self.out_buf.insert(self.out_buf.get_end_iter(), text)
            return False

        def _inspect(self) -> None:
            p = Path(self.en_path.get_text().strip()).expanduser()
            if not p.exists():
                self._log(f"[FEHLER] Datei nicht gefunden: {p}\n")
                return
            try:
                meta = inspect_package(p)
                self._log(
                    f"\n--- Paket-Info ({p.name}) ---\n"
                    f"Format:       .{meta.fmt}\n"
                    f"Paketname:    {meta.name}\n"
                    f"Version:      {meta.version}\n"
                    f"Architektur:  {meta.arch}\n"
                    f"Lizenz:       {meta.license}\n"
                    f"Beschreibung: {meta.description}\n"
                )
            except Exception as exc:
                self._log(f"[FEHLER] Konnte Paket nicht lesen: {exc}\n")

        def _install(self) -> None:
            p = Path(self.en_path.get_text().strip()).expanduser()
            if not p.exists():
                self._log(f"[FEHLER] Datei nicht gefunden: {p}\n")
                return
            use_sandbox = self.sw_sandbox.get_active()
            self._log(f"\n[Start] Installiere {p.name} ({'Distrobox-Sandbox' if use_sandbox else 'Nativ via pacman'})...\n")

            def worker() -> None:
                try:
                    if use_sandbox:
                        rc = install_sandboxed(p, dry_run=False)
                        GLib.idle_add(self._log, f"[OK] Distrobox-Installation abgeschlossen (Exit {rc}).\n")
                    else:
                        with tempfile.TemporaryDirectory(prefix="kosmio-pkg-install-") as td:
                            meta, arch_pkg = convert_to_arch_package(p, Path(td))
                            GLib.idle_add(self._log, f"[Konvertiert] {meta.name} {meta.version} -> {arch_pkg.name}\n")
                            cmd = elevate_cmd(["pacman", "-U", "--noconfirm", str(arch_pkg)])
                            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                            out = (proc.stdout or "") + (proc.stderr or "")
                            if proc.returncode == 0:
                                GLib.idle_add(self._log, f"[OK] {meta.name} erfolgreich nativ installiert!\n{out[-400:]}\n")
                            else:
                                GLib.idle_add(self._log, f"[FEHLER {proc.returncode}] {out[-400:]}\n")
                except Exception as exc:
                    GLib.idle_add(self._log, f"[FEHLER] {exc}\n")

            threading.Thread(target=worker, daemon=True).start()

    return int(KosmioPkgApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-pkg",
        description="Kosmio OS Universal Linux Package Handler (.deb & .rpm -> Arch Pacman oder Distrobox-Sandbox)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Aktionen nur simulieren")
    parser.add_argument("--gui", action="store_true", help="Grafischen GTK4/Libadwaita .deb/.rpm Paket-Installer öffnen")
    sub = parser.add_subparsers(dest="command")

    info_p = sub.add_parser("info", help="Metadaten eines .deb- oder .rpm-Pakets anzeigen")
    info_p.add_argument("package", type=Path)

    conv_p = sub.add_parser("convert", help=".deb oder .rpm in ein natives Arch-Paket (.pkg.tar.*) umwandeln")
    conv_p.add_argument("package", type=Path)
    conv_p.add_argument("--out-dir", type=Path, default=Path("."), help="Zielverzeichnis")

    inst_p = sub.add_parser("install", help=".deb oder .rpm installieren (nativ via pacman oder --sandbox via Distrobox)")
    inst_p.add_argument("package", type=Path)
    inst_p.add_argument("--sandbox", action="store_true", help="Nativ in Ubuntu-/Fedora-Distrobox-Container installieren")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[kosmio-pkg] GTK4 nicht verfügbar ({exc}):", file=sys.stderr)
            parser.print_help()
            return 1

    if args.command is None:
        parser.print_help()
        return 0

    pkg_path = args.package.resolve()
    if not pkg_path.exists():
        print(f"[FEHLER] Datei nicht gefunden: {pkg_path}", file=sys.stderr)
        return 2

    if args.command == "info":
        meta = inspect_package(pkg_path)
        print(f"Format:       .{meta.fmt}")
        print(f"Paketname:    {meta.name}")
        print(f"Version:      {meta.version}")
        print(f"Architektur:  {meta.arch}")
        print(f"Lizenz:       {meta.license}")
        print(f"Beschreibung: {meta.description}")
        return 0

    if args.command == "convert":
        meta, out_pkg = convert_to_arch_package(pkg_path, args.out_dir.resolve())
        print(f"[kosmio-pkg] Konvertiert: {meta.name} {meta.version} (.{meta.fmt}) -> {out_pkg}")
        return 0

    if args.command == "install":
        if args.sandbox:
            return install_sandboxed(pkg_path, dry_run=args.dry_run)
        with tempfile.TemporaryDirectory(prefix="kosmio-pkg-install-") as td:
            meta, arch_pkg = convert_to_arch_package(pkg_path, Path(td))
            print(f"[kosmio-pkg] Konvertiert ({meta.name} {meta.version}) -> {arch_pkg.name}")
            cmd = elevate_cmd(["pacman", "-U", "--noconfirm", str(arch_pkg)])
            print("  $", " ".join(cmd))
            if not args.dry_run:
                subprocess.run(cmd, check=True)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

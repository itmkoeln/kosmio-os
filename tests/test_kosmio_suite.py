#!/usr/bin/env python3
"""
Kosmio OS — Automatisierte Verifikations- und Test-Suite

Prüft alle Kernanforderungen Ende-zu-Ende:
1. Archiso-Profil (Mainline, COSMIC, Vivaldi, Steam/Proton, NVIDIA/Intel/AMD, WLAN Intel/AMD/Qualcomm, profiledef.sh)
2. Release- & Esperanto-Codenamen-Entscheidungslogik (YYYY.Milestone.FixShipping)
3. Third-Party Notices Generator & About-Dialog (CLI + HTML-Vorschau)
4. Atomares In-Place-Upgrade (Fix, Milestone, Downgrade-Sperre, Milestone-Skip-Sperre)
5. Grafischer Plymouth-Bootscreen mit farbigen Esperanto-Tiergrafiken & dynamischem Wechsel
6. Subsystem-Manager (Android/Waydroid, macOS/Darling + KVM/QEMU-XML, Windows/Wine)
7. Build-Time Offline-Paket-Snapshot Builder
8. Geführter grafischer UI-Installer (Grafiken + 8-Schritte HTML-Vorschau)
9. Docker ISO-Builder Dateien & Skripte
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-release"))
sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-upgrade"))
sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-subsystems"))
sys.path.insert(0, str(REPO_ROOT / "bootscreen"))

import kosmio_release as kr  # noqa: E402
import kosmio_upgrade as ku  # noqa: E402
import kosmio_subsystems as ks  # noqa: E402
import kosmio_bootscreen_sync as kbs  # noqa: E402


class TestKosmioOS(unittest.TestCase):
    def test_01_archiso_packages_and_profiledef_integrity(self) -> None:
        pkg_text = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        pkgs = {
            line.strip()
            for line in pkg_text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        required = {
            "linux", "linux-headers", "linux-firmware", "wireless-regdb", "networkmanager", "iwd",
            "cosmic-session", "cosmic-greeter", "cosmic-comp", "cosmic-panel", "xdg-desktop-portal-cosmic",
            "vivaldi", "vivaldi-ffmpeg-codecs", "steam", "lutris", "scummvm", "dosbox", "fluidsynth", "soundfont-fluid", "gamescope", "gamemode",
            "zed", "code", "neovim", "rust", "nodejs", "pnpm", "go", "uv", "github-cli", "lazygit",
            "obs-studio", "gimp", "inkscape", "kdenlive", "ffmpeg", "audacity", "blender", "krita",
            "wireguard-tools", "systemd-resolvconf", "qrencode",
            "modemmanager", "libqmi", "libmbim", "libqrtr-glib", "mobile-broadband-provider-info", "usb_modeswitch",
            "bluez-obex", "blueman", "libldac", "libfreeaptx", "liblc3",
            "libreoffice-fresh", "libreoffice-fresh-de", "remmina", "freerdp", "libvncserver", "tigervnc", "apparmor",
            "gtk3", "xdotool", "libappindicator-gtk3",
            "nvidia-open", "nvidia-utils", "lib32-nvidia-utils",
            "mesa", "lib32-mesa", "vulkan-intel", "intel-media-driver",
            "vulkan-radeon", "lib32-vulkan-radeon", "xf86-video-amdgpu",
            "plymouth", "gtk4", "libadwaita",
            "sbctl", "sbsigntools", "mokutil", "efitools", "openssl",
            "btrfs-progs", "cryptsetup", "parted", "snapper",
            "lxc", "qemu-full", "libvirt", "edk2-ovmf", "edk2-aarch64", "wine-staging", "winetricks", "vkd3d",
            "open-vm-tools", "qemu-guest-agent", "spice-vdagent", "virtualbox-guest-utils", "hyperv",
            "docker", "docker-compose", "docker-buildx", "pass", "gnome-keyring", "flatpak", "cosmic-store",
            "dpkg", "rpm-tools", "cpio", "podman", "distrobox",
        }
        self.assertEqual(required - pkgs, set())
        self.assertNotIn("dhclient", pkgs)

        profiledef = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertNotIn("script_path", profiledef, "profiledef.sh darf nicht auf ungebundene Variable script_path zugreifen")
        self.assertNotIn(".automated_script.sh", profiledef, "file_permissions darf nicht auf fehlende Datei zeigen")
        self.assertIn("BASH_SOURCE[0]", profiledef)
        self.assertIn("kosmio-installer-gui", profiledef)

        # Live-ISO archiso initramfs hook prüfen
        live_mk = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf.d" / "archiso.conf").read_text(encoding="utf-8")
        self.assertIn("archiso", live_mk)
        self.assertIn("plymouth", live_mk)

    def test_02_release_decision_and_esperanto_codenames(self) -> None:
        cur = kr.KosmioVersion.parse("2026.1.0")
        rtype, next_v, _ = kr.evaluate_shipping_decision(cur, now_year=2026, triggers=[])
        self.assertEqual((rtype, str(next_v)), ("fix", "2026.1.1"))

        rtype2, next_v2, _ = kr.evaluate_shipping_decision(cur, now_year=2026, triggers=["cosmic_major"])
        self.assertEqual((rtype2, str(next_v2)), ("milestone", "2026.2.0"))

        rtype3, next_v3, _ = kr.evaluate_shipping_decision(cur, now_year=2027, triggers=[])
        self.assertEqual((rtype3, str(next_v3)), ("milestone", "2027.1.0"))

        codenames = json.loads((REPO_ROOT / "releases" / "codenames.json").read_text(encoding="utf-8"))
        self.assertEqual(kr.pick_next_animal(codenames, {"Lupo"})["codename"], "Aglo")

    def test_03_inplace_upgrade_guards(self) -> None:
        catalog = [
            {"version": "2026.1.0", "codename": "Lupo"},
            {"version": "2026.1.1", "codename": "Lupo"},
            {"version": "2026.2.0", "codename": "Aglo"},
            {"version": "2026.3.0", "codename": "Vulpo"},
        ]
        self.assertFalse(ku.validate_upgrade_path(ku.Version.parse("2026.1.0"), ku.Version.parse("2026.1.1"), catalog)[0])
        self.assertTrue(ku.validate_upgrade_path(ku.Version.parse("2026.1.1"), ku.Version.parse("2026.2.0"), catalog)[0])

        with self.assertRaises(ku.UpgradePolicyError):
            ku.validate_upgrade_path(ku.Version.parse("2026.2.0"), ku.Version.parse("2026.1.1"), catalog)

        with self.assertRaises(ku.UpgradePolicyError) as ctx:
            ku.validate_upgrade_path(ku.Version.parse("2026.1.0"), ku.Version.parse("2026.3.0"), catalog)
        self.assertIn("2026.2.0", str(ctx.exception))

    def test_04_bootscreen_animal_assets_and_dynamic_sync(self) -> None:
        animals_dir = REPO_ROOT / "bootscreen" / "assets" / "animals"
        for fname in ("lupo.png", "aglo.png", "vulpo.png", "pantero.png"):
            p = animals_dir / fname
            self.assertTrue(p.exists())
            self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        with tempfile.TemporaryDirectory() as td:
            tmp_theme = Path(td) / "kosmio-animal"
            kbs.sync_theme(
                meta={
                    "KOSMIO_VERSION": "2026.2.0",
                    "KOSMIO_CODENAME": "Aglo",
                    "KOSMIO_CODENAME_DE": "Adler",
                    "KOSMIO_ASSET": "aglo.png",
                    "KOSMIO_ACCENT_PRIMARY": "#FFB300",
                    "KOSMIO_ACCENT_SECONDARY": "#FF3D00",
                },
                assets_dir=animals_dir,
                target_theme_dirs=[tmp_theme],
                template_theme_dir=REPO_ROOT / "bootscreen" / "plymouth" / "kosmio-animal",
            )
            self.assertEqual((tmp_theme / "animal.png").read_bytes(), (animals_dir / "aglo.png").read_bytes())
            self.assertIn('kosmio_codename = "Aglo";', (tmp_theme / "kosmio-animal.script").read_text(encoding="utf-8"))

    def test_05_third_party_notices_and_about_dialog(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_json = Path(td) / "notices.json"
            out_md = Path(td) / "notices.md"
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools" / "kosmio-notices" / "generate_notices.py"),
                    "--repo-root", str(REPO_ROOT),
                    "--output-json", str(out_json),
                    "--output-md", str(out_md),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertGreater(data["total_entries"], 150)
            self.assertGreaterEqual(data["featured_count"], 24)
            names = " | ".join(e["name"] for e in data["entries"] if e.get("featured"))
            for expected in ("Docker Desktop", "Flatpak", "Snap", "LibreOffice", "MailCraft", "Remmina", "VMware", "VirtualBox", "Hyper-V", "sbctl", "COSMIC Store", "dpkg", "RustDesk", "ScummVM", "Lutris", "DOSBox", "Zed", "OBS Studio", "Blender", "WireGuard", "LineageOS", "Chaotic-AUR", "iDroid", "ModemManager", "LDAC"):
                self.assertIn(expected, names, f"Kernkomponente fehlt in Third-Party Notices: {expected}")
            self.assertTrue((REPO_ROOT / "THIRD_PARTY_NOTICES.md").exists())
            self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-notices-sync.path").exists())

            html_out = Path(td) / "about.html"
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools" / "kosmio-about" / "kosmio_about.py"),
                    "--repo-root", str(REPO_ROOT),
                    "--export-html", str(html_out),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            html_txt = html_out.read_text(encoding="utf-8")
            self.assertIn("Third-Party Notices", html_txt)
            self.assertIn("Copyright &copy; 2026 Thomas Müller (itm)", html_txt)

            cli_proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools" / "kosmio-about" / "kosmio_about.py"),
                    "--repo-root", str(REPO_ROOT),
                    "--cli",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("Copyright © 2026 Thomas Müller (itm)", cli_proc.stdout)

    def test_06_subsystems_and_macos_vm_xml(self) -> None:
        xml = ks.render_macos_vm_xml(
            vm_name="test-macos",
            disk_path=Path("/var/lib/kosmio/vms/macos/test.qcow2"),
            recovery_img=Path("/var/lib/kosmio/vms/macos/BaseSystem.img"),
            ram_mb=8192,
            cpus=4,
        )
        self.assertIn("<name>test-macos</name>", xml)
        self.assertIn("OVMF_CODE", xml)
        self.assertNotIn("{{VM_NAME}}", xml)

    def test_07_offline_package_snapshot_builder(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools" / "kosmio-pkg-snapshot" / "build_offline_repo.py"),
                "--repo-root", str(REPO_ROOT),
                "--check-only",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Check-Only", proc.stdout)
        snap = REPO_ROOT / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "build-package-snapshot.json"
        self.assertTrue(snap.exists())
        data = json.loads(snap.read_text(encoding="utf-8"))
        self.assertGreater(data["package_count"], 100)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "pacman.d" / "kosmio-offline.conf").exists())

    def test_08_guided_graphical_installer_and_artwork(self) -> None:
        assets_dir = REPO_ROOT / "installer" / "assets"
        for fname in ("welcome-banner.png", "drivers-gaming.png", "subsystems-worlds.png", "btrfs-atomic.png"):
            p = assets_dir / fname
            self.assertTrue(p.exists(), f"Installer-Grafik fehlt: {p}")
            self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        with tempfile.TemporaryDirectory() as td:
            preview = Path(td) / "installer.html"
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "installer" / "kosmio_installer_gui.py"),
                    "--repo-root", str(REPO_ROOT),
                    "--export-preview", str(preview),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            txt = preview.read_text(encoding="utf-8")
            self.assertIn("Willkommen bei Kosmio OS", txt)
            self.assertIn("Build-Time-Paket-Snapshot", txt)
            self.assertIn("welcome-banner.png", txt)
            self.assertIn("btrfs-atomic.png", txt)
            self.assertIn("UEFI Secure Boot", txt)

    def test_09_uefi_secure_boot_integration(self) -> None:
        sb_tool = REPO_ROOT / "tools" / "kosmio-secureboot" / "kosmio_secureboot.py"
        self.assertTrue(sb_tool.exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "pacman.d" / "hooks" / "98-kosmio-secureboot.hook").exists())

        for args in (["status"], ["--dry-run", "sign-all"], ["--dry-run", "enroll"]):
            res = subprocess.run([sys.executable, str(sb_tool), *args], capture_output=True, text=True, check=True)
            self.assertEqual(res.returncode, 0)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("sign-worktree", build_sh)
        self.assertIn("KosmioOS-SecureBoot.cer", build_sh)

    def test_10_docker_builder_artifacts_exist(self) -> None:
        for rel in (
            "docker/Dockerfile.builder",
            "docker/build-iso.sh",
            "docker/docker-compose.yml",
            "build-iso.ps1",
            "build-iso.sh",
            "installer/kosmio-install.sh",
            "installer/kosmio_installer_gui.py",
            "installer/kosmio-installer.desktop",
            "tools/kosmio-pkg-snapshot/build_offline_repo.py",
            "wallpapers/wallpapers.json",
            "docs/wallpapers-preview.html",
        ):
            self.assertTrue((REPO_ROOT / rel).exists(), f"Datei fehlt: {rel}")

    def test_11_desktop_wallpapers_pack(self) -> None:
        wp_dir = REPO_ROOT / "wallpapers"
        manifest = json.loads((wp_dir / "wallpapers.json").read_text(encoding="utf-8"))
        expected_files = {
            "kosmio-macos-x.png",
            "kosmio-ubuntu.png",
            "kosmio-windows-xp.png",
            "kosmio-windows-vista.png",
            "kosmio-windows-7.png",
            "kosmio-windows-8.png",
            "kosmio-windows-10.png",
            "kosmio-windows-11.png",
        }
        listed = {w["filename"] for w in manifest["wallpapers"]}
        self.assertEqual(listed, expected_files)
        for fname in expected_files:
            p = wp_dir / fname
            self.assertTrue(p.exists(), f"Wallpaper fehlt: {p}")
            hdr = p.read_bytes()[:24]
            self.assertTrue(hdr.startswith(b"\x89PNG\r\n\x1a\n"))
            w = int.from_bytes(hdr[16:20], "big")
            h = int.from_bytes(hdr[20:24], "big")
            self.assertEqual((w, h), (1920, 1080), f"{fname} hat unerwartete Auflösung {w}x{h}")

        # Alle 4K (3840x2160) sowie 21:9 Ultrawide (3440x1440 & 5120x2160) Varianten prüfen
        for entry in manifest["wallpapers"]:
            for res_label, rel_path in entry["variants"].items():
                vp = wp_dir / rel_path
                self.assertTrue(vp.exists(), f"HiRes-Variante fehlt: {vp}")
                self.assertGreater(vp.stat().st_size, 15_000, f"Datei unerwartet klein: {vp}")

        # Smart-Selector kosmio-wallpaper für 1080p, 4K, 21:9 UWQHD und 21:9 5K2K testen
        wp_tool = REPO_ROOT / "tools" / "kosmio-wallpaper" / "kosmio_wallpaper.py"
        for res_arg, expected_tok in [
            ("1920x1080", "1920x1080"),
            ("3840x2160", "3840x2160"),
            ("3440x1440", "3440x1440"),
            ("5120x2160", "5120x2160"),
        ]:
            proc = subprocess.run(
                [sys.executable, str(wp_tool), "--base-dir", str(wp_dir), "--resolution", res_arg, "--dry-run", "set", "windows-11"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn(expected_tok, proc.stdout)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/share/backgrounds/kosmio", build_sh)
        self.assertIn("/usr/share/backgrounds/cosmic", build_sh)
        self.assertIn("ultrawide-21x9", build_sh)
        self.assertIn("ultrawide-5k2k", build_sh)

    def test_12_virtualization_guest_and_host_tools(self) -> None:
        virt_tool = REPO_ROOT / "tools" / "kosmio-virt" / "kosmio_virt.py"
        self.assertTrue(virt_tool.exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-virt-guest.service").exists())
        for hv in ("vmware", "kvm", "qemu", "oracle", "microsoft"):
            res = subprocess.run(
                [sys.executable, str(virt_tool), "--dry-run", "auto-start", "--hypervisor", hv],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(res.returncode, 0)
            self.assertIn("Hypervisor erkannt", res.stdout)

    def test_13_docker_desktop_and_flatpak_support(self) -> None:
        ct_tool = REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_containers.py"
        self.assertTrue(ct_tool.exists())
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-docker-desktop" / "PKGBUILD").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "flatpak" / "remotes.d" / "flathub.flatpakrepo").exists())
        for args in (["status"], ["--dry-run", "setup-docker-desktop"], ["--dry-run", "setup-flatpak", "--essentials"]):
            res = subprocess.run([sys.executable, str(ct_tool), *args], capture_output=True, text=True, check=True)
            self.assertEqual(res.returncode, 0)
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("docker-desktop-x86_64.pkg.tar.zst", build_sh)
        self.assertIn("docker.service", build_sh)

    def test_14_deb_and_rpm_package_support(self) -> None:
        import tarfile

        pkg_tool = REPO_ROOT / "tools" / "kosmio-pkg" / "kosmio_pkg.py"
        self.assertTrue(pkg_tool.exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-pkg" / "kosmio-pkg-installer.desktop").exists())

        def make_ar_entry(name: str, payload: bytes) -> bytes:
            hdr = f"{name:<16}{'0':<12}{'0':<6}{'0':<6}{'100644':<8}{len(payload):<10}`\n".encode("ascii")
            return hdr + payload + (b"\n" if len(payload) % 2 else b"")

        # Synthetisches echtes .deb-Paket erzeugen und in natives Arch-Paket konvertieren
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ctrl_tar = td_path / "control.tar.gz"
            with tarfile.open(ctrl_tar, "w:gz") as tf:
                ctrl_file = td_path / "control"
                ctrl_file.write_text(
                    "Package: demo-hello\nVersion: 2.5.1\nArchitecture: amd64\nDescription: Demo DEB App\n",
                    encoding="utf-8",
                )
                tf.add(ctrl_file, arcname="./control")

            data_tar = td_path / "data.tar.gz"
            with tarfile.open(data_tar, "w:gz") as tf:
                bin_file = td_path / "demo-hello"
                bin_file.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
                tf.add(bin_file, arcname="./bin/demo-hello")

            deb_path = td_path / "demo-hello_2.5.1_amd64.deb"
            deb_bytes = (
                b"!<arch>\n"
                + make_ar_entry("debian-binary", b"2.0\n")
                + make_ar_entry("control.tar.gz", ctrl_tar.read_bytes())
                + make_ar_entry("data.tar.gz", data_tar.read_bytes())
            )
            deb_path.write_bytes(deb_bytes)

            # 1) info + convert testen (inkl. Arch UsrMerge /bin -> /usr/bin)
            out_dir = td_path / "out"
            res = subprocess.run(
                [sys.executable, str(pkg_tool), "convert", str(deb_path), "--out-dir", str(out_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("demo-hello 2.5.1", res.stdout)
            built = list(out_dir.glob("demo-hello-2.5.1-1-x86_64.pkg.tar.*"))
            self.assertEqual(len(built), 1)
            with tarfile.open(built[0], "r:*") as tf:
                names = tf.getnames()
                self.assertIn(".PKGINFO", names)
                self.assertTrue(any("usr/bin/demo-hello" in n for n in names), f"UsrMerge fehlgeschlagen: {names}")

            # 2) Sandbox Dry-Run für .deb und .rpm testen
            dummy_rpm = td_path / "demo-app-1.0.x86_64.rpm"
            dummy_rpm.write_bytes(b"RPM")
            for p in (deb_path, dummy_rpm):
                r2 = subprocess.run(
                    [sys.executable, str(pkg_tool), "--dry-run", "install", "--sandbox", str(p)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("distrobox", r2.stdout)

    def test_15_rustdesk_integration(self) -> None:
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-rustdesk" / "PKGBUILD").exists())
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("rustdesk-x86_64.pkg.tar.zst", build_sh)
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_containers.py"), "--dry-run", "setup-rustdesk"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("RustDesk", res.stdout)

    def test_16_office_remote_and_snap_support(self) -> None:
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-snapd" / "PKGBUILD").exists())
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("snapd.socket", build_sh)
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_containers.py"), "--dry-run", "setup-snap"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("snapd.socket", res.stdout)

    def test_17_retrospective_releases_and_changelog_delivery(self) -> None:
        rel_data = json.loads((REPO_ROOT / "releases" / "releases.json").read_text(encoding="utf-8"))
        versions = [r["version"] for r in rel_data["releases"]]
        self.assertEqual(versions, ["2026.1.0", "2026.1.1", "2026.2.0", "2026.3.0", "2026.4.0", "2026.5.0", "2026.5.1", "2026.6.0", "2026.6.1", "2026.7.0", "2026.7.1", "2026.7.2", "2026.7.3", "2026.8.0", "2026.9.0", "2026.10.0", "2026.11.0", "2026.11.1", "2026.12.0", "2026.12.1", "2026.13.0", "2026.14.0", "2026.14.1", "2026.14.2", "2026.14.3", "2026.14.4", "2026.14.5", "2026.14.6", "2026.15.0", "2026.15.1", "2026.16.0", "2026.17.0", "2026.17.1", "2026.17.2", "2026.17.3", "2026.17.4", "2026.18.0", "2026.18.1", "2026.19.0", "2026.20.0", "2026.21.0", "2026.22.0", "2026.23.0", "2026.24.0", "2026.25.0", "2026.25.1", "2026.26.0", "2026.27.0", "2026.28.0", "2026.28.1", "2026.28.2", "2026.28.3", "2026.28.4", "2026.29.0", "2026.30.0", "2026.31.0", "2026.32.0", "2026.33.0", "2026.34.0", "2026.35.0", "2026.36.0", "2026.37.0", "2026.38.0", "2026.38.1", "2026.38.2", "2026.38.3", "2026.38.4", "2026.39.0", "2026.40.0", "2026.41.0", "2026.41.1", "2026.42.0", "2026.43.0", "2026.44.0", "2026.45.0", "2026.46.0", "2026.47.0", "2026.48.0", "2026.49.0", "2026.50.0", "2026.51.0", "2026.52.0", "2026.53.0", "2026.54.0", "2026.55.0", "2026.56.0", "2026.57.0", "2026.58.0", "2026.59.0", "2026.60.0", "2026.61.0", "2026.62.0", "2026.63.0", "2026.64.0", "2026.65.0", "2026.66.0", "2026.67.0", "2026.68.0", "2026.69.0", "2026.70.0", "2026.71.0", "2026.72.0", "2026.73.0", "2026.74.0", "2026.75.0", "2026.76.0", "2026.77.0", "2026.77.1", "2026.78.0", "2026.78.1", "2026.78.2", "2026.78.3", "2026.78.4", "2026.79.0", "2026.79.1", "2026.79.2", "2026.79.3", "2026.79.4", "2026.80.0", "2026.81.0", "2026.82.0", "2026.83.0", "2026.84.0"])
        codenames = [r["codename"] for r in rel_data["releases"]]
        self.assertEqual(codenames, ["Lupo", "Lupo", "Aglo", "Vulpo", "Pantero", "Urso", "Urso", "Delfeno", "Delfeno", "Strigo", "Strigo", "Strigo", "Strigo", "Linko", "Falko", "Leono", "Tigro", "Tigro", "Cervo", "Cervo", "Jaguaro", "Orko", "Orko", "Orko", "Orko", "Orko", "Orko", "Orko", "Kondoro", "Kondoro", "Pumo", "Kastoro", "Kastoro", "Kastoro", "Kastoro", "Kastoro", "Lutro", "Lutro", "Kolibro", "Fenikso", "Papilio", "Drako", "Pegazo", "Cigno", "Korvo", "Korvo", "Gepardo", "Kameleono", "Albatroso", "Albatroso", "Albatroso", "Albatroso", "Albatroso", "Oktopo", "Flamingo", "Pingveno", "Narvalo", "Hirundo", "Testudo", "Pavo", "Gazelo", "Bizono", "Salamandro", "Salamandro", "Salamandro", "Salamandro", "Salamandro", "Tukano", "Pando", "Koalo", "Koalo", "Baleno", "Elefanto", "Kanguruo", "Zebro", "Pelikano", "Leopardo", "Alko", "Krokodilo", "Rinoceronto", "Hipopotamo", "Foko", "Meduzo", "Skorpio", "Manto", "Oceloto", "Kamelo", "Lamo", "Hieno", "Kormorano", "Iguano", "Vombato", "Kapibaro", "Tapiro", "Lemuro", "Surikato", "Antilopo", "Ardeo", "Reno", "Melo", "Marteso", "Ibekso", "Belugo", "Kivio", "Marmoto", "Pufino", "Cikonio", "Cikonio", "Kojoto", "Kojoto", "Kojoto", "Kojoto", "Kojoto", "Erinaco", "Erinaco", "Erinaco", "Erinaco", "Erinaco", "Sciuro", "Fureto", "Mustelo", "Struto", "Kukolo"])
        self.assertEqual(rel_data["current_version"], "2026.84.0")
        self.assertEqual(rel_data["current_codename"], "Kukolo")

        for cl_path in (
            REPO_ROOT / "CHANGELOG.md",
            REPO_ROOT / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "CHANGELOG.md",
            REPO_ROOT / "archiso" / "airootfs" / "usr" / "share" / "doc" / "kosmio" / "CHANGELOG.md",
        ):
            self.assertTrue(cl_path.exists(), f"Changelog fehlt: {cl_path}")
            txt = cl_path.read_text(encoding="utf-8")
            for ver in ("2026.1.0", "2026.45.0", "2026.83.0", "2026.84.0", "Kukolo"):
                self.assertIn(ver, txt)

        about_html = (REPO_ROOT / "docs" / "about-preview.html").read_text(encoding="utf-8")
        self.assertIn("Changelog", about_html)
        self.assertIn("2026.41.1", about_html)
        self.assertIn("Koalo", about_html)

        # Audit-Invarianten prüfen: keine doppelten oder veralteten Pakete
        pkg_lines = [l.strip() for l in (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8").splitlines() if l.strip() and not l.strip().startswith("#")]
        self.assertEqual(len(pkg_lines), len(set(pkg_lines)), "Doppelte Pakete in packages.x86_64 gefunden!")
        for obsolete in ("cosmic-term", "cosmic-edit", "bridge-utils", "xf86-video-vmware", "lib32-gst-plugins-base", "lib32-gst-plugins-good", "lib32-gst-plugins-base-libs"):
            self.assertNotIn(obsolete, pkg_lines)
        self.assertIn("cosmic-terminal", pkg_lines)
        self.assertIn("cosmic-text-editor", pkg_lines)
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertNotIn("pacman -Qp --print-format", build_sh)
        self.assertIn("*._build_iso_image*", build_sh)

    def test_18_dosbox_lutris_and_lucasarts_support(self) -> None:
        retro = REPO_ROOT / "tools" / "kosmio-retro" / "kosmio_retro.py"
        self.assertTrue(retro.exists())
        self.assertTrue((REPO_ROOT / "gaming" / "dosbox" / "dosbox-kosmio.conf").exists())
        scripts = list((REPO_ROOT / "gaming" / "lutris-scripts").glob("*.yaml"))
        self.assertGreaterEqual(len(scripts), 8)
        for args in (
            ["list"],
            ["status"],
            ["--dry-run", "lutris-install", "lucasarts-monkey-island-trilogy"],
            ["--dry-run", "dosbox"],
            ["--dry-run", "scummvm"],
        ):
            res = subprocess.run([sys.executable, str(retro), "--repo-root", str(REPO_ROOT), *args], capture_output=True, text=True, check=True)
            self.assertEqual(res.returncode, 0)

    def test_19_mailcraft_integration(self) -> None:
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-mailcraft" / "PKGBUILD").exists())
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("mailcraft-bin", build_sh)
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_containers.py"), "--dry-run", "setup-mailcraft"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("MailCraft", res.stdout)

    def test_20_dev_and_creative_studio_profiles(self) -> None:
        prof = REPO_ROOT / "tools" / "kosmio-profiles" / "kosmio_profiles.py"
        self.assertTrue(prof.exists())
        for args in (["status"], ["--dry-run", "install", "dev"], ["--dry-run", "install", "creative"]):
            res = subprocess.run([sys.executable, str(prof), *args], capture_output=True, text=True, check=True)
            self.assertEqual(res.returncode, 0)
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "delfeno.png").exists())

    def test_21_wireguard_client_gui(self) -> None:
        wg = REPO_ROOT / "tools" / "kosmio-wireguard" / "kosmio_wireguard_gui.py"
        self.assertTrue(wg.exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-wireguard" / "kosmio-wireguard.desktop").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "strigo.png").exists())
        res = subprocess.run([sys.executable, str(wg), "--cli"], capture_output=True, text=True, check=True)
        self.assertIn("WireGuard", res.stdout)
        with tempfile.TemporaryDirectory() as td:
            sample = Path(td) / "office.conf"
            sample.write_text("[Interface]\nPrivateKey = AAAA\nAddress = 10.0.0.2/24\n[Peer]\nEndpoint = vpn.local:51820\nAllowedIPs = 0.0.0.0/0\n", encoding="utf-8")
            imp = subprocess.run([sys.executable, str(wg), "--dry-run", "--import-conf", str(sample)], capture_output=True, text=True, check=True)
            self.assertIn("DRY-RUN", imp.stdout)
            prev = Path(td) / "wg.html"
            subprocess.run([sys.executable, str(wg), "--export-preview", str(prev)], capture_output=True, text=True, check=True)
            self.assertIn("WireGuard Tunnel", prev.read_text(encoding="utf-8"))

    def test_22_first_launch_ready_and_defaults(self) -> None:
        # 1. AppArmor LSM Kernel-Parameter für Snap in allen Bootloadern prüfen
        for p in (
            REPO_ROOT / "archiso" / "efiboot" / "loader" / "entries" / "01-kosmio-linux.conf",
            REPO_ROOT / "archiso" / "syslinux" / "archiso_sys-linux.cfg",
            REPO_ROOT / "installer" / "kosmio-install.sh",
        ):
            self.assertIn("apparmor", p.read_text(encoding="utf-8"), f"AppArmor LSM fehlt in {p}")

        # 2. Systemweite Standard-Apps (Vivaldi + MailCraft)
        mime = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "xdg" / "mimeapps.list").read_text(encoding="utf-8")
        self.assertIn("x-scheme-handler/http=vivaldi-stable.desktop", mime)
        self.assertIn("x-scheme-handler/https=vivaldi-stable.desktop", mime)
        self.assertIn("x-scheme-handler/mailto=mailcraft.desktop", mime)
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").exists())

        # 3. Waydroid Image-Downloader Check-Only & First-Boot Service
        wd_dl = REPO_ROOT / "tools" / "kosmio-subsystems" / "download_waydroid_images.py"
        self.assertTrue(wd_dl.exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-waydroid-firstboot.service").exists())
        res = subprocess.run([sys.executable, str(wd_dl), "--out-dir", "/tmp/wd", "--check-only"], capture_output=True, text=True, check=True)
        self.assertIn("GAPPS.json", res.stdout)

        # 4. Neues Bootscreen-Tier Linko (Luchs)
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "linko.png").exists())

    def test_23_ios_idroid_aarch64_subsystem(self) -> None:
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-subsystems" / "idroid-arm64-vm-template.xml").exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-subsystems" / "idroid-guest-bootstrap.sh").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "falko.png").exists())
        xml = ks.render_idroid_vm_xml(
            vm_name="test-idroid",
            disk_path=Path("/var/lib/kosmio/vms/ios/test.qcow2"),
            arm64_iso=Path("/var/lib/kosmio/vms/ios/arm64.iso"),
            ram_mb=8192,
            cpus=4,
        )
        self.assertIn("qemu-system-aarch64", xml)
        self.assertIn("QEMU_EFI.fd", xml)
        self.assertIn("accel3d='yes'", xml)
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_subsystems.py"), "--dry-run", "ios", "vm-setup", "--name", "demo-ios"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("aarch64", res.stdout)

    def test_24_bluetooth_and_4g_5g_wwan_support(self) -> None:
        radio = REPO_ROOT / "tools" / "kosmio-radio" / "kosmio_radio.py"
        self.assertTrue(radio.exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "bluetooth" / "main.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "modprobe.d" / "kosmio-bt-wwan.conf").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "leono.png").exists())
        for args in (["status"], ["--dry-run", "fcc-unlock"], ["--dry-run", "connect-wwan", "--apn", "telekom"]):
            res = subprocess.run([sys.executable, str(radio), *args], capture_output=True, text=True, check=True)
            self.assertEqual(res.returncode, 0)
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("ModemManager.service", build_sh)

    def test_25_light_dark_wallpapers_and_surface_themes(self) -> None:
        theme_tool = REPO_ROOT / "tools" / "kosmio-theme" / "kosmio_theme.py"
        cat_path = REPO_ROOT / "tools" / "kosmio-theme" / "themes_catalog.json"
        self.assertTrue(theme_tool.exists())
        self.assertTrue(cat_path.exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-theme" / "kosmio-theme.desktop").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "tigro.png").exists())

        expected_styles = [
            "macos-x", "classic-macos", "windows-98", "windows-2000", "windows-xp", "windows-vista",
            "windows-7", "windows-8", "windows-10", "windows-11", "ubuntu",
        ]
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        self.assertEqual([t["id"] for t in cat["themes"]], expected_styles)

        wp_themes_root = REPO_ROOT / "wallpapers" / "themes"
        for style in expected_styles:
            for mode in ("light", "dark"):
                for res_tag in ("3840x2160", "3440x1440"):
                    img = wp_themes_root / style / mode / f"kosmio-{style}-{mode}-{res_tag}.jpg"
                    self.assertTrue(img.exists(), f"Wallpaper fehlt: {img}")
                    self.assertGreater(img.stat().st_size, 10_000, f"Wallpaper zu klein: {img}")

        r_list = subprocess.run(
            [sys.executable, str(theme_tool), "--repo-root", str(REPO_ROOT), "list"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("windows-98", r_list.stdout)
        self.assertIn("windows-2000", r_list.stdout)
        self.assertIn("macos-x", r_list.stdout)

        r_dark = subprocess.run(
            [sys.executable, str(theme_tool), "--repo-root", str(REPO_ROOT), "--dry-run", "apply", "windows-98", "--mode", "dark", "--resolution", "3440x1440"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("kosmio-windows-98-dark-3440x1440.jpg", r_dark.stdout)

        r_light = subprocess.run(
            [sys.executable, str(theme_tool), "--repo-root", str(REPO_ROOT), "--dry-run", "apply", "macos-x", "--mode", "light"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("kosmio-macos-x-light-3840x2160.jpg", r_light.stdout)

        r_wp = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-wallpaper" / "kosmio_wallpaper.py"),
             "--base-dir", str(REPO_ROOT / "wallpapers"), "--mode", "dark", "--resolution", "3440x1440", "--dry-run", "set", "windows-2000"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("kosmio-windows-2000-dark-3440x1440.jpg", r_wp.stdout)

        # Auch ohne --mode müssen windows-98 & windows-2000 auf reale Theme-JPEGs auflösen
        r_wp_nomode = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "kosmio-wallpaper" / "kosmio_wallpaper.py"),
             "--base-dir", str(REPO_ROOT / "wallpapers"), "--resolution", "3840x2160", "--dry-run", "set", "windows-98"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("kosmio-windows-98-dark-3840x2160.jpg", r_wp_nomode.stdout)

        # Sicherstellen, dass kosmio_theme.py GTK4 gtk.css @import & Adw.HeaderBar enthält
        theme_src = theme_tool.read_text(encoding="utf-8")
        self.assertIn('@import url("kosmio-theme.css");', theme_src)
        self.assertIn("Adw.HeaderBar", theme_src)

        with tempfile.TemporaryDirectory() as td:
            prev = Path(td) / "themes.html"
            subprocess.run(
                [sys.executable, str(theme_tool), "--repo-root", str(REPO_ROOT), "--export-preview", str(prev)],
                capture_output=True, text=True, check=True,
            )
            html_txt = prev.read_text(encoding="utf-8")
            self.assertIn("Windows 98", html_txt)
            self.assertIn("Windows 2000", html_txt)
            self.assertIn("Dark Mode", html_txt)
            self.assertIn("Light Mode", html_txt)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("kosmio-theme", build_sh)
        self.assertIn("themes_catalog.json", build_sh)

    def test_26_kosmio_control_center_gui_and_warning_cleanup(self) -> None:
        ctrl = REPO_ROOT / "tools" / "kosmio-control" / "kosmio_control.py"
        desk = REPO_ROOT / "tools" / "kosmio-control" / "kosmio-control.desktop"
        self.assertTrue(ctrl.exists())
        self.assertTrue(desk.exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "cervo.png").exists())

        r_cli = subprocess.run(
            [sys.executable, "-W", "error", str(ctrl), "--repo-root", str(REPO_ROOT), "--cli"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("Kosmio Control Center", r_cli.stdout)
        self.assertIn("Multi-OS Subsysteme", r_cli.stdout)
        self.assertIn("Themes & Wallpapers", r_cli.stdout)

        r_json = subprocess.run(
            [sys.executable, "-W", "error", str(ctrl), "--repo-root", str(REPO_ROOT), "--status-json"],
            capture_output=True, text=True, check=True,
        )
        st = json.loads(r_json.stdout)
        self.assertEqual(st["sections"], 7)
        self.assertEqual(st["themes_count"], 11)
        self.assertEqual(st["copyright"], "Copyright © 2026 Thomas Müller (itm)")

        with tempfile.TemporaryDirectory() as td:
            prev = Path(td) / "control.html"
            subprocess.run(
                [sys.executable, "-W", "error", str(ctrl), "--repo-root", str(REPO_ROOT), "--export-preview", str(prev)],
                capture_output=True, text=True, check=True,
            )
            htxt = prev.read_text(encoding="utf-8")
            self.assertIn("Kosmio Control Center", htxt)
            self.assertIn("Copyright &copy; 2026 Thomas Müller (itm)", htxt)
            self.assertIn("kukolo.png", htxt)

        # Prüfen, dass alle Build- & kosmetischen Warning-Quellen bereinigt sind
        self.assertEqual((REPO_ROOT / "archiso" / "airootfs" / "etc" / "vconsole.conf").read_text(encoding="utf-8").strip().splitlines()[-1], "FONT=eurlatgr")
        self.assertNotIn("\nCheckSpace\n", (REPO_ROOT / "archiso" / "pacman.conf").read_text(encoding="utf-8"))
        self.assertIn("sha256sums=()", (REPO_ROOT / "pkgbuilds" / "kosmio-rustdesk" / "PKGBUILD").read_text(encoding="utf-8"))
        self.assertIn("/run/archiso", (REPO_ROOT / "archiso" / "airootfs" / "root" / "customize_airootfs.sh").read_text(encoding="utf-8"))
        self.assertIn("6fbaf188-05e0-496a-9885-d6ddfdb4e03e", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "bluetooth" / "main.conf").read_text(encoding="utf-8"))
        mk_conf = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf").read_text(encoding="utf-8")
        self.assertIn("MODULES=(btrfs xhci_pci thunderbolt)", mk_conf)
        self.assertNotIn("nvidia_uvm", mk_conf)
        self.assertIn("warning: data remaining", (REPO_ROOT / "tools" / "kosmio-secureboot" / "kosmio_secureboot.py").read_text(encoding="utf-8"))
        self.assertIn("auto-key-retrieve", (REPO_ROOT / "docker" / "Dockerfile.builder").read_text(encoding="utf-8"))
        self.assertIn("run_makepkg_clean", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))
        self.assertIn("kosmio-control", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))

    def test_27_classic_macos_ppc_m68k_and_platinum_theme(self) -> None:
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-subsystems" / "classic-mac-ppc-template.xml").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "jaguaro.png").exists())

        xml = ks.render_classic_mac_ppc_xml(
            vm_name="test-macos9",
            disk_path=Path("/var/lib/kosmio/vms/classic-macos/test.qcow2"),
            macos9_iso=Path("/var/lib/kosmio/vms/classic-macos/MacOS922.iso"),
            ram_mb=512,
        )
        self.assertIn("qemu-system-ppc", xml)
        self.assertIn("mac99", xml)
        self.assertIn("sungem", xml)

        sub_bin = str(REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_subsystems.py")
        for args in (
            ["classic-mac", "status"],
            ["--dry-run", "classic-mac", "setup-ppc", "--name", "demo-os9"],
            ["--dry-run", "classic-mac", "setup-68k", "--name", "demo-sys7"],
            ["macos", "status"],
        ):
            r = subprocess.run([sys.executable, "-W", "error", sub_bin, *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

        for mode in ("light", "dark"):
            for res_tag in ("3840x2160", "3440x1440"):
                wp = REPO_ROOT / "wallpapers" / "themes" / "classic-macos" / mode / f"kosmio-classic-macos-{mode}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Classic Mac OS Wallpaper fehlt: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("classic-mac-ppc-template.xml", build_sh)

    def test_28_dual_edition_luks_tpm2_timemachine_privacy_welcome(self) -> None:
        # 1. Dual-Edition ISO (full & slim)
        self.assertTrue((REPO_ROOT / "archiso" / "slim-exclude.txt").exists())
        self.assertIn("$Edition", (REPO_ROOT / "build-iso.ps1").read_text(encoding="utf-8"))
        self.assertIn("-Edition slim", (REPO_ROOT / "build-iso.ps1").read_text(encoding="utf-8"))
        self.assertIn("KOSMIO_EDITION", (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8"))
        self.assertIn("--edition", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))

        # 2. LUKS2 + TPM2 Auto-Unlock & Recovery-Key
        self.assertIn("tpm2-tss", (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8"))
        self.assertIn("sd-encrypt", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf").read_text(encoding="utf-8"))
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("systemd-cryptenroll", inst_sh)
        self.assertIn("kosmio-luks-recovery.txt", inst_sh)
        inst_html = (REPO_ROOT / "docs" / "installer-preview.html").read_text(encoding="utf-8")
        self.assertIn("LUKS2", inst_html)
        self.assertIn("TPM2", inst_html)

        # 3. Btrfs-Zeitreise & Privacy/Firewall Center
        tm = str(REPO_ROOT / "tools" / "kosmio-timemachine" / "kosmio_timemachine.py")
        pr = str(REPO_ROOT / "tools" / "kosmio-privacy" / "kosmio_privacy.py")
        for cmd in (
            [sys.executable, "-W", "error", tm, "status", "--json"],
            [sys.executable, "-W", "error", tm, "--dry-run", "create", "--desc", "Test"],
            [sys.executable, "-W", "error", pr, "status", "--json"],
            [sys.executable, "-W", "error", pr, "--dry-run", "dns", "quad9"],
            [sys.executable, "-W", "error", pr, "--dry-run", "mac-random", "on"],
        ):
            r = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

        # 4. Kosmio Welcome Assistent (Desktop First-Launch + Startmenü neben KCC)
        wbin = str(REPO_ROOT / "tools" / "kosmio-welcome" / "kosmio_welcome.py")
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-welcome" / "kosmio-welcome.desktop").exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-welcome" / "kosmio-welcome-autostart.desktop").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "orko.png").exists())
        rw = subprocess.run([sys.executable, "-W", "error", wbin, "--repo-root", str(REPO_ROOT), "--cli"], capture_output=True, text=True, check=True)
        self.assertIn("Kosmio OS Welcome Assistent", rw.stdout)
        with tempfile.TemporaryDirectory() as td:
            wp = Path(td) / "welcome.html"
            subprocess.run([sys.executable, "-W", "error", wbin, "--repo-root", str(REPO_ROOT), "--export-preview", str(wp)], capture_output=True, text=True, check=True)
            self.assertIn("Kosmio Control Center", wp.read_text(encoding="utf-8"))

        # 5. Waydroid curl + cache fix & docker-desktop conflict / !debug fix
        wd_src = (REPO_ROOT / "tools" / "kosmio-subsystems" / "download_waydroid_images.py").read_text(encoding="utf-8")
        self.assertIn("--speed-limit", wd_src)
        self.assertIn("--cache-dir", wd_src)
        bsh_src = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("OPTIONS+=(!debug)", bsh_src)
        self.assertIn("*-debug-*.pkg.tar.*", bsh_src)
        self.assertIn("/^docker-compose$/d; /^docker-buildx$/d", bsh_src)
        self.assertIn("_kosmio_mem_mb", (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8"))
        self.assertIn("'-processors' '4'", (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8"))
        # Live-Boot-Fixes prüfen: kein systemd-firstboot, cosmic-greeter-daemon, VMware-COSMIC-Render-Fallback & moderne bootmodes
        self.assertIn("systemd-firstboot.service", bsh_src)
        self.assertIn("getty@tty1.service", bsh_src)
        self.assertIn("cosmic-greeter-daemon.service", bsh_src)
        self.assertIn("cosmic-icon-theme", (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8"))
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for font_pkg in (
            "ttf-carlito", "ttf-caladea", "ttf-croscore", "noto-fonts-extra",
            "inter-font", "ttf-ubuntu-font-family", "ttf-roboto", "ttf-opensans",
            "ttf-ibm-plex", "ttf-jetbrains-mono-nerd", "ttf-firacode-nerd",
            "ttf-cascadia-code-nerd", "otf-font-awesome", "terminus-font",
        ):
            self.assertIn(font_pkg, pkgs_txt)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "cosmic-greeter.service.d" / "10-kosmio-plymouth-vm.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "profile.d" / "kosmio-vm-graphics.sh").exists())
        self.assertIn("'uefi.systemd-boot'", (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8"))
        self.assertIn("systemd-sysusers.service", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-live-setup.service").read_text(encoding="utf-8"))
        self.assertIn("getent group", (REPO_ROOT / "archiso" / "airootfs" / "root" / "customize_airootfs.sh").read_text(encoding="utf-8"))

    def test_29_coexistence_subsystems_usb3_thunderbolt_usb4(self) -> None:
        # 1. Dual-Boot / Koexistenz & 6 explizite OS-Subsysteme im Installer
        inst_html = (REPO_ROOT / "docs" / "installer-preview.html").read_text(encoding="utf-8")
        for token in ("Koexistenz", "Dual-Boot", "Classic Mac OS", "DOSBox", "iOS / iDroid", "coexistGb"):
            self.assertIn(token, inst_html)
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        for token in ('INSTALL_MODE', 'coexist', 'ENABLE_CLASSIC_MACOS', 'ENABLE_DOSBOX', 'ENABLE_IOS', 'os-prober'):
            self.assertIn(token, inst_sh)

        # 2. USB 3.x (xHCI/UAS), Thunderbolt 3/4 & USB4
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("bolt", "ntfs-3g", "os-prober", "udisks2", "gvfs-mtp"):
            self.assertIn(p, pkgs_txt)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "modules-load.d" / "kosmio-usb-thunderbolt.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "udev" / "rules.d" / "50-kosmio-usb-thunderbolt.rules").exists())
        self.assertIn("xhci_pci thunderbolt", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf").read_text(encoding="utf-8"))
        self.assertIn("bolt.service", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))
        self.assertIn("graphical.target.wants/cosmic-greeter.service", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "kondoro.png").exists())

        utb = str(REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_usb_tb.py")
        for args in (["status", "--json"], ["--dry-run", "list"], ["--dry-run", "authorize-all"]):
            r = subprocess.run([sys.executable, "-W", "error", utb, *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

    def test_30_discord_hdmi_capture_and_obs_av1_nvenc(self) -> None:
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("discord", "v4l-utils", "pipewire-v4l2", "vpl-gpu-rt", "libvpl", "svt-av1", "dav1d", "aom", "pv"):
            self.assertIn(p, pkgs_txt)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "modules-load.d" / "kosmio-capture.conf").exists())
        udev_txt = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "udev" / "rules.d" / "60-kosmio-hdmi-capture.rules").read_text(encoding="utf-8")
        for vid in ("0fd9", "07ca", "2935", "1edb", "534d", "1532", "3842"):
            self.assertIn(vid, udev_txt)
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "pumo.png").exists())

        obs_tool = str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_obs_setup.py")
        for args in (
            ["status", "--json"],
            ["--dry-run", "list-capture"],
            ["--dry-run", "configure-obs", "--encoder", "nvenc-av1"],
            ["--dry-run", "configure-obs", "--encoder", "nvenc-new"],
            ["--dry-run", "configure-obs", "--encoder", "intel-av1"],
            ["--dry-run", "configure-obs", "--encoder", "amd-av1"],
        ):
            r = subprocess.run([sys.executable, "-W", "error", obs_tool, *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

    def test_31_storage_refs_veracrypt_bitwarden_audio_cable_and_wiring(self) -> None:
        # 1. Pakete: VeraCrypt, Bitwarden, qpwgraph, mtools, exfatprogs, polkit-gnome, memtest86+, edk2-shell
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("veracrypt", "bitwarden", "qpwgraph", "mtools", "exfatprogs", "polkit-gnome", "memtest86+", "memtest86+-efi", "edk2-shell"):
            self.assertIn(p, pkgs_txt)

        # 2. ReFS, NTFS, FAT32 & VeraCrypt Storage-Backend + OpenReFS PKGBUILD + UDisks2
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-refs" / "PKGBUILD").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "modules-load.d" / "kosmio-filesystems.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "udisks2" / "mount_options.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "xdg" / "autostart" / "kosmio-polkit-agent.desktop").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "kastoro.png").exists())

        st_tool = str(REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_storage.py")
        for args in (
            ["status", "--json"],
            ["--dry-run", "mount", "--fs", "ntfs", "--device", "/dev/sdb1", "--mountpoint", "/mnt/ntfs"],
            ["--dry-run", "mount", "--fs", "fat32", "--device", "/dev/sdb2", "--mountpoint", "/mnt/fat32"],
            ["--dry-run", "mount", "--fs", "refs", "--device", "/dev/sdb3", "--mountpoint", "/mnt/refs"],
            ["--dry-run", "setup-refs"],
            ["--dry-run", "veracrypt", "mount", "--image", "vault.hc", "--mountpoint", "/mnt/vc"],
            ["--dry-run", "veracrypt", "create", "--image", "vault.hc", "--size-mb", "64", "--filesystem", "ntfs"],
        ):
            r = subprocess.run([sys.executable, "-W", "error", st_tool, *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

        # 3. Virtual Audio Cable Backend (PipeWire)
        ac_tool = str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_audio_cable.py")
        for args in (
            ["status", "--json"],
            ["--dry-run", "presets"],
            ["--dry-run", "create", "StreamMix"],
            ["--dry-run", "connect", "kosmio_cable_a:monitor_FL", "obs:input_FL"],
        ):
            r = subprocess.run([sys.executable, "-W", "error", ac_tool, *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung: Secure Boot Repack Stamp, Syslinux releng-Menü, Installer Shrink/Profiles/LUKS/Snapper, Upgrade plan & root=, KCC ohne altes --dry-run
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn("build._build_buildmode_iso", build_sh)
        self.assertIn("iso._build_iso_image", build_sh)
        self.assertIn("UI menu.c32", (REPO_ROOT / "archiso" / "syslinux" / "archiso_head.cfg").read_text(encoding="utf-8"))
        self.assertIn("whichsys.c32", (REPO_ROOT / "archiso" / "syslinux" / "syslinux.cfg").read_text(encoding="utf-8"))
        self.assertTrue((REPO_ROOT / "archiso" / "efiboot" / "loader" / "entries" / "03-kosmio-verbose.conf").exists())
        self.assertIn("suffix.lower() == \".efi\"", (REPO_ROOT / "tools" / "kosmio-secureboot" / "kosmio_secureboot.py").read_text(encoding="utf-8"))
        # Kein systemd-Deadlock vor cosmic-greeter (Job 228 Fix)
        self.assertIn("--no-block", (REPO_ROOT / "tools" / "kosmio-virt" / "kosmio_virt.py").read_text(encoding="utf-8"))
        self.assertIn("TimeoutStartSec=10s", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-virt-guest.service").read_text(encoding="utf-8"))
        self.assertNotIn("plymouth-quit.service", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "cosmic-greeter.service.d" / "10-kosmio-plymouth-vm.conf").read_text(encoding="utf-8"))
        self.assertIn(".live-initialized", (REPO_ROOT / "archiso" / "airootfs" / "root" / "customize_airootfs.sh").read_text(encoding="utf-8"))
        # Live-ISO Auto-Login (greetd [initial_session]) & automatisches sudo -i / Polkit-Auth (sauber entfernt im Zielsystem!)
        cust_sh = (REPO_ROOT / "archiso" / "airootfs" / "root" / "customize_airootfs.sh").read_text(encoding="utf-8")
        self.assertIn("[initial_session]", cust_sh)
        self.assertIn("Defaults:kosmio !requiretty", cust_sh)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "polkit-1" / "rules.d" / "49-kosmio-live-installer.rules").exists())
        self.assertIn('["sudo", "-n", "-i"', (REPO_ROOT / "installer" / "kosmio_installer_gui.py").read_text(encoding="utf-8"))
        self.assertIn("kosmio-storage", build_sh)
        self.assertIn("kosmio-audio-cable", build_sh)
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        for tok in ("ntfsresize", "resize2fs", "ENABLE_DEV", "ENABLE_CREATIVE", "ENABLE_GAMING", "ENABLE_NVIDIA_KMS", "snapper --no-dbus", "sd-encrypt", "49-kosmio-live-installer.rules", ".kosmio-installed", "/mnt/usr/lib/modules/${KVER}/vmlinuz", "kosmio-slot-a-fallback.conf", "umount -R /mnt"):
            self.assertIn(tok, inst_sh)
        upg_tool = str(REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py")
        r_plan = subprocess.run([sys.executable, "-W", "error", upg_tool, "--repo-root", str(REPO_ROOT), "plan", "--dry-run"], capture_output=True, text=True, check=True)
        self.assertIn("DRY-RUN", r_plan.stdout)
        self.assertIn("extract_root_kernel_params", (REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py").read_text(encoding="utf-8"))
        self.assertIn("query_live_wg_stats", (REPO_ROOT / "tools" / "kosmio-wireguard" / "kosmio_wireguard_gui.py").read_text(encoding="utf-8"))
        self.assertIn("_activate_obs_global_ini", (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_obs_setup.py").read_text(encoding="utf-8"))

    def test_32_hidpi_scaling_installer_and_desktop(self) -> None:
        # 1. kosmio-hidpi CLI & Berechnungslogik prüfen
        hidpi_path = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_hidpi.py"
        self.assertTrue(hidpi_path.exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-display" / "kosmio-hidpi-autostart.desktop").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "profile.d" / "kosmio-hidpi.sh").exists())

        for args in (["status", "--json"], ["--dry-run", "apply", "--scale", "auto"], ["--dry-run", "apply", "--scale", "175%", "--persist"]):
            r = subprocess.run([sys.executable, "-W", "error", str(hidpi_path), *args], capture_output=True, text=True, check=True)
            self.assertEqual(r.returncode, 0)

        sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-display"))
        import kosmio_hidpi as kh  # type: ignore

        self.assertEqual(kh.compute_recommended_scale(3840, 2160, 1.0), 1.75)
        self.assertEqual(kh.compute_recommended_scale(5120, 2160, 1.0), 2.0)
        self.assertEqual(kh.compute_recommended_scale(2560, 1440, 1.0), 1.25)
        self.assertEqual(kh.compute_recommended_scale(1920, 1080, 1.0), 1.0)
        self.assertEqual(kh.compute_recommended_scale(3840, 2160, 2.0), 2.0)
        self.assertEqual(kh.parse_scale_token("175%"), "1.75")
        parsed = kh.parse_cosmic_randr_output(
            "Virtual-1 (enabled)\n  Scale: 1.0\n  Modes:\n    3840x2160@60.000 (current)\n"
        )
        self.assertEqual(len(parsed), 1)
        self.assertEqual((parsed[0]["name"], parsed[0]["width"], parsed[0]["height"]), ("Virtual-1", 3840, 2160))

        # 2. Installer HiDPI Auto-Scaling, CSS & Backend-Übergabe prüfen
        sys.path.insert(0, str(REPO_ROOT / "installer"))
        import kosmio_installer_gui as ki  # type: ignore

        self.assertEqual(ki.compute_installer_ui_scale(3840, 2160, 1, "auto"), 1.75)
        self.assertEqual(ki.compute_installer_ui_scale(3840, 2160, 2, "auto"), 1.0)
        self.assertEqual(ki.compute_installer_ui_scale(2560, 1440, 1, "auto"), 1.25)
        self.assertEqual(ki.compute_installer_ui_scale(1920, 1080, 1, "150%"), 1.5)
        css = ki.build_installer_hidpi_css(1.75)
        self.assertIn("window.kosmio-installer", css)
        self.assertIn("18.4pt", css)
        self.assertIn("display_scale", ki.InstallConfig.__dataclass_fields__)

        # 3. Verdrahtung in Installer-Backend, .desktop, build-iso.sh, profiledef.sh & HTML-Vorschau
        self.assertIn("DISPLAY_SCALE", (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8"))
        self.assertIn("/mnt/etc/kosmio/hidpi.conf", (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8"))
        self.assertIn("--scale auto", (REPO_ROOT / "installer" / "kosmio-installer.desktop").read_text(encoding="utf-8"))
        self.assertIn("kosmio-hidpi", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))
        self.assertIn("kosmio-hidpi-autostart.desktop", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))
        self.assertIn("/usr/local/bin/kosmio-hidpi", (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8"))
        self.assertIn("displayScale", (REPO_ROOT / "docs" / "installer-preview.html").read_text(encoding="utf-8"))
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "lutro.png").exists())

        # 4. Regressions-Schutz aus dem 3-Pass-Skript-Audit (Systemd-Zyklen, LUKS-Keyfile, Fallback-Preset, Upgrade /boot-Bind)
        hc_unit = (REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio-healthcheck.service").read_text(encoding="utf-8")
        self.assertNotIn("After=multi-user.target", hc_unit)
        self.assertIn("WantedBy=graphical.target", hc_unit)
        wd_unit = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-waydroid-firstboot.service").read_text(encoding="utf-8")
        self.assertNotIn("After=dev-binderfs.mount local-fs.target graphical.target", wd_unit)
        self.assertIn("WantedBy=graphical.target", wd_unit)
        self.assertIn("--bind=/boot", (REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py").read_text(encoding="utf-8"))
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("PRESETS=('default' 'fallback')", inst_sh)
        self.assertIn("LUKS_KEY_TMP1", inst_sh)
        self.assertIn("ISO_GLOB=", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))

    def test_33_fido2_backup_proaudio_and_gaming_vr_suite(self) -> None:
        # 1. Offizielle Arch extra-Pakete für alle 6 neuen Module
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "pam-u2f", "libfido2", "yubikey-manager", "pcsclite", "ccid",
            "restic", "borg", "rclone",
            "realtime-privileges", "ardour", "carla", "calf", "lsp-plugins", "yabridge", "yabridgectl",
            "retroarch", "retroarch-assets-xmb", "libretro-core-info", "libretro-snes9x",
            "libretro-mgba", "libretro-genesis-plus-gx", "moonlight-qt", "openxr", "android-tools",
        ):
            self.assertIn(p, pkgs_txt)

        # 2. System-Konfigs (Realtime Limits, Pro-Audio Sysctl, Sunshine/VR udev) & Bootscreen Kolibro
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "security" / "limits.d" / "99-kosmio-realtime.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "sysctl.d" / "90-kosmio-proaudio.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "udev" / "rules.d" / "65-kosmio-sunshine-vr.rules").exists())
        self.assertTrue((REPO_ROOT / "bootscreen" / "assets" / "animals" / "kolibro.png").exists())

        # 3. Alle 4 neuen CLI/Backend-Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-security" / "kosmio_fido2.py", [
                ["status", "--json"], ["--dry-run", "enroll-login"], ["--dry-run", "enroll-luks"], ["--dry-run", "enable-pcscd"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-backup" / "kosmio_backup.py", [
                ["status", "--json"], ["--dry-run", "init", "--engine", "restic", "--repo", "/mnt/nas/backup"],
                ["--dry-run", "run"], ["--dry-run", "snapshots"], ["--dry-run", "schedule", "--interval", "daily"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_proaudio.py", [
                ["status", "--json"], ["--dry-run", "apply-profile", "--profile", "ultra-low"],
                ["--dry-run", "apply-profile", "--profile", "studio"], ["--dry-run", "tune-system"], ["--dry-run", "sync-vst"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gaming.py", [
                ["status", "--json"], ["--dry-run", "setup-heroic"], ["--dry-run", "setup-retroarch"],
                ["--dry-run", "setup-sunshine", "--encoder", "auto"], ["--dry-run", "launch-moonlight"],
                ["--dry-run", "setup-vr", "--runtime", "wivrn"], ["--dry-run", "setup-vr", "--runtime", "alvr"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh, Installer & Control Center
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-fido2", "kosmio-backup", "kosmio-proaudio", "kosmio-gaming"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("pcscd.socket", build_sh)
        self.assertIn("heroic-games-launcher-bin", build_sh)
        self.assertIn("ENABLE_PROAUDIO", (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8"))
        self.assertIn("ENABLE_FIDO2", (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8"))

    def test_34_ai_print_power_display_diag_meshvpn_shield_and_fenikso(self) -> None:
        # 1. Alle 22 offiziellen Arch extra-Pakete für die 7 neuen Module
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "ollama",
            "cups", "cups-pdf", "cups-browsed", "avahi", "nss-mdns",
            "sane", "sane-airscan", "simple-scan", "system-config-printer",
            "power-profiles-daemon", "upower", "acpi",
            "colord", "wlsunset",
            "smartmontools", "nvme-cli", "lm_sensors", "stress-ng",
            "tailscale", "zerotier-one", "usbguard", "clamav",
        ):
            self.assertIn(p, pkgs_txt)

        # 2. Handgefertigtes Neon-Artwork für Fenikso (mind. 20 KB PNG)
        fenikso_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "fenikso.png"
        self.assertTrue(fenikso_png.exists())
        self.assertGreater(fenikso_png.stat().st_size, 20000)

        # 3. Alle 7 neuen Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-ai" / "kosmio_ai.py", [
                ["status", "--json"], ["--dry-run", "setup-gpu"], ["--dry-run", "pull-model", "--model", "llama3.2"], ["--dry-run", "setup-webui"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_print.py", [
                ["status", "--json"], ["--dry-run", "enable"], ["--dry-run", "discover"], ["--dry-run", "gui", "--tool", "printer"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_power.py", [
                ["status", "--json"], ["--dry-run", "profile", "--mode", "performance"], ["--dry-run", "battery-limit", "--percent", "80"], ["--dry-run", "gpu-mode", "--mode", "hybrid"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-display" / "kosmio_display_pro.py", [
                ["status", "--json"], ["--dry-run", "nightlight", "--state", "on", "--temp", "3500"], ["--dry-run", "hdr", "--state", "on"], ["--dry-run", "icc", "--profile", "srgb.icc"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_diag.py", [
                ["status", "--json"], ["--dry-run", "smart"], ["--dry-run", "sensors"], ["--dry-run", "stress", "--seconds", "10"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-security" / "kosmio_meshvpn.py", [
                ["status", "--json"], ["--dry-run", "tailscale", "up"], ["--dry-run", "zerotier", "enable"], ["--dry-run", "zerotier", "join", "--network", "8056c2e21c000001"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-security" / "kosmio_shield.py", [
                ["status", "--json"], ["--dry-run", "setup-usbguard"], ["--dry-run", "usb-list"], ["--dry-run", "update-db"], ["--dry-run", "scan"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh & kosmio-install.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-ai", "kosmio-print", "kosmio-power", "kosmio-display-pro", "kosmio-diag", "kosmio-meshvpn", "kosmio-shield"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("cups.socket", build_sh)
        self.assertIn("avahi-daemon.service", build_sh)
        self.assertIn("power-profiles-daemon.service", build_sh)
        self.assertIn("ENABLE_LOCAL_AI", (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8"))

    def test_35_airdrop_phone_bridge_ocr_pdf_wont_do_and_papilio(self) -> None:
        # 1. Offizielle Arch extra-Pakete für AirDrop/Phone-Bridge & Screenshot-OCR/PDF-Pro
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "kdeconnect", "tesseract", "tesseract-data-deu", "tesseract-data-eng",
            "pdfarranger", "evince", "grim", "slurp", "wl-clipboard",
        ):
            self.assertIn(p, pkgs_txt)

        # 2. Handgefertigtes Papilio Neon-Artwork + WONT_DO Liste dokumentiert
        papilio_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "papilio.png"
        self.assertTrue(papilio_png.exists())
        self.assertGreater(papilio_png.stat().st_size, 20000)
        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("NAS", wont_do)
        self.assertIn("Kubernetes", wont_do)

        # 3. Beide Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-share" / "kosmio_share.py", [
                ["status", "--json"], ["--dry-run", "open-firewall"], ["--dry-run", "setup-localsend"],
                ["--dry-run", "pair-phone"], ["--dry-run", "send", "--file", "demo.pdf"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_ocr_pdf.py", [
                ["status", "--json"], ["--dry-run", "screenshot-ocr"],
                ["--dry-run", "ocr-image", "--input", "demo.png", "--copy"],
                ["--dry-run", "pdf-arrange"], ["--dry-run", "pdf-view"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh & Desktop-Starter
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-share", "kosmio-ocr-pdf"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("localsend-bin", build_sh)
        self.assertIn("kosmio-ocr-screenshot.desktop", build_sh)
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio-ocr-screenshot.desktop").exists())

    def test_36_rescue_updates_peripherals_clipboard_media_sandbox_kiosk_and_drako(self) -> None:
        # 1. Alle 11 offiziellen Arch extra-Pakete
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("fwupd", "openrgb", "piper", "libratbag", "solaar", "cliphist", "mpv", "vlc", "yt-dlp", "firejail", "cage"):
            self.assertIn(p, pkgs_txt)

        # 2. Handgefertigtes Drako Neon-Artwork, mpv.conf & WONT_DO Gast-Session
        drako_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "drako.png"
        self.assertTrue(drako_png.exists())
        self.assertGreater(drako_png.stat().st_size, 20000)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "mpv" / "mpv.conf").exists())
        self.assertIn("Gast-Session", (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8"))

        # 3. Alle 5 neuen Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-rescue" / "kosmio_rescue.py", [
                ["status", "--json"], ["--dry-run", "repair-boot"], ["--dry-run", "btrfs-scrub"], ["--dry-run", "scan-dualboot"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-updates" / "kosmio_updates.py", [
                ["status", "--json"], ["--dry-run", "check", "--notify"], ["--dry-run", "firmware-update"], ["--dry-run", "enable-notifier"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_peripherals.py", [
                ["status", "--json"], ["--dry-run", "openrgb"], ["--dry-run", "piper"], ["--dry-run", "solaar"],
                ["--dry-run", "configure-mpv"], ["--dry-run", "play", "--target", "demo.mkv"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_clipboard.py", [
                ["status", "--json"], ["--dry-run", "watch"], ["list"], ["--dry-run", "copy", "--id", "1"], ["--dry-run", "wipe"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-security" / "kosmio_sandbox.py", [
                ["status", "--json"], ["--dry-run", "run", "--app", "vivaldi-stable", "--private", "--no-net"],
                ["--dry-run", "kiosk", "--app", "vivaldi-stable", "--url", "https://kosmio-os.local", "--private"],
                ["--dry-run", "flatseal"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh & Autostart-Desktops
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-rescue", "kosmio-updates", "kosmio-peripherals", "kosmio-clipboard", "kosmio-sandbox"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("kosmio-cliphist-autostart.desktop", build_sh)
        self.assertIn("kosmio-update-notifier-autostart.desktop", build_sh)

    def test_37_zram_earlyoom_mastering_ergo_and_pegazo_artworks(self) -> None:
        # 1. Alle 14 offiziellen Arch extra-Pakete
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "zram-generator", "earlyoom", "7zip", "unrar", "btop", "baobab", "meld",
            "handbrake", "mkvtoolnix-gui", "mediainfo", "xournalpp", "calibre", "keyd", "orca",
        ):
            self.assertIn(p, pkgs_txt)

        # 2. System-Konfigs (ZRAM + EarlyOOM), WONT_DO & 4 handgefertigte Neon-Artworks (je > 100 KB)
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "zram-generator.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "default" / "earlyoom").exists())
        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("Multi-Kernel", wont_do)
        self.assertIn("FreeCAD", wont_do)
        for art in ("pegazo.png", "kastoro.png", "lutro.png", "kolibro.png"):
            ap = REPO_ROOT / "bootscreen" / "assets" / "animals" / art
            self.assertTrue(ap.exists(), f"Artwork fehlt: {art}")
            self.assertGreater(ap.stat().st_size, 100000, f"Artwork {art} ist noch kein hochauflösendes Neon-PNG")

        # 3. Alle 3 neuen Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-memory" / "kosmio_memory.py", [
                ["status", "--json"], ["--dry-run", "enable"], ["--dry-run", "disk-analyzer"],
                ["--dry-run", "monitor"], ["--dry-run", "diff"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_media_pro.py", [
                ["status", "--json"], ["--dry-run", "handbrake"], ["--dry-run", "mkvtoolnix"],
                ["--dry-run", "inspect", "--file", "demo.mkv"], ["--dry-run", "xournalpp"], ["--dry-run", "calibre"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-ergo" / "kosmio_ergo.py", [
                ["status", "--json"], ["--dry-run", "apply-keymap", "--profile", "capslock-esc-ctrl"],
                ["--dry-run", "apply-keymap", "--profile", "macos-shortcuts"],
                ["--dry-run", "apply-keymap", "--profile", "standard"],
                ["--dry-run", "orca", "--state", "on"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 4. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-memory", "kosmio-media-pro", "kosmio-ergo"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("earlyoom.service", build_sh)

    def test_38_rnnoise_cosmic_hotkeys_wont_do_and_cigno(self) -> None:
        # 1. Paket noise-suppression-for-voice, Default-Hotkeys, WONT_DO & Cigno Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        self.assertIn("noise-suppression-for-voice", pkgs_txt)
        skel_hk = REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "cosmic" / "com.system76.CosmicSettings.Shortcuts" / "v1" / "custom"
        self.assertTrue(skel_hk.exists())
        skel_txt = skel_hk.read_text(encoding="utf-8")
        for tok in ("kosmio-ocr-pdf", "kosmio-clipboard", "kosmio-control", "kosmio-sandbox"):
            self.assertIn(tok, skel_txt)
        self.assertIn("Web-App-Manager", (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8"))
        cigno_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "cigno.png"
        self.assertTrue(cigno_png.exists())
        self.assertGreater(cigno_png.stat().st_size, 100000)

        # 2. Beide Engines im Strict-Mode (-W error) & Dry-Run testen
        tool_checks = [
            (REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_rnnoise.py", [
                ["status", "--json"], ["--dry-run", "enable", "--vad", "50", "--channels", "mono"], ["--dry-run", "disable"],
            ]),
            (REPO_ROOT / "tools" / "kosmio-display" / "kosmio_hotkeys.py", [
                ["status", "--json"], ["list"], ["--dry-run", "apply"], ["--dry-run", "reset"],
            ]),
        ]
        for script, arg_sets in tool_checks:
            self.assertTrue(script.exists(), f"Engine fehlt: {script}")
            for args in arg_sets:
                r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-rnnoise", "kosmio-hotkeys"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_39_gamepad_tablet_disk_workshop_photo_privacy_and_korvo(self) -> None:
        # 1. Alle 8 offiziellen Arch extra-Pakete, udev-Regeln, WONT_DO & Korvo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("antimicrox", "libwacom", "evtest", "gparted", "gnome-disk-utility", "darktable", "perl-image-exiftool", "mat2"):
            self.assertIn(p, pkgs_txt)

        udev_rules = REPO_ROOT / "archiso" / "airootfs" / "etc" / "udev" / "rules.d" / "68-kosmio-controllers-tablets.rules"
        self.assertTrue(udev_rules.exists())
        udev_txt = udev_rules.read_text(encoding="utf-8")
        for vid in ("054c", "045e", "057e", "056a", "28bd", "256c"):
            self.assertIn(vid, udev_txt)

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        for excluded in ("Syncthing", "ShareX", "whisper.cpp", "LACT", "ddcutil"):
            self.assertIn(excluded, wont_do)

        korvo_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "korvo.png"
        self.assertTrue(korvo_png.exists())
        self.assertGreater(korvo_png.stat().st_size, 100000)

        # 2. Alle 3 neuen Engines im Strict-Mode (-W error) & Funktions-/Sicherheitstests
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_iso = tmp_dir / "kosmio-demo.iso"
            sample_iso.write_bytes(b"KOSMIO-TEST-IMAGE-2026.25.0")
            expected_sha = hashlib.sha256(b"KOSMIO-TEST-IMAGE-2026.25.0").hexdigest()
            (tmp_dir / "kosmio-demo.iso.sha256").write_text(f"{expected_sha}  kosmio-demo.iso\n", encoding="utf-8")
            tablet_cfg = tmp_dir / "tablet-mapping.json"

            tool_checks = [
                (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_gamepad_tablet.py", [
                    ["status", "--json"],
                    ["--dry-run", "antimicrox"],
                    ["--dry-run", "dualsense-led", "--color", "#448AFF"],
                    ["dualsense-battery", "--json"],
                    ["tablets", "--json"],
                    ["map-tablet", "--output", "DP-1", "--area", "full", "--config", str(tablet_cfg)],
                    ["--dry-run", "test-input"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_disk_workshop.py", [
                    ["status", "--json"],
                    ["--dry-run", "gparted"],
                    ["--dry-run", "disks"],
                    ["list-usb", "--json"],
                    ["verify-sha256", "--image", str(sample_iso)],
                    ["--dry-run", "flash-usb", "--image", str(sample_iso), "--device", "/dev/sdb"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_photo_privacy.py", [
                    ["status", "--json"],
                    ["--dry-run", "darktable"],
                    ["--dry-run", "inspect", "--file", str(sample_iso), "--json"],
                    ["--dry-run", "clean", "--file", str(sample_iso)],
                ]),
            ]
            for script, arg_sets in tool_checks:
                self.assertTrue(script.exists(), f"Engine fehlt: {script}")
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                    self.assertEqual(r.returncode, 0)

            self.assertTrue(tablet_cfg.exists())
            self.assertEqual(json.loads(tablet_cfg.read_text(encoding="utf-8"))["output"], "DP-1")

            # Systemdisk-/Partitions-Schutz im USB-Flasher verifizieren
            disk_script = REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_disk_workshop.py"
            for unsafe in ("/dev/nvme0n1", "/dev/sda1"):
                r_bad = subprocess.run(
                    [sys.executable, "-W", "error", str(disk_script), "--dry-run", "flash-usb", "--image", str(sample_iso), "--device", unsafe],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(r_bad.returncode, 0, f"Unsicheres Ziel {unsafe} darf nicht akzeptiert werden!")

        # 3. Vollverdrahtung in build-iso.sh, profiledef.sh & Desktop-Starter
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-gamepad-tablet", "kosmio-disk-workshop", "kosmio-photo-privacy"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("kosmio-privacy-clean.desktop", build_sh)
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-media" / "kosmio-privacy-clean.desktop").exists())

    def test_40_installer_fullscreen_pango_utf8_eta_plymouth_luks_and_perf(self) -> None:
        # 1. Installer Vollbild, Full-SSD-Vorschlag, Live-ETA & Paket-/MB-Zähler
        sys.path.insert(0, str(REPO_ROOT / "installer"))
        import kosmio_installer_gui as igui  # type: ignore

        self.assertEqual(igui.InstallConfig().install_mode, "erase")
        self.assertIn("Min.", igui.format_eta_german(135))
        self.assertIn("Sek.", igui.format_eta_german(25))
        parsed = igui.parse_stats_line("STATS:done_pkgs=842:total_pkgs=1680:done_mb=3120.5:total_mb=6045.1:speed_mbs=240.2:pct=68:phase=Offline-Pakete")
        self.assertEqual(parsed["done_pkgs"], 842)
        self.assertEqual(parsed["total_pkgs"], 1680)
        self.assertAlmostEqual(parsed["done_mb"], 3120.5)
        self.assertEqual(igui.pango_esc("Kreativ- & Medien-Studio"), "Kreativ- &amp; Medien-Studio")
        disks = igui.detect_disks()
        self.assertTrue(len(disks) >= 1 and int(disks[0].get("size_gb", 0)) >= 20)

        gui_src = (REPO_ROOT / "installer" / "kosmio_installer_gui.py").read_text(encoding="utf-8")
        self.assertIn("win.fullscreen()", gui_src)
        self.assertIn("Gtk.PolicyType.NEVER", gui_src)
        self.assertIn("apply_live_xkb_layout", gui_src)

        # 2. Welcome Assistent startet im Live-ISO (--autostart) nicht hinter dem Installer
        wel_src = (REPO_ROOT / "tools" / "kosmio-welcome" / "kosmio_welcome.py").read_text(encoding="utf-8")
        self.assertIn("/run/archiso", wel_src)

        # 3. UTF-8 / Deutsches QWERTZ-Layout im Live-ISO & Plymouth ohne Tofu-Zeichen + sichtbarem LUKS2-Prompt
        self.assertIn("LANG=de_DE.UTF-8", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "locale.conf").read_text(encoding="utf-8"))
        self.assertIn("KEYMAP=de-latin1", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "vconsole.conf").read_text(encoding="utf-8"))
        xkb_cfg = REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "cosmic" / "com.system76.CosmicComp" / "v1" / "xkb_config"
        self.assertTrue(xkb_cfg.exists())
        self.assertIn('layout: "de"', xkb_cfg.read_text(encoding="utf-8"))

        ply_src = (REPO_ROOT / "bootscreen" / "plymouth" / "kosmio-animal" / "kosmio-animal.script").read_text(encoding="utf-8")
        self.assertNotIn("•", ply_src)
        self.assertNotIn("●", ply_src)
        self.assertIn("prompt_sprite.SetOpacity(1)", ply_src)
        self.assertIn("bullets_sprite.SetOpacity(1)", ply_src)

        # 4. Multithread-mkinitcpio (-T0 -3), Btrfs zstd:1 & Zero-Byte Reflink statt 10-Minuten-Postzeit
        mk_src = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf").read_text(encoding="utf-8")
        self.assertIn("-T0", mk_src)
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("compress=zstd:1", inst_sh)
        self.assertIn("--reflink=auto", inst_sh)
        self.assertIn("STATS:done_pkgs=", inst_sh)
        self.assertIn("COMPRESSION_OPTIONS=(-T0 -3)", inst_sh)
        self.assertNotIn("https://dl.flathub.org/repo/flathub.flatpakrepo", inst_sh)

    def test_41_boot_audit_3pass_fixes(self) -> None:
        # 1. kosmio-virt PAM /etc/environment Sync (VMware/VBox/Hyper-V Greeter-Fix + Bare-Metal-Cleanup)
        sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-virt"))
        import kosmio_virt as kv  # type: ignore

        with tempfile.TemporaryDirectory() as td:
            env_f = Path(td) / "environment"
            env_f.write_text("LANG=de_DE.UTF-8\n", encoding="utf-8")
            kv.sync_etc_environment(["ICED_BACKEND=tiny-skia", "WGPU_BACKEND=gl", "WLR_NO_HARDWARE_CURSORS=1"], env_f)
            txt = env_f.read_text(encoding="utf-8")
            self.assertIn("ICED_BACKEND=tiny-skia", txt)
            self.assertIn("LANG=de_DE.UTF-8", txt)
            kv.sync_etc_environment(None, env_f)
            txt2 = env_f.read_text(encoding="utf-8")
            self.assertNotIn("ICED_BACKEND=tiny-skia", txt2)
            self.assertIn("LANG=de_DE.UTF-8", txt2)

        # 2. kosmio-install.sh Boot-Hardening (TPM2_ENROLLED, ESP <260MiB ENOSPC-Schutz, BIOS Syslinux, UUID-Check, safe useradd)
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        for token in (
            'TPM2_ENROLLED="true"',
            'ESP_FREE_MIB',
            'bootctl install --esp-path=/boot --no-variables',
            'gptmbr.bin',
            'EFI_PART_NUM=',
            'chmod 1777 /mnt/tmp',
            'rm -f /mnt/etc/systemd/system/kosmio-live-setup.service',
            'for grp in video audio optical storage libvirt kvm docker gamemode input render vboxsf',
            'Konnte Btrfs-UUID',
        ):
            self.assertIn(token, inst_sh)

        # 3. kosmio-upgrade A/B fstab subvol rewrite + bootctl set-default
        upg_src = (REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py").read_text(encoding="utf-8")
        self.assertIn("bootctl\", \"set-default\"", upg_src)
        with tempfile.TemporaryDirectory() as td:
            root_d = Path(td)
            (root_d / "etc").mkdir()
            (root_d / "etc" / "fstab").write_text("UUID=1234 / btrfs rw,subvol=/@root-a 0 0\nUUID=1234 /home btrfs rw,subvol=/@home 0 0\n", encoding="utf-8")
            plan = ku.UpgradePlan(ku.Version(2026, 25, 0), ku.Version(2026, 25, 1), "Korvo", False, "A", "B", "snap", [])
            ku.sync_target_release_files(root_d, plan)
            new_fstab = (root_d / "etc" / "fstab").read_text(encoding="utf-8")
            self.assertIn("subvol=/@root-b", new_fstab)
            self.assertIn("subvol=/@home", new_fstab)

        # 4. kosmio-rescue LUKS2 unlock, Syslinux memtest path, archiso.conf -T0, binderfs order, NM-wait-online masked
        self.assertIn("cryptsetup", (REPO_ROOT / "tools" / "kosmio-rescue" / "kosmio_rescue.py").read_text(encoding="utf-8"))
        self.assertIn("/%INSTALL_DIR%/boot/memtest86+/memtest", (REPO_ROOT / "archiso" / "syslinux" / "archiso_tail.cfg").read_text(encoding="utf-8"))
        self.assertIn("COMPRESSION_OPTIONS=(-T0 -3)", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "mkinitcpio.conf.d" / "archiso.conf").read_text(encoding="utf-8"))
        self.assertIn("systemd-modules-load.service", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "dev-binderfs.mount").read_text(encoding="utf-8"))
        self.assertIn("NetworkManager-wait-online.service", (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8"))

    def test_42_biometrics_ios_hotspot_camera_pro_bench_and_gepardo(self) -> None:
        # 1. Alle 12 offiziellen Arch extra-Pakete & handgefertigtes Gepardo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "fprintd", "libfprint",
            "usbmuxd", "libimobiledevice", "ifuse", "gvfs-afc",
            "gphoto2", "libgphoto2", "gvfs-gphoto2",
            "fio", "sysbench", "iperf3",
        ):
            self.assertIn(p, pkgs_txt)

        gepardo_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "gepardo.png"
        self.assertTrue(gepardo_png.exists())
        self.assertGreater(gepardo_png.stat().st_size, 100000)

        # 2. Alle 4 neuen Engines im Strict-Mode (-W error) + echte Funktionstests
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            pam_dir = tmp_dir / "pam.d"
            pam_dir.mkdir()
            sudo_pam = pam_dir / "sudo"
            sudo_pam.write_text("#%PAM-1.0\nauth include system-auth\naccount include system-auth\n", encoding="utf-8")
            report_json = tmp_dir / "bench-report.json"

            tool_checks = [
                (REPO_ROOT / "tools" / "kosmio-security" / "kosmio_biometrics.py", [
                    ["status", "--json"],
                    ["--dry-run", "enroll", "--finger", "right-index-finger"],
                    ["--dry-run", "verify"],
                    ["--dry-run", "clear"],
                    ["enable-pam", "--target", "sudo", "--pam-dir", str(pam_dir)],
                ]),
                (REPO_ROOT / "tools" / "kosmio-radio" / "kosmio_hotspot.py", [
                    ["status", "--json"],
                    ["--dry-run", "hotspot-start", "--ssid", "Kosmio-Test", "--band", "a"],
                    ["--dry-run", "hotspot-stop"],
                    ["--dry-run", "hotspot-qr", "--ssid", "Kosmio-Test", "--password", "SuperSecret123"],
                    ["--dry-run", "ios-pair"],
                    ["--dry-run", "ios-mount"],
                    ["--dry-run", "ios-unmount"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_camera_pro.py", [
                    ["status", "--json"],
                    ["--dry-run", "list-controls"],
                    ["--dry-run", "apply-profile", "--preset", "studio", "--fps", "60", "--autofocus", "off"],
                    ["--dry-run", "dslr-detect"],
                    ["--dry-run", "dslr-import"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_bench.py", [
                    ["status", "--json"],
                    ["--dry-run", "disk", "--size-mb", "128", "--runtime", "5"],
                    ["--dry-run", "cpu", "--threads", "4", "--time", "5"],
                    ["--dry-run", "memory", "--size-gb", "2", "--threads", "4"],
                    ["--dry-run", "network", "--server", "127.0.0.1", "--reverse"],
                    ["--dry-run", "network-server", "--port", "5201"],
                    ["report", "--output", str(report_json)],
                ]),
            ]
            for script, arg_sets in tool_checks:
                self.assertTrue(script.exists(), f"Engine fehlt: {script}")
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                    self.assertEqual(r.returncode, 0)

            # PAM-Idempotenz + Passwort-Fallback prüfen
            pam_after = sudo_pam.read_text(encoding="utf-8")
            self.assertIn("pam_fprintd.so", pam_after)
            self.assertLess(pam_after.index("pam_fprintd.so"), pam_after.index("system-auth"))
            subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-security" / "kosmio_biometrics.py"), "disable-pam", "--target", "sudo", "--pam-dir", str(pam_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertNotIn("pam_fprintd.so", sudo_pam.read_text(encoding="utf-8"))

            # Benchmark-Report-JSON verifizieren
            self.assertTrue(report_json.exists())
            rep_data = json.loads(report_json.read_text(encoding="utf-8"))
            self.assertGreaterEqual(int(rep_data["cpu_threads"]), 1)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-biometrics", "kosmio-hotspot", "kosmio-camera-pro", "kosmio-bench"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_43_dock_display_optical_wont_do_and_kameleono(self) -> None:
        # 1. Alle 10 offiziellen Arch extra-Pakete, WONT_DO #12–#13 & Kameleono Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("kanshi", "wlr-randr", "libdvdcss", "libbluray", "libaacs", "cdrtools", "dvd+rw-tools", "cdparanoia", "flac", "xfburn"):
            self.assertIn(p, pkgs_txt)

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("VPN-Killswitch", wont_do)
        self.assertIn("opensc", wont_do)

        kam_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kameleono.png"
        self.assertTrue(kam_png.exists())
        self.assertGreater(kam_png.stat().st_size, 100000)

        # 2. Beide Engines im Strict-Mode (-W error) & echte Funktionsprüfung
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            kanshi_cfg = tmp_dir / "kanshi.conf"
            demo_iso = tmp_dir / "demo.iso"
            demo_iso.write_bytes(b"ISO9660-DEMO")

            tool_checks = [
                (REPO_ROOT / "tools" / "kosmio-display" / "kosmio_dock_display.py", [
                    ["--config", str(kanshi_cfg), "init-presets"],
                    ["--config", str(kanshi_cfg), "save-profile", "--name", "buero-4k"],
                    ["--config", str(kanshi_cfg), "status", "--json"],
                    ["list-outputs", "--json"],
                    ["--dry-run", "presentation", "--state", "on", "--mirror"],
                    ["--dry-run", "presentation", "--state", "off"],
                    ["--dry-run", "reload"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_optical.py", [
                    ["status", "--json"],
                    ["--dry-run", "play", "--type", "dvd", "--player", "vlc"],
                    ["--dry-run", "play", "--type", "bluray", "--player", "mpv"],
                    ["--dry-run", "rip-audio-cd", "--format", "flac"],
                    ["--dry-run", "burn-iso", "--iso", str(demo_iso)],
                    ["--dry-run", "burner"],
                    ["--dry-run", "eject"],
                ]),
            ]
            for script, arg_sets in tool_checks:
                self.assertTrue(script.exists(), f"Engine fehlt: {script}")
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                    self.assertEqual(r.returncode, 0)

            ktxt = kanshi_cfg.read_text(encoding="utf-8")
            self.assertIn("profile mobile-laptop", ktxt)
            self.assertIn("profile office-dock", ktxt)
            self.assertIn("profile buero-4k", ktxt)

        # 3. Vollverdrahtung in build-iso.sh, profiledef.sh & Autostart
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-dock-display", "kosmio-optical"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("kosmio-kanshi-autostart.desktop", build_sh)
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-display" / "kosmio-kanshi-autostart.desktop").exists())

    def test_44_easyeffects_kvm_datarecovery_ups_and_albatroso(self) -> None:
        # 1. Alle 6 offiziellen Arch extra-Pakete & handgefertigtes Albatroso Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("easyeffects", "deskflow", "lan-mouse", "testdisk", "ddrescue", "nut"):
            self.assertIn(p, pkgs_txt)

        alb_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "albatroso.png"
        self.assertTrue(alb_png.exists())
        self.assertGreater(alb_png.stat().st_size, 100000)

        # 2. Alle 4 neuen Engines im Strict-Mode (-W error) + echte Konfigurations-/Preset-Tests
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            ee_dir = tmp_dir / "easyeffects-out"
            nut_dir = tmp_dir / "nut-etc"
            rescue_img = tmp_dir / "rescue.img"

            tool_checks = [
                (REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_dsp.py", [
                    ["--preset-dir", str(ee_dir), "apply-preset", "--preset", "laptop-boost"],
                    ["--preset-dir", str(ee_dir), "apply-preset", "--preset", "gaming-spatial"],
                    ["--preset-dir", str(ee_dir), "status", "--json"],
                    ["--dry-run", "gui"],
                    ["--dry-run", "background"],
                    ["--dry-run", "bypass", "--state", "on"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-share" / "kosmio_kvm_share.py", [
                    ["status", "--json"],
                    ["--dry-run", "deskflow"],
                    ["--dry-run", "lan-mouse"],
                    ["--dry-run", "open-firewall"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-rescue" / "kosmio_datarecovery.py", [
                    ["status", "--json"],
                    ["--dry-run", "testdisk", "--device", "/dev/sdb"],
                    ["--dry-run", "photorec", "--device", "/dev/sdb"],
                    ["--dry-run", "rescue-image", "--source", "/dev/sdb", "--dest", str(rescue_img), "--retries", "3"],
                ]),
                (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_ups.py", [
                    ["--etc-dir", str(nut_dir), "configure-usb", "--name", "apc-workstation", "--driver", "usbhid-ups"],
                    ["--etc-dir", str(nut_dir), "status", "--ups", "apc-workstation", "--json"],
                    ["--dry-run", "scan"],
                    ["--dry-run", "query", "--target", "apc-workstation@localhost"],
                ]),
            ]
            for script, arg_sets in tool_checks:
                self.assertTrue(script.exists(), f"Engine fehlt: {script}")
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                    self.assertEqual(r.returncode, 0)

            # EasyEffects Preset JSON & NUT Config Dateien real prüfen
            ee_json = json.loads((ee_dir / "kosmio-laptop-boost.json").read_text(encoding="utf-8"))
            self.assertIn("equalizer#0", ee_json["output"])
            self.assertIn("bass_enhancer#0", ee_json["output"])
            self.assertIn("MODE=standalone", (nut_dir / "nut.conf").read_text(encoding="utf-8"))
            self.assertIn("driver = usbhid-ups", (nut_dir / "ups.conf").read_text(encoding="utf-8"))
            self.assertIn("systemctl poweroff", (nut_dir / "upsmon.conf").read_text(encoding="utf-8"))

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-dsp", "kosmio-kvm-share", "kosmio-datarecovery", "kosmio-ups"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_45_wine_mono_cosmic_theme_and_vac_fixes(self) -> None:
        # 1. Offline wine-mono & wine-gecko + popup-freies First-Login wineboot
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        self.assertIn("\nwine-mono\n", pkgs_txt)
        self.assertIn("\nwine-gecko\n", pkgs_txt)

        fl_sh = (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8")
        self.assertIn('WINEDLLOVERRIDES="mscoree,mshtml="', fl_sh)
        self.assertIn('WAYLAND_DISPLAY=""', fl_sh)

        sub_py = (REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_subsystems.py").read_text(encoding="utf-8")
        self.assertIn('boot_env["WINEDLLOVERRIDES"] = "mscoree,mshtml="', sub_py)

        # 2. Echtes COSMIC Theme-, Wallpaper- & Panel-Umschalten (XP + macOS) in isoliertem HOME testen
        theme_tool = REPO_ROOT / "tools" / "kosmio-theme" / "kosmio_theme.py"
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # Simuliere Altlasten aus 2026.25.1: kaputte v1/accent & Per-Output Wallpaper
            stale_acc = fake_home / ".config" / "cosmic" / "com.system76.CosmicTheme.Dark" / "v1" / "accent"
            stale_acc.parent.mkdir(parents=True, exist_ok=True)
            stale_acc.write_text("(\n    red: 0.1,\n    green: 0.2,\n    blue: 0.3,\n)\n", encoding="utf-8")
            old_out = fake_home / ".config" / "cosmic" / "com.system76.CosmicBackground" / "v1" / "output.Virtual-1"
            old_out.parent.mkdir(parents=True, exist_ok=True)
            old_out.write_text('(output: "Virtual-1", source: Path("/old.jpg"))\n', encoding="utf-8")

            r_xp = subprocess.run(
                [sys.executable, "-W", "error", str(theme_tool), "--repo-root", str(REPO_ROOT), "apply", "windows-xp", "--mode", "dark", "--resolution", "3840x2160"],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("Windows XP Luna", r_xp.stdout)
            self.assertFalse(stale_acc.exists(), "Kaputte Alt-Datei v1/accent muss bereinigt werden")

            cbase = fake_home / ".config" / "cosmic"
            self.assertEqual((cbase / "com.system76.CosmicBackground" / "v1" / "same-on-all").read_text(encoding="utf-8").strip(), "true")
            self.assertEqual((cbase / "com.system76.CosmicBackground" / "v1" / "backgrounds").read_text(encoding="utf-8").strip(), "[]")
            self.assertIn("kosmio-windows-xp-dark-3840x2160.jpg", (cbase / "com.system76.CosmicBackground" / "v1" / "all").read_text(encoding="utf-8"))
            self.assertIn("kosmio-windows-xp-dark-3840x2160.jpg", old_out.read_text(encoding="utf-8"))
            self.assertIn("Some((", (cbase / "com.system76.CosmicTheme.Dark.Builder" / "v1" / "accent").read_text(encoding="utf-8"))
            self.assertIn("#4D8BFFFF", (cbase / "com.system76.CosmicTheme.Dark.Builder" / "v2" / "accent").read_text(encoding="utf-8"))
            self.assertEqual((cbase / "com.system76.CosmicPanel.Panel" / "v1" / "anchor").read_text(encoding="utf-8").strip(), "Bottom")
            self.assertNotIn("Dock", (cbase / "com.system76.CosmicPanel" / "v1" / "entries").read_text(encoding="utf-8"))
            self.assertIn("gtk-application-prefer-dark-theme=1", (fake_home / ".config" / "gtk-4.0" / "settings.ini").read_text(encoding="utf-8"))
            self.assertIn('@import url("kosmio-theme.css");', (fake_home / ".config" / "gtk-3.0" / "gtk.css").read_text(encoding="utf-8"))

            # Gegenprobe: macOS Light -> Top Panel + Bottom Dock + Light Mode
            subprocess.run(
                [sys.executable, "-W", "error", str(theme_tool), "--repo-root", str(REPO_ROOT), "apply", "macos-x", "--mode", "light", "--resolution", "3840x2160"],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertEqual((cbase / "com.system76.CosmicTheme.Mode" / "v1" / "is_dark").read_text(encoding="utf-8").strip(), "false")
            self.assertEqual((cbase / "com.system76.CosmicPanel.Panel" / "v1" / "anchor").read_text(encoding="utf-8").strip(), "Top")
            self.assertEqual((cbase / "com.system76.CosmicPanel.Dock" / "v1" / "anchor").read_text(encoding="utf-8").strip(), "Bottom")
            self.assertIn("gtk-application-prefer-dark-theme=0", (fake_home / ".config" / "gtk-4.0" / "settings.ini").read_text(encoding="utf-8"))

            # 3. Virtual Audio Cable (PipeWire Quoting, persistentes libpipewire-module-loopback Sink+Source, Mithören & Test-Ton)
            ac_tool = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_audio_cable.py"
            subprocess.run([sys.executable, "-W", "error", str(ac_tool), "presets"], capture_output=True, text=True, check=True, env=env)
            pw_conf = fake_home / ".config" / "pipewire" / "pipewire.conf.d" / "60-kosmio-virtual-cables.conf"
            self.assertTrue(pw_conf.exists())
            pw_txt = pw_conf.read_text(encoding="utf-8")
            self.assertIn("libpipewire-module-loopback", pw_txt)
            self.assertIn('media.class      = "Audio/Sink"', pw_txt)
            self.assertIn('media.class      = "Audio/Source"', pw_txt)
            self.assertIn('node.name        = "kosmio_cable_a"', pw_txt)
            self.assertIn('node.name        = "kosmio_cable_a_mic"', pw_txt)

            for args in (
                ["--dry-run", "presets"],
                ["--dry-run", "sync"],
                ["--dry-run", "monitor", "kosmio_cable_a", "--state", "on"],
                ["--dry-run", "monitor", "kosmio_cable_a", "--state", "off"],
                ["--dry-run", "test-tone", "kosmio_cable_a"],
            ):
                r_ac = subprocess.run([sys.executable, "-W", "error", str(ac_tool), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r_ac.returncode, 0)
                if args == ["--dry-run", "presets"]:
                    self.assertIn("sink_properties=\"device.description='Kosmio Cable A (OBS / Discord)'\"", r_ac.stdout)
                    self.assertIn("source_properties=\"device.description='Kosmio Cable A (OBS / Discord) (Virtual Mic)'\"", r_ac.stdout)

    def test_46_kcc_backends_flathub_lutris_heroic_and_launcher(self) -> None:
        # 1. KCC Klassifikation, Auto-Scroll, Streaming, cosmic-term `--` Wrapper & vollständige Backend-Abdeckung
        sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-control"))
        import kosmio_control as kc  # type: ignore

        self.assertEqual(kc.classify_action_mode("kosmio-retro", ["--gui"]), "gui")
        self.assertEqual(kc.classify_action_mode("kosmio-retro", ["lutris"]), "gui")
        self.assertEqual(kc.classify_action_mode("kosmio-gaming", ["launch-retroarch"]), "gui")
        self.assertEqual(kc.classify_action_mode("kosmio-gaming", ["setup-heroic"]), "terminal")
        self.assertEqual(kc.classify_action_mode("kosmio-datarecovery", ["testdisk"]), "terminal")
        self.assertEqual(kc.classify_action_mode("kosmio-share", ["setup-localsend"]), "terminal")
        self.assertEqual(kc.classify_action_mode("kosmio-profiles", ["status"]), "stream")

        kcc_src = (REPO_ROOT / "tools" / "kosmio-control" / "kosmio_control.py").read_text(encoding="utf-8")
        self.assertIn("scroll_to_mark", kcc_src)
        self.assertIn('if name in ("cosmic-term", "kitty"):', kcc_src)
        self.assertIn("start_new_session=True", kcc_src)

        # 2. Flathub Auto-Registrierung (--user) + App-Start in Heroic/Sunshine/VR, LocalSend & Flatseal
        for rel_path in (
            "tools/kosmio-gaming/kosmio_gaming.py",
            "tools/kosmio-share/kosmio_share.py",
            "tools/kosmio-security/kosmio_sandbox.py",
        ):
            src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
            self.assertIn("remote-add", src, f"Flathub remote-add fehlt in {rel_path}")
            self.assertIn("--user", src, f"--user Scope fehlt in {rel_path}")
            self.assertIn("start_new_session=True", src, f"Detached Launch fehlt in {rel_path}")

        # 3. Heroic, RetroArch & Lutris/ScummVM Dry-Run-Tests im Strict-Mode
        gaming_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gaming.py"
        r_hero = subprocess.run([sys.executable, "-W", "error", str(gaming_py), "--dry-run", "setup-heroic"], capture_output=True, text=True, check=True)
        self.assertIn("flathub.flatpakrepo", r_hero.stdout)
        self.assertIn("com.heroicgameslauncher.hgl", r_hero.stdout)
        self.assertIn("flatpak run com.heroicgameslauncher.hgl", r_hero.stdout)

        r_ra = subprocess.run([sys.executable, "-W", "error", str(gaming_py), "--dry-run", "launch-retroarch"], capture_output=True, text=True, check=True)
        self.assertIn("retroarch", r_ra.stdout)

        retro_py = REPO_ROOT / "tools" / "kosmio-retro" / "kosmio_retro.py"
        for r_args in (["--dry-run", "lutris"], ["--dry-run", "scummvm"], ["--dry-run", "dosbox"], ["list"]):
            rr = subprocess.run([sys.executable, "-W", "error", str(retro_py), "--repo-root", str(REPO_ROOT), *r_args], capture_output=True, text=True, check=True)
            self.assertEqual(rr.returncode, 0)
        self.assertIn("run_gtk4_gui", retro_py.read_text(encoding="utf-8"))

        # 4. First-Login Flathub-Init & DataRecovery Terminal-Wrapper
        self.assertIn("flathub.flatpakrepo", (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8"))
        self.assertIn("cosmic-term", (REPO_ROOT / "tools" / "kosmio-rescue" / "kosmio_datarecovery.py").read_text(encoding="utf-8"))

    def test_47_kcc_audit_sudo_i_and_first_run_preprovisioning(self) -> None:
        # 1. Keine --help-Platzhalter mehr in KCC; kosmio-pkg hat echte GTK4-GUI; Bottles nutzt Flathub remote-add
        sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-control"))
        import kosmio_control as kc  # type: ignore

        paths = kc.resolve_paths(REPO_ROOT)
        rel = kc.load_release_env(paths["release"])
        mods = kc.build_modules_catalog(paths, rel)
        for m in mods:
            for act in m["actions"]:
                self.assertNotEqual(act["args"], ["--help"], f"Unverdrahtete --help-Aktion in KCC: {act}")
        self.assertIn("run_gtk4_gui", (REPO_ROOT / "tools" / "kosmio-pkg" / "kosmio_pkg.py").read_text(encoding="utf-8"))
        self.assertIn("flathub.flatpakrepo", (REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_subsystems.py").read_text(encoding="utf-8"))

        # 2. KCC sudo -i Root-Launcher + Polkit GUI Policy + Root/User Privilegientrennung
        root_sh = REPO_ROOT / "tools" / "kosmio-control" / "kosmio-control-root.sh"
        polkit_xml = REPO_ROOT / "archiso" / "airootfs" / "usr" / "share" / "polkit-1" / "actions" / "org.kosmio.control.policy"
        self.assertTrue(root_sh.exists())
        self.assertTrue(polkit_xml.exists())
        r_txt = root_sh.read_text(encoding="utf-8")
        self.assertIn("sudo -i env", r_txt)
        self.assertNotIn("--preserve-env", r_txt)
        self.assertIn("--_exec-sudo-i", r_txt)
        self.assertIn("KOSMIO_DESKTOP_USER", r_txt)
        self.assertIn("GSK_RENDERER", r_txt)
        pol_txt = polkit_xml.read_text(encoding="utf-8")
        self.assertIn("org.freedesktop.policykit.exec.allow_gui", pol_txt)
        self.assertIn("/usr/local/bin/kosmio-control-root", pol_txt)
        self.assertIn("Exec=/usr/local/bin/kosmio-control-root", (REPO_ROOT / "tools" / "kosmio-control" / "kosmio-control.desktop").read_text(encoding="utf-8"))

        self.assertEqual(kc.classify_action_privilege("kosmio-timemachine", ["create"]), "root")
        self.assertEqual(kc.classify_action_privilege("kosmio-privacy", ["dns", "quad9"]), "root")
        self.assertEqual(kc.classify_action_privilege("kosmio-theme", ["apply", "windows-xp"]), "user")
        self.assertEqual(kc.classify_action_privilege("kosmio-audio-cable", ["--gui"]), "user")
        self.assertEqual(kc.classify_action_privilege("kosmio-retro", ["lutris"]), "user")
        self.assertEqual(kc.classify_action_privilege("kosmio-gaming", ["setup-heroic"]), "user")

        # 3. First-Run Preprovisioning Engine (kosmio-first-run) Ende-zu-Ende testen
        fr_py = REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_first_run.py"
        self.assertTrue(fr_py.exists())
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            sub_conf = fake_home / "subsystems.conf"
            prof_conf = fake_home / "profiles.conf"
            sub_conf.write_text(
                "ENABLE_ANDROID=true\nENABLE_MACOS=true\nENABLE_CLASSIC_MACOS=true\nENABLE_WINDOWS=true\nENABLE_DOSBOX=true\nENABLE_IOS=false\n",
                encoding="utf-8",
            )
            prof_conf.write_text(
                "ENABLE_GAMING=true\nENABLE_DEV=true\nENABLE_CREATIVE=true\nENABLE_PROAUDIO=false\nENABLE_FIDO2=true\nENABLE_LOCAL_AI=true\n",
                encoding="utf-8",
            )
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            r_run = subprocess.run(
                [sys.executable, "-W", "error", str(fr_py), "--subsystems-conf", str(sub_conf), "--profiles-conf", str(prof_conf), "run"],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("First-Run", r_run.stdout)
            self.assertTrue((fake_home / ".config" / "lutris" / "lutris.conf").exists())
            self.assertTrue((fake_home / ".config" / "scummvm" / "scummvm.ini").exists())
            self.assertTrue((fake_home / ".config" / "zed" / "settings.json").exists())
            self.assertTrue((fake_home / ".local" / "share" / "kosmio" / "vms" / "classic-macos").exists())
            self.assertFalse((fake_home / ".local" / "share" / "kosmio" / "vms" / "ios").exists())
            self.assertTrue((fake_home / ".ollama").exists())

            rep = json.loads((fake_home / ".config" / "kosmio" / "first-run-provision.json").read_text(encoding="utf-8"))
            self.assertIn("lutris_lucasarts", rep["results"])
            self.assertIn("dosbox_scummvm", rep["results"])
            self.assertIn("dev_workstation", rep["results"])
            self.assertNotIn("proaudio_studio", rep["results"])

            r_st = subprocess.run(
                [sys.executable, "-W", "error", str(fr_py), "--subsystems-conf", str(sub_conf), "--profiles-conf", str(prof_conf), "status", "--json"],
                capture_output=True, text=True, check=True, env=env,
            )
            st_data = json.loads(r_st.stdout)
            self.assertTrue(st_data["provisioned"])

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh & kosmio-firstlogin-init.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-control-root", "kosmio-first-run"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)
        self.assertIn("kosmio-first-run", (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8"))

    def test_48_permanent_3pass_release_audit_gate(self) -> None:
        audit_py = REPO_ROOT / "tools" / "kosmio-audit" / "kosmio_audit.py"
        self.assertTrue(audit_py.exists())
        self.assertTrue((REPO_ROOT / "docs" / "AUDIT_REPORT_2026_28_4.md").exists())

        # Permanente Integration in kosmio-release, docker/build-iso.sh, profiledef.sh & KCC prüfen
        rel_src = (REPO_ROOT / "tools" / "kosmio-release" / "kosmio_release.py").read_text(encoding="utf-8")
        self.assertIn("run_release_audit_gate", rel_src)
        self.assertIn("regenerate_html_previews_if_available", rel_src)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-audit", build_sh)
        self.assertIn("kosmio_audit.py", build_sh)
        self.assertIn("/usr/local/bin/kosmio-audit", prof_sh)

        # Runde 1 & 2 im Strict-Mode direkt ausführen (ohne Rekursion auf Runde 3 Unittest!)
        r = subprocess.run(
            [sys.executable, "-W", "error", str(audit_py), "--repo-root", str(REPO_ROOT), "--passes", "1,2", "--strict-warnings", "--json"],
            capture_output=True, text=True, check=True,
        )
        data = json.loads(r.stdout)
        self.assertTrue(data["passed"], f"3-Runden-Audit (Pass 1+2) fehlgeschlagen: {data}")
        self.assertEqual(data["total_errors"], 0)
        self.assertEqual(data["total_warnings"], 0)

    def test_49_taskmgr_powerfiles_music_media_wont_do_and_oktopo(self) -> None:
        # 1. Alle 9 neuen offiziellen Arch extra-Pakete, WONT_DO #14 & handgefertigtes Oktopo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("resources", "btop", "bandwhich", "fdupes", "imagemagick", "ghostscript", "strawberry", "picard", "playerctl", "minidlna"):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("obsidian", wont_do)
        self.assertIn("typst", wont_do)

        okt_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "oktopo.png"
        self.assertTrue(okt_png.exists())
        self.assertGreater(okt_png.stat().st_size, 100_000)

        # 2. Alle 3 neuen Engines real im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            auto_dir = tmp_dir / "autostart"
            work_dir = tmp_dir / "files"
            work_dir.mkdir()
            (work_dir / "IMG_001.jpg").write_bytes(b"SAME-DATA-123456")
            (work_dir / "IMG_002.jpg").write_bytes(b"SAME-DATA-123456")
            (work_dir / "sample.pdf").write_bytes(b"%PDF-1.5 DEMO")
            dlna_conf = tmp_dir / "minidlna.conf"

            tm_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_taskmgr.py"
            pf_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_powerfiles.py"
            mm_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_music_media.py"

            for script, arg_sets in [
                (tm_py, [
                    ["--autostart-dir", str(auto_dir), "status", "--json"],
                    ["--autostart-dir", str(auto_dir), "autostart-toggle", "--name", "demo-app", "--state", "off"],
                    ["--autostart-dir", str(auto_dir), "autostart-list", "--json"],
                    ["--dry-run", "gui"],
                    ["--dry-run", "btop"],
                    ["--dry-run", "net-monitor"],
                    ["--dry-run", "services", "--failed"],
                ]),
                (pf_py, [
                    ["status", "--json"],
                    ["find-duplicates", "--dir", str(work_dir)],
                    ["batch-rename", "--dir", str(work_dir), "--pattern", "^IMG_", "--replace", "Urlaub_"],
                    ["--dry-run", "convert-images", "--input", str(work_dir), "--format", "webp"],
                    ["--dry-run", "compress-pdf", "--input", str(work_dir / "sample.pdf")],
                ]),
                (mm_py, [
                    ["status", "--json"],
                    ["--dry-run", "strawberry"],
                    ["--dry-run", "picard"],
                    ["--dry-run", "media-control", "--action", "play-pause"],
                    ["dlna-setup", "--media-dir", str(work_dir), "--name", "Kosmio Test TV", "--conf-path", str(dlna_conf)],
                    ["--dry-run", "dlna-stop"],
                ]),
            ]:
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True)
                    self.assertEqual(r.returncode, 0)

            # Reale Dateiergebnisse verifizieren
            self.assertIn("Hidden=true", (auto_dir / "demo-app.desktop").read_text(encoding="utf-8"))
            self.assertTrue((work_dir / "Urlaub_001.jpg").exists())
            self.assertTrue((work_dir / "Urlaub_002.jpg").exists())
            self.assertIn("friendly_name=Kosmio Test TV", dlna_conf.read_text(encoding="utf-8"))
            self.assertIn("port=8200", dlna_conf.read_text(encoding="utf-8"))

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-taskmgr", "kosmio-powerfiles", "kosmio-music-media"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_50_fonts_downloader_meeting_wont_do_and_flamingo(self) -> None:
        # 1. Alle 5 neuen offiziellen Arch extra-Pakete, modprobe v4l2loopback, WONT_DO #15 & Flamingo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("font-manager", "aria2", "qbittorrent", "dkms", "v4l2loopback-dkms"):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        mod_conf = REPO_ROOT / "archiso" / "airootfs" / "etc" / "modprobe.d" / "kosmio-v4l2loopback.conf"
        self.assertTrue(mod_conf.exists())
        self.assertIn("exclusive_caps=1", mod_conf.read_text(encoding="utf-8"))

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("dbeaver", wont_do)
        self.assertIn("sqlitebrowser", wont_do)

        fla_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "flamingo.png"
        self.assertTrue(fla_png.exists())
        self.assertGreater(fla_png.stat().st_size, 100_000)

        # 2. Alle 3 neuen Engines real im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            fc_dir = fake_home / "fontconfig"
            font_dst = fake_home / "fonts-dst"
            demo_ttf = fake_home / "DemoFont.ttf"
            demo_ttf.write_bytes(b"DEMO-TTF")
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            f_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_fonts.py"
            d_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_downloader.py"
            m_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_meeting.py"

            for script, arg_sets in [
                (f_py, [
                    ["--conf-dir", str(fc_dir), "apply-rendering", "--profile", "macos-smooth"],
                    ["--conf-dir", str(fc_dir), "apply-rendering", "--profile", "windows-cleartype"],
                    ["--conf-dir", str(fc_dir), "status", "--json"],
                    ["install-font", "--file", str(demo_ttf), "--dest-dir", str(font_dst)],
                    ["--dry-run", "gui"],
                ]),
                (d_py, [
                    ["status", "--json"],
                    ["--dry-run", "download", "--url", "https://example.org/demo.iso", "--connections", "16"],
                    ["--dry-run", "media-download", "--url", "https://example.org/video", "--mode", "video-4k"],
                    ["--dry-run", "media-download", "--url", "https://example.org/audio", "--mode", "audio-flac"],
                    ["--dry-run", "qbittorrent"],
                ]),
                (m_py, [
                    ["status", "--json"],
                    ["--dry-run", "virtual-cam", "--state", "on"],
                    ["--dry-run", "virtual-cam", "--state", "off"],
                    ["meeting-mode", "--state", "on"],
                    ["meeting-mode", "--state", "off"],
                    ["--dry-run", "mic-mute", "--state", "toggle"],
                    ["--dry-run", "teleprompter"],
                ]),
            ]:
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True, env=env)
                    self.assertEqual(r.returncode, 0)

            # Reale generierte Fontconfig-XML, Font-Install & COSMIC DND-Konfig verifizieren
            fc_xml = (fc_dir / "60-kosmio-rendering.conf").read_text(encoding="utf-8")
            self.assertIn("windows-cleartype", fc_xml)
            self.assertIn("<const>rgb</const>", fc_xml)
            self.assertTrue((font_dst / "DemoFont.ttf").exists())
            self.assertEqual(
                (fake_home / ".config" / "cosmic" / "com.system76.CosmicNotifications" / "v1" / "do_not_disturb").read_text(encoding="utf-8").strip(),
                "false",
            )

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-fonts", "kosmio-downloader", "kosmio-meeting"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_51_essentials_paperless_gamevault_feeds_and_pingveno(self) -> None:
        # 1. Alle 12 neuen verifizierten offiziellen Arch extra-Pakete & Pingveno Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "loupe",
            "file-roller",
            "qalculate-gtk",
            "gnome-clocks",
            "gnome-calendar",
            "gnome-contacts",
            "evolution-data-server",
            "poppler",
            "ripgrep-all",
            "newsflash",
            "shortwave",
            "gpodder",
        ):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        ping_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "pingveno.png"
        self.assertTrue(ping_png.exists())
        self.assertGreater(ping_png.stat().st_size, 100_000)

        # 2. Alle 4 neuen Engines real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            e_py = REPO_ROOT / "tools" / "kosmio-essentials" / "kosmio_essentials.py"
            p_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_paperless.py"
            g_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gamevault.py"
            f_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_feeds.py"

            # Essentials: Status, Launch Dry-Run, MIME Dry-Run & reales CalDAV/CardDAV EDS-Setup
            for args in (
                ["status", "--json"],
                ["--dry-run", "launch", "--app", "loupe"],
                ["--dry-run", "launch", "--app", "qalculate"],
                ["--dry-run", "set-defaults"],
                ["setup-dav", "--provider", "nextcloud", "--user", "itm@example.org", "--url", "https://cloud.itm.local/remote.php/dav/", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(e_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            eds_sources = list((fake_home / ".config" / "evolution" / "sources").glob("kosmio-*.source"))
            self.assertEqual(len(eds_sources), 2)
            self.assertTrue((fake_home / ".config" / "kosmio" / "pim-accounts.json").exists())

            # Paperless: Status, OCR Dry-Run, Inbox Dry-Run & echte Volltextsuche (.txt & .odt ZIP-XML)
            docs_dir = fake_home / "Dokumente"
            inbox_dir = docs_dir / "Posteingang"
            inbox_dir.mkdir(parents=True, exist_ok=True)
            (inbox_dir / "Scan_Rechnung.png").write_bytes(b"PNG-DEMO")
            (docs_dir / "vertrag.txt").write_text("Mietvertrag Kosmio-Campus 2026\n", encoding="utf-8", newline="\n")
            odt_path = docs_dir / "rechnung.odt"
            with zipfile.ZipFile(odt_path, "w") as zf:
                zf.writestr("content.xml", "<office:document><text:p>Stromrechnung Stadtwerke 2026-Q4</text:p></office:document>")

            for args in (
                ["status", "--json"],
                ["--dry-run", "ocr-pdf", "--input", str(inbox_dir / "Scan_Rechnung.png")],
                ["--dry-run", "process-inbox", "--inbox", str(inbox_dir), "--archive", str(docs_dir / "Archiv")],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(p_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            sr = subprocess.run(
                [sys.executable, "-W", "error", str(p_py), "search", "--query", "Stadtwerke", "--path", str(docs_dir), "--json"],
                capture_output=True, text=True, check=True, env=env,
            )
            sr_data = json.loads(sr.stdout)
            self.assertGreaterEqual(sr_data["count"], 1)
            self.assertTrue(any("rechnung.odt" in h["file"] for h in sr_data["hits"]))

            # GameVault: Status, Proton Dry-Run, reales Savegame-Backup & SHA-256-Restore-Roundtrip + Cache-Clean
            dos_save = fake_home / ".local" / "share" / "kosmio" / "dosbox" / "monkey.sav"
            dos_save.parent.mkdir(parents=True, exist_ok=True)
            dos_save.write_bytes(b"LUCASARTS-SAVE-1990")
            vault_dir = fake_home / "vault"
            for args in (
                ["status", "--json", "--home", str(fake_home)],
                ["--dry-run", "install-proton", "--tag", "latest", "--target", "all", "--home", str(fake_home)],
                ["backup-saves", "--out-dir", str(vault_dir), "--sources", "dosbox", "--home", str(fake_home)],
                ["--dry-run", "clean-caches", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(g_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            zips = list(vault_dir.glob("kosmio-saves-*.zip"))
            self.assertEqual(len(zips), 1)
            dos_save.unlink()
            self.assertFalse(dos_save.exists())
            subprocess.run(
                [sys.executable, "-W", "error", str(g_py), "restore-saves", "--archive", str(zips[0]), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertEqual(dos_save.read_bytes(), b"LUCASARTS-SAVE-1990")

            # Feeds: Status, Launch Dry-Run, OPML 2.0 Export & Import Roundtrip
            opml_out = fake_home / "starter.opml"
            for args in (
                ["status", "--json"],
                ["--dry-run", "launch", "--app", "shortwave"],
                ["--dry-run", "launch", "--app", "newsflash"],
                ["export-starter-opml", "--out", str(opml_out), "--category", "all"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(f_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            imp = subprocess.run(
                [sys.executable, "-W", "error", str(f_py), "import-opml", "--file", str(opml_out), "--json"],
                capture_output=True, text=True, check=True, env=env,
            )
            imp_data = json.loads(imp.stdout)
            self.assertGreaterEqual(imp_data["count"], 8)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-essentials", "kosmio-paperless", "kosmio-gamevault", "kosmio-feeds"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_52_automate_focus_maps_finance_and_narvalo(self) -> None:
        # 1. Alle 4 neuen verifizierten Arch extra-Pakete & Narvalo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("gnome-maps", "gpxsee", "gpsbabel", "homebank"):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        nar_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "narvalo.png"
        self.assertTrue(nar_png.exists())
        self.assertGreater(nar_png.stat().st_size, 100_000)

        # 2. Alle 4 neuen Engines real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            a_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_automate.py"
            fo_py = REPO_ROOT / "tools" / "kosmio-ergo" / "kosmio_focus.py"
            m_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_maps.py"
            fi_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_finance.py"

            # Automator: Preset (path + timer), Status, Remove
            for args in (
                ["apply-preset", "--preset", "paperless-inbox", "--home", str(fake_home)],
                ["apply-preset", "--preset", "gamevault-weekly", "--home", str(fake_home)],
                ["status", "--json", "--home", str(fake_home)],
                ["remove", "--name", "gamevault-weekly", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(a_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            u_dir = fake_home / ".config" / "systemd" / "user"
            self.assertTrue((u_dir / "kosmio-auto-paperless-inbox.path").exists())
            self.assertTrue((u_dir / "kosmio-auto-paperless-inbox.service").exists())
            self.assertFalse((u_dir / "kosmio-auto-gamevault-weekly.timer").exists())

            # Focus: Start (DND on + history), Eyecare on, Status JSON, Stop (DND off)
            for args in (
                ["start", "--minutes", "25", "--label", "Kosmio Sprint", "--home", str(fake_home)],
                ["eyecare", "--state", "on", "--interval", "20", "--home", str(fake_home)],
                ["stop", "--home", str(fake_home)],
                ["--dry-run", "eye-break-ping"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(fo_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            st_fo = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(fo_py), "status", "--json", "--home", str(fake_home)], capture_output=True, text=True, check=True, env=env).stdout
            )
            self.assertEqual(st_fo["today_focus_minutes"], 25)
            self.assertTrue(st_fo["eye_care_enabled"])
            self.assertFalse(st_fo["cosmic_dnd_active"])
            self.assertTrue((u_dir / "kosmio-eyecare.timer").exists())

            # Maps: Status, Launch Dry-Run, Convert Dry-Run & echte GPX-Analyse (Distanz & Höhenmeter)
            demo_gpx = fake_home / "tour.gpx"
            demo_gpx.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<gpx version="1.1"><trk><trkseg>'
                '<trkpt lat="48.1351" lon="11.5820"><ele>520</ele></trkpt>'
                '<trkpt lat="48.1451" lon="11.5820"><ele>565</ele></trkpt>'
                '</trkseg></trk></gpx>\n',
                encoding="utf-8",
                newline="\n",
            )
            for args in (
                ["status", "--json"],
                ["--dry-run", "launch", "--app", "maps"],
                ["--dry-run", "launch", "--app", "gpxsee", "--file", str(demo_gpx)],
                ["--dry-run", "convert", "--input", str(demo_gpx), "--output", str(fake_home / "tour.kml")],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(m_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            gpx_info = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(m_py), "inspect-gpx", "--file", str(demo_gpx), "--json"], capture_output=True, text=True, check=True, env=env).stdout
            )
            self.assertEqual(gpx_info["trackpoints"], 2)
            self.assertGreater(gpx_info["distance_km"], 1.0)
            self.assertEqual(gpx_info["elevation_gain_m"], 45.0)

            # Finance: Status, HomeBank Dry-Run & echter Sparkasse CSV -> HomeBank CSV Konverter
            bank_csv = fake_home / "sparkasse.csv"
            hb_csv = fake_home / "sparkasse_homebank.csv"
            bank_csv.write_text(
                "Buchungstag;Beguenstigter/Zahlungspflichtiger;Verwendungszweck;Betrag\n"
                "19.12.2026;Stadtwerke;Strom Abschlag;-124,50\n"
                "20.12.2026;Arbeitgeber GmbH;Gehalt Dezember;3.450,00\n",
                encoding="utf-8",
                newline="\n",
            )
            for args in (
                ["status", "--json"],
                ["--dry-run", "homebank"],
                ["convert-csv", "--input", str(bank_csv), "--output", str(hb_csv), "--bank", "sparkasse"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(fi_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            hb_lines = hb_csv.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(hb_lines), 2)
            self.assertIn("2026-12-19;4;;Stadtwerke;Strom Abschlag;-124.50;;kosmio-import", hb_lines[0])
            self.assertIn("2026-12-20;4;;Arbeitgeber GmbH;Gehalt Dezember;3450.00;;kosmio-import", hb_lines[1])

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-automate", "kosmio-focus", "kosmio-maps", "kosmio-finance"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_53_weather_wont_do_16_18_and_hirundo(self) -> None:
        # 1. Verifiziertes Arch extra-Paket gnome-weather, WONT_DO #16-#18 & Hirundo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        self.assertIn("\ngnome-weather\n", f"\n{pkgs_txt}\n")

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        for marker in ("authenticator", "oath-toolkit", "decoder", "zbar", "dialect"):
            self.assertIn(marker, wont_do)

        hir_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "hirundo.png"
        self.assertTrue(hir_png.exists())
        self.assertGreater(hir_png.stat().st_size, 100_000)

        # 2. kosmio-weather real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)
            w_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_weather.py"

            for args in (
                ["set-location", "--city", "muenchen", "--home", str(fake_home)],
                ["--dry-run", "forecast", "--json", "--home", str(fake_home)],
                ["--dry-run", "launch"],
                ["schedule-daily", "--time", "07:30", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(w_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)

            st = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(w_py), "status", "--json", "--home", str(fake_home)], capture_output=True, text=True, check=True, env=env).stdout
            )
            self.assertEqual(st["location"]["name"], "München")
            self.assertTrue(st["daily_timer_configured"])
            self.assertTrue((fake_home / ".config" / "systemd" / "user" / "kosmio-auto-weather-daily.timer").exists())

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-weather", build_sh)
        self.assertIn("/usr/local/bin/kosmio-weather", prof_sh)

    def test_54_integrity_photos_subtitles_wont_do_19_and_testudo(self) -> None:
        # 1. Alle 4 verifizierten Arch extra-Pakete, WONT_DO #19 & Testudo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("collision", "par2cmdline", "shotwell", "aegisub"):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("musescore", wont_do)
        self.assertIn("hydrogen", wont_do)

        tes_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "testudo.png"
        self.assertTrue(tes_png.exists())
        self.assertGreater(tes_png.stat().st_size, 100_000)

        # 2. Alle 3 neuen Engines real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            i_py = REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_integrity.py"
            ph_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_photos.py"
            su_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_subtitles.py"

            # Integrity: SHA-256 hash & verify match, PAR2 dry-run, collision dry-run, real shred --confirm
            demo_bin = fake_home / "archive.bin"
            demo_bin.write_bytes(b"KOSMIO-ARCHIVE-2026")
            hr = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(i_py), "hash", "--file", str(demo_bin), "--json"], capture_output=True, text=True, check=True, env=env).stdout
            )
            self.assertEqual(len(hr["digest"]), 64)
            hr2 = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(i_py), "hash", "--file", str(demo_bin), "--expected", hr["digest"], "--json"], capture_output=True, text=True, check=True, env=env).stdout
            )
            self.assertTrue(hr2["match"])
            for args in (
                ["status", "--json"],
                ["--dry-run", "collision"],
                ["--dry-run", "par2", "--action", "create", "--file", str(demo_bin), "--redundancy", "10"],
                ["shred", "--file", str(demo_bin), "--confirm"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(i_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            self.assertFalse(demo_bin.exists())

            # Photos: Status, Shotwell dry-run & reale YYYY/MM-Sortierung
            cam_dir = fake_home / "Bilder" / "Kamera"
            cam_dir.mkdir(parents=True, exist_ok=True)
            (cam_dir / "urlaub_01.jpg").write_bytes(b"JPEG-DEMO")
            for args in (
                ["status", "--json", "--home", str(fake_home)],
                ["--dry-run", "shotwell"],
                ["organize", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(ph_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            organized = list((fake_home / "Bilder" / "Alben").rglob("urlaub_01.jpg"))
            self.assertEqual(len(organized), 1)

            # Subtitles: Status, Aegisub dry-run, real SRT time-shift (+1.5s), real SRT -> WebVTT, Mux dry-run
            srt_in = fake_home / "film.srt"
            srt_out = fake_home / "film_synced.srt"
            vtt_out = fake_home / "film.vtt"
            srt_in.write_text("1\n00:00:01,000 --> 00:00:03,500\nHallo Kosmio OS!\n", encoding="utf-8", newline="\n")
            for args in (
                ["status", "--json"],
                ["--dry-run", "aegisub", "--file", str(srt_in)],
                ["shift", "--input", str(srt_in), "--output", str(srt_out), "--offset", "1.5"],
                ["to-vtt", "--input", str(srt_out), "--output", str(vtt_out)],
                ["--dry-run", "mux", "--video", str(fake_home / "film.mkv"), "--subtitle", str(srt_out), "--output", str(fake_home / "out.mkv")],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(su_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)
            self.assertIn("00:00:02,500 --> 00:00:05,000", srt_out.read_text(encoding="utf-8"))
            vtt_txt = vtt_out.read_text(encoding="utf-8")
            self.assertTrue(vtt_txt.startswith("WEBVTT"))
            self.assertIn("00:00:02.500 --> 00:00:05.000", vtt_txt)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-integrity", "kosmio-photos", "kosmio-subtitles"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_55_bootperf_recorder_diagrams_classics_codename_wallpapers_and_pavo(self) -> None:
        # 1. Alle 9 neuen verifizierten Arch extra-Pakete & Pavo Artwork
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in (
            "gnome-sound-recorder",
            "vym",
            "graphviz",
            "aisleriot",
            "gnome-chess",
            "gnuchess",
            "gnome-sudoku",
            "gnome-mines",
            "gnome-mahjongg",
        ):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        pavo_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "pavo.png"
        self.assertTrue(pavo_png.exists())
        self.assertGreater(pavo_png.stat().st_size, 100_000)

        # 2. Alle 35 echten Tier-Codename-Wallpapers in Full Color & Greyscale x 4 Auflösungen (= 280 JPEGs) prüfen
        codenames = json.loads((REPO_ROOT / "releases" / "codenames.json").read_text(encoding="utf-8"))["animals"]
        self.assertGreaterEqual(len(codenames), 35)
        cn_manifest_path = REPO_ROOT / "wallpapers" / "codenames" / "codenames-wallpapers.json"
        self.assertTrue(cn_manifest_path.exists())
        cn_manifest = json.loads(cn_manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(cn_manifest["total_animals"], len(codenames))
        self.assertEqual(cn_manifest["total_files"], len(codenames) * 8)

        for animal in codenames:
            cid = animal["codename"].lower()
            for tone in ("color", "greyscale"):
                for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                    wp = REPO_ROOT / "wallpapers" / "codenames" / cid / tone / f"kosmio-codename-{cid}-{tone}-{res_tag}.jpg"
                    self.assertTrue(wp.exists(), f"Fehlendes Tier-Wallpaper: {wp}")
                    raw = wp.read_bytes()
                    self.assertTrue(raw.startswith(b"\xff\xd8\xff"), f"Ungültiges JPEG: {wp}")
                    self.assertGreater(len(raw), 15_000)

        # 3. kosmio-wallpaper Codename-Selektor & alle 4 neuen Engines im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            wp_py = REPO_ROOT / "tools" / "kosmio-wallpaper" / "kosmio_wallpaper.py"
            bp_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_bootperf.py"
            rc_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_recorder.py"
            dg_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_diagrams.py"
            cl_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_classics.py"

            for args in (
                ["--base-dir", str(REPO_ROOT / "wallpapers"), "--resolution", "5120x2160", "list-codenames"],
                ["--base-dir", str(REPO_ROOT / "wallpapers"), "--resolution", "3440x1440", "--dry-run", "codename", "pavo", "--tone", "color"],
                ["--base-dir", str(REPO_ROOT / "wallpapers"), "--resolution", "3840x2160", "--dry-run", "codename", "lupo", "--tone", "greyscale"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(wp_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)

            plot_svg = fake_home / "boot.svg"
            dot_file = fake_home / "flow.dot"
            for script, arg_sets in [
                (bp_py, [
                    ["status", "--json"],
                    ["plot", "--output", str(plot_svg)],
                ]),
                (rc_py, [
                    ["status", "--json"],
                    ["--dry-run", "launch", "--rnnoise"],
                    ["--dry-run", "normalize", "--input", str(fake_home / "memo.flac"), "--lufs", "-16"],
                ]),
                (dg_py, [
                    ["status", "--json"],
                    ["--dry-run", "vym"],
                    ["template", "--name", "flowchart", "--output", str(dot_file)],
                    ["--dry-run", "render", "--input", str(dot_file), "--output", str(fake_home / "flow.svg"), "--format", "svg"],
                ]),
                (cl_py, [
                    ["status", "--json"],
                    ["--dry-run", "launch", "--game", "solitaire"],
                    ["--dry-run", "launch", "--game", "chess"],
                ]),
            ]:
                for args in arg_sets:
                    r = subprocess.run([sys.executable, "-W", "error", str(script), *args], capture_output=True, text=True, check=True, env=env)
                    self.assertEqual(r.returncode, 0)

            self.assertTrue(plot_svg.exists())
            self.assertIn("<svg", plot_svg.read_text(encoding="utf-8"))
            self.assertIn("digraph KosmioFlow", dot_file.read_text(encoding="utf-8"))

        # 4. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-bootperf", "kosmio-recorder", "kosmio-diagrams", "kosmio-classics"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_56_hex_wont_do_20_22_and_gazelo(self) -> None:
        # 1. Verifiziertes Arch extra-Paket ghex, WONT_DO #20-#22, Gazelo Artwork & 8 echte Tier-Wallpapers
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        self.assertIn("\nghex\n", f"\n{pkgs_txt}\n")

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        for marker in ("kosmio-timetrack", "stellarium", "klavaro"):
            self.assertIn(marker, wont_do)

        gaz_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "gazelo.png"
        self.assertTrue(gaz_png.exists())
        self.assertTrue(gaz_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "gazelo" / tone / f"kosmio-codename-gazelo-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Gazelo-Wallpaper: {wp}")

        # 2. kosmio-hex real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            h_py = REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_hex.py"
            bin_a = tmp / "sample_a.bin"
            bin_b = tmp / "sample_b.bin"
            bin_a.write_bytes(b"\x7fELF\x02\x01\x01\x00KOSMIO_SAVE_V1\x00\x01")
            bin_b.write_bytes(b"\x7fELF\x02\x01\x01\x00KOSMIO_SAVE_V2\x00\x01")

            ins = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(h_py), "inspect", "--file", str(bin_a), "--json"], capture_output=True, text=True, check=True).stdout
            )
            self.assertIn("ELF Binary", ins["detected_type"])

            st_out = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(h_py), "strings", "--file", str(bin_a), "--json"], capture_output=True, text=True, check=True).stdout
            )
            self.assertIn("KOSMIO_SAVE_V1", st_out["strings"])

            df = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(h_py), "diff", "--file-a", str(bin_a), "--file-b", str(bin_b), "--json"], capture_output=True, text=True, check=True).stdout
            )
            self.assertFalse(df["identical"])
            self.assertEqual(df["total_byte_differences"], 1)

            for args in (
                ["status", "--json"],
                ["--dry-run", "ghex", "--file", str(bin_a)],
                ["dump", "--file", str(bin_a), "--length", "32"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(h_py), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-hex", build_sh)
        self.assertIn("/usr/local/bin/kosmio-hex", prof_sh)

    def test_57_drivers_logs_vmlab_wont_do_23_and_bizono(self) -> None:
        # 1. Verifizierte Arch extra-Pakete gnome-logs & gnome-boxes, WONT_DO #23, Bizono Artwork & 8 Wallpapers
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("gnome-logs", "gnome-boxes"):
            self.assertIn(f"\n{p}\n", f"\n{pkgs_txt}\n")

        wont_do = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("bleachbit", wont_do)
        self.assertIn("kosmio-cleaner", wont_do)

        biz_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "bizono.png"
        self.assertTrue(biz_png.exists())
        self.assertTrue(biz_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "bizono" / tone / f"kosmio-codename-bizono-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Bizono-Wallpaper: {wp}")

        # 2. Alle 3 neuen Engines real & im Strict-Mode (-W error) testen
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dr_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_drivers.py"
            lg_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_logs.py"
            vm_py = REPO_ROOT / "tools" / "kosmio-virt" / "kosmio_vmlab.py"

            hw_md = tmp / "hw.md"
            for args in (
                ["status", "--json"],
                ["export", "--output", str(hw_md)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(dr_py), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)
            self.assertIn("Hardware- & Treiber-Steckbrief", hw_md.read_text(encoding="utf-8"))

            raw_log = tmp / "raw.log"
            anon_log = tmp / "anon.log"
            raw_log.write_text("host=workstation ip=192.168.178.42 mac=aa:bb:cc:dd:ee:ff err=test\n", encoding="utf-8", newline="\n")
            for args in (
                ["status", "--json"],
                ["--dry-run", "gnome-logs"],
                ["export-anon", "--input", str(raw_log), "--output", str(anon_log)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(lg_py), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)
            anon_txt = anon_log.read_text(encoding="utf-8")
            self.assertNotIn("192.168.178.42", anon_txt)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", anon_txt)
            self.assertIn("[IP-REDACTED]", anon_txt)
            self.assertIn("[MAC-REDACTED]", anon_txt)

            vm_dir = tmp / "vms"
            for args in (
                ["status", "--json"],
                ["--dry-run", "launch", "--app", "boxes"],
                ["create", "--name", "win11-lab", "--profile", "windows11", "--iso", str(tmp / "win11.iso"), "--out-dir", str(vm_dir)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(vm_py), *args], capture_output=True, text=True, check=True)
                self.assertEqual(r.returncode, 0)
            vm_xml = (vm_dir / "win11-lab.xml").read_text(encoding="utf-8")
            self.assertIn("<tpm model='tpm-crb'>", vm_xml)
            self.assertIn("version='2.0'", vm_xml)
            self.assertIn("firmware='efi'", vm_xml)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-drivers", "kosmio-logs", "kosmio-vmlab"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_58_winlegacy_9x_xp_3d_sm3_and_salamandro(self) -> None:
        # 1. Desktop-Starter, Salamandro Artwork & 8 echte Salamander-Wallpapers
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio-winlegacy.desktop").exists())
        sal_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "salamandro.png"
        self.assertTrue(sal_png.exists())
        self.assertTrue(sal_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "salamandro" / tone / f"kosmio-codename-salamandro-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Salamandro-Wallpaper: {wp}")

        # 2. kosmio-winlegacy für Win98SE, WinXP (QEMU & VirtualBox), VFIO & 3D-Companion-ISO real testen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)
            wl_py = REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_winlegacy.py"

            win98_iso = fake_home / "Win98SE.iso"
            winxp_iso = fake_home / "WinXP_SP3.iso"
            win98_iso.write_bytes(b"WIN98-BYO-ISO")
            winxp_iso.write_bytes(b"WINXP-BYO-ISO")

            # Win98SE QEMU (512 MB Limit, Pentium III, SB16, VMware SVGA 128 MB für SoftGPU SM 3.0)
            r98 = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "create", "--name", "win98-retro", "--mode", "win98se", "--iso", str(win98_iso), "--backend", "qemu", "--ram-mb", "1024", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("vmware-svga,vgamem_mb=128", r98.stdout)
            self.assertIn("sb16", r98.stdout)
            self.assertIn("-m 512M", r98.stdout)

            # WinXP SP3 QEMU (SM 3.0, AC97, E1000, USB-Tablet) + VirtualBox + VFIO Dry-Run
            rxp = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "create", "--name", "winxp-3d", "--mode", "winxp", "--iso", str(winxp_iso), "--backend", "qemu", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("AC97", rxp.stdout)
            self.assertIn("usb-tablet", rxp.stdout)
            self.assertIn("Shader Model 3.0", rxp.stdout)

            rvb = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "winxp-vbox", "--mode", "winxp", "--iso", str(winxp_iso), "--backend", "virtualbox", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("VBoxManage createvm", rvb.stdout)
            self.assertIn("--graphicscontroller vboxvga", rvb.stdout)

            rvfio = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "winxp-vfio", "--mode", "winxp", "--iso", str(winxp_iso), "--vfio-pci", "0000:01:00.0", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("vfio-pci,host=0000:01:00.0", rvfio.stdout)

            # Windows 3.11 / DOS (486, Cirrus SVGA, SB16 + AdLib, Floppy-Boot)
            dos_fdd = fake_home / "dos622.img"
            dos_fdd.write_bytes(b"DOS-FDD")
            r311 = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "win311-dos", "--mode", "win311", "--iso", str(win98_iso), "--floppy", str(dos_fdd), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("cirrus-vga,vgamem_mb=4", r311.stdout)
            self.assertIn("adlib", r311.stdout)
            self.assertIn("-fda", r311.stdout)
            self.assertIn("-no-acpi", r311.stdout)

            # Windows ME (Pentium III, 512 MB Limit, SoftGPU SM 3.0 & USB-Tablet)
            rme = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "winme-retro", "--mode", "winme", "--iso", str(win98_iso), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("-m 512M", rme.stdout)
            self.assertIn("usb-tablet", rme.stdout)
            self.assertIn("vmware-svga,vgamem_mb=128", rme.stdout)

            # Windows Vista SP2 DirectX 10 / 10.1 (QEMU Penryn + 256 MB + Intel-HDA, Q35 VFIO PCIe, VirtualBox VBoxSVGA WDDM)
            rvista_q = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "create", "--name", "winvista-dx10", "--mode", "winvista", "--iso", str(winxp_iso), "--backend", "qemu", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("Penryn", rvista_q.stdout)
            self.assertIn("intel-hda", rvista_q.stdout)
            self.assertIn("vmware-svga,vgamem_mb=256", rvista_q.stdout)
            self.assertIn("DirectX 10 / 10.1", rvista_q.stdout)
            self.assertIn("wined3d-dx10", rvista_q.stdout)

            rvista_vfio = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "winvista-vfio", "--mode", "winvista", "--iso", str(winxp_iso), "--vfio-pci", "0000:01:00.0", "--vfio-audio", "0000:01:00.1", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("-M q35", rvista_vfio.stdout)
            self.assertIn("pcie-root-port", rvista_vfio.stdout)
            self.assertIn("vfio-pci,host=0000:01:00.0,bus=pcie.1,multifunction=on,x-vga=on", rvista_vfio.stdout)
            self.assertIn("vfio-pci,host=0000:01:00.1,bus=pcie.1", rvista_vfio.stdout)

            rvista_vb = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "create", "--name", "winvista-vb", "--mode", "winvista", "--iso", str(winxp_iso), "--backend", "virtualbox", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("--graphicscontroller vboxsvga", rvista_vb.stdout)
            self.assertIn("--accelerate-3d on", rvista_vb.stdout)
            self.assertIn("--ioapic on", rvista_vb.stdout)
            self.assertIn("--hpet on", rvista_vb.stdout)
            self.assertIn("vbox-wddm", rvista_vb.stdout)

            # Status JSON + Fetch 3D Pack (inkl. WineD3D DX10 & dgVoodoo2) + Companion-ISO Vista DX10 Skripte prüfen
            st_out = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "status", "--json", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            st_data = json.loads(st_out.stdout)
            self.assertIn("wined3d-dx10", st_data["vista_dx10_modes"])
            self.assertIn("vbox-wddm", st_data["vista_dx10_modes"])
            self.assertIn("warp", st_data["vista_dx10_modes"])
            self.assertIn("vfio", st_data["vista_dx10_modes"])

            ft_out = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "fetch-3d-pack", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("wined3d_dx10", ft_out.stdout)
            self.assertIn("dgvoodoo2", ft_out.stdout)

            for args in (
                ["--dry-run", "start", "--name", "winxp-3d", "--home", str(fake_home)],
                ["--dry-run", "snapshot", "--name", "winxp-3d", "--action", "create", "--snap", "fresh-xp", "--home", str(fake_home)],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(wl_py), *args], capture_output=True, text=True, check=True, env=env)
                self.assertEqual(r.returncode, 0)

            drivers_root = fake_home / ".local" / "share" / "kosmio" / "winlegacy" / "drivers"
            self.assertTrue((drivers_root / "kosmio-winlegacy-3d-drivers.iso").exists())
            stage_dir = drivers_root / "companion-stage"
            if stage_dir.exists():
                self.assertIn("/with_wddm", (stage_dir / "SETUP-VISTA-DX10.bat").read_text(encoding="ascii"))
                self.assertIn("d3d10_1.dll", (stage_dir / "DEPLOY-VISTA-DX10-GAME.bat").read_text(encoding="ascii"))
                self.assertIn("KB971644", (stage_dir / "VISTA-DX10-README.txt").read_text(encoding="utf-8"))

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-winlegacy", build_sh)
        self.assertIn("kosmio-winlegacy.desktop", build_sh)
        self.assertIn("/usr/local/bin/kosmio-winlegacy", prof_sh)

    def test_59_passthrough_assistants_vfio_usb_winlegacy_vmlab(self) -> None:
        pt_py = REPO_ROOT / "tools" / "kosmio-virt" / "kosmio_passthrough.py"
        wl_py = REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_winlegacy.py"
        vl_py = REPO_ROOT / "tools" / "kosmio-virt" / "kosmio_vmlab.py"
        self.assertTrue(pt_py.exists())
        self.assertTrue((REPO_ROOT / "tools" / "kosmio-virt" / "kosmio-passthrough.desktop").exists())

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fake_sys = root / "sys"
            fake_proc = root / "proc"
            fake_root = root / "etcroot"
            fake_home = root / "home"
            fake_proc.mkdir(parents=True)
            fake_home.mkdir(parents=True)
            (fake_proc / "cpuinfo").write_text("vendor_id : GenuineIntel\nflags : fpu vmx sse4_1\n", encoding="utf-8")
            (fake_proc / "cmdline").write_text("root=/dev/nvme0n1p2 intel_iommu=on iommu=pt\n", encoding="utf-8")

            # Simulierte IOMMU-Gruppen + Boot-iGPU + Zweit-GPU (NVIDIA) + HDMI-Audio + USB-Gamepad
            (fake_sys / "kernel" / "iommu_groups" / "1").mkdir(parents=True)
            (fake_sys / "kernel" / "iommu_groups" / "2").mkdir(parents=True)
            (fake_sys / "module" / "vfio_pci").mkdir(parents=True)

            igpu = fake_sys / "bus" / "pci" / "devices" / "0000_00_02.0"
            igpu.mkdir(parents=True)
            (igpu / "class").write_text("0x030000\n", encoding="utf-8")
            (igpu / "vendor").write_text("0x8086\n", encoding="utf-8")
            (igpu / "device").write_text("0x9a49\n", encoding="utf-8")
            (igpu / "boot_vga").write_text("1\n", encoding="utf-8")
            (igpu / "iommu_group").write_text("1\n", encoding="utf-8")
            (igpu / "label").write_text("Intel Iris Xe iGPU\n", encoding="utf-8")

            dgpu = fake_sys / "bus" / "pci" / "devices" / "0000_01_00.0"
            dgpu.mkdir(parents=True)
            (dgpu / "class").write_text("0x030000\n", encoding="utf-8")
            (dgpu / "vendor").write_text("0x10de\n", encoding="utf-8")
            (dgpu / "device").write_text("0x1b80\n", encoding="utf-8")
            (dgpu / "boot_vga").write_text("0\n", encoding="utf-8")
            (dgpu / "iommu_group").write_text("2\n", encoding="utf-8")
            (dgpu / "label").write_text("NVIDIA GeForce GTX 1080\n", encoding="utf-8")

            haud = fake_sys / "bus" / "pci" / "devices" / "0000_01_00.1"
            haud.mkdir(parents=True)
            (haud / "class").write_text("0x040300\n", encoding="utf-8")
            (haud / "vendor").write_text("0x10de\n", encoding="utf-8")
            (haud / "device").write_text("0x10f0\n", encoding="utf-8")
            (haud / "iommu_group").write_text("2\n", encoding="utf-8")
            (haud / "label").write_text("NVIDIA GP104 HD Audio\n", encoding="utf-8")

            usb1 = fake_sys / "bus" / "usb" / "devices" / "1-3"
            usb1.mkdir(parents=True)
            (usb1 / "idVendor").write_text("045e\n", encoding="utf-8")
            (usb1 / "idProduct").write_text("028e\n", encoding="utf-8")
            (usb1 / "manufacturer").write_text("Microsoft\n", encoding="utf-8")
            (usb1 / "product").write_text("Xbox 360 Controller\n", encoding="utf-8")

            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # 1. Passthrough-Scan (IOMMU, Boot-VGA-Schutz, gekoppeltes HDMI-Audio & USB)
            sc = subprocess.run(
                [sys.executable, "-W", "error", str(pt_py), "scan", "--json", "--sysfs", str(fake_sys), "--procfs", str(fake_proc), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            data = json.loads(sc.stdout)
            self.assertTrue(data["readiness"]["iommu_active"])
            self.assertEqual(data["readiness"]["iommu_groups"], 2)
            self.assertEqual(len(data["gpus"]), 2)
            nvidia = [g for g in data["gpus"] if g["pci_addr"] == "0000:01:00.0"][0]
            self.assertEqual(nvidia["audio_pci_addr"], "0000:01:00.1")
            self.assertEqual(nvidia["audio_vid_did"], "10de:10f0")
            self.assertFalse(nvidia["boot_vga"])
            self.assertEqual(data["usb_devices"][0]["vid_pid"], "045e:028e")

            # 2. Boot-VGA-Schutz beim Live-Bind (Exit 2 ohne --force!)
            r_prot = subprocess.run(
                [sys.executable, "-W", "error", str(pt_py), "--dry-run", "bind", "--pci", "0000:00:02.0", "--sysfs", str(fake_sys)],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(r_prot.returncode, 2)

            # 3. 1-Klick VFIO-Vorbereitung + Preset-Speicherung
            subprocess.run(
                [
                    sys.executable, "-W", "error", str(pt_py), "prepare-vfio",
                    "--ids", "10de:1b80,10de:10f0", "--cpu-vendor", "intel",
                    "--root-dir", str(fake_root), "--vfio-pci", "0000:01:00.0",
                    "--vfio-audio", "0000:01:00.1", "--usb-host", "045e:028e", "--home", str(fake_home),
                ],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("options vfio-pci ids=10de:1b80,10de:10f0", (fake_root / "etc" / "modprobe.d" / "kosmio-vfio.conf").read_text(encoding="utf-8"))
            self.assertIn("intel_iommu=on iommu=pt", (fake_root / "etc" / "kernel" / "cmdline.d" / "60-kosmio-iommu.conf").read_text(encoding="utf-8"))
            self.assertTrue((fake_home / ".config" / "kosmio" / "passthrough-preset.json").exists())

            # 4. WinLegacy Vista DX10 + Code-43-Schutz + USB-Passthrough (QEMU & VirtualBox) + Scan
            dummy_iso = root / "Vista_SP2.iso"
            dummy_iso.write_bytes(b"ISO")
            r_wl_q = subprocess.run(
                [
                    sys.executable, "-W", "error", str(wl_py), "--dry-run", "create",
                    "--name", "vista-pt", "--mode", "winvista", "--iso", str(dummy_iso),
                    "--vfio-pci", "0000:01:00.0", "--vfio-audio", "0000:01:00.1",
                    "--usb-host", "045e:028e", "--home", str(fake_home),
                ],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("hv_vendor_id=KosmioOS,kvm=off", r_wl_q.stdout)
            self.assertIn("usb-host,bus=usb.0,vendorid=0x045e,productid=0x028e", r_wl_q.stdout)

            r_wl_vb = subprocess.run(
                [
                    sys.executable, "-W", "error", str(wl_py), "--dry-run", "create",
                    "--name", "vista-vb-usb", "--mode", "winvista", "--iso", str(dummy_iso),
                    "--backend", "virtualbox", "--usb-host", "045e:028e", "--home", str(fake_home),
                ],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("usbfilter add 0", r_wl_vb.stdout)
            self.assertIn("--vendorid 045e", r_wl_vb.stdout)

            r_wl_sc = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "scan-passthrough", "--json", "--sysfs", str(fake_sys), "--procfs", str(fake_proc), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertEqual(len(json.loads(r_wl_sc.stdout)["gpus"]), 2)

            # 5. VM-Lab Libvirt XML mit GPU + HDMI-Audio + USB <hostdev> & NVIDIA Code-43-Schutz
            vm_out = root / "vmlab-out"
            subprocess.run(
                [
                    sys.executable, "-W", "error", str(vl_py), "create",
                    "--name", "win11-vfio", "--profile", "windows11", "--iso", str(dummy_iso),
                    "--out-dir", str(vm_out), "--vfio-pci", "0000:01:00.0",
                    "--vfio-audio", "0000:01:00.1", "--usb-host", "045e:028e",
                ],
                capture_output=True, text=True, check=True, env=env,
            )
            xml_txt = (vm_out / "win11-vfio.xml").read_text(encoding="utf-8")
            self.assertIn("<vendor_id state='on' value='KosmioOS'/>", xml_txt)
            self.assertIn("<hidden state='on'/>", xml_txt)
            self.assertIn("<address domain='0x0000' bus='0x01' slot='0x00' function='0x0'/>", xml_txt)
            self.assertIn("<address domain='0x0000' bus='0x01' slot='0x00' function='0x1'/>", xml_txt)
            self.assertIn("<vendor id='0x045e'/>", xml_txt)
            self.assertIn("<video><model type='none'/></video>", xml_txt)

        # 6. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-passthrough", build_sh)
        self.assertIn("kosmio-passthrough.desktop", build_sh)
        self.assertIn("/usr/local/bin/kosmio-passthrough", prof_sh)

    def test_60_winlegacy_host_startmenu_games_integration(self) -> None:
        wl_py = REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_winlegacy.py"
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            vista_iso = fake_home / "Vista_SP2.iso"
            win98_iso = fake_home / "Win98SE.iso"
            vista_iso.write_bytes(b"VISTA-ISO")
            win98_iso.write_bytes(b"WIN98-ISO")

            # 1. Zwei BYO-Windows-VMs anlegen (Vista DX10 & Win98SE)
            subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "create", "--name", "winvista-dx10", "--mode", "winvista", "--iso", str(vista_iso), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "create", "--name", "win98-retro", "--mode", "win98se", "--iso", str(win98_iso), "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )

            # 2. Spiel direkt per add-game ins Host-Startmenü aufnehmen
            subprocess.run(
                [
                    sys.executable, "-W", "error", str(wl_py), "add-game",
                    "--vm", "winvista-dx10", "--title", "Crysis",
                    "--exe", r"C:\Spiele\Crysis\Bin32\Crysis.exe", "--args", "-dx10",
                    "--home", str(fake_home),
                ],
                capture_output=True, text=True, check=True, env=env,
            )
            desk_crysis = fake_home / ".local" / "share" / "applications" / "kosmio-winlegacy-game-winvista-dx10-crysis.desktop"
            self.assertTrue(desk_crysis.exists())
            desk_txt = desk_crysis.read_text(encoding="utf-8")
            self.assertIn("Name=Crysis (Windows Vista • DX10)", desk_txt)
            self.assertIn("Exec=/usr/local/bin/kosmio-winlegacy launch-game --id winvista-dx10-crysis", desk_txt)
            self.assertIn("Categories=Game;Emulator;X-Kosmio-WinLegacy;", desk_txt)

            # 3. Automatischer Sync aus Gast-Shared-Folder (TSV von EXPORT-HOST-GAMES.bat & JSON)
            menu_dir = fake_home / "Dokumente" / "Kosmio-WinLegacy-Share" / "host-menu"
            menu_dir.mkdir(parents=True, exist_ok=True)
            (menu_dir / "win98-retro.tsv").write_text(
                "# title\texe\targs\tworkdir\n"
                "Age of Empires II\tC:\\Spiele\\AoE2\\empires2.exe\t\tC:\\Spiele\\AoE2\n",
                encoding="utf-8",
            )
            (menu_dir / "winvista-dx10.json").write_text(
                json.dumps({"games": [{"title": "BioShock", "exe": r"C:\Spiele\BioShock\Builds\Release\Bioshock.exe", "args": "-dx10"}]}),
                encoding="utf-8",
            )
            subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "sync-games", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )

            # 4. list-games --json prüft alle 3 Host-Startmenü-Spiele
            lg = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "list-games", "--json", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            lg_data = json.loads(lg.stdout)
            self.assertEqual(lg_data["count"], 3)
            self.assertTrue(all(g["in_host_startmenu"] for g in lg_data["games"]))

            # 5. launch-game Dry-Run prüft Auto-Launch-Skript & Boot ohne Setup-ISO (order=cd)
            ln = subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "--dry-run", "launch-game", "--id", "winvista-dx10-crysis", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertIn("Crysis.exe", ln.stdout)
            self.assertIn("order=cd", ln.stdout)

            # 6. remove-game löscht Startmenü-.desktop-Datei & Katalog-Eintrag
            subprocess.run(
                [sys.executable, "-W", "error", str(wl_py), "remove-game", "--id", "winvista-dx10-crysis", "--home", str(fake_home)],
                capture_output=True, text=True, check=True, env=env,
            )
            self.assertFalse(desk_crysis.exists())

            # 7. Companion-ISO Gast-Skripte prüfen
            stage_dir = fake_home / ".local" / "share" / "kosmio" / "winlegacy" / "drivers" / "companion-stage"
            if stage_dir.exists():
                self.assertTrue((stage_dir / "EXPORT-HOST-GAMES.bat").exists())
                self.assertTrue((stage_dir / "INSTALL-HOST-AUTOLAUNCH.bat").exists())

    def test_61_arcade_dynamic_desktop_family_lan_and_tukano(self) -> None:
        # 1. Tukano Emblem & alle 8 echten Tukan-Wallpapers prüfen
        tuk_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "tukano.png"
        self.assertTrue(tuk_png.exists(), "tukano.png fehlt")
        self.assertTrue(tuk_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "tukano" / tone / f"kosmio-codename-tukano-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Tukano-Wallpaper: {wp}")

        # 2. Alle 4 neuen Desktop-Starter prüfen
        for desk in (
            REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio-arcade.desktop",
            REPO_ROOT / "tools" / "kosmio-display" / "kosmio-dynamic-desktop.desktop",
            REPO_ROOT / "tools" / "kosmio-security" / "kosmio-family.desktop",
            REPO_ROOT / "tools" / "kosmio-network" / "kosmio-lan.desktop",
        ):
            self.assertTrue(desk.exists(), f"Desktop-Datei fehlt: {desk}")

        ar_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_arcade.py"
        dd_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_dynamic_desktop.py"
        fm_py = REPO_ROOT / "tools" / "kosmio-security" / "kosmio_family.py"
        ln_py = REPO_ROOT / "tools" / "kosmio-network" / "kosmio_lan.py"

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td) / "home"
            fake_root = Path(td) / "etcroot"
            fake_home.mkdir(parents=True)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # A) Kosmio Arcade: Steam ACF + WinLegacy Games + Favoriten + Spielzeit + Pre-Snapshot Launch
            steam_dir = fake_home / ".local" / "share" / "Steam" / "steamapps"
            steam_dir.mkdir(parents=True)
            (steam_dir / "appmanifest_400.acf").write_text('"AppState"\n{\n  "appid" "400"\n  "name" "Portal"\n}\n', encoding="utf-8")
            wl_dir = fake_home / ".local" / "share" / "kosmio" / "winlegacy"
            wl_dir.mkdir(parents=True)
            (wl_dir / "games.json").write_text(
                json.dumps({"games": [{"id": "winvista-crysis", "vm": "winvista-dx10", "mode": "winvista", "title": "Crysis", "exe": r"C:\Spiele\Crysis.exe"}]}),
                encoding="utf-8",
            )
            subprocess.run([sys.executable, "-W", "error", str(ar_py), "favorite", "--id", "winlegacy:winvista-crysis", "--state", "on", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(ar_py), "log-playtime", "--id", "winlegacy:winvista-crysis", "--minutes", "45", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            ls_ar = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(ar_py), "list", "--json", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env).stdout
            )
            ids_found = {g["id"] for g in ls_ar["games"]}
            self.assertIn("steam:400", ids_found)
            self.assertIn("winlegacy:winvista-crysis", ids_found)
            r_ln = subprocess.run([sys.executable, "-W", "error", str(ar_py), "--dry-run", "launch", "--id", "winlegacy:winvista-crysis", "--pre-backup", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("Pre-Snapshot", r_ln.stdout)

            # B) Kosmio Dynamic Desktop: Offline-Sonnenstand (Tag=light, Nacht=dark) + systemd Timer + Tier-Rotation
            subprocess.run([sys.executable, "-W", "error", str(dd_py), "--repo-root", str(REPO_ROOT), "configure", "--theme", "macos", "--city", "berlin", "--rotate", "daily", "--tone", "color", "--enable", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((fake_home / ".config" / "systemd" / "user" / "kosmio-dynamic-desktop.timer").exists())
            ap_day = subprocess.run([sys.executable, "-W", "error", str(dd_py), "--repo-root", str(REPO_ROOT), "--dry-run", "apply", "--now", "2026-06-21T13:00:00+02:00", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("--mode light", ap_day.stdout)
            ap_night = subprocess.run([sys.executable, "-W", "error", str(dd_py), "--repo-root", str(REPO_ROOT), "--dry-run", "apply", "--now", "2026-12-20T22:30:00+01:00", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("--mode dark", ap_night.stdout)

            # C) Kosmio Family: Schutzprofil + PAM time.conf + Family DNS + Enforce (Limit & Schlafenszeit)
            fam_cfg = fake_home / ".config" / "kosmio" / "family"
            subprocess.run([sys.executable, "-W", "error", str(fm_py), "--config-dir", str(fam_cfg), "set-profile", "--user", "kind1", "--daily-limit", "60", "--bedtime-start", "21:00", "--bedtime-end", "07:00", "--block-app", "steam", "--root-dir", str(fake_root)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("*;*;kind1;!Al2100-0700", (fake_root / "etc" / "security" / "time.conf").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(fm_py), "--config-dir", str(fam_cfg), "set-dns", "--profile", "cloudflare-family", "--root-dir", str(fake_root)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("1.1.1.3", (fake_root / "etc" / "systemd" / "resolved.conf.d" / "65-kosmio-family-dns.conf").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(fm_py), "--config-dir", str(fam_cfg), "log-usage", "--user", "kind1", "--minutes", "75", "--date", "2026-12-20"], check=True, capture_output=True, text=True, env=env)
            enf = json.loads(
                subprocess.run([sys.executable, "-W", "error", str(fm_py), "--config-dir", str(fam_cfg), "--dry-run", "enforce", "--user", "kind1", "--now", "2026-12-20T22:00:00+01:00", "--json"], check=True, capture_output=True, text=True, env=env).stdout
            )
            self.assertEqual(enf["action"], "lock")
            self.assertGreaterEqual(len(enf["reasons"]), 2)

            # D) Kosmio LAN: Gerätebuch, Magic Packet Dry-Run, WoL-Timer, Health Dry-Run, Status JSON
            subprocess.run([sys.executable, "-W", "error", str(ln_py), "add-device", "--name", "Homeserver", "--mac", "aa:bb:cc:dd:ee:ff", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            wk = subprocess.run([sys.executable, "-W", "error", str(ln_py), "--dry-run", "wake", "--target", "homeserver", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("102 Bytes", wk.stdout)
            subprocess.run([sys.executable, "-W", "error", str(ln_py), "schedule-wake", "--id", "homeserver", "--on-calendar", "Mon..Fri *-*-* 07:30:00", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((fake_home / ".config" / "systemd" / "user" / "kosmio-wol-homeserver.timer").exists())
            hl = json.loads(subprocess.run([sys.executable, "-W", "error", str(ln_py), "--dry-run", "health", "--json"], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertEqual(hl["status"], "dry-run")

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-arcade", "kosmio-dynamic-desktop", "kosmio-family", "kosmio-lan"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_62_board_notes_wont_do_and_pando(self) -> None:
        # 1. Pando Emblem, 8 echte Panda-Wallpapers & WONT_DO #24/#25
        pan_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "pando.png"
        self.assertTrue(pan_png.exists(), "pando.png fehlt")
        self.assertTrue(pan_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "pando" / tone / f"kosmio-codename-pando-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Pando-Wallpaper: {wp}")

        wont_txt = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("kosmio-renamer", wont_txt)
        self.assertIn("kosmio-audiobook", wont_txt)

        # 2. Desktop-Starter prüfen
        for desk in (
            REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio-board.desktop",
            REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio-notes.desktop",
        ):
            self.assertTrue(desk.exists())

        bd_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_board.py"
        nt_py = REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_notes.py"

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td) / "home"
            fake_home.mkdir(parents=True)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # A) Kosmio Whiteboard: Neues Board, 2 Folien (Stift, Pfeil, Rechteck, Text), SVG- & Mehrseiten-PDF-Export
            bf = fake_home / "architektur.kboard.json"
            subprocess.run([sys.executable, "-W", "error", str(bd_py), "new", "--title", "Architektur", "--background", "grid", "--out", str(bf)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(bd_py), "add-stroke", "--board", str(bf), "--page", "0", "--tool", "arrow", "--color", "#00E676", "--points", "100,200;600,200"], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(bd_py), "add-stroke", "--board", str(bf), "--page", "1", "--tool", "text", "--color", "#00E5FF", "--points", "150,300", "--text", "Kosmio OS 2026.40"], check=True, capture_output=True, text=True, env=env)
            svg_dir = fake_home / "svg-out"
            pdf_out = fake_home / "architektur.pdf"
            subprocess.run([sys.executable, "-W", "error", str(bd_py), "export", "--board", str(bf), "--format", "svg", "--out", str(svg_dir)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(bd_py), "export", "--board", str(bf), "--format", "pdf", "--out", str(pdf_out)], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((svg_dir / "folie-01.svg").exists())
            self.assertTrue((svg_dir / "folie-02.svg").exists())
            self.assertIn("Kosmio OS 2026.40", (svg_dir / "folie-02.svg").read_text(encoding="utf-8"))
            self.assertTrue(pdf_out.read_bytes().startswith(b"%PDF-1.4\n"))
            self.assertIn(b"/Count 2", pdf_out.read_bytes())

            # B) Kosmio Sticky-Notes: Anlegen, Checkliste abhaken, Pinning, Suche, Markdown-Export & Löschen
            subprocess.run([sys.executable, "-W", "error", str(nt_py), "add", "--title", "Release Check", "--body", "Pando 40", "--color", "emerald", "--item", "Audit", "--item", "ISO", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            ls_nt = json.loads(subprocess.run([sys.executable, "-W", "error", str(nt_py), "list", "--json", "--query", "Pando", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertEqual(ls_nt["count"], 1)
            nid = ls_nt["notes"][0]["id"]
            subprocess.run([sys.executable, "-W", "error", str(nt_py), "toggle-item", "--id", nid, "--index", "0", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(nt_py), "pin", "--id", nid, "--state", "on", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            md_out = fake_home / "notes.md"
            subprocess.run([sys.executable, "-W", "error", str(nt_py), "export", "--out", str(md_out), "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            md_txt = md_out.read_text(encoding="utf-8")
            self.assertIn("- [x] Audit", md_txt)
            self.assertIn("- [ ] ISO", md_txt)
            subprocess.run([sys.executable, "-W", "error", str(nt_py), "delete", "--id", nid, "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            ls_after = json.loads(subprocess.run([sys.executable, "-W", "error", str(nt_py), "list", "--json", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertEqual(ls_after["count"], 0)

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-board", "kosmio-notes"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_63_scenes_snapshots_battery_hub_wont_do_and_koalo(self) -> None:
        # 1. Koalo Emblem, 8 echte Koala-Wallpapers & WONT_DO #26
        koa_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "koalo.png"
        self.assertTrue(koa_png.exists(), "koalo.png fehlt")
        self.assertTrue(koa_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "koalo" / tone / f"kosmio-codename-koalo-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Koalo-Wallpaper: {wp}")

        self.assertIn("kosmio-letters", (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8"))

        for desk in (
            REPO_ROOT / "tools" / "kosmio-system" / "kosmio-scenes.desktop",
            REPO_ROOT / "tools" / "kosmio-storage" / "kosmio-snapshots.desktop",
            REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio-battery-hub.desktop",
        ):
            self.assertTrue(desk.exists())

        sc_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_scenes.py"
        sn_py = REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_snapshots.py"
        bt_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_battery_hub.py"

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td) / "home"
            fake_sys = Path(td) / "sys"
            fake_home.mkdir(parents=True)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # A) Kosmio Scenes: Eigene Szene speichern, aktivieren (Dry-Run) & Status prüfen
            subprocess.run([sys.executable, "-W", "error", str(sc_py), "save-scene", "--id", "abend", "--title", "Abend-Chill", "--theme", "macos", "--theme-mode", "dark", "--power", "power-saver", "--dnd", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            r_sc = subprocess.run([sys.executable, "-W", "error", str(sc_py), "--dry-run", "activate", "--scene", "studio", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("kosmio-audio-cable presets", r_sc.stdout)
            self.assertIn("kosmio-rnnoise enable", r_sc.stdout)
            st_sc = json.loads(subprocess.run([sys.executable, "-W", "error", str(sc_py), "status", "--json", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertIn("abend", st_sc["scenes"])

            # B) Kosmio Snapshots: List JSON, Create/Diff/Restore/Rollback Dry-Run
            for args in (
                ["list", "--json"],
                ["--dry-run", "create", "--description", "Vor Kernel Update"],
                ["--dry-run", "diff", "--from-id", "1", "--to-id", "0"],
                ["--dry-run", "restore-file", "--id", "1", "--path", "/etc/fstab"],
                ["--dry-run", "rollback", "--id", "1"],
            ):
                r = subprocess.run([sys.executable, "-W", "error", str(sn_py), *args], check=True, capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0)

            # C) Kosmio Battery Hub: Simulierte Laptop- + DualSense-Akkus, Gesundheit, < 15% Warnung & Timer
            bat0 = fake_sys / "class" / "power_supply" / "BAT0"
            bat0.mkdir(parents=True)
            (bat0 / "type").write_text("Battery\n", encoding="utf-8")
            (bat0 / "capacity").write_text("82\n", encoding="utf-8")
            (bat0 / "status").write_text("Discharging\n", encoding="utf-8")
            (bat0 / "model_name").write_text("ThinkPad Main\n", encoding="utf-8")
            (bat0 / "energy_full").write_text("45000000\n", encoding="utf-8")
            (bat0 / "energy_full_design").write_text("50000000\n", encoding="utf-8")
            (bat0 / "cycle_count").write_text("120\n", encoding="utf-8")

            ds = fake_sys / "class" / "power_supply" / "ps-controller-battery-01"
            ds.mkdir(parents=True)
            (ds / "type").write_text("Battery\n", encoding="utf-8")
            (ds / "capacity").write_text("10\n", encoding="utf-8")
            (ds / "status").write_text("Discharging\n", encoding="utf-8")
            (ds / "scope").write_text("Device\n", encoding="utf-8")
            (ds / "model_name").write_text("DualSense Wireless\n", encoding="utf-8")

            st_bt = json.loads(subprocess.run([sys.executable, "-W", "error", str(bt_py), "status", "--json", "--sysfs", str(fake_sys)], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertEqual(st_bt["device_count"], 2)
            self.assertEqual(st_bt["low_battery_count"], 1)
            bat_rec = [d for d in st_bt["devices"] if d["id"] == "BAT0"][0]
            self.assertEqual(bat_rec["health_pct"], 90.0)
            self.assertEqual(bat_rec["cycles"], 120)

            al = json.loads(subprocess.run([sys.executable, "-W", "error", str(bt_py), "--dry-run", "check-alerts", "--threshold", "15", "--sysfs", str(fake_sys), "--json"], check=True, capture_output=True, text=True, env=env).stdout)
            self.assertEqual(al["alert_count"], 1)
            self.assertEqual(al["alerts"][0]["label"], "DualSense Wireless")

            subprocess.run([sys.executable, "-W", "error", str(bt_py), "enable-alerts", "--threshold", "15", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((fake_home / ".config" / "systemd" / "user" / "kosmio-battery-alerts.timer").exists())

        # 3. Vollverdrahtung in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-scenes", "kosmio-snapshots", "kosmio-battery-hub"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_64_block1_block3_hardening_services_guis_and_cosmic(self) -> None:
        # 1. firewalld & systemd-resolved ab Werk im ISO & Installer + Snapper Timer & ALLOW_USERS
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("firewalld.service", build_sh)
        self.assertIn("systemd-resolved.service", build_sh)
        self.assertIn("firewalld.service systemd-resolved.service", inst_sh)
        self.assertIn("snapper-timeline.timer snapper-cleanup.timer", inst_sh)
        self.assertIn("ALLOW_USERS", inst_sh)

        # 2. Super+V Hotkey -> kosmio-clipboard picker (GTK4 Popup)
        hk_txt = (REPO_ROOT / "tools" / "kosmio-display" / "kosmio_hotkeys.py").read_text(encoding="utf-8")
        self.assertIn("/usr/local/bin/kosmio-clipboard picker", hk_txt)
        r_cb = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_clipboard.py"), "--dry-run", "picker"], check=True, capture_output=True, text=True)
        self.assertIn("GTK4 Clipboard-Picker", r_cb.stdout)

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td) / "home"
            fake_root = Path(td) / "etcroot"
            fake_home.mkdir(parents=True)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)

            # 3. Family Guard: pam_time.so in /etc/pam.d/system-login + 5-Min.-Guard-Timer
            fam_py = REPO_ROOT / "tools" / "kosmio-security" / "kosmio_family.py"
            fam_cfg = fake_home / ".config" / "kosmio" / "family"
            subprocess.run([sys.executable, "-W", "error", str(fam_py), "--config-dir", str(fam_cfg), "set-profile", "--user", "kind2", "--daily-limit", "90", "--root-dir", str(fake_root)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("pam_time.so", (fake_root / "etc" / "pam.d" / "system-login").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(fam_py), "--config-dir", str(fam_cfg), "install-guard", "--interval", "5", "--root-dir", str(fake_root)], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((fake_root / "etc" / "systemd" / "system" / "kosmio-family-guard.timer").exists())

            # 4. Backup Keyring 0600 Schlüssel + RESTIC_PASSWORD_FILE im systemd-Service
            bk_py = REPO_ROOT / "tools" / "kosmio-backup" / "kosmio_backup.py"
            subprocess.run([sys.executable, "-W", "error", str(bk_py), "set-key", "--name", "auto1"], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(bk_py), "schedule", "--name", "auto1", "--interval", "daily"], check=True, capture_output=True, text=True, env=env)
            svc_txt = (fake_home / ".config" / "systemd" / "user" / "kosmio-backup.service").read_text(encoding="utf-8")
            self.assertIn("RESTIC_PASSWORD_FILE=", svc_txt)

            # 5. Drivers: Blacklist-Konfig + DKMS-Rebuild Dry-Run + boltctl im Report
            dr_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_drivers.py"
            subprocess.run([sys.executable, "-W", "error", str(dr_py), "blacklist", "--module", "nouveau", "--root-dir", str(fake_root)], check=True, capture_output=True, text=True, env=env)
            self.assertIn("blacklist nouveau", (fake_root / "etc" / "modprobe.d" / "kosmio-blacklist.conf").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(dr_py), "--dry-run", "dkms-rebuild"], check=True, capture_output=True, text=True, env=env)

            # 6. LAN unschedule-wake + cosmic-randr Parser + Display-Pro Persistenz
            ln_py = REPO_ROOT / "tools" / "kosmio-network" / "kosmio_lan.py"
            subprocess.run([sys.executable, "-W", "error", str(ln_py), "add-device", "--name", "NAS", "--mac", "11:22:33:44:55:66", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(ln_py), "schedule-wake", "--id", "nas", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            subprocess.run([sys.executable, "-W", "error", str(ln_py), "unschedule-wake", "--id", "nas", "--home", str(fake_home)], check=True, capture_output=True, text=True, env=env)
            self.assertFalse((fake_home / ".config" / "systemd" / "user" / "kosmio-wol-nas.timer").exists())

            dp_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_display_pro.py"
            subprocess.run([sys.executable, "-W", "error", str(dp_py), "hdr", "--state", "on", "--output", "DP-1"], check=True, capture_output=True, text=True, env=env)
            self.assertTrue((fake_home / ".config" / "kosmio" / "display-pro.json").exists())

        # 7. Alle 6 neuen nativen GTK4-GUIs vorhanden (def run_gtk4_gui) + cosmic-randr Parser
        for rel in (
            "tools/kosmio-privacy/kosmio_privacy.py",
            "tools/kosmio-backup/kosmio_backup.py",
            "tools/kosmio-subsystems/kosmio_subsystems.py",
            "tools/kosmio-hardware/kosmio_power.py",
            "tools/kosmio-upgrade/kosmio_upgrade.py",
            "tools/kosmio-ai/kosmio_ai.py",
        ):
            self.assertIn("def run_gtk4_gui", (REPO_ROOT / rel).read_text(encoding="utf-8"), f"GTK4 GUI fehlt in {rel}")
        self.assertIn("def parse_cosmic_randr_list", (REPO_ROOT / "tools" / "kosmio-display" / "kosmio_dock_display.py").read_text(encoding="utf-8"))
        self.assertIn("def resolve_photo_date", (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_photos.py").read_text(encoding="utf-8"))
        self.assertIn("Gtk.FileDialog", (REPO_ROOT / "tools" / "kosmio-media" / "kosmio_recorder.py").read_text(encoding="utf-8"))

    def test_65_bootmgr_startup_bluetooth_mimes_and_baleno(self) -> None:
        # 1. Baleno Plymouth-Emblem + 8 echte Wal-Wallpapers (336 Gesamt)
        baleno_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "baleno.png"
        self.assertTrue(baleno_png.exists())
        self.assertGreater(baleno_png.stat().st_size, 20000)
        baleno_walls = list((REPO_ROOT / "wallpapers" / "codenames" / "baleno").rglob("*.jpg"))
        self.assertEqual(len(baleno_walls), 8)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-bootmgr: systemd-boot Einträge, Timeout, Standard, Kernel-Parameter & UEFI-Parser
            boot_dir = root / "boot"
            entries_dir = boot_dir / "loader" / "entries"
            entries_dir.mkdir(parents=True)
            (boot_dir / "loader" / "loader.conf").write_text("default kosmio-slot-a.conf\ntimeout 5\n", encoding="utf-8")
            (entries_dir / "kosmio-slot-a.conf").write_text("title Kosmio OS Slot A\nlinux /vmlinuz-linux\noptions root=/dev/nvme0n1p2 rootflags=subvol=@root-a quiet\n", encoding="utf-8")
            (entries_dir / "windows.conf").write_text("title Windows 11\nefi /EFI/Microsoft/Boot/bootmgfw.efi\n", encoding="utf-8")

            bm_py = REPO_ROOT / "tools" / "kosmio-boot" / "kosmio_bootmgr.py"
            r_bm = subprocess.run([sys.executable, "-W", "error", str(bm_py), "--boot-dir", str(boot_dir), "status", "--json"], check=True, capture_output=True, text=True)
            bm_st = json.loads(r_bm.stdout)
            self.assertEqual(len(bm_st["entries"]), 2)
            self.assertEqual(bm_st["timeout"], "5")

            subprocess.run([sys.executable, "-W", "error", str(bm_py), "--boot-dir", str(boot_dir), "set-default", "--entry", "windows.conf"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(bm_py), "--boot-dir", str(boot_dir), "set-timeout", "--seconds", "12"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(bm_py), "--boot-dir", str(boot_dir), "kernel-params", "--entry", "kosmio-slot-a.conf", "--add", "amd_iommu=on", "--remove", "quiet"], check=True, capture_output=True, text=True)
            loader_txt = (boot_dir / "loader" / "loader.conf").read_text(encoding="utf-8")
            self.assertIn("default windows.conf", loader_txt)
            self.assertIn("timeout 12", loader_txt)
            entry_txt = (entries_dir / "kosmio-slot-a.conf").read_text(encoding="utf-8")
            self.assertIn("amd_iommu=on", entry_txt)
            self.assertNotIn("quiet", entry_txt)
            subprocess.run([sys.executable, "-W", "error", str(bm_py), "--dry-run", "oneshot", "--uefi-num", "0002"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(bm_py), "--dry-run", "reboot-firmware"], check=True, capture_output=True, text=True)

            # 3. kosmio-startup: Autostart anlegen, umschalten & Systemd-Unit Dry-Run
            auto_dir = root / "autostart"
            st_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_startup.py"
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--autostart-dir", str(auto_dir), "--system-autostart-dir", "", "add-autostart", "--name", "Mein Tool", "--exec", "/usr/bin/vivaldi", "--delay", "5"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--autostart-dir", str(auto_dir), "--system-autostart-dir", "", "toggle-autostart", "--name", "kosmio-user-mein-tool.desktop", "--state", "off"], check=True, capture_output=True, text=True)
            r_st = subprocess.run([sys.executable, "-W", "error", str(st_py), "--autostart-dir", str(auto_dir), "--system-autostart-dir", "", "status", "--json"], check=True, capture_output=True, text=True)
            st_data = json.loads(r_st.stdout)
            self.assertEqual(st_data["autostart_count"], 1)
            self.assertEqual(st_data["autostart_enabled"], 0)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--dry-run", "unit-action", "--scope", "user", "--unit", "kosmio-backup.timer", "--action", "restart"], check=True, capture_output=True, text=True)

            # 4. kosmio-bluetooth: HiFi-Schutz Drop-in, Codec-Dry-Run & Parser
            wp_lock = root / "wp" / "60-kosmio-bt-no-autoswitch.conf"
            bt_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_bluetooth.py"
            subprocess.run([sys.executable, "-W", "error", str(bt_py), "--wp-lock-file", str(wp_lock), "lock-hifi", "--state", "on"], check=True, capture_output=True, text=True)
            self.assertIn("bluetooth.autoswitch-to-headset-profile = false", wp_lock.read_text(encoding="utf-8"))
            r_bt = subprocess.run([sys.executable, "-W", "error", str(bt_py), "--wp-lock-file", str(wp_lock), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_bt.stdout)["hifi_autoswitch_lock"])
            subprocess.run([sys.executable, "-W", "error", str(bt_py), "--dry-run", "set-profile", "--card", "bluez_card.AA_BB_CC_DD_EE_FF", "--profile", "a2dp-ldac"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(bt_py), "--dry-run", "device", "--action", "trust", "--mac", "AA:BB:CC:DD:EE:FF"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(bt_py), "--dry-run", "reset-stack"], check=True, capture_output=True, text=True)

            # 5. kosmio-mimes: Preset, Einzel-Zuordnung & Orphan-Bereinigung
            mimeapps = root / "mimeapps.list"
            apps_dir = root / "apps"
            apps_dir.mkdir(parents=True)
            for desk in ("vivaldi-stable.desktop", "mailcraft.desktop", "org.gnome.Evince.desktop", "org.gnome.Loupe.desktop", "mpv.desktop", "com.system76.CosmicEdit.desktop", "kosmio-pkg-installer.desktop"):
                (apps_dir / desk).write_text("[Desktop Entry]\nName=Test\n", encoding="utf-8")
            mm_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_mimes.py"
            subprocess.run([sys.executable, "-W", "error", str(mm_py), "--mimeapps", str(mimeapps), "apply-preset", "--preset", "kosmio-standard"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mm_py), "--mimeapps", str(mimeapps), "set", "--mime", "application/x-dead", "--desktop", "deleted-app.desktop"], check=True, capture_output=True, text=True)
            r_mm1 = subprocess.run([sys.executable, "-W", "error", str(mm_py), "--mimeapps", str(mimeapps), "--apps-dir", str(apps_dir), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_mm1.stdout)["orphan_count"], 1)
            subprocess.run([sys.executable, "-W", "error", str(mm_py), "--mimeapps", str(mimeapps), "--apps-dir", str(apps_dir), "audit-orphans", "--fix"], check=True, capture_output=True, text=True)
            r_mm2 = subprocess.run([sys.executable, "-W", "error", str(mm_py), "--mimeapps", str(mimeapps), "--apps-dir", str(apps_dir), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_mm2.stdout)["orphan_count"], 0)

        # 6. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-bootmgr", "kosmio-startup", "kosmio-bluetooth", "kosmio-mimes"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_66_mixer_users_wontdo_and_elefanto(self) -> None:
        # 1. Elefanto Plymouth-Emblem + 8 echte Elefanten-Wallpapers (344 Gesamt) & WONT_DO #27/#28
        el_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "elefanto.png"
        self.assertTrue(el_png.exists())
        self.assertGreater(el_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "elefanto").rglob("*.jpg"))), 8)
        wd_txt = (REPO_ROOT / "docs" / "WONT_DO.md").read_text(encoding="utf-8")
        self.assertIn("kosmio-snippets", wd_txt)
        self.assertIn("kosmio-netprofiles", wd_txt)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-mixer: Profile speichern/anwenden, Per-App Routing & Volume Dry-Run + Parser
            mx_py = REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_mixer.py"
            prof_file = root / "audio-profiles.json"
            subprocess.run([sys.executable, "-W", "error", str(mx_py), "--profiles-file", str(prof_file), "save-profile", "--name", "abend", "--label", "Abend-Kopfhoerer", "--sink", "bluez_output.sony", "--volume", "55"], check=True, capture_output=True, text=True)
            r_mx = subprocess.run([sys.executable, "-W", "error", str(mx_py), "--profiles-file", str(prof_file), "status", "--json"], check=True, capture_output=True, text=True)
            mx_st = json.loads(r_mx.stdout)
            self.assertIn("abend", mx_st["profiles"])
            self.assertEqual(mx_st["profiles"]["abend"]["volume_pct"], 55)
            subprocess.run([sys.executable, "-W", "error", str(mx_py), "--profiles-file", str(prof_file), "--dry-run", "apply-profile", "--name", "abend"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mx_py), "--dry-run", "move-app", "--index", "42", "--sink", "bluez_output.sony"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mx_py), "--dry-run", "set-volume", "--target", "app", "--id", "42", "--percent", "80"], check=True, capture_output=True, text=True)

            # 3. kosmio-users: /etc/passwd + /etc/group Parser, greetd Autologin & SSH authorized_keys
            etc_dir = root / "etc"
            (etc_dir / "greetd").mkdir(parents=True)
            (etc_dir / "passwd").write_text("root:x:0:0:root:/root:/bin/bash\nitm:x:1000:1000:Thomas Mueller:/home/itm:/bin/bash\nnobody:x:65534:65534:Nobody:/:/usr/bin/nologin\n", encoding="utf-8")
            (etc_dir / "group").write_text("wheel:x:998:itm\ndocker:x:997:itm\nlibvirt:x:996:itm\n", encoding="utf-8")
            home_dir = root / "home_itm"
            home_dir.mkdir(parents=True)
            us_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_users.py"

            subprocess.run([sys.executable, "-W", "error", str(us_py), "--root-dir", str(root), "--home", str(home_dir), "autologin", "--state", "on", "--username", "itm"], check=True, capture_output=True, text=True)
            self.assertIn('user = "itm"', (etc_dir / "greetd" / "config.toml").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(us_py), "--root-dir", str(root), "--home", str(home_dir), "ssh-key", "--action", "add", "--key", "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey kosmio@test"], check=True, capture_output=True, text=True)
            r_us = subprocess.run([sys.executable, "-W", "error", str(us_py), "--root-dir", str(root), "--home", str(home_dir), "status", "--json"], check=True, capture_output=True, text=True)
            us_st = json.loads(r_us.stdout)
            self.assertEqual(len(us_st["users"]), 1)
            self.assertTrue(us_st["users"][0]["is_admin"])
            self.assertTrue(us_st["autologin"]["enabled"])
            self.assertEqual(us_st["ssh_keys_count"], 1)
            subprocess.run([sys.executable, "-W", "error", str(us_py), "--root-dir", str(root), "--home", str(home_dir), "autologin", "--state", "off"], check=True, capture_output=True, text=True)
            self.assertNotIn("[initial_session]", (etc_dir / "greetd" / "config.toml").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(us_py), "--dry-run", "create-user", "--username", "anna", "--fullname", "Anna", "--admin", "--groups", "docker,libvirt"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(us_py), "--dry-run", "set-group", "--username", "itm", "--group", "realtime", "--state", "add"], check=True, capture_output=True, text=True)

        # 4. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-mixer", "kosmio-users"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_67_mounts_menuedit_input_notify_copyright2026_and_kanguruo(self) -> None:
        # 1. Kanguruo Plymouth-Emblem + 8 echte Känguru-Wallpapers (352 Gesamt) + Copyright 2026
        kn_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kanguruo.png"
        self.assertTrue(kn_png.exists())
        self.assertGreater(kn_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "kanguruo").rglob("*.jpg"))), 8)
        for p in (
            REPO_ROOT / "releases" / "releases.json",
            REPO_ROOT / "tools" / "kosmio-about" / "kosmio_about.py",
            REPO_ROOT / "tools" / "kosmio-control" / "kosmio_control.py",
            REPO_ROOT / "tools" / "kosmio-notices" / "generate_notices.py",
        ):
            self.assertIn("Copyright © 2026 Thomas Müller (itm)", p.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-mounts: Boot-sicherer fstab-Eintrag (nofail + automount) & Entfernen
            fstab = root / "fstab"
            fstab.write_text("# initial fstab\nUUID=1111-2222 / btrfs defaults 0 1\n", encoding="utf-8")
            mo_py = REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_mounts.py"
            subprocess.run([sys.executable, "-W", "error", str(mo_py), "--fstab", str(fstab), "add", "--uuid", "AAAA-BBBB-1234", "--mountpoint", "/mnt/games", "--preset", "gaming-btrfs"], check=True, capture_output=True, text=True)
            ftxt = fstab.read_text(encoding="utf-8")
            self.assertIn("UUID=AAAA-BBBB-1234", ftxt)
            self.assertIn("nofail", ftxt)
            self.assertIn("compress=zstd:3", ftxt)
            r_mo = subprocess.run([sys.executable, "-W", "error", str(mo_py), "--fstab", str(fstab), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(len(json.loads(r_mo.stdout)["fstab_entries"]), 2)
            subprocess.run([sys.executable, "-W", "error", str(mo_py), "--fstab", str(fstab), "remove", "--uuid", "AAAA-BBBB-1234"], check=True, capture_output=True, text=True)
            self.assertNotIn("UUID=AAAA-BBBB-1234", fstab.read_text(encoding="utf-8"))

            # 3. kosmio-menuedit: .AppImage integrieren/entfernen, Starter anlegen & Eintrag ausblenden
            fake_ai = root / "Obsidian-1.7.AppImage"
            fake_ai.write_bytes(b"#!/bin/sh\necho appimage\n")
            apps_home = root / "Applications"
            desk_dir = root / "applications"
            me_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_menuedit.py"
            subprocess.run([sys.executable, "-W", "error", str(me_py), "--apps-home", str(apps_home), "--desktop-dir", str(desk_dir), "integrate-appimage", "--file", str(fake_ai), "--name", "Mein AppImage"], check=True, capture_output=True, text=True)
            self.assertTrue((apps_home / "mein-appimage.AppImage").exists())
            self.assertTrue((desk_dir / "kosmio-appimage-mein-appimage.desktop").exists())
            subprocess.run([sys.executable, "-W", "error", str(me_py), "--apps-home", str(apps_home), "--desktop-dir", str(desk_dir), "create-entry", "--name", "Mein Tool", "--exec", "/usr/bin/echo hi", "--env", "DRI_PRIME=1"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(me_py), "--apps-home", str(apps_home), "--desktop-dir", str(desk_dir), "set-visibility", "--desktop", "demo.desktop", "--hidden", "on"], check=True, capture_output=True, text=True)
            r_me = subprocess.run([sys.executable, "-W", "error", str(me_py), "--apps-home", str(apps_home), "--desktop-dir", str(desk_dir), "status", "--json"], check=True, capture_output=True, text=True)
            me_st = json.loads(r_me.stdout)
            self.assertEqual((me_st["appimage_count"], me_st["custom_entries_count"], me_st["hidden_overrides_count"]), (1, 1, 1))
            subprocess.run([sys.executable, "-W", "error", str(me_py), "--apps-home", str(apps_home), "--desktop-dir", str(desk_dir), "remove-appimage", "--slug", "mein-appimage"], check=True, capture_output=True, text=True)
            self.assertFalse((apps_home / "mein-appimage.AppImage").exists())

            # 4. kosmio-input: Gaming-Flat Preset & COSMIC RON Dateien schreiben
            cfg_dir = root / "config"
            in_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_input.py"
            subprocess.run([sys.executable, "-W", "error", str(in_py), "--config-dir", str(cfg_dir), "apply-preset", "--preset", "gaming-fps"], check=True, capture_output=True, text=True)
            mouse_ron = (cfg_dir / "cosmic" / "com.system76.CosmicComp" / "v1" / "input_default").read_text(encoding="utf-8")
            tp_ron = (cfg_dir / "cosmic" / "com.system76.CosmicComp" / "v1" / "input_touchpad").read_text(encoding="utf-8")
            self.assertIn("profile: Some(Flat)", mouse_ron)
            self.assertIn("disable_while_typing: Some(true)", tp_ron)
            subprocess.run([sys.executable, "-W", "error", str(in_py), "--config-dir", str(cfg_dir), "status", "--json"], check=True, capture_output=True, text=True)

            # 5. kosmio-notify: DND, Ruhezeit-Timer, Klangschema & Verlauf
            n_home = root / "nhome"
            no_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_notify.py"
            subprocess.run([sys.executable, "-W", "error", str(no_py), "--home", str(n_home), "dnd", "--state", "on"], check=True, capture_output=True, text=True)
            self.assertEqual((n_home / ".config" / "cosmic" / "com.system76.CosmicNotifications" / "v1" / "do_not_disturb").read_text(encoding="utf-8").strip(), "true")
            subprocess.run([sys.executable, "-W", "error", str(no_py), "--home", str(n_home), "set-quiet-hours", "--enabled", "on", "--start", "22:00", "--end", "07:00"], check=True, capture_output=True, text=True)
            self.assertTrue((n_home / ".config" / "systemd" / "user" / "kosmio-quiet-start.timer").exists())
            self.assertTrue((n_home / ".config" / "systemd" / "user" / "kosmio-quiet-end.timer").exists())
            subprocess.run([sys.executable, "-W", "error", str(no_py), "--home", str(n_home), "set-sound-theme", "--scheme", "gentle"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(no_py), "--home", str(n_home), "log-add", "--app", "TestApp", "--title", "Hallo", "--body", "Welt"], check=True, capture_output=True, text=True)
            r_no = subprocess.run([sys.executable, "-W", "error", str(no_py), "--home", str(n_home), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_no.stdout)["history_count"], 1)

        # 6. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-mounts", "kosmio-menuedit", "kosmio-input", "kosmio-notify"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_68_store_worlds_rescue_mode_and_zebro(self) -> None:
        # 1. Zebro Plymouth-Emblem + 8 echte Zebra-Wallpapers (360 Gesamt) + offizielle Rescue-Pakete
        zb_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "zebro.png"
        self.assertTrue(zb_png.exists())
        self.assertGreater(zb_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "zebro").rglob("*.jpg"))), 8)
        pkgs_txt = (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8")
        for p in ("memtest86+", "memtest86+-efi", "edk2-shell"):
            self.assertIn(p, pkgs_txt)
        self.assertTrue((REPO_ROOT / "archiso" / "efiboot" / "loader" / "entries" / "04-kosmio-rescue.conf").exists())
        self.assertTrue((REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "kosmio-rescue-mode.service").exists())
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("kosmio-rescue.conf", inst_sh)
        self.assertIn("LABEL kosmio-rescue", inst_sh)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-store: Alle 6 Paketwelten, Suche, Dry-Run Install mit Auto-Snapshot, lokale Datei & Undo
            st_py = REPO_ROOT / "tools" / "kosmio-store" / "kosmio_store.py"
            hist_file = root / "store-history.json"
            r_st = subprocess.run([sys.executable, "-W", "error", str(st_py), "--history-file", str(hist_file), "status", "--json"], check=True, capture_output=True, text=True)
            st_data = json.loads(r_st.stdout)
            self.assertEqual(len(st_data["supported_worlds"]), 6)
            r_sr = subprocess.run([sys.executable, "-W", "error", str(st_py), "search", "--query", "heroic", "--json"], check=True, capture_output=True, text=True)
            self.assertGreaterEqual(len(json.loads(r_sr.stdout)), 1)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--history-file", str(hist_file), "--dry-run", "install", "--id", "steam", "--source", "arch", "--with-snapshot"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--history-file", str(hist_file), "--dry-run", "install", "--id", "org.localsend.localsend_app", "--source", "flatpak"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--history-file", str(hist_file), "--dry-run", "install-file", "--file", str(root / "demo.AppImage")], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--history-file", str(hist_file), "--dry-run", "upgrade-all", "--with-snapshot"], check=True, capture_output=True, text=True)

            # 3. kosmio-worlds: ~/Kosmio-Exchange Brücke, Multi-OS App-Sync, Pause & Welt-Snapshot
            w_home = root / "whome"
            (w_home / ".local" / "share" / "applications").mkdir(parents=True)
            (w_home / ".local" / "share" / "applications" / "waydroid.com.demo.desktop").write_text("[Desktop Entry]\nName=Android Demo\nExec=waydroid app launch com.demo\n", encoding="utf-8")
            wd_py = REPO_ROOT / "tools" / "kosmio-subsystems" / "kosmio_worlds.py"
            subprocess.run([sys.executable, "-W", "error", str(wd_py), "--home", str(w_home), "init-exchange"], check=True, capture_output=True, text=True)
            self.assertTrue((w_home / "Kosmio-Exchange" / "README-KOSMIO-EXCHANGE.txt").exists())
            self.assertTrue((w_home / ".config" / "kosmio" / "dosbox-exchange.conf").exists())
            subprocess.run([sys.executable, "-W", "error", str(wd_py), "--home", str(w_home), "sync-apps"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(wd_py), "--home", str(w_home), "snapshot-world", "--world", "winlegacy"], check=True, capture_output=True, text=True)
            r_wd = subprocess.run([sys.executable, "-W", "error", str(wd_py), "--home", str(w_home), "status", "--json"], check=True, capture_output=True, text=True)
            wd_st = json.loads(r_wd.stdout)
            self.assertTrue(wd_st["exchange_initialized"])
            self.assertEqual(wd_st["synced_apps_count"], 1)
            subprocess.run([sys.executable, "-W", "error", str(wd_py), "--dry-run", "pause-all"], check=True, capture_output=True, text=True)

            # 4. kosmio-rescue-mode: Diagnose, Rescue-Boot-Eintrag, Chroot-Plan, Rollback & LUKS-Assistent
            rm_py = REPO_ROOT / "tools" / "kosmio-rescue" / "kosmio_rescue_mode.py"
            fake_boot = root / "boot"
            subprocess.run([sys.executable, "-W", "error", str(rm_py), "install-entry", "--boot-dir", str(fake_boot), "--root-opts", "root=UUID=ABCD-1234"], check=True, capture_output=True, text=True)
            self.assertIn("kosmio.rescue=1", (fake_boot / "loader" / "entries" / "kosmio-rescue.conf").read_text(encoding="utf-8"))
            r_dg = subprocess.run([sys.executable, "-W", "error", str(rm_py), "--root-dir", str(root), "diagnose", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_dg.stdout)["rescue_boot_entry_installed"])
            r_ch = subprocess.run([sys.executable, "-W", "error", str(rm_py), "chroot-plan", "--btrfs-device", "/dev/nvme0n1p2", "--efi-device", "/dev/nvme0n1p1"], check=True, capture_output=True, text=True)
            self.assertIn("arch-chroot /mnt", r_ch.stdout)
            subprocess.run([sys.executable, "-W", "error", str(rm_py), "--dry-run", "slot-rollback"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(rm_py), "--dry-run", "luks-assist", "--device", "/dev/nvme0n1p2"], check=True, capture_output=True, text=True)

        # 5. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-store", "kosmio-worlds", "kosmio-rescue-mode"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_69_modhub_hwdoc_workspaces_cinema_and_pelikano(self) -> None:
        # 1. Pelikano Plymouth-Emblem + 8 echte Pelikan-Wallpapers (368 Gesamt)
        pl_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "pelikano.png"
        self.assertTrue(pl_png.exists())
        self.assertGreater(pl_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "pelikano").rglob("*.jpg"))), 8)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-modhub: Vanilla-Basis, Mod aktivieren, 1-Klick-Vanilla-Reset & Env-Preset
            mh_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_modhub.py"
            game_dir = root / "game"
            mod_dir = root / "mod_hd"
            state_dir = root / "modhub_state"
            game_dir.mkdir()
            mod_dir.mkdir()
            (game_dir / "data.txt").write_text("vanilla\n", encoding="utf-8")
            (mod_dir / "data.txt").write_text("modded-hd\n", encoding="utf-8")
            subprocess.run([sys.executable, "-W", "error", str(mh_py), "--state-dir", str(state_dir), "init-game", "--name", "Skyrim", "--game-dir", str(game_dir)], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mh_py), "--state-dir", str(state_dir), "apply-mod", "--game-id", "skyrim", "--mod-dir", str(mod_dir), "--mod-name", "HD-Pack"], check=True, capture_output=True, text=True)
            self.assertEqual((game_dir / "data.txt").read_text(encoding="utf-8").strip(), "modded-hd")
            subprocess.run([sys.executable, "-W", "error", str(mh_py), "--state-dir", str(state_dir), "set-env", "--game-id", "skyrim", "--preset", "hdr-wayland"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mh_py), "--state-dir", str(state_dir), "reset-vanilla", "--game-id", "skyrim"], check=True, capture_output=True, text=True)
            self.assertEqual((game_dir / "data.txt").read_text(encoding="utf-8").strip(), "vanilla")
            subprocess.run([sys.executable, "-W", "error", str(mh_py), "--state-dir", str(state_dir), "status", "--json"], check=True, capture_output=True, text=True)

            # 3. kosmio-hwdoc: Quirk aktivieren, Status prüfen & rückgängig machen
            hw_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_hwdoc.py"
            fake_root = root / "sysroot"
            subprocess.run([sys.executable, "-W", "error", str(hw_py), "--root-dir", str(fake_root), "apply", "--quirk", "wifi-powersave-off"], check=True, capture_output=True, text=True)
            self.assertIn("wifi.powersave = 2", (fake_root / "etc" / "NetworkManager" / "conf.d" / "70-kosmio-wifi-powersave.conf").read_text(encoding="utf-8"))
            r_hw = subprocess.run([sys.executable, "-W", "error", str(hw_py), "--root-dir", str(fake_root), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_hw.stdout)["active_count"], 1)
            subprocess.run([sys.executable, "-W", "error", str(hw_py), "--root-dir", str(fake_root), "revert", "--quirk", "wifi-powersave-off"], check=True, capture_output=True, text=True)
            self.assertFalse((fake_root / "etc" / "NetworkManager" / "conf.d" / "70-kosmio-wifi-powersave.conf").exists())

            # 4. kosmio-workspaces: Fenster-Zone, Sitzung speichern & Dry-Run Restore
            ws_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_workspaces.py"
            cfg_dir = root / "config"
            subprocess.run([sys.executable, "-W", "error", str(ws_py), "--config-dir", str(cfg_dir), "apply-zone", "--zone", "4k-quadrants"], check=True, capture_output=True, text=True)
            self.assertEqual((cfg_dir / "cosmic" / "com.system76.CosmicComp" / "v1" / "autotile").read_text(encoding="utf-8").strip(), "true")
            subprocess.run([sys.executable, "-W", "error", str(ws_py), "--config-dir", str(cfg_dir), "save-session", "--name", "studio1", "--zone", "studio-focus", "--apps", "kdenlive,obs"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(ws_py), "--config-dir", str(cfg_dir), "--dry-run", "restore", "--session", "studio1"], check=True, capture_output=True, text=True)

            # 5. kosmio-cinema: Mediathek scannen (Film + Serie S01E02), Weiterschauen & mpv Dry-Run
            cn_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_cinema.py"
            vid_dir = root / "videos"
            vid_dir.mkdir()
            (vid_dir / "Interstellar.2014.mkv").write_bytes(b"video")
            (vid_dir / "Dark.S01E02.mp4").write_bytes(b"video")
            (vid_dir / "Dark.S01E02.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHallo\n", encoding="utf-8")
            lib_file = root / "cinema.json"
            subprocess.run([sys.executable, "-W", "error", str(cn_py), "--library-file", str(lib_file), "scan", "--dir", str(vid_dir)], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(cn_py), "--library-file", str(lib_file), "mark-progress", "--file", str(vid_dir / "Interstellar.2014.mkv"), "--percent", "42"], check=True, capture_output=True, text=True)
            r_cn = subprocess.run([sys.executable, "-W", "error", str(cn_py), "--library-file", str(lib_file), "status", "--json"], check=True, capture_output=True, text=True)
            cn_st = json.loads(r_cn.stdout)
            self.assertEqual((cn_st["movies_count"], cn_st["series_episodes_count"], cn_st["continue_watching_count"]), (1, 1, 1))
            subprocess.run([sys.executable, "-W", "error", str(cn_py), "--library-file", str(lib_file), "--dry-run", "play", "--file", str(vid_dir / "Interstellar.2014.mkv")], check=True, capture_output=True, text=True)

        # 6. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-modhub", "kosmio-hwdoc", "kosmio-workspaces", "kosmio-cinema"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_70_spaces_ingest_museum_timecapsule_and_leopardo(self) -> None:
        # 1. Leopardo Plymouth-Emblem + 8 echte Leopard-Wallpapers (376 Gesamt)
        lp_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "leopardo.png"
        self.assertTrue(lp_png.exists())
        self.assertGreater(lp_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "leopardo").rglob("*.jpg"))), 8)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. kosmio-spaces: Lebenswelt erstellen, wechseln (DND + Vivaldi-Starter + active-space.env) & Clipboard-Reset
            sp_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_spaces.py"
            sp_home = root / "sp_home"
            subprocess.run([sys.executable, "-W", "error", str(sp_py), "--home", str(sp_home), "create", "--id", "studium", "--title", "Studium", "--vivaldi-profile", "Uni", "--dnd", "on"], check=True, capture_output=True, text=True)
            r_sw = subprocess.run([sys.executable, "-W", "error", str(sp_py), "--home", str(sp_home), "--dry-run", "switch", "--id", "studium", "--json"], check=True, capture_output=True, text=True)
            sw_data = json.loads(r_sw.stdout)
            self.assertEqual(sw_data["active_space"], "studium")
            self.assertTrue(Path(sw_data["browser_launcher"]).exists())
            self.assertIn("KOSMIO_SPACE_ID=studium", (sp_home / ".config" / "kosmio" / "active-space.env").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(sp_py), "--home", str(sp_home), "--dry-run", "reset-clipboard"], check=True, capture_output=True, text=True)
            r_st = subprocess.run([sys.executable, "-W", "error", str(sp_py), "--home", str(sp_home), "status", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_st.stdout)["active_space"], "studium")

            # 3. kosmio-ingest: Scan, Doppel-Kopie mit 100 % SHA-256-Verifikation, Proxy-Plan & Manifest-Verify
            ig_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_ingest.py"
            card = root / "sd_card" / "DCIM"
            card.mkdir(parents=True)
            (card / "IMG_0001.CR3").write_bytes(b"CANON-RAW-DATA-2026")
            (card / "CLIP_001.MP4").write_bytes(b"MP4-VIDEO-STREAM-2026")
            dst1 = root / "ingest_primary"
            dst2 = root / "ingest_backup"
            r_sc = subprocess.run([sys.executable, "-W", "error", str(ig_py), "scan", "--source", str(card.parent), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sc.stdout)["total_files"], 2)
            r_ig = subprocess.run(
                [sys.executable, "-W", "error", str(ig_py), "ingest", "--source", str(card.parent), "--dest", str(dst1), "--backup-dest", str(dst2), "--project", "Alpen", "--json"],
                check=True,
                capture_output=True,
                text=True,
            )
            ig_data = json.loads(r_ig.stdout)
            self.assertTrue(ig_data["verified_100_percent"])
            self.assertTrue(Path(ig_data["manifest_path"]).exists())
            self.assertTrue((Path(ig_data["backup_root"]) / "RAW" / "IMG_0001.CR3").exists())
            r_vf = subprocess.run([sys.executable, "-W", "error", str(ig_py), "verify", "--manifest", ig_data["manifest_path"], "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_vf.stdout)["valid"])

            # 4. kosmio-museum: 6 Systeme, BYO-Konfiguration mit CRT-Shader, Dry-Run Launch & Arcade-Desktop-Sync
            mu_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_museum.py"
            mu_home = root / "mu_home"
            r_ml = subprocess.run([sys.executable, "-W", "error", str(mu_py), "list-systems", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(len(json.loads(r_ml.stdout)["systems"]), 6)
            subprocess.run([sys.executable, "-W", "error", str(mu_py), "--home", str(mu_home), "configure", "--system", "amiga500", "--shader", "trinitron", "--media", "/tmp/demo.adf", "--export-desktop"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(mu_py), "--home", str(mu_home), "configure", "--system", "haiku-beos", "--shader", "clean", "--media", "/tmp/haiku.iso"], check=True, capture_output=True, text=True)
            r_mln = subprocess.run([sys.executable, "-W", "error", str(mu_py), "--home", str(mu_home), "--dry-run", "launch", "--system", "haiku-beos", "--json"], check=True, capture_output=True, text=True)
            self.assertIn("qemu-system-x86_64", json.loads(r_mln.stdout)["cmd"])
            r_msy = subprocess.run([sys.executable, "-W", "error", str(mu_py), "--home", str(mu_home), "sync-arcade", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_msy.stdout)["count"], 2)
            self.assertTrue((mu_home / ".local" / "share" / "applications" / "kosmio-museum-amiga500.desktop").exists())

            # 5. kosmio-timecapsule: 30-Jahre-Archiv erstellen, SHA-256 + Bitrot-Erkennung & jährlicher Timer
            tc_py = REPO_ROOT / "tools" / "kosmio-backup" / "kosmio_timecapsule.py"
            tc_home = root / "tc_home"
            tc_src = root / "family_docs"
            tc_out = root / "capsules"
            tc_src.mkdir()
            (tc_src / "vertrag.pdf").write_bytes(b"%PDF-1.7 KOSMIO-ARCHIV-30Y")
            (tc_src / "foto.jpg").write_bytes(b"\xff\xd8\xff\xe0KOSMIO-PHOTO")
            r_tc = subprocess.run(
                [sys.executable, "-W", "error", str(tc_py), "--home", str(tc_home), "create", "--name", "Familie2026", "--source", str(tc_src), "--out", str(tc_out), "--media-split", "bd25", "--parity-percent", "10", "--json"],
                check=True,
                capture_output=True,
                text=True,
            )
            tc_data = json.loads(r_tc.stdout)
            cap_dir = Path(tc_data["capsule_dir"])
            self.assertTrue((cap_dir / "LIESMICH_ARCHIV.txt").exists())
            self.assertTrue((cap_dir / "SHA256SUMS.txt").exists())
            self.assertTrue((cap_dir / "DISC_VOLUMES.json").exists())
            r_tcv = subprocess.run([sys.executable, "-W", "error", str(tc_py), "--home", str(tc_home), "verify", "--capsule", str(cap_dir), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_tcv.stdout)["valid"])
            # Bitrot simulieren -> verify muss korrupte Datei melden (rc=2)
            (cap_dir / "data" / "vertrag.pdf").write_bytes(b"CORRUPTED-BITROT")
            r_bad = subprocess.run([sys.executable, "-W", "error", str(tc_py), "--home", str(tc_home), "verify", "--capsule", str(cap_dir), "--json"], capture_output=True, text=True)
            self.assertEqual(r_bad.returncode, 2)
            self.assertIn("vertrag.pdf", json.loads(r_bad.stdout)["corrupted"])
            subprocess.run([sys.executable, "-W", "error", str(tc_py), "--home", str(tc_home), "--dry-run", "schedule-check", "--interval", "yearly"], check=True, capture_output=True, text=True)
            self.assertTrue((tc_home / ".config" / "systemd" / "user" / "kosmio-timecapsule-check.timer").exists())

        # 6. Vollverdrahtung in build-iso.sh, profiledef.sh & .desktop-Dateien
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-spaces", "kosmio-ingest", "kosmio-museum", "kosmio-timecapsule"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_71_stage_replay_autoeq_sidecar_and_alko(self) -> None:
        al_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "alko.png"
        self.assertTrue(al_png.exists())
        self.assertGreater(al_png.stat().st_size, 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "alko").rglob("*.jpg"))), 8)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. kosmio-stage
            st_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_stage.py"
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--home", str(root), "add-cue", "--title", "Demo", "--seconds", "120", "--notes", "Live"], check=True, capture_output=True, text=True)
            r_go = subprocess.run([sys.executable, "-W", "error", str(st_py), "--home", str(root), "--dry-run", "start", "--presenter", "eDP-1", "--audience", "HDMI-A-1", "--minutes", "25", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_go.stdout)["live"])
            subprocess.run([sys.executable, "-W", "error", str(st_py), "--home", str(root), "--dry-run", "stop"], check=True, capture_output=True, text=True)

            # 2. kosmio-replay
            rp_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_replay.py"
            subprocess.run([sys.executable, "-W", "error", str(rp_py), "--home", str(root), "configure", "--seconds", "120", "--fps", "60", "--codec", "vaapi"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(rp_py), "--home", str(root), "--dry-run", "start-buffer"], check=True, capture_output=True, text=True)
            r_dc = subprocess.run([sys.executable, "-W", "error", str(rp_py), "--home", str(root), "--dry-run", "export-discord", "--input", str(root / "in.mp4"), "--output", str(root / "out.mp4"), "--duration", "15", "--json"], check=True, capture_output=True, text=True)
            self.assertIn("ffmpeg", json.loads(r_dc.stdout)["cmd"])

            # 3. kosmio-autoeq
            eq_py = REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_autoeq.py"
            r_ls = subprocess.run([sys.executable, "-W", "error", str(eq_py), "list", "--query", "sony", "--json"], check=True, capture_output=True, text=True)
            self.assertGreaterEqual(len(json.loads(r_ls.stdout)), 2)
            r_ap = subprocess.run([sys.executable, "-W", "error", str(eq_py), "--home", str(root), "apply", "--profile", "sennheiser-hd-600", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(Path(json.loads(r_ap.stdout)["preset_file"]).exists())
            sw_wav = root / "sweep.wav"
            subprocess.run([sys.executable, "-W", "error", str(eq_py), "generate-sweep", "--output", str(sw_wav), "--seconds", "0.5"], check=True, capture_output=True, text=True)
            self.assertTrue(sw_wav.exists() and sw_wav.stat().st_size > 1000)

            # 4. kosmio-sidecar
            sc_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_sidecar.py"
            r_sc = subprocess.run([sys.executable, "-W", "error", str(sc_py), "--home", str(root), "--dry-run", "start", "--preset", "ipad-pro-13", "--usb", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_sc.stdout)["usb_bridge"])
            subprocess.run([sys.executable, "-W", "error", str(sc_py), "--home", str(root), "stop"], check=True, capture_output=True, text=True)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-stage", "kosmio-replay", "kosmio-autoeq", "kosmio-sidecar"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_72_camfx_aivision_simrig_phonesync_and_krokodilo(self) -> None:
        kr_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "krokodilo.png"
        self.assertTrue(kr_png.exists() and kr_png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "krokodilo").rglob("*.jpg"))), 8)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cf_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_camfx.py"
            r_cf = subprocess.run([sys.executable, "-W", "error", str(cf_py), "--home", str(root), "--dry-run", "apply", "--preset", "cinema-stream", "--json"], check=True, capture_output=True, text=True)
            self.assertIn("ffmpeg", json.loads(r_cf.stdout)["pipeline"])
            subprocess.run([sys.executable, "-W", "error", str(cf_py), "--home", str(root), "stop"], check=True, capture_output=True, text=True)

            av_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_ai_vision.py"
            subprocess.run([sys.executable, "-W", "error", str(av_py), "--dry-run", "upscale", "--input", str(root / "a.jpg"), "--output", str(root / "b.png")], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(av_py), "--dry-run", "cutout", "--input", str(root / "a.jpg"), "--output", str(root / "c.png")], check=True, capture_output=True, text=True)

            sr_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_simrig.py"
            r_sr = subprocess.run([sys.executable, "-W", "error", str(sr_py), "--home", str(root), "apply-profile", "--profile", "f1", "--range", "360", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sr.stdout)["state"]["wheel_range_deg"], 360)
            udev_f = root / "99-simrig.rules"
            subprocess.run([sys.executable, "-W", "error", str(sr_py), "export-udev", "--output", str(udev_f)], check=True, capture_output=True, text=True)
            self.assertIn("046d", udev_f.read_text(encoding="utf-8"))

            ps_py = REPO_ROOT / "tools" / "kosmio-mobile" / "kosmio_phonesync.py"
            src_p = root / "phone_dcim"
            dst_p = root / "pc_photos"
            src_p.mkdir()
            (src_p / "IMG_1.JPG").write_bytes(b"PHOTO-1")
            r_ps1 = subprocess.run([sys.executable, "-W", "error", str(ps_py), "sync-photos", "--source", str(src_p), "--dest", str(dst_p), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ps1.stdout)["copied"], 1)
            r_ps2 = subprocess.run([sys.executable, "-W", "error", str(ps_py), "sync-photos", "--source", str(src_p), "--dest", str(dst_p), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ps2.stdout)["skipped_duplicates"], 1)
            subprocess.run([sys.executable, "-W", "error", str(ps_py), "--dry-run", "backup", "--platform", "iphone", "--out", str(root / "ibak")], check=True, capture_output=True, text=True)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for b in ("kosmio-camfx", "kosmio-ai-vision", "kosmio-simrig", "kosmio-phonesync"):
            self.assertIn(f"/usr/local/bin/{b}", build_sh)
            self.assertIn(f"{b}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{b}", prof_sh)

    def test_73_milestone_2026_50_0_rinoceronto(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "rinoceronto.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "rinoceronto").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-display', 'kosmio-colorcal', 'srgb-d65'), ('kosmio-gaming', 'kosmio-display-gaming', 'vrr-hdr-4k'), ('kosmio-media', 'kosmio-capture-pro', 'vhs-ffv1-archive'), ('kosmio-audio', 'kosmio-vinyl', 'lp-24bit-flac')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_74_milestone_2026_51_0_hipopotamo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "hipopotamo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "hipopotamo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-dual-audio', 'two-bt-headphones'), ('kosmio-audio', 'kosmio-surround', 'hdmi-bitstream'), ('kosmio-storage', 'kosmio-disc-archive', 'cd-to-chd'), ('kosmio-display', 'kosmio-ambilight', 'wled-cinema')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_75_milestone_2026_52_0_foko(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "foko.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "foko").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-voicefx', 'radio-warm'), ('kosmio-gaming', 'kosmio-arcade-sync', 'sync-all-worlds'), ('kosmio-gaming', 'kosmio-crt-shaders', 'sony-trinitron'), ('kosmio-audio', 'kosmio-stems', '4stem-htdemucs')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_76_milestone_2026_53_0_meduzo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "meduzo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "meduzo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-hardware', 'kosmio-remote', 'hdmi-cec-cinema'), ('kosmio-display', 'kosmio-visualizer', 'aurora-rings'), ('kosmio-media', 'kosmio-video-ai', 'vhs-to-1080p60'), ('kosmio-hardware', 'kosmio-sticklab', 'anti-drift-gentle')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_77_milestone_2026_54_0_skorpio(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "skorpio.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "skorpio").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-display', 'kosmio-screensaver', 'oled-deep-space'), ('kosmio-audio', 'kosmio-audiolib', 'replaygain-album'), ('kosmio-hardware', 'kosmio-retro-io', 'sinden-lightgun'), ('kosmio-media', 'kosmio-multicam', 'dual-pip')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_78_milestone_2026_55_0_manto(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "manto.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "manto").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-network', 'kosmio-steam-lan', 'steam-lan-transfer'), ('kosmio-audio', 'kosmio-audio-matrix', 'dual-bus-stream'), ('kosmio-system', 'kosmio-sched', 'scx-lavd-gaming'), ('kosmio-audio', 'kosmio-dac', 'bitperfect-dynamic')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_79_milestone_2026_56_0_oceloto(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "oceloto.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "oceloto").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-network', 'kosmio-netqos', 'cake-gaming-diffserv4'), ('kosmio-display', 'kosmio-ultrawide', 'split-5k2k-game-chat'), ('kosmio-media', 'kosmio-phonecam', 'usb-4k60'), ('kosmio-audio', 'kosmio-audio-restore', 'interview-clean')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_80_milestone_2026_57_0_kamelo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kamelo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "kamelo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-shaders', 'dxvk-gpl-fast'), ('kosmio-audio', 'kosmio-audiolab', 'quantum-64-live'), ('kosmio-gaming', 'kosmio-frametime', 'benchmark-compare'), ('kosmio-audio', 'kosmio-lipsync', 'bt-aac-140ms')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_81_milestone_2026_58_0_lamo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "lamo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "lamo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-multitrack-rec', '4track-gaming'), ('kosmio-hardware', 'kosmio-usblab', 'topology-scan'), ('kosmio-media', 'kosmio-hdr-view', 'hdr-native-pass'), ('kosmio-desktop', 'kosmio-pip', 'gaming-clickthrough')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_82_milestone_2026_59_0_hieno(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "hieno.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "hieno").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-audio-guard', 'strict-usb-first'), ('kosmio-audio', 'kosmio-audiometer', 'youtube-stream-14'), ('kosmio-security', 'kosmio-camguard', 'guard-active'), ('kosmio-gaming', 'kosmio-gameconfig', 'clarity-competitive')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_83_milestone_2026_60_0_kormorano(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kormorano.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "kormorano").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-desktop', 'kosmio-cursorpro', 'multimonitor-pilot'), ('kosmio-display', 'kosmio-autolight', 'adaptive-day-night'), ('kosmio-audio', 'kosmio-ducking', 'discord-gentle-12db'), ('kosmio-hardware', 'kosmio-bt-le', 'lc3-gaming-lowlat')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_84_milestone_2026_61_0_iguano(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "iguano.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "iguano").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-compat-check', 'protondb-offline-db'), ('kosmio-hardware', 'kosmio-haptics', 'shooter-trigger'), ('kosmio-media', 'kosmio-fastcap', '4k60-av1-nvenc'), ('kosmio-display', 'kosmio-mirror', '21x9-to-16x9-crop')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_85_milestone_2026_62_0_vombato(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "vombato.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "vombato").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-display', 'kosmio-colormatch', 'warm-match'), ('kosmio-audio', 'kosmio-aec', 'desk-speakers-aec'), ('kosmio-gaming', 'kosmio-stutterfix', 'ntsync-full-boost'), ('kosmio-display', 'kosmio-oled-care', 'oled-full-shield')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_86_milestone_2026_63_0_kapibaro(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kapibaro.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "kapibaro").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-playerslots', 'slot-player-a'), ('kosmio-gaming', 'kosmio-turbo', 'shmup-15hz'), ('kosmio-audio', 'kosmio-nightmode', 'late-cinema'), ('kosmio-hardware', 'kosmio-padorder', 'couch-4p-order')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_87_milestone_2026_64_0_tapiro(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "tapiro.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "tapiro").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-sidetone', 'natural-sidetone'), ('kosmio-hardware', 'kosmio-wakectrl', 'keyboard-only-wake'), ('kosmio-display', 'kosmio-gamegamma', 'fps-vibrance-blackeq'), ('kosmio-display', 'kosmio-livewall', 'hw-loop-smart')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_88_milestone_2026_65_0_lemuro(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "lemuro.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "lemuro").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-playstats', 'yearly-rewind'), ('kosmio-desktop', 'kosmio-winthrow', 'throw-with-cursor'), ('kosmio-gaming', 'kosmio-mouselock', 'rts-edge-scroll'), ('kosmio-gaming', 'kosmio-gamefreeze', 'freeze-modded-game')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_89_milestone_2026_66_0_surikato(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "surikato.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "surikato").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-earguard', 'brickwall-3db'), ('kosmio-hardware', 'kosmio-padwake', 'sleep-10min'), ('kosmio-display', 'kosmio-lockstudio', 'greyscale-elegant'), ('kosmio-audio', 'kosmio-soundboard', 'discord-vac-a')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_90_milestone_2026_67_0_antilopo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "antilopo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "antilopo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-display', 'kosmio-curtain', 'secondary-blackout'), ('kosmio-gaming', 'kosmio-pergame', 'auto-gaming-daemon'), ('kosmio-hardware', 'kosmio-gyro', 'gyro-ads-shooter'), ('kosmio-gaming', 'kosmio-gamegallery', 'collect-all-platforms')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_91_milestone_2026_68_0_ardeo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "ardeo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "ardeo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-cheevos', 'local-trophies'), ('kosmio-audio', 'kosmio-soundpacks', 'kosmio-cosmic-chime'), ('kosmio-ai', 'kosmio-copilot', 'local-rag-assistant'), ('kosmio-storage', 'kosmio-togo', 'nvme-usb4-luks2')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_92_milestone_2026_69_0_reno(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "reno.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "reno").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-media', 'kosmio-studio-deck', 'stream-15key'), ('kosmio-display', 'kosmio-theme-studio', 'cyber-nebula'), ('kosmio-desktop', 'kosmio-access', 'easymode-senior'), ('kosmio-security', 'kosmio-secscore', 'full-hardening-audit')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_93_milestone_2026_70_0_melo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "melo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "melo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-containers', 'kosmio-devbox', 'ubuntu-lts-dev'), ('kosmio-hardware', 'kosmio-ecopower', 'smart-offpeak-jobs'), ('kosmio-network', 'kosmio-smarthome', 'meeting-on-air-red'), ('kosmio-media', 'kosmio-smartalbum', 'burst-sharpest-pick')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_94_milestone_2026_71_0_marteso(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "marteso.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "marteso").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-audio', 'kosmio-podcast', 'stereo-episode-16lufs'), ('kosmio-media', 'kosmio-watchparty', 'host-room-lan'), ('kosmio-audio', 'kosmio-multiroom', 'airplay-discover'), ('kosmio-productivity', 'kosmio-printpro', 'booklet-a4')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_95_milestone_2026_72_0_ibekso(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "ibekso.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "ibekso").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-productivity', 'kosmio-pdf-studio', 'mail-compress-5mb'), ('kosmio-display', 'kosmio-minidisplay', 'desk-clock-media'), ('kosmio-media', 'kosmio-3dview', 'scan-3d-library'), ('kosmio-media', 'kosmio-design-assets', 'lut-cinema-vault')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_96_milestone_2026_73_0_belugo(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "belugo.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "belugo").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-productivity', 'kosmio-project-hub', 'video-production'), ('kosmio-hardware', 'kosmio-egpu', 'egpu-primary-render'), ('kosmio-media', 'kosmio-hdr-studio', 'lossless-trim'), ('kosmio-media', 'kosmio-filmscan', 'c41-color-negative')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_97_milestone_2026_74_0_kivio(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kivio.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "kivio").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-hardware', 'kosmio-keyboards', 'qmk-via-udev'), ('kosmio-desktop', 'kosmio-quicklook', 'spacebar-universal'), ('kosmio-gaming', 'kosmio-manuals', 'second-monitor-manual'), ('kosmio-display', 'kosmio-monitortest', 'dead-pixel-uniformity')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_98_milestone_2026_75_0_marmoto(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "marmoto.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "marmoto").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-media', 'kosmio-obs-overlays', 'lower-third-cyan'), ('kosmio-gaming', 'kosmio-input-overlay', 'gamepad-hud'), ('kosmio-media', 'kosmio-timelapse', '4k-deflicker-timelapse'), ('kosmio-gaming', 'kosmio-saveconv', 'srm-sav-bridge')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_99_milestone_2026_76_0_pufino(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "pufino.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "pufino").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-gaming', 'kosmio-gamepad-notes', 'hud-hotkey-overlay'), ('kosmio-hardware', 'kosmio-pcielab', 'full-bus-audit'), ('kosmio-audio', 'kosmio-crossfeed', 'bauer-chu-moy'), ('kosmio-audio', 'kosmio-tonegen', 'room-mode-bass-sweep')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_100_milestone_2026_77_0_cikonio(self) -> None:
        png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "cikonio.png"
        self.assertTrue(png.exists() and png.stat().st_size > 20000)
        self.assertEqual(len(list((REPO_ROOT / "wallpapers" / "codenames" / "cikonio").rglob("*.jpg"))), 8)

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for folder, tid, preset in [('kosmio-desktop', 'kosmio-radial', '8zone-allround'), ('kosmio-system', 'kosmio-appwatch', 'bodyguard-active')]:
                script = REPO_ROOT / "tools" / folder / (tid.replace("-", "_") + ".py")
                self.assertTrue(script.exists(), f"Missing {script}")
                r_st = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "status", "--json"], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(r_st.stdout)["tool"], tid)
                r_ap = subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertTrue(art.exists(), f"Artifact fehlt für {tid}: {art}")
                exp_f = root / f"{tid}.conf"
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "export-config", "--output", str(exp_f)], check=True, capture_output=True, text=True)
                self.assertIn("Copyright © 2026 Thomas Müller (itm)", exp_f.read_text(encoding="utf-8"))
                subprocess.run([sys.executable, "-W", "error", str(script), "--home", str(root), "disable"], check=True, capture_output=True, text=True)
                self.assertFalse(art.exists())
                self.assertIn(f"/usr/local/bin/{tid}", build_sh)
                self.assertIn(f"{tid}.desktop", build_sh)
                self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_101_deep_hardening_flagship_engines(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 1. kosmio-playerslots: real snapshot & atomic slot switching
            ps_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_playerslots.py"
            saves = root / "elden_saves"
            saves.mkdir()
            (saves / "save.dat").write_text("player-a-progress", encoding="utf-8")
            subprocess.run([sys.executable, "-W", "error", str(ps_py), "--home", str(root), "snapshot", "--game", "EldenRing", "--save-dir", str(saves), "--slot", "player-a"], check=True, capture_output=True, text=True)
            (saves / "save.dat").write_text("player-b-progress", encoding="utf-8")
            subprocess.run([sys.executable, "-W", "error", str(ps_py), "--home", str(root), "snapshot", "--game", "EldenRing", "--save-dir", str(saves), "--slot", "player-b"], check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, "-W", "error", str(ps_py), "--home", str(root), "switch", "--game", "EldenRing", "--slot", "player-a"], check=True, capture_output=True, text=True)
            self.assertEqual((saves / "save.dat").read_text(encoding="utf-8"), "player-a-progress")

            # 2. kosmio-gamefreeze: real freeze + manifest lock + SHA-256 verified rollback + unfreeze
            gf_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gamefreeze.py"
            gdir = root / "skyrim_game"
            gdir.mkdir()
            (gdir / "SkyrimSE.exe").write_bytes(b"MOD-COMPATIBLE-1.5.97")
            acf = root / "appmanifest_489830.acf"
            acf.write_text('"AppState" { "appid" "489830" }\n', encoding="utf-8")
            subprocess.run([sys.executable, "-W", "error", str(gf_py), "--home", str(root), "freeze", "--name", "Skyrim", "--game-dir", str(gdir), "--manifest", str(acf)], check=True, capture_output=True, text=True)
            (gdir / "SkyrimSE.exe").write_bytes(b"BROKEN-FORCED-PATCH")
            r_rb = subprocess.run([sys.executable, "-W", "error", str(gf_py), "--home", str(root), "rollback", "--name", "Skyrim", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_rb.stdout)["verified"])
            self.assertEqual((gdir / "SkyrimSE.exe").read_bytes(), b"MOD-COMPATIBLE-1.5.97")
            subprocess.run([sys.executable, "-W", "error", str(gf_py), "--home", str(root), "unfreeze", "--name", "Skyrim"], check=True, capture_output=True, text=True)

            # 3. kosmio-wakectrl: real /proc/acpi/wakeup parser + systemd-tmpfiles generator
            wc_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_wakectrl.py"
            fake_wake = root / "wakeup"
            fake_wake.write_text("Device\tS-state\t  Status   Sysfs node\nXHC0\t  S3\t*enabled   pci:0000:00:14.0\nPS2K\t  S3\t*enabled   pnp:00:04\nGLAN\t  S4\t*disabled  pci:0000:00:1f.6\n", encoding="utf-8")
            r_ws = subprocess.run([sys.executable, "-W", "error", str(wc_py), "scan", "--wakeup-file", str(fake_wake), "--json"], check=True, capture_output=True, text=True)
            ws_d = json.loads(r_ws.stdout)
            self.assertEqual((ws_d["total"], ws_d["enabled_count"]), (3, 2))
            tf_out = root / "90-wakectrl.conf"
            subprocess.run([sys.executable, "-W", "error", str(wc_py), "generate-tmpfiles", "--disable", "XHC0,PXSX", "--output", str(tf_out)], check=True, capture_output=True, text=True)
            self.assertIn("w /proc/acpi/wakeup - - - - XHC0", tf_out.read_text(encoding="utf-8"))

            # 4. kosmio-secscore: real 0-100 hardening scanner on simulated hardened root
            ss_py = REPO_ROOT / "tools" / "kosmio-security" / "kosmio_secscore.py"
            sysr = root / "hardened_root"
            (sysr / "etc" / "firewalld").mkdir(parents=True)
            (sysr / "etc" / "firewalld" / "firewalld.conf").write_text("DefaultZone=public\n", encoding="utf-8")
            (sysr / "etc" / "crypttab").write_text("cryptroot UUID=1234 none luks\n", encoding="utf-8")
            (sysr / "etc" / "apparmor").mkdir(parents=True)
            (sysr / "etc" / "systemd" / "resolved.conf.d").mkdir(parents=True)
            (sysr / "etc" / "systemd" / "resolved.conf.d" / "90-dot.conf").write_text("[Resolve]\nDNSOverTLS=yes\n", encoding="utf-8")
            (sysr / "etc" / "usbguard").mkdir(parents=True)
            (sysr / "etc" / "usbguard" / "rules.conf").write_text("allow id 1d6b:0002\n", encoding="utf-8")
            (sysr / "etc" / "sysctl.d").mkdir(parents=True)
            (sysr / "etc" / "sysctl.d" / "90-hard.conf").write_text("kernel.kptr_restrict=2\n", encoding="utf-8")
            (sysr / "usr" / "share" / "kosmio" / "secureboot").mkdir(parents=True)
            (sysr / "usr" / "share" / "kosmio" / "secureboot" / "KosmioOS-SecureBoot.cer").write_bytes(b"CERT")
            r_sc = subprocess.run([sys.executable, "-W", "error", str(ss_py), "audit", "--root-dir", str(sysr), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sc.stdout)["score"], 100)

            # 5. kosmio-pcielab: real lspci -vv lane downgrade & ReBAR detector
            pl_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_pcielab.py"
            fake_lspci = root / "lspci.txt"
            fake_lspci.write_text(
                "01:00.0 VGA compatible controller: NVIDIA RTX 4080\n"
                "\tRegion 1: Memory at 6000000000 (64-bit, prefetchable) [size=256M]\n"
                "\tLnkCap: Port #0, Speed 16GT/s, Width x16\n"
                "\tLnkSta: Speed 8GT/s, Width x8\n",
                encoding="utf-8",
            )
            r_pl = subprocess.run([sys.executable, "-W", "error", str(pl_py), "inspect", "--lspci-file", str(fake_lspci), "--json"], check=True, capture_output=True, text=True)
            pl_d = json.loads(r_pl.stdout)
            self.assertFalse(pl_d["healthy"])
            self.assertTrue(pl_d["devices"][0]["downgraded"])
            self.assertFalse(pl_d["devices"][0]["rebar_active"])

            # 6. kosmio-studio-deck: real HTML5 touch UI + allowlisted pad trigger
            sd_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_studio_deck.py"
            ui_html = root / "deck.html"
            subprocess.run([sys.executable, "-W", "error", str(sd_py), "render-ui", "--output", str(ui_html), "--pin"], check=True, capture_output=True, text=True)
            self.assertIn("Kosmio Studio-Deck", ui_html.read_text(encoding="utf-8"))
            r_tr = subprocess.run([sys.executable, "-W", "error", str(sd_py), "--dry-run", "trigger", "--pad", "mic-mute", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_tr.stdout)["status"], "dry-run")

            # 7. Native EasyEffects DSP JSONs for voicefx, nightmode, earguard, crossfeed
            for script_rel, preset, ee_rel, key in (
                ("tools/kosmio-audio/kosmio_voicefx.py", "radio-warm", ".config/easyeffects/input/kosmio-voicefx.json", "input"),
                ("tools/kosmio-audio/kosmio_nightmode.py", "late-cinema", ".config/easyeffects/output/kosmio-nightmode.json", "output"),
                ("tools/kosmio-audio/kosmio_earguard.py", "brickwall-3db", ".config/easyeffects/output/kosmio-earguard.json", "output"),
                ("tools/kosmio-audio/kosmio_crossfeed.py", "bauer-chu-moy", ".config/easyeffects/output/kosmio-crossfeed.json", "output"),
            ):
                subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / script_rel), "--home", str(root), "apply", "--preset", preset], check=True, capture_output=True, text=True)
                ee_data = json.loads((root / ee_rel).read_text(encoding="utf-8"))
                self.assertIn(key, ee_data)
                self.assertTrue(len(ee_data[key]["plugins_order"]) >= 1)

    def test_102_kcc_search_appfolders_wave2_hardening_and_kojoto(self) -> None:
        import zipfile
        import zlib

        # 1. Kojoto Emblem & 8 echte Kojoten-Wallpapers prüfen
        koj_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kojoto.png"
        self.assertTrue(koj_png.exists(), "kojoto.png fehlt")
        self.assertTrue(koj_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "kojoto" / tone / f"kosmio-codename-kojoto-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Kojoto-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        # 2. COSMIC Startmenü-App-Ordner (5 Gruppen RON + JSON)
        ron_p = REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "cosmic" / "com.system76.CosmicAppLibrary" / "v1" / "groups"
        json_p = REPO_ROOT / "archiso" / "airootfs" / "usr" / "share" / "kosmio" / "app-folders.json"
        self.assertTrue(ron_p.exists() and json_p.exists())
        ron_txt = ron_p.read_text(encoding="utf-8")
        for folder_name in ("Kosmio Gaming & Retro", "Kosmio Audio & Studio", "Kosmio Display & Themes", "Kosmio Hardware & System", "Kosmio Sicherheit & Backup"):
            self.assertIn(folder_name, ron_txt)
        af_data = json.loads(json_p.read_text(encoding="utf-8"))
        self.assertEqual(len(af_data["folders"]), 5)
        self.assertGreaterEqual(sum(f["count"] for f in af_data["folders"]), 160)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 3. KCC Live-Suche (--search) & Favoriten (--toggle-favorite)
            kcc_py = REPO_ROOT / "tools" / "kosmio-control" / "kosmio_control.py"
            r_srch = subprocess.run([sys.executable, "-W", "error", str(kcc_py), "--repo-root", str(REPO_ROOT), "--search", "GamePatch", "--status-json"], check=True, capture_output=True, text=True)
            hits = json.loads(r_srch.stdout)
            self.assertTrue(any(h["tool"] == "kosmio-gamepatch" for h in hits))
            r_fav1 = subprocess.run([sys.executable, "-W", "error", str(kcc_py), "--repo-root", str(REPO_ROOT), "--prefs-home", str(root), "--toggle-favorite", "kosmio-gamepatch::--gui"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_fav1.stdout)["pinned"])
            r_fav2 = subprocess.run([sys.executable, "-W", "error", str(kcc_py), "--repo-root", str(REPO_ROOT), "--prefs-home", str(root), "--toggle-favorite", "kosmio-gamepatch::--gui"], check=True, capture_output=True, text=True)
            self.assertFalse(json.loads(r_fav2.stdout)["pinned"])

            # 4. Tiefen-Härtung Welle 2: PipeWire, sysctl, MangoHud, OBS-HTML5, Project-Hub, MonitorTest, ToneGen-WAV
            for script_rel, preset, token in (
                ("tools/kosmio-audio/kosmio_dual_audio.py", "two-bt-headphones", "libpipewire-module-combine-stream"),
                ("tools/kosmio-audio/kosmio_dac.py", "bitperfect-dynamic", "default.clock.allowed-rates"),
                ("tools/kosmio-audio/kosmio_aec.py", "desk-speakers-aec", "libpipewire-module-echo-cancel"),
                ("tools/kosmio-audio/kosmio_multiroom.py", "airplay-discover", "libpipewire-module-raop-discover"),
                ("tools/kosmio-gaming/kosmio_stutterfix.py", "ntsync-full-boost", "vm.max_map_count = 2147483642"),
                ("tools/kosmio-gaming/kosmio_frametime.py", "benchmark-compare", "frame_timing=1"),
            ):
                r_ap = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / script_rel), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                art = Path(json.loads(r_ap.stdout)["artifact_file"])
                self.assertIn(token, art.read_text(encoding="utf-8"))

            r_dg = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_stutterfix.py"), "diagnose", "--json"], check=True, capture_output=True, text=True)
            self.assertIn("ntsync_device", json.loads(r_dg.stdout))

            ov_html = root / "lower_third.html"
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_obs_overlays.py"), "render-overlay", "--title", "Kosmio Live", "--subtitle", "Kojoto Edition", "--output", str(ov_html)], check=True, capture_output=True, text=True)
            self.assertIn("Kosmio Live", ov_html.read_text(encoding="utf-8"))

            r_ph = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_project_hub.py"), "init-project", "--name", "KojotoTrailer", "--template", "video-production", "--dest", str(root), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue((Path(json.loads(r_ph.stdout)["root"]) / "kosmio-project.json").exists())

            mt_html = root / "monitor_suite.html"
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-display" / "kosmio_monitortest.py"), "render-suite", "--output", str(mt_html)], check=True, capture_output=True, text=True)
            self.assertIn("Kosmio Monitor-Test-Labor", mt_html.read_text(encoding="utf-8"))

            wav_p = root / "sweep.wav"
            r_tg = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_tonegen.py"), "generate", "--kind", "sine-sweep", "--seconds", "0.25", "--output", str(wav_p), "--json"], check=True, capture_output=True, text=True)
            self.assertGreater(json.loads(r_tg.stdout)["bytes"], 40_000)
            self.assertTrue(wav_p.read_bytes().startswith(b"RIFF"))

            # 5. Generation 2 #94-#97: gamepatch (echter IPS + RLE), comicvault (.cbz), splitscreen, flightdeck
            gp_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gamepatch.py"
            rom_in = root / "demo.sfc"
            rom_in.write_bytes(b"HELLO_WORLD_0000")
            # IPS: offset 6 len 5 b"KOSMI" + RLE at offset 12 len 0 rle_len 4 byte ord('!') + EOF
            ips_bytes = b"PATCH" + (6).to_bytes(3, "big") + (5).to_bytes(2, "big") + b"KOSMI" + (12).to_bytes(3, "big") + (0).to_bytes(2, "big") + (4).to_bytes(2, "big") + b"!" + b"EOF"
            ips_f = root / "demo.ips"
            ips_f.write_bytes(ips_bytes)
            rom_out = root / "demo_patched.sfc"
            r_gp = subprocess.run([sys.executable, "-W", "error", str(gp_py), "apply-ips", "--rom", str(rom_in), "--patch", str(ips_f), "--output", str(rom_out), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(rom_out.read_bytes(), b"HELLO_KOSMI_!!!!")
            exp_crc = f"{zlib.crc32(b'HELLO_KOSMI_!!!!') & 0xFFFFFFFF:08x}"
            self.assertEqual(json.loads(r_gp.stdout)["result"]["crc32"], exp_crc)
            r_vf = subprocess.run([sys.executable, "-W", "error", str(gp_py), "verify", "--file", str(rom_out), "--expected-crc32", exp_crc, "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_vf.stdout)["crc32_match"])

            cv_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_comicvault.py"
            comics_dir = root / "comics"
            comics_dir.mkdir()
            cbz = comics_dir / "Akira_Vol1.cbz"
            with zipfile.ZipFile(cbz, "w") as zf:
                zf.writestr("001.png", b"\x89PNG")
                zf.writestr("002.png", b"\x89PNG")
            r_cs = subprocess.run([sys.executable, "-W", "error", str(cv_py), "--home", str(root), "scan", "--dir", str(comics_dir), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_cs.stdout)["found"], 1)
            r_ci = subprocess.run([sys.executable, "-W", "error", str(cv_py), "info", "--file", str(cbz), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ci.stdout)["pages_count"], 2)
            r_cp = subprocess.run([sys.executable, "-W", "error", str(cv_py), "--home", str(root), "set-progress", "--file", str(cbz), "--page", "2", "--rtl", "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_cp.stdout)["rtl"])

            sp_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_splitscreen.py"
            r_sp = subprocess.run([sys.executable, "-W", "error", str(sp_py), "--home", str(root), "create-session", "--name", "Borderlands 2", "--exe", "/games/BL2.exe", "--layout", "side-by-side", "--json"], check=True, capture_output=True, text=True)
            sp_script = Path(json.loads(r_sp.stdout)["launcher_script"])
            self.assertTrue(sp_script.exists())
            self.assertIn("gamescope -W 1920 -H 2160", sp_script.read_text(encoding="utf-8"))

            fd_py = REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_flightdeck.py"
            r_mt = subprocess.run([sys.executable, "-W", "error", str(fd_py), "decode-metar", "--metar", "EDDF 261050Z 24012KT 9999 FEW035 08/02 Q1018 NOSIG", "--json"], check=True, capture_output=True, text=True)
            mt_d = json.loads(r_mt.stdout)
            self.assertEqual((mt_d["icao"], mt_d["qnh_hpa"], mt_d["temp_c"]), ("EDDF", 1018, 8))
            r_td = subprocess.run([sys.executable, "-W", "error", str(fd_py), "calc-descent", "--cruise-ft", "35000", "--target-ft", "5000", "--groundspeed-kt", "420", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_td.stdout)["tod_distance_nm"], 90.0)
            r_cl = subprocess.run([sys.executable, "-W", "error", str(fd_py), "checklist", "--phase", "preflight", "--json"], check=True, capture_output=True, text=True)
            self.assertGreaterEqual(len(json.loads(r_cl.stdout)["items"]), 5)

        # 6. Vollverdrahtung der 4 Gen-2-Tools in build-iso.sh & profiledef.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for tid in ("kosmio-gamepatch", "kosmio-comicvault", "kosmio-splitscreen", "kosmio-flightdeck"):
            self.assertIn(f"/usr/local/bin/{tid}", build_sh)
            self.assertIn(f"{tid}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_103_block_a_real_command_execution_and_nostub_audit(self) -> None:
        # 1. Kein einziges Tool unter tools/ darf noch einen status="ready"-Stub enthalten
        for pyf in sorted((REPO_ROOT / "tools").rglob("*.py")):
            if pyf.name == "kosmio_audit.py":
                continue
            src = pyf.read_text(encoding="utf-8")
            self.assertNotIn('"status": "ready"', src, f"Stub gefunden in {pyf}")
            self.assertNotIn("raise NotImplementedError", src, f"NotImplementedError in {pyf}")

        # 2. Echte Befehlsausführung in apply_preset() verifizieren (per PATH-Shim für pactl)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shim_dir = root / "bin"
            shim_dir.mkdir()
            if os.name == "nt":
                shim = shim_dir / "pactl.cmd"
                shim.write_text("@echo off\necho KOSMIO_REAL_EXEC_OK %*\n", encoding="utf-8")
            else:
                shim = shim_dir / "pactl"
                shim.write_text("#!/bin/sh\necho KOSMIO_REAL_EXEC_OK \"$@\"\n", encoding="utf-8", newline="\n")
                os.chmod(shim, 0o755)
            env = dict(os.environ)
            env["PATH"] = str(shim_dir) + os.pathsep + env.get("PATH", "")

            r_ap = subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_dual_audio.py"), "--home", str(root), "apply", "--preset", "two-bt-headphones", "--json"],
                check=True, capture_output=True, text=True, env=env,
            )
            data = json.loads(r_ap.stdout)
            self.assertEqual(data["executions"][0]["status"], "ok")
            self.assertEqual(data["executions"][0]["returncode"], 0)
            self.assertIn("KOSMIO_REAL_EXEC_OK", data["executions"][0]["output"])

            # 3. No-Stub-Gate in kosmio-audit muss künstlichen status="ready"-Stub sicher blockieren
            fake_repo = root / "fake_repo"
            (fake_repo / "tools" / "demo").mkdir(parents=True)
            (fake_repo / "tools" / "demo" / "bad_stub.py").write_text(
                'def f():\n    return {"status": "ready"}\n', encoding="utf-8", newline="\n"
            )
            sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-audit"))
            import kosmio_audit as ka  # type: ignore

            res = ka.run_pass_1(fake_repo)
            self.assertTrue(any("[Pass1/NoStubExec]" in e for e in res["errors"]))

    def test_104_block_b_audio_and_media_native_engines(self) -> None:
        # 1. 0 generische Config-Stubs in kosmio-audio/ & kosmio-media/
        for folder in ("kosmio-audio", "kosmio-media"):
            for pyf in sorted((REPO_ROOT / "tools" / folder).glob("*.py")):
                self.assertNotIn('lines.append("# Linux Pipeline Commands:")', pyf.read_text(encoding="utf-8"), f"Generic stub in {pyf}")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. Native Audio-Engines: SoundPacks (48kHz WAV-Synthese) -> AudioMeter (Peak/RMS dBFS) -> AudioLib (Header-Scan)
            sp_dir = root / "soundpack"
            r_sp = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_soundpacks.py"), "generate-pack", "--pack", "kosmio-cosmic-chime", "--out-dir", str(sp_dir), "--json"], check=True, capture_output=True, text=True)
            wavs = json.loads(r_sp.stdout)["wav_files"]
            self.assertEqual(len(wavs), 4)
            self.assertTrue((sp_dir / "index.theme").exists())

            r_am = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_audiometer.py"), "analyze", "--file", wavs[0], "--json"], check=True, capture_output=True, text=True)
            am_d = json.loads(r_am.stdout)
            self.assertGreater(am_d["peak_dbfs"], -20.0)
            self.assertEqual(am_d["clipped_samples"], 0)

            (sp_dir / "stereo" / "fake.flac").write_bytes(b"NOTFLAC")
            r_al = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_audiolib.py"), "scan", "--dir", str(sp_dir), "--json"], check=True, capture_output=True, text=True)
            al_d = json.loads(r_al.stdout)
            self.assertEqual(al_d["count"], 5)
            self.assertEqual(al_d["invalid_headers"], 1)

            r_lat = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_audiolab.py"), "calc-latency", "--quantum", "128", "--rate", "48000", "--json"], check=True, capture_output=True, text=True)
            self.assertAlmostEqual(json.loads(r_lat.stdout)["one_way_ms"], 2.667, places=2)

            chap_f = root / "chapters.ffmeta"
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_podcast.py"), "write-chapters", "--chapters", "0:Intro,120:Hauptteil", "--output", str(chap_f)], check=True, capture_output=True, text=True)
            self.assertIn(";FFMETADATA1", chap_f.read_text(encoding="utf-8"))

            r_sb = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_soundboard.py"), "--home", str(root), "bind-pad", "--slot", "1", "--file", wavs[0], "--label", "Intro", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sb.stdout)["slot"], 1)

            # 3. Native Media-Engines: 3DView (.obj/.glb), DesignAssets (WCAG 2.1 + .cube LUT), SmartAlbum (SHA-256 Dups + Photobook), WatchParty (mpv IPC)
            d3 = root / "assets3d"
            d3.mkdir()
            (d3 / "cube.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
            (d3 / "scene.glb").write_bytes(b"glTF\x02\x00\x00\x00\x10\x00\x00\x00")
            r_3d = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_3dview.py"), "scan", "--dir", str(d3), "--json"], check=True, capture_output=True, text=True)
            a3 = {Path(x["file"]).name: x for x in json.loads(r_3d.stdout)["assets"]}
            self.assertEqual((a3["cube.obj"]["vertices"], a3["cube.obj"]["faces"]), (3, 1))
            self.assertTrue(a3["scene.glb"]["glb_magic_valid"])

            r_wc = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_design_assets.py"), "wcag-check", "--fg", "#00E5FF", "--bg", "#080D17", "--json"], check=True, capture_output=True, text=True)
            wc_d = json.loads(r_wc.stdout)
            self.assertTrue(wc_d["wcag_aa"] and wc_d["wcag_aaa"])

            lut_f = root / "test.cube"
            lut_f.write_text("LUT_3D_SIZE 2\n" + "0.0 0.0 0.0\n" * 8, encoding="utf-8")
            r_lt = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_design_assets.py"), "validate-lut", "--file", str(lut_f), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_lt.stdout)["valid"])

            pics = root / "pics"
            pics.mkdir()
            (pics / "a.jpg").write_bytes(b"SAME_IMAGE_BYTES")
            (pics / "b.jpg").write_bytes(b"SAME_IMAGE_BYTES")
            r_sa = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_smartalbum.py"), "analyze", "--dir", str(pics), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sa.stdout)["duplicate_groups"], 1)
            pb_html = root / "photobook.html"
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_smartalbum.py"), "render-photobook", "--dir", str(pics), "--output", str(pb_html)], check=True, capture_output=True, text=True)
            self.assertIn("Kosmio Fotobuch", pb_html.read_text(encoding="utf-8"))

            r_wp = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-media" / "kosmio_watchparty.py"), "sync-packet", "--action", "seek", "--position", "42.5", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_wp.stdout)["mpv_ipc"]["command"], ["seek", 42.5, "absolute"])

    def test_105_block_c_gaming_and_hardware_native_engines(self) -> None:
        # 1. 0 generische Config-Stubs in kosmio-gaming/ & kosmio-hardware/
        for folder in ("kosmio-gaming", "kosmio-hardware"):
            for pyf in sorted((REPO_ROOT / "tools" / folder).glob("*.py")):
                self.assertNotIn('lines.append("# Linux Pipeline Commands:")', pyf.read_text(encoding="utf-8"), f"Generic stub in {pyf}")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. Gaming-Engines: arcade-sync (Steam ACF), compat-check (Offline DB), gameconfig (INI + .bak), saveconv (16-Bit-Byteswap + CRC32), input-overlay (HTML5 HUD), playstats, pergame, cheevos
            st_dir = root / "steamapps"
            st_dir.mkdir()
            (st_dir / "appmanifest_1245620.acf").write_text('"AppState"\n{\n  "appid" "1245620"\n  "name" "ELDEN RING"\n}\n', encoding="utf-8")
            r_as = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_arcade_sync.py"), "scan-steam", "--steamapps", str(st_dir), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_as.stdout)["games"][0]["name"], "ELDEN RING")

            r_cc = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_compat_check.py"), "check", "--game", "Elden Ring", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_cc.stdout)["tier"], "Gold")
            r_cc2 = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_compat_check.py"), "check", "--game", "Valorant", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_cc2.stdout)["tier"], "Borked")

            ini_f = root / "Engine.ini"
            ini_f.write_text("[Settings]\nMotionBlur=1\nFOV=90\n", encoding="utf-8")
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_gameconfig.py"), "patch-ini", "--file", str(ini_f), "--set", "MotionBlur=0", "--set", "FOV=105"], check=True, capture_output=True, text=True)
            self.assertTrue((root / "Engine.ini.kosmio.bak").exists())
            self.assertIn("MotionBlur=0", ini_f.read_text(encoding="utf-8"))
            self.assertIn("FOV=105", ini_f.read_text(encoding="utf-8"))

            srm_in = root / "zelda.srm"
            sav_out = root / "zelda.sav"
            srm_in.write_bytes(b"ABCD1234")
            r_sv = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_saveconv.py"), "convert", "--input", str(srm_in), "--output", str(sav_out), "--byteswap", "16", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(sav_out.read_bytes(), b"BADC2143")
            self.assertEqual(len(json.loads(r_sv.stdout)["crc32"]), 8)

            hud_f = root / "gamepad_hud.html"
            subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_input_overlay.py"), "render-hud", "--output", str(hud_f)], check=True, capture_output=True, text=True)
            self.assertIn("navigator.getGamepads", hud_f.read_text(encoding="utf-8"))

            r_ps = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-gaming" / "kosmio_playstats.py"), "--home", str(root), "log", "--game", "Hades", "--minutes", "90", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ps.stdout)["total_hours"], 1.5)

            # 3. Hardware-Engines: bt-le (BlueZ5 LC3), keyboards/retro-io (Linux udev rules), ecopower (kWh/€), sticklab (Drift-Mathe), usblab (Sysfs-Scan)
            for script_rel, preset, token in (
                ("tools/kosmio-hardware/kosmio_bt_le.py", "lc3-gaming-lowlat", "bluez5.enable-bap = true"),
                ("tools/kosmio-hardware/kosmio_keyboards.py", "qmk-via-udev", 'ATTRS{idVendor}=="3434"'),
                ("tools/kosmio-hardware/kosmio_retro_io.py", "sinden-lightgun", 'ATTRS{idVendor}=="16c0"'),
                ("tools/kosmio-hardware/kosmio_padorder.py", "hidhide-wheel-hotas", "LIBINPUT_IGNORE_DEVICE"),
            ):
                r_ap = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / script_rel), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                self.assertIn(token, Path(json.loads(r_ap.stdout)["artifact_file"]).read_text(encoding="utf-8"))

            r_ec = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_ecopower.py"), "calc-cost", "--watts", "100", "--hours", "10", "--price-eur", "0.32", "--json"], check=True, capture_output=True, text=True)
            self.assertAlmostEqual(json.loads(r_ec.stdout)["cost_eur"], 0.32, places=2)

            r_sd = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_sticklab.py"), "analyze-drift", "--samples", "0.06,0.08;0.01,-0.01", "--json"], check=True, capture_output=True, text=True)
            sd_d = json.loads(r_sd.stdout)
            self.assertTrue(sd_d["drift_detected"])
            self.assertEqual(sd_d["recommended_deadzone_pct"], 12)

            usb_sys = root / "sys_usb" / "1-2"
            usb_sys.mkdir(parents=True)
            (usb_sys / "idVendor").write_text("046d\n", encoding="utf-8")
            (usb_sys / "idProduct").write_text("c547\n", encoding="utf-8")
            (usb_sys / "product").write_text("Logitech Pro X\n", encoding="utf-8")
            (usb_sys / "speed").write_text("480\n", encoding="utf-8")
            (usb_sys / "bMaxPower").write_text("500mA\n", encoding="utf-8")
            r_ul = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_usblab.py"), "scan-sysfs", "--sysfs", str(root / "sys_usb"), "--json"], check=True, capture_output=True, text=True)
            ul_d = json.loads(r_ul.stdout)
            self.assertEqual(ul_d["devices"][0]["vid_pid"], "046d:c547")

    def test_106_block_d_zero_stubs_oswide_and_final_engines(self) -> None:
        # 1. Gesamtes Betriebssystem: 0 generische Config-Stubs & 0 status="ready"-Stubs in allen 244 Tools!
        for pyf in sorted((REPO_ROOT / "tools").rglob("*.py")):
            if pyf.name == "kosmio_audit.py":
                continue
            src = pyf.read_text(encoding="utf-8")
            self.assertNotIn('lines.append("# Linux Pipeline Commands:")', src, f"Generic stub in {pyf}")
            self.assertNotIn('"status": "ready"', src, f"Ready stub in {pyf}")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. Display & Desktop Engines
            r_ql = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_quicklook.py"), "preview-cmd", "--file", "clip.mp4", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ql.stdout)["cmd"][0], "mpv")

            r_ddp = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-display" / "kosmio_ambilight.py"), "build-ddp-packet", "--rgb", "0,229,255", "--leds", "30", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_ddp.stdout)["packet_bytes"], 100)

            r_al = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-display" / "kosmio_autolight.py"), "calc-brightness", "--hour", "23", "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_al.stdout)["kelvin"], 3200)

            for script_rel, subcmd, out_name, token in (
                ("tools/kosmio-display/kosmio_curtain.py", "render-curtain", "curtain.html", "#000"),
                ("tools/kosmio-display/kosmio_minidisplay.py", "render-dashboard", "mini.html", "Kosmio OS Mini-Display"),
                ("tools/kosmio-display/kosmio_screensaver.py", "render-screensaver", "star.html", "Kosmio OLED Starfield"),
                ("tools/kosmio-display/kosmio_theme_studio.py", "export-css", "theme.css", "@define-color accent_bg_color"),
            ):
                out_f = root / out_name
                subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / script_rel), subcmd, "--output", str(out_f)], check=True, capture_output=True, text=True)
                self.assertIn(token, out_f.read_text(encoding="utf-8"))

            # 3. AI, Container, Network, Productivity, Storage & System Engines
            r_cp = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-ai" / "kosmio_copilot.py"), "build-request", "--prompt", "Status?"], check=True, capture_output=True, text=True)
            self.assertIn("127.0.0.1:11434/api/generate", json.loads(r_cp.stdout)["endpoint"])

            r_sh = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-network" / "kosmio_smarthome.py"), "build-webhook", "--color", "#FF1744"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sh.stdout)["body"]["rgb_color"], [255, 23, 68])

            r_bk = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-productivity" / "kosmio_printpro.py"), "impose-booklet", "--pages", "8", "--json"], check=True, capture_output=True, text=True)
            bk_d = json.loads(r_bk.stdout)
            self.assertEqual(bk_d["sheets"][0], {"front": [8, 1], "back": [2, 7]})

            procs_f = root / "procs.json"
            procs_f.write_text(json.dumps([
                {"pid": 1001, "name": "chrome", "rss_mb": 5200, "state": "S"},
                {"pid": 1002, "name": "SkyrimSE.exe", "rss_mb": 1800, "state": "D", "hung": True},
                {"pid": 1003, "name": "bash", "rss_mb": 12, "state": "S"},
            ]), encoding="utf-8")
            r_aw = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-system" / "kosmio_appwatch.py"), "check-procs", "--sample-json", str(procs_f), "--json"], check=True, capture_output=True, text=True)
            aw_d = json.loads(r_aw.stdout)
            self.assertEqual(aw_d["alerts_count"], 2)
            self.assertEqual(aw_d["alerts"][1]["recommended_action"], "wineserver -k")

            for script_rel, preset, token in (
                ("tools/kosmio-containers/kosmio_devbox.py", "ubuntu-lts-dev", "distrobox create"),
                ("tools/kosmio-network/kosmio_netqos.py", "cake-gaming-diffserv4", "tc qdisc replace"),
                ("tools/kosmio-network/kosmio_steam_lan.py", "docker-lancache", "lancachenet/monolithic:latest"),
                ("tools/kosmio-system/kosmio_sched.py", "scx-lavd-gaming", "ExecStart=/usr/bin/scx_lavd --autopower"),
                ("tools/kosmio-display/kosmio_visualizer.py", "aurora-rings", "method = pipewire"),
            ):
                r_ap = subprocess.run([sys.executable, "-W", "error", str(REPO_ROOT / script_rel), "--home", str(root), "apply", "--preset", preset, "--json"], check=True, capture_output=True, text=True)
                self.assertIn(token, Path(json.loads(r_ap.stdout)["artifact_file"]).read_text(encoding="utf-8"))

    def test_107_gtk4_domain_ui_pkg_completeness_wallpaper_dedup_and_erinaco(self) -> None:
        import importlib.util
        import struct

        # 1. Erinaco Emblem & 8 echte Igel-Wallpapers prüfen
        er_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "erinaco.png"
        self.assertTrue(er_png.exists() and er_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "erinaco" / tone / f"kosmio-codename-erinaco-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Erinaco-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        # 2. Workstream 1: GTK4 Domain-Actions Panel in gehärteten Tools per Introspection prüfen
        for rel_p, exp_cmd in (
            ("tools/kosmio-gaming/kosmio_saveconv.py", "convert"),
            ("tools/kosmio-media/kosmio_design_assets.py", "wcag-check"),
            ("tools/kosmio-system/kosmio_appwatch.py", "check-procs"),
            ("tools/kosmio-audio/kosmio_soundpacks.py", "generate-pack"),
            ("tools/kosmio-productivity/kosmio_printpro.py", "impose-booklet"),
        ):
            spec = importlib.util.spec_from_file_location("k_mod", REPO_ROOT / rel_p)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            acts = mod.list_gui_domain_actions()
            self.assertTrue(any(a["name"] == exp_cmd and len(a["options"]) >= 1 for a in acts), f"Domain-GUI-Aktion {exp_cmd} fehlt in {rel_p}")

        # 3. Workstream 2: Alle 14 verifizierten Arch-extra-Pakete + Bericht (und kein AUR-mpvpaper)
        pkgs = {l.strip() for l in (REPO_ROOT / "archiso" / "packages.x86_64").read_text(encoding="utf-8").splitlines() if l.strip() and not l.strip().startswith("#")}
        for p_name in ("alsa-utils", "argyllcms", "brightnessctl", "cava", "cdrdao", "gptfdisk", "libcec", "mame-tools", "psmisc", "scx-scheds", "sox", "swayidle", "wl-mirror", "xdelta3"):
            self.assertIn(p_name, pkgs, f"Paket fehlt: {p_name}")
        self.assertNotIn("mpvpaper", pkgs)
        self.assertTrue((REPO_ROOT / "docs" / "BINARY_PACKAGES_REPORT.md").exists())

        # 4. Workstream 3: Wallpaper Symlink-Deduplizierung & Slim-Pruning in build-iso.sh
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn('ln -sf "${f#${AIROOTFS}}"', build_sh)
        self.assertIn("ACTIVE_CODENAME_ID", build_sh)

        # 5. Workstream 4: Generation-2 Abschluss (kosmio-montage & kosmio-fontpair)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # A) kosmio-montage: scan-clips + compose (--dry-run + export-script)
            cdir = root / "clips"
            cdir.mkdir()
            c1, c2 = cdir / "clip1.mp4", cdir / "clip2.mp4"
            c1.write_bytes(b"MP4A")
            c2.write_bytes(b"MP4B")
            bg_m = root / "bgm.mp3"
            bg_m.write_bytes(b"MP3")
            mt_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_montage.py"
            r_sc = subprocess.run([sys.executable, "-W", "error", str(mt_py), "scan-clips", "--dir", str(cdir), "--json"], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(r_sc.stdout)["count"], 2)
            exp_sh = root / "render_montage.sh"
            r_cm = subprocess.run([sys.executable, "-W", "error", str(mt_py), "--dry-run", "compose", "--clips", f"{c1},{c2}", "--title", "Kosmio Highlights", "--music", str(bg_m), "--output", str(root / "out.mp4"), "--export-script", str(exp_sh), "--json"], check=True, capture_output=True, text=True)
            cm_d = json.loads(r_cm.stdout)
            self.assertIn("xfade=transition=fade", cm_d["filter_complex"])
            self.assertIn("drawtext=", cm_d["filter_complex"])
            self.assertIn("amix=inputs=2", cm_d["filter_complex"])
            self.assertTrue(exp_sh.exists())

            # B) kosmio-fontpair: echter synthetischer SFNT/fvar Variable-Font-Binär-Parser + HTML5-Specimen
            fp_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_fontpair.py"
            fvar_table = struct.pack(">HHHHHH", 1, 0, 16, 2, 1, 20) + b"\x00\x00\x00\x00" + b"wght" + struct.pack(">iiiHH", 100 << 16, 400 << 16, 900 << 16, 0, 256)
            sfnt_hdr = b"\x00\x01\x00\x00" + struct.pack(">HHHH", 1, 16, 0, 0)
            tbl_dir = b"fvar" + struct.pack(">III", 0, 28, len(fvar_table))
            var_ttf = root / "KosmioVF.ttf"
            var_ttf.write_bytes(sfnt_hdr + tbl_dir + fvar_table)
            r_if = subprocess.run([sys.executable, "-W", "error", str(fp_py), "inspect-font", "--file", str(var_ttf), "--json"], check=True, capture_output=True, text=True)
            if_d = json.loads(r_if.stdout)
            self.assertTrue(if_d["is_variable_font"])
            self.assertEqual(if_d["axes"][0], {"tag": "wght", "min": 100.0, "default": 400.0, "max": 900.0})

            spec_html = root / "specimen.html"
            subprocess.run([sys.executable, "-W", "error", str(fp_py), "render-specimen", "--heading", "Inter", "--body", "IBM Plex Sans", "--mono", "JetBrains Mono", "--output", str(spec_html)], check=True, capture_output=True, text=True)
            self.assertIn("Kosmio FontPair Studio", spec_html.read_text(encoding="utf-8"))

        for tid in ("kosmio-montage", "kosmio-fontpair"):
            self.assertIn(f"/usr/local/bin/{tid}", build_sh)
            self.assertIn(f"{tid}.desktop", build_sh)
            self.assertIn(f"/usr/local/bin/{tid}", prof_sh)

    def test_108_zero_dummy_filenames_and_zero_version_probe_presets(self) -> None:
        import ast
        import re as _re

        bad_args = {"--version", "-version", "--help", "status", "info", "--list-devices", "--auto-detect"}
        dummy_files = {"in.mp4", "out_clean.mp4", "track.flac", "mix.flac", "song.flac", "neg.tif", "hdr.mkv", "old_vhs.mkv", "*.jpg"}
        for pyf in sorted((REPO_ROOT / "tools").rglob("*.py")):
            if pyf.name == "kosmio_audit.py":
                continue
            src = pyf.read_text(encoding="utf-8")
            m = _re.search(r"PRESETS:[^=]+=\s*json\.loads\(('.*?')\)", src, flags=_re.S)
            if not m:
                continue
            pdata = json.loads(ast.literal_eval(m.group(1)))
            for pname, pv in pdata.items():
                for cmd in pv.get("commands", []):
                    cs = [str(x) for x in cmd]
                    self.assertFalse(len(cs) >= 2 and any(x in bad_args for x in cs[1:]), f"Info/--version dummy in {pyf.name} ({pname}): {cs}")
                    self.assertFalse(any(x in dummy_files for x in cs), f"Dummy filename in {pyf.name} ({pname}): {cs}")

        # Echte Live-Reloads für PipeWire/WirePlumber & udev prüfen
        self.assertIn("try-restart", (REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_aec.py").read_text(encoding="utf-8"))
        self.assertIn("--reload-rules", (REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_keyboards.py").read_text(encoding="utf-8"))

        # Audit-Gate muss künstlichen Dummy-Dateinamen sicher abweisen
        with tempfile.TemporaryDirectory() as td:
            fake_repo = Path(td) / "fake"
            (fake_repo / "tools" / "demo").mkdir(parents=True)
            (fake_repo / "tools" / "demo" / "bad_preset.py").write_text(
                'import json\nPRESETS: dict = json.loads(\'{"p": {"commands": [["ffmpeg", "-i", "in.mp4", "out.mp4"]]}}\')\n',
                encoding="utf-8",
                newline="\n",
            )
            sys.path.insert(0, str(REPO_ROOT / "tools" / "kosmio-audit"))
            import kosmio_audit as ka  # type: ignore

            res = ka.run_pass_1(fake_repo)
            self.assertTrue(any("[Pass1/NoDummyPresetCmds]" in e for e in res["errors"]))

    def test_109_slim_redistributable_girancora_luxoraview_and_theme_sync(self) -> None:
        import xml.etree.ElementTree as ET

        # 1. Redistribuierbare Slim-ISO: keine proprietären EULA-Pakete (Discord, Vivaldi, Steam, Docker Desktop)
        slim_ex = {
            l.strip()
            for l in (REPO_ROOT / "archiso" / "slim-exclude.txt").read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.strip().startswith("#")
        }
        for banned in ("discord", "vivaldi", "vivaldi-ffmpeg-codecs", "steam"):
            self.assertIn(banned, slim_ex, f"{banned} fehlt in slim-exclude.txt")

        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        self.assertIn('if [[ "${EDITION}" != "slim" ]]; then', build_sh)
        self.assertIn("firefox.desktop", build_sh)
        self.assertIn('GIRANCORA_VER="1.23.0"', build_sh)
        self.assertIn("GirAncora-${GIRANCORA_VER}-arch-manjaro-x86_64.pkg.tar.zst", build_sh)
        self.assertIn("28ae702dcf60f6af041785f411d4f9cc2388dd76b0f3e3b373529ef36f8d5917", build_sh)
        self.assertIn('LUXORA_VER="1.33.0"', build_sh)
        self.assertIn("luxoraview-${LUXORA_VER}-arch-manjaro-x86_64.pkg.tar.zst", build_sh)
        self.assertIn("6cc0342a20b5d9cc58e164f71088a01231f3d171399a5ea6b6769d522c7eb26b", build_sh)

        wf_yml = (REPO_ROOT / ".github" / "workflows" / "build-iso-mainline.yml").read_text(encoding="utf-8")
        self.assertIn("--edition slim", wf_yml)
        self.assertNotIn("options:\n          - slim\n          - full", wf_yml)

        # 2. Lokale PKGBUILDs, MIME-Defaults & Third-Party Notices prüfen
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-girancora" / "PKGBUILD").exists())
        self.assertTrue((REPO_ROOT / "pkgbuilds" / "kosmio-luxoraview" / "PKGBUILD").exists())
        mime = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "xdg" / "mimeapps.list").read_text(encoding="utf-8")
        self.assertIn("image/jpeg=io.luxoraview.LuxoraView.desktop", mime)
        self.assertIn("image/png=io.luxoraview.LuxoraView.desktop", mime)

        # 3. Vorkonfigurierte Kosmio-Oberfläche für GirAncora in /etc/skel prüfen
        skel_xml = REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "GirAncora" / "GirAncora.xml"
        self.assertTrue(skel_xml.exists())
        skel_root = ET.parse(skel_xml).getroot()
        self.assertEqual(skel_root.tag, "GirAncora")
        self.assertEqual(skel_root.findtext("Settings/Design"), "Glow")
        self.assertEqual(skel_root.findtext("Settings/Theme"), "Custom")
        self.assertEqual(skel_root.findtext("Settings/AccentColorRgb"), str(0x00E5FF))

        # 4. Live-Theme-Sync (kosmio-theme apply & sync-girancora) inkl. Erhalt eigener Benutzer-Shortcuts prüfen
        theme_py = REPO_ROOT / "tools" / "kosmio-theme" / "kosmio_theme.py"
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)
            env.pop("XDG_CONFIG_HOME", None)

            # Erst Standard-Kosmio-Sync erzeugen & eigenen Benutzer-Shortcut einfügen
            r_sg = subprocess.run(
                [sys.executable, "-W", "error", str(theme_py), "--repo-root", str(REPO_ROOT), "sync-girancora", "--theme", "kosmio-default", "--mode", "dark", "--home", str(fake_home), "--json"],
                check=True, capture_output=True, text=True, env=env,
            )
            sg_data = json.loads(r_sg.stdout)
            self.assertEqual(sg_data["design"], "Glow")
            xml_p = fake_home / ".config" / "GirAncora" / "GirAncora.xml"
            self.assertTrue(xml_p.exists())
            tree = ET.parse(xml_p)
            ch = tree.getroot().find("Root/Children")
            assert ch is not None
            custom_item = ET.SubElement(ch, "DockItem", {"Kind": "Shortcut", "Name": "MeinTestShortcut"})
            ET.SubElement(custom_item, "Target").text = "/usr/bin/echo"
            tree.write(xml_p, encoding="utf-8", xml_declaration=True)

            # Danach kosmio-theme apply windows-xp --mode light ausführen -> Design=Luna & Benutzer-Shortcut bleibt erhalten!
            subprocess.run(
                [sys.executable, "-W", "error", str(theme_py), "--repo-root", str(REPO_ROOT), "apply", "windows-xp", "--mode", "light"],
                check=True, capture_output=True, text=True, env=env,
            )
            root2 = ET.parse(xml_p).getroot()
            self.assertEqual(root2.findtext("Settings/Design"), "Luna")
            self.assertEqual(root2.findtext("Settings/Theme"), "Custom")
            names = [el.attrib.get("Name") for el in root2.findall("Root/Children/DockItem")]
            self.assertIn("MeinTestShortcut", names)

            # Danach macos-x dark -> Design=Liquid
            subprocess.run(
                [sys.executable, "-W", "error", str(theme_py), "--repo-root", str(REPO_ROOT), "apply", "macos-x", "--mode", "dark"],
                check=True, capture_output=True, text=True, env=env,
            )
            self.assertEqual(ET.parse(xml_p).getroot().findtext("Settings/Design"), "Liquid")

        # 5. Notices-Prüfung (GirAncora & LuxoraView MIT enthalten)
        notices_txt = (REPO_ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("GirAncora v1.23.0", notices_txt)
        self.assertIn("LuxoraView v1.33.0", notices_txt)
        self.assertIn("Mozilla Firefox", notices_txt)

    def test_110_first_install_ondemand_bundles_cover_all_slim_excluded_apps(self) -> None:
        fr_py = REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_first_run.py"

        # 1. 100%-Abdeckung aller 48 Pakete aus archiso/slim-exclude.txt + docker-desktop
        r_lb = subprocess.run(
            [sys.executable, "-W", "error", str(fr_py), "list-bundles", "--json"],
            check=True, capture_output=True, text=True,
        )
        lb_data = json.loads(r_lb.stdout)
        self.assertEqual(lb_data["count"], 10)
        covered_pkgs = {p for b in lb_data["bundles"] for p in b["packages"]}
        slim_ex = {
            l.strip()
            for l in (REPO_ROOT / "archiso" / "slim-exclude.txt").read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.strip().startswith("#")
        }
        missing = sorted(slim_ex - covered_pkgs)
        self.assertEqual(missing, [], f"Nicht abgedeckte slim-exclude Pakete: {missing}")
        self.assertIn("docker-desktop", covered_pkgs)

        # 2. Echte Post-Install-Konfiguration für Vivaldi, Discord, Steam, Office & Dev im Temp-Home prüfen
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            r_ib = subprocess.run(
                [
                    sys.executable, "-W", "error", str(fr_py),
                    "install-bundle", "vivaldi", "discord", "steam-gaming", "office-reading", "dev-toolchains",
                    "--configure-only", "--home", str(fake_home), "--json",
                ],
                check=True, capture_output=True, text=True,
            )
            ib_data = json.loads(r_ib.stdout)
            self.assertEqual(ib_data["configured"]["vivaldi"], "ok")
            self.assertEqual(ib_data["configured"]["discord"], "ok")
            self.assertEqual(ib_data["configured"]["steam-gaming"], "ok")
            self.assertIn("VaapiVideoDecodeLinuxGL", (fake_home / ".config" / "vivaldi-stable.conf").read_text(encoding="utf-8"))
            disc_cfg = json.loads((fake_home / ".config" / "discord" / "settings.json").read_text(encoding="utf-8"))
            self.assertTrue(disc_cfg["SKIP_HOST_UPDATE"])
            self.assertIn("WebRTCPipeWireCapturer", (fake_home / ".config" / "discord-flags.conf").read_text(encoding="utf-8"))
            self.assertIn("proton_experimental", (fake_home / ".local" / "share" / "Steam" / "config" / "config.vdf").read_text(encoding="utf-8"))
            self.assertIn("de-DE", (fake_home / ".config" / "libreoffice" / "4" / "user" / "registrymodifications.xcu").read_text(encoding="utf-8"))
            self.assertTrue((fake_home / ".config" / "Code - OSS" / "User" / "settings.json").exists())
            self.assertTrue((fake_home / ".config" / "kosmio" / "ondemand-bundles.json").exists())

            # 3. First-Install-Konfigurationsdatei (/etc/kosmio/first-install-bundles.conf) Integration prüfen
            bconf = fake_home / "first-install-bundles.conf"
            bconf.write_text("BUNDLE_VIVALDI=true\nBUNDLE_DISCORD=true\nBUNDLE_DOCKER_DESKTOP=false\n", encoding="utf-8", newline="\n")
            r_run = subprocess.run(
                [sys.executable, "-W", "error", str(fr_py), "--dry-run", "--bundles-conf", str(bconf), "run", "--with-online-bundles"],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("vivaldi, discord", r_run.stdout)

        # 4. Installer & First-Login Verdrahtung prüfen
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("/mnt/etc/kosmio/first-install-bundles.conf", inst_sh)
        fl_sh = (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8")
        self.assertIn("--with-online-bundles", fl_sh)
        self.assertIn("firefox.desktop", fl_sh)

    def test_111_installation_simplification_pack_12_features(self) -> None:
        # #1 & #7 & #8: Slim-Exclusion + Merge-Skripte + Node 24 + GHA Cache + SPDX-2.3 SBOM
        wf = (REPO_ROOT / ".github" / "workflows" / "build-iso-mainline.yml").read_text(encoding="utf-8")
        for tok in ("actions/checkout@v5", "actions/setup-python@v6", "actions/upload-artifact@v5", "docker/build-push-action@v6", "cache-from: type=gha", "merge-iso.ps1", "merge-iso.sh", "--export-spdx", "Get-FileHash"):
            self.assertIn(tok, wf)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # #8: Echtes SPDX-2.3 SBOM generieren & validieren
            spdx_out = root / "kosmio-test.spdx.json"
            subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-notices" / "generate_notices.py"), "--repo-root", str(REPO_ROOT), "--output-json", str(root / "n.json"), "--output-md", str(root / "n.md"), "--export-spdx", str(spdx_out), "--quiet"],
                check=True, capture_output=True, text=True,
            )
            sbom = json.loads(spdx_out.read_text(encoding="utf-8"))
            self.assertEqual(sbom["spdxVersion"], "SPDX-2.3")
            self.assertEqual(sbom["SPDXID"], "SPDXRef-DOCUMENT")
            self.assertGreaterEqual(len(sbom["packages"]), 500)

            # #15: Live-Hardware-Ampel (kosmio-profiles hw-check --json)
            prof_py = REPO_ROOT / "tools" / "kosmio-profiles" / "kosmio_profiles.py"
            r_hw = subprocess.run([sys.executable, "-W", "error", str(prof_py), "hw-check", "--json"], check=True, capture_output=True, text=True)
            hw_data = json.loads(r_hw.stdout)
            self.assertIn(hw_data["overall"], ("green", "yellow", "red"))
            self.assertGreaterEqual(len(hw_data["checks"]), 9)

            # #16: Arch-Mirror-Turbolader (deterministisch gegen lokale Status-JSON + Backup)
            st_json = root / "mirrors.json"
            st_json.write_text(json.dumps({
                "urls": [
                    {"url": "https://mirror.de.example/archlinux/", "protocol": "https", "active": True, "completion_pct": 1.0, "country_code": "DE", "country": "Germany", "score": 0.4},
                    {"url": "https://mirror.at.example/archlinux/", "protocol": "https", "active": True, "completion_pct": 1.0, "country_code": "AT", "country": "Austria", "score": 0.8},
                    {"url": "http://insecure.de.example/archlinux/", "protocol": "http", "active": True, "completion_pct": 1.0, "country_code": "DE", "country": "Germany", "score": 0.1},
                ]
            }), encoding="utf-8")
            ml_out = root / "mirrorlist"
            ml_out.write_text("# old\n", encoding="utf-8")
            r_om = subprocess.run(
                [sys.executable, "-W", "error", str(prof_py), "optimize-mirrors", "--countries", "DE,AT", "--limit", "5", "--status-file", str(st_json), "--output", str(ml_out), "--json"],
                check=True, capture_output=True, text=True,
            )
            om_data = json.loads(r_om.stdout)
            self.assertEqual(len(om_data["selected"]), 2)
            self.assertIn("https://mirror.de.example/archlinux/$repo/os/$arch", ml_out.read_text(encoding="utf-8"))
            self.assertTrue((root / "mirrorlist.kosmio.bak").exists())

            # #5: Firefox Policies + Firefox/LuxoraView Theme-Sync bei kosmio-theme apply
            ff_pol = json.loads((REPO_ROOT / "archiso" / "airootfs" / "etc" / "firefox" / "policies" / "policies.json").read_text(encoding="utf-8"))
            self.assertTrue(ff_pol["policies"]["DisableTelemetry"])
            ff_prof = root / ".mozilla" / "firefox" / "abc123.default-release"
            ff_prof.mkdir(parents=True)
            env = dict(os.environ)
            env["HOME"] = str(root)
            env["USERPROFILE"] = str(root)
            env.pop("XDG_CONFIG_HOME", None)
            subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-theme" / "kosmio_theme.py"), "--repo-root", str(REPO_ROOT), "apply", "windows-11", "--mode", "dark"],
                check=True, capture_output=True, text=True, env=env,
            )
            self.assertIn("ui.systemUsesDarkTheme", (ff_prof / "user.js").read_text(encoding="utf-8"))
            self.assertIn("--kosmio-accent", (ff_prof / "chrome" / "userChrome.css").read_text(encoding="utf-8"))
            lux_sync = json.loads((root / ".config" / "LuxoraView" / "kosmio-theme-sync.json").read_text(encoding="utf-8"))
            self.assertEqual(lux_sync["theme_id"], "windows-11")
            self.assertTrue(lux_sync["is_dark"])

            # #6: Offline-Retry-Queue + Live-Log + retry-pending in kosmio-first-run
            fr_py = REPO_ROOT / "tools" / "kosmio-containers" / "kosmio_first_run.py"
            r_off = subprocess.run(
                [sys.executable, "-W", "error", str(fr_py), "install-bundle", "vivaldi", "discord", "--require-online", "--simulate-offline", "--home", str(root), "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertEqual(json.loads(r_off.stdout)["status"], "deferred-offline")
            self.assertTrue((root / ".config" / "kosmio" / "pending-bundles.json").exists())
            self.assertTrue((root / ".local" / "state" / "kosmio" / "first-run.log").exists())
            r_rp = subprocess.run(
                [sys.executable, "-W", "error", str(fr_py), "retry-pending", "--configure-only", "--home", str(root), "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertEqual(json.loads(r_rp.stdout)["configured"]["vivaldi"], "ok")
            self.assertFalse((root / ".config" / "kosmio" / "pending-bundles.json").exists())

        # #2, #3, #10, #11, #13: Installer-Profile, Pre-Flight, VM-Blackscreen-Schutz & Autostart-Staffelung
        for prof_name in ("desktop-single-disk.json", "dualboot-windows.json", "laptop-luks2-tpm2.json"):
            pdata = json.loads((REPO_ROOT / "docs" / "install-profiles" / prof_name).read_text(encoding="utf-8"))
            self.assertTrue(pdata["disk"].startswith("/dev/"))
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        self.assertIn("--validate-config", inst_sh)
        self.assertIn("LIVE_BOOT_SRC", inst_sh)
        self.assertIn("21474836480", inst_sh)
        self.assertIn("MOZ_ENABLE_WAYLAND=1", inst_sh)
        vm_sh = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "profile.d" / "kosmio-vm-graphics.sh").read_text(encoding="utf-8")
        self.assertIn("hyperv_drm|qxl|bochs|bochs-drm|vboxvideo", vm_sh)
        gir_auto = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "xdg" / "autostart" / "girancora.desktop").read_text(encoding="utf-8")
        self.assertIn("/run/archiso", gir_auto)
        self.assertIn("X-GNOME-Autostart-Delay=3", gir_auto)

    def test_112_milestone_m1_sciuro_installer_dualboot_security_liveguard(self) -> None:
        import importlib.util

        # 1. Sciuro Emblem & 8 echte Eichhörnchen-Wallpapers
        sc_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "sciuro.png"
        self.assertTrue(sc_png.exists() and sc_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "sciuro" / tone / f"kosmio-codename-sciuro-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Sciuro-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        # 2. #21 (optionaler LUKS2 Recovery-Key), #23 (WLAN Dialog), #43 (Passwortstärke & faillock)
        spec = importlib.util.spec_from_file_location("k_inst_gui", REPO_ROOT / "installer" / "kosmio_installer_gui.py")
        assert spec and spec.loader
        imod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = imod
        spec.loader.exec_module(imod)
        self.assertEqual(imod.evaluate_password_strength("kosmio")["level"], "weak")
        self.assertEqual(imod.evaluate_password_strength("Kosmio!2026#Safe")["level"], "strong")
        gui_src = (REPO_ROOT / "installer" / "kosmio_installer_gui.py").read_text(encoding="utf-8")
        for tok in ("sw_luks_recovery", "sw_dualboot_rtc", "_open_wifi_dialog", "en_password_confirm", "_export_recovery_key", "RECOVERY_KEY:"):
            self.assertIn(tok, gui_src)
        faillock = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "security" / "faillock.conf").read_text(encoding="utf-8")
        self.assertIn("deny = 6", faillock)
        self.assertIn("unlock_time = 120", faillock)

        # 3. #29 (Dual-Boot RTC + NTFS Fast-Startup Check), #31 (Ventoy), #40 (pacman.conf)
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        for tok in ("ENABLE_LUKS_RECOVERY_KEY", "RECOVERY_KEY:", "/dev/mapper/ventoy*", "DUALBOOT_LOCAL_RTC", "set-local-rtc 1", "hiberfil.sys", "VerbosePkgLists", "ParallelDownloads = 8"):
            self.assertIn(tok, inst_sh)

        with tempfile.TemporaryDirectory() as td:
            ntfs_sim = Path(td) / "win_c"
            ntfs_sim.mkdir()
            (ntfs_sim / "hiberfil.sys").write_bytes(b"HIBR")
            r_ntfs = subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_mounts.py"), "check-windows-ntfs", "--mount-root", str(ntfs_sim), "--json"],
                check=True, capture_output=True, text=True,
            )
            nd = json.loads(r_ntfs.stdout)
            self.assertEqual(nd["warnings"], 1)
            self.assertTrue(nd["findings"][0]["hiberfil_detected"])
            self.assertIn("powercfg /h off", nd["findings"][0]["fix_hint"])

        # 4. #31 Live-ISO-Guard in kosmio-upgrade & kosmio-timemachine
        live_env = dict(os.environ)
        live_env["KOSMIO_FORCE_LIVE_ISO"] = "1"
        r_up = subprocess.run(
            [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py"), "--repo-root", str(REPO_ROOT), "rollback"],
            capture_output=True, text=True, env=live_env,
        )
        self.assertEqual(r_up.returncode, 2)
        self.assertIn("Live-Modus", r_up.stderr)
        r_tm = subprocess.run(
            [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-timemachine" / "kosmio_timemachine.py"), "create", "--desc", "Test"],
            capture_output=True, text=True, env=live_env,
        )
        self.assertEqual(r_tm.returncode, 2)
        self.assertIn("Live-Modus", r_tm.stderr)

        # 5. #56 CMOS/NTP-Prüfung in kosmio-profiles hw-check & firstlogin-init
        r_hw = subprocess.run(
            [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-profiles" / "kosmio_profiles.py"), "hw-check", "--json"],
            check=True, capture_output=True, text=True,
        )
        hw_ids = [c["id"] for c in json.loads(r_hw.stdout)["checks"]]
        self.assertIn("clock_ntp", hw_ids)
        self.assertIn("NTPSynchronized", (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8"))

    def test_113_milestone_m2_fureto_boot_dkms_crash_storage_kernel_guards(self) -> None:
        import importlib.util

        # 1. Fureto Emblem & 8 echte Frettchen-Wallpapers
        fu_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "fureto.png"
        self.assertTrue(fu_png.exists() and fu_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "fureto" / tone / f"kosmio-codename-fureto-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Fureto-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        # 2. #17 Bootbare Btrfs-Snapshots im systemd-boot Menü + Pacman Hook
        hook_txt = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "pacman.d" / "hooks" / "95-kosmio-boot-snapshots.hook").read_text(encoding="utf-8")
        self.assertIn("kosmio-timemachine sync-boot-entries", hook_txt)
        spec = importlib.util.spec_from_file_location("k_tm", REPO_ROOT / "tools" / "kosmio-timemachine" / "kosmio_timemachine.py")
        assert spec and spec.loader
        tm_mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = tm_mod
        spec.loader.exec_module(tm_mod)
        with tempfile.TemporaryDirectory() as td:
            edir = Path(td) / "entries"
            edir.mkdir()
            (edir / "kosmio-slot-a+3.conf").write_text("title Kosmio\noptions root=LABEL=KOSMIO_SYS rootflags=subvol=@root-a rw quiet\n", encoding="utf-8")
            (edir / "kosmio-snap-1.conf").write_text("stale\n", encoding="utf-8")
            snaps = [{"id": str(i), "date": f"2026-12-2{i}", "type": "single", "description": f"Update {i}"} for i in (10, 11, 12, 13)]
            sres = tm_mod.sync_boot_entries(entries_dir=edir, max_entries=3, snapshots_override=snaps)
            self.assertEqual(len(sres["written"]), 3)
            self.assertIn("kosmio-snap-1.conf", sres["removed"])
            snap13 = (edir / "kosmio-snap-13.conf").read_text(encoding="utf-8")
            self.assertIn("rootflags=subvol=@snapshots/13/snapshot ro", snap13)

            # 3. #19 Letzter-Absturz-Diagnose (GPU-Hang + OOM)
            log_f = Path(td) / "prev_boot.log"
            log_f.write_text("Dec 26 20:01 kernel: NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus\nDec 26 20:02 kernel: Out of memory: Killed process 4242\n", encoding="utf-8")
            r_clb = subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-system" / "kosmio_logs.py"), "check-last-boot", "--input", str(log_f), "--json"],
                check=True, capture_output=True, text=True,
            )
            clb_d = json.loads(r_clb.stdout)
            self.assertTrue(clb_d["previous_boot_had_crash"])
            ctypes = {c["type"] for c in clb_d["categories"]}
            self.assertEqual(ctypes, {"gpu_hang", "oom_kill"})

            # 4. #22 & #35 Storage-Guard (paccache/Volllaufschutz) + Maintenance Status
            r_sg = subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_storage.py"), "--dry-run", "storage-guard", "--path", str(Path(td)), "--json"],
                check=True, capture_output=True, text=True,
            )
            sg_d = json.loads(r_sg.stdout)
            self.assertGreater(sg_d["total_gb"], 0)
            r_ms = subprocess.run(
                [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-storage" / "kosmio_storage.py"), "maintenance-status", "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("fstrim.timer", json.loads(r_ms.stdout)["timers"])

        # 5. #18 DKMS Secure-Boot + #39, #44, #47, #50, #53
        self.assertIn("sign_tool=", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "dkms" / "framework.conf.d" / "kosmio-sign.conf").read_text(encoding="utf-8"))
        r_mok = subprocess.run(
            [sys.executable, "-W", "error", str(REPO_ROOT / "tools" / "kosmio-secureboot" / "kosmio_secureboot.py"), "check-mok", "--json"],
            check=True, capture_output=True, text=True,
        )
        self.assertIn("secure_boot_enabled", json.loads(r_mok.stdout))
        self.assertIn("vm.max_map_count = 2147483642", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "sysctl.d" / "90-kosmio-gaming-vm.conf").read_text(encoding="utf-8"))
        self.assertIn("vm.dirty_bytes = 268435456", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "sysctl.d" / "90-kosmio-io-responsiveness.conf").read_text(encoding="utf-8"))
        self.assertIn("SystemMaxUse=256M", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "journald.conf.d" / "50-kosmio-limits.conf").read_text(encoding="utf-8"))
        self.assertIn("MaxUse=512M", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "coredump.conf.d" / "50-kosmio-limits.conf").read_text(encoding="utf-8"))
        self.assertIn("ConditionACPower=true", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "system" / "btrfs-scrub@-.service.d" / "kosmio-ac-only.conf").read_text(encoding="utf-8"))
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        for tok in ("kosmio-safe-graphics.conf", "nomodeset", "chattr +C /mnt/var/lib/libvirt/images", "fstrim.timer", "btrfs-scrub@-.timer", "kosmio-storage-guard.timer"):
            self.assertIn(tok, inst_sh)

    def test_114_milestone_m3_mustelo_hardware_wayland_audio_bt_sleep_guards(self) -> None:
        import importlib.util

        # 1. Mustelo Emblem & 8 echte Wiesel-Wallpapers
        mu_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "mustelo.png"
        self.assertTrue(mu_png.exists() and mu_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "mustelo" / tone / f"kosmio-codename-mustelo-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Mustelo-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home_env = dict(os.environ)
            home_env["HOME"] = str(root)
            home_env["USERPROFILE"] = str(root)

            # 2. #24 kosmio-hidpi apply --confirm (Auto-Rollback bei revert) & kosmio-hidpi reset
            hidpi_py = REPO_ROOT / "tools" / "kosmio-display" / "kosmio_hidpi.py"
            subprocess.run([sys.executable, "-W", "error", str(hidpi_py), "apply", "--scale", "1.25", "--persist"], check=True, capture_output=True, text=True, env=home_env)
            r_rev = subprocess.run(
                [sys.executable, "-W", "error", str(hidpi_py), "apply", "--scale", "2.0", "--persist", "--confirm", "--confirm-response", "revert"],
                capture_output=True, text=True, env=home_env,
            )
            self.assertEqual(r_rev.returncode, 2)
            self.assertIn("KOSMIO_HIDPI_SCALE=1.25", (root / ".config" / "kosmio" / "hidpi.conf").read_text(encoding="utf-8"))
            subprocess.run([sys.executable, "-W", "error", str(hidpi_py), "reset"], check=True, capture_output=True, text=True, env=home_env)
            self.assertIn("KOSMIO_HIDPI_SCALE=1.0", (root / ".config" / "kosmio" / "hidpi.conf").read_text(encoding="utf-8"))

            # 3. #26 kosmio-mixer heal + HFP->A2DP Parser
            mixer_py = REPO_ROOT / "tools" / "kosmio-audio" / "kosmio_mixer.py"
            r_hl = subprocess.run([sys.executable, "-W", "error", str(mixer_py), "--dry-run", "heal", "--json"], check=True, capture_output=True, text=True)
            hl_d = json.loads(r_hl.stdout)
            steps = [a["step"] for a in hl_d["actions"]]
            self.assertIn("pipewire_restart", steps)
            self.assertIn("unmute_default_sink", steps)
            spec_m = importlib.util.spec_from_file_location("k_mix", mixer_py)
            assert spec_m and spec_m.loader
            mix_mod = importlib.util.module_from_spec(spec_m)
            sys.modules[spec_m.name] = mix_mod
            spec_m.loader.exec_module(mix_mod)
            sample_cards = (
                "Card #42\n"
                "\tName: bluez_card.AA_BB_CC_DD_EE_FF\n"
                "\tProfiles:\n"
                "\t\ta2dp-sink-ldac: High Fidelity\n"
                "\t\theadset-head-unit-msbc: Headset\n"
                "\tActive Profile: headset-head-unit-msbc\n"
            )
            stuck = mix_mod.find_hfp_stuck_bt_cards(sample_cards)
            self.assertEqual(stuck, [{"card": "bluez_card.AA_BB_CC_DD_EE_FF", "from_profile": "headset-head-unit-msbc", "to_profile": "a2dp-sink-ldac"}])

            # 4. #32 kosmio-obs-setup check-portal --fix
            obs_py = REPO_ROOT / "tools" / "kosmio-media" / "kosmio_obs_setup.py"
            pconf = root / "cosmic-portals.conf"
            r_cp = subprocess.run(
                [sys.executable, "-W", "error", str(obs_py), "check-portal", "--fix", "--portal-conf", str(pconf), "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertTrue(json.loads(r_cp.stdout)["portal_conf_present"])
            self.assertIn("org.freedesktop.impl.portal.ScreenCast=cosmic", pconf.read_text(encoding="utf-8"))

            # 5. #34 kosmio-bluetooth fix-gamepad + /etc/bluetooth/main.conf
            bt_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_bluetooth.py"
            sysr = root / "sysroot"
            r_gp = subprocess.run([sys.executable, "-W", "error", str(bt_py), "fix-gamepad", "--root-dir", str(sysr), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_gp.stdout)["disable_ertm"])
            self.assertIn("disable_ertm=1", (sysr / "etc" / "modprobe.d" / "70-kosmio-bt-gamepad.conf").read_text(encoding="utf-8"))
            self.assertIn("ClassicBondedOnly=false", (sysr / "etc" / "bluetooth" / "input.conf").read_text(encoding="utf-8"))
            bt_main = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "bluetooth" / "main.conf").read_text(encoding="utf-8")
            self.assertIn("UserspaceHID = true", bt_main)
            self.assertIn("ClassicBondedOnly = false", bt_main)

            # 6. #51 & #55 kosmio-hwdoc reset-wifi-bt & check-vaapi
            hw_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_hwdoc.py"
            r_wb = subprocess.run([sys.executable, "-W", "error", str(hw_py), "--dry-run", "reset-wifi-bt", "--json"], check=True, capture_output=True, text=True)
            wb_steps = [s["step"] for s in json.loads(r_wb.stdout)["steps"]]
            self.assertIn("rfkill_unblock_wifi", wb_steps)
            self.assertIn("restart_networkmanager", wb_steps)
            spec_h = importlib.util.spec_from_file_location("k_hw", hw_py)
            assert spec_h and spec_h.loader
            hw_mod = importlib.util.module_from_spec(spec_h)
            sys.modules[spec_h.name] = hw_mod
            spec_h.loader.exec_module(hw_mod)
            va = hw_mod.parse_vaapi_info(
                "vainfo: Driver version: Intel iHD driver\nVAProfileH264High : VAEntrypointVLD\nVAProfileAV1Profile0 : VAEntrypointVLD\n",
                "00:02.0 VGA compatible controller: Intel Corporation Arc Graphics",
            )
            self.assertEqual(va["gpu_vendor"], "intel")
            self.assertTrue(va["codecs"]["h264_decode"] and va["codecs"]["av1_decode"])
            r_va = subprocess.run([sys.executable, "-W", "error", str(hw_py), "check-vaapi", "--json"], check=True, capture_output=True, text=True)
            self.assertIn("codecs", json.loads(r_va.stdout))

            # 7. #27 kosmio-power sleep-guard & /proc/acpi/wakeup Filter
            pw_py = REPO_ROOT / "tools" / "kosmio-hardware" / "kosmio_power.py"
            wake_f = root / "acpi_wakeup"
            wake_f.write_text(
                "Device\tS-state\t  Status   Sysfs node\n"
                "PWRB\t  S4\t*enabled   platform:PNP0C0C:00\n"
                "XHC0\t  S3\t*enabled   pci:0000:00:14.0\n"
                "LID0\t  S4\t*enabled   platform:PNP0C0D:00\n",
                encoding="utf-8",
            )
            r_sg = subprocess.run(
                [sys.executable, "-W", "error", str(pw_py), "sleep-guard", "--delay", "90min", "--disable-usb-wake", "--root-dir", str(sysr), "--wakeup-file", str(wake_f), "--json"],
                check=True, capture_output=True, text=True,
            )
            sg_d = json.loads(r_sg.stdout)
            self.assertEqual(sg_d["noisy_wakeup_devices"], ["XHC0"])
            self.assertIn("HibernateDelaySec=90min", (sysr / "etc" / "systemd" / "sleep.conf.d" / "60-kosmio-sleep-guard.conf").read_text(encoding="utf-8"))
            self.assertIn("HandleLidSwitch=suspend-then-hibernate", (sysr / "etc" / "systemd" / "logind.conf.d" / "60-kosmio-sleep-guard.conf").read_text(encoding="utf-8"))
            tf_txt = (sysr / "etc" / "tmpfiles.d" / "60-kosmio-wakeup-filter.conf").read_text(encoding="utf-8")
            self.assertIn("XHC0", tf_txt)
            self.assertNotIn("PWRB", tf_txt)
            self.assertNotIn("LID0", tf_txt)

        # 8. #33 NVIDIA Suspend-Härtung & #36 Privacy Network Defaults ab Werk
        inst_sh = (REPO_ROOT / "installer" / "kosmio-install.sh").read_text(encoding="utf-8")
        nv_conf = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "modprobe.d" / "kosmio-nvidia.conf").read_text(encoding="utf-8")
        self.assertIn("NVreg_PreserveVideoMemoryAllocations=1", nv_conf)
        self.assertIn("NVreg_TemporaryFilePath=/var/tmp", nv_conf)
        self.assertIn("nvidia-suspend.service", inst_sh)
        priv_nm = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "NetworkManager" / "conf.d" / "30-kosmio-privacy.conf").read_text(encoding="utf-8")
        self.assertIn("ipv6.ip6-privacy=2", priv_nm)
        self.assertIn("wifi.scan-rand-mac-address=yes", priv_nm)
        sleep_def = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "systemd" / "sleep.conf.d" / "60-kosmio-sleep-guard.conf").read_text(encoding="utf-8")
        self.assertIn("AllowSuspendThenHibernate=yes", sleep_def)

    def test_115_milestone_m4_struto_desktop_polish_cheatsheet_profile_cli_qt_flatpak(self) -> None:
        import xml.etree.ElementTree as ET

        # 1. Struto Emblem & 8 echte Strauß-Wallpapers
        st_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "struto.png"
        self.assertTrue(st_png.exists() and st_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "struto" / tone / f"kosmio-codename-struto-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Struto-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. #14 1-Tasten-Spickzettel (Super+F1) CLI, Suche, HTML-Export & COSMIC Hotkey
            cs_py = REPO_ROOT / "tools" / "kosmio-desktop" / "kosmio_cheatsheet.py"
            r_cs = subprocess.run([sys.executable, "-W", "error", str(cs_py), "search", "--query", "Explorer", "--json"], check=True, capture_output=True, text=True)
            cs_d = json.loads(r_cs.stdout)
            self.assertGreaterEqual(cs_d["entries_count"], 1)
            html_out = root / "cheatsheet.html"
            subprocess.run([sys.executable, "-W", "error", str(cs_py), "--export-html", str(html_out)], check=True, capture_output=True, text=True)
            self.assertIn("Super + F1", html_out.read_text(encoding="utf-8"))
            skel_keys = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "cosmic" / "com.system76.CosmicSettings.Shortcuts" / "v1" / "custom").read_text(encoding="utf-8")
            self.assertIn("kosmio-cheatsheet", skel_keys)

            # 3. #25 1-Klick Profil-Export & -Import (.kosmio-profile.tar.zst inkl. SHA-256 & Auto-Backup)
            src_home = root / "home_src"
            dst_home = root / "home_dst"
            (src_home / ".config" / "GirAncora").mkdir(parents=True)
            (src_home / ".config" / "GirAncora" / "GirAncora.xml").write_text("<GirAncora><Settings><Design>Glow</Design></Settings></GirAncora>\n", encoding="utf-8")
            (src_home / ".config" / "kosmio").mkdir(parents=True)
            (src_home / ".config" / "kosmio" / "active-theme.json").write_text('{"theme_id":"macos-x","mode":"dark"}\n', encoding="utf-8")
            (dst_home / ".config" / "GirAncora").mkdir(parents=True)
            (dst_home / ".config" / "GirAncora" / "GirAncora.xml").write_text("<GirAncora><Settings><Design>Old</Design></Settings></GirAncora>\n", encoding="utf-8")

            ps_py = REPO_ROOT / "tools" / "kosmio-backup" / "kosmio_profile_sync.py"
            arc_p = root / "backup.kosmio-profile.tar.zst"
            r_ex = subprocess.run([sys.executable, "-W", "error", str(ps_py), "export", "--home", str(src_home), "--output", str(arc_p), "--json"], check=True, capture_output=True, text=True)
            ex_d = json.loads(r_ex.stdout)
            self.assertEqual(ex_d["files_count"], 2)
            self.assertTrue(arc_p.exists())
            r_in = subprocess.run([sys.executable, "-W", "error", str(ps_py), "inspect", "--archive", str(arc_p), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(r_in.stdout)["integrity_ok"])
            r_im = subprocess.run([sys.executable, "-W", "error", str(ps_py), "import", "--archive", str(arc_p), "--home", str(dst_home), "--json"], check=True, capture_output=True, text=True)
            im_d = json.loads(r_im.stdout)
            self.assertEqual(im_d["restored_count"], 2)
            self.assertEqual(im_d["backed_up_count"], 1)
            self.assertIn("<Design>Glow</Design>", (dst_home / ".config" / "GirAncora" / "GirAncora.xml").read_text(encoding="utf-8"))

            # 4. #28 1-Wort-Terminal-Router (kosmio)
            cli_py = REPO_ROOT / "tools" / "kosmio-system" / "kosmio_cli.py"
            r_ls = subprocess.run([sys.executable, "-W", "error", str(cli_py), "--repo-root", str(REPO_ROOT), "list", "--json"], check=True, capture_output=True, text=True)
            self.assertGreaterEqual(json.loads(r_ls.stdout)["tools_count"], 240)
            r_dp = subprocess.run([sys.executable, "-W", "error", str(cli_py), "--repo-root", str(REPO_ROOT), "--dry-run", "--json", "heal", "--no-test-tone"], check=True, capture_output=True, text=True)
            dp_cmd = " ".join(json.loads(r_dp.stdout)["resolved_cmd"])
            self.assertIn("kosmio_mixer.py", dp_cmd)
            self.assertIn("heal", dp_cmd)
            r_zc = subprocess.run([sys.executable, "-W", "error", str(cli_py), "--repo-root", str(REPO_ROOT), "completion", "zsh"], check=True, capture_output=True, text=True)
            self.assertIn("#compdef kosmio", r_zc.stdout)

            # 5. #46 & #49 Qt5/Qt6 & Flatpak Theme-Sync in kosmio-theme
            th_py = REPO_ROOT / "tools" / "kosmio-theme" / "kosmio_theme.py"
            qt_home = root / "qt_home"
            r_qt = subprocess.run([sys.executable, "-W", "error", str(th_py), "--repo-root", str(REPO_ROOT), "sync-qt", "--theme", "macos-x", "--mode", "dark", "--home", str(qt_home), "--json"], check=True, capture_output=True, text=True)
            self.assertTrue(Path(json.loads(r_qt.stdout)["qt6ct_conf"]).exists())
            self.assertIn("QT_QPA_PLATFORMTHEME=qt6ct", (qt_home / ".config" / "environment.d" / "72-kosmio-qt-theme.conf").read_text(encoding="utf-8"))
            r_fp = subprocess.run([sys.executable, "-W", "error", str(th_py), "--repo-root", str(REPO_ROOT), "sync-flatpak", "--theme", "macos-x", "--mode", "dark", "--home", str(qt_home), "--json"], check=True, capture_output=True, text=True)
            ov_txt = Path(json.loads(r_fp.stdout)["override_file"]).read_text(encoding="utf-8")
            self.assertIn("sockets=wayland", ov_txt)
            self.assertIn("GTK_THEME=adw-gtk3-dark", ov_txt)
            self.assertIn("XCURSOR_THEME=Cosmic", ov_txt)

        # 6. #41 .zshrc, #42 MS-Metrics Fontconfig, #45 XDG-User-Dirs, #54 Touchpad-Defaults & ISO-Verdrahtung
        zshrc = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".zshrc").read_text(encoding="utf-8")
        self.assertIn("vcs_info", zshrc)
        self.assertIn("history-incremental-search-backward", zshrc)
        self.assertIn("_kosmio_complete", zshrc)
        fc_path = REPO_ROOT / "archiso" / "airootfs" / "etc" / "fonts" / "conf.d" / "65-kosmio-ms-metrics.conf"
        fc_txt = fc_path.read_text(encoding="utf-8")
        ET.fromstring(fc_txt)
        for fam in ("Calibri", "Carlito", "Cambria", "Caladea", "Liberation Sans"):
            self.assertIn(fam, fc_txt)
        self.assertIn("enabled=True", (REPO_ROOT / "archiso" / "airootfs" / "etc" / "xdg" / "user-dirs.conf").read_text(encoding="utf-8"))
        self.assertIn("xdg-user-dirs-update", (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8"))
        tp_txt = (REPO_ROOT / "archiso" / "airootfs" / "etc" / "skel" / ".config" / "cosmic" / "com.system76.CosmicComp" / "v1" / "input_touchpad").read_text(encoding="utf-8")
        self.assertIn("disable_while_typing: Some(true)", tp_txt)
        self.assertIn("enabled: true", tp_txt)
        build_sh = (REPO_ROOT / "docker" / "build-iso.sh").read_text(encoding="utf-8")
        prof_sh = (REPO_ROOT / "archiso" / "profiledef.sh").read_text(encoding="utf-8")
        for bname in ("kosmio", "kosmio-cheatsheet", "kosmio-profile-sync"):
            self.assertIn(f"/usr/local/bin/{bname}", build_sh)
            self.assertIn(f"/usr/local/bin/{bname}", prof_sh)

    def test_116_milestone_m5_kukolo_github_updates_preflight_whats_new_community_pages(self) -> None:
        # 1. Kukolo Emblem & 8 echte Kuckuck-Wallpapers
        ku_png = REPO_ROOT / "bootscreen" / "assets" / "animals" / "kukolo.png"
        self.assertTrue(ku_png.exists() and ku_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        for tone in ("color", "greyscale"):
            for res_tag in ("1920x1080", "3840x2160", "3440x1440", "5120x2160"):
                wp = REPO_ROOT / "wallpapers" / "codenames" / "kukolo" / tone / f"kosmio-codename-kukolo-{tone}-{res_tag}.jpg"
                self.assertTrue(wp.exists(), f"Fehlendes Kukolo-Wallpaper: {wp}")
                self.assertGreater(wp.stat().st_size, 10_000)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. #4 GirAncora & LuxoraView GitHub-Release-Updater
            sample_partner = root / "partner_releases.json"
            sample_partner.write_text(
                json.dumps({
                    "girancora": {
                        "tag_name": "v1.24.0",
                        "html_url": "https://github.com/itmkoeln/GirAncora-Releases/releases/tag/v1.24.0",
                        "assets": [{"name": "girancora-1.24.0-linux-x64.tar.gz", "browser_download_url": "https://example.invalid/girancora.tar.gz"}],
                    },
                    "luxoraview": {
                        "tag_name": "v1.34.0",
                        "html_url": "https://github.com/itmkoeln/LuxoraView-Linux/releases/tag/v1.34.0",
                        "assets": [{"name": "luxoraview-1.34.0-linux-x64.tar.gz", "browser_download_url": "https://example.invalid/luxoraview.tar.gz"}],
                    },
                }),
                encoding="utf-8",
            )
            st_py = REPO_ROOT / "tools" / "kosmio-store" / "kosmio_store.py"
            r_pa = subprocess.run(
                [sys.executable, "-W", "error", str(st_py), "update-partner-apps", "--check-only", "--sample-file", str(sample_partner), "--json"],
                check=True, capture_output=True, text=True,
            )
            pa_d = json.loads(r_pa.stdout)
            self.assertEqual(len(pa_d["apps"]), 2)
            self.assertEqual({a["latest_version"] for a in pa_d["apps"]}, {"1.24.0", "1.34.0"})

            # 3. #9 Kosmio GitHub-Release-Sync in kosmio-upgrade
            up_py = REPO_ROOT / "tools" / "kosmio-upgrade" / "kosmio_upgrade.py"
            gh_rel = root / "kosmio_latest.json"
            gh_rel.write_text(
                json.dumps({
                    "tag_name": "v2026.99.0",
                    "name": "Kosmio OS 2026.99.0",
                    "html_url": "https://github.com/itmkoeln/kosmio-os/releases/tag/v2026.99.0",
                    "assets": [
                        {"name": "kosmio-os-2026.99.0-sbom.spdx.json", "browser_download_url": "https://example.invalid/sbom.json"},
                        {"name": "SHA256SUMS.txt", "browser_download_url": "https://example.invalid/SHA256SUMS.txt"},
                    ],
                }),
                encoding="utf-8",
            )
            r_gh = subprocess.run(
                [sys.executable, "-W", "error", str(up_py), "--repo-root", str(REPO_ROOT), "check-github", "--sample-json", str(gh_rel), "--json"],
                check=True, capture_output=True, text=True,
            )
            gh_d = json.loads(r_gh.stdout)
            self.assertTrue(gh_d["update_available"])
            self.assertEqual(gh_d["upgrade_kind"], "milestone")
            self.assertIn("sbom.json", gh_d["sbom_url"])

            # 4. #30 Arch-News- & archlinux-keyring-Schutzbremse (preflight)
            rss_f = root / "arch_news.xml"
            rss_f.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<rss version="2.0"><channel><title>Arch Linux News</title>'
                '<item><title>linux-firmware >= 2026 requires manual intervention</title>'
                '<link>https://archlinux.org/news/test/</link><pubDate>Sat, 26 Dec 2026 10:00:00 +0000</pubDate>'
                '<description>Manual intervention required before pacman -Syu.</description></item>'
                '</channel></rss>',
                encoding="utf-8",
            )
            r_pf = subprocess.run(
                [sys.executable, "-W", "error", str(up_py), "--repo-root", str(REPO_ROOT), "preflight", "--news-file", str(rss_f), "--keyring-age-days", "45", "--json"],
                check=True, capture_output=True, text=True,
            )
            pf_d = json.loads(r_pf.stdout)
            self.assertFalse(pf_d["safe_to_proceed"])
            self.assertTrue(pf_d["keyring_refresh_recommended"])
            self.assertTrue(pf_d["arch_news"]["manual_intervention_detected"])

            # 5. #52 Kompakter 'Was ist neu?'-Dialog (kosmio-about --whats-new --if-upgraded)
            ab_py = REPO_ROOT / "tools" / "kosmio-about" / "kosmio_about.py"
            st_f = root / "last-seen-version.txt"
            st_f.write_text("2026.1.0\n", encoding="utf-8")
            r_wn1 = subprocess.run(
                [sys.executable, "-W", "error", str(ab_py), "--repo-root", str(REPO_ROOT), "--whats-new", "--if-upgraded", "--state-file", str(st_f), "--json"],
                check=True, capture_output=True, text=True,
            )
            wn1 = json.loads(r_wn1.stdout)
            self.assertTrue(wn1["shown"])
            self.assertTrue(wn1["upgraded_since_last_seen"])
            r_wn2 = subprocess.run(
                [sys.executable, "-W", "error", str(ab_py), "--repo-root", str(REPO_ROOT), "--whats-new", "--if-upgraded", "--state-file", str(st_f), "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertFalse(json.loads(r_wn2.stdout)["shown"])

        # 6. #12 Community Files, #48 ISO Step Summary & #20 GitHub Pages Landingpage
        for rel_p in (
            "CONTRIBUTING.md",
            "SECURITY.md",
            ".github/ISSUE_TEMPLATE/config.yml",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/hardware_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            ".github/workflows/pages.yml",
            "docs/index.html",
        ):
            self.assertTrue((REPO_ROOT / rel_p).exists(), f"Fehlende M5-Datei: {rel_p}")
        wf_iso = (REPO_ROOT / ".github" / "workflows" / "build-iso-mainline.yml").read_text(encoding="utf-8")
        self.assertIn("Top-15 größte Dateien", wf_iso)
        self.assertIn("GITHUB_STEP_SUMMARY", wf_iso)
        idx_html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Kosmio OS", idx_html)
        self.assertIn("Copyright &copy; 2026 Thomas Müller (itm)", idx_html)
        self.assertIn("--whats-new --if-upgraded", (REPO_ROOT / "tools" / "kosmio-containers" / "kosmio-firstlogin-init.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

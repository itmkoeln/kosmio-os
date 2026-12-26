#!/usr/bin/env python3
"""
Kosmio OS Surface Theme & Light/Dark Mode Switcher (kosmio-theme)

Bietet alle 11 OS-Stile (macOS/OS X, Classic Mac OS 9, Windows 98, 2000, XP, Vista, 7, 8, 10, 11
und Ubuntu) sowohl im **Light Mode** als auch im **Dark Mode** als echte
COSMIC-Desktop- & GTK4-Oberflächen-Themes inklusive passendem 4K/21:9-Wallpaper!
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

KOSMIO_DEFAULT_PALETTE: dict[str, dict[str, str]] = {
    "dark": {"bg": "#090E1A", "surface": "#0F172A", "panel": "#131B2E", "accent": "#00E5FF", "fg": "#EAF1FC"},
    "light": {"bg": "#EEF3FA", "surface": "#F8FAFC", "panel": "#E2E8F0", "accent": "#0284C7", "fg": "#0F172A"},
}

GIRANCORA_DESIGN_MAP: dict[str, dict[str, Any]] = {
    "kosmio-default": {"dark": "Glow", "light": "Windows11", "opacity": 92, "glow": True},
    "macos-x": {"dark": "Liquid", "light": "Aqua", "opacity": 74, "glow": False},
    "classic-macos": {"dark": "Platinum", "light": "Platinum", "opacity": 100, "glow": False},
    "windows-98": {"dark": "Win95", "light": "Win95", "opacity": 100, "glow": False},
    "windows-2000": {"dark": "Win2000", "light": "Win2000", "opacity": 100, "glow": False},
    "windows-xp": {"dark": "RoyaleNoir", "light": "Luna", "opacity": 100, "glow": False},
    "windows-vista": {"dark": "Aero", "light": "Aero", "opacity": 68, "glow": True},
    "windows-7": {"dark": "Aero", "light": "Aero", "opacity": 72, "glow": True},
    "windows-8": {"dark": "Flat", "light": "Flat", "opacity": 96, "glow": False},
    "windows-10": {"dark": "Standard", "light": "Standard", "opacity": 92, "glow": False},
    "windows-11": {"dark": "Windows11", "light": "Windows11", "opacity": 78, "glow": True},
    "ubuntu": {"dark": "Standard", "light": "Standard", "opacity": 92, "glow": True},
}


def hex_to_rgb_int(hex_color: str, fallback: int = 0x00E5FF) -> int:
    c = hex_color.strip().lstrip("#")
    if len(c) == 6:
        try:
            return int(c, 16)
        except ValueError:
            pass
    return fallback


def _build_default_girancora_xml(design: str, back_rgb: int, accent_rgb: int, opacity: int, glow: bool) -> str:
    glow_s = "true" if glow else "false"
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<GirAncora SavedBy="kosmio-theme">\n'
        "  <Settings>\n"
        "    <Language></Language>\n"
        "    <Shape>Circle</Shape>\n"
        "    <IconSize>56</IconSize>\n"
        "    <InnerRadius>120</InnerRadius>\n"
        "    <IconSpacing>18</IconSpacing>\n"
        "    <RingSpacing>22</RingSpacing>\n"
        f"    <Design>{design}</Design>\n"
        "    <SystemIcons>Auto</SystemIcons>\n"
        "    <Labels>Hover</Labels>\n"
        "    <Theme>Custom</Theme>\n"
        f"    <BackColorRgb>{back_rgb}</BackColorRgb>\n"
        f"    <AccentColorRgb>{accent_rgb}</AccentColorRgb>\n"
        f"    <BackOpacity>{opacity}</BackOpacity>\n"
        "    <CheckContrast>true</CheckContrast>\n"
        "    <ShowAtStartup>true</ShowAtStartup>\n"
        "    <Animations>true</Animations>\n"
        f"    <AnimateGlow>{glow_s}</AnimateGlow>\n"
        "  </Settings>\n"
        '  <Root Kind="Group" Name="Kosmio">\n'
        "    <Children>\n"
        '      <DockItem Kind="Shortcut" Name="Kosmio Control Center">\n'
        "        <Target>/usr/local/bin/kosmio-control</Target>\n"
        "        <IconPath>preferences-system</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="Shortcut" Name="Kosmio App Store">\n'
        "        <Target>/usr/local/bin/kosmio-store</Target>\n"
        "        <IconPath>system-software-install</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="Shortcut" Name="LuxoraView">\n'
        "        <Target>/usr/bin/luxoraview</Target>\n"
        "        <IconPath>io.luxoraview.LuxoraView</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="Shortcut" Name="Dateien">\n'
        "        <Target>cosmic-files</Target>\n"
        "        <IconPath>system-file-manager</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="Shortcut" Name="Terminal">\n'
        "        <Target>cosmic-term</Target>\n"
        "        <IconPath>utilities-terminal</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="Shortcut" Name="Kosmio Themes">\n'
        "        <Target>/usr/local/bin/kosmio-theme</Target>\n"
        "        <IconPath>preferences-desktop-theme</IconPath>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="System" Name="Aufgaben">\n'
        "        <Target>Helper.Tasks</Target>\n"
        "      </DockItem>\n"
        '      <DockItem Kind="System" Name="Notizen">\n'
        "        <Target>Helper.Notes</Target>\n"
        "      </DockItem>\n"
        "    </Children>\n"
        "  </Root>\n"
        "</GirAncora>\n"
    )


def _reload_running_girancora() -> bool:
    """Startet ein bereits laufendes GirAncora sanft neu, damit Theme-Wechsel sofort live sichtbar werden."""
    if os.name != "posix" or not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return False
    gir_bin = shutil.which("girancora") or ("/usr/bin/girancora" if Path("/usr/bin/girancora").exists() else None)
    if not gir_bin or not shutil.which("pgrep"):
        return False
    chk = subprocess.run(["pgrep", "-f", "GirAncora.Desktop"], capture_output=True, text=True, check=False)
    if chk.returncode != 0 or not chk.stdout.strip():
        return False
    if shutil.which("pkill"):
        subprocess.run(["pkill", "-TERM", "-f", "GirAncora.Desktop"], capture_output=True, check=False)
    subprocess.Popen([gir_bin], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def sync_firefox_and_luxoraview_theme(
    theme: dict[str, Any] | None,
    mode: str = "dark",
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Synchronisiert Firefox (Wayland/VA-API + Kosmio Akzent/Dark-Mode) & LuxoraView mit dem aktiven Kosmio-Theme."""
    target_home = home or Path.home()
    theme_id = theme["id"] if theme else "kosmio-default"
    pal = theme[mode] if theme else KOSMIO_DEFAULT_PALETTE.get(mode, KOSMIO_DEFAULT_PALETTE["dark"])
    is_dark = mode == "dark"

    ff_js_path = target_home / ".config" / "kosmio" / "firefox-kosmio-theme.js"
    lux_sync_path = target_home / ".config" / "LuxoraView" / "kosmio-theme-sync.json"

    user_js_body = (
        f"// Kosmio OS Firefox Surface Theme Sync: {theme_id} ({mode})\n"
        f'user_pref("ui.systemUsesDarkTheme", {1 if is_dark else 0});\n'
        f'user_pref("layout.css.prefers-color-scheme.content-override", {0 if is_dark else 1});\n'
        'user_pref("media.ffmpeg.vaapi.enabled", true);\n'
        'user_pref("gfx.webrender.all", true);\n'
        'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'
        'user_pref("widget.use-xdg-desktop-portal.file-picker", 1);\n'
    )
    user_chrome_css = (
        f"/* Kosmio OS Firefox Surface Accent: {theme_id} ({mode}) */\n"
        f":root {{ --kosmio-accent: {pal['accent']}; --kosmio-surface: {pal['surface']}; --kosmio-panel: {pal['panel']}; }}\n"
        ".tabbrowser-tab[selected='true'] .tab-background { border-top: 2px solid var(--kosmio-accent) !important; }\n"
        "#urlbar[focused='true'] > #urlbar-background { border-color: var(--kosmio-accent) !important; }\n"
    )
    lux_payload = {
        "source": "kosmio-theme",
        "theme_id": theme_id,
        "mode": mode,
        "is_dark": is_dark,
        "accent": pal["accent"],
        "surface": pal["surface"],
        "background": pal["bg"],
        "foreground": pal["fg"],
    }

    synced_profiles: list[str] = []
    if not dry_run:
        ff_js_path.parent.mkdir(parents=True, exist_ok=True)
        ff_js_path.write_text(user_js_body, encoding="utf-8", newline="\n")
        ff_root = target_home / ".mozilla" / "firefox"
        if ff_root.exists():
            for prof in sorted(ff_root.glob("*.default*")):
                if not prof.is_dir():
                    continue
                (prof / "user.js").write_text(user_js_body, encoding="utf-8", newline="\n")
                chrome_dir = prof / "chrome"
                chrome_dir.mkdir(parents=True, exist_ok=True)
                (chrome_dir / "userChrome.css").write_text(user_chrome_css, encoding="utf-8", newline="\n")
                synced_profiles.append(prof.name)
        lux_sync_path.parent.mkdir(parents=True, exist_ok=True)
        lux_sync_path.write_text(json.dumps(lux_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    return {
        "theme_id": theme_id,
        "mode": mode,
        "firefox_template": str(ff_js_path),
        "firefox_profiles_synced": synced_profiles,
        "luxoraview_sync": str(lux_sync_path),
    }


def _qt_argb(hex_color: str, alpha: str = "ff") -> str:
    c = hex_color.strip().lstrip("#").lower()
    if len(c) != 6:
        c = "00e5ff"
    return f"#{alpha}{c}"


def sync_qt_theme(
    theme: dict[str, Any] | None,
    mode: str = "dark",
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Synchronisiert Qt5 & Qt6 (qt5ct / qt6ct) Dark/Light-Farbpalette, Akzentfarbe & Umgebungsvariablen."""
    target_home = home or Path.home()
    theme_id = theme["id"] if theme else "kosmio-default"
    pal = theme[mode] if theme else KOSMIO_DEFAULT_PALETTE.get(mode, KOSMIO_DEFAULT_PALETTE["dark"])
    is_dark = mode == "dark"

    fg = _qt_argb(pal["fg"])
    bg = _qt_argb(pal["bg"])
    surf = _qt_argb(pal["surface"])
    panel = _qt_argb(pal["panel"])
    acc = _qt_argb(pal["accent"])
    acc_txt = "#ff06101a" if is_dark else "#ffffffff"
    dim_fg = _qt_argb(pal["fg"], "88")
    # 20 Qt QPalette ColorRoles (WindowText..PlaceholderText)
    active_20 = ", ".join([
        fg, panel, surf, surf, bg, panel, fg, fg, fg, surf, bg, bg, acc, acc_txt, acc, acc, panel, surf, fg, dim_fg
    ])
    disabled_20 = ", ".join([
        dim_fg, panel, surf, surf, bg, panel, dim_fg, dim_fg, dim_fg, surf, bg, bg, panel, dim_fg, acc, acc, panel, surf, dim_fg, dim_fg
    ])
    scheme_txt = (
        f"# Kosmio OS Qt5/Qt6 Surface Theme: {theme_id} ({mode})\n"
        "[ColorScheme]\n"
        f"active_colors={active_20}\n"
        f"inactive_colors={active_20}\n"
        f"disabled_colors={disabled_20}\n"
    )

    written: list[str] = []
    icon_theme = "Papirus-Dark" if is_dark else "Papirus-Light"
    for ver in ("qt5ct", "qt6ct"):
        base = target_home / ".config" / ver
        col_file = base / "colors" / "kosmio-active.conf"
        cfg_file = base / f"{ver}.conf"
        cfg_txt = (
            "[Appearance]\n"
            f"color_scheme_path={col_file.as_posix()}\n"
            "custom_palette=true\n"
            f"icon_theme={icon_theme}\n"
            "standard_dialogs=xdgdesktopportal\n"
            "style=Fusion\n"
        )
        if not dry_run:
            col_file.parent.mkdir(parents=True, exist_ok=True)
            col_file.write_text(scheme_txt, encoding="utf-8", newline="\n")
            cfg_file.write_text(cfg_txt, encoding="utf-8", newline="\n")
        written.extend([str(col_file), str(cfg_file)])

    env_file = target_home / ".config" / "environment.d" / "72-kosmio-qt-theme.conf"
    env_txt = (
        "# Kosmio OS Qt5/Qt6 Theme Integration\n"
        "QT_QPA_PLATFORMTHEME=qt6ct\n"
        "QT_STYLE_OVERRIDE=Fusion\n"
    )
    if not dry_run:
        env_file.parent.mkdir(parents=True, exist_ok=True)
        env_file.write_text(env_txt, encoding="utf-8", newline="\n")
    written.append(str(env_file))

    return {
        "theme_id": theme_id,
        "mode": mode,
        "accent": pal["accent"],
        "qt6ct_conf": str(target_home / ".config" / "qt6ct" / "qt6ct.conf"),
        "qt5ct_conf": str(target_home / ".config" / "qt5ct" / "qt5ct.conf"),
        "env_conf": str(env_file),
        "written": written,
    }


def sync_flatpak_theme(
    theme: dict[str, Any] | None,
    mode: str = "dark",
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Synchronisiert GTK/Qt-Theme, Cursor & Wayland für alle Benutzer-Flatpaks (overrides/global & flatpak override)."""
    target_home = home or Path.home()
    theme_id = theme["id"] if theme else "kosmio-default"
    is_dark = mode == "dark"
    gtk_theme = "adw-gtk3-dark" if is_dark else "adw-gtk3"
    override_file = target_home / ".local" / "share" / "flatpak" / "overrides" / "global"
    override_txt = (
        f"# Kosmio OS Flatpak Theme-, Cursor- & Wayland-Sync ({theme_id} / {mode})\n"
        "[Context]\n"
        "sockets=wayland;fallback-x11;\n"
        "filesystems=xdg-config/gtk-3.0:ro;xdg-config/gtk-4.0:ro;xdg-config/qt5ct:ro;xdg-config/qt6ct:ro;~/.icons:ro;\n\n"
        "[Environment]\n"
        f"GTK_THEME={gtk_theme}\n"
        "QT_QPA_PLATFORMTHEME=qt6ct\n"
        "XCURSOR_THEME=Cosmic\n"
        "ELECTRON_OZONE_PLATFORM_HINT=auto\n"
    )
    cli_cmd = [
        "flatpak",
        "override",
        "--user",
        "--socket=wayland",
        "--filesystem=xdg-config/gtk-3.0:ro",
        "--filesystem=xdg-config/gtk-4.0:ro",
        "--filesystem=xdg-config/qt5ct:ro",
        "--filesystem=xdg-config/qt6ct:ro",
        "--filesystem=~/.icons:ro",
        f"--env=GTK_THEME={gtk_theme}",
        "--env=QT_QPA_PLATFORMTHEME=qt6ct",
        "--env=XCURSOR_THEME=Cosmic",
    ]
    cli_ran = False
    if not dry_run:
        override_file.parent.mkdir(parents=True, exist_ok=True)
        override_file.write_text(override_txt, encoding="utf-8", newline="\n")
        if home is None and shutil.which("flatpak"):
            subprocess.run(cli_cmd, capture_output=True, check=False)
            cli_ran = True
    return {
        "theme_id": theme_id,
        "mode": mode,
        "gtk_theme": gtk_theme,
        "override_file": str(override_file),
        "flatpak_cli_applied": cli_ran,
        "cmd": cli_cmd,
    }


def sync_girancora_theme(
    theme: dict[str, Any] | None,
    mode: str = "dark",
    home: Path | None = None,
    dry_run: bool = False,
    reload_running: bool = True,
) -> dict[str, Any]:
    """Gleicht GirAncora (GirAncora.xml) optisch an die aktive Kosmio OS Oberfläche an."""
    theme_id = theme["id"] if theme else "kosmio-default"
    pal = theme[mode] if theme else KOSMIO_DEFAULT_PALETTE.get(mode, KOSMIO_DEFAULT_PALETTE["dark"])
    spec = GIRANCORA_DESIGN_MAP.get(theme_id, GIRANCORA_DESIGN_MAP["kosmio-default"])
    design = str(spec["dark"] if mode == "dark" else spec["light"])
    opacity = int(spec["opacity"])
    glow = bool(spec["glow"])
    back_rgb = hex_to_rgb_int(pal.get("surface", "#0F172A"), 0x0F172A)
    accent_rgb = hex_to_rgb_int(pal.get("accent", "#00E5FF"), 0x00E5FF)

    if home is not None:
        cfg_dir = home / ".config" / "GirAncora"
    elif os.environ.get("XDG_CONFIG_HOME"):
        cfg_dir = Path(os.environ["XDG_CONFIG_HOME"]) / "GirAncora"
    else:
        cfg_dir = Path.home() / ".config" / "GirAncora"
    xml_path = cfg_dir / "GirAncora.xml"

    info = {
        "theme_id": theme_id,
        "mode": mode,
        "design": design,
        "theme_mode": "Custom",
        "back_color_hex": pal.get("surface", "#0F172A"),
        "back_color_rgb": back_rgb,
        "accent_color_hex": pal.get("accent", "#00E5FF"),
        "accent_color_rgb": accent_rgb,
        "back_opacity": opacity,
        "animate_glow": glow,
        "config_path": str(xml_path),
    }
    if dry_run:
        return info

    cfg_dir.mkdir(parents=True, exist_ok=True)
    if xml_path.exists():
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            settings = root.find("Settings")
            if settings is None:
                settings = ET.SubElement(root, "Settings")
            updates = {
                "Design": design,
                "Theme": "Custom",
                "BackColorRgb": str(back_rgb),
                "AccentColorRgb": str(accent_rgb),
                "BackOpacity": str(opacity),
                "CheckContrast": "true",
                "AnimateGlow": "true" if glow else "false",
            }
            for tag, val in updates.items():
                el = settings.find(tag)
                if el is None:
                    el = ET.SubElement(settings, tag)
                el.text = val
            root.set("SavedBy", "kosmio-theme")
            ET.indent(tree, space="  ")
            tmp_path = xml_path.with_suffix(".xml.tmp")
            tree.write(tmp_path, encoding="utf-8", xml_declaration=True)
            os.replace(tmp_path, xml_path)
            info["reloaded"] = _reload_running_girancora() if (reload_running and home is None) else False
            return info
        except ET.ParseError:
            pass

    tmp_path = xml_path.with_suffix(".xml.tmp")
    tmp_path.write_text(_build_default_girancora_xml(design, back_rgb, accent_rgb, opacity, glow), encoding="utf-8", newline="\n")
    os.replace(tmp_path, xml_path)
    info["reloaded"] = _reload_running_girancora() if (reload_running and home is None) else False
    return info


def resolve_dirs(repo_root: Path | None) -> tuple[Path, Path]:
    if repo_root:
        return (repo_root / "tools" / "kosmio-theme" / "themes_catalog.json", repo_root / "wallpapers" / "themes")
    sys_cat = Path("/usr/share/kosmio/themes/themes_catalog.json")
    sys_wp = Path("/usr/share/backgrounds/kosmio/themes")
    if sys_cat.exists():
        return (sys_cat, sys_wp)
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "tools" / "kosmio-theme" / "themes_catalog.json").exists():
            return (parent / "tools" / "kosmio-theme" / "themes_catalog.json", parent / "wallpapers" / "themes")
    return (sys_cat, sys_wp)


def hex_to_unit_rgb(hex_color: str) -> tuple[float, float, float]:
    c = hex_color.strip().lstrip("#")
    if len(c) != 6:
        return (0.0, 0.9, 1.0)
    return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)


def hex_to_rgba_str(hex_color: str) -> str:
    c = hex_color.strip().lstrip("#").upper()
    if len(c) == 6:
        return f"#{c}FF"
    if len(c) == 8:
        return f"#{c}"
    return "#00E5FFFF"


def panel_layout_for_theme(theme_id: str, corner_radius: int) -> dict[str, Any]:
    """Ordnet jedem OS-Stil das authentische COSMIC Panel-/Taskleisten-Layout zu."""
    if theme_id == "macos-x":
        return {"entries": ["Panel", "Dock"], "panel_anchor": "Top", "panel_expand": True, "panel_radius": 0, "dock_anchor": "Bottom", "dock_expand": False, "frosted": True}
    if theme_id == "classic-macos":
        return {"entries": ["Panel"], "panel_anchor": "Top", "panel_expand": True, "panel_radius": 0, "dock_anchor": None, "dock_expand": False, "frosted": False}
    if theme_id == "ubuntu":
        return {"entries": ["Panel", "Dock"], "panel_anchor": "Top", "panel_expand": True, "panel_radius": 0, "dock_anchor": "Left", "dock_expand": True, "frosted": False}
    # Alle Windows-Stile (98, 2000, XP, Vista, 7, 8, 10, 11): Klassische Taskleiste unten, kein separates Dock
    frosted = theme_id in ("windows-vista", "windows-7", "windows-11")
    panel_rad = 12 if theme_id == "windows-11" else (6 if theme_id in ("windows-vista", "windows-7") else 0)
    return {"entries": ["Panel"], "panel_anchor": "Bottom", "panel_expand": True, "panel_radius": panel_rad, "dock_anchor": None, "dock_expand": False, "frosted": frosted}


def _update_gtk_settings_ini(ini_path: Path, is_dark: bool) -> None:
    lines = ini_path.read_text(encoding="utf-8").splitlines() if ini_path.exists() else ["[Settings]"]
    if not any(ln.strip().lower() == "[settings]" for ln in lines):
        lines.insert(0, "[Settings]")
    key = "gtk-application-prefer-dark-theme"
    val = "1" if is_dark else "0"
    replaced = False
    new_lines: list[str] = []
    for ln in lines:
        if ln.strip().startswith(f"{key}=") or ln.strip().startswith(f"{key} ="):
            new_lines.append(f"{key}={val}")
            replaced = True
        else:
            new_lines.append(ln)
    if not replaced:
        new_lines.append(f"{key}={val}")
    ini_path.parent.mkdir(parents=True, exist_ok=True)
    ini_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _ensure_gtk_css_import(gtk_dir: Path, css_content: str) -> None:
    gtk_dir.mkdir(parents=True, exist_ok=True)
    (gtk_dir / "kosmio-theme.css").write_text(css_content, encoding="utf-8")
    gtk_css = gtk_dir / "gtk.css"
    import_line = '@import url("kosmio-theme.css");'
    existing_css = gtk_css.read_text(encoding="utf-8") if gtk_css.exists() else ""
    if import_line not in existing_css:
        prefix = (existing_css.rstrip() + "\n") if existing_css.strip() else ""
        gtk_css.write_text(prefix + import_line + "\n", encoding="utf-8")


def _format_cosmic_bg_ron(output_name: str, wp_file: Path) -> str:
    return (
        "(\n"
        f'    output: "{output_name}",\n'
        f'    source: Path("{wp_file.as_posix()}"),\n'
        "    filter_by_theme: false,\n"
        "    rotation_frequency: 300,\n"
        "    filter_method: Lanczos,\n"
        "    scaling_mode: Zoom,\n"
        "    sampling_method: Alphanumeric,\n"
        ")\n"
    )


def pick_resolution_tag(res_override: str | None) -> str:
    w, h = 3840, 2160
    if res_override:
        m = re.match(r"^(\d{3,4})x(\d{3,4})$", res_override.strip())
        if m:
            w, h = int(m.group(1)), int(m.group(2))
    elif shutil.which("cosmic-randr"):
        proc = subprocess.run(["cosmic-randr", "list"], capture_output=True, text=True, check=False)
        m = re.search(r"(\d{3,4})x(\d{3,4})", proc.stdout)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
    return "3440x1440" if (w / max(1, h)) >= 2.1 else "3840x2160"


def apply_surface_theme(
    theme: dict[str, Any],
    mode: str,
    wp_themes_dir: Path,
    res_override: str | None = None,
    dry_run: bool = False,
) -> dict[str, str]:
    is_dark = mode == "dark"
    pal = theme[mode]
    res_tag = pick_resolution_tag(res_override)
    wp_file = wp_themes_dir / theme["id"] / mode / f"kosmio-{theme['id']}-{mode}-{res_tag}.jpg"
    if not wp_file.exists():
        alt_res = "3840x2160" if res_tag != "3840x2160" else "3440x1440"
        candidates = [
            wp_themes_dir / theme["id"] / mode / f"kosmio-{theme['id']}-{mode}-{alt_res}.jpg",
            Path("/usr/share/backgrounds/cosmic") / f"kosmio-{theme['id']}-{mode}-{res_tag}.jpg",
            Path("/usr/share/backgrounds/cosmic") / f"kosmio-{theme['id']}-{mode}-{alt_res}.jpg",
        ]
        for cand in candidates:
            if cand.exists():
                wp_file = cand
                break

    acc_r, acc_g, acc_b = hex_to_unit_rgb(pal["accent"])
    bg_r, bg_g, bg_b = hex_to_unit_rgb(pal["bg"])
    sf_r, sf_g, sf_b = hex_to_unit_rgb(pal["surface"])
    rad = int(theme.get("corner_radius", 8))
    layout = panel_layout_for_theme(theme["id"], rad)

    home = Path.home()
    cosmic_base = home / ".config" / "cosmic"
    theme_bucket = "com.system76.CosmicTheme.Dark" if is_dark else "com.system76.CosmicTheme.Light"
    builder_bucket = f"{theme_bucket}.Builder"

    corner_radii_ron = (
        "(\n"
        "    radius_0: (0.0, 0.0, 0.0, 0.0),\n"
        f"    radius_xs: ({max(0, rad // 3)}.0, {max(0, rad // 3)}.0, {max(0, rad // 3)}.0, {max(0, rad // 3)}.0),\n"
        f"    radius_s: ({max(0, rad // 2)}.0, {max(0, rad // 2)}.0, {max(0, rad // 2)}.0, {max(0, rad // 2)}.0),\n"
        f"    radius_m: ({rad}.0, {rad}.0, {rad}.0, {rad}.0),\n"
        f"    radius_l: ({rad + 4}.0, {rad + 4}.0, {rad + 4}.0, {rad + 4}.0),\n"
        f"    radius_xl: ({rad + 8}.0, {rad + 8}.0, {rad + 8}.0, {rad + 8}.0),\n"
        ")\n"
    )
    frosted_ron = "true\n" if layout["frosted"] else "false\n"
    entries_ron = "[\n" + "".join(f'    "{e}",\n' for e in layout["entries"]) + "]\n"

    files_to_write: dict[Path, str] = {
        # 1. COSMIC Theme Builder v1 & v2 ZUERST schreiben, bevor Mode/is_dark den Reload triggert!
        cosmic_base / builder_bucket / "v1" / "accent": (
            f"Some((\n    red: {acc_r:.6f},\n    green: {acc_g:.6f},\n    blue: {acc_b:.6f},\n))\n"
        ),
        cosmic_base / builder_bucket / "v1" / "bg_color": (
            f"Some((\n    red: {bg_r:.6f},\n    green: {bg_g:.6f},\n    blue: {bg_b:.6f},\n    alpha: 1.0,\n))\n"
        ),
        cosmic_base / builder_bucket / "v1" / "primary_container_bg": (
            f"Some((\n    red: {sf_r:.6f},\n    green: {sf_g:.6f},\n    blue: {sf_b:.6f},\n    alpha: 1.0,\n))\n"
        ),
        cosmic_base / builder_bucket / "v1" / "corner_radii": corner_radii_ron,
        cosmic_base / builder_bucket / "v1" / "is_frosted": frosted_ron,
        cosmic_base / builder_bucket / "v2" / "accent": f'Some("{hex_to_rgba_str(pal["accent"])}")\n',
        cosmic_base / builder_bucket / "v2" / "bg_color": f'Some("{hex_to_rgba_str(pal["bg"])}")\n',
        cosmic_base / builder_bucket / "v2" / "primary_container_bg": f'Some("{hex_to_rgba_str(pal["surface"])}")\n',
        # 2. Kompilierte COSMIC Theme-Tokens (nur typsichere Felder)
        cosmic_base / theme_bucket / "v1" / "is_dark": "true\n" if is_dark else "false\n",
        cosmic_base / theme_bucket / "v1" / "corner_radii": corner_radii_ron,
        cosmic_base / theme_bucket / "v1" / "is_frosted": frosted_ron,
        cosmic_base / theme_bucket / "v1" / "window_hint": (
            f"Some((\n    red: {acc_r:.6f},\n    green: {acc_g:.6f},\n    blue: {acc_b:.6f},\n))\n"
        ),
        # 3. COSMIC Light/Dark-Modus als Trigger DANACH schreiben
        cosmic_base / "com.system76.CosmicTheme.Mode" / "v1" / "auto_switch": "false\n",
        cosmic_base / "com.system76.CosmicTheme.Mode" / "v1" / "is_dark": "true\n" if is_dark else "false\n",
        # 4. COSMIC Background: all + backgrounds ZUERST, same-on-all=true ZULETZT als Reload-Trigger
        cosmic_base / "com.system76.CosmicBackground" / "v1" / "all": _format_cosmic_bg_ron("all", wp_file),
        cosmic_base / "com.system76.CosmicBackground" / "v1" / "backgrounds": "[]\n",
        cosmic_base / "com.system76.CosmicBackground" / "v1" / "same-on-all": "true\n",
        # 5. COSMIC Panel & Dock: Anchor/Radius ZUERST, entries ZULETZT als Reload-Trigger!
        cosmic_base / "com.system76.CosmicPanel.Panel" / "v1" / "anchor": f"{layout['panel_anchor']}\n",
        cosmic_base / "com.system76.CosmicPanel.Panel" / "v1" / "expand_to_edges": "true\n" if layout["panel_expand"] else "false\n",
        cosmic_base / "com.system76.CosmicPanel.Panel" / "v1" / "border_radius": f"{layout['panel_radius']}\n",
    }
    if layout["dock_anchor"]:
        files_to_write[cosmic_base / "com.system76.CosmicPanel.Dock" / "v1" / "anchor"] = f"{layout['dock_anchor']}\n"
        files_to_write[cosmic_base / "com.system76.CosmicPanel.Dock" / "v1" / "expand_to_edges"] = (
            "true\n" if layout["dock_expand"] else "false\n"
        )
    files_to_write[cosmic_base / "com.system76.CosmicPanel" / "v1" / "entries"] = entries_ron
    # 6. Persistenter Kosmio-Theme-Status
    files_to_write[home / ".config" / "kosmio" / "active-theme.json"] = (
        json.dumps(
            {
                "theme_id": theme["id"],
                "theme_name": theme["name"],
                "mode": mode,
                "layout": theme["layout"],
                "panel_anchor": layout["panel_anchor"],
                "panel_entries": layout["entries"],
                "corner_radius": rad,
                "palette": pal,
                "wallpaper": str(wp_file),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )

    gtk_css_body = (
        f"/* Kosmio OS Surface Theme: {theme['name']} ({mode}) */\n"
        f"@define-color accent_bg_color {pal['accent']};\n"
        f"@define-color accent_color {pal['accent']};\n"
        f"@define-color window_bg_color {pal['bg']};\n"
        f"@define-color window_fg_color {pal['fg']};\n"
        f"@define-color view_bg_color {pal['surface']};\n"
        f"@define-color view_fg_color {pal['fg']};\n"
        f"@define-color headerbar_bg_color {pal['panel']};\n"
        f"@define-color headerbar_fg_color {pal['fg']};\n"
        f"@define-color card_bg_color {pal['surface']};\n"
        f"window {{ border-radius: {rad}px; }}\n"
    )

    if dry_run:
        print(f"[DRY-RUN] Theme '{theme['name']}' ({mode.upper()}, Ecken: {rad}px, Akzent: {pal['accent']})")
        print(f"          Layout:    {theme['layout']} (Panel: {layout['panel_anchor']}, Entries: {', '.join(layout['entries'])})")
        print(f"          Wallpaper: {wp_file}")
        return {"theme": theme["id"], "mode": mode, "wallpaper": str(wp_file)}

    # Eventuelle kaputte Alt-Datei v1/accent aus früheren Versionen entfernen, damit libcosmic sauber neu parst
    stale_accent = cosmic_base / theme_bucket / "v1" / "accent"
    if stale_accent.exists():
        try:
            old_txt = stale_accent.read_text(encoding="utf-8")
            if "base:" not in old_txt:
                stale_accent.unlink()
        except OSError:
            pass

    for path, content in files_to_write.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # Vorhandene Per-Output-Wallpaper-Dateien (z. B. output.Virtual-1) ebenfalls aktualisieren
    bg_dir = cosmic_base / "com.system76.CosmicBackground" / "v1"
    if bg_dir.exists():
        for out_file in bg_dir.glob("output.*"):
            out_name = out_file.name.removeprefix("output.")
            try:
                out_file.write_text(_format_cosmic_bg_ron(out_name, wp_file), encoding="utf-8")
            except OSError:
                pass

    # GTK4 & GTK3 Theme-CSS + Light/Dark settings.ini synchronisieren
    _ensure_gtk_css_import(home / ".config" / "gtk-4.0", gtk_css_body)
    _ensure_gtk_css_import(home / ".config" / "gtk-3.0", gtk_css_body)
    _update_gtk_settings_ini(home / ".config" / "gtk-4.0" / "settings.ini", is_dark)
    _update_gtk_settings_ini(home / ".config" / "gtk-3.0" / "settings.ini", is_dark)

    # GirAncora, Firefox, LuxoraView, Qt5/Qt6 & Flatpaks visuell an die aktive Kosmio OS Oberfläche angleichen
    gir_res = sync_girancora_theme(theme, mode, home=home, dry_run=False, reload_running=(home == Path.home()))
    ff_lux_res = sync_firefox_and_luxoraview_theme(theme, mode, home=home, dry_run=False)
    qt_res = sync_qt_theme(theme, mode, home=home, dry_run=False)
    fp_res = sync_flatpak_theme(theme, mode, home=home, dry_run=False)

    # XDG Desktop Portal / GNOME / Electron / Vivaldi Light/Dark-Signal setzen
    if shutil.which("gsettings"):
        scheme = "prefer-dark" if is_dark else "default"
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", scheme],
            capture_output=True,
            check=False,
        )

    print(
        f"[Theme] Angewendet: {theme['name']} ({mode.upper()}) • Panel: {layout['panel_anchor']} • "
        f"Akzent {pal['accent']} • GirAncora: {gir_res['design']} • Qt5/6 & Flatpak: OK • Wallpaper {wp_file.name}"
    )
    return {
        "theme": theme["id"],
        "mode": mode,
        "wallpaper": str(wp_file),
        "girancora": gir_res["design"],
        "firefox_luxoraview": ff_lux_res["luxoraview_sync"],
        "qt6ct": qt_res["qt6ct_conf"],
        "flatpak": fp_res["override_file"],
    }


def export_html_preview(catalog: dict[str, Any], out_path: Path) -> int:
    themes_json = json.dumps(catalog["themes"], ensure_ascii=False)
    doc = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Kosmio OS — Oberflächen-Themes &amp; Light/Dark-Hintergründe</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#090e1a; color:#eaf1fc; padding:2rem; transition:.25s; }}
  body.light-ui {{ background:#eef3fa; color:#131b29; }}
  .wrap {{ max-width:1320px; margin:0 auto; }}
  .bar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem; margin-bottom:1.6rem; }}
  h1 {{ margin:0; background:linear-gradient(90deg,#00E5FF,#7C4DFF); -webkit-background-clip:text; color:transparent; }}
  .controls {{ display:flex; gap:.6rem; flex-wrap:wrap; }}
  button {{ padding:.6rem 1.15rem; border-radius:10px; border:1px solid #2b3f63; background:#121c30; color:#d7e5fb; cursor:pointer; font-weight:600; }}
  button.active {{ background:linear-gradient(90deg,#00E5FF,#7C4DFF); color:#04101a; border-color:transparent; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(390px,1fr)); gap:1.35rem; }}
  .card {{ border-radius:16px; overflow:hidden; border:1px solid rgba(120,150,200,.25); transition:.2s; }}
  .card:hover {{ transform:translateY(-3px); }}
  .card img {{ width:100%; aspect-ratio:16/9; object-fit:cover; display:block; }}
  .card.ultra img {{ aspect-ratio:21/9; }}
  .mock-bar {{ height:26px; display:flex; align-items:center; justify-content:space-between; padding:0 .8rem; font-size:.73rem; font-weight:600; }}
  .meta {{ padding:1rem 1.15rem; }}
  .swatches {{ display:flex; gap:6px; margin:.5rem 0; }}
  .sw {{ width:22px; height:22px; border-radius:6px; border:1px solid rgba(128,128,128,.4); }}
</style>
</head>
<body>
<div class="wrap">
  <div class="bar">
    <div>
      <h1>Kosmio OS — {len(catalog['themes'])} Oberflächen-Themes (Light &amp; Dark Mode)</h1>
      <p style="margin:.3rem 0 0;opacity:.78">macOS/OS X • Classic Mac OS 9 (Platinum) • Windows 98, 2000, XP, Vista, 7, 8, 10, 11 • Ubuntu — inkl. 4K &amp; 21:9 Hintergründen • Copyright &copy; 2026 Thomas Müller (itm)</p>
    </div>
    <div class="controls">
      <button id="btnDark" class="active" onclick="setMode('dark')">Dark Mode</button>
      <button id="btnLight" onclick="setMode('light')">Light Mode</button>
      <button id="btn169" class="active" onclick="setAspect('3840x2160')">16:9 4K (3840×2160)</button>
      <button id="btn219" onclick="setAspect('3440x1440')">21:9 Ultrawide (3440×1440)</button>
    </div>
  </div>
  <div class="grid" id="grid"></div>
</div>
<script>
const themes = {themes_json};
let mode = 'dark';
let res = '3840x2160';
function setMode(m) {{
  mode = m;
  document.body.classList.toggle('light-ui', m === 'light');
  document.getElementById('btnDark').classList.toggle('active', m === 'dark');
  document.getElementById('btnLight').classList.toggle('active', m === 'light');
  render();
}}
function setAspect(r) {{
  res = r;
  document.getElementById('btn169').classList.toggle('active', r === '3840x2160');
  document.getElementById('btn219').classList.toggle('active', r === '3440x1440');
  render();
}}
function render() {{
  const ultra = res === '3440x1440';
  document.getElementById('grid').innerHTML = themes.map(t => {{
    const p = t[mode];
    const img = `../wallpapers/themes/${{t.id}}/${{mode}}/kosmio-${{t.id}}-${{mode}}-${{res}}.jpg`;
    return `
      <div class="card ${{ultra ? 'ultra' : ''}}" style="background:${{p.surface}};color:${{p.fg}};border-radius:${{Math.max(4, t.corner_radius)}}px">
        <img src="${{img}}" alt="${{t.name}} ${{mode}}">
        <div class="mock-bar" style="background:${{p.panel}};color:${{p.fg}}">
          <span>${{t.name}} (${{mode.toUpperCase()}})</span>
          <span style="color:${{p.accent}}">● Ecken: ${{t.corner_radius}}px</span>
        </div>
        <div class="meta">
          <strong style="font-size:1.05rem">${{t.name}}</strong>
          <div style="font-size:.82rem;opacity:.8;margin-top:2px">${{t.layout}}</div>
          <div class="swatches">
            <span class="sw" title="Hintergrund" style="background:${{p.bg}}"></span>
            <span class="sw" title="Fläche" style="background:${{p.surface}}"></span>
            <span class="sw" title="Akzent" style="background:${{p.accent}}"></span>
          </div>
          <code style="font-size:.76rem;opacity:.85">kosmio-theme apply ${{t.id}} --mode ${{mode}}</code>
        </div>
      </div>
    `;
  }}).join('');
}}
render();
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    print(f"[Theme-UI] Interaktive Theme- & Wallpaper-Vorschau erstellt: {out_path}")
    return 0


def run_gtk4_gui(catalog: dict[str, Any], wp_themes_dir: Path) -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioThemeApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Themes")
            self.mode = "dark"

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Oberflächen-Themes (Light & Dark)")
            win.set_default_size(860, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Oberflächen-Themes", subtitle="Light & Dark Mode • COSMIC & GTK4"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(20)
            box.set_margin_end(20)

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            lbl = Gtk.Label(label="Oberflächen-Theme & Modus wählen", xalign=0)
            lbl.add_css_class("title-2")
            lbl.set_hexpand(True)
            sw_dark = Gtk.Switch(active=True)
            sw_lbl = Gtk.Label(label="Dark Mode")

            def on_mode_toggled(sw: Any, _pspec: Any) -> None:
                self.mode = "dark" if sw.get_active() else "light"
                sw_lbl.set_label("Dark Mode" if self.mode == "dark" else "Light Mode")

            sw_dark.connect("notify::active", on_mode_toggled)
            top.append(lbl)
            top.append(sw_lbl)
            top.append(sw_dark)
            box.append(top)

            self.status_lbl = Gtk.Label(label="Wähle ein Theme aus, um COSMIC-Palette, Eckenradius & 4K/21:9-Hintergrund umzuschalten.", xalign=0)
            self.status_lbl.add_css_class("dim-label")
            box.append(self.status_lbl)

            grp = Adw.PreferencesGroup(title=html.escape("Verfügbare OS-Oberflächen-Themes (Light & Dark)", quote=False))
            for t in catalog["themes"]:
                row = Adw.ActionRow(
                    title=html.escape(str(t["name"]), quote=False),
                    subtitle=html.escape(f"{t['layout']} • Eckenradius: {t['corner_radius']}px", quote=False),
                )
                btn = Gtk.Button(label="Anwenden")
                btn.set_valign(Gtk.Align.CENTER)
                btn.connect("clicked", lambda _b, th=t: self._apply(th))
                row.add_suffix(btn)
                grp.add(row)

            sc = Gtk.ScrolledWindow()
            sc.set_vexpand(True)
            sc.set_child(grp)
            box.append(sc)

            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _apply(self, theme: dict[str, Any]) -> None:
            res = apply_surface_theme(theme, self.mode, wp_themes_dir)
            try:
                from gi.repository import Gdk  # type: ignore

                sm = Adw.StyleManager.get_default()
                sm.set_color_scheme(
                    Adw.ColorScheme.FORCE_DARK if self.mode == "dark" else Adw.ColorScheme.FORCE_LIGHT
                )
                css_file = Path.home() / ".config" / "gtk-4.0" / "kosmio-theme.css"
                if css_file.exists():
                    prov = Gtk.CssProvider()
                    prov.load_from_path(str(css_file))
                    disp = Gdk.Display.get_default()
                    if disp is not None:
                        Gtk.StyleContext.add_provider_for_display(disp, prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            except Exception:
                pass
            self.status_lbl.set_label(
                f"Aktiviert: {theme['name']} ({self.mode.upper()}) — Panel, Farben & Wallpaper ({Path(res['wallpaper']).name})"
            )

    return int(KosmioThemeApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kosmio OS Surface Theme & Light/Dark Switcher")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository-Pfad")
    parser.add_argument("--export-preview", type=Path, default=None, help="Interaktive HTML-Vorschau erzeugen")
    parser.add_argument("--dry-run", action="store_true", help="Nur simulieren")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", help="Alle 11 Light/Dark-Oberflächen-Themes anzeigen")
    ap = sub.add_parser("apply", help="Oberflächen-Theme inkl. Light/Dark-Wallpaper & GirAncora-Sync anwenden")
    ap.add_argument("theme_id", help="Theme-ID (z. B. macos-x, windows-98, windows-2000, windows-xp, windows-11)")
    ap.add_argument("--mode", choices=["light", "dark"], default="dark", help="Light oder Dark Mode")
    ap.add_argument("--resolution", default=None, help="Auflösung überschreiben (z. B. 3440x1440 oder 3840x2160)")

    sg = sub.add_parser("sync-girancora", help="GirAncora (GirAncora.xml) optisch an die Kosmio OS Oberfläche angleichen")
    sg.add_argument("--theme", default="kosmio-default", help="Kosmio-Theme-ID oder 'kosmio-default' (COSMIC Glow)")
    sg.add_argument("--mode", choices=["light", "dark"], default="dark", help="Light oder Dark Mode")
    sg.add_argument("--home", type=Path, default=None, help="Alternatives Benutzer-Home-Verzeichnis")
    sg.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")

    sq = sub.add_parser("sync-qt", help="Qt5/Qt6 (qt5ct/qt6ct) Dark/Light- & Akzentfarbe angleichen")
    sq.add_argument("--theme", default="kosmio-default", help="Kosmio-Theme-ID oder 'kosmio-default'")
    sq.add_argument("--mode", choices=["light", "dark"], default="dark")
    sq.add_argument("--home", type=Path, default=None)
    sq.add_argument("--json", action="store_true")

    sf = sub.add_parser("sync-flatpak", help="Flatpak-Theme-, Cursor- & Wayland-Overrides synchronisieren")
    sf.add_argument("--theme", default="kosmio-default", help="Kosmio-Theme-ID oder 'kosmio-default'")
    sf.add_argument("--mode", choices=["light", "dark"], default="dark")
    sf.add_argument("--home", type=Path, default=None)
    sf.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    cat_path, wp_dir = resolve_dirs(args.repo_root.resolve() if args.repo_root else None)
    catalog = json.loads(cat_path.read_text(encoding="utf-8"))

    if args.export_preview:
        return export_html_preview(catalog, args.export_preview)

    if args.command == "list":
        print(f"{'ID':<15} {'Name':<28} {'Ecken':<7} {'Light/Dark Akzent'}")
        print("-" * 74)
        for t in catalog["themes"]:
            print(f"{t['id']:<15} {t['name']:<28} {str(t['corner_radius']) + 'px':<7} {t['light']['accent']} / {t['dark']['accent']}")
        return 0

    if args.command == "apply":
        match = next((t for t in catalog["themes"] if t["id"] == args.theme_id), None)
        if not match:
            print(f"[FEHLER] Unbekanntes Theme '{args.theme_id}'. Siehe 'kosmio-theme list'.", file=sys.stderr)
            return 2
        apply_surface_theme(match, args.mode, wp_dir, res_override=args.resolution, dry_run=args.dry_run)
        return 0

    if args.command == "sync-girancora":
        match = None if args.theme == "kosmio-default" else next((t for t in catalog["themes"] if t["id"] == args.theme), None)
        if args.theme != "kosmio-default" and not match:
            print(f"[FEHLER] Unbekanntes Theme '{args.theme}'. Siehe 'kosmio-theme list'.", file=sys.stderr)
            return 2
        res = sync_girancora_theme(match, args.mode, home=args.home, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(
                f"[GirAncora-Theme] Angeglichen: {res['theme_id']} ({res['mode'].upper()}) -> "
                f"Design={res['design']}, Fläche={res['back_color_hex']}, Akzent={res['accent_color_hex']} -> {res['config_path']}"
            )
        return 0

    if args.command == "sync-qt":
        match = None if args.theme == "kosmio-default" else next((t for t in catalog["themes"] if t["id"] == args.theme), None)
        if args.theme != "kosmio-default" and not match:
            print(f"[FEHLER] Unbekanntes Theme '{args.theme}'. Siehe 'kosmio-theme list'.", file=sys.stderr)
            return 2
        res = sync_qt_theme(match, args.mode, home=args.home, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Qt-Theme] Synchronisiert ({res['theme_id']} / {res['mode'].upper()}) -> {res['qt6ct_conf']}")
        return 0

    if args.command == "sync-flatpak":
        match = None if args.theme == "kosmio-default" else next((t for t in catalog["themes"] if t["id"] == args.theme), None)
        if args.theme != "kosmio-default" and not match:
            print(f"[FEHLER] Unbekanntes Theme '{args.theme}'. Siehe 'kosmio-theme list'.", file=sys.stderr)
            return 2
        res = sync_flatpak_theme(match, args.mode, home=args.home, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[Flatpak-Theme] Synchronisiert ({res['gtk_theme']}) -> {res['override_file']}")
        return 0

    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return main(["list"] + (["--repo-root", str(args.repo_root)] if args.repo_root else []))

    try:
        return run_gtk4_gui(catalog, wp_dir)
    except Exception as exc:
        print(f"[Theme-UI] GTK4 nicht verfügbar ({exc}):", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

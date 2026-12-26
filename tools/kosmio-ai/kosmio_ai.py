#!/usr/bin/env python3
"""
Kosmio OS Lokale KI-Suite (kosmio-ai) — Ollama + Open WebUI (100% Offline)

Erkennt automatisch NVIDIA (CUDA), AMD (ROCm) oder Intel/Universal (Vulkan) GPUs,
richtet den lokalen Ollama-Daemon ein, lädt kuratierte Open-Source-LLMs und startet
Open WebUI (http://localhost:3000) über Docker oder Podman.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Any

RECOMMENDED_MODELS = ["llama3.2", "qwen2.5-coder", "mistral", "gemma3"]


def elevate_cmd(cmd: list[str]) -> list[str]:
    if os.name == "posix" and getattr(os, "geteuid", lambda: -1)() == 0:
        return cmd
    if (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    return cmd


def detect_ai_gpu_backend() -> dict[str, str]:
    if shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, check=False)
        low = proc.stdout.lower()
        if "nvidia" in low:
            return {"vendor": "NVIDIA", "backend": "cuda", "package": "ollama-cuda"}
        if "amd" in low or "radeon" in low:
            return {"vendor": "AMD", "backend": "rocm", "package": "ollama-rocm"}
        if "intel" in low:
            return {"vendor": "Intel", "backend": "vulkan", "package": "ollama-vulkan"}
    return {"vendor": "CPU / Universal", "backend": "cpu", "package": "ollama"}


def list_ollama_models() -> list[str]:
    if shutil.which("ollama"):
        proc = subprocess.run(["ollama", "list"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            lines = [ln.strip() for ln in proc.stdout.splitlines()[1:] if ln.strip()]
            return [ln.split()[0] for ln in lines]
    return []


def cmd_status(as_json: bool) -> int:
    gpu = detect_ai_gpu_backend()
    models = list_ollama_models()
    runtime = "docker" if shutil.which("docker") else ("podman" if shutil.which("podman") else "")
    payload: dict[str, Any] = {
        "tool": "Kosmio Lokale KI-Suite (Ollama + Open WebUI)",
        "ollama_installed": bool(shutil.which("ollama")),
        "gpu": gpu,
        "installed_models": models,
        "recommended_models": RECOMMENDED_MODELS,
        "container_runtime": runtime or "nicht installiert",
        "webui_url": "http://localhost:3000",
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Lokale KI-Suite (Ollama + Open WebUI) ===")
    print(f"Erkannte KI-Hardware : {gpu['vendor']} (Backend: {gpu['backend']}, Paket: {gpu['package']})")
    print(f"Ollama Daemon        : {'Installiert' if payload['ollama_installed'] else 'Im ISO enthalten'}")
    print(f"Lokale LLM-Modelle   : {', '.join(models) if models else 'Noch keine geladen (kosmio-ai pull-model)'}")
    print(f"Open WebUI URL       : {payload['webui_url']} (Runtime: {payload['container_runtime']})")
    return 0


def cmd_setup_gpu(dry_run: bool) -> int:
    gpu = detect_ai_gpu_backend()
    cmds = [
        elevate_cmd(["pacman", "-S", "--needed", "--noconfirm", gpu["package"]]),
        elevate_cmd(["systemctl", "enable", "--now", "ollama.service"]),
    ]
    print(f"[KI/Ollama] Konfiguriere GPU-Beschleunigung ({gpu['vendor']} -> {gpu['package']})...")
    for c in cmds:
        print(f"  $ {' '.join(c)}")
        if not dry_run:
            subprocess.run(c, check=False)
    return 0


def cmd_pull_model(model: str, dry_run: bool) -> int:
    cmd = ["ollama", "pull", model]
    print(f"[KI/Ollama] Lade lokales Offline-LLM '{model}': {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("ollama"):
        print("[FEHLER] ollama ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_setup_webui(port: int, dry_run: bool) -> int:
    runtime = "docker" if shutil.which("docker") else ("podman" if shutil.which("podman") else "docker")
    cmd = [
        runtime, "run", "-d",
        "--name", "kosmio-open-webui",
        "--restart", "unless-stopped",
        "--network=host",
        "-e", "OLLAMA_BASE_URL=http://127.0.0.1:11434",
        "-e", f"PORT={port}",
        "-v", "kosmio-open-webui:/app/backend/data",
        "ghcr.io/open-webui/open-webui:main",
    ]
    print(f"[KI/Open WebUI] Starte lokale KI-Weboberfläche auf http://localhost:{port} ({runtime})...")
    print(f"  $ {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which(runtime):
        print("[FEHLER] Weder docker noch podman gefunden.", file=sys.stderr)
        return 1
    if runtime == "docker" and shutil.which("systemctl"):
        subprocess.run(elevate_cmd(["systemctl", "start", "docker.service"]), capture_output=True, check=False)
    subprocess.run([runtime, "rm", "-f", "kosmio-open-webui"], capture_output=True, check=False)
    res = subprocess.run(cmd, check=False)
    if res.returncode == 0:
        url = f"http://localhost:{port}"
        print(f"[KI/Open WebUI] Bereit! Öffne {url} im Browser.")
        if shutil.which("xdg-open") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return res.returncode


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioAIApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.AI")

        def do_activate(self) -> None:
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Lokale KI-Suite (Ollama + Open WebUI)")
            win.set_default_size(780, 520)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(Adw.WindowTitle(title="Kosmio Lokale KI-Suite", subtitle="100 % Offline LLMs • NVIDIA CUDA / AMD ROCm / Intel Vulkan • Open WebUI"))
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Lokale LLMs & GPU-Beschleunigung")
            self.dd_mod = Gtk.DropDown.new_from_strings(RECOMMENDED_MODELS)
            r_m = Adw.ActionRow(title="Empfohlenes Offline-LLM-Modell")
            r_m.add_suffix(self.dd_mod)
            grp.add(r_m)
            box.append(grp)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_gpu = Gtk.Button(label="GPU-Backend einrichten")
            b_gpu.connect("clicked", lambda *_: (cmd_setup_gpu(False), self.lbl.set_text("Ollama GPU-Setup gestartet.")))
            b_pul = Gtk.Button(label="Modell laden (ollama pull)")
            b_pul.add_css_class("suggested-action")
            b_pul.connect("clicked", lambda *_: (cmd_pull_model(RECOMMENDED_MODELS[int(self.dd_mod.get_selected())], False), self.lbl.set_text("Modell-Download gestartet.")))
            b_ui = Gtk.Button(label="Open WebUI starten (:3000)")
            b_ui.connect("clicked", lambda *_: (cmd_setup_webui(3000, False), self.lbl.set_text("Open WebUI bereit auf http://localhost:3000")))
            for b in (b_gpu, b_pul, b_ui):
                row.append(b)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit — 100 % lokal ohne Cloud-Konto.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

    return int(KosmioAIApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-ai", description="Kosmio OS Lokale KI-Suite (Ollama + Open WebUI)")
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    parser.add_argument("--gui", action="store_true", help="GTK4 Lokale KI-Suite öffnen")
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="GPU-Backend, Ollama & lokale Modelle anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    sub.add_parser("setup-gpu", help="Passendes Ollama-GPU-Paket (CUDA/ROCm/Vulkan) & Dienst aktivieren")

    p_pm = sub.add_parser("pull-model", help="Lokales LLM-Modell über Ollama herunterladen")
    p_pm.add_argument("--model", default="llama3.2", help="Modellname (z. B. llama3.2, qwen2.5-coder, mistral, gemma3)")

    p_ui = sub.add_parser("setup-webui", help="Open WebUI lokal via Docker/Podman starten")
    p_ui.add_argument("--port", type=int, default=3000, help="Lokaler WebUI-Port (Standard: 3000)")

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[AI] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False)
    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False))
    if args.command == "setup-gpu":
        return cmd_setup_gpu(args.dry_run)
    if args.command == "pull-model":
        return cmd_pull_model(args.model, args.dry_run)
    if args.command == "setup-webui":
        return cmd_setup_webui(args.port, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

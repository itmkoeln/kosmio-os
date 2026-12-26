#!/usr/bin/env python3
"""
Kosmio OS Einheitlicher 1-Wort-Terminal-Router (/usr/local/bin/kosmio)
Copyright © 2026 Thomas Müller (itm)

Führt alle 250+ Kosmio-Werkzeuge unter einem einzigen, merkbaren Befehl zusammen:
  kosmio theme apply macos-x --mode dark
  kosmio hidpi reset
  kosmio heal            (Kurz-Alias für kosmio-mixer heal)
  kosmio wifi            (Kurz-Alias für kosmio-hwdoc reset-wifi-bt)
  kosmio portal          (Kurz-Alias für kosmio-obs-setup check-portal --fix)
  kosmio profile export  (Kurz-Alias für kosmio-profile-sync export)
  kosmio kcc             (Kurz-Alias für kosmio-control)
  kosmio search <begriff>
  kosmio list
  kosmio completion zsh
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SHORTCUT_ALIASES: dict[str, list[str]] = {
    "kcc": ["kosmio-control"],
    "heal": ["kosmio-mixer", "heal"],
    "portal": ["kosmio-obs-setup", "check-portal", "--fix"],
    "wifi": ["kosmio-hwdoc", "reset-wifi-bt"],
    "vaapi": ["kosmio-hwdoc", "check-vaapi"],
    "sleep": ["kosmio-power", "sleep-guard"],
    "profile": ["kosmio-profile-sync"],
    "keys": ["kosmio-cheatsheet"],
    "spickzettel": ["kosmio-cheatsheet"],
    "bundles": ["kosmio-first-run"],
    "mirrors": ["kosmio-profiles", "optimize-mirrors"],
    "hw": ["kosmio-profiles", "hw-check"],
}


def discover_tools(bin_dir: Path | None = None, repo_root: Path | None = None) -> dict[str, str]:
    """Findet alle installierten kosmio-* Werkzeuge (in /usr/local/bin oder im Repo-Verzeichnis tools/)."""
    found: dict[str, str] = {}
    search_bin = bin_dir or Path("/usr/local/bin")
    if search_bin.exists():
        for p in sorted(search_bin.glob("kosmio-*")):
            if p.is_file():
                short = p.name.removeprefix("kosmio-")
                found[short] = str(p)
    if repo_root is not None:
        tools_dir = repo_root / "tools"
        if tools_dir.exists():
            for pyf in sorted(tools_dir.rglob("kosmio_*.py")):
                short = pyf.stem.removeprefix("kosmio_").replace("_", "-")
                found.setdefault(short, str(pyf))
    return dict(sorted(found.items()))


def resolve_dispatch(
    subcmd: str,
    extra_args: list[str],
    bin_dir: Path | None = None,
    repo_root: Path | None = None,
) -> list[str] | None:
    """Löst `kosmio <subcmd> [args...]` auf das Ziel-Kommando auf."""
    token = subcmd.strip().lower()
    if token.startswith("kosmio-"):
        token = token.removeprefix("kosmio-")

    tools = discover_tools(bin_dir=bin_dir, repo_root=repo_root)
    if token in SHORTCUT_ALIASES:
        base = list(SHORTCUT_ALIASES[token])
        target_short = base[0].removeprefix("kosmio-")
        target_path = tools.get(target_short) or shutil.which(base[0]) or base[0]
        cmd_prefix = [sys.executable, target_path] if target_path.endswith(".py") else [target_path]
        return [*cmd_prefix, *base[1:], *extra_args]

    if token in tools:
        target_path = tools[token]
        if target_path.endswith(".py"):
            return [sys.executable, target_path, *extra_args]
        return [target_path, *extra_args]

    which_bin = shutil.which(f"kosmio-{token}")
    if which_bin:
        return [which_bin, *extra_args]
    return None


def render_zsh_completion(tools: dict[str, str]) -> str:
    cmds = sorted(set(tools.keys()) | set(SHORTCUT_ALIASES.keys()) | {"list", "search", "completion"})
    joined = " ".join(cmds)
    return (
        "#compdef kosmio\n"
        "_kosmio() {\n"
        f"  local -a subcmds=({joined})\n"
        "  if (( CURRENT == 2 )); then\n"
        "    _describe 'Kosmio OS Befehl' subcmds\n"
        "  else\n"
        "    _files\n"
        "  fi\n"
        "}\n"
        "compdef _kosmio kosmio\n"
    )


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Globale Optionen vor dem Unterbefehl sauber parsen, ohne Tool-Flags abzuschneiden
    repo_root: Path | None = None
    bin_dir: Path | None = None
    dry_run = False
    as_json = False

    idx = 0
    while idx < len(raw_argv):
        tok = raw_argv[idx]
        if tok == "--repo-root" and idx + 1 < len(raw_argv):
            repo_root = Path(raw_argv[idx + 1])
            idx += 2
        elif tok == "--bin-dir" and idx + 1 < len(raw_argv):
            bin_dir = Path(raw_argv[idx + 1])
            idx += 2
        elif tok == "--dry-run":
            dry_run = True
            idx += 1
        elif tok == "--json":
            as_json = True
            idx += 1
        elif tok in ("-h", "--help") and idx == 0:
            print(
                "Kosmio OS Einheitlicher 1-Wort-Terminal-Router (kosmio)\n"
                "Verwendung:\n"
                "  kosmio <tool|alias> [argumente...]   Startet jedes kosmio-* Werkzeug direkt\n"
                "  kosmio list [--json]                 Listet alle verfügbaren Werkzeuge & Aliase\n"
                "  kosmio search <begriff> [--json]     Durchsucht alle Kosmio-Werkzeuge\n"
                "  kosmio completion zsh                Gibt Zsh-Autovervollständigung aus\n\n"
                "Kurz-Aliase: kcc, heal, portal, wifi, vaapi, sleep, profile, keys, bundles, mirrors, hw"
            )
            return 0
        else:
            break

    rest = raw_argv[idx:]
    if not rest:
        rest = ["list"]

    subcmd = rest[0]
    sub_args = rest[1:]
    if "--json" in sub_args and subcmd in ("list", "search"):
        as_json = True
        sub_args = [a for a in sub_args if a != "--json"]

    tools = discover_tools(bin_dir=bin_dir, repo_root=repo_root)

    if subcmd == "list":
        payload: dict[str, Any] = {
            "tool": "Kosmio 1-Wort-Terminal-Router",
            "tools_count": len(tools),
            "aliases_count": len(SHORTCUT_ALIASES),
            "aliases": {k: " ".join(v) for k, v in SHORTCUT_ALIASES.items()},
            "tools": list(tools.keys()),
        }
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        print(f"=== Kosmio OS 1-Wort-Terminal ({len(tools)} Werkzeuge + {len(SHORTCUT_ALIASES)} Kurz-Aliase) ===")
        print("Kurz-Aliase:")
        for k, v in SHORTCUT_ALIASES.items():
            print(f"  kosmio {k:14s} -> {' '.join(v)}")
        print("\nBeispiele: kosmio theme list | kosmio hidpi reset | kosmio hwdoc check-vaapi | kosmio profile export")
        return 0

    if subcmd == "search":
        q = " ".join(sub_args).strip().lower()
        hits = [t for t in tools if q in t.lower()]
        alias_hits = [a for a, target in SHORTCUT_ALIASES.items() if q in a.lower() or q in " ".join(target).lower()]
        if as_json:
            print(json.dumps({"query": q, "tools": hits, "aliases": alias_hits}, indent=2, ensure_ascii=False))
            return 0
        print(f"Treffer für '{q}': {len(hits)} Werkzeuge, {len(alias_hits)} Aliase")
        for a in alias_hits:
            print(f"  [Alias] kosmio {a} -> {' '.join(SHORTCUT_ALIASES[a])}")
        for h in hits[:40]:
            print(f"  [Tool ] kosmio {h}")
        return 0

    if subcmd == "completion":
        print(render_zsh_completion(tools), end="")
        return 0

    resolved = resolve_dispatch(subcmd, sub_args, bin_dir=bin_dir, repo_root=repo_root)
    if not resolved:
        print(f"[FEHLER] Unbekannter Kosmio-Befehl '{subcmd}'. Tipp: 'kosmio search {subcmd}' oder 'kosmio list'.", file=sys.stderr)
        return 2

    if dry_run:
        if as_json:
            print(json.dumps({"subcommand": subcmd, "resolved_cmd": resolved, "dry_run": True}, indent=2, ensure_ascii=False))
        else:
            print(f"[DRY-RUN] {' '.join(resolved)}")
        return 0

    return subprocess.run(resolved, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())

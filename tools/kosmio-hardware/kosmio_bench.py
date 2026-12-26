#!/usr/bin/env python3
"""
Kosmio OS Hardware-Benchmark- & Durchsatz-Suite (kosmio-bench)

Vereint reproduzierbare System-Benchmarks:
  - NVMe / SSD Speicher-Durchsatz & 4K-IOPS via fio (sicher über temporäre Testdatei)
  - CPU & RAM Mehrkern-Benchmark via sysbench
  - LAN / WLAN / WireGuard / 5G Netzwerk-Durchsatz via iperf3 (Client & Server)
  - Kompakte JSON-/Text-Systemberichte zum Vergleichen nach Hardware-/Treiber-Upgrades
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def detect_cpu_threads() -> int:
    return max(1, os.cpu_count() or 1)


def cmd_status(as_json: bool) -> int:
    payload: dict[str, Any] = {
        "tool": "Kosmio Hardware-Benchmark- & Durchsatz-Suite",
        "host": platform.node() or "kosmio",
        "arch": platform.machine(),
        "cpu_threads": detect_cpu_threads(),
        "fio_installed": bool(shutil.which("fio")),
        "sysbench_installed": bool(shutil.which("sysbench")),
        "iperf3_installed": bool(shutil.which("iperf3")),
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Hardware-Benchmark- & Durchsatz-Suite ===")
    print(f"CPU-Threads erkannt       : {payload['cpu_threads']} ({payload['arch']})")
    print(f"fio (NVMe/SSD Speed/IOPS) : {'OK' if payload['fio_installed'] else 'Im ISO enthalten'}")
    print(f"sysbench (CPU & RAM)      : {'OK' if payload['sysbench_installed'] else 'Im ISO enthalten'}")
    print(f"iperf3 (LAN/WLAN/VPN)     : {'OK' if payload['iperf3_installed'] else 'Im ISO enthalten'}")
    return 0


def cmd_disk(target_dir: Path, size_mb: int, runtime: int, dry_run: bool) -> int:
    test_file = target_dir / f".kosmio-fio-bench-{os.getpid()}.tmp"
    cmd = [
        "fio",
        "--name=kosmio-ssd-bench",
        f"--filename={test_file}",
        f"--size={max(32, size_mb)}M",
        "--ioengine=posixaio",
        "--rw=randrw",
        "--rwmixread=70",
        "--bs=4k",
        "--iodepth=16",
        "--numjobs=4",
        f"--runtime={max(3, runtime)}",
        "--time_based",
        "--group_reporting",
        "--direct=1",
    ]
    print(f"[Benchmark/SSD] Starte fio 4K-Random/Mix-Test ({size_mb} MiB, {runtime}s): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("fio"):
        print("[FEHLER] fio ist nicht installiert.", file=sys.stderr)
        return 1
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        return subprocess.run(cmd, check=False).returncode
    finally:
        try:
            if test_file.exists():
                test_file.unlink()
        except OSError:
            pass


def cmd_cpu(threads: int, seconds: int, dry_run: bool) -> int:
    cmd = ["sysbench", "cpu", f"--threads={max(1, threads)}", f"--time={max(3, seconds)}", "run"]
    print(f"[Benchmark/CPU] Starte sysbench CPU-Test ({threads} Threads, {seconds}s): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("sysbench"):
        print("[FEHLER] sysbench ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_memory(size_gb: int, threads: int, dry_run: bool) -> int:
    cmd = [
        "sysbench",
        "memory",
        f"--memory-total-size={max(1, size_gb)}G",
        f"--threads={max(1, threads)}",
        "run",
    ]
    print(f"[Benchmark/RAM] Starte sysbench Speicher-Durchsatz ({size_gb} GiB, {threads} Threads): {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("sysbench"):
        print("[FEHLER] sysbench ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_network(server: str, port: int, seconds: int, reverse: bool, dry_run: bool) -> int:
    cmd = ["iperf3", "-c", server, "-p", str(port), "-t", str(max(3, seconds))]
    if reverse:
        cmd.append("-R")
    print(f"[Benchmark/Netzwerk] Starte iperf3 Durchsatztest gegen {server}:{port}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("iperf3"):
        print("[FEHLER] iperf3 ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_network_server(port: int, dry_run: bool) -> int:
    cmd = ["iperf3", "-s", "-p", str(port)]
    print(f"[Benchmark/Netzwerk] Starte iperf3 Mess-Server auf Port {port}: {' '.join(cmd)}")
    if dry_run:
        return 0
    if not shutil.which("iperf3"):
        print("[FEHLER] iperf3 ist nicht installiert.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, check=False).returncode


def cmd_report(out_path: Path, dry_run: bool) -> int:
    report: dict[str, Any] = {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": platform.node() or "kosmio",
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "cpu_threads": detect_cpu_threads(),
        "tools": {
            "fio": bool(shutil.which("fio")),
            "sysbench": bool(shutil.which("sysbench")),
            "iperf3": bool(shutil.which("iperf3")),
        },
        "dry_run": dry_run,
    }
    print(f"[Benchmark/Report] Schreibe Hardware-Benchmark-Bericht -> {out_path}")
    if not dry_run:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosmio-bench",
        description="Kosmio OS Hardware-Benchmark- & Durchsatz-Suite (fio NVMe/SSD, sysbench CPU/RAM, iperf3 LAN/VPN)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Befehle nur anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Status & verfügbare Benchmark-Werkzeuge anzeigen")
    p_st.add_argument("--json", action="store_true", help="Als JSON ausgeben")

    p_dk = sub.add_parser("disk", help="NVMe/SSD 4K-Random & Durchsatz-Benchmark via fio")
    p_dk.add_argument("--dir", type=Path, default=Path(tempfile.gettempdir()), help="Zielverzeichnis für Testdatei")
    p_dk.add_argument("--size-mb", type=int, default=256, help="Testdateigröße in MiB")
    p_dk.add_argument("--runtime", type=int, default=10, help="Laufzeit in Sekunden")

    p_cp = sub.add_parser("cpu", help="Mehrkern-CPU-Benchmark via sysbench")
    p_cp.add_argument("--threads", type=int, default=detect_cpu_threads(), help="Anzahl Threads")
    p_cp.add_argument("--time", type=int, default=10, help="Laufzeit in Sekunden")

    p_mm = sub.add_parser("memory", help="RAM-Speicherdurchsatz via sysbench")
    p_mm.add_argument("--size-gb", type=int, default=4, help="Gesamtdatenmenge in GiB")
    p_mm.add_argument("--threads", type=int, default=detect_cpu_threads(), help="Anzahl Threads")

    p_nw = sub.add_parser("network", help="LAN/WLAN/VPN-Durchsatz gegen iperf3-Server messen")
    p_nw.add_argument("--server", required=True, help="Ziel-Hostname oder IP des iperf3-Servers")
    p_nw.add_argument("--port", type=int, default=5201, help="TCP/UDP Port (Standard: 5201)")
    p_nw.add_argument("--time", type=int, default=10, help="Laufzeit in Sekunden")
    p_nw.add_argument("--reverse", action="store_true", help="Download-Richtung vom Server messen (-R)")

    p_ns = sub.add_parser("network-server", help="Lokalen iperf3-Mess-Server starten")
    p_ns.add_argument("--port", type=int, default=5201, help="Port (Standard: 5201)")

    p_rp = sub.add_parser("report", help="Hardware- & Benchmark-Basisbericht als JSON exportieren")
    p_rp.add_argument("--output", type=Path, default=Path.home() / "kosmio-benchmark-report.json", help="Ausgabedatei")

    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args.json)
    if args.command == "disk":
        return cmd_disk(args.dir, args.size_mb, args.runtime, args.dry_run)
    if args.command == "cpu":
        return cmd_cpu(args.threads, args.time, args.dry_run)
    if args.command == "memory":
        return cmd_memory(args.size_gb, args.threads, args.dry_run)
    if args.command == "network":
        return cmd_network(args.server, args.port, args.time, args.reverse, args.dry_run)
    if args.command == "network-server":
        return cmd_network_server(args.port, args.dry_run)
    if args.command == "report":
        return cmd_report(args.output, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

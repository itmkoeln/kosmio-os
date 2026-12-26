#!/usr/bin/env python3
"""
Kosmio OS Familien- & Bildschirmzeit-Center (kosmio-family)

100 % lokaler, cloud-freier Jugendschutz & Bildschirmzeit-Manager pro Linux-Benutzerkonto:
  - Tägliche Nutzungszeit-Limits (`daily_limit_minutes`) & lokale 7-Tage-Nutzungsstatistik
  - Schlafenszeit-Sperrfenster (`bedtime_start`–`bedtime_end`) -> generiert saubere PAM `/etc/security/time.conf` Regel
  - 1-Klick Family-SafeSearch-DNS (`cloudflare-family`, `cleanbrowsing-family`, `quad9-filtered`, `off`)
    via `/etc/systemd/resolved.conf.d/65-kosmio-family-dns.conf`
  - App-Sperrlisten pro Benutzerprofil + lokale Enforcement-Prüfung (`enforce`) + GTK4/Libadwaita-GUI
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
from pathlib import Path
from typing import Any

FAMILY_DNS_PROFILES: dict[str, dict[str, Any]] = {
    "cloudflare-family": {
        "label": "Cloudflare for Families (Malware + Jugendschutz)",
        "servers": ["1.1.1.3", "1.0.0.3", "2606:4700:4700::1113"],
    },
    "cleanbrowsing-family": {
        "label": "CleanBrowsing Family Filter (SafeSearch + Jugendschutz)",
        "servers": ["185.228.168.168", "185.228.169.168"],
    },
    "quad9-filtered": {
        "label": "Quad9 Malware-Schutz (ohne Inhaltsfilter)",
        "servers": ["9.9.9.9", "149.112.112.112"],
    },
    "off": {
        "label": "Kein erzwungenes Family-DNS (Router/Standard)",
        "servers": [],
    },
}

USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def state_file(config_dir: Path | None = None) -> Path:
    base = config_dir or (Path.home() / ".config" / "kosmio" / "family")
    return base / "family-profiles.json"


def load_data(config_dir: Path | None = None) -> dict[str, Any]:
    p = state_file(config_dir)
    if not p.exists():
        return {"dns_profile": "off", "profiles": {}, "usage_minutes": {}}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return {
            "dns_profile": str(raw.get("dns_profile", "off")),
            "profiles": dict(raw.get("profiles", {})),
            "usage_minutes": dict(raw.get("usage_minutes", {})),
        }
    except Exception:
        return {"dns_profile": "off", "profiles": {}, "usage_minutes": {}}


def save_data(data: dict[str, Any], config_dir: Path | None = None) -> None:
    p = state_file(config_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _hhmm_to_min(s: str) -> int:
    m = HHMM_RE.match(s.strip())
    if not m:
        raise ValueError(f"Ungültiges Zeitformat '{s}' (erwartet HH:MM)")
    return int(m.group(1)) * 60 + int(m.group(2))


def is_in_bedtime(bedtime_start: str, bedtime_end: str, now: dt.datetime) -> bool:
    cur = now.hour * 60 + now.minute
    st = _hhmm_to_min(bedtime_start)
    en = _hhmm_to_min(bedtime_end)
    if st == en:
        return False
    if st < en:
        return st <= cur < en
    return cur >= st or cur < en


def build_pam_time_rule(username: str, bedtime_start: str, bedtime_end: str) -> str:
    """Erzeugt eine PAM time.conf Zeile: erlaubt Login nur außerhalb der Schlafenszeit."""
    s_t = bedtime_start.replace(":", "")
    e_t = bedtime_end.replace(":", "")
    return f"*;*;{username};!Al{s_t}-{e_t}"


def cmd_set_profile(
    username: str,
    daily_limit: int,
    bedtime_start: str,
    bedtime_end: str,
    blocked_apps: list[str],
    root_dir: Path | None,
    config_dir: Path | None,
    dry_run: bool,
) -> int:
    u = username.strip()
    if not USER_RE.match(u):
        print(f"[FEHLER] Ungültiger Linux-Benutzername: '{u}'", file=sys.stderr)
        return 1
    _hhmm_to_min(bedtime_start)
    _hhmm_to_min(bedtime_end)

    rule = build_pam_time_rule(u, bedtime_start, bedtime_end)
    profile = {
        "username": u,
        "daily_limit_minutes": max(15, min(1440, int(daily_limit))),
        "bedtime_start": bedtime_start,
        "bedtime_end": bedtime_end,
        "blocked_apps": sorted({a.strip() for a in blocked_apps if a.strip()}),
        "pam_time_rule": rule,
        "updated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    print(f"[Family] Profil '{u}': Limit={profile['daily_limit_minutes']} Min./Tag, Schlafenszeit={bedtime_start}–{bedtime_end}, Gesperrte Apps={len(profile['blocked_apps'])}")
    print(f"  -> PAM time.conf Regel: {rule}")
    if dry_run:
        return 0

    data = load_data(config_dir)
    data["profiles"][u] = profile
    save_data(data, config_dir)

    if root_dir is not None:
        tc = root_dir / "etc" / "security" / "time.conf"
        tc.parent.mkdir(parents=True, exist_ok=True)
        marker_b = f"# BEGIN KOSMIO-FAMILY-{u}"
        marker_e = f"# END KOSMIO-FAMILY-{u}"
        existing = tc.read_text(encoding="utf-8", errors="ignore").splitlines() if tc.exists() else []
        cleaned: list[str] = []
        skip = False
        for ln in existing:
            if ln.strip() == marker_b:
                skip = True
                continue
            if ln.strip() == marker_e:
                skip = False
                continue
            if not skip:
                cleaned.append(ln)
        cleaned.extend([marker_b, rule, marker_e])
        tc.write_text("\n".join(cleaned).rstrip() + "\n", encoding="utf-8", newline="\n")
        print(f"  -> Gespeichert in {tc}")
        # pam_time.so idempotent in /etc/pam.d/system-login aktivieren
        pam_login = root_dir / "etc" / "pam.d" / "system-login"
        pam_login.parent.mkdir(parents=True, exist_ok=True)
        pam_lines = pam_login.read_text(encoding="utf-8", errors="ignore").splitlines() if pam_login.exists() else []
        if not any("pam_time.so" in ln and not ln.strip().startswith("#") for ln in pam_lines):
            pam_lines.append("account    required   pam_time.so")
            pam_login.write_text("\n".join(pam_lines).rstrip() + "\n", encoding="utf-8", newline="\n")
            print(f"  -> pam_time.so aktiviert in {pam_login}")
    return 0


def cmd_install_guard(interval_min: int, root_dir: Path, config_dir: Path | None, dry_run: bool) -> int:
    sys_dir = root_dir / "etc" / "systemd" / "system"
    svc = sys_dir / "kosmio-family-guard.service"
    tmr = sys_dir / "kosmio-family-guard.timer"
    cfg_arg = f" --config-dir {config_dir}" if config_dir else ""
    print(f"[Family/Guard] Installiere Hintergrund-Wächter (alle {interval_min} Min.) -> {tmr}")
    if dry_run:
        return 0
    sys_dir.mkdir(parents=True, exist_ok=True)
    svc.write_text(
        "[Unit]\nDescription=Kosmio OS Familien- & Bildschirmzeit-Wächter\n\n"
        f"[Service]\nType=oneshot\nExecStart=/usr/local/bin/kosmio-family{cfg_arg} enforce-all --tick-minutes {int(interval_min)}\n",
        encoding="utf-8",
        newline="\n",
    )
    tmr.write_text(
        "[Unit]\nDescription=Kosmio OS Bildschirmzeit-Überwachung\n\n"
        f"[Timer]\nOnBootSec=2min\nOnUnitActiveSec={int(interval_min)}min\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n",
        encoding="utf-8",
        newline="\n",
    )
    if root_dir == Path("/") and shutil.which("systemctl"):
        subprocess.run(["systemctl", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "enable", "--now", "kosmio-family-guard.timer"], check=False)
    return 0


def cmd_set_dns(profile: str, root_dir: Path, config_dir: Path | None, dry_run: bool) -> int:
    meta = FAMILY_DNS_PROFILES[profile]
    conf_path = root_dir / "etc" / "systemd" / "resolved.conf.d" / "65-kosmio-family-dns.conf"
    print(f"[Family/DNS] Setze Jugendschutz-DNS: {profile} ({meta['label']}) -> {conf_path}")
    if dry_run:
        return 0

    data = load_data(config_dir)
    data["dns_profile"] = profile
    save_data(data, config_dir)

    if profile == "off":
        if conf_path.exists():
            conf_path.unlink()
    else:
        conf_path.parent.mkdir(parents=True, exist_ok=True)
        servers = " ".join(meta["servers"])
        conf_path.write_text(
            "[Resolve]\n"
            f"# Kosmio OS Family DNS ({meta['label']})\n"
            f"DNS={servers}\n"
            "DNSOverTLS=opportunistic\n",
            encoding="utf-8",
            newline="\n",
        )
    if root_dir == Path("/") and shutil.which("systemctl"):
        subprocess.run(["systemctl", "enable", "--now", "systemd-resolved"], check=False)
        subprocess.run(["ln", "-sf", "/run/systemd/resolve/stub-resolv.conf", "/etc/resolv.conf"], check=False)
        subprocess.run(["systemctl", "restart", "systemd-resolved"], check=False)
    return 0


def cmd_log_usage(username: str, minutes: int, on_date: str | None, config_dir: Path | None) -> int:
    day = on_date or dt.date.today().isoformat()
    data = load_data(config_dir)
    u_map = data["usage_minutes"].setdefault(username, {})
    u_map[day] = int(u_map.get(day, 0)) + max(0, int(minutes))
    save_data(data, config_dir)
    print(f"[Family] Bildschirmzeit '{username}' ({day}): {u_map[day]} Min.")
    return 0


def cmd_enforce(username: str, now_iso: str | None, config_dir: Path | None, dry_run: bool, as_json: bool, tick_minutes: int = 0) -> int:
    data = load_data(config_dir)
    prof = data["profiles"].get(username)
    now = dt.datetime.fromisoformat(now_iso) if now_iso else dt.datetime.now().astimezone()
    day = now.date().isoformat()
    if tick_minutes > 0 and prof and not dry_run:
        u_map = data["usage_minutes"].setdefault(username, {})
        u_map[day] = int(u_map.get(day, 0)) + int(tick_minutes)
        save_data(data, config_dir)
    used = int(data["usage_minutes"].get(username, {}).get(day, 0))

    if not prof:
        res = {"username": username, "managed": False, "action": "allow", "used_minutes": used}
        print(json.dumps(res, indent=2) if as_json else f"[Family] Kein Schutzprofil für '{username}' — Zugriff erlaubt.")
        return 0

    bed = is_in_bedtime(prof["bedtime_start"], prof["bedtime_end"], now)
    over_limit = used >= int(prof["daily_limit_minutes"])
    reasons: list[str] = []
    if bed:
        reasons.append(f"Schlafenszeit ({prof['bedtime_start']}–{prof['bedtime_end']})")
    if over_limit:
        reasons.append(f"Tageslimit erreicht ({used}/{prof['daily_limit_minutes']} Min.)")

    # App-Sperrliste aktiv durchsetzen (laufende gesperrte Apps beenden)
    terminated_apps: list[str] = []
    for app in prof.get("blocked_apps", []):
        if not dry_run and shutil.which("pgrep") and shutil.which("pkill"):
            chk = subprocess.run(["pgrep", "-u", username, "-x", app], capture_output=True, check=False)
            if chk.returncode == 0:
                subprocess.run(["pkill", "-u", username, "-x", app], check=False)
                terminated_apps.append(app)

    action = "lock" if reasons else "allow"
    res = {
        "username": username,
        "managed": True,
        "action": action,
        "reasons": reasons,
        "used_minutes": used,
        "daily_limit_minutes": prof["daily_limit_minutes"],
        "remaining_minutes": max(0, int(prof["daily_limit_minutes"]) - used),
        "blocked_apps": prof.get("blocked_apps", []),
        "terminated_apps": terminated_apps,
    }
    if as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[Family/Enforce] '{username}': {action.upper()} | Verbraucht: {used}/{prof['daily_limit_minutes']} Min. | Gründe: {', '.join(reasons) or 'keine'}")
    if action == "lock" and not dry_run and shutil.which("loginctl"):
        subprocess.run(["loginctl", "lock-sessions"], check=False)
    return 0


def cmd_enforce_all(tick_minutes: int, now_iso: str | None, config_dir: Path | None, dry_run: bool) -> int:
    data = load_data(config_dir)
    for username in sorted(data["profiles"].keys()):
        cmd_enforce(username, now_iso, config_dir, dry_run, False, tick_minutes=tick_minutes)
    return 0


def cmd_status(as_json: bool, config_dir: Path | None) -> int:
    data = load_data(config_dir)
    payload = {
        "tool": "Kosmio OS Familien- & Bildschirmzeit-Center",
        "dns_profile": data["dns_profile"],
        "dns_label": FAMILY_DNS_PROFILES.get(data["dns_profile"], {}).get("label", ""),
        "profile_count": len(data["profiles"]),
        "profiles": data["profiles"],
        "usage_minutes": data["usage_minutes"],
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print("=== Kosmio OS Familien- & Bildschirmzeit-Center ===")
    print(f"Jugendschutz-DNS : {payload['dns_profile']} ({payload['dns_label']})")
    print(f"Kinder-Profile   : {payload['profile_count']}")
    for u, p in data["profiles"].items():
        today_min = data["usage_minutes"].get(u, {}).get(dt.date.today().isoformat(), 0)
        print(f"  - {u}: {today_min}/{p['daily_limit_minutes']} Min. heute | Schlafenszeit {p['bedtime_start']}–{p['bedtime_end']} | Blockierte Apps: {', '.join(p['blocked_apps']) or 'keine'}")
    return 0


def run_gtk4_gui() -> int:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # type: ignore

    class KosmioFamilyApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="org.kosmio.Family")

        def do_activate(self) -> None:
            data = load_data()
            win = Adw.ApplicationWindow(application=self)
            win.set_title("Kosmio OS — Familien- & Bildschirmzeit-Center")
            win.set_default_size(840, 620)

            toolbar = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_title_widget(
                Adw.WindowTitle(
                    title="Kosmio Familien- & Bildschirmzeit-Center",
                    subtitle="100 % lokal ohne Cloud • Tageslimits • Schlafenszeit (PAM) • Jugendschutz-DNS • App-Sperren",
                )
            )
            toolbar.add_top_bar(header)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=20, margin_end=20)
            grp = Adw.PreferencesGroup(title="Benutzer-Schutzprofil einrichten")
            self.en_user = Adw.EntryRow(title="Linux-Benutzername (z. B. kind1)")
            self.en_limit = Adw.EntryRow(title="Tageslimit in Minuten (z. B. 120)")
            self.en_limit.set_text("120")
            self.en_bed_s = Adw.EntryRow(title="Schlafenszeit Beginn (HH:MM)")
            self.en_bed_s.set_text("21:00")
            self.en_bed_e = Adw.EntryRow(title="Schlafenszeit Ende (HH:MM)")
            self.en_bed_e.set_text("07:00")
            self.en_apps = Adw.EntryRow(title="Gesperrte Apps (kommagetrennt, z. B. steam,discord)")
            for w in (self.en_user, self.en_limit, self.en_bed_s, self.en_bed_e, self.en_apps):
                grp.add(w)
            box.append(grp)

            grp_dns = Adw.PreferencesGroup(title="Systemweites Jugendschutz- & SafeSearch-DNS")
            self.dns_keys = list(FAMILY_DNS_PROFILES.keys())
            self.dd_dns = Gtk.DropDown.new_from_strings([FAMILY_DNS_PROFILES[k]["label"] for k in self.dns_keys])
            if data["dns_profile"] in self.dns_keys:
                self.dd_dns.set_selected(self.dns_keys.index(data["dns_profile"]))
            r_dns = Adw.ActionRow(title="DNS-Schutzprofil")
            r_dns.add_suffix(self.dd_dns)
            grp_dns.add(r_dns)
            box.append(grp_dns)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            b_prof = Gtk.Button(label="Schutzprofil speichern")
            b_prof.add_css_class("suggested-action")
            b_prof.connect("clicked", self._on_save_prof)
            b_dns = Gtk.Button(label="Jugendschutz-DNS anwenden")
            b_dns.connect("clicked", self._on_save_dns)
            b_grd = Gtk.Button(label="5-Min.-Wächter aktivieren")
            b_grd.connect("clicked", self._on_install_guard)
            row.append(b_prof)
            row.append(b_dns)
            row.append(b_grd)
            box.append(row)

            self.lbl = Gtk.Label(label="Bereit.", xalign=0.0)
            box.append(self.lbl)
            toolbar.set_content(box)
            win.set_content(toolbar)
            win.present()

        def _on_save_prof(self, _b: Any) -> None:
            u = self.en_user.get_text().strip()
            if not u:
                self.lbl.set_text("Bitte Benutzernamen eingeben.")
                return
            try:
                lim = int(self.en_limit.get_text().strip() or "120")
                apps = [a.strip() for a in self.en_apps.get_text().split(",") if a.strip()]
                if os.geteuid() == 0:
                    rc = cmd_set_profile(u, lim, self.en_bed_s.get_text().strip(), self.en_bed_e.get_text().strip(), apps, Path("/"), None, False)
                elif shutil.which("pkexec"):
                    cmd = [
                        "pkexec", sys.executable, str(Path(__file__).resolve()), "set-profile",
                        "--user", u, "--daily-limit", str(lim),
                        "--bedtime-start", self.en_bed_s.get_text().strip(),
                        "--bedtime-end", self.en_bed_e.get_text().strip(),
                        "--root-dir", "/",
                    ]
                    for a in apps:
                        cmd.extend(["--block-app", a])
                    rc = subprocess.run(cmd, check=False).returncode
                else:
                    rc = cmd_set_profile(u, lim, self.en_bed_s.get_text().strip(), self.en_bed_e.get_text().strip(), apps, None, None, False)
                self.lbl.set_text(f"Profil & PAM-Regel für '{u}' gespeichert." if rc == 0 else "Ungültige Eingabe.")
            except Exception as exc:
                self.lbl.set_text(f"Fehler: {exc}")

        def _on_install_guard(self, _b: Any) -> None:
            if os.geteuid() == 0:
                cmd_install_guard(5, Path("/"), None, False)
                self.lbl.set_text("5-Minuten-Bildschirmzeit-Wächter aktiviert.")
            elif shutil.which("pkexec"):
                subprocess.run(["pkexec", sys.executable, str(Path(__file__).resolve()), "install-guard", "--interval", "5", "--root-dir", "/"], check=False)
                self.lbl.set_text("5-Minuten-Wächter über pkexec aktiviert.")

        def _on_save_dns(self, _b: Any) -> None:
            prof = self.dns_keys[int(self.dd_dns.get_selected())]
            if os.geteuid() == 0:
                cmd_set_dns(prof, Path("/"), None, False)
                self.lbl.set_text(f"DNS-Profil '{prof}' aktiviert.")
            elif shutil.which("pkexec"):
                subprocess.run(["pkexec", sys.executable, str(Path(__file__).resolve()), "set-dns", "--profile", prof], check=False)
                self.lbl.set_text(f"DNS-Profil '{prof}' über pkexec angewendet.")
            else:
                self.lbl.set_text(f"Als Root ausführen: kosmio-family set-dns --profile {prof}")

    return int(KosmioFamilyApp().run([]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kosmio-family", description="Kosmio OS Familien- & Bildschirmzeit-Center (Offline)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--config-dir", type=Path, default=None)
    sub = parser.add_subparsers(dest="command")

    p_st = sub.add_parser("status", help="Schutzprofile, DNS & Bildschirmzeit-Übersicht anzeigen")
    p_st.add_argument("--json", action="store_true")

    p_sp = sub.add_parser("set-profile", help="Tageslimit, Schlafenszeit & App-Sperren für einen Benutzer setzen")
    p_sp.add_argument("--user", required=True)
    p_sp.add_argument("--daily-limit", type=int, default=120)
    p_sp.add_argument("--bedtime-start", default="21:00")
    p_sp.add_argument("--bedtime-end", default="07:00")
    p_sp.add_argument("--block-app", action="append", default=[])
    p_sp.add_argument("--root-dir", type=Path, default=None)

    p_dn = sub.add_parser("set-dns", help="Systemweites Jugendschutz-DNS aktivieren oder deaktivieren")
    p_dn.add_argument("--profile", choices=list(FAMILY_DNS_PROFILES.keys()), required=True)
    p_dn.add_argument("--root-dir", type=Path, default=Path("/"))

    p_lu = sub.add_parser("log-usage", help="Genutzte Bildschirmzeit in Minuten verbuchen")
    p_lu.add_argument("--user", required=True)
    p_lu.add_argument("--minutes", type=int, required=True)
    p_lu.add_argument("--date", default=None)

    p_en = sub.add_parser("enforce", help="Prüft Tageslimit, Schlafenszeit & App-Sperrliste für einen Benutzer")
    p_en.add_argument("--user", required=True)
    p_en.add_argument("--now", default=None)
    p_en.add_argument("--tick-minutes", type=int, default=0)
    p_en.add_argument("--json", action="store_true")

    p_ea = sub.add_parser("enforce-all", help="Prüft alle verwalteten Kinder-Profile (für systemd Guard-Timer)")
    p_ea.add_argument("--tick-minutes", type=int, default=5)
    p_ea.add_argument("--now", default=None)

    p_ig = sub.add_parser("install-guard", help="Installiert 5-Minuten systemd-Wächter für automatische Bildschirmzeit-Durchsetzung")
    p_ig.add_argument("--interval", type=int, default=5)
    p_ig.add_argument("--root-dir", type=Path, default=Path("/"))

    args = parser.parse_args(argv)
    if args.gui or (args.command is None and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))):
        try:
            return run_gtk4_gui()
        except Exception as exc:
            print(f"[Family] GTK4 nicht verfügbar ({exc}), wechsle auf Status:", file=sys.stderr)
            return cmd_status(False, args.config_dir)

    if args.command in (None, "status"):
        return cmd_status(getattr(args, "json", False), args.config_dir)
    if args.command == "set-profile":
        return cmd_set_profile(args.user, args.daily_limit, args.bedtime_start, args.bedtime_end, args.block_app, args.root_dir, args.config_dir, args.dry_run)
    if args.command == "set-dns":
        return cmd_set_dns(args.profile, args.root_dir, args.config_dir, args.dry_run)
    if args.command == "log-usage":
        return cmd_log_usage(args.user, args.minutes, args.date, args.config_dir)
    if args.command == "enforce":
        return cmd_enforce(args.user, args.now, args.config_dir, args.dry_run, args.json, args.tick_minutes)
    if args.command == "enforce-all":
        return cmd_enforce_all(args.tick_minutes, args.now, args.config_dir, args.dry_run)
    if args.command == "install-guard":
        return cmd_install_guard(args.interval, args.root_dir, args.config_dir, args.dry_run)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

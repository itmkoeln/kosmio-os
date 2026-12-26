# Kosmio OS — Binary- & Paket-Vollständigkeitsbericht

*Copyright © 2026 Thomas Müller (itm) • Stand: Kosmio OS 2026.79.0 („Erinaco“)*

Dieses Dokument dokumentiert den vollständigen Abgleich aller **132** in den **246** Kosmio-OS-Tools referenzierten Linux-Binaries gegen `archiso/packages.x86_64` (offizielle Arch-Repos `core`/`extra`/`multilib`).

## 1. Neu in `archiso/packages.x86_64` nachgerüstete offizielle Arch-`extra`-Pakete (+14)
Alle 14 Pakete wurden gegen `archlinux.org/packages` (Repo `extra`) verifiziert:
- `alsa-utils` (`speaker-test`, `amixer` — `kosmio-tonegen`, `kosmio-surround`)
- `argyllcms` (`dispcal` — `kosmio-colorcal`)
- `brightnessctl` (`kosmio-autolight`, `kosmio-oled-care`)
- `cava` (`kosmio-visualizer`)
- `cdrdao` (`kosmio-disc-archive`)
- `gptfdisk` (`sgdisk` — `kosmio-togo`)
- `libcec` (`cec-client` — `kosmio-remote`)
- `mame-tools` (`chdman` — `kosmio-disc-archive`)
- `psmisc` (`fuser`, `killall` — `kosmio-egpu`, `kosmio-camguard`)
- `scx-scheds` (`scx_lavd`, `scx_bpfland` — `kosmio-sched`)
- `sox` (`kosmio-audio-restore`, `kosmio-vinyl`)
- `swayidle` (`kosmio-lockstudio`, `kosmio-oled-care`)
- `wl-mirror` (`kosmio-mirror`)
- `xdelta3` (`kosmio-gamepatch`)

## 2. Bewusst On-Demand / AUR (nicht in `packages.x86_64`, sauber über `kosmio-store` nachinstallierbar)
Diese 5 optionalen Spezial-Binaries existieren nicht in den offiziellen Arch-Repos und werden bei Bedarf on-demand installiert:
- `mpvpaper` (AUR — Live-Video-Wallpapers für `kosmio-livewall`)
- `demucs` (PyPI/AUR — KI-Spuren-Trenner für `kosmio-stems`)
- `rife-ncnn-vulkan` (AUR — 60-fps-Video-KI für `kosmio-video-ai`)
- `rsgain` (AUR — ReplayGain-Batch-Scanner für `kosmio-audiolib`)
- `flips` (AUR — BPS/UPS-Patcher für `kosmio-gamepatch`; IPS ist 100 % nativ in Python eingebaut)

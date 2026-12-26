# Mitwirken an Kosmio OS (Contributing)

*Copyright © 2026 Thomas Müller (itm) • Lizenz: [MIT](LICENSE)*

Vielen Dank für dein Interesse an **Kosmio OS** (*„Ein Kosmos. Alle Welten.“*)! Damit jedes Release stabil, sauber verdrahtet und rechtssicher redistribuierbar bleibt, gelten für alle Beiträge folgende Regeln:

## 1. Qualitäts- & Architektur-Prinzipien
- **Keine Stubs, keine Mockups:** Jede neue Funktion muss vollständig am echten Linux-Backend (systemd, PipeWire, COSMIC, Btrfs, NetworkManager, BlueZ, Fontconfig usw.) verdrahtet sein.
- **LF-Zeilenenden (`\n`):** Alle Skripte, Python-Tools, systemd-Units, Configs und Manifeste nutzen Unix-LF-Zeilenenden.
- **Slim-ISO Redistribution-Compliance:** Proprietäre EULA-Pakete (`discord`, `vivaldi`, `steam`, `docker-desktop`) dürfen niemals in öffentliche Slim-ISOs aufgenommen werden — sie gehören ausschließlich in `archiso/slim-exclude.txt` und den First-Install-Nachlade-Assistenten (`kosmio-first-run`).
- **Keine abgelehnten Themen:** Bitte prüfe vor neuen Features [docs/WONT_DO.md](docs/WONT_DO.md).

## 2. Pflicht-Prüfung vor jedem Pull Request
Führe das permanente **3-Runden-Audit-Gate** lokal aus — Pull Requests werden nur mit **`Errors=0 | Warnings=0 | Gate=PASS`** gemerged:

```bash
python3 tools/kosmio-audit/kosmio_audit.py --repo-root . --passes 1,2,3 --strict-warnings
```

## 3. Lizenz & Urheberrecht
Alle eigenen Beiträge zum Kosmio-OS-Repository werden unter der **MIT-Lizenz** ([LICENSE](LICENSE)) bereitgestellt. Drittpaket-Lizenzen und Medien-Quellen bleiben in [docs/LICENSES.md](docs/LICENSES.md) und `third-party-notices.json` sauber getrennt.

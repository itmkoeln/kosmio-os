# Sicherheitsrichtlinie (Security Policy)

*Copyright © 2026 Thomas Müller (itm)*

## Unterstützte Versionen
Da Kosmio OS auf **Arch Linux Mainline** und atomaren Btrfs-A/B-Releases basiert, erhalten jeweils das **aktuellste Release** sowie der aktuelle `main`-Branch sofortige Sicherheits-Updates.

## Sicherheitslücke melden (Responsible Disclosure)
Bitte melde vermutete Sicherheitslücken (z. B. Privilege Escalation in `pkexec`-Helfern, Path Traversal im Profil-Import, unsichere `sudoers`/Polkit-Regeln oder ISO-Build-Integrität) **nicht** öffentlich in einem regulären Issue, sondern über:
- **GitHub Private Vulnerability Reporting** unter https://github.com/itmkoeln/kosmio-os/security/advisories/new

Wir bestätigen den Eingang schnellstmöglich und veröffentlichen nach Behebung ein geprüftes FixShipping-Release inkl. aktualisiertem SPDX-2.3-SBOM.

## Verifikation offizieller Kosmio-OS-ISOs
Jedes offizielle GitHub-Release enthält:
1. **`SHA256SUMS.txt`** für die komplette ISO sowie alle `.iso.part*`-Segmente
2. **`merge-iso.ps1` / `merge-iso.sh`** mit automatischer SHA-256-Prüfung
3. **`kosmio-os-<version>-sbom.spdx.json`** (SPDX-2.3 Software Bill of Materials aller 570 Komponenten)
4. **UEFI Secure Boot (`sbctl`), LUKS2 + TPM2, AppArmor & `firewalld`** direkt im System verankert

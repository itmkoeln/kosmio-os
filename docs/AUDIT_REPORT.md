# Kosmio OS — 3-Runden Release-Audit-Bericht (2026.80.0 „Sciuro“)

- **Zeitstempel:** `2026-12-26T22:41:47+01:00`
- **Ziel-Release:** `Kosmio OS 2026.80.0` — Codename `Sciuro`
- **Gesamtergebnis:** **FAILED (1 Errors, 0 Warnings)**
- **Copyright:** `Copyright © 2026 Thomas Müller (itm)`

## Zusammenfassung der 3 Audit-Runden

| Runde | Prüfbereich | Kennzahlen | Errors | Warnings | Status |
| --- | --- | --- | ---: | ---: | --- |
| Runde 1 | Static, Syntax, Warnings & Line Endings | python_files=251, linux_lf_files=483, json_files=15, xml_files=5, shell_files=10, nostub_checked_tools=245 | 0 | 0 | **PASS** |
| Runde 2 | Wiring, Build Integrity, Packages & Assets | packages_total=462, slim_exclude_entries=54, custom_systemd_symlinks=7, build_cp_sources=456, usr_local_bins=250, kcc_actions=441, wave_generic_configs=0, desktop_files=177, installer_config_fields=35, themed_wallpapers=44, animal_artworks=80 | 0 | 0 | **PASS** |
| Runde 3 | Regression Suite, Version Sync & E2E Probes | synced_release_artifacts=8, e2e_probes=4, regression_tests_ran=112 | 1 | 0 | **FAIL** |

## Offene Befunde

- **ERROR (Runde 3):** [Pass3/RegressionSuite] Test-Suite fehlgeschlagen:
======================================================================
FAIL: test_55_bootperf_recorder_diagrams_classics_codename_wallpapers_and_pavo (__main__.TestKosmioOS.test_55_bootperf_recorder_diagrams_classics_codename_wallpapers_and_pavo)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\Users\itm\.gemini\antigravity\scratch\kosmio-os\tests\test_kosmio_suite.py", line 2484, in test_55_bootperf_recorder_diagrams_classics_codename_wallpapers_and_pavo
    self.assertEqual(cn_manifest["total_animals"], len(codenames))
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 79 != 80

----------------------------------------------------------------------
Ran 112 tests in 259.782s

FAILED (failures=2)

[Bootscreen] Synchronisiert -> C:\Users\itm\AppData\Local\Temp\tmpsdq_8wjp\kosmio-animal (Tier: Aglo, Asset: aglo.png, Farben: #FFB300/#FF3D00)

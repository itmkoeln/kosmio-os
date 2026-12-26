#!/usr/bin/env python3
"""
Kosmio OS Real-Animal Codename Wallpaper Master Fetcher

Sammelt hochauflösende, echte Tier-Fotografien (Landschaftsformat >= 1600px Breite)
für alle 35 Kosmio-OS-Codenamen (inkl. aller historischen Releases):
  - Nutzt vorhandene lokal erzeugte Foto-Master (aglo, vulpo, urso, falko, strigo)
  - Lädt für die übrigen Codenamen kuratierte, frei lizenzierte (CC0 / PD / CC-BY / CC-BY-SA)
    Wildtier-Fotografien von Wikimedia Commons inkl. sauberer Urheber-/Lizenz-Metadaten
"""

from __future__ import annotations

import json
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "KosmioOS-WallpaperBuilder/2026.35 (Linux OS Wallpaper Pack; contact: itm@kosmio-os.local)"
API_URL = "https://commons.wikimedia.org/w/api.php"

LOCAL_AI_MASTERS: dict[str, str] = {
    "aglo": r"C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\aglo_golden_eagle_wallpaper_1797766112862.jpg",
    "vulpo": r"C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\vulpo_red_fox_wallpaper_1797766112181.jpg",
    "urso": r"C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\urso_grizzly_sunrise_wallpaper_1797766114091.jpg",
    "falko": r"C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\falko_peregrine_falcon_wallpaper_1797766114296.jpg",
    "strigo": r"C:\Users\itm\.gemini\antigravity\brain\d20ec97e-5442-4ca7-86a9-5a5cad7fa9ae\strigo_eurasian_eagle_owl_wallpaper_1797766115169.jpg",
}

# Präzise Suchbegriffe für echte Wildtier-Fotografien auf Wikimedia Commons
SEARCH_QUERIES: dict[str, list[str]] = {
    "lupo": ["Canis lupus", "Grey wolf"],
    "pantero": ["Black panther Panthera pardus melanistic", "Black jaguar Panthera onca"],
    "delfeno": ["Tursiops truncatus dolphin ocean jumping", "Bottlenose dolphin"],
    "linko": ["Lynx lynx Eurasian lynx snow", "Eurasian lynx wildlife"],
    "leono": ["Panthera leo male lion savanna", "African lion portrait"],
    "tigro": ["Panthera tigris Bengal tiger", "Siberian tiger forest"],
    "cervo": ["Cervus elaphus red deer stag antlers", "Red deer stag"],
    "jaguaro": ["Jaguar (Panthera onca)", "Panthera onca Pantanal", "Jaguar"],
    "kolibro": ["Calypte anna", "Archilochus colubris", "Colibri", "Hummingbird"],
    "fenikso": ["Eudocimus ruber", "Chrysolophus pictus", "Cardinal bird", "Scarlet ibis"],
    "gepardo": ["Cheetah Namibia", "Cheetah Botswana", "Acinonyx jubatus Namibia", "Cheetah running"],
    "pingveno": ["King penguin", "Emperor penguin", "Gentoo penguin", "Adelie penguin"],
    "narvalo": ["Monodon monoceros narwhal Arctic", "Narwhal pod Greenland"],
    "hirundo": ["Hirundo rustica barn swallow", "Barn swallow perched"],
    "testudo": ["Chelonoidis niger Galapagos giant tortoise", "Giant tortoise"],
    "pavo": ["Pavo cristatus Indian peacock feathers display", "Peacock tail feathers"],
    "gazelo": ["Gazella thomsonii", "Eudorcas thomsonii", "Gazella dorcas", "Gazelle"],
    "bizono": ["Bison bison", "American bison Yellowstone", "Bison bonasus"],
    "salamandro": ["Feuersalamander", "Salamandra", "Ambystoma maculatum", "Salamander"],
    "tukano": ["Ramphastos toco", "Ramphastos sulfuratus", "Toco toucan", "Toucan"],
    "pando": ["Ailuropoda melanoleuca", "Giant Panda bamboo", "Giant panda Chengdu", "Giant Panda"],
    "koalo": ["Phascolarctos cinereus", "Koala eucalyptus Australia", "Koala tree", "Koala"],
}

BAD_TITLE_WORDS = (
    "map", "range", "distribution", "diagram", "skeleton", "skull", "icon", "logo",
    "stamp", "coat of arms", "flag", "coin", "drawing", "sketch", "svg", "chart",
    "taxidermy", "stuffed", "museum", "statue", "sculpture", "fossil", "footprint",
    "track", "sign", "poster", "book", "page", "plate", "illustration", "engraving",
    "zoo cage", "cage", "fence", "enclosure",
)


def api_get(params: dict[str, Any]) -> dict[str, Any]:
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if "429" in str(exc) and attempt < 2:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
    return {}


def find_best_commons_photo(queries: list[str]) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for q in queries:
        try:
            data = api_get(
                {
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": f"{q} filetype:bitmap",
                    "gsrlimit": 35,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                    "iiurlwidth": 2560,
                    "format": "json",
                }
            )
        except Exception as exc:
            print(f"  [WARN] API-Fehler bei '{q}': {exc}")
            continue

        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            title = str(page.get("title", ""))
            tlow = title.lower()
            if any(bad in tlow for bad in BAD_TITLE_WORDS):
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            ii = infos[0]
            mime = str(ii.get("mime", ""))
            if mime not in ("image/jpeg", "image/png"):
                continue
            w = int(ii.get("width", 0))
            h = int(ii.get("height", 0))
            if w < 1000 or h < 600 or w <= h:
                continue
            aspect = w / max(1, h)
            if aspect < 1.15 or aspect > 2.6:
                continue
            meta = ii.get("extmetadata", {})
            lic = str(meta.get("LicenseShortName", {}).get("value", "")).strip()
            if not lic:
                continue
            # Nur freie Lizenzen (CC0 / Public Domain / CC-BY / CC-BY-SA)
            lic_low = lic.lower()
            if not any(ok in lic_low for ok in ("cc0", "public domain", "cc by", "cc-by")):
                continue
            artist_raw = str(meta.get("Artist", {}).get("value", "Wikimedia Commons contributor"))
            # HTML-Tags grob entfernen
            import re
            artist = re.sub(r"<[^>]+>", "", artist_raw).strip()
            artist = " ".join(artist.split())[:120]

            # Qualitäts-Scoring: nahe 16:9 + hohe Auflösung + JPEG bevorzugen
            aspect_penalty = abs(aspect - (16.0 / 9.0))
            score = min(w, 4096) / 1000.0 - aspect_penalty * 2.5
            if "cc0" in lic_low or "public domain" in lic_low:
                score += 0.8
            if w >= 2400:
                score += 1.0

            dl_url = str(ii.get("url", ""))
            thumb_url = str(ii.get("thumburl", ""))
            # Bei riesigen > 12 MB Originalen das 2560px-Thumb bevorzugen, sonst Original
            size_bytes = int(ii.get("size", 0))
            chosen_url = thumb_url if (thumb_url and size_bytes > 10_000_000) else dl_url

            candidates.append(
                {
                    "score": score,
                    "title": title,
                    "url": chosen_url,
                    "description_url": str(ii.get("descriptionurl", "")),
                    "width": w,
                    "height": h,
                    "license": lic,
                    "artist": artist,
                }
            )
        if candidates and max(c["score"] for c in candidates) > 3.5:
            break
        time.sleep(0.25)

    if not candidates:
        return None
    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[0]


def download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    codenames = json.loads((repo_root / "releases" / "codenames.json").read_text(encoding="utf-8"))["animals"]
    masters_dir = repo_root / "wallpapers" / "codenames" / "_masters"
    masters_dir.mkdir(parents=True, exist_ok=True)
    attr_path = masters_dir / "attribution.json"
    attributions: dict[str, Any] = {}
    if attr_path.exists():
        try:
            attributions = json.loads(attr_path.read_text(encoding="utf-8"))
        except Exception:
            attributions = {}

    missing: list[str] = []
    for item in codenames:
        cid = item["codename"].lower()
        target = masters_dir / f"{cid}.jpg"

        if cid in LOCAL_AI_MASTERS and Path(LOCAL_AI_MASTERS[cid]).exists():
            shutil.copy2(LOCAL_AI_MASTERS[cid], target)
            attributions[cid] = {
                "codename": item["codename"],
                "german": item["german"],
                "english": item["english"],
                "source": "Kosmio OS Original Photorealistic Wildlife Render",
                "license": "Kosmio OS Project (CC0 / Public Domain)",
                "artist": "Thomas Müller (itm) — Kosmio OS",
                "url": "",
            }
            print(f"[OK/Local] {item['codename']:<10} ({item['german']}) -> {target.name}")
            continue

        if target.exists() and target.stat().st_size > 40_000 and cid in attributions:
            print(f"[OK/Cache] {item['codename']:<10} ({item['german']}) -> {target.name}")
            continue

        queries = SEARCH_QUERIES.get(cid, [f"{item['english']} wildlife"])
        print(f"[Fetch]    {item['codename']:<10} ({item['german']}) ...")
        best = find_best_commons_photo(queries)
        if not best:
            print(f"  [FEHLER] Kein passendes Foto gefunden für {item['codename']}")
            missing.append(cid)
            continue

        try:
            download_file(best["url"], target)
            attributions[cid] = {
                "codename": item["codename"],
                "german": item["german"],
                "english": item["english"],
                "source": "Wikimedia Commons",
                "title": best["title"],
                "license": best["license"],
                "artist": best["artist"],
                "url": best["description_url"],
                "orig_size": f"{best['width']}x{best['height']}",
            }
            print(f"  -> OK ({best['width']}x{best['height']}, {best['license']}, {target.stat().st_size // 1024} KB)")
        except Exception as exc:
            print(f"  [FEHLER] Download fehlgeschlagen für {item['codename']}: {exc}")
            missing.append(cid)
        time.sleep(0.35)

    attr_path.write_text(json.dumps(attributions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"\nFertig! {len(codenames) - len(missing)}/{len(codenames)} Tier-Master bereit in {masters_dir}")
    if missing:
        print(f"Fehlend: {', '.join(missing)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

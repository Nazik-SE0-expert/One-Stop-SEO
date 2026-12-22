"""Build app/data/places.json.gz, the offline place-name list used to recognise locations in keywords.

Source: GeoNames (https://www.geonames.org, CC BY 4.0): cities15000.txt, admin1CodesASCII.txt, countryInfo.txt.
    python scripts/build_places.py <folder with the three GeoNames files>

Place names that are also ordinary words or first names ("nice", "reading", "mobile", "victoria", "best") are left
out, so "best desert safari" is never read as a place. Small towns whose single-word name is a dictionary word (a
whole word in the all-MiniLM-L6-v2 vocabulary) are left out too."""
from __future__ import annotations

import gzip
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

COMMON = set("""
acre acton adler ajax alexandra alicia allen ama ames ann antony arcadia archway atlantis aurora babu bam banda barking
barry bartlett bath batman bela bend bender bo bowie brandon brent brick bryan buchanan buckley bury bush caldwell
carmichael carson castro centennial centro chu clay colon commonwealth concord concordia confederation conway corona
cypress dalai dali date david davis delgado delta derby edison elizabeth elk enterprise erie florence forest franklin
frederick fuji gao garcia gary george gilbert hamilton hassan hayes highland ho hub hull ina independence ito jackson
jamaica jupiter kai kara kendall kennedy kent kira klein leo lincoln logan lynn male man mango mariana mariano martin
mary mascara mercedes meridian metro mission mobile mojo mora moore moreno most nancy natal nelson newton nice nigel
nikki normal norman norton novi ode orange orion oral palma paradise paramount pau pest plantation reading reservoir
rivera richardson rodriguez rogers roman rugby ruse saga sakura sale samba san sandy santana santos se serra shaping
shelby shoreline sparks split spring springs sunrise sur surprise sutton taylor temple tome tours tracy troy turbo tyler
una union upland uptown van victoria vista wa wayne wedding weston woodland woodlands worms yao yuki best deal buy price
camp home bike game cheap tour guide safari desert beach park garden view hills valley bay port marina city town
central eastern western northern southern north south east west capital coast islands island region district province
state upper lower greater new saint river lake mountain plateau highlands lakes centre center metropolitan federal
national middle little old grand royal golden silver green red white black blue falcon eagle
lion tiger star sun moon palm oasis dune dunes sand sands camel horse
opera museum zoo
""".split())

ALIASES = {  # common names people type for countries (ISO code)
    "usa": "US", "u.s.": "US", "america": "US", "united states of america": "US", "uk": "GB", "britain": "GB",
    "great britain": "GB", "england": "GB", "scotland": "GB", "wales": "GB", "uae": "AE", "emirates": "AE",
    "the emirates": "AE", "ksa": "SA", "saudi": "SA", "holland": "NL", "czechia": "CZ", "korea": "KR",
}


def ascii_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace("-", " ").replace("'", "").split())


def main(src: str) -> None:
    src_dir = Path(src)
    vocab: set[str] = set()
    tok = ROOT / "models" / "all-MiniLM-L6-v2" / "tokenizer.json"
    if tok.exists():
        vocab = set(json.loads(tok.read_text(encoding="utf-8"))["model"]["vocab"])
    places: dict[str, list] = {}

    def add(name: str, cc: str, kind: str, pop: int, admin: str = "") -> None:
        n = ascii_name(name)
        if len(n) < 3 or n in COMMON or not any(ch.isalpha() for ch in n):
            return
        if kind == "city" and " " not in n and n in vocab and pop < 50_000:
            return
        entry = [cc, kind, pop, admin]
        lst = places.setdefault(n, [])
        if entry not in lst:
            lst.append(entry)

    countries = {}
    for line in (src_dir / "countryInfo.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        f = line.split("\t")
        countries[f[0]] = f[4]
        add(f[4], f[0], "country", int(f[7] or 0))
    for alias, cc in ALIASES.items():
        places.setdefault(alias, []).append([cc, "country", 0, ""])
    admin_names = {}
    for line in (src_dir / "admin1CodesASCII.txt").read_text(encoding="utf-8").splitlines():
        code, name, ascii_n, _ = line.split("\t")
        admin_names[code] = ascii_n
        add(ascii_n, code.split(".")[0], "region", 0, code)
    for line in (src_dir / "cities15000.txt").open(encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        cc, admin, pop = f[8], f"{f[8]}.{f[10]}", int(f[14] or 0)
        add(f[2], cc, "city", pop, admin)
        if pop >= 200_000:  # well-known spellings of large cities (Marrakech / Marrakesh, Mumbai / Bombay)
            for alt in f[3].split(","):
                if alt and alt.isascii() and alt.replace(" ", "").replace("-", "").isalpha() and 4 <= len(alt) <= 30:
                    add(alt, cc, "city", pop, admin)
    out = ROOT / "app" / "data" / "places.json.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = {"source": "GeoNames (geonames.org), CC BY 4.0: cities over 15,000 people, first-level regions, countries",
            "countries": countries, "regions": admin_names, "places": places}
    with gzip.open(out, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    print(f"{len(places)} names -> {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])

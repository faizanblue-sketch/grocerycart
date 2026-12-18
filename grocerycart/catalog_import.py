"""Parse the master grocery workbook (or JSON seed) into normalised catalog rows.

Row format: {"main": str, "sub": str, "name": str, "uoms": [unit_name, ...]}
The first unit in "uoms" is the default unit for the item.
"""
import json
import os
import re

# Canonical units: (unit_name, label)
UOMS = [
    ("kg", "Kilogram"), ("g", "Gram"), ("L", "Liter"), ("ml", "Milliliter"),
    ("pcs", "Piece"), ("pack", "Pack"), ("packet", "Packet"), ("box", "Box"),
    ("bottle", "Bottle"), ("can", "Can / Tin"), ("dozen", "Dozen (12 pcs)"),
    ("bunch", "Bunch"), ("set", "Set"), ("jar", "Jar"), ("bag", "Bag"),
    ("punnet", "Punnet"), ("roll", "Roll"), ("tub", "Tub"), ("tube", "Tube"),
    ("tray", "Tray"), ("lbs", "Pound"),
]

_WORD_TO_UNIT = {
    "kilogram": "kg", "kg": "kg", "gram": "g", "g": "g", "liter": "L", "litre": "L",
    "l": "L", "ml": "ml", "piece": "pcs", "pieces": "pcs", "pcs": "pcs", "pack": "pack",
    "packet": "packet", "box": "box", "bottle": "bottle", "can": "can", "tin": "can",
    "dozen": "dozen", "bunch": "bunch", "set": "set", "jar": "jar", "bag": "bag",
    "punnet": "punnet", "roll": "roll", "tub": "tub", "tube": "tube", "tray": "tray",
    "lbs": "lbs", "lb": "lbs",
}

# The source sheet has a few mismatched units (e.g. watermelon in litres). First unit = default.
OVERRIDES = [
    (r"^watermelons?$", ["pcs", "kg"]),
    (r"^toilet tissue", ["pack", "roll", "box"]),
    (r"dinner knives|tea spoons|water tumblers|soda / float|juice glasses", ["set", "pcs", "box"]),
    (r"tea cups", ["set", "box", "pcs"]),
    (r"water jug|pitcher", ["pcs"]),
    (r"glass storage jars|oil & vinegar dispensers", ["pcs", "set"]),
    (r"^canned (red beans|chickpeas)", ["can", "pcs", "pack"]),
    (r"fabric softener|^shampoo|^conditioner", ["bottle", "pcs", "box"]),
    (r"veet", ["tube", "pcs"]),
    (r"^(red chilli|coriander|cumin|turmeric|black pepper|white pepper|cinnamon)$|chilli crushed",
     ["g", "pack", "kg"]),
]

_ITEM_FIXES = {"king": "King Fish"}


def _unit_from_token(tok: str):
    word = re.split(r"[\s(/]", tok.strip().lower())[0]
    return _WORD_TO_UNIT.get(word)


def parse_uoms(recommended: str, alternatives: str):
    out = []
    for part in re.split(r"\s*/\s*", recommended or ""):
        u = _unit_from_token(part)
        if u and u not in out:
            out.append(u)
    # "Bag (5kg/10kg), Packet" -> drop parentheses before splitting
    alt = re.sub(r"\([^)]*\)", "", alternatives or "")
    for part in alt.split(","):
        u = _unit_from_token(part)
        if u and u not in out:
            out.append(u)
    return out


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name or "")).strip().rstrip(".").strip()
    return _ITEM_FIXES.get(name.lower(), name)


def normalise_rows(raw_rows):
    """raw_rows: iterable of (main, sub, name, recommended_uom, alternative_uom)."""
    seen, rows = set(), []
    for main, sub, name, rec, alt in raw_rows:
        main, sub, name = (str(main or "").strip(), str(sub or "").strip(), clean_name(name))
        if not (main and name):
            continue
        sub = sub or main
        key = (main.lower(), sub.lower(), name.lower())
        if key in seen:
            continue
        seen.add(key)
        uoms = parse_uoms(rec, alt)
        for pat, units in OVERRIDES:
            if re.search(pat, name.lower()):
                uoms = list(units)
                break
        rows.append({"main": main, "sub": sub, "name": name, "uoms": uoms or ["pcs"]})
    return rows


def parse_workbook(path_or_file):
    """Read the 'Master Grocery List' sheet. Needs openpyxl."""
    from openpyxl import load_workbook
    wb = load_workbook(path_or_file, read_only=True, data_only=True)
    ws = wb["Master Grocery List"] if "Master Grocery List" in wb.sheetnames else wb.worksheets[0]
    header_found, raw = False, []
    for r in ws.iter_rows(values_only=True):
        if not header_found:
            if r and any(str(c or "").strip().lower() == "main category" for c in r):
                header_found = True
            continue
        if len(r) >= 4 and r[1] and r[3]:
            raw.append((r[1], r[2], r[3], r[4] if len(r) > 4 else "", r[5] if len(r) > 5 else ""))
    if not header_found:
        raise ValueError("Header row with 'Main Category' not found.")
    return normalise_rows(raw)


def load_seed(base_dir):
    with open(os.path.join(base_dir, "seed", "seed_data.json"), encoding="utf-8") as fh:
        return json.load(fh)["rows"]


if __name__ == "__main__":  # regenerate seed JSON from the workbook
    base = os.path.dirname(os.path.abspath(__file__))
    rows = parse_workbook(os.path.join(base, "seed", "Master_Grocery_List_with_UOM.xlsx"))
    with open(os.path.join(base, "seed", "seed_data.json"), "w", encoding="utf-8") as fh:
        json.dump({"rows": rows}, fh, ensure_ascii=False, indent=0)
    print(f"{len(rows)} items written")

"""Build data/parts/*.csv (parts and specs) from a BuildCores OpenDB download.

Usage: python3 tools/build_parts.py OPENDB_DIR

Use OpenDB commit 2ec94628 (ODC-By 1.0). Do not use a later version: from
October 2026 it is non-commercial only. Prices are separate: see pcbuilder/prices.py
"""
import csv
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data"
SOCKETS = {"LGA 1155", "LGA 1150", "LGA 1151", "LGA 1200", "LGA 1700", "LGA 1851", "AM4", "AM5"}
INTEL_ARCH = {"Sandy Bridge": 2, "Ivy Bridge": 3, "Haswell": 4, "Haswell Refresh": 4, "Broadwell": 5, "Skylake": 6,
              "Kaby Lake": 7, "Comet Lake": 10, "Rocket Lake": 11, "Alder Lake": 12, "Raptor Lake": 13}


def load(root, category):
    for path in sorted((root / "open-db" / category).glob("*.json")):
        yield json.loads(path.read_text())


def base(r):
    meta = r["metadata"]
    ids = r.get("identifiers") or {}
    asin = next((x["source_product_id"] for x in ids.get("retailer_listings") or []
                 if x.get("source") == "amazon" and x.get("channel") in ("uk", "gb")), "")
    mpns = {i["value"] for i in ids.get("identifiers") or [] if i["type"] == "mpn"} | set(meta.get("part_numbers") or [])
    eans = {i["value"] for i in ids.get("identifiers") or [] if i["type"] != "mpn"}
    return {"id": r["opendb_id"], "brand": meta.get("manufacturer") or "", "name": meta["name"].strip(),
            "mpn": "|".join(sorted(m.strip() for m in mpns if m.strip())), "ean": "|".join(sorted(eans)), "amazon_uk": asin}


def socket(r):
    return (r.get("socket") or "").replace("LGA 1151v2", "LGA 1151").replace("LGA 1151V2", "LGA 1151")


def generation(r):
    """The CPU's generation, worded as in chipset_support.csv. Blank if unsure."""
    name, arch = r["metadata"]["name"], r["microarchitecture"]
    if r["socket"].startswith("AM"):
        return arch if arch.startswith(("Zen", "Excavator")) else "Zen 4" if re.search(r"Ryzen \d 8\d{3}", name) else ""
    if "Core Ultra" in name:
        return "Core Ultra 200 Plus" if "Plus" in name else "Core Ultra 200"
    m = re.search(r"\bi[3579][ -](\d{4,5})", name)
    if m:
        return f"Intel {m[1][:-3]}"
    if re.search(r"Pentium Gold G5[456]00", name):
        return "Intel 8"
    return f"Intel {INTEL_ARCH[arch]}" if arch in INTEL_ARCH else ""


def num(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0


def cpu(r):
    s = r["specifications"]
    if socket(r) not in SOCKETS or re.search(r"OEM|Tray|EPYC|Xeon", r["metadata"]["name"]):
        return None
    graphics = (s.get("integratedGraphics") or {}).get("model")
    return {"socket": socket(r), "generation": generation(r), "year": r["metadata"].get("releaseYear") or "", "cores": r["cores"]["total"], "threads": r["cores"]["threads"],
            "boost_ghz": r["clocks"]["performance"].get("boost"), "tdp_w": s["tdp"],
            "max_power_w": s.get("ppt") or "", "has_graphics": int(graphics not in (None, "", "None")),
            "cooler_included": int(bool(s.get("includesCooler"))),
            "ram_types": "|".join((s.get("memory") or {}).get("types") or [])}


def gpu(r):
    if not (num(r.get("length")) and num(r.get("tdp"))):
        return None
    p = r.get("power_connectors") or {}
    return {"chipset": re.sub(r"(\d) GB$", r"\1GB", r["chipset"]), "memory_gb": r["memory"], "length_mm": r["length"],
            "tdp_w": r["tdp"], "pins_8": int(num(p.get("pcie_8_pin")) + num(p.get("pcie_6_pin"))),
            "pins_16": int(num(p.get("pcie_12VHPWR")) + num(p.get("pcie_12V_2x6")))}


def motherboard(r):
    if socket(r) not in SOCKETS or not r.get("memory"):
        return None
    m2 = [s for s in r.get("m2_slots") or [] if "PCIe" in str(s.get("interface"))]
    return {"socket": socket(r), "chipset": r.get("chipset") or "", "form_factor": r.get("form_factor") or "",
            "ram_type": r["memory"].get("ram_type") or "", "ram_slots": r["memory"].get("slots") or "",
            "ram_max_gb": r["memory"].get("max") or "", "m2_slots": len(m2),
            "wifi": int(bool(re.search(r"wi-?fi|\bax\b|\bac\b", r["metadata"]["name"], re.I)))}


def ram(r):
    if r["ram_type"] not in ("DDR3", "DDR4", "DDR5") or not re.match(r"2[48][08]-pin DIMM", r.get("form_factor") or ""):
        return None
    if r.get("ecc") != "Non-ECC" or r.get("registered") != "Unbuffered":
        return None
    return {"ram_type": r["ram_type"], "capacity_gb": r["capacity"], "sticks": r["modules"]["quantity"],
            "speed": r["speed"], "cas": r.get("cas_latency") or ""}


def storage(r):
    if not r.get("nvme") or r.get("form_factor") != "M.2-2280":
        return None
    return {"capacity_gb": r["capacity"], "interface": r["interface"]}


def psu(r):
    c = r.get("connectors") or {}
    if r.get("form_factor") != "ATX" or not r.get("efficiency_rating"):
        return None
    return {"wattage": r["wattage"], "efficiency": r["efficiency_rating"], "modular": r.get("modular") or "",
            "length_mm": r.get("length") or "", "pins_8": int(num(c.get("pcie_6_plus_2_pin"))),
            "pins_16": int(num(c.get("pcie_12vhpwr")) + num(c.get("pcie_12v_2x6")))}


def case(r):
    if not (num(r.get("max_video_card_length")) and num(r.get("max_cpu_cooler_height"))):
        return None
    psu_types = r.get("supported_power_supply_form_factors") or []
    if psu_types and "ATX" not in psu_types or "Tower" not in (r.get("form_factor") or ""):
        return None
    return {"type": r["form_factor"], "boards": "|".join(r.get("supported_motherboard_form_factors") or []),
            "max_gpu_mm": r["max_video_card_length"], "max_cooler_mm": r["max_cpu_cooler_height"],
            "colour": "|".join(r.get("color") or [])}


def cooler(r):
    sockets = [s for s in r.get("cpu_sockets") or [] if s in SOCKETS]
    radiator = num(r.get("radiator_size"))
    if not sockets or not (radiator if r.get("water_cooled") else num(r.get("height"))):
        return None
    return {"sockets": "|".join(sockets), "water": int(bool(r.get("water_cooled"))),
            "height_mm": "" if r.get("water_cooled") else r["height"], "radiator_mm": int(radiator) or ""}


CATEGORIES = {"cpu": ("CPU", cpu), "gpu": ("GPU", gpu), "motherboard": ("Motherboard", motherboard), "ram": ("RAM", ram),
              "storage": ("Storage", storage), "psu": ("PSU", psu), "case": ("PCCase", case), "cooler": ("CPUCooler", cooler)}


def main(opendb):
    (OUT / "parts").mkdir(parents=True, exist_ok=True)
    for cat, (folder, convert) in CATEGORIES.items():
        parts = {}
        for r in load(opendb, folder):
            specs = convert(r)
            if specs:
                row = base(r) | specs
                kept = parts.setdefault(row["name"].lower(), row)
                if kept is not row:  # same product listed twice: keep every code it is sold under
                    for code in ("mpn", "ean"):
                        kept[code] = "|".join(sorted(set(kept[code].split("|")) | set(row[code].split("|")) - {""})).strip("|")
        rows = sorted(parts.values(), key=lambda p: (p["brand"].lower(), p["name"].lower()))
        with open(OUT / "parts" / f"{cat}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
        print(f"{cat:12} {len(rows):5} parts")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

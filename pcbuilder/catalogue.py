"""Loads parts, prices and performance scores from data/ for one country."""
import csv
import json
import re
from pathlib import Path
from urllib.parse import quote_plus

DATA = Path(__file__).resolve().parent.parent / "data"
CATEGORIES = ("cpu", "gpu", "motherboard", "ram", "storage", "psu", "case", "cooler")
TEXT = {"id", "brand", "name", "mpn", "ean", "amazon_uk", "chipset", "form_factor", "ram_type", "interface",
        "efficiency", "modular", "type", "colour", "socket", "generation"}
LISTS = {"ram_types", "boards", "sockets"}

# To add a country: its currency, a usual budget, its shops' search pages, and how US prices become estimates.
# "uplift" is local price / US price after converting currency, taxes included. GB is just 20% VAT. IN and LK are
# medians from about 15 parts each at Vedant Computers and Nanotek on 2026-12-18: small samples, so recheck them.
COUNTRIES = {
    "GB": {"name": "United Kingdom", "currency": "GBP", "symbol": "£", "budget": 1500, "uplift": {"gpu": 1.2, "other": 1.2},
           "estimate": "worked out from recent US shop prices, plus 20% VAT", "shops": {
        "Amazon UK": "https://www.amazon.co.uk/s?k={}", "Scan": "https://www.scan.co.uk/search?q={}",
        "Ebuyer": "https://www.ebuyer.com/search?q={}", "CCL": "https://www.cclonline.com/search/?q={}",
        "eBay UK": "https://www.ebay.co.uk/sch/i.html?_nkw={}", "Google Shopping": "https://www.google.com/search?tbm=shop&gl=uk&q={}"}},
    "US": {"name": "United States", "currency": "USD", "symbol": "$", "budget": 1500, "uplift": {"gpu": 1, "other": 1},
           "estimate": "", "shops": {
        "Amazon": "https://www.amazon.com/s?k={}", "Newegg": "https://www.newegg.com/p/pl?d={}",
        "Micro Center": "https://www.microcenter.com/search/search_results.aspx?Ntt={}",
        "Best Buy": "https://www.bestbuy.com/site/searchpage.jsp?st={}",
        "eBay": "https://www.ebay.com/sch/i.html?_nkw={}", "Google Shopping": "https://www.google.com/search?tbm=shop&gl=us&q={}"}},
    "IN": {"name": "India", "currency": "INR", "symbol": "₹", "budget": 175000, "uplift": {"gpu": 1.4, "other": 1.25},
           "estimate": "worked out from recent US shop prices, adjusted using a small sample of Indian shop prices", "shops": {
        "Amazon India": "https://www.amazon.in/s?k={}", "Flipkart": "https://www.flipkart.com/search?q={}",
        "Vedant": "https://www.vedantcomputers.com/index.php?route=product/search&search={}",
        "PrimeABGB": "https://www.primeabgb.com/?post_type=product&s={}",
        "MD Computers": "https://mdcomputers.in/?route=product/search&search={}",
        "Google Shopping": "https://www.google.com/search?tbm=shop&gl=in&q={}"}},
    "LK": {"name": "Sri Lanka", "currency": "LKR", "symbol": "Rs ", "budget": 650000, "uplift": {"gpu": 1.6, "other": 1.2},
           "estimate": "worked out from recent US shop prices, adjusted using a small sample of Sri Lankan shop prices", "shops": {
        "Nanotek": "https://www.nanotek.lk/search?q={}", "Daraz": "https://www.daraz.lk/catalog/?q={}",
        "Google": "https://www.google.com/search?gl=lk&q={}+price+Sri+Lanka"}},
}


def read(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def convert(row):
    """Numbers become floats, blanks become None, 'a|b' lists become sets."""
    out = {}
    for key, value in row.items():
        if key in LISTS:
            out[key] = set(value.split("|")) if value else set()
        elif key in TEXT:
            out[key] = value
        else:
            out[key] = float(value) if value else None
    return out


def all_parts(category, data=DATA):
    """Every part in a category, priced or not."""
    return [convert(r) for r in read(data / "parts" / f"{category}.csv")]


def exchange_rate(country, data=DATA):
    """How much one US dollar is worth in the country's currency."""
    return json.loads((data / "exchange.json").read_text())["rates"][COUNTRIES[country]["currency"]]


def price_level(country, data=DATA):
    """What a part that costs 1 dollar in the US roughly costs here."""
    return exchange_rate(country, data) * COUNTRIES[country]["uplift"]["other"]


def every_part(data=DATA):
    """{category: {name: part}} for all parts, priced or not, with speed scores where we have them."""
    cpu = {r["name"]: r for f in ("cpu_scores_older", "cpu_scores") for r in read(data / f"{f}.csv")}
    gpu = {(r["chipset"], int(r["memory_gb"])): r for f in ("gpu_scores_older", "gpu_scores") for r in read(data / f"{f}.csv")}
    parts = {c: {p["name"]: p | {"category": c} for p in all_parts(c, data)} for c in CATEGORIES}
    for p in parts["cpu"].values():
        if r := cpu.get(p["name"]):
            p |= {"gaming": float(r["gaming"]), "multi": float(r["multi"])}
    for p in parts["gpu"].values():
        if r := gpu.get((p["chipset"], int(p["memory_gb"]))):
            p["score"] = float(r["score"])
    return parts


def find_prices(country, data=DATA):
    """{part id: {price, kind, store, url, checked_on, others}}. 
    Kind is "shop" (real), "estimate" (from US shops), "maker" (from the maker's list price) or "guess" (ours).
    A part that is missing has no price we can stand behind."""
    uplift, rate, found = COUNTRIES[country]["uplift"], exchange_rate(country, data), {}
    offers = read(data / "offers.csv")
    for file, kind in (("launch_prices", "maker"), ("manual_prices", "guess")):
        for r in read(data / f"{file}.csv"):
            found[r["part_id"]] = {"price": round(float(r["USD"]) * rate * uplift["other"], 2), "kind": kind, "store": "",
                                   "url": "", "checked_on": r["checked_on"], "others": []}
    if country != "US":
        for o in offers:
            if o["country"] == "US":
                found[o["part_id"]] = {"price": round(float(o["price"]) * rate * uplift.get(o["category"], uplift["other"]), 2), "kind": "estimate", "store": "",
                                       "url": "", "checked_on": o["checked_on"], "others": []}
    shops = {}
    for o in offers:
        if o["country"] == country:
            shops.setdefault(o["part_id"], []).append(o)
    for part, rows in shops.items():
        rows = sorted(({"price": float(o["price"]), "store": o["store"], "url": o["url"], "checked_on": o["checked_on"]}
                       for o in rows), key=lambda o: o["price"])
        found[part] = rows[0] | {"kind": "shop", "others": rows[1:4]}
    return found


def load(country="GB", data=DATA):
    """Return {category: [parts we have a price for]}."""
    prices, parts = find_prices(country, data), {}
    for cat in CATEGORIES:
        parts[cat] = [p | prices[p["id"]] | {"category": cat} for p in all_parts(cat, data) if p["id"] in prices]
    cpu = {r["name"]: {"gaming": float(r["gaming"]), "multi": float(r["multi"])} for r in read(data / "cpu_scores.csv")}
    gpu = {(r["chipset"], int(r["memory_gb"])): float(r["score"]) for r in read(data / "gpu_scores.csv")}
    parts["cpu"] = [p | cpu[p["name"]] for p in parts["cpu"] if p["name"] in cpu]
    parts["gpu"] = [p | {"score": gpu[p["chipset"], int(p["memory_gb"])]}
                    for p in parts["gpu"] if (p["chipset"], int(p["memory_gb"])) in gpu]
    return parts


def shop_links(part, country):
    """Search links for each shop. Part numbers find the exact product; CPUs are easier by name."""
    codes = [c.strip() for c in part["mpn"].split("|") if c.strip() and len(c) < 32]
    if country in ("IN", "LK"):  # shop searches here rarely find part numbers, so use short model names
        term = part["chipset"] if part["category"] == "gpu" else " ".join(part["name"].split()[:3])
        if part["category"] == "cpu":
            term = re.sub(r"^(Intel Core i\d|Intel Core|AMD) ", "", part["name"])
    else:
        term = part["name"] if part["category"] in ("cpu", "cooler") or not codes else f"{part['brand']} {codes[0]}"
    return [{"shop": shop, "url": url.format(quote_plus(term))} for shop, url in COUNTRIES[country]["shops"].items()]

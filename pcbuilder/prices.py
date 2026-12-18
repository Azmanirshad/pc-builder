"""Collects prices and saves them to data/offers.csv.

    python3 -m pcbuilder.prices                  update now
    python3 -m pcbuilder.prices --from DIR ...   load saved Pricify weeks (folders of .json files)

Sources
  Pricify   Weekly US prices, CC BY 4.0. No account needed.
  Awin      Real UK shop feeds. Set AWIN_FEED_URLS to the download links made in
            Awin's "Create-a-Feed", separated by spaces. The links contain a
            private key: keep them out of git and out of error messages.
"""
import csv
import gzip
import io
import json
import os
import re
import ssl
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import certifi

DATA = Path(__file__).resolve().parent.parent / "data"
FIELDS = ["part_id", "category", "country", "store", "price", "currency", "url", "source", "checked_on"]
KEEP_DAYS = 28
PRICIFY = "https://raw.githubusercontent.com/pricify-ai/pc-hardware-prices/main/latest/json/{}.json"
PRICIFY_SITES = ("cpu.live", "rtx.live", "vga.live", "motherboards.live", "rams.live", "ssd.live", "psu.live", "pccase.live")
PRICIFY_CATEGORIES = {"cpu": "cpu", "gpu": "gpu", "mobo": "motherboard", "ram": "ram", "ssd": "storage", "psu": "psu", "case": "case"}
EXCHANGE = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json"  # CC0, daily
CURRENCIES = ("USD", "GBP", "INR", "LKR")
CATEGORIES = ("cpu", "gpu", "motherboard", "ram", "storage", "psu", "case", "cooler")


def code(text):
    """Part numbers and barcodes are written many ways: compare letters and digits only."""
    text = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    return text.lstrip("0") if text.isdigit() else text


def part_index(data=DATA):
    """{(category, code): part id}. Codes shared by different products are dropped as unsafe."""
    index, clash = {}, set()
    for cat in CATEGORIES:
        with open(data / "parts" / f"{cat}.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                for raw in f"{row['mpn']}|{row['ean']}".split("|"):
                    key = cat, code(raw)
                    if len(key[1]) >= 5 and index.setdefault(key, row["id"]) != row["id"]:
                        clash.add(key)
    return {k: v for k, v in index.items() if k not in clash}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "pc-price-updater"})
    with urllib.request.urlopen(request, timeout=60, context=ssl.create_default_context(cafile=certifi.where())) as r:
        return r.read()


def from_pricify(doc, index):
    for p in doc["products"]:
        cat = PRICIFY_CATEGORIES.get(p["category"])
        part = index.get((cat, code(p["part_number"]))) or index.get((cat, code(p["upc"])))
        if part and p.get("week_close") and p.get("retailers_in_stock_end"):
            last_day = max((d["date"] for d in p.get("daily") or []), default=doc["to"])
            yield dict(part_id=part, category=cat, country="US", store=p["lowest_store_end"], price=p["week_close"],
                       currency="USD", url=p["url"], source="Pricify", checked_on=min(last_day, doc["to"]))


def from_awin(raw, index, today):
    """Awin lets you choose columns, so accept each of the names it uses."""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "replace"))):
        def first(*names):
            return next((row[n].strip() for n in names if row.get(n)), "")
        if first("in_stock") in ("0", "no", "false") or first("currency") not in ("", "GBP"):
            continue
        codes = [code(first("ean", "product_GTIN")), code(first("mpn"))]
        try:
            price = float(first("search_price", "price").replace("£", "").replace(",", ""))
        except ValueError:
            continue
        found = next(((c, index[c, x]) for x in codes for c in CATEGORIES if (c, x) in index), None)
        if found and price >= 5:
            yield dict(part_id=found[1], category=found[0], country="GB", store=first("merchant_name") or "UK shop", price=price,
                       currency="GBP", url=first("aw_deep_link", "deep_link", "merchant_deep_link"), source="Awin", checked_on=today)


def read_offers(data=DATA):
    path = data / "offers.csv"
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def merge(old, new):
    """Newest price per part, country, source and shop, dropping anything too old."""
    offers = {}
    for o in sorted([*old, *new], key=lambda o: o["checked_on"]):
        # Pricify names only the cheapest store, which changes weekly: keep one row per part.
        shop = "" if o["source"] == "Pricify" else o["store"]
        offers[o["part_id"], o["country"], o["source"], shop] = o
    newest = max((o["checked_on"] for o in offers.values()), default="")
    limit = (date.fromisoformat(newest) - timedelta(days=KEEP_DAYS)).isoformat() if newest else ""
    return sorted((o for o in offers.values() if o["checked_on"] >= limit),
                  key=lambda o: (o["country"], o["category"], o["part_id"], o["store"]))


def save(path, write):
    """Write to a temporary file first, so the site never reads a half-written one."""
    temp = path.with_suffix(".tmp")
    with open(temp, "w", newline="", encoding="utf-8") as f:
        write(f)
    os.replace(temp, path)


def update(data=DATA, folders=()):
    """Fetch every source. One failing source never removes the others' prices. Returns messages."""
    index, new, log = part_index(data), [], []
    if folders:
        for folder in folders:
            for path in sorted(Path(folder).glob("*.json")):
                new += from_pricify(json.loads(path.read_text()), index)
    else:
        for site in PRICIFY_SITES:
            try:
                new += from_pricify(json.loads(fetch(PRICIFY.format(site))), index)
            except Exception as e:
                log.append(f"Pricify {site} failed: {type(e).__name__}")
        for number, url in enumerate(os.environ.get("AWIN_FEED_URLS", "").split(), 1):
            try:
                new += from_awin(fetch(url), index, date.today().isoformat())
            except Exception as e:  # never print the link: it holds the key
                log.append(f"Awin feed {number} failed: {type(e).__name__}")
    try:
        rate = json.loads(fetch(EXCHANGE))
        fx = {"date": rate["date"], "rates": {c: float(rate["usd"][c.lower()]) for c in CURRENCIES}}
        if min(fx["rates"].values()) <= 0:
            raise ValueError("bad rate")
        save(data / "exchange.json", lambda f: json.dump(fx, f))
    except Exception as e:
        log.append(f"Exchange rate failed, keeping the old one: {type(e).__name__}")

    offers = merge(read_offers(data), new)

    def write(f):
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(offers)
    if new:
        save(data / "offers.csv", write)
    return [f"{len(new)} prices fetched, {len(offers)} kept.", *log]


if __name__ == "__main__":
    print("\n".join(update(folders=sys.argv[2:] if sys.argv[1:2] == ["--from"] else ())))

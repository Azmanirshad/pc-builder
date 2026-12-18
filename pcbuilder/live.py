"""Live price search: what does this exact part cost right now, in this country?

    python3 -m pcbuilder.live GB 20      test 20 parts and report how well it did

Uses serper.dev (Google results as data). Set SERPER_API_KEY in .env.
  UK, US, India: Google Shopping, which lists the shop and price. 2 credits a part.
  Sri Lanka: Google Shopping is not available there, so we read prices from
  normal search results on .lk shops. 1 credit a part, and less complete.

No AI reads the prices, so none can be made up. A listing only counts if its title
is clearly the same product. When unsure we say "not found".
"""
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlparse

import certifi

KEEP_SECONDS = 6 * 60 * 60  # reuse a result for this long instead of paying again
CREDITS = {"GB": 2, "US": 2, "IN": 2, "LK": 1}
MONEY = {
    "GB": re.compile(r"£\s?([\d,]+(?:\.\d\d)?)"),
    "US": re.compile(r"(?<![A-Z])\$\s?([\d,]+(?:\.\d\d)?)"),
    "IN": re.compile(r"(?:₹|\bRs\.?|\bINR)\s?([\d,]+(?:\.\d\d)?)", re.I),
    "LK": re.compile(r"(?:\bRs\.?|\bLKR|රු\.?)\s?([\d,]{4,}(?:\.\d\d)?)|([\d,]{4,}(?:\.\d\d)?)\s?LKR\b", re.I),
}
NOT_NEW_OR_NOT_THE_PART = re.compile(
    r"\b(USED|REFURB\w*|RENEWED|PRE ?OWNED|SECOND HAND|OPEN BOX|FOR PARTS|FAULTY|LAPTOP|NOTEBOOK|BUNDLE|COMBO|BAREBONES?|"
    r"GAMING PC|DESKTOP PC|GAMING DESKTOP|GAMING COMPUTER|PREBUILT|PRE BUILT|WATER ?BLOCK|BACKPLATE|BRACKET|REPLACEMENT|"
    r"BOX ONLY|TRAY|OEM)\b")
CHIP = re.compile(r"\b(RTX|GTX|RX|ARC) ?([AB]?\d{3,4}) ?(TI SUPER|TI|SUPER|XTX|XT|GRE)?\b")
# Words that say nothing about which model it is.
NOISE = set("""ATX MICRO MINI ITX EATX MID FULL TOWER CASE CERTIFIED FULLY SEMI NON MODULAR BLACK WHITE SILVER RED GREY GRAY GREEN BLUE
    SSD NVME M PCIE GEN GOLD BRONZE PLATINUM TITANIUM AIR COOLER CPU DESKTOP MEMORY RAM KIT GAMING GRAPHICS CARD GEFORCE RADEON ARC
    MOTHERBOARD POWER SUPPLY PSU OVERCLOCKED OC TRIPLE DUAL SINGLE FAN AMD INTEL NVIDIA LOW PROFILE THE AND OF FOR PROCESSOR DIMM
    UDIMM INTERNAL TEMPERED GLASS SIDE PANEL MESH FRONT USB PC COMPUTER EDITION GB TB G CHANNEL HEATSINK SOCKET CHIPSET SERIES
    SOLID STATE DRIVE VIDEO NEW X W WITH PORT CERTIFICATION MHZ MT S XMP EXPO ACTIVE""".split())
NOISE_NUMBERS = re.compile(r"LGA\d+|AM[45]|C?L?\d\d?|X\d|PCIE?\d*|PC\d|PS5|20[12]\d|2280|G?DDR\d\w*|\d+(GB?|TB|MHZ)|\dX\d+GB?|ATX\d+|GEN\d")
# Words that make it a different model or price: the listing must have them exactly when our part does.
VARIANTS = set("""II III IV V2 V3 PRO MAX PLUS SE EVO ELITE WIFI WIFI7 WIFI6E ARGB XL LITE WHITE ICE PZ SFF HEATSINK FLOW RS
    TOMAHAWK MORTAR EAGLE STEALTH CARBON EDGE ACE HERO EXTREME FORMULA STRIX TUF PRIME PROART AORUS STEEL TAICHI PHANTOM RIPTIDE
    ROYAL NEO LX RENEGADE BEAST VENOM ULTRA""".split())


class LiveError(Exception):
    """The search could not run. The message is safe to show to the user."""


def ready():
    return bool(os.environ.get("SERPER_API_KEY"))


def tidy(text):
    """Capitals and spaces only, so "Wi-Fi", "WIFI", "i5-14600KF" and "i5 14600KF" compare equal."""
    text = re.sub(r"\bWI[- ]?FI\b", "WIFI", text.upper())
    text = re.sub(r"\bWF7\b", "WIFI7", text)
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()


def phrases(words):
    """Every run of up to six words joined up, so "HS 420" matches HS420 but A650GLS does not match A650GL."""
    return {"".join(words[i:i + n]) for i in range(len(words)) for n in range(1, 7)}


def short_name(part):
    """The name without the sales text: "... with Tempered Glass Side Panel and USB 3.2"."""
    return re.split(r"\bwith\b", part["name"])[0].strip()


def same_product(part, title):
    """Is this listing clearly this exact part?"""
    t = tidy(title)
    if NOT_NEW_OR_NOT_THE_PART.search(t):
        return False
    words, name = set(t.split()), tidy(short_name(part))
    category, joined = part["category"], phrases(t.split())

    if category == "cpu":
        model = next((w for w in reversed(name.split()) if re.fullmatch(r"\d{3,5}[A-Z0-9]{0,4}", w)), None)
        other_parts = re.search(r"\b(RTX|GTX|SSD|MOTHERBOARD|MAINBOARD)\b|\b[ABXZH]\d{3}M?\b", t)
        return bool(model and model in words and not other_parts and ("PLUS" in name.split()) == ("PLUS" in words))

    # Specs must never disagree.
    if category == "gpu":
        ours, theirs = CHIP.search(tidy(part["chipset"])), CHIP.search(t)
        if not ours or not theirs or ours.groups() != theirs.groups():
            return False
        sizes = {int(n) for n in re.findall(r"\b(\d{1,2}) ?GB?\b", t)}
        if sizes and int(part["memory_gb"]) not in sizes:
            return False
        name, t = CHIP.sub(" ", name), CHIP.sub(" ", t)
    elif category == "ram":
        size, sticks, cas = int(part["capacity_gb"]), int(part["sticks"]), re.search(r"\bC(?:L ?)?(\d\d)\b", t)
        kit = re.search(r"\b(\d) ?X ?(\d+) ?GB?\b", t)
        if f"{size}GB" not in joined or part["ram_type"] not in joined or not re.search(rf"(?<!\d){part['speed']:.0f}(?!\d)", t):
            return False
        if kit and (int(kit[1]), int(kit[2])) != (sticks, size // sticks) or not kit and sticks > 1:
            return False
        if cas and part["cas"] and int(cas[1]) != int(part["cas"]) or re.search(r"\bECC\b|RDIMM|SODIMM|SO DIMM", t):
            return False
        name = re.sub(rf"\b{part['speed']:.0f}\w*\b", " ", name)
    elif category == "storage":
        size = int(part["capacity_gb"])
        names = {f"{size}GB", f"{round(size / 1000)}TB"} if size >= 900 else {f"{size}GB"}
        if not names & joined:
            return False
    elif category == "psu":
        watts = {int(n) for n in re.findall(r"\b(\d{3,4}) ?W\b", t)}
        if watts and int(part["wattage"]) not in watts:
            return False
        name = re.sub(r"\b\d{3,4}W\b", " ", name)
    elif category == "motherboard" and re.search(r"\bDDR(?!" + part["ram_type"][-1] + r")\d", t):
        return False

    full, title_words = set(tidy(part["name"]).split()), set(t.split())
    lit = {"RGB"} if category in ("ram", "case") else set()
    if full & (VARIANTS | lit) != title_words & (VARIANTS | lit):
        return False
    if {"BLACK", "WHITE"} <= (full | title_words) and "WHITE" not in full & title_words:
        return False

    codes = [tidy(c).replace(" ", "") for c in part["mpn"].split("|")]
    if any(len(c) >= 7 and re.search(r"\d", c) and c in joined for c in codes):
        return True

    def model_words(text):
        return [w for w in text.split() if w not in NOISE and not NOISE_NUMBERS.fullmatch(w) and w != brand]
    brand = (tidy(part["brand"]) or name).split()[0]
    key = model_words(name)
    if brand not in joined:
        return False
    if not key:  # nothing but the brand to go on: the listing must not name another model either
        return not model_words(t)
    return all(w in joined for w in key)


def read_price(text, country):
    """The one price in this text, or None if there is none or more than one."""
    found = {float(next(g for g in m if g).replace(",", "")) for m in
             ([g for g in match.groups() if g] for match in MONEY[country].finditer(text)) if m}
    return found.pop() if len(found) == 1 else None


def pick(part, country, answer, expected=None):
    """The cheapest listing we trust, with up to three others. None if there is none."""
    listings = []
    if country == "LK":
        for r in answer.get("organic") or []:
            host = (urlparse(r.get("link") or "").hostname or "").removeprefix("www.")
            if host.endswith(".lk"):
                listings.append((r.get("title") or "", host, f"{r.get('title') or ''} {r.get('snippet') or ''}", r["link"]))
    else:
        for r in answer.get("shopping") or []:
            listings.append((r.get("title") or "", r.get("source") or "", r.get("price") or "", r.get("link") or ""))
    good = {}
    for title, store, text, url in listings:
        price = None if re.search(r"/ ?mo|month|used|refurb", text, re.I) else read_price(text, country)
        if not price or not store or not url.startswith("https://") or not same_product(part, title):
            continue
        if expected and not 0.4 * expected <= price <= 2.5 * expected:
            continue  # too good or too bad to be the same thing
        if store not in good or price < good[store]["price"]:
            good[store] = {"price": price, "store": store, "url": url, "title": title}
    best = sorted(good.values(), key=lambda g: g["price"])
    return best[0] | {"others": best[1:4]} if best else None


def ask(part, country):
    """One paid search."""
    words = short_name(part).split()[:9]
    kind = "search" if country == "LK" else "shopping"
    body = {"q": " ".join(words) + (" price" if country == "LK" else ""), "gl": country.lower(), "hl": "en"}
    request = urllib.request.Request(
        f"https://google.serper.dev/{kind}", json.dumps(body).encode(),
        {"X-API-KEY": os.environ["SERPER_API_KEY"], "Content-Type": "application/json", "User-Agent": "pc-price-search"})
    with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as r:
        return json.loads(r.read())


class Search:
    """Runs searches, remembers results for a few hours and stops at a daily limit."""

    def __init__(self, ask=ask):
        self.ask, self.lock = ask, threading.Lock()
        self.saved, self.day, self.spent = {}, None, 0

    def left(self):
        today = date.today()
        if self.day != today:
            self.day, self.spent = today, 0
        return int(os.environ.get("LIVE_DAILY_CREDITS") or 300) - self.spent

    def prices(self, wanted, country):
        """wanted is [(part, expected price or None)]. Returns {part id: result or None}."""
        if not ready():
            raise LiveError("Live price search is not switched on yet.")
        now, out, todo = time.time(), {}, []
        for part, expected in wanted:
            kept = self.saved.get((part["id"], country))
            if kept and now - kept[0] < KEEP_SECONDS:
                out[part["id"]] = kept[1]
            else:
                todo.append((part, expected))
        with self.lock:  # take the credits before searching, so two visitors cannot both pass the limit
            if len(todo) * CREDITS[country] > self.left():
                raise LiveError("Live price search has reached its limit for today. Please try again tomorrow.")
            self.spent += len(todo) * CREDITS[country]

        def one(job):
            part, expected = job
            try:
                return part["id"], pick(part, country, self.ask(part, country), expected)
            except urllib.error.HTTPError as e:
                return part["id"], LiveError(f"search service error {e.code}")
            except (OSError, ValueError) as e:
                return part["id"], LiveError(type(e).__name__)
        if todo:
            with ThreadPoolExecutor(4) as pool:
                done = dict(pool.map(one, todo))
            failed = [r for r in done.values() if isinstance(r, LiveError)]
            if failed:
                print("Live search problems:", *{str(f) for f in failed}, flush=True)
            if len(failed) == len(wanted):
                raise LiveError("Live price search is not working right now. Please try again later.")
            for part_id, result in done.items():
                if not isinstance(result, LiveError):
                    self.saved[part_id, country] = now, result
                    out[part_id] = result
        return out


def test(country, count):
    """Search a spread of parts and show each match, so a person can judge it."""
    from statistics import median

    from .catalogue import CATEGORIES, load
    parts = load(country)
    spread = []
    for i in range(count):
        items = parts[CATEGORIES[i % len(CATEGORIES)]]
        spread.append(items[(i // len(CATEGORIES) * 7 + 3) % len(items)])
    spread = list({p["id"]: p for p in spread}.values())
    search, started = Search(), time.time()
    found = search.prices([(p, p["price"]) for p in spread], country)
    ratios = []
    for p in spread:
        r = found.get(p["id"])
        print(f"\n{p['name'][:75]}\n   ours {p['price']:,.0f} ({p['kind']})", end="")
        if r:
            ratios.append(r["price"] / p["price"])
            print(f"   live {r['price']:,.0f} at {r['store']}\n   listing: {r['title'][:90]}", end="")
        else:
            print("   not found", end="")
    print(f"\n\n{country}: found {len(ratios)} of {len(spread)} parts in {time.time() - started:.0f}s, about {search.spent} credits.")
    if ratios:
        print(f"Live prices are typically {median(ratios):.2f} x ours. Please check that each listing is the same product.")


if __name__ == "__main__":
    try:
        test(sys.argv[1].upper() if len(sys.argv) > 1 else "GB", int(sys.argv[2]) if len(sys.argv) > 2 else 16)
    except LiveError as problem:
        sys.exit(f"{problem} Put your key in .env as SERPER_API_KEY=...")

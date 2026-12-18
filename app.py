"""Web server for Build My PC. Run: .venv/bin/python app.py, then open http://127.0.0.1:5050"""
import re
import statistics
import threading
import time
from datetime import date, timedelta

from flask import Flask, jsonify, request

from pcbuilder import live, points, prices, rules
from pcbuilder.catalogue import COUNTRIES, every_part, exchange_rate, find_prices, load, price_level, shop_links
from pcbuilder.engine import Engine, NoBuild, PURPOSES, notes, reasons

ORDER = ("cpu", "gpu", "motherboard", "ram", "storage", "psu", "case", "cooler")
LABELS = dict(cpu="Processor", gpu="Graphics card", motherboard="Motherboard", ram="Memory",
              storage="Storage", psu="Power supply", case="Case", cooler="CPU cooler")
DAY = 24 * 60 * 60
PARTS = every_part()
BY_ID = {p["id"]: p for items in PARTS.values() for p in items.values()}
engines, price_book = {}, {}
live_search = live.Search()

app = Flask(__name__, static_folder="web", static_url_path="")


def reload_prices():
    """Build the new engines fully before swapping them in, so visitors never see a gap."""
    fresh = {c: Engine(load(c), info["symbol"], price_level(c)) for c, info in COUNTRIES.items()}
    for engine in fresh.values():
        if not all(engine.parts[c] for c in ORDER):
            raise RuntimeError("A part type has no prices")
    price_book.update({c: find_prices(c) for c in COUNTRIES})
    engines.update(fresh)


def keep_prices_fresh():
    while True:
        try:
            print("Price update:", *prices.update(), flush=True)
            reload_prices()
        except Exception as e:
            print(f"Price update failed, keeping the old prices: {type(e).__name__}", flush=True)
        time.sleep(DAY)


reload_prices()


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/countries")
def countries():
    return jsonify({c: {k: info[k] for k in ("name", "currency", "symbol", "budget")} | {"rate": exchange_rate(c)}
                    for c, info in COUNTRIES.items()})


def same_build_elsewhere(parts, country):
    """What these exact parts cost in each other country, in its money and in the visitor's."""
    out = []
    for other, info in COUNTRIES.items():
        found = [price_book[other][p["id"]] for p in parts if p["id"] in price_book[other]]
        if other != country and found:
            total = sum(p["price"] for p in found)
            out.append({"country": info["name"], "currency": info["currency"], "total": round(total, 2),
                        "converted": round(total / exchange_rate(other) * exchange_rate(country), 2),
                        "missing": len(parts) - len(found), "estimate": any(p["kind"] != "shop" for p in found)})
    return sorted(out, key=lambda o: (o["missing"], o["converted"]))


def choice(name, allowed):
    value = request.args.get(name, "")
    if value not in allowed:
        raise ValueError(f"Please choose a valid option for {name.replace('_', ' ')}.")
    return value


@app.get("/api/build")
def build():
    try:
        country = choice("country", COUNTRIES)
        symbol = COUNTRIES[country]["symbol"]
        purpose = choice("purpose", PURPOSES)
        level = choice("level", ("", *points.LEVELS))
        budget, target = None, 0
        if level:
            target = points.LEVELS[level][1]
        else:
            try:
                budget = float(request.args.get("budget", ""))
            except ValueError:
                raise ValueError("Please enter your budget as a number.") from None
            usual = COUNTRIES[country]["budget"]
            if not usual / 15 <= budget <= usual * 14:
                raise ValueError(f"Please enter a budget between {symbol}{usual / 15:,.0f} and {symbol}{usual * 14:,}.")
        result = engines[country].build(
            purpose, budget, target,
            min_ram=int(choice("ram", ("", "16", "32", "64")) or 0),
            min_storage=int(choice("storage", ("", "1000", "2000", "4000")) or 0),
            cpu_brand=choice("cpu_brand", ("", "AMD", "Intel")),
            gpu_brand=choice("gpu_brand", ("", "nvidia", "amd", "intel")),
            wifi=choice("wifi", ("", "1")) == "1")
    except (ValueError, NoBuild) as problem:
        return jsonify(error=str(problem)), 400
    why = reasons(result, purpose)
    adds = {c: points.adds(c, result[c], purpose) for c in ORDER}
    total_points = sum(adds.values())
    parts = [{"label": LABELS[c], "points": adds[c], "out_of": points.WEIGHTS[purpose][c], "id": p["id"], "name": p["name"], "reason": why[c], "shops": shop_links(p, country)}
             | {k: p[k] for k in ("price", "kind", "store", "url", "checked_on", "others")}
             for c in ORDER if (p := result[c])]
    newest = max(p["checked_on"] for c in ORDER for p in engines[country].parts[c] if p["kind"] in ("shop", "estimate"))
    return jsonify(purpose=PURPOSES[purpose]["label"], budget=budget, points=total_points, level=points.level(total_points),
                   box_cooler=0 if result["cooler"] else adds["cooler"], parts=parts, notes=notes(result),
                   total=round(sum(p["price"] for p in parts), 2), currency=COUNTRIES[country]["currency"], estimate=COUNTRIES[country]["estimate"],
                   elsewhere=same_build_elsewhere([p for p in result.values() if p], country),
                   stale=newest < (date.today() - timedelta(days=14)).isoformat(), oldest=min(p["checked_on"] for p in parts if p["kind"] != "guess"))


@app.get("/api/parts/<category>")
def search(category):
    """Up to 20 part names that contain every word typed."""
    if category not in PARTS:
        return jsonify(error="Unknown part type."), 404
    words = re.findall(r"[a-z0-9]+", request.args.get("q", "").lower())
    found = [n for n in PARTS[category] if words and all(w in n.lower() for w in words)]
    if category == "cpu" and not found and (guess := rules.cpu_from_name(request.args.get("q", ""))):
        found = [guess["name"]]
    def priced_first(name):
        part = PARTS[category].get(name)
        return not (part and part["id"] in price_book["US"]), len(name)
    return jsonify(sorted(found, key=priced_first)[:20])


def similar_price(part, country):
    """The middle price of graphics cards with the same chip and memory, when this exact card has none."""
    if part["category"] != "gpu":
        return None
    same = [price_book[country][p["id"]] for p in PARTS["gpu"].values() if p["id"] in price_book[country]
            and (p["chipset"], p["memory_gb"]) == (part["chipset"], part["memory_gb"])]
    return {"price": round(statistics.median(p["price"] for p in same), 2), "kind": "similar", "store": "", "url": "",
            "checked_on": max(p["checked_on"] for p in same)} if same else None


SPECS = {
    "cpu": lambda p: [f"{p['cores']:.0f} cores", f"{p['threads']:.0f} threads", p["socket"]],
    "gpu": lambda p: [p["chipset"], f"{p['memory_gb']:.0f}GB", f"{p['tdp_w']:.0f}W", f"{p['length_mm']:.0f}mm long"],
    "motherboard": lambda p: [p["socket"], p["chipset"], p["form_factor"], p["ram_type"], "Wi-Fi" if p["wifi"] else "no Wi-Fi"],
    "ram": lambda p: [f"{p['capacity_gb']:.0f}GB", p["ram_type"], f"{p['speed']:.0f} MT/s", f"{p['sticks']:.0f} stick(s)"],
    "storage": lambda p: [f"{p['capacity_gb']:.0f}GB", p["interface"]],
    "psu": lambda p: [f"{p['wattage']:.0f}W", p["efficiency"]],
    "case": lambda p: [p["type"], f"cards up to {p['max_gpu_mm']:.0f}mm"],
    "cooler": lambda p: ["Water cooler" if p["water"] else "Air cooler", f"{p['height_mm'] or p['radiator_mm'] or 0:.0f}mm"],
}


@app.get("/api/part")
def part():
    """One part's points, which are the same everywhere, and its price in each country."""
    category = request.args.get("category", "")
    found = PARTS.get(category, {}).get(request.args.get("name", ""))
    country = request.args.get("country", "")
    if not found or country not in COUNTRIES:
        return jsonify(error="Please pick a part from the list as you type."), 400
    places = []
    for c, info in COUNTRIES.items():
        price = price_book[c].get(found["id"]) or similar_price(found, c)
        places.append({"country": info["name"], "currency": info["currency"], "here": c == country,
                       **({k: price[k] for k in ("price", "kind", "store", "url", "checked_on")} if price else {"price": None})})
    return jsonify(id=found["id"], name=found["name"], specs=[x for x in SPECS[category](found) if x], points=points.out_of_100(category, found),
                   prices=sorted(places, key=lambda p: not p["here"]), shops=shop_links(found, country))


@app.get("/api/live")
def live_ready():
    return jsonify(ready=live.ready())


@app.post("/api/live")
def live_prices():
    """Search online now for up to 8 parts. Costs money, so it only accepts our own page's requests."""
    sent = request.get_json(silent=True) if request.is_json else None
    country, ids = (sent.get("country"), sent.get("parts")) if isinstance(sent, dict) else (None, None)
    if not isinstance(country, str) or country not in COUNTRIES or not isinstance(ids, list) or not 1 <= len(ids) <= 8 \
            or not all(isinstance(i, str) and i in BY_ID for i in ids):
        return jsonify(error="Please build a PC or pick a part first."), 400
    wanted = []
    for part in (BY_ID[i] for i in dict.fromkeys(ids)):
        known = price_book[country].get(part["id"]) or similar_price(part, country)
        wanted.append((part, known["price"] if known else None))
    try:
        return jsonify(live_search.prices(wanted, country))
    except live.LiveError as problem:
        return jsonify(error=str(problem)), 503


@app.get("/api/check")
def check():
    """Does this CPU work in this motherboard? With no CPU, list the ones that do."""
    board = PARTS["motherboard"].get(request.args.get("motherboard", ""))
    cpu_name = request.args.get("cpu", "")
    cpu = PARTS["cpu"].get(cpu_name) or rules.cpu_from_name(cpu_name)
    if not board or (cpu_name and not cpu):
        return jsonify(error=f"Please pick the {'processor' if board else 'motherboard'} from the list as you type."), 400
    fits = {"yes": [], "update": []}
    for p in PARTS["cpu"].values():
        answer = rules.cpu_support(board, p)[0]
        if answer in fits:
            fits[answer].append(p["name"])
    answer, reason = rules.cpu_support(board, cpu) if cpu else (None, None)
    return jsonify(answer=answer, reason=reason, board=board["name"], cpu=cpu["name"] if cpu else "", ram=board["ram_type"], fits=fits)


if __name__ == "__main__":
    threading.Thread(target=keep_prices_fresh, daemon=True).start()
    app.run(port=5050)

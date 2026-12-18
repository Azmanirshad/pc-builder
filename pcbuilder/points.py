"""Points: how good a part is, from its specs only. Price and country are never used.

Each part gets a share from 0 to 1 ("54 out of 100"). A whole PC is out of 1,000:
WEIGHTS says how many of those each part can add for each purpose.
"""
import math

WEIGHTS = {
    "gaming":  {"gpu": 520, "cpu": 230, "ram": 90, "storage": 60, "motherboard": 40, "psu": 30, "case": 15, "cooler": 15},
    "video":   {"gpu": 250, "cpu": 450, "ram": 130, "storage": 90, "motherboard": 40, "psu": 20, "case": 10, "cooler": 10},
    "coding":  {"gpu": 0, "cpu": 630, "ram": 180, "storage": 110, "motherboard": 40, "psu": 20, "case": 10, "cooler": 10},
    "content": {"gpu": 340, "cpu": 360, "ram": 130, "storage": 90, "motherboard": 40, "psu": 20, "case": 10, "cooler": 10},
}
# How much of a CPU's points come from game speed. The rest is speed on heavy work.
CPU_GAMING = {"gaming": 0.85, "video": 0.15, "coding": 0.4, "content": 0.35}
LEVELS = {"basic": ("Basic", 450), "good": ("Good", 600), "high": ("High", 700), "top": ("Top", 800)}
# The fastest parts scored 100 on 2026-12-18. Fixed on purpose: a new part may pass 100 rather than shrink old scores.
BEST_GPU, BEST_GAMING, BEST_MULTI = 415, 163, 308
EFFICIENCY = {"Titanium": 1, "Platinum": 0.9, "Gold": 0.75, "Silver": 0.6, "Bronze": 0.5}


def clamp(x):
    return max(0.0, min(1.0, x))


def between(table, size):
    """Read a value from a {size: share} table, filling the gaps on a doubling scale."""
    sizes = sorted(table)
    size = max(sizes[0], min(sizes[-1], size))
    for low, high in zip(sizes, sizes[1:]):
        if size <= high:
            return table[low] + (table[high] - table[low]) * math.log2(size / low) / math.log2(high / low)


def gpu(p):
    return (p["score"] / BEST_GPU) ** 0.6  # each extra step of speed is worth a little less


def cpu(p, purpose):
    games = CPU_GAMING[purpose]
    return games * p["gaming"] / BEST_GAMING + (1 - games) * math.sqrt(p["multi"] / BEST_MULTI)


def ram(p):
    size = between({4: 0.02, 8: 0.1, 16: 0.4, 32: 0.8, 64: 0.95, 128: 1}, p["capacity_gb"])
    return size * (0.85 + 0.15 * clamp(p["speed"] / 6400)) * (0.9 if p["sticks"] == 1 else 1)


def storage(p):
    speed = 1 if "5.0" in p["interface"] else 0.95 if "4.0" in p["interface"] else 0.85
    return between({120: 0.02, 250: 0.08, 500: 0.2, 1000: 0.75, 2000: 0.9, 4000: 1}, p["capacity_gb"]) * speed


def motherboard(p):
    return (0.3 + 0.2 * (p["ram_type"] == "DDR5") + 0.15 * bool(p["wifi"])
            + 0.07 * min(3, p["m2_slots"] or 0) + 0.14 * ((p["ram_slots"] or 0) >= 4))


def psu(p):
    rating = EFFICIENCY.get(p["efficiency"].split()[-1], 0.35)
    return 0.75 * rating + 0.15 * {"Full": 1, "Semi": 0.5}.get(p["modular"], 0) + 0.1 * bool(p["pins_16"])


def case(p):
    return 0.3 + 0.35 * clamp((p["max_gpu_mm"] - 280) / 140) + 0.35 * clamp((p["max_cooler_mm"] - 150) / 30)


def cooler(p):
    if not p:
        return 0.3  # the basic one in the CPU's box
    if p["water"]:
        return clamp((p["radiator_mm"] or 120) / 360) * 0.6 + 0.4
    return 0.75 if p["height_mm"] >= 150 else 0.5 if p["height_mm"] >= 120 else 0.35


SIMPLE = {"gpu": gpu, "ram": ram, "storage": storage, "motherboard": motherboard, "psu": psu, "case": case, "cooler": cooler}


def adds(category, part, purpose):
    """Points this part adds to a PC for this purpose."""
    if not part and category != "cooler":
        return 0
    share = cpu(part, purpose) if category == "cpu" else SIMPLE[category](part)
    return round(WEIGHTS[purpose][category] * share)


def out_of_100(category, part):
    """{label: points} for one part on its own, or {} if we have no speed score for it."""
    if category == "cpu":
        return {"Games": round(100 * part["gaming"] / BEST_GAMING),
                "Heavy work": round(100 * math.sqrt(part["multi"] / BEST_MULTI))} if "gaming" in part else {}
    if category == "gpu" and "score" not in part:
        return {}
    return {"Points": round(100 * SIMPLE[category](part))}


def level(total):
    """The highest level this many points reaches."""
    return next((label for label, needed in reversed(LEVELS.values()) if total >= needed), "Below Basic")

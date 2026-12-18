"""Finds the best build that fits together and stays within budget.

It tries every sensible CPU + graphics card + memory + storage combination and
completes each with the cheapest decent parts that fit. With a budget it keeps
the one with the most points; with a points target, the cheapest that reaches it.
"""
import math
from functools import lru_cache

from . import points, rules

PURPOSES = {
    "gaming": {"label": "Gaming", "needs_gpu": True},
    "video": {"label": "Video editing", "needs_gpu": True},
    "coding": {"label": "Coding", "needs_gpu": False},
    "content": {"label": "Content creation", "needs_gpu": True},
}
RAM_SIZES = (16, 32, 64, 96, 128)
STORAGE_SIZES = (500, 1000, 2000, 4000)
MAX_GPU_SHARE = 0.5  # of the money, so one part cannot starve the rest
GOOD_EFFICIENCY = ("Gold", "Platinum", "Titanium")


class NoBuild(Exception):
    """No build meets the request. The message is safe to show to the user."""


class Engine:
    def __init__(self, parts, symbol="£", level=1):
        self.symbol, self.level = symbol, level  # level turns the dollar limits below into local money
        self.parts = {cat: sorted(items, key=lambda p: p["price"]) for cat, items in parts.items()}
        self.case = lru_cache(None)(self._case)
        self.by_id = {p["id"]: p for items in parts.values() for p in items}

    def first(self, category, test):
        """Cheapest part that passes the test."""
        return next((p for p in self.parts[category] if test(p)), None)

    def _case(self, form_factor, gpu_mm, cooler_id):
        cooler = self.by_id.get(cooler_id)
        return self.first("case", lambda c: c["price"] >= 45 * self.level and rules.case_fits(
            c, {"form_factor": form_factor}, {"length_mm": gpu_mm} if gpu_mm else None, cooler))

    def _board(self, cpu, ram_type, wifi):
        floor = min(180 * self.level, max(65 * self.level, cpu["price"] * 0.4))  # avoid the flimsiest board on a costly CPU
        return self.first("motherboard", lambda b: b["price"] >= floor and b["ram_type"] == ram_type
                          and b["m2_slots"] and b["form_factor"] in ("ATX", "Micro ATX") and (b["wifi"] or not wifi)
                          and rules.board_fits_cpu(b, cpu))

    def _ram(self, size, ram_type):
        low, high, slowest_cas = (5200, 6400, 46) if ram_type == "DDR5" else (3200, 3600, 18)
        return self.first("ram", lambda r: r["ram_type"] == ram_type and r["capacity_gb"] == size
                          and r["sticks"] == 2 and low <= r["speed"] <= high
                          and r["cas"] and r["cas"] <= slowest_cas)

    def _storage(self, size):
        return self.first("storage", lambda s: 0.9 * size <= s["capacity_gb"] <= 1.1 * size and ("4.0" in s["interface"] or "5.0" in s["interface"]))

    def _psu(self, cpu, gpu):
        dear = gpu and gpu["price"] > 600 * self.level
        return self.first("psu", lambda p: p["price"] >= 45 * self.level and p["efficiency"] != "80+" and rules.psu_fits(p, cpu, gpu)
                          and (p["efficiency"].endswith(GOOD_EFFICIENCY) or not dear))

    def build(self, purpose, budget=None, target=0, min_ram=0, min_storage=0, cpu_brand="", gpu_brand="", wifi=False):
        want = PURPOSES[purpose]
        cpus = [c for c in self.parts["cpu"] if not cpu_brand or c["brand"].lower() == cpu_brand.lower()]
        gpus = {}
        for g in self.parts["gpu"]:  # cheapest card of each type
            maker = {"GeForce": "nvidia", "Radeon": "amd", "Arc": "intel"}[g["chipset"].split()[0]]
            if not gpu_brand or maker == gpu_brand.lower():
                gpus.setdefault((g["chipset"], g["memory_gb"]), g)
        gpus = list(gpus.values())
        if not want["needs_gpu"] and not gpu_brand:
            gpus = [None]  # a separate card adds nothing here

        memory = {(t, s): self._ram(s, t) for t in ("DDR4", "DDR5") for s in RAM_SIZES if s >= min_ram}
        drives = [d for s in STORAGE_SIZES if s >= min_storage and (d := self._storage(s))]
        best, best_score, cheapest, most = None, None, None, 0
        worth = lru_cache(None)(lambda category, part_id: points.adds(category, self.by_id.get(part_id), purpose))

        def adds(category, part):
            return worth(category, part and part["id"])

        for cpu in cpus:
            cooler = None
            if rules.needs_cooler(cpu):
                cooler = self.first("cooler", lambda c: c["price"] >= 19 * self.level and rules.cooler_fits_cpu(c, cpu))
                if not cooler:
                    continue
            boards = {t: self._board(cpu, t, wifi) for t in ("DDR4", "DDR5")}
            for gpu in gpus:
                if not gpu and not cpu["has_graphics"]:
                    continue
                budget_for_gpu = gpu["price"] / MAX_GPU_SHARE if gpu else 0
                psu = self._psu(cpu, gpu)
                if not psu:
                    continue
                for ram_type, board in boards.items():
                    case = board and self.case(board["form_factor"], gpu and gpu["length_mm"], cooler and cooler["id"])
                    if not case:
                        continue
                    fixed = [cpu, gpu, board, psu, case, cooler]
                    cost = sum(p["price"] for p in fixed if p)
                    base = sum(adds(c, p) for c, p in zip(("cpu", "gpu", "motherboard", "psu", "case", "cooler"), fixed))
                    for (kind, size), ram in memory.items():
                        if kind != ram_type or not ram or not rules.ram_fits_board(ram, board):
                            continue
                        for drive in drives:
                            total = cost + ram["price"] + drive["price"]
                            needed = max(total, budget_for_gpu)
                            cheapest = min(cheapest or needed, needed)
                            if budget is not None and needed > budget:
                                continue
                            got = base + adds("ram", ram) + adds("storage", drive)
                            most = max(most, got)
                            if got < target or (budget is None and total < budget_for_gpu):
                                continue
                            # With a budget: most points, but between near-equals prefer the cheaper.
                            score = -total if budget is None else got / total ** 0.03
                            if best is None or score > best_score:
                                best_score = score
                                best = {"cpu": cpu, "gpu": gpu, "motherboard": board, "ram": ram,
                                        "storage": drive, "psu": psu, "case": case, "cooler": cooler}
        if not best:
            if cheapest is None:
                raise NoBuild("We have no parts that meet all of those choices. Try removing one.")
            if budget is None:
                raise NoBuild(f"The most points we can reach with those choices is {most}. Try a lower level or fewer must-haves.")
            raise NoBuild(f"The cheapest build that meets those choices is {self.symbol}{math.ceil(cheapest):,}. "
                          "Try a higher budget or fewer must-haves.")
        faults = rules.problems(best)
        if faults:  # a safety net: never show a build that fails the rules
            raise RuntimeError(f"Engine produced a bad build: {faults}")
        return best


def reasons(build, purpose):
    """One short, plain-English reason for each part."""
    cpu, gpu, board, ram = build["cpu"], build["gpu"], build["motherboard"], build["ram"]
    label = PURPOSES[purpose]["label"].lower()
    need = rules.system_watts(cpu, gpu)
    size = build["storage"]["capacity_gb"]
    out = {
        "cpu": f"{cpu['cores']:.0f} cores. The best match for {label} once the rest of the budget is shared out.",
        "motherboard": f"Has the {board['socket']} socket your CPU needs, takes {board['ram_type']} memory"
                       + (" and has Wi-Fi built in." if board["wifi"] else ". It has no Wi-Fi, so plan on a network cable or adapter."),
        "ram": f"{ram['capacity_gb']:.0f}GB as two matched sticks, which is faster than one.",
        "storage": f"{size / 1000:g}TB fast NVMe drive." if size >= 1000 else f"{size:.0f}GB fast NVMe drive.",
        "psu": f"Your parts can draw about {need:.0f}W, so {build['psu']['wattage']:.0f}W leaves safe headroom.",
        "case": f"Fits the {board['form_factor']} motherboard" + (f" and the {gpu['length_mm']:.0f}mm graphics card." if gpu else "."),
    }
    if gpu:
        out["gpu"] = f"{gpu['memory_gb']:.0f}GB card. " + (
            "This matters most for games, so it gets the biggest share." if purpose == "gaming"
            else f"Speeds up the graphics side of {label}.")
    if build["cooler"]:
        out["cooler"] = f"Fits your CPU's socket and suits the heat it makes (up to {rules.cpu_watts(cpu):.0f}W)."
    return out


def notes(build):
    out = ["Windows, a monitor, keyboard and mouse are not included."]
    if not build["cooler"]:
        out.append("The CPU comes with its own cooler.")
    if not build["gpu"]:
        out.append("The CPU has its own graphics, so you do not need a separate card for this.")
    return out

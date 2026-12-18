"""Rules for which parts fit together.

The same socket is not enough: a 7th gen Intel chip drops into an 8th gen board
and does not start. data/chipset_support.csv lists which CPU generations each
chipset takes, and which of those need a BIOS update first.

If a spec is missing we treat the part as not fitting: better to skip a good
part than to sell someone one that does not work.
"""
import csv
import math
import re
from pathlib import Path

SUPPORT = {}
with open(Path(__file__).resolve().parent.parent / "data" / "chipset_support.csv", newline="", encoding="utf-8") as _f:
    for _row in csv.DictReader(_f):
        SUPPORT[_row["socket"], _row["chipset"]] = (set(_row["works"].split("|")), set(_row["needs_bios_update"].split("|")) - {""})
# Large two-tower coolers, known to cope with the hottest desktop CPUs.
BIG_AIR_COOLERS = re.compile(r"Peerless Assassin 120|Phantom Spirit 120|Frost Commander 140|NH-D15|AK620|Dark Rock Pro|Fuma 3", re.I)
ENTRY_CHIPSETS = {"A520", "A620", "A620A", "H610", "H810"}  # weak power delivery: modest CPUs only


def cpu_watts(cpu):
    return cpu["max_power_w"] or cpu["tdp_w"] * 1.35


def system_watts(cpu, gpu):
    return cpu_watts(cpu) + (gpu["tdp_w"] if gpu else 0) + 75


def psu_watts_needed(cpu, gpu):
    """Peak draw plus 40%, rounded up to the next 50 W. Covers short GPU spikes."""
    return math.ceil(system_watts(cpu, gpu) * 1.4 / 50) * 50


def chipset(board):
    return board["chipset"].split()[-1] if board["chipset"] else ""


def generation_name(cpu):
    kind, _, number = cpu["generation"].partition(" ")
    ending = {"2": "nd", "3": "rd"}.get(number, "th")
    return f"{number}{ending} gen Intel" if kind == "Intel" else cpu["generation"]


INTEL_SOCKETS = {2: "LGA 1155", 3: "LGA 1155", 4: "LGA 1150", 5: "LGA 1150", 6: "LGA 1151", 7: "LGA 1151", 8: "LGA 1151",
                 9: "LGA 1151", 10: "LGA 1200", 11: "LGA 1200", 12: "LGA 1700", 13: "LGA 1700", 14: "LGA 1700"}


def cpu_from_name(text):
    """Work out an Intel desktop chip we don't list from its number: "i7 3770" is 3rd gen, LGA 1155."""
    m = re.fullmatch(r"(?:intel )?(?:core )?(i[3579])[ -]?(\d{1,2})(\d{3})(K|KF|KS|F|S|T)?", text.strip(), re.I)
    if not m or int(m[2]) not in INTEL_SOCKETS:
        return None
    gen = int(m[2])
    if gen <= 6 and m[3][0] in "89":  # i7 3930K, 5820K and similar used bigger workstation sockets
        return None
    return {"name": f"Intel Core {m[1].lower()} {gen}{m[3]}{(m[4] or '').upper()}", "socket": INTEL_SOCKETS[gen],
            "generation": f"Intel {gen}", "year": None}


def cpu_support(board, cpu):
    """Return (answer, reason). The answer is "yes", "update", "no" or "unknown"."""
    if board["socket"] != cpu["socket"]:
        return "no", f"The CPU needs an {cpu['socket']} socket, but this board has {board['socket']}. It will not physically fit."
    works, update = SUPPORT.get((board["socket"], chipset(board)), (None, None))
    if not cpu["generation"] or works is None:
        return "unknown", "The socket matches, but we are not sure about this pair. Check the board maker's CPU support list."
    gen = generation_name(cpu)
    if cpu["generation"] in works and not (cpu["year"] or 0) >= 2026:
        return "yes", f"The socket matches and {chipset(board)} boards support {gen} chips."
    if cpu["generation"] in works | update:
        return "update", (f"This can work, but the board may need a BIOS update before it starts with {gen} chips. "
                          "Check the maker's CPU support list for the exact BIOS version.")
    return "no", f"The socket looks the same, but {chipset(board)} boards do not support {gen} chips. It will not start."


def board_fits_cpu(board, cpu):
    """For new builds: must work straight away, with no BIOS update."""
    if cpu_support(board, cpu)[0] != "yes":
        return False
    return not (chipset(board) in ENTRY_CHIPSETS and cpu_watts(cpu) > 125)


def ram_fits_board(ram, board):
    return bool(ram["ram_type"] == board["ram_type"] and board["ram_slots"] and board["ram_max_gb"]
                and ram["sticks"] <= board["ram_slots"] and ram["capacity_gb"] <= board["ram_max_gb"])


def needs_cooler(cpu):
    return not (cpu["cooler_included"] and cpu["tdp_w"] <= 65)


def cooler_fits_cpu(cooler, cpu):
    if cpu["socket"] not in cooler["sockets"]:
        return False
    # Water coolers are left out: we have no data on which cases take which radiator.
    if cooler["water"] or not cooler["height_mm"]:
        return False
    watts, height = cpu_watts(cpu), cooler["height_mm"]
    if watts > 165:
        return bool(height >= 150 and BIG_AIR_COOLERS.search(cooler["name"]))
    return height >= (150 if watts > 125 else 120)


def case_fits(case, board, gpu, cooler):
    if board["form_factor"] not in case["boards"]:
        return False
    if gpu and case["max_gpu_mm"] < gpu["length_mm"] + 5:
        return False
    return not cooler or case["max_cooler_mm"] >= cooler["height_mm"]


def gpu_plugs(gpu):
    """(8-pin, 16-pin) plugs the card needs. Estimated from its power when not listed."""
    if gpu["pins_8"] or gpu["pins_16"] or gpu["tdp_w"] <= 75:
        return gpu["pins_8"], gpu["pins_16"]
    if "RTX" in gpu["chipset"] and gpu["tdp_w"] >= 200:
        return 0, 1
    return math.ceil((gpu["tdp_w"] - 75) / 150), 0


def psu_fits(psu, cpu, gpu):
    if psu["wattage"] < psu_watts_needed(cpu, gpu):
        return False
    if not gpu:
        return True
    eight, sixteen = gpu_plugs(gpu)
    return psu["pins_8"] >= eight and psu["pins_16"] >= sixteen


def problems(build):
    """Check a whole finished build. Returns a list of plain-English problems."""
    cpu, gpu, board = build["cpu"], build.get("gpu"), build["motherboard"]
    cooler = build.get("cooler")
    checks = [
        (board_fits_cpu(board, cpu), "The motherboard does not suit the CPU."),
        (ram_fits_board(build["ram"], board), "The memory does not suit the motherboard."),
        (cooler_fits_cpu(cooler, cpu) if cooler else not needs_cooler(cpu), "The CPU needs a better cooler."),
        (case_fits(build["case"], board, gpu, cooler), "Something does not fit in the case."),
        (psu_fits(build["psu"], cpu, gpu), "The power supply does not suit the parts."),
        (bool(gpu or cpu["has_graphics"]), "Nothing can drive a display."),
    ]
    return [message for ok, message in checks if not ok]

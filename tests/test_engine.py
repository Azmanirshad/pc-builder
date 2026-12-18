import itertools
import unittest

from pcbuilder import points, rules
from pcbuilder.catalogue import COUNTRIES, load, price_level, shop_links
from pcbuilder.engine import Engine, NoBuild, PURPOSES, notes, reasons

ENGINES = {c: Engine(load(c), info["symbol"], price_level(c)) for c, info in COUNTRIES.items()}
ENGINE = ENGINES["GB"]


def total(build):
    return sum(p["price"] for p in build.values() if p)


class Builds(unittest.TestCase):
    def test_every_build_fits_and_is_within_budget(self):
        for country, purpose, budget in itertools.product(ENGINES, PURPOSES, (1, 1.4, 2, 3, 6)):
            budget *= COUNTRIES[country]["budget"]
            with self.subTest(country=country, purpose=purpose, budget=budget):
                build = ENGINES[country].build(purpose, budget)
                self.assertLessEqual(total(build), budget)
                self.assertEqual(rules.problems(build), [])
                self.assertFalse(build["cooler"] and build["cooler"]["water"])
                self.assertEqual(set(reasons(build, purpose)), {k for k, v in build.items() if v})
                self.assertTrue(notes(build))

    def test_more_money_never_gives_a_slower_gaming_card(self):
        scores = [ENGINE.build("gaming", b)["gpu"]["score"] for b in (1000, 1500, 2200, 3000, 5000)]
        self.assertEqual(scores, sorted(scores))

    def test_how_good_a_part_is_never_depends_on_country_or_price(self):
        def scores(engine):
            return {p["id"]: p.get("score") or (p["gaming"], p["multi"]) for c in ("cpu", "gpu") for p in engine.parts[c]}
        for engine in ENGINES.values():
            self.assertEqual(scores(engine), scores(ENGINE))

    def test_faster_card_wins_when_a_slower_one_costs_more(self):
        parts = load("LK")
        for g in parts["gpu"]:
            if g["chipset"] == "GeForce RTX 5060":
                g["price"] = 5_000_000
        card = Engine(parts, "Rs ", price_level("LK")).build("gaming", 700000)["gpu"]
        self.assertNotEqual(card["chipset"], "GeForce RTX 5060")

    def test_must_haves(self):
        b = ENGINE.build("gaming", 4000, min_ram=64, min_storage=2000, cpu_brand="Intel", gpu_brand="amd", wifi=True)
        self.assertGreaterEqual(b["ram"]["capacity_gb"], 64)
        self.assertGreaterEqual(b["storage"]["capacity_gb"], 2000)
        self.assertEqual(b["cpu"]["brand"], "Intel")
        self.assertIn("Radeon", b["gpu"]["chipset"])
        self.assertTrue(b["motherboard"]["wifi"])

    def test_low_budget_says_what_is_needed(self):
        for (country, engine), extra in itertools.product(ENGINES.items(), ({}, {"gpu_brand": "nvidia"}, {"min_ram": 32})):
            with self.subTest(country=country, extra=extra):
                with self.assertRaisesRegex(NoBuild, "cheapest build") as caught:
                    engine.build("gaming", COUNTRIES[country]["budget"] / 10, **extra)
                needed = int(str(caught.exception).split(engine.symbol)[1].split(".")[0].replace(",", ""))
                self.assertLessEqual(total(engine.build("gaming", needed, **extra)), needed)

    def test_uk_prices_never_claim_a_shop_we_have_not_checked(self):
        for parts in ENGINE.parts.values():
            for p in parts:
                self.assertEqual(p["kind"] == "shop", bool(p["store"]))
                self.assertTrue(shop_links(p, "GB"))


class Points(unittest.TestCase):
    def total(self, build, purpose):
        return sum(points.adds(c, build[c], purpose) for c in points.WEIGHTS[purpose])

    def test_every_level_is_reached_in_every_country(self):
        for country, purpose, (label, needed) in itertools.product(ENGINES, PURPOSES, points.LEVELS.values()):
            with self.subTest(country=country, purpose=purpose, level=label):
                build = ENGINES[country].build(purpose, target=needed)
                self.assertGreaterEqual(self.total(build, purpose), needed)
                self.assertEqual(rules.problems(build), [])

    def test_higher_levels_cost_more(self):
        costs = [total(ENGINE.build("gaming", target=n)) for _, n in points.LEVELS.values()]
        self.assertEqual(costs, sorted(costs))

    def test_impossible_target_says_how_far_we_can_go(self):
        with self.assertRaisesRegex(NoBuild, "most points"):
            ENGINE.build("gaming", target=1000)

    def test_price_never_changes_points(self):
        for category in ("cpu", "gpu", "ram", "storage", "motherboard", "psu", "case", "cooler"):
            part = ENGINE.parts[category][0]
            self.assertEqual(points.out_of_100(category, part), points.out_of_100(category, part | {"price": 99999}))

    def test_weights_add_up(self):
        for weights in points.WEIGHTS.values():
            self.assertEqual(sum(weights.values()), 1000)

    def test_better_specs_mean_more_points(self):
        def all_rise(category, key):
            rows = sorted(ENGINE.parts[category], key=lambda p: p[key])
            got = [points.out_of_100(category, p)["Points"] for p in rows]
            self.assertEqual(got, sorted(got))
        all_rise("gpu", "score")
        drive = ENGINE.parts["storage"][0]
        sizes = [points.storage(drive | {"capacity_gb": n}) for n in (120, 256, 500, 1000, 2000, 4000, 8000)]
        self.assertEqual(sizes, sorted(sizes))


class Rules(unittest.TestCase):
    def setUp(self):
        self.build = ENGINE.build("gaming", 1500)

    def broken(self, part, **changes):
        return rules.problems(self.build | {part: self.build[part] | changes})

    def test_bad_parts_are_caught(self):
        self.assertEqual(rules.problems(self.build), [])
        self.assertTrue(self.broken("motherboard", socket="AM3+"))
        self.assertTrue(self.broken("ram", ram_type="DDR3"))
        self.assertTrue(self.broken("case", max_gpu_mm=150))
        self.assertTrue(self.broken("psu", wattage=250))
        self.assertTrue(self.broken("psu", pins_8=0, pins_16=0))

    def test_cpu_and_board_generations(self):
        def answer(cpu, socket, chipset):
            return rules.cpu_support({"socket": socket, "chipset": chipset}, rules.cpu_from_name(cpu))[0]
        self.assertEqual(answer("i7-3770", "LGA 1200", "Intel B460"), "no")      # 3rd gen chip, 10th gen board
        self.assertEqual(answer("i7 7700K", "LGA 1151", "Intel Z370"), "no")     # same socket, still no
        self.assertEqual(answer("i5 8400", "LGA 1151", "Intel Z270"), "no")
        self.assertEqual(answer("i3 10100", "LGA 1200", "Intel B460"), "yes")
        self.assertEqual(answer("i7 11700K", "LGA 1200", "Intel Z490"), "update")
        self.assertEqual(answer("i3 10100", "LGA 1200", "Made Up 1"), "unknown")

    def test_unclear_cpu_names_are_not_guessed(self):
        for name in ("i7 3930K", "i7 1165G7", "i7 7700HQ", "i9 7900X", "Ryzen 5 3600", "i7", ""):
            self.assertIsNone(rules.cpu_from_name(name), name)

    def test_new_builds_never_need_a_bios_update(self):
        cpu = next(c for c in ENGINE.parts["cpu"] if c["name"] == "AMD Ryzen 7 9800X3D")
        board = {"socket": "AM5", "chipset": "AMD B650"}
        self.assertFalse(rules.board_fits_cpu(board, cpu))
        self.assertTrue(rules.board_fits_cpu(board | {"chipset": "AMD B850"}, cpu))


if __name__ == "__main__":
    unittest.main()

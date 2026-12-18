import os
import unittest
import urllib.error
from unittest import mock

import app as web
from pcbuilder import live

PART = web.PARTS
CPU = PART["cpu"]["Intel Core i5 14600KF"]


def find(category, *words):
    return next(p for n, p in PART[category].items() if all(w in n for w in words))


GPU = find("gpu", "MSI", "VENTUS 2X", "RTX 5060 Ti", "8GB")


def shopping(*rows):
    return {"shopping": [{"title": t, "source": s, "price": p, "link": "https://example.com/x"} for t, s, p in rows]}


class Matching(unittest.TestCase):
    def check(self, part, yes, no):
        for title in yes:
            self.assertTrue(live.same_product(part, title), title)
        for title in no:
            self.assertFalse(live.same_product(part, title), title)

    def test_cpu(self):
        self.check(CPU, ["Intel Core i5-14600KF Processor 24M Cache, up to 5.30 GHz", "Intel i5 14600KF 14 Core CPU"],
                   ["Intel Core i5-14600K Processor", "Gaming PC i5-14600KF RTX 5070", "Intel Core i5-14600KF (Refurbished)",
                    "i5-14600KF + MSI B760 Motherboard Bundle", "i5-14600KF 32GB 1TB SSD Desktop", "Intel Core i5-14600KF Tray"])

    def test_gpu(self):
        self.check(GPU, ["MSI GeForce RTX 5060 Ti 8G VENTUS 2X OC PLUS Graphics Card"],
                   ["MSI GeForce RTX 5060 8G VENTUS 2X OC PLUS", "MSI GeForce RTX 5060 Ti 16G VENTUS 2X OC PLUS",
                    "ASUS Dual GeForce RTX 5060 Ti 8GB", "MSI GeForce RTX 5060 Ti 8G GAMING TRIO", "MSI Laptop RTX 5060 Ti 8GB VENTUS 2X PLUS"])

    def test_storage_and_memory(self):
        self.check(find("storage", "Crucial P3 Plus 2TB"), ["Crucial P3 Plus 2TB PCIe Gen4 NVMe M.2 SSD"],
                   ["Crucial P3 Plus 1TB PCIe Gen4 NVMe", "Crucial P3 2TB NVMe SSD", "Samsung 990 2TB"])
        self.check(find("ram", "Corsair Vengeance RGB 32GB (2x16GB) DDR5 6400 CL36 Black"),
                   ["Corsair Vengeance RGB 32GB (2 x 16GB) DDR5 6400MHz CL36"],
                   ["Corsair Vengeance RGB 64GB (2 x 32GB) DDR5 6400MHz CL36", "Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz CL36",
                    "Corsair Vengeance RGB 32GB (2x16GB) DDR5 6400MHz CL32"])


    def test_mistakes_found_on_real_listings(self):
        self.check(find("ram", "Patriot Viper 3 Black / Silver DDR3-1866"), [], ["Patriot Viper Venom 64GB (2x32GB) DDR5-6000 CL36"])
        self.check(find("psu", "MSI MAG A650GL Black 650W"), ["MSI MAG A650GL 650W 80+ Gold Fully Modular ATX 3.1"],
                   ["MSI MAG A650GLS 650W 80+ Gold Fully Modular ATX 3.1"])
        self.check(find("storage", "Samsung 990 Pro 4TB"), ["Samsung 990 PRO 4TB M.2 2280 NVMe PCIe 4.0"],
                   ["Samsung 990 PRO 4TB M.2 2280 NVMe PCIe 4.0 with Heatsink", "Samsung 990 EVO 4TB M.2 NVMe"])
        self.check(find("motherboard", "MSI MAG Z890 TOMAHAWK WIFI"), ["MSI MAG Z890 TOMAHAWK WIFI ATX LGA1851 DDR5 Motherboard"],
                   ["MSI MAG Z890 TOMAHAWK WIFI II ATX LGA1851"])


class Prices(unittest.TestCase):
    def test_reads_only_this_countrys_money(self):
        self.assertEqual(live.read_price("£1,299.99", "GB"), 1299.99)
        self.assertEqual(live.read_price("₹55,900", "IN"), 55900)
        self.assertEqual(live.read_price("In stock. Rs. 199,000", "LK"), 199000)
        self.assertEqual(live.read_price("275,000 LKR Add to Cart", "LK"), 275000)
        self.assertIsNone(live.read_price("$299.00", "GB"))
        self.assertIsNone(live.read_price("CA$299.00", "US"))
        self.assertIsNone(live.read_price("Rs 199,000 was Rs 220,000", "LK"))

    def test_picks_cheapest_sensible_listing(self):
        answer = shopping(("Intel Core i5-14600KF", "Shop A", "£210.00"), ("Intel Core i5-14600KF", "Shop B", "£199.99"),
                          ("Intel Core i5-14600KF", "Too Good", "£12.00"), ("Intel Core i5-14600K", "Wrong One", "£150.00"),
                          ("Intel Core i5-14600KF", "Pay Monthly", "£150.00/mo"))
        best = live.pick(CPU, "GB", answer, expected=215)
        self.assertEqual((best["store"], best["price"], [o["store"] for o in best["others"]]), ("Shop B", 199.99, ["Shop A"]))
        self.assertIsNone(live.pick(CPU, "GB", {}, 215))

    def test_sri_lanka_uses_local_shops_only(self):
        rows = [{"title": "Intel Core i5 14600KF", "snippet": "Rs. 70,000", "link": "https://www.example.com/a"},
                {"title": "INTEL CORE I5 14600KF", "snippet": "89,000 LKR In Stock", "link": "https://www.nanotek.lk/b"}]
        best = live.pick(CPU, "LK", {"organic": rows}, 90000)
        self.assertEqual((best["store"], best["price"]), ("nanotek.lk", 89000))


class Spending(unittest.TestCase):
    def setUp(self):
        self.calls = 0

    def ask(self, part, country):
        self.calls += 1
        return shopping(("Intel Core i5-14600KF", "Shop A", "£210.00"))

    def test_repeat_is_free_and_limit_holds(self):
        with mock.patch.dict(os.environ, {"SERPER_API_KEY": "x", "LIVE_DAILY_CREDITS": "3"}):
            search = live.Search(self.ask)
            first = search.prices([(CPU, 215)], "GB")
            self.assertEqual(search.prices([(CPU, 215)], "GB"), first)
            self.assertEqual(self.calls, 1)
            with self.assertRaisesRegex(live.LiveError, "limit"):
                search.prices([(GPU, 430)], "GB")
            self.assertEqual(self.calls, 1)

    def test_website(self):
        client, good = web.app.test_client(), {"country": "GB", "parts": [CPU["id"]]}
        with mock.patch.dict(os.environ, {"SERPER_API_KEY": ""}):
            self.assertEqual(client.post("/api/live", json=good).status_code, 503)
        with mock.patch.dict(os.environ, {"SERPER_API_KEY": "SECRET"}), mock.patch.object(web, "live_search", live.Search(self.ask)):
            self.assertEqual(client.post("/api/live", json=good).json[CPU["id"]]["price"], 210)
            for bad in ({}, [], {"country": "GB", "parts": ["x"]}, {"country": "XX", "parts": [CPU["id"]]},
                        {"country": "GB", "parts": [CPU["id"]] * 9}, {"country": ["GB"], "parts": [[]]}):
                self.assertEqual(client.post("/api/live", json=bad).status_code, 400, bad)
            self.assertEqual(client.post("/api/live", data="country=GB").status_code, 400)

            def broken(part, country):
                raise urllib.error.HTTPError("https://x/SECRET", 403, "SECRET", None, None)
            with mock.patch.object(web, "live_search", live.Search(broken)):
                r = client.post("/api/live", json=good)
                self.assertEqual(r.status_code, 503)
                self.assertNotIn("SECRET", r.text)


if __name__ == "__main__":
    unittest.main()

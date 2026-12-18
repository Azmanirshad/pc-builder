import unittest

from app import app
from pcbuilder.catalogue import COUNTRIES


class Api(unittest.TestCase):
    def get(self, url, **query):
        r = app.test_client().get(url, query_string=query)
        return r.status_code, r.json

    def test_build(self):
        for country, currency in (("GB", "GBP"), ("US", "USD"), ("IN", "INR"), ("LK", "LKR")):
            status, build = self.get("/api/build", country=country, purpose="gaming", budget=COUNTRIES[country]["budget"] * 1.2)
            self.assertEqual((status, build["currency"]), (200, currency))
            self.assertTrue(all(p["shops"] for p in build["parts"]))
            self.assertEqual(len(build["elsewhere"]), 3)

    def test_points_add_up_and_levels_work(self):
        for start in ({"budget": 2000}, {"level": "high"}):
            build = self.get("/api/build", country="GB", purpose="gaming", **start)[1]
            self.assertEqual(sum(p["points"] for p in build["parts"]) + build["box_cooler"], build["points"])
        self.assertGreaterEqual(build["points"], 700)
        self.assertEqual(build["level"], "High")
        self.assertEqual(self.get("/api/build", country="GB", purpose="gaming", level="x")[0], 400)

    def test_part_has_same_points_everywhere_and_honest_prices(self):
        seen = [self.get("/api/part", category="cpu", name="AMD Ryzen 7 9800X3D", country=c)[1] for c in COUNTRIES]
        self.assertTrue(all(p["points"] == seen[0]["points"] for p in seen))
        self.assertTrue(all(p["prices"][0]["here"] for p in seen))
        old = self.get("/api/part", category="cpu", name="Intel Core i7 4770K", country="LK")[1]
        self.assertTrue(all(p["price"] is None for p in old["prices"]))
        self.assertTrue(old["shops"])
        self.assertEqual(self.get("/api/part", category="cpu", name="nonsense", country="GB")[0], 400)

    def test_unpriced_card_uses_similar_cards(self):
        card = self.get("/api/part", category="gpu", name="MSI GeForce RTX 5060 8G GAMING", country="IN")[1]
        self.assertEqual({p["kind"] for p in card["prices"]}, {"similar"})

    def test_bad_input(self):
        good = dict(country="GB", purpose="gaming", budget=2000)
        for bad in ({"country": "XX"}, {"purpose": "x"}, {"budget": "abc"}, {"budget": "nan"}, {"budget": 5}, {"ram": "7"}):
            status, body = self.get("/api/build", **good | bad)
            self.assertEqual(status, 400, bad)
            self.assertTrue(body["error"])

    def test_checker(self):
        board = self.get("/api/parts/motherboard", q="B460M")[1][0]
        self.assertEqual(self.get("/api/parts/cpu", q="i7 3770")[1], ["Intel Core i7 3770"])
        status, body = self.get("/api/check", motherboard=board, cpu="i7 3770")
        self.assertEqual((status, body["answer"]), (200, "no"))
        self.assertIn("Intel Core i3 10100", body["fits"]["yes"])
        self.assertEqual(self.get("/api/check", motherboard=board, cpu="nonsense")[0], 400)
        self.assertEqual(self.get("/api/check", motherboard="")[0], 400)


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from tools.collectors import fresh_daily_sources as src

class TestFreshDailySources(unittest.TestCase):
    def test_rejects_missing_and_reused_ranks(self):
        rows=[src.row(1,"Same title","Singer"),src.row(1,"Second title","Singer")]
        with self.assertRaises(ValueError):
            src.chart(rows,2,"weekly","https://circlechart.kr")
        for r in rows:r["rank"]+=1
        with self.assertRaises(ValueError):
            src.chart(rows,2,"weekly","https://circlechart.kr")

    def test_different_positions_of_same_title_are_not_collapsed(self):
        rows=[src.row(2,"Same title","Singer","v2"),src.row(1,"Same title","Singer","v1")]
        result=src.chart(rows,2,"weekly","https://circlechart.kr",week="50")
        self.assertEqual([x["source_track_id"] for x in result["rows"]],["v1","v2"])

    def test_apple_never_accepts_another_storefront(self):
        with self.assertRaisesRegex(ValueError,"storefront"):
            src.apple(lambda _:json.dumps({"feed":{"country":"us"}}).encode(),"kr")

    def test_unverified_feeds_stay_visible_as_unavailable(self):
        def blocked(*args):
            raise RuntimeError("test request failed")
        result=src.collect(blocked)
        self.assertEqual(result["release_status"],"preview_only")
        self.assertEqual(len(result["platforms"]),12)
        self.assertTrue(all(p["status"]=="unavailable" and p["rows"]==[] for p in result["platforms"].values()))

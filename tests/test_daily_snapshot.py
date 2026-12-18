import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.publish_daily_snapshot import publish


class DailySnapshotTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.month = self.root / "2026/12"
        self.month.mkdir(parents=True)
        self.index = self.root / "index.json"
        self.index.write_text('{"files":[]}')
        self.day = "2026-12-18"

    def add_ranks(self):
        base = {"platform_id":"apple_music_kr","metric":"rank","status":"verified","entity_id":"track",
                "entity_name":"Track — Artist","event_date":self.day,"source":"Apple Music RSS",
                "source_url":"https://music.apple.com/kr/","schema_version":"1.0.0"}
        ranks = [
            dict(base, observation_id="older", collected_at=self.day+"T08:00:00+00:00", value=13),
            dict(base, observation_id="latest", collected_at=self.day+"T10:00:00+00:00", value=4),
            dict(base, observation_id="not-confirmed", collected_at=self.day+"T12:00:00+00:00",
                 value=1, status="estimated"),
        ]
        (self.month / "apple_music_kr.jsonl").write_text(
            "".join(json.dumps(row)+"\n" for row in ranks), encoding="utf-8")
        return ranks[1]

    def test_publish_preserves_latest_source_rank_and_reuses_snapshot(self):
        expected = self.add_ranks()
        self.assertEqual(publish(self.root, self.day)["records"],1)
        archive = self.root / "archive" / (self.day + ".jsonl")
        self.assertEqual(json.loads(archive.read_text()),expected)
        self.assertEqual(json.loads(self.index.read_text())["files"][0]["path"],
                         "archive/" + self.day + ".jsonl")
        self.assertEqual(publish(self.root, self.day)["status"],"already_published")
        self.assertEqual(json.loads(archive.read_text()),expected)

    def test_no_data_cannot_create_empty_day(self):
        initial = self.index.read_bytes()
        self.assertEqual(publish(self.root, self.day)["status"],"no_verified_ranks")
        self.assertEqual(self.index.read_bytes(),initial)
        self.assertFalse((self.root / "archive").exists())


if __name__ == "__main__":
    unittest.main()

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.collectors.import_archive_json import import_archive, make, song_id

DAY="2026-12-18"
URL="https://github.com/zzl120111/kpop-daily-archive-001/blob/main/data/2026-12-18/circle_global.json"

class SlotTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.archive=self.root/"data"/DAY
        self.archive.mkdir(parents=True)
        self.existing=self.root/"observations"
        self.existing.mkdir()
        self.rows=[
            {"rank":6,"title":"Same title","artist":"Same artist","index":800},
            {"rank":7,"title":"Same title","artist":"Same artist","index":700},
            {"rank":7,"title":"Same title","artist":"Same artist","index":700},
            {"rank":7,"title":"Different title","artist":"Other artist","index":700},
        ]
        (self.archive/"circle_global.json").write_text(json.dumps({"rows":self.rows,"week":50}))

    def import_ranks(self):
        rows,stats=import_archive(self.root,self.existing)
        return [r for r in rows if r["metric"]=="rank"],stats

    def legacy(self, rank):
        id_=song_id("Same artist","Same title")
        row=make(f"archive:{DAY}:circle_global:rank:{id_}",id_,"Same title — Same artist","circle_global",
                 "rank",rank,"chart_position",DAY,"Archive",URL)
        return row

    def test_preserve_source_slots_without_counting_exact_repeat(self):
        rows,stats=self.import_ranks()
        self.assertEqual([r["value"] for r in rows],[6,7,7])
        self.assertEqual(len({r["observation_id"] for r in rows}),3)
        self.assertTrue(all(r["chart_period"]=="weekly" for r in rows))
        self.assertEqual(stats["rank_anchor_conflicts"],0)
        self.assertTrue(all(r["collected_at_precision"]=="archive_date_only" for r in rows))

    def test_historical_anchor_matching_replays_only_missing_slot(self):
        existing=self.legacy(7)
        f=self.existing/"legacy.jsonl"
        f.write_text(json.dumps(existing)+"\n")
        rows_all,_=import_archive(self.root,self.existing)
        rows=[r for r in rows_all if r["metric"]=="rank"]
        restored=next(r for r in rows if r["entity_id"]==existing["entity_id"])
        self.assertEqual(restored["value"],6)
        self.assertIn(":slot:",restored["observation_id"])
        f.write_text(f.read_text()+"".join(json.dumps(r)+"\n" for r in rows_all))
        self.assertEqual(import_archive(self.root,self.existing)[0],[])

    def test_same_chart_slot_associates_score_and_rank_without_adding_values(self):
        rows,_=import_archive(self.root,self.existing)
        rank={r["chart_entry_id"]:r["value"] for r in rows if r["metric"]=="rank"}
        scores={r["chart_entry_id"]:r["value"] for r in rows if r["metric"]=="chart_score"}
        self.assertEqual(set(rank),set(scores))
        self.assertEqual(sorted(scores.values()),[700,700,800])

    def test_conflicting_historical_anchor_is_not_guessed(self):
        f=self.existing/"legacy.jsonl"
        f.write_text(json.dumps(self.legacy(9))+"\n")
        rows,stats=self.import_ranks()
        self.assertEqual(stats["rank_anchor_conflicts"],1)
        self.assertEqual([r["entity_name"] for r in rows],["Different title — Other artist"])

import json, tempfile, unittest
from pathlib import Path
from tools.observation_pipeline import validate, ingest

class ObservationPipelineTests(unittest.TestCase):
    def record(self, **changes):
        r={"observation_id":"obs-1","entity_id":"kp:song:abc","platform_id":"melon","metric":"rank","value":3,"event_date":"2026-12-18","collected_at":"2026-12-18T10:00:00+09:00","status":"verified","confidence":"high","schema_version":"1.0.0"}
        r.update(changes);return r
    def test_valid_record(self): self.assertEqual(validate([self.record()]),[])
    def test_missing_required_field(self): self.assertTrue(any("missing" in x for x in validate([{k:v for k,v in self.record().items() if k!="entity_id"}])))
    def test_timezone_required(self): self.assertTrue(any("timezone" in x for x in validate([self.record(collected_at="2026-12-18T10:00:00")])))
    def test_duplicate_id_rejected(self): self.assertTrue(any("duplicate observation_id" in x for x in validate([self.record(),self.record()])))
    def test_skip_existing_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"observations"
            root.mkdir()
            row=self.record()
            bucket=root/row["event_date"][:4]/row["event_date"][5:7]/(row["platform_id"]+".jsonl")
            bucket.parent.mkdir(parents=True)
            bucket.write_text(json.dumps(row)+"\n",encoding="utf-8")
            source=Path(tmp)/"input.json"
            source.write_text(json.dumps([row]),encoding="utf-8")
            result=ingest(source,root,skip_existing=True)
            self.assertEqual(result["records"],0)
            self.assertEqual(bucket.read_text(encoding="utf-8").count("\n"),1)

    def test_null_value_is_not_zero(self): self.assertEqual(validate([self.record(value=None)]),[])
    def test_ingest_is_idempotency_guarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"input.json";source.write_text(json.dumps([self.record()]),"utf-8")
            out=Path(tmp)/"out"
            self.assertEqual(ingest(source,out),{"records":1,"input_records":1,"partitions":1,"dry_run":False})
            manifest=json.loads((out/"index.json").read_text("utf-8"))
            self.assertEqual(manifest["files"][0]["records"],1)
            self.assertEqual(manifest["files"][0]["metrics"],["rank"])
            with self.assertRaises(ValueError): ingest(source,out)
if __name__=="__main__": unittest.main()

import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("official_api_collector",ROOT/"tools/collectors/official_api_collector.py")
collector=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)

class OfficialCollectorTests(unittest.TestCase):
    def test_observation_is_normalized_and_never_calls_popularity_streams(self):
        row=collector.observation("song-1","spotify","popularity",73,"index_0_100","Spotify Web API","https://open.spotify.com/track/example")
        self.assertEqual(row["metric"],"popularity")
        self.assertEqual(row["value"],73)
        self.assertEqual(row["unit"],"index_0_100")
        self.assertEqual(row["status"],"verified")
        self.assertNotEqual(row["metric"],"streams")

    def test_observation_keeps_readable_entity_name(self):
        row=collector.observation("song-1","apple_music_kr","rank",1,"position","Apple RSS","https://music.apple.com/kr","Song — Artist")
        self.assertEqual(row["entity_name"],"Song — Artist")

    def test_catalog_files_exist_and_are_lists(self):
        self.assertIsInstance(collector.load_json(ROOT/"catalog/tracks.json","tracks"),list)
        self.assertIsInstance(collector.load_json(ROOT/"catalog/youtube-videos.json","videos"),list)

    def test_apple_includes_uncatalogued_entries_and_keeps_provider_ranks(self):
        feed={"feed":{"country":"us","updated":"Fri, 18 Dec 2026 11:41:11 +0000","results":[
          {"id":"123","name":"Known","artistName":"One"},
          {"name":"Malformed","artistName":"Other"},
          {"id":"456","name":"Not in catalogue","artistName":"Two"}]}}
        catalog=[{"title":"Known","artist":"One","entity_id":"archived:known"}]
        with patch.dict("os.environ",{"APPLE_MUSIC_STOREFRONT":"us"}), patch.object(collector,"request_json",return_value=feed):
            rows,message=collector.apple_music_rss(catalog)
        self.assertEqual([r["value"] for r in rows],[1,3])
        self.assertEqual([r["entity_id"] for r in rows],["apple-song-123","apple-song-456"])
        self.assertEqual(rows[0]["catalog_entity_id"],"archived:known")
        self.assertNotIn("catalog_entity_id",rows[1])
        self.assertEqual(rows[1]["storefront"],"us")
        self.assertEqual(rows[1]["source_updated_at"],feed["feed"]["updated"])
        self.assertIn("2/3",message)

    def test_apple_rejects_the_wrong_storefront(self):
        with patch.dict("os.environ",{"APPLE_MUSIC_STOREFRONT":"kr"}), patch.object(collector,"request_json",return_value={"feed":{"country":"us"}}):
            with self.assertRaises(ValueError):
                collector.apple_music_rss([])


if __name__=="__main__": unittest.main()

import importlib.util
import unittest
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

if __name__=="__main__": unittest.main()
